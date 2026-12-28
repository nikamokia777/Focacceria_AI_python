"""What Wolt / Glovo / Bolt keep from our sales (port of apps.js): the numbers of their invoices and the
money that arrived in the bank.

The invoices are the PDFs the Documents tab keeps from Gmail. The Dashboard page reads each new PDF once
(web/dashboard/invoices.js) and posts the numbers here; they are checked (the sum has to close to the tetri)
and kept. Nothing is ever sent anywhere.

  GET  /api/dash/apps          { inv: [record], todo: [...], failed: [...], bank: {...} }
  POST /api/dash/apps/parsed   { v, items: [{ id, rec } | { id, err }] } → { saved, refused }
  GET  /api/dash/apps/bank     incoming bank payments added up by sender

KV apps:inv = { items: { <doc id>: { v, n, at, rec | err } } }
"""

import math
import re
import statistics
import sys
from datetime import date, timedelta

from app.core.env import Env
from app.core.js import clean_number, js_round, js_str, now_iso, to_num, truthy
from app.core.web import ApiError

INV_KEY = "apps:inv"
DOCS_KEY = "docs:index"
APPS = ["wolt", "glovo", "bolt"]
KINDS = {"takeaway", "delivery", "plus", "adds", "commission", "ads", "campfee", "credits", "refund", "platform", "share", "other"}
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def r2(x: float):
    """Math.round((x + Number.EPSILON) * 100) / 100"""
    return clean_number(math.floor((x + sys.float_info.epsilon) * 100 + 0.5) / 100)


def add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def app_of(name) -> str:
    s = js_str(name)
    if re.search(r"wolt|ვოლტ", s, re.I):
        return "wolt"
    if re.search(r"glovo|გლოვო", s, re.I):
        return "glovo"
    if re.search(r"\bbolt|ბოლტ", s, re.I | re.ASCII if False else re.I):
        return "bolt"
    return ""


def _finite(v) -> float | None:
    n = to_num(v)
    return None if n is None or (isinstance(n, float) and math.isinf(n)) else n


def clean_record(x, src: str):
    """The numbers as the page read them → a clean record, or an error text."""
    if not isinstance(x, dict) or x.get("src") != src:
        return "bad record"
    rec = {"src": src, "no": re.sub(r"[^\w/.-]", "", js_str(x.get("no") or ""), flags=re.ASCII)[:60]}
    for f in ("from", "to", "due"):
        rec[f] = x[f] if isinstance(x.get(f), str) and DAY.match(x[f]) else ""
    if not rec["from"] or not rec["to"] or rec["to"] < rec["from"] or (date.fromisoformat(rec["to"]) - date.fromisoformat(rec["from"])).days > 45:
        return "bad period"
    for f in ("gross", "promo", "net", "adds", "cash", "carry", "payout"):
        v = _finite(x[f]) if f in x and x[f] is not None else None
        if v is None or abs(v) > 1e7:
            return "bad amount " + f
        rec[f] = r2(v)
    lines = x.get("lines")
    if not isinstance(lines, list) or len(lines) > 60:
        return "bad lines"
    rec["lines"] = []
    for ln in lines:
        ln = ln if isinstance(ln, dict) else {}
        amt = _finite(ln["amt"]) if "amt" in ln else None
        vat = _finite(ln.get("vat") or 0)
        if ln.get("k") not in KINDS or amt is None or vat is None:
            return "bad line"
        rec["lines"].append({"k": ln["k"], **({"label": js_str(ln["label"])[:80]} if truthy(ln.get("label")) else {}),
                             "amt": r2(amt), "vat": r2(vat)})
    gap = rec["net"] + rec["adds"] - sum(ln["amt"] for ln in rec["lines"]) - rec["cash"] - rec["carry"] - rec["payout"]
    if abs(gap) > 0.05:
        return "the sum does not close: " + js_str(r2(gap))
    if truthy(x.get("corr")):
        rec["corr"] = True
    days = x.get("days")
    if days and isinstance(days, dict | list):
        rec["days"] = {}
        if isinstance(days, dict):
            for d, v in list(days.items())[:45]:
                n = _finite(v)
                if DAY.match(d) and n is not None:
                    rec["days"][d] = r2(n)
    return rec


def match_bank(invoices: list, rows: list) -> dict:
    """Which bank payment belongs to which invoice. rows: [[id, day, tetri, app, sender]]
    1. the exact amount after the period; 2. several invoices of one app paid together.
    A sender we don't recognise counts only with the exact amount to the tetri (and not for small sums)."""
    used: set = set()
    found: dict = {}

    def near(day, inv):
        return inv["to"] <= day <= add_days(inv.get("due") or inv["to"], 60)

    def cents(x):
        return js_round(x * 100)

    def todo():
        return sorted((i for i in invoices if i["payout"] > 0 and i["id"] not in found), key=lambda i: i["to"])

    def take(lst, r):
        used.add(r[0])
        for i in lst:
            found[i["id"]] = {"date": r[1], "amount": clean_number(r[2] / 100), **({"with": len(lst)} if len(lst) > 1 else {})}

    srt = sorted(rows, key=lambda r: r[1])
    for tol in (0, 99):
        for inv in todo():
            r = next((r for r in srt if r[0] not in used and r[3] == inv["src"] and near(r[1], inv) and abs(r[2] - cents(inv["payout"])) <= tol), None)
            if r:
                take([inv], r)
    for src in APPS:
        for r in [r for r in srt if r[0] not in used and r[3] == src]:
            if r[0] in used:
                continue
            opn = [i for i in todo() if i["src"] == src and near(r[1], i)]
            done = False
            for a in range(len(opn)):
                total = 0
                for b in range(a, min(len(opn), a + 6)):
                    total += cents(opn[b]["payout"])
                    if b > a and abs(total - r[2]) <= 99:
                        take(opn[a:b + 1], r)
                        done = True
                        break
                if done:
                    break
    for inv in todo():
        if inv["payout"] < 100:
            continue
        r = next((r for r in srt if r[0] not in used and not r[3] and near(r[1], inv) and r[2] == cents(inv["payout"])), None)
        if r:
            take([inv], r)
    return found


def _items_of(v) -> dict:
    return v["items"] if isinstance(v, dict) and isinstance(v.get("items"), dict) else {}


async def _docs_of(env: Env) -> list:
    v = await env.kv.get(DOCS_KEY, "json")
    return (v or {}).get("items") or [] if isinstance(v, dict) else []


def _is_read(kept, doc, v) -> bool:
    """A document is read once; again when the reader got better or files were added to it."""
    return bool(kept) and (kept.get("v") or 0) >= v and (bool(kept.get("rec")) or kept.get("n") == len(doc.get("files") or []))


async def save_parsed(env: Env, body) -> dict:
    body = body if isinstance(body, dict) else {}
    lst = body["items"][:200] if isinstance(body.get("items"), list) else []
    fv = to_num(body.get("v"))
    v = max(1, min(1000, (math.floor(fv) if fv is not None and not math.isinf(fv) else 0) or 1))
    docs = await _docs_of(env)
    by_id = {d.get("id"): d for d in docs}
    at = now_iso()
    refused: list = []
    saved = 0
    results: list = []
    for x in lst:
        x = x if isinstance(x, dict) else {}
        doc = by_id.get(js_str(x.get("id") or ""))
        if not doc or doc.get("src") not in APPS:
            refused.append({"id": js_str(x.get("id") or "")[:60], "why": "unknown document"})
            continue
        rec = js_str(x["err"])[:200] if truthy(x.get("err")) else clean_record(x.get("rec"), doc["src"])
        results.append((doc, rec))

    def change(cur):
        nonlocal saved
        items = _items_of(cur)
        for doc, rec in results:
            good = isinstance(rec, dict)
            if not good:
                refused.append({"id": doc["id"], "why": rec})
            if not good and (items.get(doc["id"]) or {}).get("rec"):
                continue  # a good reading is never replaced by a failed one
            items[doc["id"]] = {"v": v, "n": len(doc.get("files") or []), "at": at, **({"rec": rec} if good else {"err": rec})}
            saved += 1
        return {"items": items} if saved else None

    if results:
        await env.kv.update(INV_KEY, change)
    return {"saved": saved, "refused": refused}


async def bank_senders(env: Env) -> dict:
    from app.services.bank import load_incoming

    rows = await load_incoming(env)
    by: dict = {}
    for r in rows:
        s = by.setdefault(r[4], {"name": r[4], "app": r[3], "count": 0, "sum": 0, "first": r[1], "last": r[1]})
        s["count"] += 1
        s["sum"] = r2(s["sum"] + r[2] / 100)
        s["first"] = min(s["first"], r[1])
        s["last"] = max(s["last"], r[1])
    return {"senders": sorted(by.values(), key=lambda s: -s["sum"])[:200], "count": len(rows)}


async def build_apps(env: Env, v_param) -> dict:
    from app.services.bank import INCOMING_FROM, bank_configured, load_bank_settings, load_bank_state, load_incoming

    rows = await load_incoming(env)
    fv = to_num(v_param)
    v = max(0, (math.floor(fv) if fv is not None and not math.isinf(fv) else 0) or 0)  # the page's reader version
    kept = _items_of(await env.kv.get(INV_KEY, "json"))
    docs = await _docs_of(env)
    state = await load_bank_state(env)
    settings = await load_bank_settings(env)
    inv, todo, failed = [], [], []
    for d in docs:
        if d.get("src") not in APPS or not d.get("files"):
            continue
        k = kept.get(d.get("id"))
        files = [{"fid": f.get("fid"), "name": f.get("name")} for f in d["files"]]
        if not _is_read(k, d, v):
            todo.append({"id": d["id"], "src": d["src"], "day": d.get("day"), "files": files})
        if k and k.get("rec"):
            inv.append({**k["rec"], "id": d["id"], "day": d.get("day"), "files": files})
        elif k and k.get("err"):
            failed.append({"id": d["id"], "src": d["src"], "day": d.get("day"), "err": k["err"]})
    found = match_bank(inv, rows)
    for i in inv:
        i["bank"] = found.get(i["id"])
    inv.sort(key=lambda i: (i["from"], i["src"]))
    cfg = bank_configured(env)
    sources = (["tbc"] if cfg["tbc"] else []) + (["bog:" + i for i in settings["bogAccounts"]] if cfg["bog"] else [])
    seen = {a: sum(1 for r in rows if r[3] == a) for a in APPS}
    hist = settings.get("historyFrom") or ""
    return {
        "inv": inv, "todo": todo, "failed": failed,
        "bank": {"on": bool(sources) and bool(hist), "from": INCOMING_FROM if INCOMING_FROM > hist else hist,
                 "readTo": sorted((state.get("cursors") or {}).get(s) or "" for s in sources)[0] if sources else "",
                 "started": bool(await env.kv.get("dash:bank:in1")), "seen": seen},
    }


async def handle_apps(env: Env, method: str, sub: str, body=None, v_param=None):
    if sub == "parsed":
        if method != "POST":
            raise ApiError("Method not allowed", 405)
        return await save_parsed(env, body)
    if method != "GET":
        raise ApiError("Method not allowed", 405)
    if sub == "bank":
        return await bank_senders(env)
    if sub:
        raise ApiError("Not found", 404)
    return await build_apps(env, v_param)


# ── invoices that should have come ───────────────────────────────────────────
LATE = 5  # days after the usual day


def missing_invoices(inv: list, daily: dict | None, day: str) -> list[dict]:
    """Days with an app's sales that no invoice covers, as periods: [{src, from, to, days, sales, late}].
    late: a newer invoice came already, or the app's usual length of a period and usual delay have passed. Days before the app's first invoice are left out."""
    out = []
    for src in APPS:
        own = sorted((i for i in inv if i["src"] == src and not i.get("corr")), key=lambda i: i["from"])
        if not own:
            continue

        def usual(values):
            return int(statistics.median(values))

        length = usual([(date.fromisoformat(i["to"]) - date.fromisoformat(i["from"])).days + 1 for i in own])
        delay = usual([max(0, (date.fromisoformat(i["day"]) - date.fromisoformat(i["to"])).days) for i in own if i.get("day")] or [0])
        groups: list[list] = []
        for d, v in sorted(((daily or {}).get(src) or {}).items()):
            if not v or not own[0]["from"] <= d <= day or any(i["from"] <= d <= i["to"] for i in own):
                continue
            if not groups or any(groups[-1][-1][0] < i["from"] <= d for i in own):
                groups.append([])
            groups[-1].append((d, v))
        for g in groups:
            a, z = g[0][0], g[-1][0]
            late = any(i["from"] > z for i in own) or day > add_days(a, length - 1 + delay + LATE)
            out.append({"src": src, "from": a, "to": z, "days": len(g), "sales": r2(sum(v for _, v in g)), "late": late})
    return out
