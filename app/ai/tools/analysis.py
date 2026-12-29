"""Statistics nobody prepared: the model says what to work out as one SQL query, the server works it out over the site's own data.

How it stays safe:
- The query runs in a fresh, empty SQLite database in memory. Only the tables it names are put there, read through the same services as the pages.
  The app's real database, files and the internet can't be reached from it, and nothing can be changed.
- A table this person's role may not see does not exist for them. Salaries stand as totals, without names.
- One SELECT, a time limit, at most ROWS rows. The numbers of the reply are compared with the result, like with every other tool (check.py),
  and a number typed into the query must come from the question or an earlier result (`odd_numbers`).
"""

import asyncio
import calendar
import math
import re
import sqlite3
import statistics
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date

from pydantic import Field

from app.ai.check import Known
from app.ai.tools import ROWS, Args, NotFound, Result, Tool, _alike, _same_bones, gel
from app.ai.tools import delivery, staff
from app.ai.tools import finance as money_tools
from app.ai.tools import menu as menu_tools
from app.ai.tools import purchasing as buying
from app.core.clock import today
from app.core.env import Env
from app.core.js import rnd, to_num
from app.services import expenses, facts, menu, mystorage, profit, stock, store, waybills
from app.services.names import name_key, same_key
from app.services.syrve_reports import WRITEOFF_KINDS

SECONDS = 3  # for the query itself
MOST_ROWS = 5000
MOST_DAYS = 400
DAY = r"^20\d\d-\d\d-\d\d$"
NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass
class Read:
    rows: list
    warnings: list[str] = field(default_factory=list)


@dataclass
class Table:
    name: str
    columns: str  # as in CREATE TABLE
    about: str  # for the model
    load: Callable[[Env, str, str], Awaitable[Read]]  # (env, from, to)
    nav_id: str
    role: str = "ceo"
    depends: tuple[str, ...] = ()
    days: int = 0  # how many days are read when none are given; 0 = as it is now, the days don't matter


def _weekday(day: str) -> str:
    return NAMES[date.fromisoformat(day).weekday()]


# ── money (months, fixed and variable costs, payments and debts: only the CEO) ─────────────────────────────────────────────────────
async def _months(env: Env, frm: str, to: str) -> tuple[dict, list[dict], list[str]]:
    d = await profit.load_months(env)
    mine = [m for m in d["months"] if frm[:7] <= m["month"] <= to[:7]]
    w = [x for m in mine[-1:] for x in money_tools._warnings(d, m, today(env))]
    if d["months"] and frm[:7] < d["months"][0]["month"]:
        w.append(f"Months are known only from {d['months'][0]['month']}.")
    return d, mine, w


async def months(env, frm, to) -> Read:
    d, mine, w = await _months(env, frm, to)
    out = []
    for m in mine:
        p, (y, mo) = money_tools._parts(m), map(int, m["month"].split("-"))
        done = m["month"] != d["now"]
        out.append([m["month"], int(done), calendar.monthrange(y, mo)[1] if done else int(today(env)[8:]), *(p[k] for k in ("income", "food_cost", "write_offs", "fixed_costs", "variable_costs", "delivery_apps", "profit", "vat_on_sales", "profit_after_vat",
                                                                                                                     "fixed_costs_whole_month", "expected_profit_at_this_pace"))])
    return Read(out, w)


async def _app_months(env: Env, frm: str, to: str) -> tuple[list[tuple[str, dict]], list[str]]:
    d = await delivery.load(env)
    out = [(m, x["apps"]) for m in d["months"] if frm[:7] <= m <= to[:7] and (x := profit.apps_month(d["inv"], d["daily"], m))]
    w = delivery._unread(d)
    if out:
        w.append(f"The apps' costs are known from {out[0][0]}; earlier months are not here (unknown, not zero).")
    return out, w


async def app_months(env, frm, to) -> Read:
    got, w = await _app_months(env, frm, to)
    return Read([[m, app, gel(x["sales"]), gel(x["cost"]), gel(x["est"])] for m, a in got for app, x in a.items() if x["sales"] or x["cost"]], w)


async def app_costs(env, frm, to) -> Read:
    got, w = await _app_months(env, frm, to)
    return Read([[m, app, money_tools.APP_LINES.get(x["k"], x["k"]), gel(x["amt"])] for m, a in got for app, o in a.items() for x in o["lines"]], w)


async def app_invoices(env, frm, to) -> Read:
    d = await delivery.load(env)
    return Read([[i["src"], i["no"], i["from"], i["to"], i.get("day"), gel(i["net"]), gel(delivery.kept(i)), gel(i["payout"])] for i in d["inv"] if frm <= i["to"] <= to], delivery._unread(d))


async def shifts(env, frm, to) -> Read:
    d = await staff.load_staff(env)
    who = {e["id"]: e for e in d["employees"]}
    rows = [[s["day"], s["day"][:7], _weekday(s["day"]), (who.get(s.get("emp")) or {}).get("name") or "?", (who.get(s.get("emp")) or {}).get("role") or None, s.get("from"), s.get("to"), rnd(staff.hours(s), 4)]
            for s in d["shifts"] if frm <= (s.get("day") or "") <= to]
    return Read(rows, ["Shifts are the plan typed in the Employees tab. A day without a shift may only be not written down."])


async def tasks(env, frm, to) -> Read:
    d, day = await staff.load_tasks(env), today(env)
    return Read([[(x.get("title") or "")[:200], x.get("assignee") or None, x.get("due") or None, x.get("createdAt") or None, x.get("doneAt") or None if x.get("done") else None, int(bool(x.get("done"))),
                  int(not x.get("done") and bool(x.get("due")) and x["due"] < day)] for x in d["overall"]])


async def fixed_costs(env, frm, to) -> Read:
    _, mine, w = await _months(env, frm, to)
    return Read([[m["month"], money_tools.line_name(x["category"]), gel(x["amount"]), int(bool(x["est"]))] for m in mine for x in m["fixedLines"]], w)


async def variable_costs(env, frm, to) -> Read:
    d = await env.kv.get("dash:data:variable", "json")
    return Read([[e["date"], money_tools.VARIABLE.get(e.get("type") or "other", "სხვა"), e.get("name") or "", gel(profit.finite(e.get("amount"))), int(bool(e.get("paid")))]
                 for e in (d or {}).get("entries") or [] if frm <= (e.get("date") or "") <= to])


async def only_known_channels(env: Env, table: Table, r: Read, frm: str) -> Read:
    """Syrve holds the apps' sales only from some day on. A share or an average by channel over earlier days would count the unknown as zero,
    so those days are left out here, whatever the query says. A quiet day without an app order stays: there are app sales before it."""
    at = [c.split()[0] for c in table.columns.split(", ")].index("channel")
    first = min((row[0] for row in r.rows if row[at] != "restaurant"), default="")
    if not r.rows or first == frm or any(ch != "restaurant" for ch in [x[3] for x in await facts.rows(env, "pays", buying.add_days(frm, -30), buying.add_days(frm, -1))]):
        return r
    if not first:
        return Read([], [*r.warnings, "In these days Syrve holds no sales by app at all: how much went through Wolt, Glovo and Bolt is unknown, not zero."])
    return Read([row for row in r.rows if row[0] >= first], [*r.warnings, f"Sales by channel are known only from {first}, so every number here is counted from that day, not from {frm}; say so in the reply. "
                "Compare the apps only with the sales of this same table. For all sales of earlier days use the table days."])


async def sales(env, frm, to) -> Read:
    return await _sales(env, "sales", frm, to)


async def _sales(env, what, frm, to) -> Read:
    rows = await facts.rows(env, what, frm, to)
    return Read([[d, d[:7], _weekday(d), h, pay, ch, gel(s), n] for d, h, pay, ch, s, n in rows if d])


async def days(env, frm, to) -> Read:
    return Read([[d, d[:7], _weekday(d), gel(s), n] for d, s, n in await facts.rows(env, "days", frm, to) if s or n])


async def paid_out(env, frm, to) -> Read:
    r = await expenses.build_expenses(env, frm, to)
    rows, w = money_tools.spent_rows(r, frm)
    out, pay = [], {}
    for x in rows:
        who, how = money_tools.payee(x), money_tools.EX_KINDS[x["kind"]]
        if who == money_tools.SALARIES:  # one sum a day, so nobody's own salary can be read from it
            pay[(x["date"], how)] = pay.get((x["date"], how), 0) + x["amount"]
        else:
            out.append([x["date"], x["date"][:7], who, how, gel(x["amount"])])
    return Read(out + [[d, d[:7], money_tools.SALARIES, how, gel(v)] for (d, how), v in pay.items()], w)


async def debts(env, frm, to) -> Read:
    d = await money_tools.load_debts(env)
    return Read([[s["name"], gel(s["amount"]), gel(s["returns"]), gel(s["paid"] + s["manual"]), gel(s["owed"])] for s in d["suppliers"]], money_tools._debts_state(env, d)[1])


# ── goods and dishes (also the manager) ──────────────────────────────────────
async def waybill_list(env, frm, to) -> Read:
    d = await waybills.load_waybills(env)
    state = {0: "not confirmed", 1: "confirmed"}
    out = [[w[3], w[3][:7], w[0], m["s"][w[1]][0] if w[1] in m["s"] else "?", gel(w[2]), state.get(w[4], "rejected")] for m in d["months"].values() for w in m.get("w") or [] if frm <= w[3] <= to]
    first = min((m.get("f") or k + "-01" for k, m in d["months"].items()), default="")
    return Read(out, ([f"Waybills are known only from {first}."] if first > frm else []) + (["The last reading from rs.ge failed, so the newest waybills may be missing."] if d["error"] else []))


async def waybill_lines(env, frm, to) -> Read:
    out = [[buying._day(r), buying._day(r)[:7], r.get("number"), r.get("seller") or "?", x.get("n") or "?", rnd(x.get("q") or 0, 3), x.get("u") or "", rnd(x.get("p") or 0, 4), rnd(x["b"], 4) if x.get("b") else None,
            gel((x.get("p") or 0) * (x.get("q") or 0)), r["status"]] for r in await buying._checked(env) if frm <= buying._day(r) <= to for x in r.get("rows") or []]
    return Read(out, ["waybill_lines holds only waybills checked through the Telegram bot."])


async def prices(env, frm, to) -> Read:
    out = []
    for p in await store.load_base_prices(env):
        size = buying.size_of(p)
        out.append([p["name"], p.get("supplier") or None, p.get("type") or None, p.get("category") or None, p["basePrice"] or None, p.get("unit") or None,
                    rnd(p["basePrice"] / size[1], 4) if size and p["basePrice"] else None, buying.LABEL[size[0]] if size else None])
    return Read(out)


async def bazaar(env, frm, to) -> Read:
    return Read([[b["date"], b["date"][:7], b["item"], b["quantity"], b["unit"], b["paid"]] for b in await buying._buys(env, frm, to)], ["Only bazaar purchases written in the Telegram group are here."])


async def stock_now(env, frm, to) -> Read:
    d = await stock.build_stock(env)
    return Read([[i["name"], i["group"], i["unit"], i["syrveAll"], i["my"] if i["myParts"] else None, i["live"], i["min"], (i["myParts"] or {}).get("exp") or None] for i in d["items"]],
                ["MyStorage could not be fully counted now."] if (d["my"] or {}).get("error") else [])


async def goods_used(env, frm, to) -> Read:
    out, base = await mystorage.range_out(env, frm, to), await menu.load_base(env, False)
    costs = await menu.syrve_costs(env, base, lambda _s: list(out["by"]), menu.PAGE_BUDGET)

    def one(pid):
        c = menu.unit_cost(base, costs, pid)
        return None if c["cost"] is None or c["partial"] else c["cost"]

    rows, unknown = [], set()
    for pid, by in out["by"].items():
        p, cost = base["products"].get(pid) or ["?", "", ""], one(pid)
        if cost is None:
            unknown.add(p[0])
        rows += [[d, d[:7], p[0], p[2], rnd(v[0], 4), rnd(v[1], 4), None if cost is None else gel(v[0] * cost), None if cost is None else gel(v[1] * cost)] for d, v in by.items()]
    return Read(rows, ["goods_used is worked out by Syrve from the recipes of the sold dishes; the cost is at today's cost price.", *([f"No cost price is known for {len(unknown)} goods: {', '.join(sorted(unknown)[:8])}."] if unknown else [])])


async def dishes(env, frm, to) -> Read:
    m = await menu_tools.full_menu(env, *menu_tools._period(env, None, None))
    rows = [menu_tools._dish(d) for d in m["dishes"]]
    return Read([[r["dish"], r["group"], r["price"], r["price_without_vat"], r["cost"], r["margin_gel"], r["margin_percent"]] for r in rows if r["price"]],
                [*menu_tools._warnings(m), *([f"{n} dishes have no full cost price yet."] if (n := sum(r["cost"] is None for r in rows if r["price"])) else [])])


async def recipes(env, frm, to) -> Read:
    base = await menu.load_base(env, False)
    costs = await menu.menu_costs(env, base, ids := [i for i, p in base["products"].items() if p[1] in menu.SELLABLE and base["charts"].get(i)], menu.PAGE_BUDGET)
    out = [[base["products"][i][0], x["name"], x["unit"], x["qty"], None if x["missing"] else x["cost"]] for i in ids for x in menu.flatten(menu.recipe_tree(base, costs, i, 1))]
    return Read(out)


async def dish_sales(env, frm, to) -> Read:
    base = await menu.load_base(env, False)
    rows = await facts.rows(env, "dishes", frm, to)
    return Read([[d, d[:7], _weekday(d), (base["products"].get(i) or [name])[0], (base["products"].get(i) or [0, 0, 0, ""])[3] or "", ch, rnd(n, 3), gel(s)] for d, i, name, ch, n, s in rows if d])


async def write_offs(env, frm, to) -> Read:
    base, kinds = await menu.load_base(env, False), {k["kind"]: k["label"] for k in WRITEOFF_KINDS}
    return Read([[d, d[:7], kinds.get(k, k), (base["products"].get(i) or ["?"])[0], (base["products"].get(i) or [0, 0, ""])[2], rnd(q, 3), gel(s)] for d, k, i, q, s in await facts.rows(env, "writeoffs", frm, to)])


async def ratings(env, frm, to) -> Read:
    d = await env.kv.get("dash:data:ratings", "json")
    return Read([[e["date"], e.get("platform") or "", to_num(e.get("rating")), to_num(e.get("reviews") or 0) or None] for e in (d or {}).get("entries") or [] if frm <= (e.get("date") or "") <= to])


YEAR = 366
STOCK, TYPED, BANK = buying.STOCK_KEYS, money_tools.TYPED, money_tools.BANK
TABLES = {t.name: t for t in (
    Table("months", "month TEXT, finished INTEGER, days INTEGER, income REAL, food_cost REAL, write_offs REAL, fixed_costs REAL, variable_costs REAL, app_costs REAL, profit REAL, vat_on_sales REAL, profit_after_vat REAL, fixed_costs_whole_month REAL, expected_profit REAL",
          "one row a month, the last 12. finished = 0 for this month (days = days so far; its fixed_costs count by day, fixed_costs_whole_month is the whole month; "
          "expected_profit = the Dashboard's end of the month at this pace, empty for finished months). income is all sales, the apps' too, with VAT. profit is before VAT; vat_on_sales is not the VAT to pay (the VAT on purchases is unknown)", months, "dashboard.monthly", depends=TYPED + BANK, days=YEAR),
    Table("app_months", "month TEXT, app TEXT, sales REAL, cost REAL, estimated_cost REAL", "what the apps cost us; months before the first invoice are missing. For the apps' share of all sales, or their sales by month, use sales instead. cost = all they kept; estimated_cost = the part of cost without an invoice yet", app_months, "dashboard.monthly", "manager", delivery.KEYS, YEAR),
    Table("app_costs", "month TEXT, app TEXT, kind TEXT, amount REAL", "the invoiced part of the apps' cost by kind (commission, ads, refunds …)", app_costs, "dashboard.monthly", "manager", delivery.KEYS, YEAR),
    Table("app_invoices", "app TEXT, invoice TEXT, from_day TEXT, to_day TEXT, came TEXT, sales REAL, kept REAL, payout REAL", "one row an invoice of Wolt, Glovo or Bolt. kept = all its charges, payout = what they have to transfer to us",
          app_invoices, "dashboard.documents", "manager", delivery.KEYS, YEAR),
    Table("fixed_costs", "month TEXT, name TEXT, amount REAL, estimate INTEGER", "rent, salaries, utilities …: what a month is CHARGED with in the profit, not what was paid. What was paid in salaries: the tool salaries_paid", fixed_costs, "dashboard.fixed", depends=TYPED + BANK, days=YEAR),
    Table("variable_costs", "day TEXT, type TEXT, name TEXT, amount REAL, paid INTEGER", "typed by hand", variable_costs, "dashboard.variable", depends=("dash:data:variable",), days=YEAR),
    Table("sales", "day TEXT, month TEXT, weekday TEXT, hour INTEGER, pay_type TEXT, channel TEXT, amount REAL, orders INTEGER",
          "sales by hour and payment type: the table for shares of the apps, of cash and card. channel: wolt, glovo, bolt or restaurant (everything else). An order paid in two ways is counted in two rows: for the number of orders use days", sales, "dashboard.live", "manager", days=YEAR),
    Table("days", "day TEXT, month TEXT, weekday TEXT, sales REAL, orders INTEGER", "one row a day with sales; today is not finished", days, "dashboard.live", "manager", days=YEAR),
    Table("payments", "day TEXT, month TEXT, paid_to TEXT, how TEXT, amount REAL", "money that left the bank and the till. how: bank transfer, card, bank fee, cash from the till", paid_out, "dashboard.debts.exp", depends=BANK, days=YEAR),
    Table("debts", "supplier TEXT, waybills REAL, returned REAL, paid REAL, owed REAL", "each supplier's account now; owed below zero = paid too much", debts, "dashboard.debts", depends=(*BANK, "dash:data:staff", waybills.KEY)),
    Table("waybills", "day TEXT, month TEXT, waybill TEXT, supplier TEXT, amount REAL, state TEXT", "one row a waybill, from rs.ge. state: confirmed, not confirmed, rejected", waybill_list, "dashboard.debts", "manager", (waybills.KEY,), YEAR),
    Table("waybill_lines", "day TEXT, month TEXT, waybill TEXT, supplier TEXT, product TEXT, quantity REAL, unit TEXT, price REAL, agreed_price REAL, amount REAL, state TEXT",
          "products on checked waybills. state: approved, rejected, resolved. Goods really bought: approved", waybill_lines, "pricecheck.history", "manager", (store.LOG_KEY,), YEAR),
    Table("prices", "product TEXT, supplier TEXT, type TEXT, category TEXT, agreed_price REAL, package TEXT, price_of_one REAL, unit TEXT", "agreed prices now. type: distributor, bazaar. price_of_one: of 1 კგ, ლ or ცალი", prices, "pricecheck.products", "manager",
          (store.PRICES_KEY,)),
    Table("bazaar", "day TEXT, month TEXT, item TEXT, quantity REAL, unit TEXT, paid REAL", "purchases at the bazaar", bazaar, "pricecheck.storage.buys", "manager", (mystorage.TG_KEY,), YEAR),
    Table("stock", 'item TEXT, "group" TEXT, unit TEXT, syrve REAL, mystorage REAL, current REAL, minimum REAL, expires TEXT', "the warehouse now. current = the count the app uses", stock_now, "pricecheck.storage", "manager", STOCK),
    Table("goods_used", "day TEXT, month TEXT, item TEXT, unit TEXT, used REAL, written_off REAL, used_cost REAL, written_off_cost REAL", "raw goods taken by the sold dishes, a row a day and item", goods_used, "pricecheck.report", "manager", days=90),
    Table("dishes", 'dish TEXT, "group" TEXT, price REAL, price_without_vat REAL, cost REAL, margin REAL, margin_percent REAL', "the menu now. margin in GEL = price_without_vat − cost", dishes, "dashboard.menu", "manager"),
    Table("recipes", "dish TEXT, ingredient TEXT, unit TEXT, quantity REAL, cost REAL", "raw goods of one portion, and what they cost", recipes, "dashboard.menu", "manager"),
    Table("dish_sales", 'day TEXT, month TEXT, weekday TEXT, dish TEXT, "group" TEXT, channel TEXT, quantity REAL, amount REAL', "portions sold a day, by channel", dish_sales, "dashboard.menu", "manager", days=90),
    Table("write_offs", "day TEXT, month TEXT, kind TEXT, item TEXT, unit TEXT, quantity REAL, cost REAL", "acts: spoiled, expired, marketing (kind is in Georgian)", write_offs, "dashboard.live", "manager", days=90),
    Table("ratings", "day TEXT, app TEXT, rating REAL, reviews INTEGER", "the apps' ratings, typed by hand", ratings, "dashboard.ratings", "manager", ("dash:data:ratings",), YEAR),
    Table("shifts", "day TEXT, month TEXT, weekday TEXT, employee TEXT, role TEXT, starts TEXT, ends TEXT, hours REAL", "planned shifts of the Employees tab; the days to come are here too when to_day is later", shifts, "dashboard.employees", "manager", (staff.STAFF_KEY,), 90),
    Table("tasks", "task TEXT, responsible TEXT, due TEXT, created TEXT, done_on TEXT, done INTEGER, late INTEGER", "tasks with a due day, open and done (not the daily ones)", tasks, "dashboard.tasks", "manager", (staff.TASKS_KEY,)),
)}


# ── the query ────────────────────────────────────────────────────────────────
def is_like(value, asked) -> int:
    """SQL: named(column, 'ბურატა') – the same name in any spelling or ending; every word of the asked name must be in the value."""
    if value is None or not asked:
        return 0
    q, v = name_key(asked), name_key(value)
    return int(same_key(q, v) or bool(q.wl) and all(any(_alike(a, b) or _same_bones(a, b) for b in v.wl) for a in q.wl))


class _Many:
    def __init__(self):
        self.x: list[float] = []

    def step(self, v):
        if v is not None:
            self.x.append(float(v))


class _Median(_Many):
    def finalize(self):
        return statistics.median(self.x) if self.x else None


class _Deviation(_Many):
    def finalize(self):
        return statistics.stdev(self.x) if len(self.x) > 1 else None


class _Correlation:
    def __init__(self):
        self.x: list[tuple[float, float]] = []

    def step(self, a, b):
        if a is not None and b is not None:
            self.x.append((float(a), float(b)))

    def finalize(self):
        try:
            return statistics.correlation(*zip(*self.x, strict=True)) if len(self.x) > 2 else None
        except statistics.StatisticsError:
            return None


ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def _open(tables: list[Table]) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, False)  # a misspelled column is an error, not a text
    con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
    con.create_function("named", 2, is_like, deterministic=True)
    con.create_aggregate("median", 1, _Median)
    con.create_aggregate("stddev", 1, _Deviation)
    con.create_aggregate("corr", 2, _Correlation)
    for t in tables:
        con.execute(f"CREATE TABLE {t.name} ({t.columns})")
    return con


def _guard(con: sqlite3.Connection, used: set[tuple[str, str]]) -> None:
    def allow(action, a, b, *_):
        if action not in ALLOWED or action == sqlite3.SQLITE_FUNCTION and b in ("load_extension", "random", "randomblob", "zeroblob"):
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_READ:
            if (a or "").startswith("sqlite_"):
                return sqlite3.SQLITE_DENY
            used.add((a or "", b or ""))
        return sqlite3.SQLITE_OK

    until = time.monotonic() + SECONDS
    con.set_authorizer(allow)
    con.set_progress_handler(lambda: time.monotonic() > until, 10_000)


def _columns(tables: list[Table]) -> str:
    return "; ".join(f"{t.name}({re.sub(r' (TEXT|REAL|INTEGER)', '', t.columns)})" for t in tables)


def tables_of(sql: str, role: str) -> tuple[list[Table], set[tuple[str, str]]]:
    """The tables and columns a query reads, or NotFound with what is wrong with it. Nothing is read from the services yet."""
    mine = [t for t in TABLES.values() if role == "ceo" or t.role == "manager"]
    used: set[tuple[str, str]] = set()
    con = _open(mine)
    try:
        _guard(con, used)
        con.execute("EXPLAIN " + sql)
    except (sqlite3.Error, sqlite3.Warning) as e:
        raise NotFound(f"the query can't be run: {e}. It must be one SELECT over: {_columns(mine)}") from None
    finally:
        con.close()
    out = [t for t in mine if t.name in {a for a, _ in used}]
    if not out:
        raise NotFound("the query reads no table; take the numbers from the tables")
    return out, used


def _run(sql: str, tables: list[Table], read: list[Read], most: int = ROWS) -> tuple[list[str], list[tuple], int]:
    con = _open(tables)
    try:
        for t, r in zip(tables, read, strict=True):
            if r.rows:
                con.executemany(f"INSERT INTO {t.name} VALUES ({','.join('?' * len(r.rows[0]))})", r.rows)
        _guard(con, set())
        cur = con.execute(sql)
        rows = cur.fetchmany(MOST_ROWS + 1)
        return [c[0] for c in cur.description], rows[:most], len(rows)
    except (sqlite3.Error, sqlite3.Warning) as e:
        slow = "interrupted" in str(e)
        raise NotFound("the query took too long: make it simpler" if slow else f"the query can't be run: {e}. The tables: {_columns(tables)}") from None
    finally:
        con.close()


def _cell(v):
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else rnd(v, 2 if abs(v) >= 1 else 4)
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else v


# ── numbers typed into a query ───────────────────────────────────────────────
PLAIN = {365, 366, 1000, 0.5, 1.18, 0.18, 0.01}


def odd_numbers(sql: str, *known: str) -> list[str]:
    """Numbers in the query that come from nowhere. Small whole numbers, 100 and VAT are ordinary arithmetic; dates and texts are conditions."""
    have = Known(*known).numbers
    bare = re.sub(r"'(?:[^']|'')*'|\"[^\"]*\"", " ", sql)
    out = []
    for n in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w])", bare):
        v = float(n)
        if not (v in have or v in PLAIN or v == int(v) and v <= 100 or v / 100 in have or v * 100 in have or round((v - 1) * 100, 6) in have or round((1 - v) * 100, 6) in have):
            out.append(n)
    return list(dict.fromkeys(out))


# ── the tool ─────────────────────────────────────────────────────────────────
class SqlArgs(Args):
    what: str = Field(min_length=3, max_length=300, description="in one sentence, in the language of the reply: what is worked out and how, e.g. „აპების გაყიდვები გაყოფილი მთელ გაყიდვებზე, დასრულებული თვეებით“")
    sql: str = Field(min_length=10, max_length=4000, description="one SQLite SELECT")
    from_day: str | None = Field(None, pattern=DAY, description="the first day to read; empty = 12 months, but 90 days for goods_used, dish_sales and write_offs")
    to_day: str | None = Field(None, pattern=DAY, description="empty = today")


def _days_of(env: Env, a: SqlArgs, tables: list[Table]) -> tuple[str, str]:
    day = today(env)
    to = min(a.to_day or day, day)
    frm = a.from_day
    if not frm:
        shortest = min((t.days for t in tables if t.days), default=YEAR)
        frm = buying.add_days(to, 1 - shortest) if shortest < YEAR else f"{int(to[:4]) - (to[5:7] != '12')}-{int(to[5:7]) % 12 + 1:02d}-01"  # whole months: this one and the 11 before it
    if frm > to:
        raise NotFound("from_day is after to_day, or it is in the future")
    if (date.fromisoformat(to) - date.fromisoformat(frm)).days > MOST_DAYS:
        raise NotFound(f"at most {MOST_DAYS} days at once")
    return frm, to


@dataclass
class Worked:
    names: list[str]
    rows: list[list]
    total: int  # rows found, up to MOST_ROWS + 1
    tables: list[Table]
    period: tuple[str, str] | None
    warnings: list[str]
    numbers: set[str]  # of waybills and invoices


async def work_out(env: Env, a: SqlArgs, user, most: int = ROWS) -> Worked:
    sql = a.sql.strip().rstrip(";").strip()
    tables, used = tables_of(sql, user.role)
    frm, to = _days_of(env, a, tables)
    no_hours = ("sales", "hour") not in used  # then a much shorter report is enough
    read = await asyncio.gather(*(_sales(env, "pays", frm, to) if t.name == "sales" and no_hours else t.load(env, frm, to) for t in tables))
    for i, t in enumerate(tables):
        if (t.name, "channel") in used:
            read[i] = await only_known_channels(env, t, read[i], frm)
    names, rows, n = await asyncio.to_thread(_run, sql, tables, read, most)
    rows = [[_cell(v) for v in r] for r in rows]
    names = [c if names.count(c) == 1 else f"{c} {i + 1}" for i, c in enumerate(names)]
    w = list(dict.fromkeys(x for r in read for x in r.warnings))
    if any(t.name == "fixed_costs" for t in tables) and "ხელფას" in f"{rows}{sql}":
        w.append("Salaries in fixed costs are the sum the month is charged with, not what was paid. If the question is what was PAID, do not use this number: ask salaries_paid.")
    if empty := [t.name for t, r in zip(tables, read, strict=True) if not r.rows]:
        w.append(f"Nothing is known in these days in: {', '.join(empty)}. That is missing data, not zero.")
    dated = any(t.days for t in tables)
    waybill = {t.name: next(i for i, c in enumerate(t.columns.split(", ")) if c.startswith(("waybill ", "invoice "))) for t in tables if " waybill TEXT" in t.columns or " invoice TEXT" in t.columns}
    known = {str(row[waybill[t.name]]) for t, r in zip(tables, read, strict=True) if t.name in waybill for row in r.rows}
    return Worked(names, rows, n, tables, (frm, to) if dated else None, w, known)


async def analyze(env: Env, a: SqlArgs, user) -> Result:
    x = await work_out(env, a, user)
    data = {"worked_out": a.what, "from_tables": [t.name for t in x.tables], "rows": [dict(zip(x.names, r, strict=True)) for r in x.rows], "rows_in_total": x.total, "truncated": x.total > len(x.rows)}
    if not x.rows:
        data["note"] = "no row fits the conditions"
    return Result(data, x.period, warnings=x.warnings, facts=_facts(x.names, x.rows), nav_id=x.tables[0].nav_id, numbers=x.numbers)


def _facts(names: list[str], rows: list[list]) -> list[tuple[str, str, str]]:
    def show(v):
        return "?" if v is None else f"{v:,.2f}".replace(",", " ").removesuffix(".00") if isinstance(v, float) else str(v)

    if len(rows) == 1:
        return [(c, c, show(v)) for c, v in zip(names, rows[0], strict=True)]
    return [(show(r[0]),) * 2 + (", ".join(f"{c}: {show(v)}" for c, v in zip(names[1:], r[1:], strict=True)),) for r in rows[:15] if len(r) > 1]


def _about(role: str) -> str:
    mine = [t for t in TABLES.values() if role == "ceo" or t.role == "manager"]
    return ("Works out any statistic over the restaurant's data that no other tool gives ready: averages, shares, growth, rankings, comparisons, weekdays and hours, combinations of several subjects, \"what if\" with a number of the question. "
            "You write one SQLite SELECT, the server calculates. Rules: name the result's columns with AS \"…\" in the language of the reply, with the unit; round nothing; when one number is asked for, the query gives exactly this number in one row, not its parts by month or name; at most 30 rows, so group and sort; put totals into the query too; "
            "amounts are GEL; month is 'YYYY-MM', day 'YYYY-MM-DD', weekday 'Monday'…'Sunday'; multiply by 1.0 before dividing whole numbers and use NULLIF for a divisor; find names with named(column, 'ბურატა') = 1 (any spelling), never with LIKE; "
            "give a share in percent (100.0 * part / whole); a share over several months is the sum of the parts divided by the sum of the wholes; leave this unfinished month out of averages by month and say so; median(x), stddev(x) and corr(x, y) exist; "
            "type no number into the query that is not in the question or in a result.\nTables:\n" + "\n".join(f"- {t.name}({t.columns}): {t.about}" for t in mine))


def _keys(role: str) -> tuple[str, ...]:
    return tuple(sorted({k for t in TABLES.values() if role == "ceo" or t.role == "manager" for k in t.depends}))


SAY = ("ვითვლი მონაცემებიდან…", "Working it out from the data…")
TOOLS = [Tool("analyze", _about("ceo"), SqlArgs, analyze, "main", SAY, "ceo", _keys("ceo")),
         Tool("analyze_goods", _about("manager"), SqlArgs, analyze, "main", SAY, "manager", _keys("manager"))]
