"""Sales and service: equal periods compared, busy hours, dishes sold, write-offs, cancelled orders.

Total sales of some days are in finance.sales_between. Everything is read from Syrve through services/facts.py, with the pages' own filters.
"""

import math
from collections import defaultdict
from datetime import date
from typing import Literal

from pydantic import Field

from app.ai.tools import ROWS, Args, NotFound, Result, Tool, closest, gel, money, percent
from app.ai.tools.finance import DAY
from app.core.clock import shifted_now, today
from app.core.env import Env
from app.core.js import rnd
from app.services import facts, menu
from app.services.apps import add_days
from app.services.syrve_reports import WRITEOFF_KINDS

WEEKS = 8
FEW = 4  # with fewer comparable days the sample is too small
NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
VAT = "Sales include VAT and the orders of Wolt, Glovo and Bolt (before their charges); marketing meals and write-offs are not sales."


def between(frm: str, to: str) -> list[str]:
    return [add_days(frm, n) for n in range((date.fromisoformat(to) - date.fromisoformat(frm)).days + 1)]


def weekday(day: str) -> str:
    return NAMES[date.fromisoformat(day).weekday()]


def finished(env: Env, a, days: int, most: int = 92) -> tuple[str, str, list[str]]:
    """The asked period without today; empty = the last `days` finished days."""
    day = today(env)
    to = a.to_day or add_days(day, -1)
    frm = a.from_day or add_days(min(to, add_days(day, -1)), 1 - days)
    w = []
    if to >= day and frm < day:
        to = add_days(day, -1)
        w.append("Today is not finished, so it is left out.")
    if frm > to or frm > day:
        raise NotFound("these days have not come yet, or from_day is after to_day")
    if len(between(frm, to)) > most:
        raise NotFound(f"at most {most} days at once")
    return frm, to, w


# ── equal periods ────────────────────────────────────────────────────────────
class CompareArgs(Args):
    from_day: str = Field(pattern=DAY, description="YYYY-MM-DD; may be a day that has not come yet: then the sales to expect are given")
    to_day: str = Field(pattern=DAY, description="YYYY-MM-DD, included")


def _against(now: float, then: float) -> dict:
    return {"difference_gel": gel(now - then), "difference_percent": percent(now - then, then)}


async def compare_sales(env: Env, a: CompareArgs, user) -> Result:
    day, frm, to = today(env), a.from_day, a.to_day
    if frm > to or len(between(frm, to)) > 92:
        raise NotFound("from_day must not be after to_day, and at most 92 days at once")
    if frm > day:
        return await _expected(env, frm, to, day)
    if frm == day:
        return await _so_far(env, day)
    w = [VAT]
    if to >= day:
        to = add_days(day, -1)
        w.append("Today is not finished, so it is left out of the comparison.")
    days = between(frm, to)
    back = 7 * math.ceil(len(days) / 7)  # whole weeks: the same weekdays
    since = add_days(frm, -max(back, 7 * WEEKS))
    got = {d: (s, n or 0) for d, s, n in await facts.rows(env, "days", since, to) if s}
    mine, before = [d for d in days if d in got], [add_days(d, -back) for d in days]
    if not mine:
        raise NotFound("Syrve has no sales in these days")
    usual, weeks = _usual(got, frm, days)

    def total(ds):
        s, n = sum(got[d][0] for d in ds if d in got), sum(got[d][1] for d in ds if d in got)
        return {"sales": gel(s), "orders": n, "average_order": gel(s / n) if n else None, "days_with_sales": sum(d in got for d in ds)}

    now = total(days)
    data = {"these_days": {"from": frm, "to": to, **now}}
    if any(d in got for d in before):
        data["same_weekdays_before"] = {"from": before[0], "to": before[-1], **(b := total(before)), **_against(now["sales"], b["sales"])}
    if usual is not None:
        data["usual_level"] = {"sales": gel(usual), "how": f"the average of the same weekdays in the {WEEKS} weeks before", "weeks_known": weeks, **_against(now["sales"], usual)}
    if len(days) <= 14:
        data["by_day"] = [{"day": d, "weekday": weekday(d), "sales": gel(got[d][0]) if d in got else None, "usual": gel(u) if (u := _usual(got, frm, [d])[0]) is not None else None} for d in days]
    if weeks < FEW:
        w.append(f"Only {weeks} comparable weeks are known: the sample is too small to call anything unusual.")
    if len(mine) < len(days):
        w.append(f"{len(days) - len(mine)} of the {len(days)} days have no sales in Syrve.")
    return Result(data, (frm, to), warnings=w, facts=[("გაყიდვები", "Sales", money(now["sales"])), *([("ჩვეულებრივი დონე", "Usual level", money(usual))] if usual is not None else [])])


def _usual(got: dict, frm: str, days: list[str]) -> tuple[float | None, int]:
    """What the same weekdays bring on average in the 8 weeks before `frm`, for all `days` together; and from how many weeks the poorest weekday is known."""
    by: dict[int, list] = defaultdict(list)
    for d, (s, _) in got.items():
        if add_days(frm, -7 * WEEKS) <= d < frm:
            by[date.fromisoformat(d).weekday()].append(s)
    want = [date.fromisoformat(d).weekday() for d in days]
    if any(not by[x] for x in want):
        return None, 0
    return sum(sum(by[x]) / len(by[x]) for x in want), min(len(by[x]) for x in want)


async def _expected(env: Env, frm: str, to: str, day: str) -> Result:
    days = between(frm, to)
    if len(days) > 31:
        raise NotFound("at most 31 days ahead")
    got = {d: (s, n or 0) for d, s, n in await facts.rows(env, "days", add_days(day, -7 * WEEKS), add_days(day, -1)) if s}
    total, weeks = _usual(got, day, days)
    if total is None:
        raise NotFound("there are not enough past sales to expect anything")
    rows = [{"day": d, "weekday": weekday(d), "expected_sales": gel(_usual(got, day, [d])[0])} for d in days]
    w = [f"This is an estimate: the average of the same weekday over the last {WEEKS} weeks ({weeks} known). Holidays, weather and events are not counted.", VAT]
    if weeks < FEW:
        w.append("The sample is too small.")
    return Result({"estimate": True, "expected_sales": gel(total), "weeks_known": weeks, "by_day": rows}, (frm, to), warnings=w, facts=[("მოსალოდნელი გაყიდვები", "Expected sales", money(total))])


async def _so_far(env: Env, day: str) -> Result:
    """Today until the last full hour, against the same hours of the same weekday."""
    hour = shifted_now(env).hour
    rows = await facts.rows(env, "sales", add_days(day, -7 * WEEKS), day)
    by: dict[str, float] = defaultdict(float)
    whole: dict[str, float] = defaultdict(float)
    for d, h, _pay, _ch, s, _n in rows:
        if h is not None and weekday(d) == weekday(day):
            whole[d] += s
            if h < hour:
                by[d] += s
    now, past = by.pop(day, 0), [by.get(d, 0) for d in whole if d != day]
    if not past:
        raise NotFound("there are no sales of the same weekday to compare with")
    usual = sum(past) / len(past)
    w = [VAT, f"Today is not finished. Only orders opened before {hour}:00 are compared, on both sides."]
    if len(past) < FEW:
        w.append(f"Only {len(past)} comparable days are known: the sample is too small.")
    return Result({"today_until": f"{hour}:00", "sales": gel(now), "usual_until_this_hour": gel(usual), "comparable_days": len(past), **_against(now, usual)}, (day, day), warnings=w,
                  facts=[("დღეს ამ საათამდე", "Today until this hour", money(now)), ("ჩვეულებრივ", "Usually", money(usual))])


# ── hours and weekdays ───────────────────────────────────────────────────────
class PeriodArgs(Args):
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 4 weeks")
    to_day: str | None = Field(None, pattern=DAY, description="empty = yesterday")


async def busy_hours(env: Env, a: PeriodArgs, user) -> Result:
    frm, to, w = finished(env, a, 28)
    hours, week, days = defaultdict(float), defaultdict(lambda: defaultdict(float)), set()
    for d, h, _pay, _ch, s, _n in await facts.rows(env, "sales", frm, to):
        days.add(d)
        week[weekday(d)][d] += s
        if h is not None:
            hours[int(h)] += s
    if not days:
        raise NotFound("Syrve has no sales in these days")
    total = sum(sum(x.values()) for x in week.values())
    by_hour = [{"hour": f"{h}:00–{h + 1}:00", "average_a_day": gel(s / len(days)), "percent": percent(s, total)} for h, s in sorted(hours.items())]
    by_week = [{"weekday": n, "average_sales": gel(sum(week[n].values()) / len(week[n])), "days": len(week[n])} for n in NAMES if n in week]
    if min(x["days"] for x in by_week) < FEW:
        w.append("Some weekdays stand here fewer than four times: that sample is too small.")
    top, best = sorted(by_hour, key=lambda x: -x["average_a_day"]), sorted(by_week, key=lambda x: -x["average_sales"])
    return Result({"days_with_sales": len(days), "by_hour": by_hour, "busiest_hours": top[:3], "by_weekday": by_week, "best_weekday": best[0], "weakest_weekday": best[-1],
                   "best_is_above_weakest_by": {"gel": gel(best[0]["average_sales"] - best[-1]["average_sales"]), "percent": percent(best[0]["average_sales"] - best[-1]["average_sales"], best[-1]["average_sales"])}}, (frm, to),
                  warnings=[*w, "An order belongs to the hour it was opened in.", VAT], facts=[(x["hour"], x["hour"], money(x["average_a_day"])) for x in top[:6]])


# ── dishes ───────────────────────────────────────────────────────────────────
class DishArgs(Args):
    from_day: str = Field(pattern=DAY)
    to_day: str = Field(pattern=DAY, description="included")
    dish: str = Field("", max_length=120, description="a dish, a kind of dish or a menu group, e.g. სენდვიჩი; empty = all")
    order: Literal["most", "least"] = Field("most", description="which dishes come first")
    limit: int = Field(15, ge=1, le=ROWS)


async def dishes_sold(env: Env, a: DishArgs, user) -> Result:
    day = today(env)
    frm, to = a.from_day, min(a.to_day, day)
    if frm > to or len(between(frm, to)) > 92:
        raise NotFound("these days have not come yet, or there are more than 92 of them")
    base = (await menu.load_base(env, False))["products"]
    by: dict[str, dict] = {}
    daily: dict[str, float] = defaultdict(float)
    for d, i, name, ch, n, s in await facts.rows(env, "dishes", frm, to):
        p = base.get(i) or [name, "", "", ""]
        x = by.setdefault(i, {"dish": p[0], "group": p[3] or "", "portions": 0, "sales": 0, "through_apps": 0, "_days": defaultdict(float)})
        x["portions"], x["sales"], x["through_apps"] = x["portions"] + n, x["sales"] + s, x["through_apps"] + (n if ch != "restaurant" else 0)
        x["_days"][d] += n
    rows = list(by.values())
    if not rows:
        raise NotFound("Syrve has no sold dishes in these days")
    whole = sum(x["sales"] for x in rows)
    if a.dish:
        near = set(closest(a.dish, sorted({v for x in rows for v in (x["dish"], x["group"]) if v})))
        rows = [x for x in rows if x["dish"] in near or x["group"] in near]
        if not rows:
            known = sorted({p[0] for p in base.values() if p[1] in menu.SELLABLE})
            if hit := closest(a.dish, known):
                raise NotFound(f"not one was sold in these days of: {', '.join(hit[:10])}")
            raise NotFound(f"no dish like „{a.dish}“. Sold were: " + ", ".join(sorted(x["dish"] for x in by.values())[:70]))
    for x in rows:
        for d, n in x.pop("_days").items():
            daily[d] += n
    rows.sort(key=lambda x: x["portions"], reverse=a.order == "most")
    n, s = sum(x["portions"] for x in rows), sum(x["sales"] for x in rows)
    data = {"portions": rnd(n, 2), "sales": gel(s), "percent_of_all_sales": percent(s, whole), "different_dishes": len(rows), "through_apps": rnd(sum(x["through_apps"] for x in rows), 2),
            "list": [{**x, "portions": rnd(x["portions"], 2), "sales": gel(x["sales"]), "through_apps": rnd(x["through_apps"], 2)} for x in rows[: a.limit]], "truncated": len(rows) > a.limit}
    if a.dish and 1 < len(between(frm, to)) <= 31:
        data["portions_by_day"] = [{"day": d, "portions": rnd(daily.get(d, 0), 2)} for d in between(frm, to)]
    w = [VAT]
    if to == day:
        w.append("Today is not finished: its sales are so far.")
    return Result(data, (frm, to), warnings=w, facts=[(x["dish"], x["dish"], f"{rnd(x['portions'], 2)} · {money(x['sales'])}") for x in rows[:12]])


# ── write-offs and cancelled orders ──────────────────────────────────────────
class WriteoffArgs(Args):
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 30 days")
    to_day: str | None = Field(None, pattern=DAY, description="empty = today")
    kind: Literal["all", "spoiled", "expired", "marketing"] = "all"


def _until_today(env: Env, a, days: int) -> tuple[str, str]:
    to = min(a.to_day or today(env), today(env))
    frm = a.from_day or add_days(to, 1 - days)
    if frm > to or len(between(frm, to)) > 92:
        raise NotFound("these days have not come yet, or there are more than 92 of them")
    return frm, to


async def write_offs(env: Env, a: WriteoffArgs, user) -> Result:
    frm, to = _until_today(env, a, 30)
    base, label = (await menu.load_base(env, False))["products"], {k["kind"]: k["label"] for k in WRITEOFF_KINDS}
    rows = [r for r in await facts.rows(env, "writeoffs", frm, to) if a.kind in ("all", r[1])]
    kinds, items = defaultdict(float), {}
    for _d, k, i, q, s in rows:
        kinds[k] += s
        p = base.get(i) or ["?", "", ""]
        x = items.setdefault((i, k), {"item": p[0], "unit": p[2], "kind": label.get(k, k), "quantity": 0, "cost": 0})
        x["quantity"], x["cost"] = x["quantity"] + q, x["cost"] + s
    top = sorted(items.values(), key=lambda x: -x["cost"])
    data = {"cost": gel(sum(kinds.values())), "by_kind": [{"kind": label.get(k, k), "cost": gel(s)} for k, s in sorted(kinds.items(), key=lambda x: -x[1])],
            "items": [{**x, "quantity": rnd(x["quantity"], 3), "cost": gel(x["cost"])} for x in top[:ROWS]], "truncated": len(top) > ROWS,
            "by_day": [{"day": d, "cost": gel(s)} for d in between(frm, to) if (s := sum(r[4] for r in rows if r[0] == d))][-ROWS:]}
    return Result(data, (frm, to), warnings=["Cost is Syrve's cost price, not the selling price. Only write-off acts entered in Syrve are here."],
                  facts=[("ჩამოწერები", "Write-offs", money(data["cost"])), *((x["item"], x["item"], money(x["cost"])) for x in top[:10])])


class CancelArgs(Args):
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 30 days")
    to_day: str | None = Field(None, pattern=DAY, description="empty = today")


async def cancellations(env: Env, a: CancelArgs, user) -> Result:
    frm, to = _until_today(env, a, 30)
    rows, sold = await facts.rows(env, "cancelled", frm, to), await facts.rows(env, "days", frm, to)
    days, dishes = defaultdict(float), {}
    for d, name, q, s in rows:
        days[d] += s
        x = dishes.setdefault(name, {"dish": name, "portions": 0, "menu_price": 0})
        x["portions"], x["menu_price"] = x["portions"] + q, x["menu_price"] + s
    top, total, n = sorted(dishes.values(), key=lambda x: -x["menu_price"]), sum(days.values()), len(between(frm, to))
    data = {"cancelled_portions": rnd(sum(x["portions"] for x in top), 2), "at_menu_price": gel(total), "percent_of_sales": percent(total, sum(s for _, s, _ in sold)), "average_a_day": gel(total / n), "days_with_cancellations": len(days),
            "dishes": [{**x, "portions": rnd(x["portions"], 2), "menu_price": gel(x["menu_price"])} for x in top[:15]], "truncated": len(top) > 15,
            "days": [{"day": d, "at_menu_price": gel(s)} for d, s in sorted(days.items(), key=lambda x: -x[1])[:10]]}
    return Result(data, (frm, to), warnings=["Dishes of orders deleted in Syrve. A cancellation has many ordinary reasons (a mistake, a changed order, a test); the reason and the person are not here."],
                  facts=[("გაუქმებული", "Cancelled", money(total))])


TOOLS = [
    Tool("compare_sales", "Sales of some days against equal days: the same weekdays before, and the usual level (average of the same weekdays over 8 weeks). For \"is it good or bad\", \"more or less than usual\", growth or a drop. "
         "For today it compares only the hours that have passed. For days to come it gives the sales to expect.", CompareArgs, compare_sales, "dashboard.live", ("ვადარებ გაყიდვებს…", "Comparing the sales…"), "manager"),
    Tool("busy_hours", "Average sales by hour of the day and by weekday; the busiest hours, the best and the weakest weekday.", PeriodArgs, busy_hours, "dashboard.live", ("ვნახულობ საათებს…", "Looking at the hours…"), "manager"),
    Tool("dishes_sold", "How many portions of each dish or menu group were sold, for how much, and how many through the delivery apps. The best and the worst sellers.", DishArgs, dishes_sold, "dashboard.menu",
         ("ვითვლი გაყიდულ კერძებს…", "Counting the sold dishes…"), "manager"),
    Tool("write_offs", "Write-off acts: spoiled, expired and marketing, by item and by day, at cost price.", WriteoffArgs, write_offs, "dashboard.live", ("ვნახულობ ჩამოწერებს…", "Looking at the write-offs…"), "manager"),
    Tool("cancellations", "Orders deleted in Syrve: which dishes, for how much, on which days, and their share of sales.", CancelArgs, cancellations, "dashboard.live", ("ვნახულობ გაუქმებულ შეკვეთებს…", "Looking at cancelled orders…"), "manager"),
]
