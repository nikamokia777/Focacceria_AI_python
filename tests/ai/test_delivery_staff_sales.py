"""Delivery, Staff and tasks, and Sales on the made-up restaurant with made-up models."""

import json

import pytest

from app.ai import actions, evals_sample, tools
from app.ai.evals_sample import takings
from app.ai.specialist import Person
from app.services import apps, auth, bank, facts, profit
from tests.ai.conftest import ask, route

CEO, MANAGER = Person(1, "ceo"), Person(2, "manager")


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


async def look(env, tool, user=MANAGER, /, **args):
    out, _ = await tools.call(env, tools.by_name()[tool], args, user)
    assert out["ok"], out
    return out["data"], out


async def why_not(env, tool, user=MANAGER, /, **args):
    out, _ = await tools.call(env, tools.by_name()[tool], args, user)
    assert not out["ok"], out
    return out["reason"]


def asks(agent, q, intent="data", **over):
    return route(standalone_question=q, intent=intent, agents=[agent], navigate_now=False, **over)


# ── delivery ─────────────────────────────────────────────────────────────────
async def test_the_apps_cost_is_the_monthly_tabs(shop):
    d, _ = await look(shop, "app_costs")
    m = next(m for m in (await profit.load_months(shop))["months"] if m["month"] == "2026-12")
    assert d["together"]["kept_by_the_app"] == profit._r2(m["appsCost"]) and d["together"]["sales"] == m["apps"]["total"]["sales"]
    one, _ = await look(shop, "app_costs", app="wolt", month="2026-11")
    assert [x["app"] for x in one["by_app"]] == ["Wolt"] and one["together"]["percent_of_sales"] == 29
    assert "known for: 2026-10" in await why_not(shop, "app_costs", month="2026-05")


async def test_a_missing_an_unread_and_a_dearer_invoice(shop):
    await evals_sample.trouble(shop)
    d, out = await look(shop, "app_invoices")
    assert [(x["app"], x["from"], x["to"]) for x in d["missing_and_late"]] == [("Glovo", "2026-11-15", "2026-11-29")]
    assert {x["from"] for x in d["not_due_yet"]} == {"2026-12-15"} and d["came_but_not_read"] == [{"app": "Glovo", "came_on": "2026-12-23", "failed": True}]
    one, _ = await look(shop, "app_invoice", app="wolt")
    c = one["charges"][0]
    assert (c["charge"], c["usual_percent"], c["difference_gel"]) == ("commission", 29, 60) and one["sales_in_syrve"] == one["sales_on_invoice"]
    assert "no such invoice" in await why_not(shop, "app_invoice", invoice="nosuch")


async def test_the_bank_is_only_for_the_ceo(shop):
    for tool, args in (("app_invoices", {}), ("app_invoice", {"app": "wolt"})):
        d, out = await look(shop, tool, **args)
        assert "received_in_bank" not in json.dumps(d) and "payouts_not_seen" not in json.dumps(d) and any("only to the CEO" in w for w in out["warnings"])
        assert "received_in_bank" in json.dumps((await look(shop, tool, CEO, **args))[0])


def inv(src, a, b, came=None, **more):
    return {"src": src, "from": a, "to": b, "day": came or b, **more}


def test_when_an_invoice_is_late():
    two = [inv("wolt", "2026-11-01", "2026-11-15", "2026-11-17"), inv("wolt", "2026-11-16", "2026-11-30", "2026-12-02")]
    daily = {"wolt": {f"2026-12-{d:02d}": 10 for d in range(1, 26)}, "glovo": {"2026-12-01": 5}}
    late = lambda day: [(m["from"], m["late"]) for m in apps.missing_invoices(two, daily, day)]  # noqa: E731
    assert late("2026-12-20") == [("2026-12-01", False)] and late("2026-12-22") == [("2026-12-01", False)] and late("2026-12-23") == [("2026-12-01", True)]
    gap = [*two, inv("wolt", "2026-12-10", "2026-12-20")]
    assert [(m["from"], m["to"], m["late"]) for m in apps.missing_invoices(gap, daily, "2026-12-20")] == [("2026-12-01", "2026-12-09", True)]
    assert apps.missing_invoices([], daily, "2026-12-25") == [] and apps.missing_invoices(two, None, "2026-12-25") == []


# ── sales ────────────────────────────────────────────────────────────────────
async def test_equal_days_are_compared_and_today_is_left_out(shop):
    d, out = await look(shop, "compare_sales", from_day="2026-12-19", to_day="2026-12-25")
    week = sum(sum(takings(f"2026-12-{x}").values()) for x in range(19, 25))
    assert d["these_days"]["to"] == "2026-12-24" and d["these_days"]["sales"] == week and any("left out" in w for w in out["warnings"])
    assert d["same_weekdays_before"]["from"] == "2026-12-12" and d["usual_level"]["difference_percent"] == 0 and d["usual_level"]["weeks_known"] == 8


async def test_an_unusual_day_and_a_small_sample(shop, monkeypatch):
    async def days(env, frm, to):
        return {"rows": [["2026-12-24", 900, 20], ["2026-12-17", 1200, 30], ["2026-12-10", 1000, 25]]}

    monkeypatch.setattr(facts, "fetch_days", days)
    d, out = await look(shop, "compare_sales", from_day="2026-12-24", to_day="2026-12-24")
    assert d["usual_level"] == {"sales": 1100, "how": "the average of the same weekdays in the 8 weeks before", "weeks_known": 2, "difference_gel": -200, "difference_percent": -18.2}
    assert d["same_weekdays_before"]["difference_gel"] == -300 and any("too small" in w for w in out["warnings"])


async def test_today_is_compared_until_this_hour_only(shop):
    d, _ = await look(shop, "compare_sales", from_day="2026-12-25", to_day="2026-12-25")
    assert d["today_until"] == "12:00" and d["sales"] == 51.24 and d["usual_until_this_hour"] == 135.2 and d["comparable_days"] == 8


async def test_sales_to_expect_are_an_estimate(shop):
    d, out = await look(shop, "compare_sales", from_day="2026-12-26", to_day="2026-12-27")
    assert d["estimate"] and d["expected_sales"] == 1930 + 1610 and d["weeks_known"] == 8 and "estimate" in out["warnings"][0]


async def test_hours_dishes_write_offs_and_cancelled(shop):
    d, _ = await look(shop, "busy_hours")
    assert d["best_is_above_weakest_by"]["gel"] == round(d["best_weekday"]["average_sales"] - d["weakest_weekday"]["average_sales"], 2)
    assert d["busiest_hours"][0]["hour"] == "19:00–20:00" and d["best_weekday"]["weekday"] == "Saturday" and d["days_with_sales"] == 28
    d, _ = await look(shop, "dishes_sold", from_day="2026-12-24", to_day="2026-12-24", dish="სენდვიჩი")
    sold = {evals_sample.DISHES[k][0]: n for k, n in evals_sample._sold(evals_sample.date(2026, 12, 24)).items() if "სენდვიჩი" in evals_sample.DISHES[k][0]}
    assert {x["dish"]: x["portions"] for x in d["list"]} == sold and d["portions"] == sum(sold.values())
    assert "no dish like" in await why_not(shop, "dishes_sold", from_day="2026-12-24", to_day="2026-12-24", dish="ხინკალი")
    d, _ = await look(shop, "write_offs")
    assert d["cost"] == sum(x["cost"] for x in d["items"]) == 67
    d, _ = await look(shop, "cancellations")
    assert d["at_menu_price"] == 80 and d["cancelled_portions"] == 6


async def test_cancelled_orders_are_what_the_other_reports_leave_out(small, monkeypatch):
    asked = []

    async def post(path, body, *a, **k):
        asked.append(body)
        return {"data": [{"OpenDate.Typed": "2026-12-20T00:00:00", "DishName": "ფოკაჩა", "DishAmountInt": 1, "DishSumInt": 12}]}

    async def with_syrve(env, work):
        return await work(None, post)

    monkeypatch.setattr(facts, "with_syrve", with_syrve)
    assert (await facts.fetch_cancelled(small, "2026-12-20", "2026-12-20"))["rows"] == [["2026-12-20", "ფოკაჩა", 1, 12]]
    assert asked[0]["filters"]["OrderDeleted"] == {"filterType": "ExcludeValues", "values": ["NOT_DELETED"]} and asked[0]["filters"]["OpenDate.Typed"]["from"] == "2026-12-20"


@pytest.mark.parametrize("tool", ["compare_sales", "busy_hours", "write_offs", "cancellations", "app_costs", "attendance"])
async def test_a_silent_source_is_not_zero(shop, monkeypatch, tool):
    async def down(*a, **k):
        raise RuntimeError("password=secret")

    from app.ai.tools import delivery, staff

    for n in ("fetch_days", "fetch_sales", "fetch_writeoffs", "fetch_cancelled"):
        monkeypatch.setattr(facts, n, down)
    monkeypatch.setattr(delivery, "cached", down)
    monkeypatch.setattr(staff, "cached", down)
    reason = await why_not(shop, tool, **({"from_day": "2026-12-24", "to_day": "2026-12-24"} if tool == "compare_sales" else {}))
    assert "unknown, not zero" in reason and "secret" not in reason


# ── staff and tasks ──────────────────────────────────────────────────────────
async def test_shifts_and_hours(shop):
    d, _ = await look(shop, "shifts")
    assert {x["employee"]: x["state"] for x in d["list"]} == {"ნინო ბერიძე": "on shift now", "ანა ლომიძე": "on shift now", "გიორგი კაპანაძე": "starts later today"}
    d, out = await look(shop, "shifts", from_day="2026-12-01", to_day="2026-12-25", person="გიორგის")
    assert d["by_person"] == [{"employee": "გიორგი კაპანაძე", "role": "მიმტანი", "shifts": 5, "days": 5, "hours": 42.5}]  # 16:00–00:30 is 8.5 hours
    d, out = await look(shop, "shifts", from_day="2026-08-01", to_day="2026-08-02")
    assert d["shifts"] == 0 and any("missing data" in w for w in out["warnings"])
    assert "no employee like" in await why_not(shop, "shifts", person="ზურაბი")


async def test_private_notes_and_pay_stay_here(shop):
    for user in (CEO, MANAGER):
        texts = [json.dumps((await look(shop, t, user, **a))[1], ensure_ascii=False) for t, a in (("shifts", {"from_day": "2026-12-01"}), ("attendance", {}), ("tasks", {"show": "all"}))]
        texts.append(json.dumps((await tools.call(shop, tools.by_name()["analyze_goods"], {"what": "ცვლები", "sql": "SELECT * FROM shifts"}, user))[0], ensure_ascii=False))
        assert not any("ექიმთან" in t or "1500" in t or "0000000001" in t for t in texts)
    wide = {"from_day": "2026-12-01", "to_day": "2026-12-25"}
    assert "overtime" not in json.dumps((await look(shop, "shifts", MANAGER, **wide))[0]) and '"overtime_pay_gel": 25' in json.dumps((await look(shop, "shifts", CEO, **wide))[0])


async def test_who_was_late(shop):
    d, _ = await look(shop, "attendance")
    assert {x["employee"]: (x["late_days"], x["late_minutes"]) for x in d["by_person"]} == {"ანა ლომიძე": (2, 55), "გიორგი კაპანაძე": (1, 40), "ნინო ბერიძე": (1, 25)}
    assert all(x["late_minutes"] for x in d["list"])
    assert "unknown" in await why_not(shop, "attendance", from_day="2026-10-01", to_day="2026-10-03")


async def test_tasks(shop):
    d, _ = await look(shop, "tasks")
    assert (d["open"], d["late"], d["without_a_responsible_person"]) == (3, 1, 1) and d["list"][0]["days_late"] == 5
    assert [x["task"] for x in d["daily_tasks_today"]["not_done_yet"]] == ["სალაროს დათვლა დახურვისას"]
    assert [x["task"] for x in (await look(shop, "tasks", show="today"))[0]["list"]] == ["მაცივრის ოსტატის გამოძახება"]


async def test_paid_salaries_only_for_the_ceo_and_names_only_when_asked(shop):
    assert "only for the CEO" in await why_not(shop, "salaries_paid")
    d, _ = await look(shop, "salaries_paid", CEO, month="2026-11")
    assert d["paid_in_the_month"] == 5650.5 and d["people_paid"] == 4 and "people" not in d
    d, out = await look(shop, "salaries_paid", CEO, month="2026-11", person="ნინოს")
    assert d["people"] == [{"name": "ნინო ბერიძე", "paid": 1800, "transfers": [{"date": "2026-11-28", "gel": 1800}]}]
    assert "0000000001" not in json.dumps(out) and "are unknown" in await why_not(shop, "salaries_paid", CEO, month="2026-05")


# ── cards ────────────────────────────────────────────────────────────────────
async def card(env, tool, user=MANAGER, /, **args):
    out, r = await tools.call(env, tools.by_name()[tool], args, user)
    assert out["ok"], out
    return r.action


async def test_a_task_needs_a_person_and_a_day(shop, people):
    assert "wrong arguments" in await why_not(shop, "propose_task", title="სარდაფის დალაგება") and "passed already" in await why_not(shop, "propose_task", title="სარდაფი", responsible="ნინო", due="2026-12-01")
    assert "already" in await why_not(shop, "propose_task", title="ტერასის ნათურების შეცვლა", responsible="ნინო", due="2026-12-30")
    a = await card(shop, "propose_task", title="სარდაფის დალაგება", responsible="ნინოს", due="2026-12-28")
    assert len((await look(shop, "tasks"))[0]["list"]) == 3
    await actions.decide(shop, await auth.active_user(shop, "manager"), a["id"], True)
    new = next(x for x in (await look(shop, "tasks"))[0]["list"] if x["task"] == "სარდაფის დალაგება")
    assert new["responsible"] == "ნინო ბერიძე" and new["due"] == "2026-12-28"


async def saved(env):
    return {(s["emp"], s["day"], s["from"], s["to"]) for s in (await env.kv.get("dash:data:staff", "json"))["shifts"]}


async def test_a_shift_is_added_changed_and_removed_only_after_approval(shop, people):
    user, before = await auth.active_user(shop, "manager"), await saved(shop)
    a = await card(shop, "propose_shift", person="ლუკა", day="2026-12-26", what="add", start="10:00", end="18:00")
    assert await saved(shop) == before and a["rows"][-1] == {"label_ka": "საათები", "label_en": "Hours", "before": "—", "after": "10:00–18:00"}
    ver = await bank.load_version(shop)
    assert (await actions.decide(shop, user, a["id"], True))["status"] == "done"
    assert await saved(shop) - before == {("e4", "2026-12-26", "10:00", "18:00")} and await bank.load_version(shop) != ver
    b = await card(shop, "propose_shift", person="ლუკა", day="2026-12-26", what="change", end="20:00")
    await actions.decide(shop, user, b["id"], True)
    assert ("e4", "2026-12-26", "10:00", "20:00") in await saved(shop)
    c = await card(shop, "propose_shift", person="ლუკა", day="2026-12-26", what="remove")
    await actions.decide(shop, user, c["id"], True)
    assert await saved(shop) == before


async def test_a_shift_changed_meanwhile_stops_the_card_and_old_pages_cant_write_back(shop, people):
    from app.core.kv import Conflict

    user = await auth.active_user(shop, "manager")
    a = await card(shop, "propose_shift", person="ანა", day="2026-12-26", what="change", start="12:00")
    b = await card(shop, "propose_shift", person="ანა", day="2026-12-26", what="change", start="13:00")
    old, version = await shop.kv.save_from_page("dash:data:staff", lambda d: d)
    assert (await actions.decide(shop, user, a["id"], True))["status"] == "done"
    r = await actions.decide(shop, user, b["id"], True)
    assert r["status"] == "failed" and r["reason"] == "changed" and ("e3", "2026-12-26", "12:00", "20:00") in await saved(shop)
    with pytest.raises(Conflict):
        await shop.kv.save_from_page("dash:data:staff", lambda d: old, version, "page")


async def test_shifts_that_make_no_sense(shop):
    assert "already on shift" in await why_not(shop, "propose_shift", person="ნინო", day="2026-12-26", what="add", start="16:00", end="20:00")
    assert "from when to when" in await why_not(shop, "propose_shift", person="ლუკა", day="2026-12-26", what="add", start="16:00")
    assert "nothing to change" in await why_not(shop, "propose_shift", person="ლუკა", day="2026-12-26", what="remove")
    assert "wrong arguments" in await why_not(shop, "propose_shift", person="ლუკა", day="2026-12-26", what="add", start="25:00", end="26:00")


# ── whole questions ──────────────────────────────────────────────────────────
async def test_each_specialist_answers_the_manager(people, script):
    for agent, q, call, said, place in (("sales", "დღეს რამდენი გავყიდეთ?", ("sales_between", {"from_day": "2026-12-25", "to_day": "2026-12-25"}), "დღეს გაყიდვებია **640.5 ₾** [1].", "dashboard.live"),
                                        ("delivery", "აპების ხარჯი რა არის?", ("app_costs", {}), "ამ თვეში აპებმა დაიტოვეს **2226.11 ₾** [1].", "dashboard.monthly"),
                                        ("staff_tasks", "ვინ მუშაობს დღეს?", ("shifts", {}), "**ნინო ბერიძე**: 09:00–17:00 [1].", "dashboard.employees")):
        script.answers = [asks(agent, q), [call], said]
        r = await ask(people[1], q)
        assert r["text"] == said and r["ids"] == [place], agent


async def test_the_managers_answer_is_never_the_ceos(people, script):
    """The CEO's answer names bank receipts; it is saved. The manager asks the same words and gets an own answer."""
    q = "გადმოგვირიცხა Wolt-მა?"
    ceo, manager = "ბანკში ჩარიცხვა არ ჩანს [1].", "ბანკის მონაცემები მხოლოდ დირექტორისთვისაა [1]."
    script.answers = [asks("delivery", q), [("app_invoices", {"app": "wolt"})], ceo, asks("delivery", q), [("app_invoices", {"app": "wolt"})], manager]
    assert (await ask(people[0], q))["text"] == ceo and (await ask(people[1], q))["text"] == manager


async def test_the_manager_hears_no_salary_even_when_the_model_tries(people, script):
    q = "რამდენი ხელფასი გადავიხადეთ ნოემბერში?"
    script.answers = [asks("staff_tasks", q), [("salaries_paid", {"month": "2026-11"})], "ეს მხოლოდ დირექტორისთვისაა."]
    r = await ask(people[1], q)
    assert "5650" not in r["text"] and "დირექტორ" in r["text"]


async def test_a_statistic_of_the_ceo_is_worked_out_by_finance(people, script, monkeypatch):
    """Finance has the stronger model and all the tables. The manager may not ask Finance, so Sales does it itself."""
    from app.ai import specialist

    ran, run = [], specialist.run

    async def spy(env, models, agent, **k):
        ran.append(agent.name)
        return await run(env, models, agent, **k)

    monkeypatch.setattr(specialist, "run", spy)
    q = "რა იყო გაყიდვების საშუალო ნოემბერში?"
    count = [("analyze_goods", {"what": "დღეები", "sql": "SELECT COUNT(*) AS n FROM days WHERE month = '2026-11'"})]
    said = "ნოემბერში **30** დღეა [1]."
    script.answers = [asks("sales", q), count, [("analyze", count[0][1])], said, said]
    assert "30" in (await ask(people[0], q))["text"] and ran == ["sales", "finance"]
    ran.clear()
    script.answers = [asks("sales", q), count, said]
    assert "30" in (await ask(people[1], q))["text"] and ran == ["sales"]


async def test_empty_arguments_mean_not_given(shop):
    d, _ = await look(shop, "app_invoices", app="", from_day="", to_day=None)
    assert d["invoices"] == (await look(shop, "app_invoices"))[0]["invoices"]
    assert "wrong arguments" in await why_not(shop, "propose_task", title="", responsible="ნინო", due="2026-12-28")


async def test_charged_is_not_paid(shop):
    """11 400 ₾ is what November is charged with; 5 650.50 ₾ is what was really transferred."""
    _, out = await look(shop, "analyze", CEO, what="ხელფასები", sql="SELECT amount FROM fixed_costs WHERE month = '2026-11' AND name LIKE '%ხელფას%'")
    assert any("not what was paid" in w for w in out["warnings"])
    _, out = await look(shop, "analyze", CEO, what="ქირა", sql="SELECT name, amount FROM fixed_costs WHERE month = '2026-11' AND name LIKE '%ქირა%'")
    assert not any("not what was paid" in w for w in out["warnings"])


def test_each_specialist_gets_its_own_part(monkeypatch):
    from app.ai import graph
    from app.ai.graph import Route, part_of

    two = Route(**route(agents=["sales", "staff_tasks"], parts=["რამდენი გავყიდეთ?", "ვინ მუშაობს?"]))
    assert part_of(two, "sales", "მთელი") == "რამდენი გავყიდეთ?" and part_of(two, "staff_tasks", "მთელი") == "ვინ მუშაობს?"
    assert part_of(Route(**route(agents=["sales", "staff_tasks"], parts=["მხოლოდ ერთი"])), "sales", "მთელი") == "მთელი"
    assert part_of(Route(**route(agents=["sales", "staff_tasks"], parts=["", "ვინ?"])), "sales", "მთელი") == "მთელი"
    assert part_of(Route(**route(agents=["sales"], parts=["სხვა"])), "sales", "მთელი") == "მთელი"
    monkeypatch.setattr(graph, "STANDS_IN", {"lawyer": "accountant"})
    law = Route(**route(agents=["lawyer", "accountant"], parts=["შვებულება?", "დღგ?"]))
    assert part_of(law, "accountant", "მთელი") == "შვებულება?\nდღგ?"  # one who answers for another
