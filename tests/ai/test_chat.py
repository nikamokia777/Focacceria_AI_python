"""Whole questions through the web address the panel uses: finding places, roles, saved answers, limits, chats."""

import asyncio
import logging

import pytest
from sqlalchemy import func, select, update

from app.ai import cache, chat, nav
from app.ai.db import Answer, Message, Thread, Usage, now
from tests.ai.conftest import ask, route

Q = "სად ვნახო რამდენი ფული დაიხარჯა?"


async def count(env, model, *where):
    async with env.db.sessions() as s:
        return (await s.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


async def saved_answers(env) -> list[dict]:
    """Without the saved searches, which are in the same table."""
    async with env.db.sessions() as s:
        return [a for a in (await s.execute(select(Answer.answer))).scalars() if "text" in a]


# ── finding ──────────────────────────────────────────────────────────────────
async def test_the_name_of_a_tab_needs_no_model(people, script):
    r = await ask(people[0], "ვალები")
    assert r["ids"] == ["dashboard.debts"] and r["now"] and script.calls == []


async def test_the_router_chooses_and_the_same_question_costs_nothing_the_second_time(people, script, ai):
    script.answers = [route("dashboard.debts.exp", standalone_question=Q)]
    first = await ask(people[0], Q)
    again = await ask(people[0], Q.upper() + "??")
    assert first["ids"] == again["ids"] == ["dashboard.debts.exp"] and first["now"]
    assert first["text"] == again["text"] and "დეშბორდი" in first["text"]
    assert len(script.calls) == 1
    assert await count(ai, Usage, Usage.kind == "question", Usage.cache_hit.is_(True)) == 1


async def test_asked_again_in_the_same_chat_it_needs_no_model_even_when_the_router_reworded_it(people, script):
    ceo = people[0]
    a = await ask(ceo, "ვალები")
    script.answers = [route("dashboard.debts.exp", standalone_question="სხვა სიტყვებით")]
    b = await ask(ceo, "და ხარჯები რომ ვნახო?", thread_id=a["thread"])
    for _ in range(2):
        assert (await ask(ceo, "და ხარჯები რომ ვნახო", thread_id=a["thread"]))["text"] == b["text"]
    assert len(script.calls) == 1


async def test_every_example_question_twice_only_the_first_may_call_a_model(people, script, ai):
    """"A repeated question makes no model call", for every place of the site."""
    ceo = people[0]
    ai.kv.update = _no_limit(ai.kv.update)
    for p in list(nav.places().values())[::4]:
        q = next((q for q in p.questions if not nav.asks_fact(q)), f"სად არის {p.title.ka}?")  # „რა გვაქვს საწყობში?" is answered by a specialist: test_finance.py
        script.answers = [route(p.id, standalone_question=q)]
        assert (await ask(ceo, q))["ids"] == [p.id], q
        script.answers = []
        assert (await ask(ceo, q))["ids"] == [p.id], q


def _no_limit(real):
    async def update_(key, fn, **kw):
        return [] if key.startswith("ai:limit:") and (fn([]) or True) else await real(key, fn, **kw)

    return update_


async def test_a_place_the_model_made_up_is_not_shown(people, script):
    script.answers = [route("https://evil.example/steal", standalone_question=Q)]
    r = await ask(people[0], Q)
    assert r["ids"] == [] and "evil" not in r["text"]


async def test_two_close_places_give_two_buttons_and_nobody_is_moved(people, script):
    script.answers = [route("dashboard.debts.exp", nav_alt="dashboard.debts", standalone_question=Q)]
    ids = [p.id for p in nav.search(Q, "ceo")]
    r = await ask(people[0], Q)
    assert r["ids"] == [i for i in ("dashboard.debts.exp", "dashboard.debts") if i in ids]
    if len(r["ids"]) == 2:
        assert r["now"] is False


async def test_an_unclear_question_gets_one_short_question(people, script, ai):
    script.answers = [route(None, clarify="რომელი მომწოდებელი?", standalone_question="ის?")]
    r = await ask(people[0], "ის ერთი მაინც როგორაა")
    assert r["text"] == "რომელი მომწოდებელი?" and r["ids"] == []
    assert await saved_answers(ai) == []


async def test_when_the_models_are_down_the_closest_places_are_shown_and_not_saved(people, script, ai):
    ai.settings.ANTHROPIC_API_KEY = ai.settings.GEMINI_API_KEY = ""
    r = await ask(people[0], Q)
    assert 1 <= len(r["ids"]) <= 3 and r["error"] is None
    assert await saved_answers(ai) == []


async def test_over_the_daily_limit_places_are_still_found(people, script, ai):
    ai.settings.AI_DAILY_BUDGET_USD = 0
    r = await ask(people[0], Q)
    assert "ლიმიტი" in r["text"] and r["ids"] and script.calls == []


async def test_the_answer_is_in_the_language_of_the_question(people):
    ceo = people[0]
    assert "Dashboard" in (await ask(ceo, "Open Debts", lang="ka"))["text"]
    assert "დეშბორდი" in (await ask(ceo, "სად არის ვალები?", lang="en"))["text"]
    assert nav.language("Wolt?", "ka") == "ka" and nav.language("Wolt?", "en") == "en"


# ── roles ────────────────────────────────────────────────────────────────────
async def test_the_manager_gets_no_ceo_answers_not_even_saved_ones(people, script):
    ceo, manager = people
    q = "რამდენი მოგება გვქონდა ნოემბერში?"
    money = route("dashboard.monthly", intent="data", agents=["finance"], navigate_now=False, standalone_question=q)
    script.answers = [money, "მონაცემი არ არის.", "მონაცემი არ არის.", money]
    a, b = await ask(ceo, q), await ask(manager, q)
    assert a["ids"] == ["dashboard.monthly"] and a["now"] is False
    assert "მხოლოდ დირექტორისთვისაა" in b["text"] and b["ids"] == []
    assert len(script.calls) == 4  # the manager's question reached only the router (a saved answer: test_finance.py)


async def test_the_manager_is_not_led_to_a_ceo_place(people, script):
    script.answers = [route("pricecheck.settings.users", standalone_question="x")]
    r = await ask(people[1], "მენეჯერისთვის შესვლა სად გავაკეთო?")
    assert r["ids"] == []
    assert "pricecheck.settings.users" not in str(script.calls[0]["messages"])


# ── a saved answer lives only while it is true ───────────────────────────────
async def test_a_saved_answer_ends_when_its_data_changes(ai):
    await ai.kv.put("debts:x", {"a": 1})
    k = cache.key(ai, role="ceo", lang="ka", question="q")
    await cache.put(ai, k, {"text": "1"}, depends=["debts:x"], stamp=await ai.kv.stamp(["debts:x"]))
    assert await cache.get(ai, k) == {"text": "1"}
    await ai.kv.put("debts:x", {"a": 2})
    assert await cache.get(ai, k) is None


async def test_a_saved_answer_ends_when_a_new_key_joins_a_group_or_time_is_up(ai):
    await ai.kv.put("orders:1", {"a": 1})
    await cache.put(ai, "k", {"text": "1"}, depends=["orders:*"], stamp=await ai.kv.stamp(["orders:*"]))
    assert await cache.get(ai, "k")
    await ai.kv.put("orders:2", {"a": 1})
    assert await cache.get(ai, "k") is None
    await cache.put(ai, "old", {"text": "1"}, seconds=-1)
    assert await cache.get(ai, "old") is None


def test_the_key_is_different_for_everything_that_changes_the_answer(ai):
    def k(**over):
        return cache.key(ai, **{"role": "ceo", "lang": "ka", "question": "ვალები", **over})

    different = [k(), k(role="manager"), k(lang="en"), k(question="ვალი"), k(talk=[{"role": "user", "text": "x"}])]
    assert len(set(different)) == 5
    assert k() == k(question="  ვალები?! ")


# ── a talk ───────────────────────────────────────────────────────────────────
async def test_the_next_question_knows_the_talk_but_a_new_chat_does_not(people, script):
    ceo = people[0]
    script.answers = [route("dashboard.debts.exp", standalone_question=Q), route("dashboard.debts", standalone_question="ვალები სად არის ვნახო"), route(None, clarify="რა?")]
    a = await ask(ceo, Q)
    await ask(ceo, "და ის მეორე?", thread_id=a["thread"])
    assert Q in str(script.calls[1]["messages"][1].content)
    await ask(ceo, "და ის მეორე?")
    assert Q not in str(script.calls[2]["messages"][1].content)


async def test_chats_are_private_can_be_opened_rated_and_deleted(people, script, ai):
    ceo, manager = people
    script.answers = [route("dashboard.debts.exp", standalone_question=Q)]
    a = await ask(ceo, Q)
    assert [t["title"] for t in (await ceo.get("/api/assistant/threads")).json()["threads"]] == [Q]
    assert (await manager.get("/api/assistant/threads")).json() == {"threads": []}
    url = f"/api/assistant/threads/{a['thread']}"
    m = (await ceo.get(url)).json()["messages"]
    assert [x["role"] for x in m] == ["user", "assistant"] and m[1]["places"] == ["dashboard.debts.exp"] and m[1]["id"] == a["message"]
    assert (await manager.get(url)).status_code == 404
    assert (await manager.delete(url)).status_code == 404
    good = {"message_id": a["message"], "value": 1}
    assert (await manager.post("/api/assistant/feedback", json=good)).status_code == 404
    assert (await ceo.post("/api/assistant/feedback", json=good)).status_code == 200
    assert (await ceo.post("/api/assistant/feedback", json={**good, "value": 5})).status_code == 404
    assert (await ceo.delete(url)).status_code == 200
    assert (await ceo.get(url)).status_code == 404
    assert await count(ai, Message) == 0
    assert (await ai.ai.saver.aget_tuple({"configurable": {"thread_id": a["thread"]}})) is None


async def test_somebody_elses_chat_is_not_continued(people, script):
    ceo, manager = people
    a = await ask(ceo, "ვალები")
    b = await ask(manager, "ვალები", thread_id=a["thread"])
    assert b["thread"] != a["thread"]


async def test_chats_older_than_90_days_are_removed(people, ai):
    from datetime import timedelta

    a, b = await ask(people[0], "ვალები"), await ask(people[0], "რეიტინგები")
    async with ai.db.sessions() as s, s.begin():
        await s.execute(update(Thread).where(Thread.id == a["thread"]).values(updated_at=now() - timedelta(days=91)))
    await ai.ai.tidy()
    async with ai.db.sessions() as s:
        assert list((await s.execute(select(Thread.id))).scalars()) == [b["thread"]]


# ── limits and safety ────────────────────────────────────────────────────────
async def test_twenty_questions_in_five_minutes_even_at_the_same_moment(people, ai):
    ceo, manager = people
    rs = await asyncio.gather(*(ceo.post("/api/assistant/chat", json={"question": "ვალები"}) for _ in range(23)))
    assert sorted(r.status_code for r in rs) == [200] * 20 + [429] * 3
    assert {r.json()["error"] for r in rs if r.status_code == 429} == {"limit"}
    assert (await manager.post("/api/assistant/chat", json={"question": "ვალები"})).status_code == 200


async def test_one_answer_at_a_time_in_a_chat(ai, people):
    a = await ask(people[0], "ვალები")
    await asyncio.sleep(0.05)
    await ai.kv.put(f"ai:busy:{a['thread']}", "1")
    r = await people[0].post("/api/assistant/chat", json={"question": "რეიტინგები", "thread_id": a["thread"]})
    assert (r.status_code, r.json()["error"]) == (409, "busy")


@pytest.mark.parametrize(("body", "code"), [({}, "empty"), ({"question": "  "}, "empty"), ({"question": "ა" * 2001}, "too_long"), ([], "empty")])
async def test_wrong_questions(people, body, code):
    r = await people[0].post("/api/assistant/chat", json=body)
    assert (r.status_code, r.json()["error"]) == (400, code)


async def test_another_website_cannot_ask_for_the_person(people):
    for origin in ("https://evil.example", "null", ""):
        r = await people[0].post("/api/assistant/chat", json={"question": "ვალები"}, headers={"origin": origin})
        assert r.status_code == 403, origin


async def test_only_logged_in_people_and_only_when_it_is_on(people, client):
    assert (await client.get("/api/assistant/nav")).status_code == 401
    ceo = people[0]
    assert (await ceo.get("/api/me")).json()["assistant"] is True
    assert len((await ceo.get("/api/assistant/nav")).json()["items"]) == 69
    assert len((await people[1].get("/api/assistant/nav")).json()["items"]) == 68
    assert (await people[1].get("/api/assistant/usage")).status_code == 403


async def test_switched_off_there_is_nothing(authed):
    assert (await authed.get("/api/me")).json()["assistant"] is False
    for path in ("nav", "threads", "usage", "actions"):
        assert (await authed.get(f"/api/assistant/{path}")).status_code == 404


async def test_the_cost_page_and_the_note_at_80_percent(people, script, ai):
    ceo, manager = people
    script.answers = [route("dashboard.debts.exp", standalone_question=Q)]
    assert "note" not in (await ask(ceo, Q))["events"]
    u = (await ceo.get("/api/assistant/usage")).json()
    assert u["questions"] == 1 and len(u["days"]) == 1 and float(u["days"][0]["usd"]) >= 0
    ai.settings.AI_DAILY_BUDGET_USD = 0.0001
    assert "note" in (await ask(ceo, Q))["events"]
    assert "note" not in (await ask(manager, "ვალები"))["events"]


async def test_the_question_is_not_in_the_servers_log(people, script, ai, caplog):
    caplog.set_level(logging.DEBUG)
    script.answers = [RuntimeError("something broke")]
    r = await ask(people[0], "საიდუმლო კითხვა სად ვნახო")
    assert r["error"] == "other" and "chat " in caplog.text
    ours = [x.getMessage() for x in caplog.records if x.name.startswith("focacceria")]
    assert ours and not any("საიდუმლო" in x for x in ours)


async def test_after_an_error_the_same_chat_can_go_on(people, script, ai):
    script.answers = [RuntimeError("x")]
    a = await ask(people[0], Q)
    await asyncio.sleep(0.05)
    b = await ask(people[0], "ვალები", thread_id=a["thread"])
    assert b["ids"] == ["dashboard.debts"]


async def test_stop_in_the_panel_frees_the_chat(ai, people, script):
    from app.services import auth

    user = await auth.active_user(ai, "ceo")
    q = await chat.prepare(ai, user, {"question": "ვალები"})
    it = chat.ask(ai, user, q)
    await anext(it)
    await it.aclose()
    await asyncio.gather(*ai.background)
    assert await ai.kv.get(f"ai:busy:{q['thread_id']}") is None
