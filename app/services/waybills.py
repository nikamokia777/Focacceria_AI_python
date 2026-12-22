"""rs.ge waybills for the Debts tab: what each supplier sent us, month by month (port of waybills.js).

Storage  dash:rsge:waybills  { v: 2, returnType, error, codes, months: { "YYYY-MM": { f: first day,
           s: { sellerTin: [name, confirmed, unconfirmed, rejected, nConfirmed, nUnconfirmed, nRejected] },
           w: [[number, sellerTin, amount, day, state: 1 confirmed | 0 not yet | -1 rejected]],
           r: { pieceFirstDay: { buyerTin: [name, amount, n] } } } } }
         dash:wbgoods:<number>  one waybill's products (kept 90 days)

rs.ge answers a month of received waybills in one call, but lists our own waybills only 72 hours at a time
(error -1064), so returns are read in 3-day pieces. Work is counted in rs.ge calls: the Debts page spends up to 24
per request, the timer 6 per run. Missing data first (newest month first), then the current month again, then an
older month in turn, because waybills get confirmed, rejected or cancelled later.
"""

import asyncio
import calendar
import json
import re
from datetime import date, timedelta

from app.core.clock import today
from app.core.env import Env
from app.core.js import js_str, ms, rnd, to_num
from app.integrations.rsge import (list_buyer_waybills, list_error_codes, list_outgoing_waybills_strict, list_waybill_types, lookup_waybill,
                                   normalize_waybill_number)
from app.services.bank import bump_version, load_bank_settings
from app.services.stockrs import rs_unit_label

KEY = "dash:rsge:waybills"
FORMAT = 2  # older saved data (another layout) is read again from rs.ge
RUN = 15 * 60 * 1000  # timer interval, ms
GOODS_PREFIX = "dash:wbgoods:"


def rsge_configured(env: Env) -> bool:
    return bool(env.settings.RSGE_SERVICE_USER and env.settings.RSGE_SERVICE_PASSWORD)


def r2(x: float) -> float:
    return rnd(x, 2)


def _counts(w: dict) -> bool:
    s = js_str(w.get("status") if w.get("status") is not None else "").strip()
    return s != "0" and not s.startswith("-")


def _state_of(v) -> int:
    s = js_str(v if v is not None else "").strip()
    return 1 if s == "1" else -1 if s == "-1" else 0


def _add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def months_between(start_day: str, end_day: str) -> list:
    """[{ym, from, to}] from the start day's month to this month; the first month starts on the start day."""
    out = []
    y, m = (int(x) for x in start_day[:7].split("-"))
    end = end_day[:7]
    for _ in range(240):
        ym = f"{y}-{m:02d}"
        if ym > end:
            break
        last = calendar.monthrange(y, m)[1]
        out.append({"ym": ym, "from": start_day if ym == start_day[:7] else f"{ym}-01", "to": f"{ym}-{last:02d}"})
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return out


def pieces_of(m: dict, end_day: str) -> list:
    """The month's 3-day pieces that have started by today: [[firstDay, lastDay], …]"""
    out = []
    d = m["from"]
    while d <= m["to"] and d <= end_day:
        e = _add_days(d, 2)
        out.append([d, e if e < m["to"] else m["to"]])
        d = _add_days(d, 3)
    return out


async def load_waybills(env: Env) -> dict:
    d = await env.kv.get(KEY, "json")
    d = d if isinstance(d, dict) else {}
    same = d.get("v") == FORMAT
    return {"v": FORMAT, "returnType": d.get("returnType") if same else None, "error": (d.get("error") or "") if same else "",
            "codes": d.get("codes") or {}, "months": (d.get("months") or {}) if same else {}}


async def _read_month(env: Env, m: dict) -> dict:
    """Received waybills, for one month (1 call)."""
    s, w = {}, []
    for x in await list_buyer_waybills(env, m["from"], m["to"]):
        if not _counts(x) or not x["sellerTin"]:
            continue
        st = _state_of(x["isConfirmed"])
        i = 0 if st == 1 else 1 if st == 0 else 2
        y = s.setdefault(x["sellerTin"], [x["sellerName"] or "", 0, 0, 0, 0, 0, 0])
        if not y[0] and x["sellerName"]:
            y[0] = x["sellerName"]
        y[1 + i] = r2(y[1 + i] + x["fullAmount"])
        y[4 + i] += 1
        w.append([normalize_waybill_number(x["number"]) or x["number"], x["sellerTin"], r2(x["fullAmount"]), (x["createDate"] or "")[:10], st])
    return {"s": s, "w": w}


async def _read_piece(env: Env, piece: list, return_type: str) -> dict:
    """Our return waybills in one 3-day piece (1 call)."""
    r = {}
    for w in await list_outgoing_waybills_strict(env, piece[0], piece[1], return_type):
        if w["type"] != return_type or not _counts(w) or not w["buyerTin"]:
            continue
        x = r.setdefault(w["buyerTin"], [w["buyerName"] or "", 0, 0])
        x[1] = r2(x[1] + w["fullAmount"])
        x[2] += 1
    return r


def _dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


_sync_lock = asyncio.Lock()


async def sync_waybills(env: Env, budget: int = 24, current: bool = False, rotate: bool = False) -> dict:
    """Reads from rs.ge for at most `budget` calls. Returns the page status."""
    if not rsge_configured(env):
        return {"configured": False}
    history_from = (await load_bank_settings(env))["historyFrom"]
    if not history_from:
        return {"configured": True, "from": ""}
    async with _sync_lock:  # the timer and a page never read the same months at once
        return await _sync(env, history_from, budget, current, rotate)


async def _sync(env: Env, history_from: str, budget: int, current: bool, rotate: bool) -> dict:
    data = await load_waybills(env)
    before = _dump(data)

    def core():
        return _dump([data["months"], data["returnType"]])  # what the debts depend on

    core_before = core()
    end = today(env)
    lst = months_between(history_from, end)
    # keep only months of the current range (a new start date makes the first month stale)
    kept = {m["ym"]: data["months"][m["ym"]] for m in lst if (data["months"].get(m["ym"]) or {}).get("f") == m["from"]}
    data["months"] = kept

    def needs_returns():
        return data["returnType"] != ""

    def has_piece(ym, p0):
        return p0 in ((kept.get(ym) or {}).get("r") or {})

    units = []
    newest = list(reversed(lst))
    for m in newest:
        if not (kept.get(m["ym"]) or {}).get("s"):
            units.append({"kind": "m", "m": m})
    if needs_returns():
        for m in newest:
            for p in pieces_of(m, end):
                if not has_piece(m["ym"], p[0]):
                    units.append({"kind": "r", "m": m, "p": p})
    cur = lst[-1] if lst else None
    if current and cur:
        units.append({"kind": "m", "m": cur})
        if needs_returns():
            for p in pieces_of(cur, end)[-2:]:
                units.append({"kind": "r", "m": cur, "p": p})
    if rotate and len(lst) > 1:
        older = lst[:-1]
        units.append({"kind": "m", "m": older[(ms() // RUN // 2) % len(older)]})
    run, seen = [], set()
    spent = 1 if data["returnType"] is None else 0
    for u in units:
        uid = u["kind"] + u["m"]["ym"] + (u["p"][0] if u.get("p") else "")
        if uid in seen or spent + 1 > budget:
            continue
        seen.add(uid)
        run.append(u)
        spent += 1

    errors: list = []
    if run:
        if data["returnType"] is None:
            # the return type's id, by its name ("უკან დაბრუნება"); "" = rs.ge has no such type
            try:
                t = next((x for x in await list_waybill_types(env) if re.search(r"დაბრუნ|return", x["name"], re.I)), {})
                data["returnType"] = t.get("id") or ""
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        async def one(u):
            if u["kind"] == "m":
                return await _read_month(env, u["m"])
            if data["returnType"]:
                return await _read_piece(env, u["p"], data["returnType"])
            return None

        results = await asyncio.gather(*(one(u) for u in run), return_exceptions=True)
        for u, res in zip(run, results, strict=True):
            if isinstance(res, BaseException):
                errors.append(res)
                continue
            if res is None:
                continue
            month = data["months"].setdefault(u["m"]["ym"], {"f": u["m"]["from"]})
            if u["kind"] == "m":
                month.pop("g", None)  # g: goods lines, no longer kept
                month.update(res)
            else:
                month.setdefault("r", {})[u["p"][0]] = res
    if errors:
        # rs.ge's own text for its error code, e.g. "-1064 — შექმნის თარიღის დიაპაზონის …"
        msg = (str(errors[0]) or errors[0].__class__.__name__)[:200]
        mm = re.search(r"error (-\d+)", msg)
        code = mm.group(1) if mm else None
        if code and not data["codes"].get(code):
            try:
                alls = await list_error_codes(env)
                if alls.get(code):
                    data["codes"][code] = alls[code]
            except Exception:  # noqa: BLE001
                pass
        if code and data["codes"].get(code):
            msg += " — " + data["codes"][code]
        data["error"] = msg[:400]
    elif run:
        data["error"] = ""

    # months in date order, so an unchanged month list compares equal (no needless write)
    data["months"] = {m["ym"]: data["months"][m["ym"]] for m in lst if m["ym"] in data["months"]}
    if _dump(data) != before:
        await env.kv.put(KEY, data)
        if core() != core_before:
            await bump_version(env)

    def missing(m):
        mo = data["months"].get(m["ym"]) or {}
        return not mo.get("s") or (needs_returns() and any(p[0] not in (mo.get("r") or {}) for p in pieces_of(m, end)))

    loaded = sum(1 for m in lst if not missing(m))
    return {"configured": True, "from": history_from, "months": loaded, "total": len(lst), "pending": loaded < len(lst) and not errors,
            "error": data["error"], "returnsKnown": needs_returns()}


async def waybill_goods(env: Env, printed, amount) -> dict | None:
    """One waybill's products for the Debts tab: { n, amount, lines: [[name, quantity, unit, price, sum]] }, or None when
    rs.ge has no waybill with exactly this number. Read once, then kept 90 days; read again when the amount changed."""
    number = normalize_waybill_number(printed)
    if not number:
        return None
    want = None if amount is None or amount == "" else to_num(amount)
    kept = await env.kv.get(GOODS_PREFIX + number, "json")
    if kept and not (want is not None and isinstance(kept.get("amount"), (int, float)) and abs(kept["amount"] - want) > 0.005):
        return kept
    if not rsge_configured(env):
        raise RuntimeError("rs.ge is not configured")
    w = await lookup_waybill(env, number)
    if not w or (normalize_waybill_number(w["number"]) or w["number"]) != number:
        return None  # never show another waybill's products
    out = {"n": number, "amount": r2(w["fullAmount"]),
           "lines": [[g["name"], g["quantity"], g["unitText"] or rs_unit_label(g["unitId"]), g["price"], r2(g["amount"])] for g in w["goods"]]}
    if out["lines"]:
        await env.kv.put(GOODS_PREFIX + number, out, ttl=90 * 86400)
    return out


async def scheduled_waybills(env: Env) -> None:
    """Timer: 6 rs.ge calls per run: missing data first, else the current month and an older month in turn."""
    odd = (ms() // RUN) % 2 == 1
    await sync_waybills(env, budget=6, current=not odd, rotate=odd)


async def waybill_totals(env: Env) -> dict:
    """Everything stored, added up: { sellers: {tin: {...}}, returns: {tin: {name, amount, n}}, waybills: [...] }"""
    months = (await load_waybills(env))["months"]
    sellers, returns, waybills = {}, {}, []
    for m in months.values():
        for tin, v in (m.get("s") or {}).items():
            name, c, u, r, nc, nu, nr = v
            x = sellers.setdefault(tin, {"name": "", "confirmed": 0, "unconfirmed": 0, "rejected": 0, "nConfirmed": 0, "nUnconfirmed": 0, "nRejected": 0})
            if name:
                x["name"] = name
            x["confirmed"] = r2(x["confirmed"] + c)
            x["unconfirmed"] = r2(x["unconfirmed"] + u)
            x["rejected"] = r2(x["rejected"] + r)
            x["nConfirmed"] += nc
            x["nUnconfirmed"] += nu
            x["nRejected"] += nr
        for piece in (m.get("r") or {}).values():
            for tin, (name, a, k) in piece.items():
                x = returns.setdefault(tin, {"name": "", "amount": 0, "n": 0})
                if name:
                    x["name"] = name
                x["amount"] = r2(x["amount"] + a)
                x["n"] += k
        waybills += m.get("w") or []
    return {"sellers": sellers, "returns": returns, "waybills": waybills}
