"""Money: profit, supplier debts, payments without a pair, expenses, what is left to pay, a forecast.

Everything comes from the services the Dashboard uses (profit.py is compared with the page's own JavaScript in tests).
"""

import calendar
import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from pydantic import Field

from app.ai.cache import digest
from app.ai.tools import ROWS, Args, NotFound, Result, Tool, closest, gel, local_time, money, percent
from app.core.clock import today
from app.core.env import Env
from app.core.kv import dumps
from app.services import bank, debts, expenses, profit
from app.services.salaries import SALARY
from app.services.syrve_reports import cached, syrve_live

MONTH = r"^20\d\d-(0[1-9]|1[0-2])$"
DAY = r"^20\d\d-\d\d-\d\d$"
TYPED = ("dash:data:fixed", "dash:data:variable", "dash:data:staff")
BANK = ("dash:bank:settings", "dash:bank:ver", "dash:debts2:decisions", "dash:exp:marks")
LINES = {"rent": "ქირა", "utilities": "კომუნალური", "internet": "ინტერნეტი", "salaries": "ხელფასები", "program": "პროგრამის მომსახურება",
         "cleaning": "დასუფთავება", "outsourcing": "აუთსორსინგი"}
WRITEOFFS = {"spoiled": "გაფუჭებული პროდუქცია", "expired": "ვადაგასული პროდუქცია", "marketing": "ჩამოწერა მარკეტინგი"}
VARIABLE = {"goods": "საქონელი", "jars": "ქილები", "packaging": "შეფუთვა", "other": "სხვა"}
APP_LINES = {"takeaway": "takeaway fee", "delivery": "delivery fee", "commission": "commission", "plus": "subscription (Wolt+, Prime, Bolt Plus)", "adds": "additions", "ads": "ads",
             "campfee": "campaign fee", "credits": "credits", "refund": "refunds and incidents", "platform": "platform fee", "share": "the app's own part of campaigns", "other": "other"}
# what lowers the profit, in the order of the page: key, Georgian and English name
PARTS = (("food_cost", "თვითღირებულება", "Food cost"), ("write_offs", "ჩამოწერები", "Write-offs"), ("fixed_costs", "ფიქსირებული ხარჯები", "Fixed costs"),
         ("variable_costs", "ცვალებადი ხარჯები", "Variable costs"), ("delivery_apps", "აპების საკომისიო", "Delivery apps' costs"))
HOW = ("profit = income − food cost − write-offs − fixed costs − variable costs − what Wolt, Glovo and Bolt keep. Food cost is Syrve's cost price of what was sold. "
       "Money owed to suppliers is separate and is not part of the profit. The profit is before VAT, as in the Monthly tab. vat_on_sales = income − income ÷ 1.18 (prices hold the VAT); "
       "profit_after_vat = profit − vat_on_sales. The VAT paid on purchases is not in the app: vat_on_sales is not the VAT to pay, and the real result may be better than profit_after_vat. "
       "In the month that is still running the fixed costs count by day (fixed_costs = fixed_costs_whole_month × days so far ÷ days of the month), as on the Dashboard, "
       "and expected_profit_at_this_pace is the Dashboard's end of the month: income, food cost, write-offs and the apps' costs at the same pace, variable costs as typed, fixed costs whole. "
       "month_forecast gives a closer estimate by weekday.")


def line_name(c: dict) -> str:
    return c.get("name") or LINES.get(c.get("key") or "") or "?"


# ── profit ───────────────────────────────────────────────────────────────────
class MonthArgs(Args):
    month: str | None = Field(None, pattern=MONTH, description="YYYY-MM; empty = this month")
    compare_with: str | None = Field(None, pattern=MONTH, description="YYYY-MM; empty = the month before it")


def _parts(m: dict) -> dict:
    return {"income": gel(m["income"]), "food_cost": gel(m["food"]), "write_offs": gel(m["writeoff"]), "fixed_costs": gel(m["fixed"]), "variable_costs": gel(m["variable"]),
            "delivery_apps": gel(m["appsCost"]), "profit": gel(m["profit"]), "vat_on_sales": gel(m["vat"]), "profit_after_vat": gel(m["afterVat"]),
            "fixed_costs_whole_month": gel(m["fixedMonth"]), "expected_profit_at_this_pace": None if m["expected"] is None else gel(m["expected"])}


def _warnings(d: dict, m: dict, day: str) -> list[str]:
    w = []
    if m["month"] == d["now"]:
        y, mo = map(int, m["month"].split("-"))
        w.append(f"{m['month']} is unfinished: day {int(day[8:])} of {calendar.monthrange(y, mo)[1]}. Income, food cost and apps are so far; fixed costs count by day "
                 f"({gel(m['fixed'])} of {gel(m['fixedMonth'])} GEL), as on the Dashboard.")
    if m["fixedEst"]:
        w.append(f"{m['month']}: salaries are partly an estimate, because not all of them are in the bank yet.")
    if m["appsEst"]:
        w.append(f"{m['month']}: {gel(m['appsEst'])} GEL of the delivery apps' costs is an estimate for days without an invoice.")
    if m["woFailed"]:
        w.append(f"{m['month']}: write-offs could not be read, so the profit is without them.")
    if not m["fromSyrve"]:
        w.append(f"{m['month']}: Syrve gave no food cost, so the goods typed into Variable costs are used instead.")
    if d["unread"]:
        w.append(f"{d['unread']} delivery app invoices are not read yet.")
    return w


def _pick(d: dict, ym: str) -> dict:
    m = next((m for m in d["months"] if m["month"] == ym), None)
    if not m:
        raise NotFound(f"there are numbers only for {d['months'][0]['month']} to {d['months'][-1]['month']}")
    return m


async def month_profit(env: Env, a: MonthArgs, user) -> Result:
    d, day = await profit.load_months(env), today(env)
    ym = a.month or d["now"]
    m = _pick(d, ym)
    p = _parts(m)
    inc = p["income"]
    lowers = sorted(({"name": ka, "name_en": en, "key": k, "amount": p[k], "percent_of_income": percent(p[k], inc)} for k, ka, en in PARTS), key=lambda x: -x["amount"])
    app = m["apps"]
    data = {"month": ym, "finished": ym != d["now"], "income": inc, "profit": p["profit"], "profit_percent_of_income": percent(p["profit"], inc), "vat_on_sales": p["vat_on_sales"], "profit_after_vat": p["profit_after_vat"], "what_lowers_it": lowers,
            "fixed_costs_whole_month": p["fixed_costs_whole_month"], **({"days_so_far": m["day"], "days_of_the_month": m["days"], "expected_profit_at_this_pace": p["expected_profit_at_this_pace"]} if m["day"] else {}),
            "fixed_cost_lines": sorted(({"name": line_name(x["category"]), "amount": gel(x["amount"]), "estimate": x["est"]} for x in m["fixedLines"] if x["amount"]), key=lambda x: -x["amount"])[:15],
            "write_off_kinds": {WRITEOFFS[k]: gel(v) for k, v in (m.get("writeoffs") or {}).items() if v and k in WRITEOFFS},
            "delivery_app_costs": {s: {"sales": gel(x["sales"]), "cost": gel(x["cost"]), "percent_of_sales": percent(x["cost"], x["sales"])} for s, x in app["apps"].items() if x["sales"] or x["cost"]} if app else {},
            "delivery_app_cost_kinds": {APP_LINES.get(x["k"], x["k"]) + (f": {x['label']}" if x["label"] else ""): gel(x["amt"]) for x in sorted(app["total"]["lines"], key=lambda x: -x["amt"])[:8]} if app else {},
            "how": HOW}
    by_kind: dict = defaultdict(float)
    for e in m["variableLines"]:
        if e.get("type") != "goods" or not m["fromSyrve"]:
            by_kind[VARIABLE.get(e.get("type") or "other", "სხვა")] += profit.finite(e.get("amount"))
    data["variable_cost_kinds"] = {k: gel(v) for k, v in by_kind.items() if v}
    other = a.compare_with or profit._prev_month(ym)
    before = next((x for x in d["months"] if x["month"] == other), None)
    warn = _warnings(d, m, day)
    if before and before["income"]:
        b = _parts(before)
        change = [{"name": "შემოსავალი", "name_en": "Income", "before": b["income"], "now": inc, "effect_on_profit": gel(inc - b["income"])}]
        change += [{"name": ka, "name_en": en, "before": b[k], "now": p[k], "effect_on_profit": gel(b[k] - p[k])} for k, ka, en in PARTS]
        data["compared_with"] = {"month": other, "income": b["income"], "profit": b["profit"], "profit_after_vat": b["profit_after_vat"], "profit_change": gel(p["profit"] - b["profit"]),
                                 "causes": sorted((x for x in change if x["effect_on_profit"]), key=lambda x: -abs(x["effect_on_profit"]))}
        if d["now"] in (ym, other):
            warn.append("An unfinished month is compared with a full one: the difference is not a real change yet.")
        warn += [w for w in _warnings(d, before, day) if w not in warn]
    facts = [("შემოსავალი", "Income", money(inc)), *((x["name"], x["name_en"], money(-x["amount"])) for x in lowers if x["amount"]), ("მოგება", "Profit", money(p["profit"])), ("დღგ გაყიდვებზე", "VAT on sales", money(p["vat_on_sales"])),
             ("მოგება დღგ-ს შემდეგ", "Profit after VAT", money(p["profit_after_vat"]))]
    if m["day"]:
        facts.append(("მოსალოდნელი მოგება თვის ბოლოს (შეფასება)", "Expected profit at month end (estimate)", money(p["expected_profit_at_this_pace"])))
    return Result(data, (ym + "-01", _month_end(ym, day)), local_time(env, d["readAt"]), warn, facts)


def _month_end(ym: str, day: str) -> str:
    y, m = map(int, ym.split("-"))
    return min(f"{ym}-{calendar.monthrange(y, m)[1]:02d}", day) if ym == day[:7] else f"{ym}-{calendar.monthrange(y, m)[1]:02d}"


class NoArgs(Args):
    pass


async def profit_by_month(env: Env, a: NoArgs, user) -> Result:
    d, day = await profit.load_months(env), today(env)
    rows = [{"month": m["month"], "finished": m["month"] != d["now"], **_parts(m), "profit_percent_of_income": percent(m["profit"], m["income"])} for m in d["months"] if m["income"]]
    if not rows:
        raise NotFound("Syrve has no income in the last 12 months")
    done = [r for r in rows if r["finished"]]
    data = {"months": rows, "how": HOW}
    if done:
        data |= {"best_finished_month": max(done, key=lambda r: r["profit"])["month"], "worst_finished_month": min(done, key=lambda r: r["profit"])["month"],
                 "average_profit_of_finished_months": gel(sum(r["profit"] for r in done) / len(done)), "average_income_of_finished_months": gel(sum(r["income"] for r in done) / len(done))}
    warn = [w for m in d["months"] if m["income"] for w in _warnings({**d, "unread": 0}, m, day)][-8:]
    return Result(data, (rows[0]["month"] + "-01", day), local_time(env, d["readAt"]), warn, [(r["month"], r["month"], money(r["profit"])) for r in rows])


# ── supplier debts ───────────────────────────────────────────────────────────
async def load_debts(env: Env) -> dict:
    """The Debts tab's result. The page also reads new waybills from rs.ge first; here only what is already saved is used."""
    version, saved = await bank.load_version(env), await env.kv.get("dash:cache:debts-result8")
    if saved and saved.startswith(version + "\n"):
        return json.loads(saved[len(version) + 1:])
    r = await debts.build_debts(env)
    await env.kv.put("dash:cache:debts-result8", version + "\n" + dumps(r))
    return r


def _open_waybills(s: dict) -> list[dict]:
    """The waybills not covered yet, when the payments and returns cover the oldest ones first (the same way the debt itself is counted: all together)."""
    left, out = s["amount"] - s["owed"], []
    for num, day, amount, _confirmed in sorted(s["waybills"], key=lambda w: w[1]):
        covered = min(max(left, 0), amount)
        left -= amount
        if amount - covered > 0.005:
            out.append({"waybill": num, "date": day, "amount": gel(amount), "still_unpaid": gel(amount - covered)})
    return out


def _debts_state(env: Env, d: dict) -> tuple[str, list[str]]:
    b, w = d["bank"], []
    if not (b["configured"]["bog"] or b["configured"]["tbc"]):
        raise NotFound("the banks are not connected, so payments to suppliers are unknown and the debts can't be counted")
    if not d["totals"]["waybills"]:
        raise NotFound("no waybills from rs.ge are saved yet, so the debts can't be counted")
    if b["errors"]:
        w.append("The last reading of a bank failed, so the newest payments may be missing.")
    n = len(d["problems"]["name"]) + len(d["problems"]["purpose"]) + len(d["cards"]["open"])
    if n:
        w.append(f"{n} payments or payees are not matched to a supplier yet, so some debts may really be smaller.")
    if b["settings"]["historyFrom"]:
        w.append(f"Counted from {b['settings']['historyFrom']}; older debts are not included.")
    at = b["lastSyncAt"] and datetime.fromisoformat(b["lastSyncAt"].replace("Z", "+00:00")).timestamp() * 1000
    return local_time(env, at) if at else "", w


class DebtArgs(Args):
    supplier: str = Field("", max_length=100, description="a supplier's name in any spelling; empty = all suppliers")


async def supplier_debts(env: Env, a: DebtArgs, user) -> Result:
    d = await load_debts(env)
    synced, warn = _debts_state(env, d)
    owing = [s for s in d["suppliers"] if s["owed"] > 0]
    since = d["bank"]["settings"]["historyFrom"]
    period = (since, today(env)) if since else None

    def row(s):
        unpaid = _open_waybills(s) if s["owed"] > 0 else []
        old = unpaid[0] if unpaid else None
        return {"supplier": s["name"], "owed": gel(s["owed"]), "percent_of_all_debts": percent(s["owed"], d["total"]) if s["owed"] > 0 else None,
                "oldest_unpaid_waybill": old and {**old, "days_ago": (date.fromisoformat(today(env)) - date.fromisoformat(old["date"])).days},
                "payments_to_check": s["cards"] + s["purpose"] + len(s["versions"])}, unpaid

    if a.supplier:
        names = closest(a.supplier, [s["name"] for s in d["suppliers"]])
        if not names:
            raise NotFound(f"no supplier like „{a.supplier}“. Suppliers with a debt: " + ", ".join(s["name"] for s in owing[:ROWS]))
        rows = []
        for s in [s for s in d["suppliers"] if s["name"] in names][:5]:
            r, unpaid = row(s)
            rows.append({**r, "waybills_total": gel(s["amount"]), "returns": gel(s["returns"]), "paid": gel(s["paid"] + s["manual"]), "unpaid_waybills": unpaid[:ROWS], "unpaid_waybills_count": len(unpaid)})
        data = {"suppliers": rows, "note": "owed below zero = paid too much. Payments are taken to cover the oldest waybills first."}
        return Result(data, period, synced, warn, [(r["supplier"], r["supplier"], money(r["owed"])) for r in rows])
    rows = [row(s)[0] for s in owing[:ROWS]]
    data = {"total_owed": gel(d["total"]), "suppliers_owed": len(owing), "suppliers": rows, "truncated": len(owing) > ROWS,
            "paid_too_much": [{"supplier": x["name"], "excess": gel(x["excess"])} for x in d["over"][:10]], "note": "Payments are taken to cover the oldest waybills first."}
    return Result(data, period, synced, warn, [("სულ ვალი", "Owed in total", money(d["total"])), *((r["supplier"], r["supplier"], money(r["owed"])) for r in rows[:15])])


# ── payments without a pair ──────────────────────────────────────────────────
def ref(*parts) -> str:
    return "p" + digest("payment", *parts)[:8]


def to_check(d: dict) -> list[dict]:
    """Every payment or payee waiting for a decision, with what the decision needs. `do` never goes to a model."""
    out = []
    for g in d["problems"]["name"]:
        out.append({"ref": ref("rcp", g["rk"]), "kind": "the payee's name is like a supplier's", "payee": g["name"], "payments": g["count"], "amount": g["amount"], "date": g["tx"][0][1] if g["tx"] else "",
                    "may_be": [v["name"] for v in g["versions"]], "do": {"rk": g["rk"]}, "tins": {v["name"]: v["tin"] for v in g["versions"]}})
    for p in d["problems"]["purpose"]:
        out.append({"ref": ref("tx", p["id"]), "kind": "the transfer's purpose names a supplier", "payee": p["name"], "payments": 1, "amount": p["amount"], "date": p["date"],
                    "may_be": [v["name"] for v in p["versions"]], "do": {"rk": p["rk"], "id": p["id"]}, "tins": {v["name"]: v["tin"] for v in p["versions"]}})
    for c in d["cards"]["open"]:
        near = {**{s["name"]: s["tin"] for s in c["suggest"]}, **{s["name"]: s["tin"] for s in c["names"]}}
        out.append({"ref": ref("tx", c["id"]), "kind": "a card payment without a supplier", "payee": c["shopKa"] or c["shop"], "payments": 1, "amount": c["amount"], "date": c["buy"],
                    "may_be": list(near), "do": {"rk": c["rk"], "id": c["id"]}, "tins": near})
    for g in d["noWaybill"]["open"]:
        out.append({"ref": ref("rcp", g["rk"]), "kind": "the payee has no waybills", "payee": g["name"], "payments": g["count"], "amount": g["amount"], "date": g["tx"][0][1] if g["tx"] else "",
                    "may_be": [], "do": {"rk": g["rk"]}, "tins": {}})
    return sorted(out, key=lambda x: -x["amount"])


class CheckArgs(Args):
    supplier: str = Field("", max_length=100, description="only payments that may belong to this supplier; empty = all")


async def payments_to_check(env: Env, a: CheckArgs, user) -> Result:
    d = await load_debts(env)
    synced, warn = _debts_state(env, d)
    rows = to_check(d)
    if a.supplier:
        names = set(closest(a.supplier, [s["name"] for s in d["suppliers"]]))
        rows = [r for r in rows if names & set(r["may_be"])]
    kinds: dict = {}
    for r in rows:
        k = kinds.setdefault(r["kind"], {"count": 0, "amount": 0})
        k["count"], k["amount"] = k["count"] + 1, gel(k["amount"] + r["amount"])
    data = {"count": len(rows), "total_amount": gel(sum(r["amount"] for r in rows)), "by_kind": kinds,
            "payments": [{k: v for k, v in r.items() if k not in ("do", "tins")} for r in rows[:20]], "truncated": len(rows) > 20,
            "note": "None of these is certain. A person decides; propose_debt_match prepares the decision."}
    return Result(data, None, synced, [w for w in warn if "not matched" not in w], [(r["payee"], r["payee"], money(r["amount"])) for r in rows[:15]])


# ── expenses ─────────────────────────────────────────────────────────────────
class ExpenseArgs(Args):
    from_day: str = Field(pattern=DAY, description="YYYY-MM-DD")
    to_day: str = Field(pattern=DAY, description="YYYY-MM-DD, included")
    who: str = Field("", max_length=100, description="only money paid to this payee; empty = all")


EX_KINDS = {"transfer": "bank transfer", "card": "card", "fee": "bank fee", "cash": "cash from the till"}


SALARIES = "ხელფასები"


def payee(x: dict) -> str:
    """Who got the money. A person's salary is not shown under the person's name."""
    return SALARIES if SALARY.search(x["purpose"] or "") else x["toKa"] or x["to"] if x["kind"] == "card" else x["to"] or "?"


def spent_rows(r: dict, frm: str) -> tuple[list[dict], list[str]]:
    """The rows of build_expenses that count as spending, and what is missing among them."""
    warn = []
    if r["cash"]["error"]:
        warn.append("Cash payments could not be read from Syrve, so they are missing here (not zero).")
    if r["cash"]["pending"]:
        warn.append(f"Cash payments of {r['cash']['pending']} shifts are not read yet, so the cash is not complete.")
    if r["bankFrom"] and frm < r["bankFrom"]:
        warn.append(f"Bank payments are known only from {r['bankFrom']}.")
    return [x for x in r["rows"] if not x["off"] and x["kind"] in EX_KINDS], warn


async def money_spent(env: Env, a: ExpenseArgs, user) -> Result:
    if a.from_day > a.to_day:
        raise NotFound("from_day is after to_day")
    r = await expenses.build_expenses(env, a.from_day, a.to_day)
    rows, warn = spent_rows(r, a.from_day)
    if a.who:
        names = set(closest(a.who, list({payee(x) for x in rows})))
        rows = [x for x in rows if payee(x) in names]
        if not rows:
            raise NotFound(f"no payment to „{a.who}“ in this period")
    total = sum(x["amount"] for x in rows)
    by_payee: dict = {}
    by_kind: dict = {}
    for x in rows:
        g = by_payee.setdefault(payee(x), {"paid_to": payee(x), "amount": 0, "payments": 0})
        g["amount"], g["payments"] = g["amount"] + x["amount"], g["payments"] + 1
        by_kind[EX_KINDS[x["kind"]]] = by_kind.get(EX_KINDS[x["kind"]], 0) + x["amount"]
    lst = sorted(by_payee.values(), key=lambda g: -g["amount"])
    data = {"total_spent": gel(total), "payments": len(rows), "by_kind": {k: gel(v) for k, v in by_kind.items()}, "payees": len(lst),
            "biggest": [{**g, "amount": gel(g["amount"]), "percent_of_total": percent(g["amount"], total)} for g in lst[:ROWS]], "truncated": len(lst) > ROWS,
            "note": "Money that left the bank accounts and the till in these days. It is not the same as the costs in the profit: a payment can be for goods of another month."}
    if a.who or len(rows) <= 15:
        data["each_payment"] = [{"ref": ref("exp", x["id"]), "date": x["date"], "amount": gel(x["amount"]), "paid_to": payee(x), "how": EX_KINDS[x["kind"]]} for x in rows[:ROWS]]
    return Result(data, (a.from_day, a.to_day), "", warn, [("სულ დაიხარჯა", "Spent in total", money(total)), *((g["paid_to"], g["paid_to"], money(g["amount"])) for g in lst[:15])])


# ── left to pay ──────────────────────────────────────────────────────────────
async def left_to_pay(env: Env, a: NoArgs, user) -> Result:
    d = await load_debts(env)
    synced, warn = _debts_state(env, d)
    from app.services.salaries import build_salaries

    ym = today(env)[:7]
    fixed, variable, staff = [await env.kv.get(k, "json") or {} for k in TYPED]
    lines = profit.fixed_lines(fixed, profit.salary_links(staff, (await build_salaries(env))["people"]), ym, ym)
    f, v = profit.fixed_totals(lines), profit.variable_totals(variable, ym)
    unpaid = sorted(({"name": line_name(x["category"]), "left": gel(x["amount"] - x["paid"]), "due_day": str(x["category"].get("dueDay") or "")} for x in lines if x["amount"] - x["paid"] > 0.005), key=lambda x: -x["left"])
    if f["est"]:
        warn.append("Salaries of this month are partly an estimate.")
    data = {"left_in_total": gel(f["unpaid"] + v["unpaid"] + d["total"]), "suppliers": gel(d["total"]), "fixed_costs_this_month": gel(f["unpaid"]), "variable_costs": gel(v["unpaid"]),
            "unpaid_fixed_lines": unpaid[:ROWS], "note": "The same as „დარჩენილი გადასახდელი“ on the Main page: unpaid fixed costs of this month, unpaid variable costs of any month, debts to suppliers."}
    return Result(data, None, synced, warn, [("დარჩენილი გადასახდელი", "Left to pay", money(data["left_in_total"])), ("მომწოდებლები", "Suppliers", money(d["total"])),
                                             ("ფიქსირებული ხარჯები", "Fixed costs", money(f["unpaid"])), ("ცვალებადი ხარჯები", "Variable costs", money(v["unpaid"]))])


# ── sales of some days ───────────────────────────────────────────────────────
class DaysArgs(Args):
    from_day: str = Field(pattern=DAY, description="YYYY-MM-DD")
    to_day: str = Field(pattern=DAY, description="YYYY-MM-DD, included; the same as from_day for one day")


async def sales_between(env: Env, a: DaysArgs, user) -> Result:
    """The same reading as Dashboard → „შემოსავალი ახლა", kept in the same place."""
    day = today(env)
    frm, to = a.from_day, min(a.to_day, day)
    if frm > to:
        raise NotFound("these days have not come yet, or from_day is after to_day")
    if (date.fromisoformat(to) - date.fromisoformat(frm)).days > 92:
        raise NotFound("at most 93 days at once; for whole months use profit_by_month")
    r = await cached(env, f"live4:{frm}:{to}", 60 if to == day else 3600, False, lambda: syrve_live(env, frm, to))
    pays = [p for p in r.get("byPayType") or [] if not p.get("kind") and p["sum"]]
    days = [{"day": x["day"], "sales": gel(x.get("net", x["sum"])), **({"orders": x["orders"]} if "orders" in x else {})} for x in r.get("byDay") or []]
    data = {"sales": gel(r["total"]), "orders": r["orders"], "average_order": gel(r["total"] / r["orders"]) if r["orders"] else None,
            "by_payment_type": [{"name": p["name"], "sales": gel(p["sum"]), "percent": percent(p["sum"], r["total"])} for p in sorted(pays, key=lambda p: -p["sum"])[:15]],
            "by_day": days[-31:], "days_shown": min(31, len(days)), "days_with_sales": sum(1 for x in days if x["sales"] > 0)}
    if "income" in r:
        data["income_with_marketing_and_write_offs_as_on_the_page"] = gel(r["income"])
    if len(days) > 1:
        data |= {"best_day": max(days, key=lambda x: x["sales"]), "worst_day_with_sales": min((x for x in days if x["sales"] > 0), key=lambda x: x["sales"], default=None)}
    warn = ["Wolt, Glovo and Bolt are payment types here: their sales before the apps' costs."]
    if to == day:
        warn.append("Today is not finished: its sales are so far.")
    return Result(data, (frm, to), warnings=warn, facts=[("გაყიდვები", "Sales", money(r["total"])), ("შეკვეთები", "Orders", str(r["orders"])), *((p["name"], p["name"], money(p["sum"])) for p in pays[:10])])


# ── forecast ─────────────────────────────────────────────────────────────────
WEEKS = 8


async def month_forecast(env: Env, a: NoArgs, user) -> Result:
    """This month's end: the days left × the plain average of the same weekday in the last 8 weeks."""
    day = date.fromisoformat(today(env))
    frm, to = day - timedelta(days=7 * WEEKS), day - timedelta(days=1)
    d = await profit.load_months(env)
    m = _pick(d, d["now"])
    sales = await cached(env, f"assist-days1:{frm}:{to}", 6 * 3600, False, lambda: syrve_live(env, frm.isoformat(), to.isoformat()))
    by_day = {x["day"]: x.get("net", x["sum"]) for x in sales["byDay"]}
    if not by_day:
        raise NotFound("Syrve gave no sales by day, so there is nothing to average")
    first = date.fromisoformat(min(by_day))
    per: dict = defaultdict(list)
    for i in range((to - first).days + 1):
        x = first + timedelta(days=i)
        per[x.weekday()].append(by_day.get(x.isoformat(), 0))  # a closed day counts as zero
    avg = {k: sum(v) / len(v) for k, v in per.items()}
    last = calendar.monthrange(day.year, day.month)[1]
    ahead = [day.replace(day=n) for n in range(day.day, last + 1)]  # today is not finished: it is taken at its average
    before_today = m["income"] - await _today_income(env, day.isoformat())
    more = sum(avg.get(x.weekday(), 0) for x in ahead)
    income = before_today + more
    share = (m["food"] + m["writeoff"] + m["appsCost"]) / m["income"] if m["income"] else None
    p = _parts(m)
    data = {"estimate": True, "month": d["now"], "income_so_far": p["income"], "profit_so_far": p["profit"], "days_left_with_today": len(ahead), "expected_income_of_the_month": gel(income),
            "expected_profit_of_the_month": gel(income * (1 - share) - m["fixedMonth"] - m["variable"]) if share is not None else None,
            "expected_profit_after_vat_on_sales": gel(income * (1 - share) - m["fixedMonth"] - m["variable"] - (income - income / profit.VAT)) if share is not None else None,
            "average_income_by_weekday": {["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][k]: gel(v) for k, v in sorted(avg.items())}, "weeks_used": min(WEEKS, max(len(v) for v in per.values())),
            "method": f"Days left take the average income of the same weekday in the last {WEEKS} weeks. Food cost, write-offs and the apps' costs are taken at this month's share of income so far"
                      f"{f' ({percent(share, 1)} %)' if share is not None else ''}; fixed costs whole; variable costs as typed so far."}
    warn = ["This is an estimate, not a result. Holidays and weather are not known to it."]
    if min(len(v) for v in per.values()) < 4:
        warn.append("There are fewer than 4 weeks of sales, so the average is weak.")
    return Result(data, (d["now"] + "-01", ahead[-1].isoformat()), local_time(env, d["readAt"]), warn,
                  [("მოსალოდნელი შემოსავალი (შეფასება)", "Expected income (estimate)", money(income)), *([("მოსალოდნელი მოგება (შეფასება)", "Expected profit (estimate)", money(data["expected_profit_of_the_month"]))] if share is not None else [])])


async def _today_income(env: Env, day: str) -> float:
    live = await cached(env, f"live4:{day}:{day}", 60, False, lambda: syrve_live(env, day, day))
    return live["total"]


TOOLS = [
    Tool("month_profit", "One month's profit and everything that lowers it (food cost, write-offs, fixed and variable costs, delivery apps), the VAT inside its sales and the profit after it, with details and the causes of the change against another month.",
         MonthArgs, month_profit, "dashboard.monthly", ("ვნახულობ თვის მოგებას…", "Reading the month's profit…"), depends=TYPED + BANK),
    Tool("profit_by_month", "Income, each cost, profit, VAT on sales and profit after it for each of the last 12 months: trends, best and worst month.", NoArgs, profit_by_month, "dashboard.monthly",
         ("ვადარებ თვეებს…", "Comparing the months…"), depends=TYPED + BANK),
    Tool("supplier_debts", "How much we owe suppliers: all of them, or one with its unpaid waybills.", DebtArgs, supplier_debts, "dashboard.debts",
         ("ვამოწმებ ვალებს…", "Checking debts…"), depends=(*BANK, "dash:data:staff", "dash:rsge:waybills")),
    Tool("payments_to_check", "Bank and card payments that are not matched to a supplier yet and wait for a decision.", CheckArgs, payments_to_check, "dashboard.debts.problems",
         ("ვეძებ მიუბმელ გადახდებს…", "Looking for unmatched payments…"), depends=(*BANK, "dash:data:staff", "dash:rsge:waybills")),
    Tool("money_spent", "Money that left the bank and the till between two days: total, by kind, by payee.", ExpenseArgs, money_spent, "dashboard.debts.exp",
         ("ვკრებ ხარჯებს…", "Adding up expenses…"), depends=BANK),
    Tool("left_to_pay", "What is still to be paid now: suppliers, fixed costs of this month, variable costs.", NoArgs, left_to_pay, "main",
         ("ვნახულობ გადასახდელებს…", "Checking what is left to pay…"), depends=TYPED + BANK + ("dash:rsge:waybills",)),
    Tool("sales_between", "Sales between two days, today included: total, number of orders, average order, by payment type (cash, card, Wolt, Glovo, Bolt) and by day, best and worst day.", DaysArgs, sales_between, "dashboard.live",
         ("ვნახულობ გაყიდვებს…", "Reading the sales…"), "manager"),
    Tool("month_forecast", "How this month will end: its expected income and profit, beside the profit so far. For every question about the end of the month or the future. Also the average income of each weekday.", NoArgs, month_forecast, "dashboard.monthly",
         ("ვითვლი პროგნოზს…", "Working out the forecast…"), depends=TYPED + BANK),
]
