"""Salaries seen in the bank, for the Employees tab and the fixed costs (port of salaries.js).

A salary = an outgoing transfer to a person with „ხელფას…“ in its comment. People are put together by personal ID and
by the account number without the currency. Left out: card payments, our own accounts, bank fees, the treasury,
companies (9-digit codes) and payments marked „არ არის ხარჯი“. Only reads.
"""

import asyncio
import re
from functools import cmp_to_key

from app.core.env import Env
from app.core.js import js_str, locale_cmp
from app.services.bank import load_bank_data, load_bank_settings, load_bank_state, load_payments
from app.services.expenses import bank_rows, load_marks

SALARY = re.compile(r"ხელფას")


def clean_iban(s) -> str:
    v = re.sub(r"\s+", "", js_str(s or "")).upper()
    return re.sub(r"^(GE\d{2}[A-Z]{2}\d{16})[A-Z]{3}$", r"\1", v)


def salary_people(rows: list) -> list:
    """bank_rows() → people, the last paid first; each person's transfers newest first."""
    lst = [{**r, "iban": clean_iban(r["iban"])} for r in rows
           if r["kind"] == "transfer" and not r["off"] and SALARY.search(r["purpose"]) and (r["tin"] or r["iban"])
           and not re.fullmatch(r"\d{9}", r["tin"]) and not re.match(r"GE\d{2}NB", r["iban"], re.I)]
    pid_of = {}
    for r in lst:
        if r["tin"] and r["iban"]:
            pid_of[r["iban"]] = r["tin"]
    people: dict = {}
    for r in lst:
        pid = r["tin"] or pid_of.get(r["iban"]) or ""
        key = pid or r["iban"]
        p = people.setdefault(key, {"name": "", "pid": pid, "ibans": [], "first": r["date"], "last": r["date"], "tx": [], "named": False})
        if r["to"] and (not p["name"] or (r["tin"] and not p["named"])):  # the name that comes with the personal ID is the bank's official one
            p["name"] = r["to"]
            p["named"] = bool(r["tin"])
        if r["iban"] and r["iban"] not in p["ibans"]:
            p["ibans"].append(r["iban"])
        p["first"] = min(p["first"], r["date"])
        p["last"] = max(p["last"], r["date"])
        p["tx"].append([r["id"], r["date"], r["amount"], r["bank"], r["purpose"]])
    out = []
    for p in people.values():
        q = {k: v for k, v in p.items() if k != "named"}
        q["tx"] = sorted(p["tx"], key=lambda t: t[1], reverse=True)
        out.append(q)

    def cmp(a, b):
        return locale_cmp(b["last"], a["last"]) or locale_cmp(a["name"], b["name"])

    return sorted(out, key=cmp_to_key(cmp))


async def build_salaries(env: Env) -> dict:
    settings, state, marks, data = await asyncio.gather(load_bank_settings(env), load_bank_state(env), load_marks(env), load_bank_data(env))
    rows = await load_payments(env, settings["historyFrom"])
    ours = {x.upper() for x in settings["bogAccounts"]}
    return {"people": salary_people(bank_rows(rows, data["recipients"], ours, settings["historyFrom"] or "2015-01-01", "9999-12-31", marks)),
            "bankFrom": settings["historyFrom"], "syncAt": state["lastSyncAt"]}
