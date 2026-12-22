"""Debts → „ხარჯები“: everything that went out, in one list, for a chosen period (port of expenses.js).

  bank   the outgoing GEL payments bank.py keeps: transfers, BOG card purchases, bank fees. Transfers between our own
         accounts are listed apart.
  cash   Syrve: per cash shift, its pay-outs (/v2/cashshifts/payments/list/{shift} → payOutsRecords). „PAYOUT“ counts as
         a cash expense; „PAY_COLLECTION“ (cash handed to a person) is listed apart. A closed shift's records are kept for good.
  not an expense: a payment or a whole recipient can be marked; it stays listed (grey), out of the totals.

Storage keys:
  dash:exp:marks        { ids: { rowId: 1 }, rks: { recipientKey: 1 } }
  dash:exp:cards        { "BOG ••3094": name }
  dash:exp:names1       { at, acc: { id: [name, type] }, emp: { id: name } }  Syrve accounts and employees (12 h)
  dash:exp:shift1:<id>  a closed shift's pay-outs [[id, day, time, sum, type, accountId, counteragentId, userId, comment]]
"""

import asyncio
import json
import re
from datetime import date
from functools import cmp_to_key

from app.core.env import Env
from app.core.js import js_str, locale_cmp, ms, rnd, to_num
from app.core.kv import SKIP
from app.integrations.syrve import with_syrve, xml_records
from app.services.bank import load_bank_data, load_bank_settings, load_payments

MARKS_KEY = "dash:exp:marks"
CARDS_KEY = "dash:exp:cards"
NAMES_KEY = "dash:exp:names1"
SHIFT_PREFIX = "dash:exp:shift1:"
NAMES_TTL = 12 * 3600 * 1000
SHIFT_BUDGET = 25  # shifts read per request; the page asks again
FEE = re.compile(r"საკომისიო|commission fee|bank fee", re.I)


def _num(v) -> float:
    return to_num(js_str("" if v is None else v).replace(",", ".", 1)) or 0


def r2(x) -> float:
    return rnd(x, 2)


def is_day(v) -> bool:
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _marks(m) -> dict:
    m = m if isinstance(m, dict) else {}
    return {"ids": m.get("ids") or {}, "rks": m.get("rks") or {}}


async def load_marks(env: Env) -> dict:
    return _marks(await env.kv.get(MARKS_KEY, "json"))


# ── bank ─────────────────────────────────────────────────────────────────────
def bank_rows(rows: list, recipients: dict, our_ibans: set, frm: str, to: str, marks: dict) -> list:
    """stored row: [id, day, tetri, recipientKey, purpose(80), card?, account?]"""
    own_tins = {v[1] for v in recipients.values() if len(v) > 4 and v[4] == 1 and v[1]}
    out = []
    for r in rows:
        card = r[5] if len(r) > 5 and isinstance(r[5], list) else None
        day = (card[1] if card and len(card) > 1 and card[1] else None) or r[1]  # a card purchase: the day it was made
        if day < frm or day > to:
            continue
        rc = recipients.get(r[3]) or []
        g = (lambda i: rc[i] if i < len(rc) else None)  # noqa: E731
        bank = "TBC" if r[0].startswith("tbc:") else "BOG"
        own = g(4) == 1 or (bool(g(1)) and g(1) in own_tins) or (bool(g(2)) and js_str(g(2)).upper() in our_ibans)
        kind = "own" if own else "card" if card else "fee" if FEE.search(r[4] or "") else "transfer"
        off_by = "id" if marks["ids"].get(r[0]) else "rk" if marks["rks"].get(r[3]) else ""
        out.append({"id": r[0], "date": day, "booked": r[1], "amount": r2(r[2] / 100), "kind": kind, "bank": bank,
                    "account": (r[6] if len(r) > 6 else "") or "", "card": f"{bank} ••{card[0]}" if card else "",
                    "to": g(0) or "", "toKa": ((card[2] if len(card) > 2 else "") or "") if card else "", "tin": g(1) or "", "iban": g(2) or "",
                    "purpose": r[4] or "", "rk": r[3], "off": bool(off_by), "offBy": off_by})
    return out


# ── Syrve cash ───────────────────────────────────────────────────────────────
def parse_pay_outs(body) -> list:
    """One shift's pay-outs → [[id, day, time, sum, type, accountId, counteragentId, userId, comment]]"""
    body = body if isinstance(body, dict) else {}
    res = []
    for rec in body.get("payOutsRecords") or body.get("payOuts") or []:
        i = rec.get("info") or rec
        actual = rec.get("actualSum")
        s = abs(_num(actual if actual is not None else i.get("sum")))
        if not s:
            continue
        at = js_str(i.get("creationDate") or i.get("date") or body.get("operationDay") or "")
        auth = i.get("auth") if isinstance(i.get("auth"), dict) else {}
        res.append([js_str(i.get("id") or ""), js_str(i.get("date") or at or body.get("operationDay") or "")[:10], at[11:16], r2(s),
                    js_str(i.get("type") or i.get("group") or ""), js_str(rec.get("editedPayAccountId") or i.get("accountId") or "").lower(),
                    js_str(i.get("counteragentId") or "").lower(), js_str(auth.get("user") or i.get("cashierId") or "").lower(),
                    js_str(i.get("comment") or "")])
    return res


async def _syrve_names(env: Env, get, fresh: bool) -> dict:
    saved = await env.kv.get(NAMES_KEY, "json")
    if saved and not fresh and ms() - (to_num(saved.get("at")) or 0) < NAMES_TTL:
        return saved
    names = {"at": ms(), "acc": {}, "emp": {}}
    try:
        for a in json.loads(await get("/v2/entities/list", {"rootType": "Account"})):
            names["acc"][js_str(a.get("id")).lower()] = [a.get("name") or "", a.get("type") or ""]
    except Exception:  # noqa: BLE001
        pass
    try:
        for e in xml_records(await get("/employees"), "employee"):
            if e.get("id"):
                names["emp"][e["id"].lower()] = e.get("name") or " ".join(x for x in (e.get("firstName"), e.get("lastName")) if x) or e.get("code") or ""
    except Exception:  # noqa: BLE001
        pass
    await env.kv.put(NAMES_KEY, names)
    return names


async def _syrve_cash(env: Env, frm: str, to: str, fresh: bool, marks: dict) -> dict:
    async def work(get, post):
        shifts = json.loads(await get("/v2/cashshifts/list", {"openDateFrom": frm, "openDateTo": to, "status": "ANY"}))
        names = await _syrve_names(env, get, fresh)
        used = pending = 0
        recs = []
        for sh in shifts:
            closed = bool(sh.get("closeDate")) and js_str(sh.get("sessionStatus") or "") != "OPEN"
            key = SHIFT_PREFIX + js_str(sh.get("id")) + ("" if closed else ":open")
            saved = await env.kv.get(key, "json")
            if not saved or (fresh and not closed):
                if used >= SHIFT_BUDGET:
                    pending += 1
                    continue
                used += 1
                saved = parse_pay_outs(json.loads(await get(f"/v2/cashshifts/payments/list/{sh.get('id')}", {"hideAccepted": "false"})))
                await env.kv.put(key, saved, ttl=None if closed else 120)
            sn = sh.get("sessionNumber")
            for x in saved:
                recs.append((x, "" if sn is None else sn))
        rows = []
        for (rid, day, time, s, typ, acc_id, ca_id, user_id, comment), shift in recs:
            if day < frm or day > to:
                continue
            acc = names["acc"].get(acc_id) or ["", ""]
            collection = re.search(r"COLLECT", typ, re.I) is not None or acc[1] == "DEBTS_OF_EMPLOYEES"
            row_id = "cash:" + (rid or f"{day}:{time}:{s}")
            rows.append({"id": row_id, "date": day, "time": time, "amount": s, "kind": "collection" if collection else "cash", "bank": "Syrve",
                         "account": acc[0], "card": "", "to": comment or acc[0] or "", "reason": acc[0], "who": names["emp"].get(user_id) or "",
                         "counteragent": names["emp"].get(ca_id) or "", "shift": shift, "type": typ, "purpose": comment, "rk": "",
                         "off": bool(marks["ids"].get(row_id)), "offBy": "id" if marks["ids"].get(row_id) else ""})
        return {"rows": rows, "pending": pending, "shifts": len(shifts)}

    return await with_syrve(env, work)


# ── the tab ──────────────────────────────────────────────────────────────────
async def build_expenses(env: Env, frm: str, to: str, fresh: bool = False) -> dict:
    settings, marks, cards = await asyncio.gather(load_bank_settings(env), load_marks(env), env.kv.get(CARDS_KEY, "json"))
    rows, data = await asyncio.gather(load_payments(env, settings["historyFrom"]), load_bank_data(env))
    lst = bank_rows(rows, data["recipients"], {x.upper() for x in settings["bogAccounts"]}, frm, to, marks)
    cash, cash_error = {"rows": [], "pending": 0, "shifts": 0}, ""
    try:
        cash = await _syrve_cash(env, frm, to, fresh, marks)
    except Exception as e:  # noqa: BLE001
        cash_error = (str(e) or e.__class__.__name__)[:200]

    def cmp(a, b):
        c = locale_cmp(b["date"] + (b.get("time") or ""), a["date"] + (a.get("time") or ""))
        if c:
            return c
        d = b["amount"] - a["amount"]
        return -1 if d < 0 else 1 if d > 0 else 0

    alls = sorted([*lst, *cash["rows"]], key=cmp_to_key(cmp))
    return {"from": frm, "to": to, "rows": alls, "cards": cards or {}, "cash": {"pending": cash["pending"], "shifts": cash["shifts"], "error": cash_error},
            "bankFrom": settings["historyFrom"]}


async def save_mark(env: Env, body: dict) -> dict | None:
    """{ action: "mark", id | rk, off }; None when neither id nor rk is given."""
    if body.get("rk"):
        bucket, k = "rks", js_str(body["rk"])[:200]
    elif body.get("id"):
        bucket, k = "ids", js_str(body["id"])[:200]
    else:
        return None

    def change(m):
        m = _marks(m)
        if body.get("off"):
            m[bucket][k] = 1
        else:
            m[bucket].pop(k, None)
        return m

    await env.kv.update(MARKS_KEY, change)
    return {"ok": True}


async def save_card_name(env: Env, body: dict) -> dict | None:
    key = js_str(body.get("key") or "")[:40]
    name = js_str(body.get("name") or "").strip()[:60]
    if not key:
        return None

    def change(c):
        c = c if isinstance(c, dict) else {}
        if name:
            c[key] = name
        else:
            c.pop(key, None)
        return c

    cards = await env.kv.update(CARDS_KEY, change)
    return {"ok": True, "cards": cards if cards is not SKIP else {}}
