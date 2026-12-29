"""MyStorage: our own count of the warehouse (PriceCheck → საწყობი → MyStorage). Port of mystorage.js.

  MyStorage = what was counted at the start (the first Excel stocktake)
            + waybills approved in Telegram since then
            + bazaar purchases written in Telegram („მივიღეთ:“, confirmed with ✅)
            + semi-finished goods cooked („მოვამზადეთ:“, ✅) − the ingredients their recipe used
            − what Syrve's sales took out by recipe (TRANSACTIONS „SESSION_WRITEOFF“)
            − Syrve write-off acts (TRANSACTIONS „WRITEOFF“)
            ± hand edits on the website

Times are day boundaries: a stocktake counted "before opening" on D starts at D 00:00, one counted "after closing"
on D at D+1 00:00. Approvals, Telegram entries and edits carry their own restaurant-time stamp ("YYYY-MM-DDTHH:MM").

Storage keys (same as before): my:state · my:wb · my:takes · my:tg · my:file:<takeId> · my:alias · my:shelf ·
dash:cache:myout2:<from>:<to>
"""

import asyncio
import base64
import re
import secrets
from datetime import date, timedelta
from functools import cmp_to_key

from app.core.clock import shifted_now, tz_offset
from app.core.env import Env
from app.core.js import js_round, js_str, locale_cmp, parse_iso, rnd, to_num
from app.integrations.rsge import normalize_waybill_number
from app.integrations.syrve import with_syrve, xml_records
from app.services.menu import load_base, syrve_costs, unit_cost
from app.services.orders import LETTER, match_product, norm_name
from app.services.semi import load_semi_base
from app.services.stockrs import FACTOR_KEY, convert, fam_of, matcher, prods_of, rs_unit_label
from app.services.store import load_log
from app.services.syrve_reports import cached, err_text, local_date

STATE_KEY = "my:state"
WB_KEY = "my:wb"
TAKES_KEY = "my:takes"
TG_KEY = "my:tg"
ALIAS_KEY = "my:alias"
SHELF_KEY = "my:shelf"
FILE_KEY = "my:file:"
MAX_TAKES = 24
MAX_EDITS = 200  # per item
COST_BUDGET = 10  # Syrve cost-price reports per page load (fallback prices for cooked batches)
MAX_FILE_B64 = 4 * 1024 * 1024  # ~3 MB of Excel
UNIT_IDS = {"ცალი": "1", "კგ": "2", "გრ": "3", "ლ": "4", "ტ": "5"}


class MyError(Exception):
    """One of the known answers (bad_day, no_rows, not_found …) that the page shows as a message."""


def _num(v) -> float:
    return to_num(js_str("" if v is None else v).replace(",", ".", 1)) or 0


def r3(n):
    return rnd(n, 3)


def r2(n):
    return rnd(n, 2)


def _eq(a, b) -> bool:
    return abs(a - b) < 0.0005


def add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def is_day(v) -> bool:
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def now_stamp(env: Env) -> str:
    return shifted_now(env).strftime("%Y-%m-%dT%H:%M")


def to_local(env: Env, iso) -> str:
    dt = parse_iso(iso or "")
    if dt is None:
        return now_stamp(env)
    return (dt + timedelta(hours=tz_offset(env))).strftime("%Y-%m-%dT%H:%M")


def iso_day(s) -> str:
    """Syrve OLAP days come as "2026-11-18…" or "18.11.2026…"."""
    s = js_str(s or "")
    m = re.match(r"(\d{2})\.(\d{2})\.(\d{4})", s)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else s[:10]


def _short_id() -> str:
    return secrets.token_hex(4)


# ── stored data ──────────────────────────────────────────────────────────────
def _state(s) -> dict:
    s = s if isinstance(s, dict) else {}
    return {"t0": s.get("t0") or "", "base": s.get("base") or {}, "edits": s.get("edits") or {}}


async def load_state(env: Env) -> dict:
    return _state(await env.kv.get(STATE_KEY, "json"))


async def save_state(env: Env, s: dict) -> None:
    await env.kv.put(STATE_KEY, s)


async def load_takes(env: Env) -> list:
    t = await env.kv.get(TAKES_KEY, "json")
    return t if isinstance(t, list) else []


async def save_takes(env: Env, t: list) -> None:
    for old in t[MAX_TAKES:]:  # the files of stocktakes that fall off the list go with them
        if old.get("hasFile"):
            await env.kv.delete(FILE_KEY + old["id"])
    await env.kv.put(TAKES_KEY, t[:MAX_TAKES])


def file_data(v) -> str | None:
    """base64 of the file as sent by the page → the cleaned string, or None when it isn't a usable file."""
    s = re.sub(r"\s+", "", v) if isinstance(v, str) else ""
    return s if s and len(s) <= MAX_FILE_B64 and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", s) else None


async def _save_file(env: Env, take: dict, name, data: str) -> None:
    await env.kv.put(FILE_KEY + take["id"], {"name": js_str(name or "")[:120] or "stocktake.xlsx", "data": data})
    take["hasFile"] = True


async def take_file(env: Env, tid) -> dict | None:
    f = await env.kv.get(FILE_KEY + js_str(tid or ""), "json")
    if not f or not f.get("data"):
        return None
    return {"name": f["name"], "bytes": base64.b64decode(f["data"] + "=" * (-len(f["data"]) % 4))}


def _tg(d) -> dict:
    d = d if isinstance(d, dict) else {}
    return {"buys": d.get("buys") or [], "cooks": d.get("cooks") or []}


async def load_tg(env: Env) -> dict:
    return _tg(await env.kv.get(TG_KEY, "json"))


async def load_aliases(env: Env) -> dict:
    return (await env.kv.get(ALIAS_KEY, "json")) or {}


async def load_shelf(env: Env) -> dict:
    return (await env.kv.get(SHELF_KEY, "json")) or {}


def waybill_number(v) -> str:
    return normalize_waybill_number(v) or js_str(v or "")


def once_per_number(items: dict) -> dict:
    """The same waybill can be sent to the bot twice and approved twice, but its goods came once: the first approval counts."""
    first: dict = {}
    for tok, wb in items.items():
        n = wb.get("n")
        if n and (n not in first or (js_str(wb.get("at")), tok) < (js_str(items[first[n]].get("at")), first[n])):
            first[n] = tok
    return {tok: wb for tok, wb in items.items() if not wb.get("n") or first[wb["n"]] == tok}


async def sync_approved(env: Env) -> dict:
    """Copies new approvals from the bot's log; a waybill no longer approved there is dropped. Each waybill number counts once."""
    log = await load_log(env)
    result: dict = {}

    def change(saved):
        before = dict((saved or {}).get("items") or {}) if isinstance(saved, dict) else {}
        items = dict(before)
        for r in log:
            if r.get("kind") != "waybill" or not r.get("token"):
                continue
            tok = r["token"]
            if r.get("status") != "approved":
                items.pop(tok, None)
            elif tok not in items:
                items[tok] = {"n": waybill_number(r.get("number")), "seller": r.get("seller") or "",
                              "tin": r.get("sellerTin") or "", "at": to_local(env, r.get("decidedAt") or r.get("createdAt")),
                              "lines": [[js_str(x.get("n") or ""), js_str(x.get("c") or ""), UNIT_IDS.get(js_str(x.get("u") or "").strip()) or "",
                                         _num(x.get("q")), js_round(_num(x.get("p")) * _num(x.get("q")) * 100) / 100] for x in r.get("rows") or []]}
        items = once_per_number(items)
        result["items"] = items
        return {"items": items} if items.keys() != before.keys() else None

    await env.kv.update(WB_KEY, change)
    return result["items"]


# ── approved waybill lines → storage items ───────────────────────────────────
def assign_waybills(items: list, cfg: dict, products: list, factors: dict, wbs: dict) -> tuple[dict, list]:
    """→ (per: {itemId: [line]}, unmatched: [line])"""
    p_by_id = {p["id"]: p for p in products}
    linked = []
    for it in items:
        for pid in prods_of(it["id"], (cfg.get("items") or {}).get(it["id"])):
            p = p_by_id.get(to_num(pid))
            if p:
                linked.append({"p": p, "item": it})
    find = matcher(linked)
    per: dict = {}
    unmatched = []
    for token, wb in wbs.items():
        for name, code, unit_id, qty, s in wb["lines"]:
            line = {"token": token, "n": wb["n"], "seller": wb["seller"], "at": wb["at"], "name": name, "code": code, "qty": qty,
                    "unit": rs_unit_label(unit_id) or "", "sum": s, "amt": None, "how": None}
            hit = find({"code": code, "name": name}, wb.get("tin"), wb["seller"]) if linked else None
            if not hit:
                unmatched.append(line)
                continue
            c = convert({"unitId": unit_id, "qty": qty}, hit["p"], fam_of(hit["item"]["unit"]), factors)
            line["amt"] = None if c["amt"] is None else r3(c["amt"])
            line["how"] = c["how"]
            line["pid"] = hit["p"]["id"]
            per.setdefault(hit["item"]["id"], []).append(line)
    for lst in per.values():
        lst.sort(key=lambda x: x["at"])
    unmatched.sort(key=lambda x: x["at"], reverse=True)
    return per, unmatched


# ── Syrve: sales and write-offs per item and day, dishes sold per day ────────
async def _olap_out(env: Env, frm: str, to: str) -> dict:
    async def work(get, post):
        stores = set()
        try:
            for s in xml_records(await get("/corporation/stores"), "corporateItemDto"):
                if s.get("name"):
                    stores.add(s["name"])
        except Exception:  # noqa: BLE001
            pass
        rng = {"filterType": "DateRange", "periodType": "CUSTOM", "from": frm, "to": add_days(to, 1), "includeLow": True, "includeHigh": False}
        r = await post("/v2/reports/olap", {"reportType": "TRANSACTIONS", "buildSummary": False,
                                            "groupByRowFields": ["Account.Name", "Product.Id", "TransactionType", "DateTime.Typed"],
                                            "aggregateFields": ["Amount"],
                                            "filters": {"DateTime.Typed": rng, "TransactionType": {"filterType": "IncludeValues", "values": ["SESSION_WRITEOFF", "WRITEOFF"]}}})
        by: dict = {}
        for row in r.get("data") or []:
            if not ((row.get("Account.Name") in stores) if stores else _num(row.get("Amount")) < 0):  # the store side carries what goes out
                continue
            pid = js_str(row.get("Product.Id") or "").lower()
            day = iso_day(row.get("DateTime.Typed"))
            if not pid or not day:
                continue
            x = by.setdefault(pid, {}).setdefault(day, [0, 0])
            x[1 if row.get("TransactionType") == "WRITEOFF" else 0] -= _num(row.get("Amount"))
        dish: dict = {}
        dish_error = ""
        try:  # dishes sold per day (the same SALES report as the Menu tab), for tracked semi-finished goods
            s = await post("/v2/reports/olap", {"reportType": "SALES", "buildSummary": False, "groupByRowFields": ["DishId", "OpenDate.Typed"],
                                                "aggregateFields": ["DishAmountInt"],
                                                "filters": {"OpenDate.Typed": rng, "OrderDeleted": {"filterType": "IncludeValues", "values": ["NOT_DELETED"]}}})
            for row in s.get("data") or []:
                pid, day, n = js_str(row.get("DishId") or "").lower(), iso_day(row.get("OpenDate.Typed")), _num(row.get("DishAmountInt"))
                if pid and day and n:
                    d = dish.setdefault(day, {})
                    d[pid] = (d.get(pid) or 0) + n
        except Exception as e:  # noqa: BLE001
            dish_error = err_text(e)
        return {"by": by, "dish": dish, "dishError": dish_error}

    return await with_syrve(env, work)


async def range_out(env: Env, frm: str, to: str, fresh: bool = False) -> dict:
    """Finished days are reused for 30 minutes (a write-off act can be typed in later), today for a minute."""
    today = local_date(env)
    to = min(to, today)
    by, dish = {}, {}
    dish_error = ""
    if not frm or frm > to:
        return {"by": by, "dish": dish, "dishError": dish_error}

    def merge(part):
        nonlocal dish_error
        for pid, days in part["by"].items():
            by.setdefault(pid, {}).update(days)
        dish.update(part.get("dish") or {})
        if part.get("dishError"):
            dish_error = part["dishError"]

    yesterday = add_days(today, -1)
    if frm <= yesterday:
        end = to if to < yesterday else yesterday
        merge(await cached(env, f"myout2:{frm}:{end}", 1800, fresh, lambda: _olap_out(env, frm, end)))
    if to == today:
        merge(await cached(env, f"myout2:{today}:{today}", 60, fresh, lambda: _olap_out(env, today, today)))
    return {"by": by, "dish": dish, "dishError": dish_error}


# ── semi-finished goods: recipes ─────────────────────────────────────────────
def _is_semi(base, pid) -> bool:
    return bool(base) and ((base.get("products") or {}).get(pid) or [None, None, None])[2] == "PREPARED"


def _has_recipe(base, pid) -> bool:
    return bool(base) and bool(((base.get("charts") or {}).get(pid) or {}).get("items"))


def _assembles(c) -> bool:
    """"write off the ingredients" (Syrve's ASSEMBLE); a card without a value counts as that too"""
    return re.search(r"DIRECT|PRODUCT", js_str((c or {}).get("writeoff") or ""), re.I) is None


def _syrve_leaves(base, pid, q, out, depth=0) -> dict:
    """What Syrve writes off for `q` of a product at a sale: ingredients all the way down."""
    c = base["charts"].get(pid)
    if depth < 8 and c and c["items"] and _assembles(c):
        for line in c["items"]:
            _syrve_leaves(base, line[0], (q * line[1]) / c["out"], out, depth + 1)
    else:
        out[pid] = (out.get(pid) or 0) + q
    return out


def semi_fix(base, dish_days, since: dict) -> dict:
    """Per item and day, what MyStorage takes out on top of Syrve because of tracked semi-finished goods."""
    fix: dict = {}
    if not base or not since:
        return fix

    def add(pid, day, q):
        x = fix.setdefault(pid, {})
        x[day] = (x.get(day) or 0) + q

    def walk(pid, q, day, depth):
        c = base["charts"].get(pid)
        if not c or depth > 8:
            return
        for line in c["items"]:
            cid, g = line[0], line[1]
            x = (q * g) / c["out"]
            if since.get(cid) and day >= since[cid]:
                add(cid, day, x)
                for leaf, lq in _syrve_leaves(base, cid, x, {}).items():
                    add(leaf, day, -lq)
            elif _is_semi(base, cid) and _has_recipe(base, cid):
                walk(cid, x, day, depth + 1)

    for day, dishes in (dish_days or {}).items():
        for d, n in dishes.items():
            walk(d, n, day, 0)
    return fix


def cook_uses(base, pid, qty, tracked: set) -> list:
    """What cooking `qty` of a semi-finished good takes from the warehouse (recipe gross amounts)."""
    uses: dict = {}

    def go(p, q, depth):
        c = base["charts"][p]
        for line in c["items"]:
            cid, g = line[0], line[1]
            x = (q * g) / c["out"]
            if cid not in tracked and depth < 8 and _is_semi(base, cid) and _has_recipe(base, cid):
                go(cid, x, depth + 1)
            else:
                uses[cid] = (uses.get(cid) or 0) + x

    if base and _has_recipe(base, pid):
        go(pid, qty, 0)
    return [[k, js_round(v * 1e6) / 1e6] for k, v in uses.items()]


def tracked_since(state: dict, tg: dict, base) -> dict:
    """The first day each semi-finished good is tracked: counted at the start, cooked, or edited by hand."""
    since: dict = {}
    if not state["t0"]:
        return since
    frm = state["t0"] + "T00:00"

    def mark(pid, at):
        if not _is_semi(base, pid) or at < frm:
            return
        d = at[:10]
        if not since.get(pid) or d < since[pid]:
            since[pid] = d

    for pid in state["base"]:
        mark(pid, frm)
    for c in tg["cooks"]:
        if c.get("item") and c.get("qty") is not None:
            mark(c["item"], c["at"])
    for pid, lst in state["edits"].items():
        for e in lst:
            mark(pid, e[0])
    return since


async def _semi_base_or_none(env: Env):
    try:
        return await load_semi_base(env)
    except Exception:  # noqa: BLE001
        return None


async def tracked_now(env: Env) -> set:
    state, tg, base = await asyncio.gather(load_state(env), load_tg(env), _semi_base_or_none(env))
    return set(tracked_since(state, tg, base))


# ── one item's amount ────────────────────────────────────────────────────────
def tg_per(tg: dict, fix: dict) -> dict:
    per: dict = {}

    def get(pid):
        return per.setdefault(pid, {"buys": [], "cooks": [], "uses": [], "fix": {}})

    for b in tg["buys"]:
        if b.get("item") and b.get("qty") is not None:
            get(b["item"])["buys"].append([b["at"], b["qty"]])
    for c in tg["cooks"]:
        if not c.get("item") or c.get("qty") is None:
            continue
        get(c["item"])["cooks"].append([c["at"], c["qty"]])
        for pid, q in c.get("uses") or []:
            get(pid)["uses"].append([c["at"], q])
    for pid, days in fix.items():
        get(pid)["fix"] = days
    return per


def item_at(pid: str, state: dict, lines: list, out_days, B: str = "9999-12-31", x: dict | None = None) -> dict:  # noqa: N803
    """MyStorage of one item at boundary B (exclusive; "9999-12-31" = now)."""
    t0 = state["t0"]
    frm, lim = t0 + "T00:00", B + "T00:00"

    def inside(at):
        return frm <= at < lim

    in_q, warn, last_in = 0, 0, None
    for ln in lines:
        if not inside(ln["at"]):
            continue
        if ln["amt"] is None:
            warn += 1
            continue
        in_q += ln["amt"]
        last_in = {"at": ln["at"], "amt": ln["amt"], "n": ln["n"]}
    x = x or {}
    buy = cook = used = 0
    for at, q in x.get("buys") or []:
        if inside(at):
            buy += q
            if not last_in or at >= last_in["at"]:
                last_in = {"at": at, "amt": q, "n": ""}
    for at, q in x.get("cooks") or []:
        if inside(at):
            cook += q
    for at, q in x.get("uses") or []:
        if inside(at):
            used += q
    sale = wo = 0
    for d, (s, w) in (out_days or {}).items():
        if t0 <= d < B:
            sale += s
            wo += w
    for d, q in (x.get("fix") or {}).items():
        if t0 <= d < B:
            sale += q
    edits = [e for e in state["edits"].get(pid) or [] if inside(e[0])]
    edit = 0
    for e in edits:
        edit += e[1]
    base = state["base"].get(pid)
    tracked = base is not None or len(edits) > 0 or last_in is not None or any(inside(at) for at, _ in x.get("cooks") or [])
    raw = (base or 0) + in_q + buy + cook - used - sale - wo + edit
    return {"tracked": tracked, "my": r3(raw) if tracked else None, "raw": raw, "base": base, "in": r3(in_q), "buy": r3(buy),
            "cook": r3(cook - used), "sale": r3(sale), "wo": r3(wo), "edit": r3(edit), "warn": warn, "lastIn": last_in}


async def _inputs(env: Env, ctx: dict, out_to: str, fresh: bool = False) -> dict:
    """Everything MyStorage needs, with Syrve read up to `out_to`."""
    state, wbs, factors, tg = await asyncio.gather(load_state(env), sync_approved(env), env.kv.get(FACTOR_KEY, "json"), load_tg(env))
    per, unmatched = assign_waybills(ctx["items"], ctx["cfg"], ctx["products"], factors or {}, wbs)
    out, error, base = {"by": {}, "dish": {}, "dishError": ""}, "", None
    if state["t0"]:
        try:
            out = await range_out(env, state["t0"], out_to, fresh)
        except Exception as e:  # noqa: BLE001
            error = err_text(e)
    if tg["cooks"] or state["base"] or state["edits"]:
        try:
            base = await load_semi_base(env)
        except Exception as e:  # noqa: BLE001
            error = error or err_text(e)
    since = tracked_since(state, tg, base)
    fix = semi_fix(base, out["dish"], since) if since else {}
    return {"state": state, "per": per, "unmatched": unmatched, "out": out, "tg": tg, "x": tg_per(tg, fix), "since": since,
            "error": error or (out.get("dishError") if since else "")}


async def build_my(env: Env, items: list, cfg: dict, products: list, fresh: bool = False) -> dict:
    """Everything the Storage list needs: { info, byId: { itemId: item_at(...) } }"""
    inp = await _inputs(env, {"items": items, "cfg": cfg, "products": products}, local_date(env), fresh)
    state = inp["state"]
    info = {"t0": state["t0"], "unmatched": sum(1 for ln in inp["unmatched"] if not state["t0"] or ln["at"] >= state["t0"] + "T00:00"), "error": inp["error"]}
    by_id: dict = {}
    if not state["t0"]:
        return {"info": info, "byId": by_id}
    shelf = await load_shelf(env)
    for it in items:
        m = item_at(it["id"], state, inp["per"].get(it["id"]) or [], inp["out"]["by"].get(it["id"]), "9999-12-31", inp["x"].get(it["id"]))
        if inp["since"].get(it["id"]):
            m["semi"] = True
            m["exp"] = _oldest_expiry([c for c in inp["tg"]["cooks"] if c.get("item") == it["id"]], m["my"], shelf.get(it["id"]))
        by_id[it["id"]] = m
    info["tracked"] = sum(1 for v in by_id.values() if v["tracked"])
    info["unlinkedTg"] = sum(1 for e in inp["tg"]["buys"] + inp["tg"]["cooks"]
                             if (not e.get("item") or e.get("qty") is None) and (not state["t0"] or e["at"] >= state["t0"] + "T00:00"))
    return {"info": info, "byId": by_id}


def _expiry_of(c: dict, shelf_now) -> str | None:
    """The expiry of a batch: cooked day + shelf life (the one in force when it was cooked, else today's)."""
    d = c["shelf"] if c.get("shelf") is not None else shelf_now
    if d is None or d == "":
        return None
    n = to_num(d)
    return None if n is None else add_days(c["at"][:10], int(n))


def _oldest_expiry(cooks: list, amount, shelf_now) -> str | None:
    """The oldest batch still in stock if the oldest are used first: the newest batches that make up `amount`."""
    if amount is None or amount <= 0:
        return None
    left, last = amount, None
    for c in sorted([c for c in cooks if (c.get("qty") or 0) > 0], key=lambda c: c["at"], reverse=True):
        last = c
        left -= c["qty"]
        if left <= 1e-9:
            break
    return _expiry_of(last, shelf_now) if last else None


# ── hand edits ───────────────────────────────────────────────────────────────
async def add_edit(env: Env, pid: str, delta: float, frm, to, note: str = "") -> None:
    """delta on top of the computed amount; frm / to = MyStorage before and after (for History)."""
    now = now_stamp(env)

    def change(s):
        state = _state(s)
        if not state["t0"]:
            raise MyError("no_start")
        t0s = state["t0"] + "T00:00"
        lst = state["edits"].get(pid) or []
        lst.append([t0s if now < t0s else now, r3(delta), None if frm is None else r3(frm), r3(to), js_str(note)[:80]])
        state["edits"][pid] = lst[-MAX_EDITS:]
        return state

    await env.kv.update(STATE_KEY, change)


# ── stocktakes ───────────────────────────────────────────────────────────────
def norm_text(s) -> str:
    return re.sub(r"[\W_]+", " ", js_str(s or "").lower()).strip()


async def import_take(env: Env, body: dict, syrve_at, ctx: dict) -> dict:
    """body: { day, mode: "open" | "close", file, data?, rows: [{ id?, name?, counted }] }"""
    today = local_date(env)
    day = js_str(body.get("day") or "")
    if not is_day(day) or day > today:
        raise MyError("bad_day")
    mode = "close" if body.get("mode") == "close" else "open"
    B = add_days(day, 1) if mode == "close" else day  # noqa: N806
    state = await load_state(env)
    if state["t0"] and B < state["t0"]:
        raise MyError("before_start")
    syrve = await syrve_at(B)
    by_id, by_name = {}, {}
    for p in syrve["products"]:
        by_id[p[0]] = p
        by_name.setdefault(norm_text(p[1]), p)
    counted: dict = {}
    miss = []
    for r in (body.get("rows") if isinstance(body.get("rows"), list) else [])[:3000]:
        r = r if isinstance(r, dict) else {}
        raw = js_str("" if r.get("counted") is None else r["counted"]).strip()
        if raw == "":
            continue  # not counted
        v = to_num(raw.replace(",", ".", 1))
        p = by_id.get(js_str(r.get("id") or "").strip().lower()) or by_name.get(norm_text(r.get("name")))
        if not p or v is None or v in (float("inf"), float("-inf")):
            miss.append(js_str(r.get("name") or r.get("id") or "")[:80])
            continue
        counted[p[0]] = r3(v)
    if not counted:
        raise MyError("no_rows")
    first = not state["t0"]

    def my_at(_pid):
        return None

    if not first:
        inp = await _inputs(env, ctx, add_days(B, -1))
        if inp["error"]:  # without Syrve's sales MyStorage is too high, and the stocktake would keep that number (task 0.7)
            raise MyError("syrve_missing")

        def my_at(pid):  # noqa: F811
            return item_at(pid, state, inp["per"].get(pid) or [], inp["out"]["by"].get(pid), B, inp["x"].get(pid))["my"]

    rows = []
    for pid, c in counted.items():
        p = by_id[pid]
        s = 0
        for v in (syrve["bal"].get(pid) or {}).values():
            s += v
        rows.append([pid, p[1], p[2], c, r3(s), my_at(pid)])
    rows.sort(key=cmp_to_key(lambda a, b: locale_cmp(a[1], b[1])))
    take = {"id": _short_id(), "at": now_stamp(env), "day": day, "mode": mode, "b": B, "file": js_str(body.get("file") or "")[:120], "first": first,
            "rows": rows, "miss": miss[:100], "done": {}}
    data = file_data(body.get("data"))
    if data:
        await _save_file(env, take, take["file"], data)
    if first:
        await save_state(env, {"t0": B, "base": counted, "edits": {}})
    takes = await load_takes(env)
    takes.insert(0, take)
    await save_takes(env, takes)
    return take


def take_lines(take: dict) -> list:
    """The mismatch lines of a stocktake: side "s" = against Syrve, "m" = against MyStorage."""
    out = []
    for pid, name, unit, counted, syrve, my in take["rows"]:
        if not _eq(counted, syrve):
            out.append({"side": "s", "id": pid, "name": name, "unit": unit, "counted": counted, "other": syrve, "diff": r3(counted - syrve),
                        "done": take["done"].get(f"s:{pid}") or ""})
        if my is not None and not _eq(counted, my):
            out.append({"side": "m", "id": pid, "name": name, "unit": unit, "counted": counted, "other": my, "diff": r3(counted - my),
                        "done": take["done"].get(f"m:{pid}") or ""})
    return out


async def take_action(env: Env, body: dict, current_my) -> None:
    """confirm · fix (MyStorage gets the counted amount) · delete (only the newest) · file (keep the Excel file)."""
    takes = await load_takes(env)
    take = next((t for t in takes if t["id"] == body.get("take")), None)
    if not take:
        raise MyError("not_found")
    stamp = now_stamp(env)
    action = body.get("action")
    if action == "confirm":
        side = "m" if body.get("side") == "m" else "s"
        for pid in body.get("ids") if isinstance(body.get("ids"), list) else []:
            if any(r[0] == pid for r in take["rows"]):
                take["done"][f"{side}:{pid}"] = stamp
    elif action == "fix":
        row = next((r for r in take["rows"] if r[0] == body.get("id")), None)
        if not row or row[5] is None:
            raise MyError("not_found")
        delta = r3(row[3] - row[5])
        now = await current_my(row[0])
        if delta:
            await add_edit(env, row[0], delta, now, delta if now is None else now + delta, f"= {take['day']}")
        take["done"][f"m:{row[0]}"] = stamp
    elif action == "delete":
        if takes[0]["id"] != take["id"]:
            raise MyError("not_latest")
        takes.pop(0)
        if take.get("first"):
            await save_state(env, {"t0": "", "base": {}, "edits": {}})
        if take.get("hasFile"):
            await env.kv.delete(FILE_KEY + take["id"])
        await save_takes(env, takes)
        return
    elif action == "file":
        data = file_data(body.get("data"))
        if not data:
            raise MyError("bad_file")
        await _save_file(env, take, body.get("name") or take["file"], data)
        if not take["file"]:
            take["file"] = js_str(body.get("name") or "")[:120]
    else:
        raise MyError("bad_action")
    await save_takes(env, takes)


# ── the MyStorage tab: stocktakes, History, waybill lines nobody links ───────
async def my_overview(env: Env, ctx: dict) -> dict:
    state, takes, wbs, factors = await asyncio.gather(load_state(env), load_takes(env), sync_approved(env), env.kv.get(FACTOR_KEY, "json"))
    _, unmatched = assign_waybills(ctx["items"], ctx["cfg"], ctx["products"], factors or {}, wbs)
    names = {it["id"]: [it["name"], it["unit"]] for it in ctx["items"]}
    edits = []
    for pid, lst in state["edits"].items():
        for at, delta, frm, to, note in lst:
            n = names.get(pid)
            edits.append({"id": pid, "name": n[0] if n else pid, "unit": n[1] if n else "", "at": at, "delta": delta, "from": frm, "to": to, "note": note})
    edits.sort(key=lambda e: e["at"], reverse=True)
    return {
        "t0": state["t0"], "today": local_date(env),
        "takes": [{"id": t["id"], "at": t["at"], "day": t["day"], "mode": t["mode"], "file": t["file"], "hasFile": bool(t.get("hasFile")),
                   "first": t["first"], "count": len(t["rows"]), "miss": t["miss"], "lines": take_lines(t)} for t in takes],
        "edits": edits[:300],
        "unmatched": [ln for ln in unmatched if not state["t0"] or ln["at"] >= state["t0"] + "T00:00"][:100],
    }


async def my_item(env: Env, pid: str, frm: str, to: str, ctx: dict) -> dict:
    """One item's movements in [frm, to] (days, inclusive), oldest first, with the amount before and after."""
    it = next((x for x in ctx["items"] if x["id"] == pid), None)
    if not it:
        raise MyError("not_found")
    today = local_date(env)
    inp = await _inputs(env, ctx, today)
    state, tg = inp["state"], inp["tg"]
    lines = inp["per"].get(pid) or []
    res = {"id": pid, "name": it["name"], "unit": it["unit"], "t0": state["t0"], "from": frm, "to": to, "moves": [],
           "prods": [to_num(x) for x in prods_of(pid, (ctx["cfg"].get("items") or {}).get(pid))]}
    if not state["t0"]:
        res["waiting"] = lines[-30:]
        return res
    frm = max(frm, state["t0"])
    to = min(to, today)
    res["from"], res["to"] = frm, to
    t0s = state["t0"] + "T00:00"
    names = {x["id"]: x["name"] for x in ctx["items"]}
    moves = []
    if pid in state["base"]:
        moves.append({"at": t0s, "kind": "start", "qty": state["base"][pid]})
    for ln in lines:
        if ln["at"] >= t0s:
            moves.append({"at": ln["at"], "kind": "in", "qty": ln["amt"], "n": ln["n"], "seller": ln["seller"], "name": ln["name"], "code": ln["code"],
                          "raw": ln["qty"], "rawUnit": ln["unit"], "how": ln["how"], "sum": ln["sum"]})
    for b in tg["buys"]:
        if b.get("item") == pid and b.get("qty") is not None and b["at"] >= t0s:
            moves.append({"at": b["at"], "kind": "buy", "qty": b["qty"], "by": b.get("by"), "name": b.get("name"), "raw": b.get("rawQty"),
                          "rawUnit": b.get("rawUnit"), "total": b.get("total")})
    for c in tg["cooks"]:
        if c.get("qty") is None or not c.get("item") or c["at"] < t0s:
            continue
        if c["item"] == pid:
            moves.append({"at": c["at"], "kind": "cook", "qty": c["qty"], "by": c.get("by"), "name": c.get("name")})
        for u, q in c.get("uses") or []:
            if u == pid:
                moves.append({"at": c["at"], "kind": "used", "qty": -r3(q), "exact": -q, "by": c.get("by"), "name": names.get(c["item"]) or c.get("name")})
    days, fix = inp["out"]["by"].get(pid) or {}, (inp["x"].get(pid) or {}).get("fix") or {}
    for d in dict.fromkeys([*days, *fix]):
        if d < state["t0"]:
            continue
        s, w = days.get(d) or [0, 0]
        f = fix.get(d) or 0
        if abs(s + f) > 1e-9:
            moves.append({"at": d + "T23:59", "kind": "sale", "qty": -r3(s + f), "exact": -(s + f), "semi": abs(f) > 1e-9})
        if abs(w) > 1e-9:
            moves.append({"at": d + "T23:58", "kind": "wo", "qty": -r3(w), "exact": -w})
    for at, delta, f, t, note in state["edits"].get(pid) or []:
        if at >= t0s:
            moves.append({"at": at, "kind": "edit", "qty": delta, "from": f, "to": t, "note": note})
    moves.sort(key=cmp_to_key(lambda a, b: locale_cmp(a["at"], b["at"])))
    run = 0
    for m in moves:
        m["before"] = r3(run)
        if m["qty"] is not None:
            run += m["exact"] if m.get("exact") is not None else m["qty"]
        m["after"] = r3(run)
        m.pop("exact", None)
    res["moves"] = [m for m in moves if frm <= m["at"][:10] <= to]
    return res


# ── Telegram: „მივიღეთ:“ (bazaar purchase) and „მოვამზადეთ:“ (cooked) messages ──
KINDS = [(re.compile(r"^(მივიღეთ|ვიყიდეთ|bought)(?=[\s:：.,-]|$)", re.I), "buy"), (re.compile(r"^(მოვამზადეთ|cooked)(?=[\s:：.,-]|$)", re.I), "cook")]
UNIT_WORDS = "კილოგრამი|კილო|კ\\.გ|კგ|kg|გრამი|გრ|gr|გ|g|ლარად|ლარის|ლარი|₾|gel|lari|მლ|ml|ლიტრი|ლ|lt|l|ცალი|ცალ|ც|pcs|pc|ქილა|ქილ|შეკვრა|შეკ|ბოთლი|პაკეტი|ყუთი"
CHUNK = re.compile(rf"(?<![\d.,])(\d+(?:[.,]\d+)?)(?![\d.,%])(?!\s*%)\s*({UNIT_WORDS})?(?!{LETTER})", re.I)
CURRENCY = re.compile(r"(₾|ლარი|ლარად|ლარის|gel|lari)", re.I)
UNITS = [(re.compile(r"(კგ|კ\.გ|კილო|კილოგრამი|kg)", re.I), "kg", 1, "კგ"), (re.compile(r"(გრ|გრამი|გ|g|gr)", re.I), "kg", 0.001, "გრ"),
         (re.compile(r"(ლ|ლიტრი|l|lt)", re.I), "l", 1, "ლ"), (re.compile(r"(მლ|ml)", re.I), "l", 0.001, "მლ"),
         (re.compile(r"(ც|ცალი|ცალ|pcs|pc)", re.I), "pc", 1, "ცალი")]


def unit_of(u) -> dict | None:
    u = u or ""
    for rx, fam, f, label in UNITS:
        if rx.fullmatch(u):
            return {"fam": fam, "f": f, "label": label}
    return {"fam": "", "f": 0, "label": u} if u else None


def my_kind(text) -> str | None:
    first = js_str(text or "").strip().split("\n")[0].strip()
    for rx, kind in KINDS:
        if rx.search(first):
            return kind
    return None


def parse_my_line(raw, kind: str) -> dict | None:
    """One line: name, amount (+ unit) and, for a purchase, the price paid for the line (₾ / ლარი, or the last number)."""
    line = re.sub(r"^\s*(?:[-•*·–—]+|\d+[.)](?=\s))\s*", "", js_str(raw)).strip()
    if not line:
        return None
    chunks = [{"n": to_num(m.group(1).replace(",", ".", 1)), "u": m.group(2) or "", "i": m.start(), "len": len(m.group(0))} for m in CHUNK.finditer(line)]
    price = None
    cur = next((k for k, c in enumerate(chunks) if CURRENCY.fullmatch(c["u"])), -1)
    if cur >= 0:
        price = chunks[cur]
    rest = [c for k, c in enumerate(chunks) if k != cur]
    if not price and kind == "buy" and len(rest) >= 2:
        price = rest.pop()
    q = rest[0] if rest else None
    name = line
    for c in sorted([c for c in (q, price) if c], key=lambda c: -c["i"]):
        name = name[:c["i"]] + " " + name[c["i"] + c["len"]:]
    name = re.sub(r"[-–—:=,;]+", " ", name)
    name = re.sub(r"(^|\s)[x×](?=\s|$)", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    if not re.search(LETTER, name):
        return None
    u = unit_of(q["u"]) if q else None
    return {"raw": line, "name": name, "qty": q["n"] if q else None, "unit": u["label"] if u else "", "fam": u["fam"] if u else "",
            "f": u["f"] if u else 0, "total": price["n"] if price else None}


def parse_my_message(text, kind_hint: str | None = None) -> dict | None:
    alls = [x.strip() for x in js_str(text or "").split("\n") if x.strip()]
    if not alls:
        return None
    kind = kind_hint
    for rx, k in KINDS:
        m = rx.search(alls[0])
        if m:
            kind = k
            alls[0] = re.sub(r"^[\s:：.,-]+", "", alls[0][len(m.group(0)):])
            break
    if not kind:
        return None
    lines = [p for p in (parse_my_line(x, kind) for x in [x for x in alls if x][:40]) if p]
    return {"kind": kind, "lines": lines}


def _clean(s) -> str:
    return re.sub(r"ნ\s*/\s*ფ", " ", js_str(s or "")).replace("*", " ")


def resolve_name(name, kind: str, items: list, aliases: dict) -> dict | None:
    """The storage item a written name means: a name linked on the website, else the closest name."""
    a = aliases.get(norm_name(name))
    if a:
        it = next((i for i in items if i["id"] == a), None)
        if it:
            return it
    cands = [{"name": _clean(it["name"]), "nameRs": it["name"], "it": it} for it in items]
    pref = [c for c in cands if (c["it"].get("semi") if kind == "cook" else not c["it"].get("semi"))]
    hit = match_product(pref, _clean(name)) or match_product(cands, _clean(name))
    return hit["it"] if hit else None


def to_item_qty(line: dict, item: dict):
    """A written amount in the item's unit (no unit written = the item's unit); None when it can't be converted."""
    if line.get("qty") is None or not (line["qty"] > 0):
        return None
    if not line.get("unit"):
        return line["qty"]
    fam = fam_of(item["unit"])
    return js_round(line["qty"] * line["f"] * 1e6) / 1e6 if line.get("fam") and line["fam"] == fam else None


async def resolve_message(env: Env, kind: str, lines: list, items: list) -> list:
    """Lines ready for the bot's summary: item, amount in its unit, price per unit and change since the previous purchase."""
    aliases, tg, shelf = await asyncio.gather(load_aliases(env), load_tg(env), load_shelf(env))
    today = local_date(env)
    out = []
    for ln in lines:
        it = resolve_name(ln["name"], kind, items, aliases)
        qty = to_item_qty(ln, it) if it else None
        r = {**ln, "item": it["id"] if it else None, "itemName": it["name"] if it else "", "itemUnit": it["unit"] if it else "", "itemQty": qty}
        if kind == "buy" and it and qty and ln.get("total"):
            r["unitPrice"] = r2(ln["total"] / qty)
            prev = sorted([b for b in tg["buys"] if b.get("item") == it["id"] and b.get("qty") and b.get("total")], key=lambda b: b["at"], reverse=True)
            if prev:
                r["prevPrice"] = r2(prev[0]["total"] / prev[0]["qty"])
        if kind == "cook" and it and it["id"] in shelf:
            r["exp"] = add_days(today, int(to_num(shelf[it["id"]]) or 0))
        out.append(r)
    return out


async def add_tg_entries(env: Env, kind: str, lines: list, by) -> None:
    """✅: the confirmed lines are kept; a cooked batch also fixes the ingredients it took (recipe × amount)."""
    at = now_stamp(env)
    base, tracked, shelf = None, set(), {}
    if kind == "cook":
        base, tracked, shelf = await asyncio.gather(_semi_base_or_none(env), tracked_now(env), load_shelf(env))
        for ln in lines:
            if ln.get("item") and ln.get("itemQty") is not None:
                tracked.add(ln["item"])  # cooked now = tracked from now
    entries = []
    for ln in lines:
        e = {"id": _short_id(), "at": at, "by": js_str(by or "")[:60], "name": ln["name"][:80], "rawQty": ln.get("qty"), "rawUnit": ln.get("unit"),
             "item": ln.get("item") or None, "qty": ln.get("itemQty")}
        if kind == "buy":
            e["total"] = ln.get("total")
        else:
            e["shelf"] = int(to_num(shelf[e["item"]]) or 0) if e["item"] and e["item"] in shelf else None
            e["uses"] = cook_uses(base, e["item"], e["qty"], tracked) if e["item"] and e["qty"] is not None and base else []
        entries.append(e)

    def change(d):
        tg = _tg(d)
        (tg["cooks"] if kind == "cook" else tg["buys"]).extend(entries)
        return tg

    await env.kv.update(TG_KEY, change)


# ── the website: purchases and cooked batches ────────────────────────────────
def _price_book(tg: dict, per: dict, cook_cost: dict):
    """Our latest price per unit of an item at a time: bazaar purchases, approved waybills, cooked batches."""
    book: dict = {}

    def add(pid, at, p, src):
        if p > 0 and p != float("inf"):
            book.setdefault(pid, []).append([at, p, src])

    for b in tg["buys"]:
        if b.get("item") and b.get("qty") and b.get("total"):
            add(b["item"], b["at"], b["total"] / b["qty"], "buy")
    for pid, lines in per.items():
        for ln in lines:
            if ln.get("amt") and ln.get("sum"):
                add(pid, ln["at"], ln["sum"] / ln["amt"], "wb")
    for pid, lst in cook_cost.items():
        for at, p in lst:
            add(pid, at, p, "cook")
    for lst in book.values():
        lst.sort(key=cmp_to_key(lambda a, b: locale_cmp(a[0], b[0])))

    def price(pid, at):
        hit = None
        for x in book.get(pid) or []:
            if x[0] <= at:
                hit = x
            else:
                break
        return hit

    return price


async def my_tg(env: Env, frm: str, to: str, ctx: dict) -> dict:
    """Purchases and batches of the period and the one before it (same length)."""
    tg, shelf, aliases, wbs, factors = await asyncio.gather(load_tg(env), load_shelf(env), load_aliases(env), sync_approved(env),
                                                            env.kv.get(FACTOR_KEY, "json"))
    per, _ = assign_waybills(ctx["items"], ctx["cfg"], ctx["products"], factors or {}, wbs)
    length = (date.fromisoformat(to) - date.fromisoformat(frm)).days + 1
    prev_from, prev_to = add_days(frm, -length), add_days(frm, -1)

    def in_range(e):
        return prev_from <= e["at"][:10] <= to

    names = {it["id"]: it for it in ctx["items"]}
    cooks = sorted(tg["cooks"], key=cmp_to_key(lambda a, b: locale_cmp(a["at"], b["at"])))
    need: dict = {}
    menu_base, costs, pending, cost_error = None, None, 0, ""
    cook_cost: dict = {}
    price = _price_book(tg, per, cook_cost)
    for c in cooks:  # first pass: which ingredients have no price of ours at all → Syrve's cost price
        for u in c.get("uses") or []:
            if not price(u[0], c["at"]):
                need[u[0]] = True
    if need:
        try:
            menu_base = await load_base(env, False)
            raw = [i for i in need if not (menu_base["charts"].get(i) or {}).get("items")]
            costs = await syrve_costs(env, menu_base, lambda _s: raw, COST_BUDGET)
            pending = sum(1 for i in raw if i not in costs.store["unit"])
            cost_error = costs.error or ""
        except Exception as e:  # noqa: BLE001
            cost_error = err_text(e)
    out_cooks = []
    for c in cooks:
        price = _price_book(tg, per, cook_cost)
        total, partial = 0, False
        lines = []
        for pid, q in c.get("uses") or []:
            ours = price(pid, c["at"])
            p, src = (ours[1], ours[2]) if ours else (None, "")
            if p is None and costs:
                u = unit_cost(menu_base, costs, pid)
                if u["cost"] is not None and not u["partial"]:
                    p, src = u["cost"], "syrve"
            if p is None:
                partial = True
            else:
                total += p * q
            n = names.get(pid)
            lines.append({"id": pid, "name": n["name"] if n else pid, "unit": n["unit"] if n else "", "qty": r3(q), "price": None if p is None else r2(p),
                          "cost": None if p is None else r2(p * q), "src": src})
        cost = r2(total) if c.get("uses") else None
        if c.get("item") and (c.get("qty") or 0) > 0 and cost is not None and not partial:
            cook_cost.setdefault(c["item"], []).append([c["at"], total / c["qty"]])
        if in_range(c):
            n = names.get(c.get("item"))
            out_cooks.append({**c, "itemName": n["name"] if n else "", "unit": n["unit"] if n else "", "cost": cost, "partial": partial,
                              "perUnit": r2(total / c["qty"]) if cost is not None and c.get("qty") else None,
                              "exp": _expiry_of(c, shelf.get(c.get("item"))), "lines": lines})
    buys = []
    for b in tg["buys"]:
        if in_range(b):
            n = names.get(b.get("item"))
            buys.append({**b, "itemName": n["name"] if n else "", "unit": n["unit"] if n else "",
                         "unitPrice": r2(b["total"] / b["qty"]) if b.get("qty") and b.get("total") else None})
    unlinked = [e for e in [*({**e, "kind": "buy"} for e in tg["buys"]), *({**e, "kind": "cook"} for e in tg["cooks"])]
                if not e.get("item") or e.get("qty") is None]
    unlinked.sort(key=lambda e: e["at"], reverse=True)
    return {"from": frm, "to": to, "prevFrom": prev_from, "prevTo": prev_to, "buys": buys, "cooks": out_cooks[::-1], "shelf": shelf,
            "unlinked": unlinked[:100], "pending": pending, "costError": cost_error,
            "items": [{"id": it["id"], "name": it["name"], "unit": it["unit"], "semi": bool(it.get("semi"))} for it in ctx["items"]],
            "aliases": len(aliases)}


async def my_tg_action(env: Env, body: dict, ctx: dict) -> None:
    """{ action: "link", kind, id, item } | { action: "delete", kind, id } | { action: "shelf", item, days }"""
    if body.get("action") == "shelf":
        v = js_str("" if body.get("days") is None else body["days"]).strip()
        d = None
        if v != "":
            n = to_num(v)
            if n is None or n != int(n) or n < 0 or n > 3650:
                raise MyError("bad_number")
            d = int(n)

        def change_shelf(s):
            s = s if isinstance(s, dict) else {}
            if d is None:
                s.pop(body.get("item"), None)
            else:
                s[body.get("item")] = d
            return s

        await env.kv.update(SHELF_KEY, change_shelf)
        return
    kind = "cook" if body.get("kind") == "cook" else "buy"
    action = body.get("action")
    it = None
    if action == "link":
        it = next((x for x in ctx["items"] if x["id"] == body.get("item")), None)
    tracked = await tracked_now(env) if action == "link" and kind == "cook" else None
    base = await _semi_base_or_none(env) if action == "link" and kind == "cook" else None

    def change(d):
        tg = _tg(d)
        lst = tg["cooks"] if kind == "cook" else tg["buys"]
        e = next((x for x in lst if x.get("id") == body.get("id")), None)
        if not e:
            raise MyError("not_found")
        if action == "delete":
            lst.remove(e)
        elif action == "link":
            if not it:
                raise MyError("not_found")
            # every entry with that name and no item yet takes the link (amount converted to the item's unit)
            for x in lst:
                if x is not e and (x.get("item") or norm_name(x.get("name")) != norm_name(e.get("name"))):
                    continue
                x["item"] = it["id"]
                u = unit_of(x.get("rawUnit"))
                x["qty"] = to_item_qty({"qty": x.get("rawQty"), "unit": x.get("rawUnit"), "fam": (u or {}).get("fam") or "", "f": (u or {}).get("f") or 0}, it)
                if kind == "cook":
                    tracked.add(it["id"])
                    x["uses"] = cook_uses(base, it["id"], x["qty"], tracked) if x["qty"] is not None and base else []
        else:
            raise MyError("bad_action")
        return tg

    await env.kv.update(TG_KEY, change)
    if action == "link":
        tg = await load_tg(env)
        e = next((x for x in (tg["cooks"] if kind == "cook" else tg["buys"]) if x.get("id") == body.get("id")), None)
        if e:
            await env.kv.update(ALIAS_KEY, lambda a: {**(a if isinstance(a, dict) else {}), norm_name(e.get("name")): it["id"]})
