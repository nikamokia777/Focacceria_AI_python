"""Calls to the models: repeating, the other provider, the daily limit, the cost."""

import anthropic
import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select

from app.ai import usage
from app.ai.db import Usage
from app.ai.graph import Route
from app.ai import llm
from app.ai.llm import ModelsDown, WrongModel
from tests.ai.conftest import route

FAST, SMART = "claude-haiku-5-5", "gemini-4-hydrogen"
ASK = [HumanMessage("?")]


def failure(status):
    r = httpx.Response(status, request=httpx.Request("POST", "https://api.test"))
    return anthropic.APIStatusError("no", response=r, body=None)


async def rows(env):
    async with env.db.sessions() as s:
        return (await s.execute(select(Usage).order_by(Usage.id))).scalars().all()


async def test_a_short_failure_is_tried_again(ai, script):
    script.answers = [failure(529), failure(500), "კარგი"]
    r = await ai.ai.models.ask("fast", "test", ASK)
    assert (r.text, r.model, r.backup) == ("კარგი", FAST, False)
    assert len(script.calls) == 3


async def test_after_a_long_wait_the_other_provider_answers_at_once(ai, script, monkeypatch):
    """29 Dec 2026: Google hung, was asked again and again, and the 90 seconds of the question ended before the other model had a turn."""
    monkeypatch.setattr(llm, "SLOW", -1)
    script.answers = [failure(504), "კარგი", "ისევ"]
    r = await ai.ai.models.ask("fast", "test", ASK)
    assert (r.text, r.backup, len(script.calls)) == ("კარგი", True, 2)
    assert (await ai.ai.models.ask("fast", "test", ASK)).backup and len(script.calls) == 3  # the slow one rests for a minute


async def test_when_one_provider_is_down_the_other_answers_and_it_is_written_down(ai, script):
    script.answers = [failure(503)] * 3 + ["ok"]
    r = await ai.ai.models.ask("fast", "test", ASK)
    assert r.model == SMART and r.backup
    assert [(x.model, x.backup) for x in await rows(ai)] == [(SMART, True)]


@pytest.mark.parametrize("lib", ["httpx", "httpx2"])  # Anthropic's library uses the first, Google's the second
async def test_a_lost_connection_is_tried_again_and_then_the_other_provider_answers(ai, script, lib):
    lost = pytest.importorskip(lib).ConnectError("no internet")
    script.answers = [lost, lost, lost, "კარგი"]
    r = await ai.ai.models.ask("smart", "test", ASK)
    assert r.text == "კარგი" and r.backup and [c["model"] for c in script.calls] == [SMART] * 3 + [FAST]


async def test_a_bad_request_is_not_repeated(ai, script):
    script.answers = [failure(400), "ok"]
    assert (await ai.ai.models.ask("fast", "test", ASK)).model == SMART
    assert [c["model"] for c in script.calls] == [FAST, SMART]


async def test_an_unknown_model_name_is_reported_not_replaced(ai, script):
    script.answers = [failure(404)]
    with pytest.raises(WrongModel):
        await ai.ai.models.ask("fast", "test", ASK)
    assert len(script.calls) == 1


async def test_both_down(ai, script):
    script.answers = [failure(500)] * 6
    with pytest.raises(ModelsDown):
        await ai.ai.models.ask("fast", "test", ASK)


async def test_without_keys_nothing_is_called(ai, script):
    ai.settings.ANTHROPIC_API_KEY = ai.settings.GEMINI_API_KEY = ""
    with pytest.raises(ModelsDown):
        await ai.ai.models.ask("fast", "test", ASK)
    assert script.calls == []


async def test_a_broken_form_is_asked_again(ai, script):
    script.answers = [None, route("main", standalone_question="x")]
    r = await ai.ai.models.ask("fast", "router", ASK, schema=Route)
    assert r.data.nav_id == "main" and len(script.calls) == 2


async def test_a_refusal_is_said_not_repeated(ai, script):
    script.answers = [AIMessage("", response_metadata={"stop_reason": "refusal"})]
    r = await ai.ai.models.ask("fast", "router", ASK, schema=Route)
    assert r.refused and r.data is None and len(script.calls) == 1


async def test_a_mistake_in_our_own_code_is_not_hidden(ai, script):
    script.answers = [KeyError("bug")]
    with pytest.raises(KeyError):
        await ai.ai.models.ask("fast", "test", ASK)


async def test_the_daily_limit_stops_the_next_call(ai, script):
    ai.settings.AI_DAILY_BUDGET_USD = 0.0001
    script.answers = ["one", "two"]
    await ai.ai.models.ask("fast", "test", ASK)
    with pytest.raises(usage.NoBudget):
        await ai.ai.models.ask("fast", "test", ASK)
    assert len(script.calls) == 1


async def test_a_started_text_is_forgotten_when_the_call_fails(ai, script):
    script.answers = [failure(500), "ორი სიტყვა"]
    got = []

    async def on_text(x):
        got.append(x)

    r = await ai.ai.models.ask("fast", "test", ASK, on_text=on_text)
    assert got == [None, "ორი ", "სიტყვა"] and r.text == "ორი სიტყვა"


def test_cost_counts_cached_tokens_and_long_prompts():
    assert float(usage.cost(FAST, 1_000_00, 0, 0, 0)) == pytest.approx(0.01)
    assert float(usage.cost(FAST, 1000, 400, 100, 100)) == pytest.approx((500 * 0.10 + 400 * 0.01 + 100 * 0.125 + 100 * 0.50) / 1e6, abs=1e-6)
    assert float(usage.cost(FAST, 200_000)) == pytest.approx(0.1)
    assert usage.cost("some-new-model", 1_000_000) > 0


async def test_the_cost_of_a_call_is_saved_without_its_text(ai, script):
    script.answers = ["secret answer"]
    await ai.ai.models.ask("fast", "router", [HumanMessage("secret question")], user_id=7)
    [r] = await rows(ai)
    assert (r.kind, r.user_id, r.agent, r.input_tokens, r.cached_tokens, r.output_tokens) == ("call", 7, "router", 1000, 400, 100)
    assert "secret" not in str({c.name: getattr(r, c.name) for c in Usage.__table__.columns})
