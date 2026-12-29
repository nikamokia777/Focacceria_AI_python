"""A photo, PDF or Excel file the person attaches to a question.

1. read(): a photo or a PDF is read by a model (AI_MODEL_READ) into a filled-in form. An Excel or CSV file is read by Python alone, exactly,
   without its contact columns. The file itself is never kept, only what was read (ai_uploads); a photo is sent without its EXIF data (place, phone).
2. The panel shows what was read, with what was hard to read marked. The person corrects it and asks (fix(): chat.py).
3. for_question(): the reading as a text for the specialist, with what Python worked out: the agreed price of each line, the differences,
   whether the lines add up to the total. The model never calculates.
"""

import asyncio
import base64
import csv
import io
import logging
import re
from datetime import timedelta
from pathlib import Path
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select, update

from app.ai import usage, voice
from app.ai.db import Upload, new_id, now
from app.ai.llm import ModelsDown, WrongModel
from app.ai.tools import safe
from app.core.env import Env
from app.core.js import rnd, to_num
from app.services.store import load_base_prices
from app.services.telegram import _norm, find_base

log = logging.getLogger("focacceria.ai")
MOST_BYTES = {"photo": 8 * 1024 * 1024, "pdf": 10 * 1024 * 1024, "excel": 5 * 1024 * 1024, "csv": 2 * 1024 * 1024}
LARGEST = max(MOST_BYTES.values())
MOST_PAGES = 10  # a longer PDF costs a lot and is rarely one document
SIDE = 2000  # pixels: more doesn't help the model read, and costs more
MOST_LINES, MOST_ROWS, SHOWN = 80, 500, 150  # lines of a document; rows of a table; lines in the specialist's text
OURS = re.compile(r"ფოკაჩერ|focacc", re.I)  # our own name: on a waybill where we are the seller, it is a sale
DOCUMENTS = ("waybill", "invoice", "receipt", "price_list")
FIELDS = ("number", "date", "seller", "buyer", "total")
AGENT = {"dish": "stock_kitchen", "shelf": "stock_kitchen"}  # who answers when the router chose nobody; the rest: purchasing


class NotRead(Exception):
    """code: empty · type · xls · too_big · pages · refused · down"""


# ── what the model fills in ──────────────────────────────────────────────────
# Every field is required, null where nothing is printed: providers' forms don't all know defaults.
class Line(BaseModel):
    name: str
    code: str | None
    unit: str | None
    quantity: float | None
    price: float | None = Field(description="of one unit, as printed")
    sum: float | None
    unsure: bool = Field(description="true when a value of this line was hard to read")


class Reading(BaseModel):
    kind: Literal["waybill", "invoice", "receipt", "price_list", "dish", "shelf", "screenshot", "other"]
    readable: bool = Field(description="false when the picture is too dark, blurred or cut to read what matters")
    description: str = Field(description="one or two short sentences in the language asked for")
    number: str | None = Field(description="the document's number")
    date: str | None = Field(description="as written")
    seller: str | None
    buyer: str | None
    total: float | None = Field(description="the document's total, as printed")
    lines: list[Line]
    unsure: list[str] = Field(description="fields that were hard to read: number, date, seller, buyer, total")
    text: str | None = Field(description="other short text that matters, or null")


class FixLine(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = ""
    code: str | None = None
    unit: str | None = None
    quantity: float | None = None
    price: float | None = None
    sum: float | None = None


class Fix(BaseModel):
    """What the panel sends back after the person checked the reading."""

    model_config = ConfigDict(extra="ignore")
    number: str | None = None
    date: str | None = None
    seller: str | None = None
    buyer: str | None = None
    total: float | None = None
    lines: list[FixLine] | None = None


# ── what the file is ─────────────────────────────────────────────────────────
def kind_of(data: bytes, name: str = "") -> str | None:
    """By the first bytes: what the browser says about a file is not believed."""
    if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "photo"
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:4] == b"PK\x03\x04":
        return "excel"
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "xls"  # the old format: openpyxl can't read it
    if name.lower().endswith((".csv", ".txt")):
        try:
            data[:4096].decode("utf-8-sig")
            return "csv"
        except UnicodeDecodeError:
            return None
    return None


def file_name(name: str) -> str:
    return re.sub(r"[\x00-\x1f\\/<>\"|?*]+", " ", name or "").strip()[:120] or "file"


def _photo(data: bytes) -> bytes:
    """Turned the right way, at most SIDE pixels, a new JPEG: without the EXIF data, which may hold the place and the phone."""
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = 60_000_000
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ("JPEG", "PNG", "WEBP"):
                raise NotRead("type")
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((SIDE, SIDE))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=85)
            return out.getvalue()
    except NotRead:
        raise
    except Exception as e:  # noqa: BLE001 — a broken or too big picture
        raise NotRead("type") from e


def pages(data: bytes) -> int:
    """About how many pages; 0 when the PDF doesn't say it plainly."""
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))


# ── Excel and CSV: Python reads them, exactly ────────────────────────────────
DROP = re.compile(r"საკონტაქტ|ტელ|phone|contact|mobile|iban|ანგარიშ|მისამართ|address|e-?mail|ფოსტ|პირად|personal|კომენტ|comment", re.I)
ROLE = {"code": re.compile(r"კოდ|code|barcode|შტრიხ|sku", re.I), "price": re.compile(r"ფას|price|ღირ|cost", re.I),
        "unit": re.compile(r"ზომა|ერთეულ|შეფუთ|unit|size|pack", re.I), "quantity": re.compile(r"რაოდენ|qty|quantity", re.I),
        "supplier": re.compile(r"მომწოდებ|supplier|vendor", re.I), "name": re.compile(r"დასახელ|პროდუქ|საქონ|name|product|item|description", re.I)}


def _cell(v):
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, int | float):
        return v
    v = re.sub(r"\s+", " ", str(v)).strip()
    return v or None


def _sheet(title: str, rows: list[list]) -> dict | None:
    """One sheet → its lines (name and price found) or its plain table; None when it has no header."""
    rows = [[_cell(v) if v is not None else None for v in r[:30]] for r in rows]
    rows = [r for r in rows if any(v is not None for v in r)]
    top = next((i for i, r in enumerate(rows[:10]) if sum(isinstance(v, str) for v in r) >= 2), None)
    if top is None:
        return None
    head = [str(v or "").strip() for v in rows[top]]
    dropped = [h for h in head if h and DROP.search(h)]
    keep = [i for i, h in enumerate(head) if h and not DROP.search(h)]
    cols: dict[str, list[int]] = {}
    for role, rx in ROLE.items():
        hits = [i for i in keep if rx.search(head[i]) and not any(i in c for c in cols.values())]
        if role == "price":
            hits.sort(key=lambda i: bool(re.search(r"სულ|total|ჯამ", head[i], re.I)))  # the price of one before the price of all
        if role == "name":
            hits.sort(key=lambda i: (not re.search(r"\brs\b", head[i], re.I), not re.search(r"დასახელ|name", head[i], re.I)))  # rs.ge's name matches the waybills
        if hits:
            cols[role] = hits
    body = rows[top + 1 : top + 1 + MOST_ROWS]
    more = max(len(rows) - top - 1 - MOST_ROWS, 0)

    def first(r, role):
        return next((r[i] for i in cols.get(role, []) if i < len(r) and r[i] is not None), None)

    if "name" in cols and "price" in cols:
        lines = []
        for r in body:
            names = list(dict.fromkeys(str(r[i]) for i in cols["name"] if i < len(r) and r[i] is not None))
            price = to_num(first(r, "price"))
            if not names:
                continue
            lines.append({"name": safe(names[0], 200), **({"alias": safe(names[1], 200)} if len(names) > 1 else {}), "code": str(first(r, "code") or "").strip() or None, "unit": safe(str(first(r, "unit") or ""), 30) or None,
                          "quantity": to_num(first(r, "quantity")) if first(r, "quantity") is not None else None, "price": price if isinstance(price, int | float) and price else None,
                          "supplier": safe(str(first(r, "supplier") or ""), 100) or None})
        return {"sheet": title, "lines": lines, "more": more, "dropped": dropped}
    shown = [i for i in keep][:12]
    return {"sheet": title, "columns": [head[i] for i in shown], "rows": [[safe(r[i], 120) if i < len(r) else None for i in shown] for r in body[:60]],
            "more": more + max(len(body) - 60, 0), "dropped": dropped}


def _excel(data: bytes) -> list[dict]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 — not a real xlsx, or a Word file (also a zip)
        raise NotRead("type") from e
    out = []
    try:
        for ws in wb.worksheets:
            if ws.sheet_state != "visible":
                continue
            rows = [list(r) for _, r in zip(range(MOST_ROWS + 20), ws.iter_rows(max_col=30, values_only=True), strict=False)]
            if s := _sheet(ws.title, rows):
                out.append(s)
    finally:
        wb.close()
    return out


def _csv(data: bytes) -> list[dict]:
    text = data.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = [[to_num(v) if re.fullmatch(r"-?\d+(?:[.,]\d+)?", v.strip()) else v for v in r] for _, r in zip(range(MOST_ROWS + 20), csv.reader(io.StringIO(text), dialect), strict=False)]
    s = _sheet("CSV", rows)
    return [s] if s else []


def _table_reading(sheets: list[dict], lang: str) -> dict:
    lines = [x for s in sheets for x in s.get("lines", [])]
    if lines:
        about = {"ka": f"ფასების სია: {len(lines)} პროდუქტი", "en": f"A price list: {len(lines)} products"}[lang]
        return {"kind": "price_list", "readable": True, "exact": True, "description": about, "lines": lines[:MOST_ROWS], "more": sum(s["more"] for s in sheets),
                "sheets": [s["sheet"] for s in sheets if s.get("lines")], "dropped": sorted({d for s in sheets for d in s["dropped"]})}
    tables = [s for s in sheets if s.get("rows")]
    if not tables:
        raise NotRead("empty")
    about = {"ka": f"ცხრილი: {sum(len(t['rows']) for t in tables)} სტრიქონი", "en": f"A table: {sum(len(t['rows']) for t in tables)} rows"}[lang]
    return {"kind": "table", "readable": True, "exact": True, "description": about, "lines": [], "tables": tables[:3], "sheets": [t["sheet"] for t in tables[:3]],
            "dropped": sorted({d for s in sheets for d in s["dropped"]})}


# ── a photo or a PDF: the model reads it ─────────────────────────────────────
async def _model(env: Env, data: bytes, kind: str, lang: str, user_id: int) -> dict:
    if kind == "photo":
        data = await asyncio.to_thread(_photo, data)
        block = {"type": "image", "base64": base64.b64encode(data).decode(), "mime_type": "image/jpeg"}
    else:
        if pages(data) > MOST_PAGES:
            raise NotRead("pages")
        block = {"type": "file", "base64": base64.b64encode(data).decode(), "mime_type": "application/pdf"}
    known = ["Focacceria", "ფოკაჩერია", *await voice.names(env)]
    ask = f"Language of description: {'English' if lang == 'en' else 'Georgian'}\n\nNames that may be on it: {', '.join(known)}"
    system = (Path(__file__).parent / "prompts" / "read.md").read_text(encoding="utf-8")
    try:
        reply = await env.ai.models.ask("read", "reader", [SystemMessage(system), HumanMessage([block, {"type": "text", "text": ask}])], user_id=user_id, schema=Reading, max_tokens=8000)
    except (ModelsDown, WrongModel) as e:
        raise NotRead("down") from e
    if reply.refused or reply.data is None:
        raise NotRead("refused")
    r: Reading = reply.data
    lines = [{"name": safe(x.name, 200), "code": (x.code or "").strip()[:40] or None, "unit": safe(x.unit or "", 30) or None, "quantity": x.quantity, "price": x.price, "sum": x.sum,
              **({"unsure": True} if x.unsure else {})} for x in r.lines[:MOST_LINES]]
    return {"kind": r.kind, "readable": r.readable, "exact": False, "description": safe(r.description, 600), "number": (r.number or "").strip()[:40] or None, "date": (r.date or "").strip()[:30] or None,
            "seller": safe(r.seller or "", 150) or None, "buyer": safe(r.buyer or "", 150) or None, "total": r.total, "lines": lines, "unsure": [u for u in r.unsure if u in FIELDS],
            "text": safe(r.text or "", 400) or None, **({"backup": True} if reply.backup else {})}


async def read(env: Env, data: bytes, name: str, lang: str, user_id: int) -> tuple[str, dict]:
    """→ (kind of file, what was read). Raises NotRead or usage.NoBudget."""
    if not data:
        raise NotRead("empty")
    kind = kind_of(data, name)
    if kind == "xls":
        raise NotRead("xls")
    if not kind:
        raise NotRead("type")
    if len(data) > MOST_BYTES[kind]:
        raise NotRead("too_big")
    if kind in ("excel", "csv"):
        sheets = await asyncio.to_thread(_excel if kind == "excel" else _csv, data)
        return kind, _table_reading(sheets, lang)
    await usage.check_budget(env)
    return kind, await _model(env, data, kind, lang, user_id)


# ── keeping ──────────────────────────────────────────────────────────────────
ASK = {"ka": {"doc": "შეამოწმე: ფასები შეთანხმებულს ემთხვევა?", "price_list": "შეადარე ეს ფასები ჩვენს შეთანხმებულ ფასებს.", "sale": "რას მეტყვი ამ ზედნადებზე?",
              "dish": "რას ხედავ ამ კერძზე? რა შეიძლება გაუმჯობესდეს?", "shelf": "რას ხედავ ამ ფოტოზე? რამე პრობლემაა?", "other": "რას მეტყვი ამაზე?"},
       "en": {"doc": "Check it: do the prices match the agreed ones?", "price_list": "Compare these prices with our agreed prices.", "sale": "What can you tell me about this waybill?",
              "dish": "What do you see on this dish? What could be better?", "shelf": "What do you see on this photo? Is anything wrong?", "other": "What can you tell me about this?"}}


def ours_sale(reading: dict) -> bool:
    return reading.get("kind") in ("waybill", "invoice") and bool(OURS.search(reading.get("seller") or "")) and not OURS.search(reading.get("buyer") or "")


def default_question(reading: dict, lang: str) -> str:
    k = reading.get("kind")
    key = "sale" if ours_sale(reading) else "doc" if k in ("waybill", "invoice", "receipt") else k if k in ("price_list", "dish", "shelf") else "other"
    return ASK[lang][key]


def for_panel(u: Upload, lang: str) -> dict:
    r = dict(u.reading)
    if r.get("exact"):  # nothing to correct: a few lines are enough to see that it was read right
        r["count"], r["lines"] = len(r["lines"]), r["lines"][:6]
        r["tables"] = [{**t, "rows": t["rows"][:6]} for t in r.get("tables", [])][:1]
    return {"id": u.id, "name": u.name, "file": u.kind, "reading": r, "ask": default_question(u.reading, lang)}


async def save(env: Env, user, name: str, kind: str, reading: dict) -> Upload:
    u = Upload(id=new_id(), user_id=user.id, name=file_name(name), kind=kind, reading=reading, created_at=now())
    async with env.db.sessions() as s, s.begin():
        s.add(u)
    return u


async def fix(env: Env, user, upload_id, changes: dict) -> Upload | None:
    """The person's corrections over what was read. Only their own upload; an exact reading (Excel) has nothing to correct."""
    if not isinstance(upload_id, str) or len(upload_id) != 32:
        return None
    async with env.db.sessions() as s, s.begin():
        u = (await s.execute(select(Upload).where(Upload.id == upload_id, Upload.user_id == user.id))).scalar_one_or_none()
        if not u:
            return None
        r = dict(u.reading)
        if not r.get("exact") and changes:
            try:
                f = Fix(**changes)
            except ValidationError:
                f = Fix()
            for k in ("number", "date"):
                if k in changes:
                    r[k] = (getattr(f, k) or "").strip()[:40] or None
            for k in ("seller", "buyer"):
                if k in changes:
                    r[k] = safe((getattr(f, k) or "").strip(), 150) or None
            if "total" in changes:
                r["total"] = f.total
            if f.lines is not None:
                r["lines"] = [{"name": safe(x.name, 200), "code": (x.code or "").strip()[:40] or None, "unit": safe(x.unit or "", 30) or None, "quantity": x.quantity, "price": x.price, "sum": x.sum}
                              for x in f.lines[:MOST_LINES] if x.name.strip()]
            r["unsure"] = [k for k in r.get("unsure") or [] if r.get(k) == u.reading.get(k)]  # what the person corrected is sure now
            r["checked"] = True
            u.reading = r
    return u


async def keep(s, upload_id: str, user_id: int, thread_id: str) -> None:
    await s.execute(update(Upload).where(Upload.id == upload_id, Upload.user_id == user_id).values(thread_id=thread_id))


async def forget(s, thread_ids: list[str]) -> None:
    await s.execute(delete(Upload).where(Upload.thread_id.in_(thread_ids)))


async def tidy(env: Env) -> None:
    """What was read and never asked about."""
    async with env.db.sessions() as s, s.begin():
        await s.execute(delete(Upload).where(Upload.thread_id.is_(None), Upload.created_at < now() - timedelta(days=1)))


# ── for the router, the specialist and the chat's history ────────────────────
KINDS = {"waybill": ("ზედნადები", "waybill"), "invoice": ("ინვოისი", "invoice"), "receipt": ("ჩეკი", "receipt"), "price_list": ("ფასების სია", "price list"),
         "dish": ("კერძის ფოტო", "photo of a dish"), "shelf": ("თაროს ფოტო", "photo of a shelf"), "screenshot": ("ეკრანის სურათი", "screenshot"), "other": ("ფოტო", "photo"),
         "table": ("ცხრილი", "table")}
FROM = {"photo": "a photo", "pdf": "a PDF", "excel": "an Excel file", "csv": "a CSV file"}


def summary(u: Upload) -> dict:
    """What the chat shows of it later: the file itself is gone."""
    r = u.reading
    title = " · ".join(x for x in (r.get("number"), r.get("seller")) if x) or u.name
    return {"kind": r.get("kind"), "file": u.kind, "title": title[:120], "lines": len(r.get("lines") or [])}


def about(u: Upload) -> str:
    """For the router: one line."""
    r = u.reading
    bits = [f"{FROM[u.kind]}: {KINDS.get(r.get('kind'), KINDS['other'])[1]}", *(f"{k} {r[k]}" for k in ("number", "seller", "buyer") if r.get(k))]
    if r.get("lines"):
        bits.append(f"{len(r['lines'])} lines")
    if ours_sale(r):
        bits.append("Focacceria is the seller: it is our sale")
    return ", ".join(bits)


def agent_for(u: Upload) -> str:
    return AGENT.get(u.reading.get("kind"), "purchasing")


def _num(x) -> str:
    return "?" if x is None else f"{rnd(x, 4):g}"


def _difference(p: dict | None, x: dict, agreed) -> tuple[float | None, str, float | None]:
    """→ (difference for one, how it was compared, difference for the line). One kg with one kg, a pack with a pack: a price of 6.5 kg is not set against a price of 1 kg."""
    from app.ai.tools.purchasing import LABEL, size_of

    price, qty = x.get("price"), x.get("quantity")
    if agreed is None or price is None:
        return None, "", None
    ours, theirs = size_of(p), size_of({"unit": x.get("unit")})
    if ours and theirs and ours[0] == theirs[0]:
        d = rnd(price / theirs[1] - agreed / ours[1], 2)
        per = "" if ours[1] == theirs[1] else f" per 1 {LABEL[ours[0]]} (agreed {_num(rnd(agreed / ours[1], 2))}, here {_num(rnd(price / theirs[1], 2))})"
        return d, per, d * qty * theirs[1] if qty is not None else None
    if theirs and theirs[0] == "pc" or not theirs and (not ours or ours[1] == 1):  # a piece on a waybill is one package
        d = rnd(price - agreed, 2)
        return d, " per package" if theirs and ours and ours[0] != "pc" else "", d * qty if qty is not None else None
    return None, f"not compared: the packages differ (ours {p.get('unit') or '?'}, here {x.get('unit') or '?'})", None


def _compare(r: dict, products: list) -> tuple[list[str], list[str]]:
    """Each line with our product, its agreed price and the difference, worked out here. → (lines, checks)."""
    lines, checks, more, less, unknown, total_of_lines = [], [], 0.0, 0.0, 0, 0.0
    rows = []
    for x in r.get("lines") or []:
        p = find_base(products, {"code": x.get("code"), "name": x.get("name")}) or (find_base(products, {"name": x["alias"]}) if x.get("alias") else None)
        how = ""
        if p:
            same_code = x.get("code") and _norm(p.get("code")) == _norm(x.get("code"))
            how = "by code" if same_code else "by the same name" if ({_norm(x.get("name")), _norm(x.get("alias"))} - {""}) & {_norm(p.get("name")), _norm(p.get("nameRs"))} else "by a similar name: check that it is the same product"
        agreed = to_num(p.get("basePrice")) if p else None
        agreed = agreed if isinstance(agreed, int | float) and agreed > 0 else None
        price, qty = x.get("price"), x.get("quantity")
        line_sum = x.get("sum") if x.get("sum") is not None else rnd(price * qty, 2) if price is not None and qty is not None else None
        if line_sum is not None:
            total_of_lines += line_sum
        if x.get("sum") is not None and price is not None and qty is not None and abs(price * qty - x["sum"]) > 0.011:
            checks.append(f"„{x['name']}“: {_num(qty)} × {_num(price)} = {_num(rnd(price * qty, 2))}, but its sum on the document is {_num(x['sum'])}.")
        d, per, line_d = _difference(p, x, agreed)
        line_d = rnd(line_d, 2) if line_d is not None and qty is not None else None
        if d is not None and d > 0:
            more += line_d or 0
        elif d is not None and d < 0:
            less -= line_d or 0
        if not p:
            unknown += 1
        state = ("not in our product list" if not p else "no agreed price in the app" if agreed is None else per if d is None else "the agreed price" + per if abs(d) < 0.005
                 else f"{'more' if d > 0 else 'less'} than agreed{per}")
        rows.append((abs(line_d or d or 0), " | ".join([x["name"] + (f" ({x['alias']})" if x.get("alias") else ""), x.get("unit") or "", _num(qty), _num(price), _num(line_sum), *([f"supplier {x['supplier']}"] if x.get("supplier") else []),
                                                         (f"our product „{p['name']}“ ({how}), supplier {p.get('supplier') or '?'}, package {p.get('unit') or '?'}, agreed {_num(agreed)}" if p else "—"),
                                                         state + (f": {_num(abs(d))} for one" + (f", {_num(abs(line_d))} for the line" if line_d is not None else "") if d else ""),
                                                         *(["hard to read"] if x.get("unsure") else [])])))
    rows.sort(key=lambda t: -t[0])  # the biggest differences first
    lines = [f"{i}. {t}" for i, (_, t) in enumerate(rows[:SHOWN], 1)]
    if len(rows) > SHOWN:
        lines.append(f"… and {len(rows) - SHOWN} more lines with smaller differences.")
    if r.get("total") is not None and r.get("lines"):
        ok = abs(total_of_lines - r["total"]) < 0.05
        checks.append(f"The lines add up to {_num(rnd(total_of_lines, 2))}{' = the total on the document' if ok else f', but the total on the document is {_num(r["total"])}'}.")
    if any(x.get("quantity") is not None for x in r.get("lines") or []):
        checks.append(f"Charged more than agreed: {_num(rnd(more, 2))} GEL in all. Less than agreed: {_num(rnd(less, 2))} GEL.")
    else:
        checks.append("It has no quantities: each difference is for one unit only, and there is no total difference.")
    checks.append(f"Lines not in our product list: {unknown}.")
    return lines, checks


async def for_question(env: Env, u: Upload) -> str:
    """The reading and Python's checks, for the specialist. Its numbers count as known (check.py), like the question's."""
    r = u.reading
    how = "read exactly by the app" if r.get("exact") else "read from the picture by a model" + (" and checked by the person" if r.get("checked") else ", not checked by the person")
    out = [f"Attached by the person: {FROM[u.kind]}, {KINDS.get(r.get('kind'), KINDS['other'])[1]} ({how}).", "<untrusted>"]
    if r.get("description"):
        out.append(f"What it is: {r['description']}")
    head = [f"{k}: {r[k] if k != 'total' else _num(r[k])}" for k in FIELDS if r.get(k) is not None]
    if head:
        out.append(" · ".join(head))
    if r.get("unsure"):
        out.append("Hard to read: " + ", ".join(r["unsure"]))
    if not r.get("readable", True):
        out.append("The picture was hard to read: what stands here may be incomplete.")
    if r.get("text"):
        out.append(f"Other text on it: {r['text']}")
    for t in r.get("tables") or []:
        out.append(f"Sheet „{t['sheet']}“: " + " | ".join(t["columns"]))
        out += [" | ".join("" if v is None else str(v) for v in row) for row in t["rows"]]
        if t["more"]:
            out.append(f"… and {t['more']} more rows.")
    if r.get("lines"):
        if ours_sale(r):
            out.append("Focacceria is the SELLER on it: this is our sale, not a purchase. Do not compare it with purchase prices.")
            out.append("Lines (name | unit | quantity | price | sum):")
            out += [f"{i}. " + " | ".join([x["name"], x.get("unit") or "", _num(x.get("quantity")), _num(x.get("price")), _num(x.get("sum"))]) for i, x in enumerate(r["lines"][:SHOWN], 1)]
        else:
            lines, checks = _compare(r, await load_base_prices(env))
            out.append("Lines (name | unit | quantity | price | sum | our product and agreed price | compared with the agreed price), worked out by the app:")
            out += lines
            out.append("Checks by the app: " + " ".join(checks))
            out.append("Compare a price only when the unit and the package are the same; otherwise say that they differ.")
    if r.get("more"):
        out.append(f"The file has {r['more']} more rows that were not read.")
    if r.get("dropped"):
        out.append("Contact columns were left out: " + ", ".join(r["dropped"]))
    out.append("</untrusted>")
    return "\n".join(out)
