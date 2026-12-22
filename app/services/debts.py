"""The Debts tab: rs.ge waybills compared with BOG / TBC transfers (port of debts.js).

Waybills: every active rs.ge waybill from the bank "history from" date, minus the return waybills we issued.
Transfers: outgoing BOG / TBC payments, without transfers between our own accounts, taxes / treasury, salaries
(employees typed in the Employees tab, by personal ID or IBAN) and bank fees.

A transfer counts for a supplier: 1. by identification code; 2. by exact name, when the transfer has no code;
3. by a similar name, only after the CEO picks that version; 4. by another CEO decision.

Storage dash:debts2:decisions {
  rcp:    { recipientKey: { to, at, comment? } }        all transfers to a recipient
  tx:     { transferId: { to, at, rk, comment? } }      one transfer
  sup:    { sellerCode: { debt?: "YYYY-MM-DD", no?: [recipientKey] } }
  manual: [{ id, tin, amount, date, comment }]          payments that aren't in the bank (cash …)
}
to: "s:<code>" a supplier · "w:<code>" its waybill is being created · "x" other expense · "o" not this one
"""

import asyncio
import random
import re
import string
from datetime import date as Date
from functools import cmp_to_key

from app.core.clock import today
from app.core.env import Env
from app.core.js import js_keys, js_round, js_str, js_values, locale_key, ms, now_iso, rnd, to_num
from app.core.kv import SKIP
from app.services.bank import (bank_configured, bump_version, load_bank_data, load_bank_settings, load_bank_state, load_payments,
                               load_recipient_payments)
from app.services.names import name_key, same_key, similar_key
from app.services.waybills import waybill_totals

KEY = "dash:debts2:decisions"
OLD_KEYS = ["dash:bank:links", "dash:debts:cats", "dash:syrve:invoices", "dash:tg:approved",
            "dash:cache:debts-result3", "dash:cache:debts-result2", "dash:cache:debts-syrve"]
CLEANED_KEY = "dash:debts2:cleaned"
MAX_TX = 60  # transfers listed per recipient row
CODE = re.compile(r"[0-9A-Za-z]{2,20}")
FEE_CENTS = 500  # BOG's fee entries for transfers to another bank are a few tetri to a few lari
MAX_SUGGEST = 5


def r2(x) -> float:
    return rnd(x, 2)


def _is_code(s) -> bool:
    return isinstance(s, str) and CODE.fullmatch(s) is not None


def is_treasury(name, iban, bank_code) -> bool:
    return (js_str(bank_code or "").upper() == "TRESGE22" or re.match(r"GE\d{2}NB", iban or "", re.I) is not None
            or re.search(r"სახაზინო|treasury", name or "", re.I) is not None)


def _is_fee_purpose(p) -> bool:
    return js_str(p or "").strip().startswith("გადარიცხვის საკომისიო")


def clean_code(v) -> str:
    return re.sub(r"\s+", "", js_str("" if v is None else v))


def _is_card(rk) -> bool:
    return js_str(rk).startswith("c:")


def day_gap(a: str, b: str) -> float:
    try:
        return abs((Date.fromisoformat(a) - Date.fromisoformat(b)).days)
    except (TypeError, ValueError):
        return 0


def _pad(lst, n, defaults):
    lst = list(lst or [])
    return [lst[i] if i < len(lst) and lst[i] is not None else defaults[i] for i in range(n)]


async def load_decisions(env: Env) -> dict:
    d = await env.kv.get(KEY, "json")
    return _decisions(d)


def _decisions(d) -> dict:
    d = d if isinstance(d, dict) else {}
    return {"rcp": d.get("rcp") or {}, "tx": d.get("tx") or {}, "sup": d.get("sup") or {}, "manual": d["manual"] if isinstance(d.get("manual"), list) else []}


async def drop_old_debts_data(env: Env) -> None:
    if await env.kv.get(CLEANED_KEY):
        return
    for k in OLD_KEYS:
        await env.kv.delete(k)
    await env.kv.put(CLEANED_KEY, now_iso())


async def build_debts(env: Env) -> dict:  # noqa: C901 — one long calculation, kept in the old order so it can be compared
    configured = bank_configured(env)
    connected = configured["bog"] or configured["tbc"]
    settings, state, dec, wb, staff = await asyncio.gather(
        load_bank_settings(env), load_bank_state(env), load_decisions(env), waybill_totals(env), env.kv.get("dash:data:staff", "json"))
    recipients = (await load_bank_data(env))["recipients"] if connected else {}
    payments = await load_payments(env, settings["historyFrom"]) if connected else []

    # suppliers = sellers with active waybills; a decision or a manual payment can add a code without waybills
    sup: dict = {}

    def row(tin):
        if tin not in sup:
            sup[tin] = {"tin": tin, "name": "", "n": 0, "nConfirmed": 0, "amount": 0, "returns": 0, "nReturns": 0,
                        "paid": 0, "manual": 0, "waybills": [], "transfers": [], "manualList": []}
        return sup[tin]

    for tin in js_keys(wb["sellers"]):
        s = wb["sellers"][tin]
        n = s["nConfirmed"] + s["nUnconfirmed"]
        if not n:
            continue
        row(tin).update({"name": s["name"] or tin, "n": n, "nConfirmed": s["nConfirmed"], "amount": r2(s["confirmed"] + s["unconfirmed"])})
    sellers = js_keys(sup)  # a list in JavaScript's order, used like the old Set
    seller_set = set(sellers)
    for w in wb["waybills"]:
        if w[4] != -1 and w[1] in seller_set:
            sup[w[1]]["waybills"].append([w[0], w[3], w[2], w[4]])  # number, day, amount, confirmed
    for tin, r in wb["returns"].items():
        if tin in seller_set:
            sup[tin].update({"returns": r["amount"], "nReturns": r["n"]})

    # transfers that are not supplier payments: our own accounts, taxes, fees, salaries
    emps = [e for e in ((staff or {}).get("employees") or []) if isinstance(e, dict) and e.get("id")] if isinstance(staff, dict) else []
    emp_pid = {js_str(e.get("pid") or "").strip() for e in emps} - {""}
    emp_iban = {re.sub(r"\s+", "", js_str(e.get("iban") or "")).upper() for e in emps} - {""}
    own_tins = {x for x in [env.settings.COMPANY_TIN.strip(), *(r[1] for r in recipients.values() if len(r) > 4 and r[4] and r[1])] if x}
    own_ibans = {x.upper() for x in settings["bogAccounts"] or []}
    skip_memo: dict = {}

    def skip(rk):
        if _is_card(rk):
            return False
        if rk in skip_memo:
            return skip_memo[rk]
        name, tin, iban, bank_code, own = _pad(recipients.get(rk), 5, ["", "", "", "", 0])
        big_i = iban.upper()
        skip_memo[rk] = bool(own or (tin and tin in own_tins) or (big_i and big_i in own_ibans) or is_treasury(name, big_i, bank_code)
                             or (not tin and not big_i) or (tin and tin in emp_pid) or (big_i and big_i in emp_iban))
        return skip_memo[rk]

    def target(to):
        """A decision's target: a supplier, a waybill still being created, or an other expense."""
        if to == "x":
            return {"other": True}
        m = re.fullmatch(r"([sw]):(.+)", js_str(to or ""), re.S)
        if not m:
            return None
        return {"tin": m.group(2)} if m.group(1) == "s" or m.group(2) in seller_set else {"wait": m.group(2)}

    seller_keys = [{"tin": tin, "key": name_key(sup[tin]["name"])} for tin in sellers]

    def turned_down(tin, rk):
        return rk in ((dec["sup"].get(tin) or {}).get("no") or [])

    version_memo: dict = {}

    def versions_of(rk):
        if rk not in version_memo:
            name = _pad(recipients.get(rk), 1, [None])[0]
            if not name:
                version_memo[rk] = []
            else:
                k = name_key(name)
                hits = [s for s in seller_keys if similar_key(k, s["key"]) and not turned_down(s["tin"], rk)]
                hits.sort(key=lambda s: not same_key(s["key"], k))
                version_memo[rk] = [s["tin"] for s in hits]
        return version_memo[rk]

    exact_memo: dict = {}

    def exact_of(rk):
        if rk not in exact_memo:
            name = _pad(recipients.get(rk), 1, [None])[0]
            if not name:
                exact_memo[rk] = ""
            else:
                k = name_key(name)
                hits = [s for s in seller_keys if same_key(k, s["key"]) and not turned_down(s["tin"], rk)]
                exact_memo[rk] = hits[0]["tin"] if len(hits) == 1 else ""
        return exact_memo[rk]

    # bank fees: TBC's "გადარიცხვის საკომისიო"; BOG's is a small entry next to a bigger transfer to the same recipient, same day
    biggest: dict = {}
    for p in payments:
        k = p[3] + "|" + p[1]
        if p[2] > (biggest.get(k) or 0):
            biggest[k] = p[2]

    def is_fee(pid, day, cents, rk, purpose):
        return not _is_card(rk) and (_is_fee_purpose(purpose) or (js_str(pid).startswith("bog:") and cents <= FEE_CENTS
                                                                    and (biggest.get(rk + "|" + day) or 0) > FEE_CENTS))

    # a supplier named in a transfer's purpose: whole words of the seller's name; short names (under 4 letters) are too common
    purpose_keys = [s for s in seller_keys if len(s["key"].n) >= 4]
    purpose_memo: dict = {}

    def purpose_hits(purpose):
        if purpose not in purpose_memo:
            pk = name_key(purpose)
            if not pk.n:
                purpose_memo[purpose] = []
            else:
                hits = [s for s in purpose_keys if f" {s['key'].n} " in f" {pk.n} " or f" {s['key'].l} " in f" {pk.l} "]
                # "ძმები 22" in the purpose also contains "ძმები": keep only the longest names
                purpose_memo[purpose] = [h["tin"] for h in hits if not any(
                    o is not h and len(o["key"].n) > len(h["key"].n) and f" {h['key'].n} " in f" {o['key'].n} " for o in hits)]
        return purpose_memo[purpose]

    groups = {"open": {}, "wait": {}, "other": {}, "name": {}}
    card_open, card_other, card_paid = [], {}, []
    purpose_raw = []
    counted = skipped = 0

    def add_card(tin, cents):
        x = sup[tin]
        x["cardN"] = (x.get("cardN") or 0) + 1
        x["cardSum"] = r2((x.get("cardSum") or 0) + cents / 100)

    for p in payments:
        pid, day, cents, rk, purpose, card, account = _pad(p, 7, [None, None, 0, "", "", None, ""])
        if settings["historyFrom"] and day < settings["historyFrom"]:
            continue
        if skip(rk) or is_fee(pid, day, cents, rk, purpose):
            skipped += 1
            continue
        counted += 1
        amount = cents / 100
        name, tin, iban = _pad(recipients.get(rk), 3, ["", "", ""])
        txd, rd = dec["tx"].get(pid), dec["rcp"].get(rk)
        d = txd or rd
        scope = "tx" if txd else "rcp" if rd else ""
        off = bool(txd) and txd.get("to") == "o"  # "not this one": no automatic match / suggestion for this payment
        t = target(d.get("to")) if d else None
        how = "dec" if t else ""
        comment = (d or {}).get("comment") or ""
        if _is_card(rk):
            last4, buy, shop_ka, mcc = _pad(card, 4, ["", "", "", ""])
            c = {"id": pid, "rk": rk, "date": day, "buy": buy or day, "amount": r2(amount), "shop": name or rk[2:], "shopKa": shop_ka,
                 "last4": last4, "mcc": mcc, "purpose": purpose, "account": account}
            if t and t.get("tin"):
                x = row(t["tin"])
                if not x["name"]:
                    x["name"] = t["tin"]
                x["paid"] = r2(x["paid"] + amount)
                tr = [pid, day, r2(amount), c["shop"] + (" ••" + last4 if last4 else ""), purpose, "card", scope, rk, last4, "", comment, account]
                x["transfers"].append(tr)
                card_paid.append({"tin": t["tin"], "cents": cents, "buy": c["buy"], "tr": tr, "c": c})
            elif t and t.get("other"):
                gk = rk + "|" + scope
                g = card_other.setdefault(gk, {"rk": rk, "name": c["shop"], "shopKa": shop_ka, "last4": last4, "scope": scope, "comment": comment,
                                               "count": 0, "amount": 0, "last": "", "tx": []})
                g["count"] += 1
                g["amount"] = r2(g["amount"] + amount)
                if c["buy"] >= g["last"]:
                    g["last"] = c["buy"]
                g["tx"].append([pid, c["buy"], r2(amount), purpose])
            else:
                card_open.append({**c, "cents": cents, "off": off})
            continue
        if not t and tin and tin in seller_set:
            t, how = {"tin": tin}, "code"
        if not t and not tin and exact_of(rk):
            t, how = {"tin": exact_of(rk)}, "name"
        if t and t.get("tin"):
            x = row(t["tin"])
            if not x["name"]:
                x["name"] = name or t["tin"]
            x["paid"] = r2(x["paid"] + amount)
            x["transfers"].append([pid, day, r2(amount), name or tin or iban, purpose, how, scope, rk, "", "", comment, account])
            continue
        if not d and purpose_hits(purpose):
            purpose_raw.append({"id": pid, "rk": rk, "name": name, "tin": tin, "iban": iban, "date": day, "amount": r2(amount), "cents": cents,
                                "purpose": purpose, "hits": purpose_hits(purpose)})
            continue
        gk, extra = rk, {}
        if t and t.get("wait"):
            into = groups["wait"]
            gk += "|" + scope + "|" + t["wait"]
            extra = {"scope": scope, "code": t["wait"]}
        elif t and t.get("other"):
            into = groups["other"]
            gk += "|" + scope
            extra = {"scope": scope, "comment": d.get("comment") or ""}
        elif versions_of(rk):
            into = groups["name"]
            extra = {"versions": versions_of(rk)}
        else:
            into = groups["open"]
        g = into.get(gk)
        if g is None:
            g = into[gk] = {"rk": rk, "name": name, "tin": tin, "iban": iban, "bank": "", "count": 0, "amount": 0, "last": "", "purpose": "", "tx": [], **extra}
        g["count"] += 1
        g["amount"] = r2(g["amount"] + amount)
        if day >= g["last"]:
            g["last"] = day
            g["purpose"] = purpose
        b = "TBC" if js_str(pid).startswith("tbc:") else "BOG"
        if b not in g["bank"]:
            g["bank"] = g["bank"] + " + " + b if g["bank"] else b
        g["tx"].append([pid, day, r2(amount), purpose])

    for m in dec["manual"]:
        if not isinstance(m, dict) or not m.get("tin"):
            continue
        x = row(m["tin"])
        if not x["name"]:
            x["name"] = m["tin"]
        x["manual"] = r2(x["manual"] + (to_num(m.get("amount")) or 0))
        x["manualList"].append({"id": m.get("id"), "amount": r2(to_num(m.get("amount")) or 0), "date": m.get("date") or "", "comment": m.get("comment") or ""})

    # card payments ↔ waybills of the same amount (any date, nearest first; each waybill used once)
    wb_by_cents: dict = {}
    for tin in sellers:
        for number, day, amount, *_ in sup[tin]["waybills"]:
            wb_by_cents.setdefault(js_round(amount * 100), []).append({"tin": tin, "num": number, "day": day, "amount": amount})
    used: set = set()

    def nearest(lst, day):
        free = [w for w in lst if w["tin"] + "|" + w["num"] not in used]

        def cmp(a, b):
            g = day_gap(a["day"], day) - day_gap(b["day"], day)
            if g:
                return -1 if g < 0 else 1
            return (a["day"] < b["day"]) - (a["day"] > b["day"])  # later day first

        return sorted(free, key=cmp_to_key(cmp))

    card_paid.sort(key=lambda p: p["buy"])
    for p in card_paid:
        add_card(p["tin"], p["cents"])
        ws = nearest([w for w in wb_by_cents.get(p["cents"]) or [] if w["tin"] == p["tin"]], p["buy"])
        if ws:
            used.add(ws[0]["tin"] + "|" + ws[0]["num"])
            p["tr"][9] = ws[0]["num"]
        else:
            sup[p["tin"]]["cardWait"] = (sup[p["tin"]].get("cardWait") or 0) + 1

    # clear cases count by themselves: the shop's name is exactly one supplier's name AND it has an unused waybill with the same amount
    def exact_shop(c):
        keys = [name_key(x) for x in (c["shopKa"], c["shop"]) if x]
        hits = [s for s in seller_keys if any(same_key(k, s["key"]) for k in keys) and not turned_down(s["tin"], c["rk"])]
        return hits[0]["tin"] if len(hits) == 1 else ""

    card_open.sort(key=lambda c: c["buy"])
    for c in card_open:
        tin = not c["off"] and exact_shop(c)
        ws = nearest([w for w in wb_by_cents.get(c["cents"]) or [] if w["tin"] == tin], c["buy"]) if tin else []
        if not ws:
            continue
        w = ws[0]
        used.add(w["tin"] + "|" + w["num"])
        x = sup[tin]
        x["paid"] = r2(x["paid"] + c["amount"])
        x["transfers"].append([c["id"], c["date"], c["amount"], c["shop"] + (" ••" + c["last4"] if c["last4"] else ""), c["purpose"], "cardauto", "",
                               c["rk"], c["last4"], w["num"], "", c["account"]])
        add_card(tin, c["cents"])
        c["auto"] = tin
    seller_key_of = {s["tin"]: s["key"] for s in seller_keys}
    shop_count: dict = {}
    for c in card_open:
        if not c.get("auto"):
            shop_count[c["rk"]] = (shop_count.get(c["rk"]) or 0) + 1
    cards_for: dict = {}
    purpose_for: dict = {}
    still_open = [c for c in card_open if not c.get("auto")]
    still_open.sort(key=lambda c: (c["buy"], c["amount"]), reverse=True)
    open_cards = []
    for c0 in still_open:
        cents = c0["cents"]
        c = {k: v for k, v in c0.items() if k not in ("cents", "auto")}
        suggest = [{"tin": w["tin"], "name": sup[w["tin"]]["name"] or w["tin"], "num": w["num"], "day": w["day"], "amount": w["amount"],
                    "gap": day_gap(w["day"], c["buy"])} for w in nearest(wb_by_cents.get(cents) or [], c["buy"])[:MAX_SUGGEST]]
        for tin in dict.fromkeys(s["tin"] for s in suggest):
            cards_for[tin] = (cards_for.get(tin) or 0) + 1  # payments, not waybills
        keys = [name_key(x) for x in (c["shopKa"], c["shop"]) if x]
        names = [{"tin": tin, "name": sup[tin]["name"] or tin} for tin in sellers
                 if not any(s["tin"] == tin for s in suggest) and any(k and similar_key(k, seller_key_of[tin]) for k in keys)][:3]
        open_cards.append({**c, "count": shop_count.get(c["rk"]), "suggest": suggest, "names": names})

    # transfers whose purpose names a supplier: one row each, versions with a same-amount waybill first
    purpose_raw.sort(key=lambda p: p["date"], reverse=True)
    purpose_list = []
    for p0 in purpose_raw:
        p = {k: v for k, v in p0.items() if k not in ("cents", "hits")}
        versions = []
        for tin in p0["hits"]:
            ws = sorted([w for w in wb_by_cents.get(p0["cents"]) or [] if w["tin"] == tin], key=lambda w: day_gap(w["day"], p["date"]))
            w = ws[0] if ws else None
            versions.append({"tin": tin, "name": sup[tin]["name"] or tin, "wb": {"num": w["num"], "day": w["day"], "gap": day_gap(w["day"], p["date"])} if w else None})
        versions.sort(key=lambda v: v["wb"] is None)
        for v in versions:
            purpose_for[v["tin"]] = (purpose_for.get(v["tin"]) or 0) + 1
        purpose_list.append({**p, "versions": versions})

    def by_day_desc(tx):
        return sorted(tx, key=lambda t: t[1], reverse=True)[:MAX_TX]

    card_other_list = sorted(({**g, "tx": by_day_desc(g["tx"])} for g in card_other.values()), key=lambda g: -g["amount"])

    def name_of(tin):
        return (sup.get(tin) or {}).get("name") or tin

    def by_amount(o):
        return sorted(({**g, "tx": by_day_desc(g["tx"])} for g in o.values()), key=lambda g: -g["amount"])

    name_groups = [{**g, "versions": [{"tin": tin, "name": name_of(tin), "amount": sup[tin]["amount"], "n": sup[tin]["n"]} for tin in g["versions"]]}
                   for g in by_amount(groups["name"])]
    version_for: dict = {}  # supplier code → recipients that look like it by name
    for g in name_groups:
        for v in g["versions"]:
            version_for.setdefault(v["tin"], []).append({"rk": g["rk"], "name": g["name"], "tin": g["tin"], "amount": g["amount"], "count": g["count"]})

    lst = []
    for x in js_values(sup):
        owed = r2(x["amount"] - x["returns"] - x["paid"] - x["manual"])
        debt_ok = (dec["sup"].get(x["tin"]) or {}).get("debt") or ""
        none = x["n"] > 0 and not x["paid"] and not x["manual"] and owed > 0 and not debt_ok
        x["waybills"].sort(key=lambda w: w[1], reverse=True)
        x["transfers"].sort(key=lambda t: t[1], reverse=True)
        lst.append({**x, "owed": owed, "debtOk": debt_ok, "none": none, "versions": version_for.get(x["tin"]) or [], "cardWait": x.get("cardWait") or 0,
                    "cards": cards_for.get(x["tin"]) or 0, "cardN": x.get("cardN") or 0, "cardSum": x.get("cardSum") or 0, "purpose": purpose_for.get(x["tin"]) or 0})
    lst.sort(key=lambda x: -x["owed"])

    def total(arr, f):
        s = 0
        for x in arr:
            s += f(x)
        return r2(s)

    with_waybills = [x for x in lst if x["n"]]
    other = by_amount(groups["other"])
    auto = [c for c in card_open if c.get("auto")]
    return {
        "total": total(lst, lambda x: max(0, x["owed"])),  # shown on the Main page
        "totals": {"waybills": total(lst, lambda x: x["n"]), "waybillSum": total(lst, lambda x: x["amount"]), "returns": total(lst, lambda x: x["returns"]),
                   "paid": total(lst, lambda x: x["paid"]), "manual": total(lst, lambda x: x["manual"]),
                   "suppliers": len(with_waybills), "owing": sum(1 for x in lst if x["owed"] > 0)},
        "suppliers": lst,
        "noWaybill": {"open": by_amount(groups["open"]), "wait": by_amount(groups["wait"]), "other": other, "otherTotal": total(other, lambda g: g["amount"])},
        "problems": {
            "name": name_groups,
            "none": [{"tin": x["tin"], "name": x["name"], "n": x["n"], "amount": x["amount"], "returns": x["returns"], "owed": x["owed"],
                      "versions": x["versions"], "cards": x["cards"], "purpose": x["purpose"]} for x in lst if x["none"]],
            "purpose": purpose_list,
        },
        "cards": {
            "open": open_cards, "other": card_other_list, "otherTotal": total(card_other_list, lambda g: g["amount"]),
            "openTotal": total(open_cards, lambda c: c["amount"]),
            "paid": len(card_paid), "paidTotal": total(card_paid, lambda p: p["c"]["amount"]), "waiting": sum(1 for p in card_paid if not p["tr"][9]),
            "auto": len(auto), "autoTotal": total(auto, lambda c: c["amount"]),
        },
        "over": [{"tin": x["tin"], "name": x["name"], "n": x["n"], "amount": x["amount"], "returns": x["returns"], "paid": x["paid"], "manual": x["manual"],
                  "excess": r2(-x["owed"])} for x in lst if x["owed"] < 0],
        "sellers": sorted(({"tin": tin, "name": name_of(tin)} for tin in sellers), key=lambda s: locale_key(s["name"])),
        "bank": {"configured": configured, "settings": settings, "lastSyncAt": state["lastSyncAt"], "errors": state["errors"], "notes": state["notes"],
                 "cursors": state["cursors"], "payments": counted, "skipped": skipped},
    }


def _base36(n: int) -> str:
    digits = string.digits + string.ascii_lowercase
    out = ""
    while True:
        n, r = divmod(n, 36)
        out = digits[r] + out
        if not n:
            return out


async def save_decision(env: Env, body: dict) -> dict:
    """The CEO's answers. body.kind: assign · undo · comment · reject · debt · manual · noauto · manualDel (see the old debts.js)."""
    at = today(env)
    rk = js_str(body.get("rk") or "")[:200]
    comment = js_str(body.get("comment") if body.get("comment") is not None else "").strip()[:300]
    tin = clean_code(body.get("tin"))
    kind = body.get("kind")
    once = kind == "assign" and bool(body.get("once")) and not body.get("id") and bool(rk)
    recipient_rows = await load_recipient_payments(env, (await load_bank_settings(env))["historyFrom"], rk) if once else []
    outcome: dict = {"ok": True}

    def fail(msg):
        outcome.clear()
        outcome["error"] = msg
        return SKIP

    def change(stored):  # noqa: C901
        dec = _decisions(stored)
        if kind == "assign":
            to = js_str(body.get("to") or "")
            m = re.fullmatch(r"([sw]):(.+)", to, re.S)
            if to != "x" and not (m and _is_code(m.group(2))):
                return fail("bad target")
            if not rk:
                return fail("rk required")
            if body.get("id"):
                # one payment; a comment is kept for any target
                dec["tx"][js_str(body["id"])[:100]] = {"to": to, "at": at, "rk": rk, **({"comment": comment} if comment else {})}
            elif body.get("once"):
                n = 0
                for r in recipient_rows:
                    if dec["tx"].get(r[0]):
                        continue
                    dec["tx"][r[0]] = {"to": to, "at": at, "rk": rk, **({"comment": comment} if to == "x" and comment else {})}
                    n += 1
                if not n:
                    return fail("no transfers")
            else:
                dec["rcp"][rk] = {"to": to, "at": at, **({"comment": comment} if to == "x" and comment else {})}
        elif kind == "undo":
            if isinstance(body.get("ids"), list):
                for i in body["ids"]:
                    dec["tx"].pop(js_str(i), None)
            elif body.get("scope") == "tx":
                for i, v in list(dec["tx"].items()):
                    if v.get("rk") == rk and (not body.get("to") or v.get("to") == body.get("to")):
                        del dec["tx"][i]
            else:
                dec["rcp"].pop(rk, None)
        elif kind == "comment":
            if body.get("scope") == "tx":
                for v in dec["tx"].values():
                    if v.get("rk") == rk and v.get("to") == "x":
                        v["comment"] = comment
            elif (dec["rcp"].get(rk) or {}).get("to") == "x":
                dec["rcp"][rk]["comment"] = comment
            else:
                return fail("not an expense")
        elif kind == "reject":
            if not rk or not isinstance(body.get("tins"), list):
                return fail("rk and tins required")
            for t in (clean_code(x) for x in body["tins"]):
                if not _is_code(t):
                    continue
                s = dec["sup"].setdefault(t, {})
                s["no"] = list(dict.fromkeys([*(s.get("no") or []), rk]))
        elif kind == "debt":
            if not _is_code(tin):
                return fail("tin required")
            s = dec["sup"].setdefault(tin, {})
            if body.get("on") is False:
                s.pop("debt", None)
            else:
                s["debt"] = at
            if not s:
                del dec["sup"][tin]
        elif kind == "manual":
            if not _is_code(tin):
                return fail("tin required")
            code = clean_code(body.get("code"))
            raw = to_num(js_str(body.get("amount") if body.get("amount") is not None else "").replace(",", ".", 1))
            amount = None if raw is None else js_round(raw * 100) / 100  # None = not a number
            if code and not _is_code(code):
                return fail("bad code")
            if not code and not (amount is not None and amount > 0):
                return fail("code or amount required")
            if amount and not (0 < amount < 1e8):
                return fail("bad amount")
            if code:
                dec["rcp"]["t:" + code] = {"to": "s:" + tin, "at": at}
            if amount is not None and amount > 0:
                day = body.get("date") if isinstance(body.get("date"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", body["date"]) else at
                mid = "m" + _base36(ms()) + "".join(random.choices(string.digits + string.ascii_lowercase, k=4))
                dec["manual"].append({"id": mid, "tin": tin, "amount": amount, "date": day, "comment": comment})
        elif kind == "noauto":
            i = js_str(body.get("id") or "")[:100]
            if not i or not rk:
                return fail("id and rk required")
            dec["tx"][i] = {"to": "o", "at": at, "rk": rk}
        elif kind == "manualDel":
            dec["manual"] = [m for m in dec["manual"] if not (isinstance(m, dict) and m.get("id") == js_str(body.get("id") or ""))]
        else:
            return fail("unknown kind")
        return dec

    await env.kv.update(KEY, change)
    if "error" in outcome:
        return outcome
    await bump_version(env)
    return {"ok": True}
