"""Wolt, Glovo and Bolt: what they keep from our sales, their invoices and payouts, what is missing, and the facts for a dispute.

The numbers are the ones of the Monthly and Documents tabs: the same invoices, the same division by months (profit.apps_month).
What arrived in the bank is shown to the CEO only.
"""

import asyncio
from datetime import date
from typing import Literal

from pydantic import Field

from app.ai.tools import ROWS, Args, NotFound, Result, Tool, gel, money, percent
from app.ai.tools.finance import APP_LINES, DAY, MONTH, _month_end
from app.core.clock import today
from app.core.env import Env
from app.services import apps, profit
from app.services.syrve_reports import cached, syrve_monthly

APPS = {"wolt": "Wolt", "glovo": "Glovo", "bolt": "Bolt"}
KEYS = (apps.INV_KEY, apps.DOCS_KEY)
App = Literal["wolt", "glovo", "bolt"]


async def load(env: Env) -> dict:
    """{inv, todo, failed, bank, daily, months}. daily: the apps' sales in Syrve day by day, None when Syrve gave no payment types."""
    monthly, a = await asyncio.gather(cached(env, "monthly4", 900, False, lambda: syrve_monthly(env)), apps.build_apps(env, profit.APPS_VERSION))
    return {**a, "daily": monthly.get("apps"), "months": [m["month"] for m in monthly["months"]]}


def kept(i: dict) -> float:
    return sum(x["amt"] for x in i["lines"])


def _unread(d: dict) -> list[str]:
    w = []
    if d["todo"]:
        w.append(f"{len(d['todo'])} invoices came but are not read yet; they are read when the Dashboard is opened.")
    if d["failed"]:
        w.append(f"{len(d['failed'])} invoices could not be read, so their numbers are missing: " + ", ".join(f"{APPS[x['src']]} of {x['day']}" for x in d["failed"][:8]))
    return w


# ── what they cost us ────────────────────────────────────────────────────────
class CostArgs(Args):
    app: App | None = Field(None, description="empty = all three")
    month: str | None = Field(None, pattern=MONTH, description="YYYY-MM; empty = this month")


def _cost(x: dict) -> dict:
    return {"sales": gel(x["sales"]), "kept_by_the_app": gel(x["cost"]), "percent_of_sales": percent(x["cost"], x["sales"]), "of_it_estimated": gel(x["est"]),
            "sales_without_an_invoice_yet": gel(x["estSales"])}


async def app_costs(env: Env, a: CostArgs, user) -> Result:
    d, day = await load(env), today(env)
    ym = a.month or day[:7]
    if d["daily"] is None:
        raise NotFound("Syrve did not give the sales by payment type now, so the apps' sales are unknown")
    by = {m: x for m in d["months"] if (x := profit.apps_month(d["inv"], d["daily"], m))}
    if ym not in by:
        raise NotFound(f"the apps' costs are not known for {ym}. They are known for: " + (", ".join(by) or "no month yet, because no invoice was read"))

    def part(m):
        return by[m]["apps"][a.app] if a.app else by[m]["total"]

    m = by[ym]
    mine = {k: x for k, x in m["apps"].items() if (not a.app or k == a.app) and (x["sales"] or x["cost"])}
    if not mine:
        raise NotFound(f"no sales and no invoices of {APPS[a.app] if a.app else 'the apps'} in {ym}")
    data = {"month": ym, "together": _cost(part(ym)), "by_app": [{"app": APPS[k], **_cost(x), "days_without_an_invoice": x["estDays"], "invoiced_by_kind": [
        {"kind": APP_LINES.get(y["k"], y["k"]), "gel": gel(y["amt"])} for y in sorted(x["lines"], key=lambda y: -y["amt"])]} for k, x in mine.items()],
            "by_month": [{"month": k, "finished": k != day[:7], "sales": gel(part(k)["sales"]), "kept": gel(part(k)["cost"]), "percent": percent(part(k)["cost"], part(k)["sales"])} for k in by]}
    w = _unread(d)
    if part(ym)["est"]:
        w.append("A part of the cost is an estimate: for days without an invoice the app's usual percent is taken.")
    if ym == day[:7]:
        w.append(f"{ym} is not finished: sales and costs are so far.")
    w.append("Sales are the apps' sales in Syrve, with VAT. Kept = commission and every other charge of the invoices together.")
    return Result(data, (ym + "-01", _month_end(ym, day)), warnings=w,
                  facts=[(f"{APPS[k]} · გაყიდვები", f"{APPS[k]} · sales", money(x["sales"])) for k, x in mine.items()] + [(f"{APPS[k]} · დაიტოვა", f"{APPS[k]} · kept", money(x["cost"])) for k, x in mine.items()])


# ── the invoices ─────────────────────────────────────────────────────────────
class InvoiceArgs(Args):
    app: App | None = Field(None, description="empty = all three")
    from_day: str | None = Field(None, pattern=DAY, description="invoices whose period ends on this day or later; empty = the last 90 days")
    to_day: str | None = Field(None, pattern=DAY)


def syrve_gap(i: dict, d: dict) -> tuple[float | None, float | None]:
    """The app's sales in Syrve in the invoice's days, and the invoice's sales minus them. None when Syrve doesn't hold all these days."""
    first = profit._first_day(d["daily"], i["src"])
    if i.get("corr") or not first or i["from"] < first:
        return None, None
    s = profit._sold(d["daily"], i["src"], i["from"], i["to"])
    return s, gel(min((i["net"] - s, i["net"] + i["adds"] - s), key=abs))


def _row(i: dict, d: dict, ceo: bool) -> dict:
    s, gap = syrve_gap(i, d)
    out = {"app": APPS[i["src"]], "invoice": i["no"], "from": i["from"], "to": i["to"], "came_on": i.get("day"), "sales_on_invoice": gel(i["net"]), "kept_by_the_app": gel(kept(i)), "percent": percent(kept(i), i["net"]),
           "to_be_paid_out": gel(i["payout"])}
    if i.get("corr"):
        out["is_a_correction"] = True
    if gap is not None and abs(gap) >= 1:
        out |= {"sales_in_syrve": gel(s), "invoice_minus_syrve": gap}
    if ceo:
        b = i.get("bank")
        out["received_in_bank"] = {"date": b["date"], "gel": gel(b["amount"]), **({"for_invoices_together": b["with"]} if b.get("with") else {})} if b else None
    return out


def _missing(d: dict, day: str, app: str | None = None) -> list[dict]:
    return [m for m in apps.missing_invoices(d["inv"], d["daily"], day) if app in (None, m["src"])]


async def app_invoices(env: Env, a: InvoiceArgs, user) -> Result:
    d, day, ceo = await load(env), today(env), user.role == "ceo"
    frm, to = a.from_day or apps.add_days(day, -90), min(a.to_day or day, day)
    rows = sorted((i for i in d["inv"] if a.app in (None, i["src"]) and frm <= i["to"] <= to), key=lambda i: (i["to"], i["src"]), reverse=True)
    gone = _missing(d, day, a.app)

    def period(m):
        return {"app": APPS[m["src"]], "from": m["from"], "to": m["to"], "length_of_the_period_in_days": m["days"], "sales_in_these_days": gel(m["sales"])}

    data = {"invoices": len(rows), "sales_on_invoices": gel(sum(i["net"] for i in rows)), "kept_by_the_apps": gel(sum(map(kept, rows))), "to_be_paid_out": gel(sum(i["payout"] for i in rows)),
            "list": [_row(i, d, ceo) for i in rows[:ROWS]], "truncated": len(rows) > ROWS, "missing_and_late": [period(m) for m in gone if m["late"]], "not_due_yet": [period(m) for m in gone if not m["late"]],
            "came_but_not_read": [{"app": APPS[x["src"]], "came_on": x["day"], "failed": x in d["failed"]} for x in [*d["failed"], *(t for t in d["todo"] if t["id"] not in {f["id"] for f in d["failed"]})] if a.app in (None, x["src"])][:ROWS]}
    w = _unread(d)
    if d["daily"] is None:
        w.append("Syrve did not give the apps' sales now, so missing invoices could not be looked for.")
    if ceo:
        late = [i for i in rows if not i.get("bank") and i["payout"] > 0 and apps.add_days(i.get("due") or i["to"], 14) < day]
        if not d["bank"]["on"]:
            w.append("The bank is not connected, so it is unknown which payouts arrived.")
        else:
            data["payouts_not_seen_in_bank"] = {"invoices": len(late), "gel": gel(sum(i["payout"] for i in late)), "numbers": [i["no"] for i in late[:ROWS]]}
            w.append(f"Bank receipts are known from {d['bank']['from']} to {d['bank']['readTo'] or '?'}. A payout not seen there is not proved to be unpaid.")
    else:
        w.append("What arrived in the bank is shown only to the CEO.")
    return Result(data, (frm, to), warnings=w, numbers={i["no"] for i in rows},
                  facts=[(f"{APPS[i['src']]} · {i['from']} – {i['to']}",) * 2 + (f"{money(i['net'])} − {money(kept(i))} → {money(i['payout'])}",) for i in rows[:12]])


# ── one invoice: the facts of a dispute ──────────────────────────────────────
class OneArgs(Args):
    invoice: str = Field("", max_length=60, description="the invoice's number from app_invoices")
    app: App | None = Field(None, description="with `day`, when the number is not known")
    day: str | None = Field(None, pattern=DAY, description="a day the invoice covers; empty with `app` = its newest invoice")


async def app_invoice(env: Env, a: OneArgs, user) -> Result:
    d = await load(env)
    hits = [i for i in d["inv"] if a.invoice and i["no"].lower() == a.invoice.lower()] or [i for i in d["inv"] if not a.invoice and i["src"] == a.app and (not a.day or i["from"] <= a.day <= i["to"])]
    if not hits:
        raise NotFound("no such invoice. The newest are: " + "; ".join(f"{APPS[i['src']]} {i['no']} ({i['from']} – {i['to']})" for i in sorted(d["inv"], key=lambda i: i["to"], reverse=True)[:12]))
    i = max(hits, key=lambda i: i["to"])
    others = sorted((x for x in d["inv"] if x["src"] == i["src"] and x is not i and not x.get("corr") and x["net"] > 0), key=lambda x: abs((date.fromisoformat(x["to"]) - date.fromisoformat(i["to"])).days))[:6]
    net = sum(x["net"] for x in others)
    kinds: dict[str, dict] = {}
    for x in i["lines"]:
        k = kinds.setdefault(x["k"], {"charge": APP_LINES.get(x["k"], x["k"]), "charged_gel": 0, "vat_in_it": 0, "names_on_invoice": []})
        k["charged_gel"], k["vat_in_it"] = k["charged_gel"] + x["amt"], k["vat_in_it"] + x["vat"]
        k["names_on_invoice"] += [x["label"]] if x.get("label") else []
    for k, v in kinds.items():
        v["charged_percent"] = percent(v["charged_gel"], i["net"])
        if len(others) >= 2 and i["net"] > 0 and not i.get("corr"):
            rate = sum(x["amt"] for o in others for x in o["lines"] if x["k"] == k) / net
            v |= {"usual_percent": percent(rate, 1), "expected_gel_at_the_usual_percent": gel(rate * i["net"]), "difference_gel": gel(v["charged_gel"] - rate * i["net"])}
        v["charged_gel"], v["vat_in_it"] = gel(v["charged_gel"]), gel(v["vat_in_it"])
    data = _row(i, d, user.role == "ceo") | {"sales_before_discounts": gel(i["gross"]), "discounts_paid_by_us": gel(i["promo"]), "later_additions": gel(i["adds"]), "cash_we_already_have": gel(i["cash"]), "carried_from_before": gel(i["carry"]),
                                             "due": i.get("due") or None, "charges": sorted(kinds.values(), key=lambda v: -v["charged_gel"]), "how": "to be paid out = sales on invoice + later additions − charges − cash we already have − carried from before"}
    s, gap = syrve_gap(i, d)
    if s is not None:
        data |= {"sales_in_syrve": gel(s), "invoice_minus_syrve": gap}
    w = ["The usual percent is the average of this app's other invoices, not the contract: the contract's percent is not in the app. Check it before sending a dispute."] if others else ["There is no other invoice of this app to compare with."]
    if user.role != "ceo":
        w.append("What arrived in the bank is shown only to the CEO.")
    return Result(data, (i["from"], i["to"]), warnings=w, numbers={x["no"] for x in d["inv"]},
                  facts=[("გაყიდვები", "Sales", money(i["net"])), ("აპმა დაიტოვა", "Kept by the app", money(kept(i))), ("გადმოსარიცხი", "To be paid out", money(i["payout"]))])


TOOLS = [
    Tool("app_costs", "What Wolt, Glovo and Bolt cost us in a month: their sales, everything they kept, the percent, by kind (commission, ads, delivery fee …), and the same totals for the other months.", CostArgs, app_costs,
         "dashboard.monthly", ("ვითვლი, რა დაიტოვეს აპებმა…", "Working out what the apps kept…"), "manager", KEYS),
    Tool("app_invoices", "The invoices of Wolt, Glovo and Bolt with period, sales, charges and payout; which invoices are missing, late or not read; differences from Syrve; for the CEO also which payouts arrived in the bank.", InvoiceArgs,
         app_invoices, "dashboard.documents", ("ვნახულობ აპების ინვოისებს…", "Looking at the apps' invoices…"), "manager", (*KEYS, "dash:bank:ver")),
    Tool("app_invoice", "One invoice of Wolt, Glovo or Bolt in full: every charge, compared with what this app usually takes, and with our sales in Syrve. The facts for a dispute.", OneArgs, app_invoice,
         "dashboard.documents", ("ვკითხულობ ინვოისს…", "Reading the invoice…"), "manager", (*KEYS, "dash:bank:ver")),
]
