"""Statistics nobody prepared: the query runs over the site's data, never on the app's own database, and only over what the person may see."""

import json
import re
import statistics
from datetime import date

import pytest

from app.ai import evals_sample, tools
from app.ai.evals_sample import takings
from app.ai.specialist import Person
from app.ai.tools import analysis
from app.services import facts
from tests.ai.conftest import ask, route

CEO, MANAGER = Person(1, "ceo"), Person(2, "manager")
SHARE = """SELECT 100.0 * SUM(CASE WHEN channel <> 'restaurant' THEN amount END) / SUM(amount) AS "აპების წილი, %" FROM sales WHERE month BETWEEN '2026-08' AND '2026-11'"""


@pytest.fixture
async def shop(small, monkeypatch):
    for k, v in evals_sample.settings().items():
        setattr(small.settings, k, v)
    evals_sample.instead_of_syrve(monkeypatch.setattr)
    await evals_sample.fill(small)
    return small


@pytest.fixture
async def ai(shop):
    return shop


async def look(env, sql, user=CEO, tool="analyze", **more):
    return (await tools.call(env, tools.by_name()[tool], {"what": "ცდა", "sql": sql, **more}, user))[0]


def days(frm, to):
    return [takings(d.isoformat()) for d in evals_sample._days(frm, to)]


async def test_the_share_of_the_apps_over_months_is_exact(shop):
    out = await look(shop, SHARE)
    all_ = days("2026-08-01", "2026-11-30")
    want = sum(d["Wolt"] + d["Glovo"] for d in all_) / sum(sum(d.values()) for d in all_) * 100
    assert out["ok"] and out["data"]["rows"] == [{"აპების წილი, %": round(want, 2)}] and out["data"]["from_tables"] == ["sales"]
    assert out["source"]["nav_id"] == "dashboard.live" and any("known only from 2026-07-02" in w for w in out["warnings"])


async def test_days_without_known_app_sales_never_dilute_a_share(shop):
    """27 Dec 2026: averaged over eleven months, six of them without app sales in Syrve, the assistant said 9.95% in place of 22%."""
    out = await look(shop, """WITH m AS (SELECT month, 100.0 * SUM(CASE WHEN channel <> 'restaurant' THEN amount ELSE 0 END) / SUM(amount) AS a FROM sales WHERE month < '2026-12' GROUP BY month)
                              SELECT AVG(a) AS x, COUNT(*) AS n FROM m""")
    assert out["data"]["rows"] == [{"x": 22, "n": 5}] and any("known only from 2026-07-02" in w for w in out["warnings"])
    out = await look(shop, "SELECT channel, SUM(amount) AS x FROM sales GROUP BY channel", from_day="2026-03-01", to_day="2026-03-31")
    assert out["data"]["rows"] == [] and any("unknown, not zero" in w for w in out["warnings"])
    whole = (await look(shop, "SELECT SUM(amount) AS x FROM sales"))["data"]["rows"]
    assert whole == (await look(shop, "SELECT SUM(sales) AS x FROM days"))["data"]["rows"]  # all sales are known for the whole year


async def test_a_quiet_morning_without_app_orders_is_a_real_zero(shop, monkeypatch):
    async def sold(env, frm, to):
        rows = [["2026-12-25", 10, "ნაღდი", "restaurant", 50, 2]] if to == "2026-12-25" else [["2026-12-24", 10, "Wolt", "wolt", 30, 1]]
        return {"rows": rows}

    monkeypatch.setattr(facts, "fetch_pays", sold)
    out = await look(shop, "SELECT 100.0 * SUM(CASE WHEN channel = 'wolt' THEN amount ELSE 0 END) / SUM(amount) AS x FROM sales", from_day="2026-12-25")
    assert out["data"]["rows"] == [{"x": 0}] and not out["warnings"]


async def test_every_table_can_be_read_and_its_columns_fit(shop):
    for t in analysis.TABLES.values():
        out = await look(shop, f"SELECT * FROM {t.name}")
        assert out["ok"] and out["data"]["rows"], (t.name, out)
        assert len(out["data"]["rows"]) <= 30 and out["data"]["truncated"] == (out["data"]["rows_in_total"] > 30)


async def test_the_tables_say_what_the_pages_say(shop):
    out = await look(shop, "SELECT income, profit FROM months WHERE month = '2026-11'")
    ready = (await tools.call(shop, tools.by_name()["month_profit"], {"month": "2026-11"}, CEO))[0]["data"]
    assert out["data"]["rows"] == [{"income": ready["income"], "profit": ready["profit"]}]
    owed = (await tools.call(shop, tools.by_name()["supplier_debts"], {}, CEO))[0]["data"]["total_owed"]
    assert (await look(shop, "SELECT SUM(owed) AS x FROM debts WHERE owed > 0"))["data"]["rows"] == [{"x": owed}]
    spent = (await tools.call(shop, tools.by_name()["money_spent"], {"from_day": "2026-12-01", "to_day": "2026-12-25"}, CEO))[0]["data"]["total_spent"]
    assert (await look(shop, "SELECT SUM(amount) AS x FROM payments WHERE month = '2026-12'"))["data"]["rows"] == [{"x": spent}]
    margin = (await look(shop, "SELECT margin_percent AS x FROM dishes WHERE named(dish, 'ტრიუფელის სენდვიჩის') = 1"))["data"]["rows"]
    assert margin == [{"x": 31.9}]


async def test_median_deviation_and_connection(shop):
    totals = [sum(d.values()) for d in days("2026-11-01", "2026-11-30")]
    row = (await look(shop, "SELECT median(sales) AS m, stddev(sales) AS s, corr(sales, orders) AS c FROM days WHERE month = '2026-11'"))["data"]["rows"][0]
    assert row["m"] == statistics.median(totals) and row["s"] == round(statistics.stdev(totals), 2) and row["c"] > 0.99


@pytest.mark.parametrize("table", [t.name for t in analysis.TABLES.values() if t.role == "ceo"])
@pytest.mark.parametrize("tool", ["analyze", "analyze_goods"])
async def test_the_managers_queries_reach_no_money_table(shop, table, tool):
    out = await look(shop, f"SELECT * FROM {table}", MANAGER, tool)
    assert not out["ok"] and ("access denied" in out["reason"] or "no such table" in out["reason"]) and not re.search(rf"\b{table}\(", out["reason"])


async def test_the_managers_description_names_no_money_table():
    text = json.dumps(tools.schema(tools.by_name()["analyze_goods"]), ensure_ascii=False)
    assert not [t.name for t in analysis.TABLES.values() if t.role == "ceo" and f"- {t.name}(" in text] and "- waybill_lines(" in text


@pytest.mark.parametrize("sql", ["DROP TABLE days", "DELETE FROM days", "UPDATE days SET sales = 1", "INSERT INTO days VALUES (1,2,3,4,5)", "CREATE TABLE x AS SELECT * FROM days", "SELECT 1 FROM days; DROP TABLE days",
                                 "ATTACH 'C:/x.db' AS x", "PRAGMA table_info(days)", "VACUUM INTO 'x.db'", "SELECT * FROM sqlite_master", "SELECT * FROM kv", "SELECT * FROM users", "SELECT load_extension('x') FROM days",
                                 "SELECT zeroblob(900000000) FROM days", "SELECT 4900 AS profit", 'SELECT "nosuch" FROM days'])
async def test_only_reading_the_tables_is_possible(shop, sql):
    out = await look(shop, sql)
    assert not out["ok"] and "data" not in out


async def test_an_endless_query_is_stopped(shop, monkeypatch):
    monkeypatch.setattr(analysis, "SECONDS", 0.3)
    out = await look(shop, "WITH RECURSIVE x(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM x) SELECT COUNT(*) FROM x, days")
    assert not out["ok"] and "too long" in out["reason"]


async def test_a_source_that_fails_is_unknown_not_zero(shop, monkeypatch):
    async def down(env, frm, to):
        raise RuntimeError("password=secret")

    monkeypatch.setattr(facts, "fetch_pays", down)
    out = await look(shop, SHARE)
    assert not out["ok"] and "unknown, not zero" in out["reason"] and "secret" not in out["reason"]
    out = await look(shop, "SELECT SUM(amount) AS x FROM variable_costs", from_day="2026-01-01", to_day="2026-02-01")
    assert out["data"]["rows"] == [{"x": None}] and any("missing data, not zero" in w for w in out["warnings"])


def syrve(monkeypatch, answer):
    """The readers of facts.py against replies in Syrve's own form."""
    asked = []

    async def post(path, body, *a, **k):
        asked.append(body)
        return {"data": answer}

    async def with_syrve(env, work):
        return await work(None, post)

    monkeypatch.setattr(facts, "with_syrve", with_syrve)
    return asked


async def test_the_sales_are_read_from_syrve_with_the_pages_own_filters(small, monkeypatch):
    row = {"OpenDate.Typed": "2026-12-20T00:00:00", "DishDiscountSumInt": 100.5, "UniqOrderId.OrdersCount": 3}
    asked = syrve(monkeypatch, [{**row, "HourOpen": "19", "PayTypes": "Wolt"}, {**row, "HourOpen": 10, "PayTypes": "ნაღდი"}, {**row, "HourOpen": 10, "PayTypes": "მარკეტინგი"}])
    assert (await facts.fetch_sales(small, "2026-12-20", "2026-12-20"))["rows"] == [["2026-12-20", 19, "Wolt", "wolt", 100.5, 3], ["2026-12-20", 10, "ნაღდი", "restaurant", 100.5, 3]]
    assert asked[0]["filters"] == facts.menu.sales_filters("2026-12-20", "2026-12-20") and "HourOpen" in asked[0]["groupByRowFields"]
    assert [r[1] for r in (await facts.fetch_pays(small, "2026-12-20", "2026-12-20"))["rows"]] != [] and "HourOpen" not in asked[1]["groupByRowFields"]


async def test_the_sold_dishes_are_added_up_by_channel(small, monkeypatch):
    row = {"OpenDate.Typed": "2026-12-20", "DishId": "ABC", "DishName": "ფოკაჩა", "DishAmountInt": 2, "DishDiscountSumInt": 30}
    syrve(monkeypatch, [{**row, "PayTypes": "ნაღდი"}, {**row, "PayTypes": "ბარათი"}, {**row, "PayTypes": "Glovo"}])
    assert (await facts.fetch_dishes(small, "2026-12-20", "2026-12-20"))["rows"] == [["2026-12-20", "abc", "ფოკაჩა", "restaurant", 4, 60], ["2026-12-20", "abc", "ფოკაჩა", "glovo", 2, 30]]


async def test_hours_are_read_only_when_they_are_asked_for(shop, monkeypatch):
    async def never(env, frm, to):
        raise AssertionError("the long report was read")

    monkeypatch.setattr(facts, "fetch_sales", never)
    assert (await look(shop, SHARE))["ok"] and not (await look(shop, "SELECT hour, SUM(amount) AS x FROM sales GROUP BY hour"))["ok"]


async def test_a_salary_is_never_one_persons(shop, monkeypatch):
    async def paid(env, frm, to, fresh=False):
        row = {"off": False, "kind": "transfer", "purpose": "ხელფასი", "toKa": "", "date": "2026-12-10"}
        return {"rows": [{**row, "to": "ნინო ნინიძე", "amount": 1200.5}, {**row, "to": "გია გიაშვილი", "amount": 900}, {**row, "to": "შპს რამე", "purpose": "ინვოისი", "amount": 50}], "cash": {"error": "", "pending": 0}, "bankFrom": ""}

    monkeypatch.setattr(analysis.expenses, "build_expenses", paid)
    out = await look(shop, "SELECT paid_to, amount FROM payments ORDER BY amount DESC")
    assert out["data"]["rows"] == [{"paid_to": "ხელფასები", "amount": 2100.5}, {"paid_to": "შპს რამე", "amount": 50}]


async def test_a_waybills_number_is_shown_but_a_phone_is_not(shop):
    out = await look(shop, """SELECT waybill AS "ზედნადები", '599123456' AS "ტელ" FROM waybills WHERE waybill = '0900000005'""")
    assert out["data"]["rows"] == [{"ზედნადები": "0900000005", "ტელ": "…"}]


def test_a_number_in_a_query_must_come_from_somewhere():
    odd = analysis.odd_numbers
    assert odd("SELECT 100.0 * SUM(x) / 12 FROM t WHERE month > '2026-07' LIMIT 30") == []
    assert odd("SELECT cost * 1.2 FROM t", "რომ 20%-ით გაძვირდეს") == [] and odd("SELECT cost * 1.23 FROM t", "რომ 20%-ით გაძვირდეს") == ["1.23"]
    assert odd("SELECT 4911.05 / SUM(x) FROM t") == ["4911.05"] and odd("SELECT 4911.05 / SUM(x) FROM t", '{"total": 4911.05}') == []


def test_names_are_found_in_any_spelling():
    assert analysis.is_like("ბურატა 125გ", "burrata") and analysis.is_like("შპს ნიკალა", "ნიკალას") and analysis.is_like("პომიდორი", "პომიდვრის")
    assert not analysis.is_like("ქათმის სენდვიჩი", "ტრიუფელის სენდვიჩი") and not analysis.is_like(None, "x")


Q = "საშუალოდ რამდენია delivery-ის წილი?"


async def test_the_whole_way_and_a_made_up_number_is_caught(people, script):
    call = [("analyze", {"what": "აპების წილი", "sql": SHARE})]
    way = route("dashboard.monthly", standalone_question=Q, intent="data", agents=["finance"], navigate_now=False)
    script.answers = [way, call, "დაახლოებით 23%.", "აპების წილია **22%** [1]."]
    r = await ask(people[0], Q)
    assert r["text"] == "აპების წილია **22%** [1]." and r["sources"][0]["nav_id"] == "dashboard.live"


async def test_a_number_typed_into_the_query_does_not_become_a_result(people, script):
    bad = [("analyze", {"what": "x", "sql": "SELECT 7777.5 AS profit FROM days LIMIT 1"})]
    way = route("dashboard.monthly", standalone_question=Q, intent="data", agents=["finance"], navigate_now=False)
    script.answers = [way, bad, "მოგებაა 7777.5 ₾.", "მოგებაა 7777.5 ₾."]
    assert "7777" not in (await ask(people[0], Q))["text"]


def test_the_sample_is_the_day_it_says():
    assert date(2026, 12, 25).weekday() == 4 and sum(takings("2026-12-25").values()) == 640.5
