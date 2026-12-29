"""The profit of a month, exactly as the Dashboard shows it.

The page does this in the browser: monthProfit, fixedTotals and appsMonth in web/dashboard/app.js, Salaries.link/line in
web/dashboard/salaries.js, AppInvoices.month in web/dashboard/invoices.js. This is the same calculation in Python, for the assistant.
tests/test_profit.py runs the page's own JavaScript and this file on the same data: change one and the test asks for the other.

    profit = income − food cost − write-offs − fixed costs − variable costs − what the delivery apps keep

In the month that is still running the fixed costs count by day, and the expected end of the month stands beside the profit (month_profit).

VAT is not taken off either; it stands beside the profit. Prices hold it already: VAT on sales = income − income ÷ 1.18. What was paid as VAT on
purchases is not known here, so this is not the VAT to pay.

Money owed to suppliers is NOT in the profit: the food is already counted when it is sold. It is given separately.
"""

import asyncio
import calendar
import math
import re
from datetime import date, timedelta

from app.core.clock import today
from app.core.env import Env
from app.core.js import clean_number, finite, js_str, num, round2
from app.services.apps import APPS, build_apps
from app.services.salaries import build_salaries
from app.services.syrve_reports import cached, syrve_monthly

APPS_VERSION = 1  # AppInvoices.VERSION: which reader made the kept invoices
VAT = 1.18  # as in services/menu.py and on the page
WO_KINDS = ("spoiled", "expired", "marketing")
_EPS = 2.220446049250313e-16


def _sum(values):
    """One after another, like the page's reduce(): Python's sum() corrects small errors on the way, so the last digit could differ."""
    s = 0
    for v in values:
        s += v
    return s


# ── salaries from the bank (web/dashboard/salaries.js) ───────────────────────
def _iban(s) -> str:
    return re.sub(r"^(GE\d{2}[A-Z]{2}\d{16})[A-Z]{3}$", r"\1", re.sub(r"\s+", "", js_str(s or "")).upper(), flags=re.A)


def _pid(s) -> str:
    return re.sub(r"\s+", "", js_str(s or ""))


def _words(x) -> list[str]:
    return re.findall(r"[^\W_]+", js_str(x or "").lower())


def salary_links(staff: dict | None, people: list | None) -> dict:
    """Which bank salaries belong to which employee, and which employees to which fixed-cost line."""
    emps = (staff or {}).get("employees") or []
    out: dict = {"byEmp": {}, "byLine": {}}
    for e in emps:
        out["byEmp"][e["id"]] = []
        if e.get("line"):
            out["byLine"].setdefault(e["line"], []).append(e)
    for p in people or []:
        e = next((x for x in emps if (p["pid"] and _pid(x.get("pid")) == p["pid"]) or _iban(x.get("iban")) in p["ibans"]), None)
        if e:
            out["byEmp"][e["id"]] += [x for x in p["tx"] if not e.get("from") or x[1] >= e["from"]]
    for tx in out["byEmp"].values():
        tx.sort(key=lambda x: x[1], reverse=True)
    return out


def _paid_in(tx: list, ym: str):
    return round2(_sum(x[2] for x in tx if x[1][:7] == ym))


def _prev_month(ym: str) -> str:
    y, m = map(int, ym.split("-"))
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def _kind_of(p: dict, emps: list) -> str:
    """A typed payee of a line with linked employees: "old" (no name), "bank" (one of the employees) or "typed"."""
    w = _words(p.get("name"))
    if not w:
        return "old"
    for e in emps:
        if (_pid(p.get("pid")) and _pid(p.get("pid")) == _pid(e.get("pid"))) or (_iban(p.get("iban")) and _iban(p.get("iban")) == _iban(e.get("iban"))):
            return "bank"
        if all(x in _words(e.get("name")) for x in w):
            return "bank"
    return "typed"


def _salary_line(links: dict | None, line_id: str, provs: list, ym: str, now: str) -> dict | None:
    linked = ((links or {}).get("byLine") or {}).get(line_id) or []
    if not linked:
        return None
    kinds = [_kind_of(p, linked) for p in provs]

    def money(lst):
        return round2(_sum(num(p.get("amount")) for p in lst))

    def paid_of(lst):
        return money([p for p in lst if (p.get("paid") or {}).get(ym)])

    bank = bank_paid = 0
    for e in linked:
        tx = links["byEmp"][e["id"]]
        paid = _paid_in(tx, ym)
        bank_paid += paid
        bank += max(paid, _paid_in(tx, _prev_month(ym))) if ym == now and e.get("active") is not False else paid
    bank, bank_paid = round2(bank), round2(bank_paid)
    people = [p for p, k in zip(provs, kinds, strict=True) if k == "typed"]
    typed = money(people)
    first = min((x[1][:7] for e in linked for x in links["byEmp"][e["id"]]), default="")
    if not bank and not (typed and first and ym >= first):
        old = [p for p, k in zip(provs, kinds, strict=True) if k == "old" and num(p.get("amount")) > 0]
        use = old or provs
        return {"amount": money(use), "paid": paid_of(use), "est": False}
    return {"amount": round2(bank + typed), "paid": round2(bank_paid + paid_of(people)), "est": bank > bank_paid}


# ── fixed and variable costs (web/dashboard/app.js) ──────────────────────────
def _providers(c: dict) -> list:
    provs = c.get("providers")
    if isinstance(provs, list) and provs:
        return provs
    return [{"name": "", "amount": finite(c.get("amount")), "paid": c.get("paid") or {}}]  # saved before a line could have several payees


def fixed_lines(fixed: dict, links: dict | None, ym: str, now: str) -> list[dict]:
    """→ [{category, amount, paid, est}]"""
    out = []
    for c in fixed.get("categories") or []:
        provs = _providers(c)
        line = _salary_line(links, c.get("id"), provs, ym, now) or {
            "amount": _sum(finite(p.get("amount")) for p in provs),
            "paid": _sum(finite(p.get("amount")) for p in provs if (p.get("paid") or {}).get(ym)), "est": False}
        out.append({"category": c, **line})
    return out


def fixed_totals(lines: list[dict]) -> dict:
    total, paid = _sum(x["amount"] for x in lines), _sum(x["paid"] for x in lines)
    return {"total": total, "unpaid": total - paid, "paid": paid, "est": any(x["est"] for x in lines)}


def variable_totals(variable: dict, ym: str) -> dict:
    entries = variable.get("entries") or []
    return {"month": _sum(finite(e.get("amount")) for e in entries if (e.get("date") or "").startswith(ym)),
            "unpaid": _sum(finite(e.get("amount")) for e in entries if not e.get("paid"))}  # unpaid from any month


# ── what the delivery apps keep (web/dashboard/invoices.js) ──────────────────
def _r2(x: float) -> float | int:
    return clean_number(math.floor((x + _EPS) * 100 + 0.5) / 100)


def _shift(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _sold(daily: dict | None, src: str, frm: str, to: str):
    return _r2(_sum(v for d, v in ((daily or {}).get(src) or {}).items() if frm <= d <= to))


def _first_day(daily: dict | None, src: str) -> str:
    """The first day Syrve has this app's sales; before it they aren't in the income."""
    return min((d for d, v in ((daily or {}).get(src) or {}).items() if v), default="")


def _adds_in(i: dict, daily: dict | None) -> bool:
    """Wolt's later additions to orders: does Syrve have them already?"""
    first = _first_day(daily, i["src"])
    if i.get("corr") or not first or i["from"] < first or not i["adds"]:
        return False
    syrve = _sold(daily, i["src"], i["from"], i["to"])
    return abs(_r2(i["net"] + i["adds"] - syrve)) < abs(_r2(i["net"] - syrve))


def apps_first_month(inv: list) -> str:
    """The first month whose invoices we have from its first day."""
    frm = min((i["from"] for i in inv), default="")
    return "" if not frm else frm[:7] if frm.endswith("-01") else _shift(frm[:7] + "-28", 5)[:7]


def apps_month(inv: list, daily: dict | None, ym: str) -> dict | None:
    """AppInvoices.month: None for a month before the invoices, else {apps: {wolt, glovo, bolt}, total}."""
    start = apps_first_month(inv)
    if not start or ym < start:
        return None
    a = ym + "-01"
    z = _shift(_shift(ym + "-28", 5)[:8] + "01", -1)

    def cost_of(i):
        return _r2(_r2(_sum(x["amt"] for x in i["lines"])) - (0 if _adds_in(i, daily) else i["adds"]))

    out = {}
    for src in APPS:
        lst = [i for i in inv if i["src"] == src]
        o: dict = {"src": src, "sales": _sold(daily, src, a, z), "gross": 0, "promo": 0, "net": 0, "adds": 0, "vat": 0, "billed": 0, "payout": 0, "cash": 0,
                   "carry": 0, "lines": [], "ids": [], "estSales": 0, "estDays": 0, "est": 0, "rate": 0, "outside": 0, "cost": 0}
        first = _first_day(daily, src)
        for i in lst:
            if i["to"] < a or i["from"] > z:
                continue
            lo, hi = max(i["from"], a), min(i["to"], z)
            part = 1
            if i["from"] < a or i["to"] > z:  # it crosses months (Bolt's weeks): divided by its daily sales
                by = {src: i["days"]} if i.get("days") else daily
                every, here = _sold(by, src, i["from"], i["to"]), _sold(by, src, lo, hi)
                part = here / every if every > 0 else (_days(lo, hi) + 1) / (_days(i["from"], i["to"]) + 1)
            if not part:
                continue
            o["ids"].append(i.get("id"))
            for f in ("gross", "promo", "net", "payout", "cash", "carry"):
                o[f] += i[f] * part
            if not _adds_in(i, daily):
                o["adds"] += i["adds"] * part
            o["billed"] += cost_of(i) * part
            if not first or i["to"] < first:
                o["outside"] += cost_of(i) * part
            elif i["from"] < first:
                o["outside"] += cost_of(i) * part * max(0, 1 - _sold(daily, src, lo, hi) / (i["net"] * part or 1))
            for x in i["lines"]:
                y = next((y for y in o["lines"] if y["k"] == x["k"] and y["label"] == (x.get("label") or "")), None)
                if y:
                    y["amt"] += x["amt"] * part
                    y["vat"] += x["vat"] * part
                else:
                    o["lines"].append({"k": x["k"], "label": x.get("label") or "", "amt": x["amt"] * part, "vat": x["vat"] * part})
                o["vat"] += x["vat"] * part
        unbilled = [v for d, v in ((daily or {}).get(src) or {}).items()
                    if v and a <= d <= z and not any(not i.get("corr") and i["from"] <= d <= i["to"] for i in lst)]
        o["estDays"], o["estSales"] = len(unbilled), _r2(_sum(unbilled))
        # the app's average: invoices of this month and the 31 days before it, else the four nearest ones
        real = [i for i in lst if not i.get("corr") and i["net"] > 0]
        ref = [i for i in real if i["to"] >= _shift(a, -31) and i["from"] <= z] or sorted(real, key=lambda i: abs(_days(a, i["from"])))[:4]
        net = _r2(_sum(i["net"] for i in ref))
        o["rate"] = _r2(_sum(cost_of(i) for i in ref)) / net if net else 0
        o["est"] = _r2(o["estSales"] * o["rate"])
        for f in ("gross", "promo", "net", "adds", "vat", "billed", "payout", "cash", "carry", "outside"):
            o[f] = _r2(o[f])
        for x in o["lines"]:
            x["amt"], x["vat"] = _r2(x["amt"]), _r2(x["vat"])
        o["cost"] = _r2(o["billed"] - o["outside"] + o["est"])
        out[src] = o
    fields = ("sales", "gross", "promo", "net", "adds", "vat", "billed", "payout", "cash", "carry", "estSales", "est", "outside", "cost")
    total: dict = {f: _r2(_sum(out[s][f] for s in APPS)) for f in fields}
    total["lines"] = []
    for s in APPS:
        for x in out[s]["lines"]:
            y = next((y for y in total["lines"] if y["k"] == x["k"] and y["label"] == x["label"]), None)
            if y:
                y["amt"] = _r2(y["amt"] + x["amt"])
            else:
                total["lines"].append(dict(x))
    return {"apps": out, "total": total}


# ── the profit ───────────────────────────────────────────────────────────────
def month_days(ym: str, today: str | None) -> tuple[int, int] | None:
    """monthDays: (day of the month, days in the month) when today is in the month, else None (a finished month)."""
    if not today or today[:7] != ym:
        return None
    y, mo = map(int, ym.split("-"))
    return int(today[8:10]), calendar.monthrange(y, mo)[1]


def month_profit(m: dict, fixed_total: float, variable: dict, apps: dict | None = None, today: str | None = None) -> dict:
    """monthProfit: m is one month of syrve_monthly(). Goods typed into Variable costs are left out when Syrve's food cost is known:
    that food is in the food cost already.

    The month that is still running counts its fixed costs by day (fixed = whole × day ÷ days), so the profit so far is not lowered
    by rent that is not due yet. expected = the end of the month at the pace so far: income, food cost, write-offs and the apps'
    costs × days ÷ day, variable costs as typed, fixed costs whole. Finished months: fixed whole, day, days and expected None."""
    mine = [e for e in variable.get("entries") or [] if (e.get("date") or "").startswith(m["month"])]
    goods = _sum(finite(e.get("amount")) for e in mine if e.get("type") == "goods")
    other = _sum(finite(e.get("amount")) for e in mine if e.get("type") != "goods")
    from_syrve = m.get("cost") is not None
    food = finite(m["cost"]) if from_syrve else goods
    apps_cost = apps["total"]["cost"] if apps else 0
    writeoff = _sum(finite(m["writeoffs"].get(k)) for k in WO_KINDS) if from_syrve and m.get("writeoffs") else 0
    income = finite(m["income"])
    run = month_days(m["month"], today)
    share = run[0] / run[1] if run else 1
    fixed, var = fixed_total * share, other if from_syrve else 0
    profit, vat = income - food - writeoff - fixed - var - apps_cost, income - income / VAT
    expected = (income - food - writeoff - apps_cost) / share - var - fixed_total if run else None
    return {"food": food, "writeoff": writeoff, "woFailed": from_syrve and not m.get("writeoffs"), "fromSyrve": from_syrve, "fixed": fixed,
            "fixedMonth": fixed_total, "day": run[0] if run else None, "days": run[1] if run else None,
            "variable": var, "hasApps": bool(apps) and (apps["total"]["sales"] > 0 or apps_cost > 0), "appsCost": apps_cost,
            "appsEst": apps["total"]["est"] if apps else 0,
            "profit": profit, "vat": vat, "afterVat": profit - vat, "expected": expected}


async def load_months(env: Env) -> dict:
    """The last 12 months like the Monthly tab, oldest first: {months: [{month, income, …, profit, fixedLines, apps}], now, unread, …}.
    Raises what Syrve raises when it doesn't answer: a missing income is never shown as zero."""
    monthly, apps, sal, fixed, variable, staff = await asyncio.gather(
        cached(env, "monthly4", 900, False, lambda: syrve_monthly(env)), build_apps(env, APPS_VERSION), build_salaries(env),
        env.kv.get("dash:data:fixed", "json"), env.kv.get("dash:data:variable", "json"), env.kv.get("dash:data:staff", "json"))
    fixed, variable = fixed if isinstance(fixed, dict) else {}, variable if isinstance(variable, dict) else {}
    day = today(env)
    links, now = salary_links(staff if isinstance(staff, dict) else {}, sal["people"]), day[:7]
    months = []
    for m in monthly["months"]:
        a = apps_month(apps["inv"], monthly["apps"], m["month"]) if monthly.get("apps") else None
        lines = fixed_lines(fixed, links, m["month"], now)
        f = fixed_totals(lines)
        months.append({**m, **month_profit(m, f["total"], variable, a, day), "fixedEst": f["est"], "fixedLines": lines, "apps": a,
                       "variableLines": [e for e in variable.get("entries") or [] if (e.get("date") or "").startswith(m["month"])]})
    return {"months": months, "now": now, "unread": len(apps["todo"]), "costError": monthly.get("costError") or "", "readAt": monthly.get("_at"),
            "salariesAt": sal.get("syncAt"), "fixed": fixed, "variable": variable, "links": links}
