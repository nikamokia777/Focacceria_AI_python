"""Shifts, hours, lateness, tasks; paid salaries only for the CEO.

Shifts are the ones typed in the Employees tab. When somebody really came and left is known only from Syrve's attendance.
A shift's note may be private (health, family), so it is never sent. Overtime pay is money of a person: only the CEO sees it.
"""

import asyncio
from collections import defaultdict
from typing import Literal

from pydantic import Field

from app.ai.tools import ROWS, Args, NotFound, Result, Tool, closest, gel, money
from app.ai.tools.finance import BANK, DAY, MONTH, _month_end
from app.ai.tools.sales import between, weekday
from app.core.clock import shifted_now, today
from app.core.env import Env
from app.core.js import rnd
from app.services import profit
from app.services.apps import add_days
from app.services.salaries import build_salaries
from app.services.stock import TASKS_KEY
from app.services.syrve_reports import cached, syrve_employees

STAFF_KEY = "dash:data:staff"
GRACE = 5  # minutes: earlier than that is not late


def minutes(t) -> int | None:
    try:
        h, m = str(t).split(":")[:2]
        return int(h) * 60 + int(m)
    except ValueError:
        return None


def hours(s: dict) -> float:
    """empHours of the page: a shift that ends before it starts ends on the next day."""
    a, b = minutes(s.get("from")), minutes(s.get("to"))
    if a is None or b is None or a == b:
        return 0
    return (b - a + (1440 if b < a else 0)) / 60


async def load_staff(env: Env) -> dict:
    d = await env.kv.get(STAFF_KEY, "json")
    d = d if isinstance(d, dict) else {}
    return {"employees": d.get("employees") or [], "shifts": d.get("shifts") or []}


def person(employees: list[dict], name: str) -> dict:
    names = [e.get("name") or "" for e in employees if e.get("name")]
    near = [name] if name in names else closest(name, names)
    hits = [e for e in employees if e.get("name") in near]
    hits = [e for e in hits if e.get("active") is not False] or hits
    if not hits:
        raise NotFound(f"no employee like „{name}“ in the Employees tab. There are: " + ", ".join(names[:40]))
    if len(hits) > 1:
        raise NotFound("several employees fit, ask who is meant: " + ", ".join(e["name"] for e in hits[:10]))
    return hits[0]


# ── shifts and hours ─────────────────────────────────────────────────────────
class ShiftArgs(Args):
    from_day: str | None = Field(None, pattern=DAY, description="empty = today")
    to_day: str | None = Field(None, pattern=DAY, description="included; empty = the same day as from_day. Days to come are allowed")
    person: str = Field("", max_length=80, description="only this employee; empty = everybody")


def _state(env: Env, s: dict) -> str:
    now, a = shifted_now(env), minutes(s["from"])
    if s["day"] != today(env) or a is None:
        return "finished" if s["day"] < today(env) else "planned"
    at = now.hour * 60 + now.minute
    return "starts later today" if at < a else "on shift now" if at < a + hours(s) * 60 else "finished"


async def shifts(env: Env, a: ShiftArgs, user) -> Result:
    d = await load_staff(env)
    frm = a.from_day or today(env)
    to = a.to_day or frm
    if frm > to or len(between(frm, to)) > 366:
        raise NotFound("from_day must not be after to_day, and at most a year at once")
    if not d["employees"]:
        raise NotFound("no employees are written in the Employees tab yet, so shifts are unknown")
    who = {e["id"]: e for e in d["employees"]}
    only = person(d["employees"], a.person)["id"] if a.person else None
    rows = sorted((s for s in d["shifts"] if frm <= (s.get("day") or "") <= to and (not only or s.get("emp") == only)), key=lambda s: (s["day"], s.get("from") or ""))
    by: dict[str, dict] = {}
    for s in rows:
        x = by.setdefault(s.get("emp"), {"shifts": 0, "days": set(), "hours": 0.0, "ot": 0.0})
        x["shifts"], x["hours"], x["ot"] = x["shifts"] + 1, x["hours"] + hours(s), x["ot"] + profit.finite(s.get("ot"))
        x["days"].add(s["day"])

    def name(i):
        return (who.get(i) or {}).get("name") or "?"

    people = [{"employee": name(i), "role": (who.get(i) or {}).get("role") or None, "shifts": x["shifts"], "days": len(x["days"]), "hours": rnd(x["hours"], 2), **({"overtime_pay_gel": gel(x["ot"])} if user.role == "ceo" and x["ot"] else {})}
              for i, x in sorted(by.items(), key=lambda t: -t[1]["hours"])]
    shown = rows[-ROWS:] if to < today(env) else rows[:ROWS]
    data = {"shifts": len(rows), "people": len(people), "hours_together": rnd(sum(x["hours"] for x in by.values()), 2), "by_person": people[:ROWS],
            "list": [{"day": s["day"], "weekday": weekday(s["day"]), "employee": name(s.get("emp")), "from": s.get("from"), "to": s.get("to"), "hours": rnd(hours(s), 2), "state": _state(env, s)} for s in shown],
            "truncated": len(rows) > ROWS or len(people) > ROWS, "active_employees": sum(e.get("active") is not False for e in d["employees"])}
    w = ["Shifts are typed by hand in the Employees tab: they are the plan, not proof of when somebody came or left."]
    if not rows:
        last = max((s["day"] for s in d["shifts"] if s.get("day")), default="")
        w.append("No shifts are written for these days: that is missing data, not that nobody worked." + (f" The last written shift is on {last}." if last else ""))
    return Result(data, (frm, to), warnings=w, facts=[(p["employee"], p["employee"], f"{p['shifts']} · {p['hours']:g} h") for p in people[:15]] or [("ჩაწერილი ცვლები", "Shifts written", "0")])


# ── who came when ────────────────────────────────────────────────────────────
class LateArgs(Args):
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 7 days")
    to_day: str | None = Field(None, pattern=DAY, description="empty = today")
    person: str = Field("", max_length=80)


async def attendance(env: Env, a: LateArgs, user) -> Result:
    day = today(env)
    to = min(a.to_day or day, day)
    frm = a.from_day or add_days(to, -6)
    if frm > to or len(between(frm, to)) > 62:
        raise NotFound("these days have not come yet, or there are more than 62 of them")
    months = sorted({d[:7] for d in between(frm, to)})
    got, mine = await asyncio.gather(asyncio.gather(*(cached(env, f"emp:{m}", 300, False, lambda m=m: syrve_employees(env, m)) for m in months)), load_staff(env))

    def local(t):
        return t[:16].replace("T", " ")

    came: dict[tuple, list] = defaultdict(list)
    for r in got:
        for x in r["attendance"]:
            if x["from"] and frm <= x["from"][:10] <= to:
                came[(x["name"], x["from"][:10])].append((local(x["from"]), local(x["to"])))
    if not came:
        raise NotFound("Syrve holds no attendance (clock-in) for these days, so who came when, and who was late, is unknown. The planned shifts are in the tool shifts.")
    plan: dict[tuple, str] = {}
    names = sorted({k[0] for k in came})
    who = {e["id"]: e.get("name") or "" for e in mine["employees"]}
    for s in mine["shifts"]:  # the plan typed on our site …
        if frm <= (s.get("day") or "") <= to and minutes(s.get("from")) is not None and len(n := closest(who.get(s.get("emp"), ""), names)) == 1:
            plan[(n[0], s["day"])] = min(s["from"], plan.get((n[0], s["day"]), "99:99"))
    for r in got:  # … and Syrve's own schedule, which goes first
        first: dict[tuple, str] = {}
        for x in r["shifts"]:
            if x["from"] and frm <= x["from"][:10] <= to:
                k = (x["name"], x["from"][:10])
                first[k] = min(x["from"][11:16], first.get(k, "99:99"))
        plan |= first
    only = closest(a.person, names) if a.person else names
    if a.person and not only:
        raise NotFound(f"no clock-in of anybody like „{a.person}“ in these days. There are: " + ", ".join(names[:40]))
    rows, by = [], defaultdict(lambda: {"days": 0, "days_with_a_plan": 0, "late_days": 0, "late_minutes": 0, "hours": 0.0, "open": 0})
    for (n, d), lst in sorted(came.items(), key=lambda x: (x[0][1], x[0][0]), reverse=True):
        if n not in only:
            continue
        lst.sort()
        start, planned, x = lst[0][0][11:], plan.get((n, d)), by[n]
        late = max(0, minutes(start) - minutes(planned)) if planned else None
        late = late if late is None or late > GRACE else 0
        worked = sum(_span(p, q) for p, q in lst if q)
        x["days"], x["hours"], x["open"] = x["days"] + 1, x["hours"] + worked, x["open"] + any(not q for _, q in lst)
        if late is not None:
            x["days_with_a_plan"], x["late_days"], x["late_minutes"] = x["days_with_a_plan"] + 1, x["late_days"] + (late > 0), x["late_minutes"] + late
        rows.append({"day": d, "employee": n, "planned_from": planned, "came": start, "left": lst[-1][1][11:] or None, "hours": rnd(worked, 2), "late_minutes": late})
    people = [{"employee": n, **{k: v for k, v in x.items() if k not in ("open", "hours")}, "hours": rnd(x["hours"], 2)} for n, x in sorted(by.items(), key=lambda t: (-t[1]["late_minutes"], t[0]))]
    w = [f"Came and left are the clock-ins in Syrve. Up to {GRACE} minutes is not counted as late. The reason for a delay is not in the data."]
    if any(r["late_minutes"] is None for r in rows):
        w.append("late_minutes null = no planned shift is written for that day, so lateness is unknown.")
    if any(x["open"] for x in by.values()):
        w.append("Some clock-ins have no end yet: their hours are not counted.")
    late = [r for r in rows if r["late_minutes"]]
    return Result({"by_person": people[:ROWS], "late_days_together": len(late), "list": (late if not a.person and late else rows)[:ROWS], "list_shows": "only the late days" if not a.person and late else "all days",
                   "truncated": len(rows) > ROWS or len(people) > ROWS}, (frm, to), warnings=w, facts=[(p["employee"], p["employee"], f"{p['late_days']} · {p['late_minutes']} min") for p in people[:15]])


def _span(a: str, b: str) -> float:
    from datetime import datetime

    try:
        return max(0, (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 3600)
    except ValueError:
        return 0


# ── tasks ────────────────────────────────────────────────────────────────────
class TaskArgs(Args):
    show: Literal["open", "late", "today", "done", "all"] = Field("open", description="late = the due day has passed; today = daily tasks of today, and what is due today; done = finished ones")
    person: str = Field("", max_length=80)


async def load_tasks(env: Env) -> dict:
    d = await env.kv.get(TASKS_KEY, "json")
    d = d if isinstance(d, dict) else {}
    return {"daily": d.get("daily") or [], "overall": d.get("overall") or []}


async def tasks(env: Env, a: TaskArgs, user) -> Result:
    d, day = await load_tasks(env), today(env)
    every, one = d["daily"], d["overall"]
    if a.person:
        names = sorted({x["assignee"] for x in [*every, *one] if x.get("assignee")})
        near = set(closest(a.person, names))
        if not near:
            raise NotFound(f"no task is given to anybody like „{a.person}“. Tasks are given to: " + (", ".join(names[:40]) or "nobody by name"))
        every, one = [x for x in every if x.get("assignee") in near], [x for x in one if x.get("assignee") in near]

    def late(x):
        return not x.get("done") and bool(x.get("due")) and x["due"] < day

    pick = {"open": lambda x: not x.get("done"), "late": late, "today": lambda x: not x.get("done") and x.get("due") == day, "done": lambda x: x.get("done"), "all": lambda x: True}[a.show]
    rows = sorted((x for x in one if pick(x)), key=lambda x: (bool(x.get("done")), x.get("due") or "9999"))

    def row(x):
        return {"task": (x.get("title") or "")[:200], "responsible": x.get("assignee") or None, "due": x.get("due") or None, "created": x.get("createdAt") or None,
                "state": f"done{' on ' + x['doneAt'] if x.get('doneAt') else ''}" if x.get("done") else "late" if late(x) else "open",
                **({"days_late": len(between(x["due"], day)) - 1} if late(x) else {}), **({"needs_a_check": True} if x.get("label") == "check" else {})}

    left = [x for x in every if not (x.get("done") or {}).get(day)]
    data = {"open": sum(not x.get("done") for x in one), "late": sum(map(late, one)), "without_a_responsible_person": sum(not x.get("done") and not x.get("assignee") for x in one), "list": [row(x) for x in rows[:ROWS]], "truncated": len(rows) > ROWS,
            "daily_tasks_today": {"all": len(every), "done": len(every) - len(left), "not_done_yet": [{"task": (x.get("title") or "")[:200], "responsible": x.get("assignee") or None} for x in left[:ROWS]]}}
    return Result(data, as_of="", warnings=[], facts=[("ღია დავალებები", "Open tasks", str(data["open"])), ("ვადაგადაცილებული", "Late", str(data["late"])),
                                                    *((r["task"][:60], r["task"][:60], r["due"] or "—") for r in data["list"][:10])])


# ── salaries (only the CEO) ──────────────────────────────────────────────────
class SalaryArgs(Args):
    month: str | None = Field(None, pattern=MONTH, description="YYYY-MM; empty = this month")
    person: str = Field("", max_length=80, description="one employee, only when the question is about that person")
    by_person: bool = Field(False, description="true only when the question asks who got how much")


async def salaries_paid(env: Env, a: SalaryArgs, user) -> Result:
    r, staff, day = *(await asyncio.gather(build_salaries(env), load_staff(env))), today(env)
    ym = a.month or day[:7]
    if not r["people"]:
        raise NotFound("no salary was found among the bank transfers (a transfer counts as a salary when its comment has „ხელფას“ in it), so what was paid is unknown")
    links, taken = profit.salary_links(staff, r["people"]), set()
    people = []
    for e in staff["employees"]:
        if tx := links["byEmp"].get(e["id"]):
            taken |= {t[0] for t in tx}
            people.append({"name": e.get("name") or "?", "tx": tx})
    people += [{"name": p["name"] or "?", "tx": tx} for p in r["people"] if (tx := [t for t in p["tx"] if t[0] not in taken])]
    if a.person:
        near = set(closest(a.person, [p["name"] for p in people]))
        people = [p for p in people if p["name"] in near]
        if not people:
            raise NotFound(f"no salary transfer to anybody like „{a.person}“ was found in the bank")

    def paid(p, m):
        return sum(t[2] for t in p["tx"] if t[1][:7] == m)

    months = sorted({t[1][:7] for p in people for t in p["tx"]} | {ym}, reverse=True)[:12]
    known = r["bankFrom"] or ""
    if known and ym < known[:7]:
        raise NotFound(f"bank transfers are read only from {known}, so salaries of {ym} are unknown")
    data = {"month": ym, "paid_in_the_month": gel(sum(paid(p, ym) for p in people)), "people_paid": sum(paid(p, ym) > 0 for p in people),
            "by_month": [{"month": m, "paid": gel(sum(paid(p, m) for p in people)), "people": sum(paid(p, m) > 0 for p in people)} for m in months]}
    if a.person or a.by_person:
        rows = sorted((p for p in people if paid(p, ym) or a.person), key=lambda p: -paid(p, ym))
        data["people"] = [{"name": p["name"], "paid": gel(paid(p, ym)), "transfers": [{"date": t[1], "gel": gel(t[2])} for t in p["tx"] if t[1][:7] == ym][:10]} for p in rows[:ROWS]]
        data["truncated"] = len(rows) > ROWS
    w = ["This is what was transferred from the bank in the month, not a calculated wage. A salary paid in cash is not here."]
    if ym == day[:7]:
        w.append("The month is not finished, more may be paid.")
    if known:
        w.append(f"Bank transfers are read from {known}.")
    return Result(data, (ym + "-01", _month_end(ym, day)), warnings=w, facts=[("ბანკით გადახდილი ხელფასები", "Salaries paid by bank", money(data["paid_in_the_month"]))])


TOOLS = [
    Tool("shifts", "Planned shifts of the Employees tab: who works today or on other days, from when to when, who is on shift now, and the number of shifts and hours of each person.", ShiftArgs, shifts, "dashboard.employees",
         ("ვნახულობ ცვლებს…", "Looking at the shifts…"), "manager", (STAFF_KEY,)),
    Tool("attendance", "When people really came and left (Syrve clock-ins), compared with the plan: who was late, how many times and minutes, hours worked.", LateArgs, attendance, "dashboard.employees",
         ("ვნახულობ მოსვლის დროს…", "Looking at clock-ins…"), "manager", (STAFF_KEY,)),
    Tool("tasks", "The tasks of the Tasks tab: open, late, done, due today, daily tasks not done yet, who is responsible.", TaskArgs, tasks, "dashboard.tasks", ("ვნახულობ დავალებებს…", "Looking at the tasks…"), "manager", (TASKS_KEY,)),
    Tool("salaries_paid", "Salaries paid by bank transfer in a month: the total, how many people, the months before; one person's or everybody's only when the question asks for people.", SalaryArgs, salaries_paid, "dashboard.employees",
         ("ვნახულობ გადახდილ ხელფასებს…", "Looking at paid salaries…"), "ceo", (*BANK, STAFF_KEY)),
]
