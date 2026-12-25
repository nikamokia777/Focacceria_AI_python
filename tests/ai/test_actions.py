"""Approvals: nothing happens without a person's click, and only once."""

import asyncio
from datetime import timedelta

import pytest
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, update

from app.ai import actions
from app.ai.db import Action, Audit, now
from app.services import auth

TASK = {"title": "დარეკე მომწოდებელთან", "assignee": "ნინო", "due": "2026-12-31"}


async def tasks(env):
    return ((await env.kv.get("dash:data:tasks", "json")) or {}).get("overall") or []


async def audit(env, aid):
    async with env.db.sessions() as s:
        return list((await s.execute(select(Audit.event).where(Audit.action_id == aid).order_by(Audit.id))).scalars())


@pytest.fixture
async def card(ai, people):
    return await actions.propose(ai, await auth.active_user(ai, "manager"), "task_create", TASK)


async def test_a_proposal_changes_nothing_until_approve(ai, people, card):
    assert await tasks(ai) == [] and card["status"] == "pending"
    assert [r["after"] for r in card["rows"]] == ["დარეკე მომწოდებელთან", "ნინო", "31.12.2026"]
    assert [a["id"] for a in (await people[1].get("/api/assistant/actions")).json()["actions"]] == [card["id"]]
    r = await people[1].post(f"/api/assistant/actions/{card['id']}/approve")
    assert r.json()["action"]["status"] == "done" and r.json()["action"]["decided"].startswith("მენეჯერი, ")
    [t] = await tasks(ai)
    assert (t["title"], t["assignee"], t["due"], t["done"]) == (*TASK.values(), False)
    assert await audit(ai, card["id"]) == ["proposed", "approved", "done"]


async def test_two_people_at_once_only_the_first_counts(ai, people, card):
    url = f"/api/assistant/actions/{card['id']}/approve"
    rs = await asyncio.gather(people[0].post(url), people[1].post(url), people[0].post(url))
    assert sorted(r.status_code for r in rs) == [200, 409, 409]
    assert len(await tasks(ai)) == 1
    late = next(r for r in rs if r.status_code == 409).json()
    assert late["error"] == "decided" and late["action"]["id"] == card["id"]


async def test_reject(ai, people, card):
    r = await people[0].post(f"/api/assistant/actions/{card['id']}/reject")
    assert r.json()["action"]["status"] == "rejected"
    assert (await people[0].post(f"/api/assistant/actions/{card['id']}/approve")).status_code == 409
    assert await tasks(ai) == [] and await audit(ai, card["id"]) == ["proposed", "rejected"]


async def test_after_48_hours_it_is_too_late(ai, people, card):
    async with ai.db.sessions() as s, s.begin():
        await s.execute(update(Action).values(expires_at=now() - timedelta(minutes=1)))
    r = await people[0].post(f"/api/assistant/actions/{card['id']}/approve")
    assert (r.status_code, r.json()["error"], r.json()["action"]["status"]) == (409, "expired", "expired")
    assert await tasks(ai) == []


async def test_the_same_proposal_twice_is_one_card(ai, people, card):
    again = await actions.propose(ai, await auth.active_user(ai, "manager"), "task_create", TASK)
    assert again["id"] == card["id"]


async def test_the_model_cannot_add_fields_or_types(ai, people):
    ceo = await auth.active_user(ai, "ceo")
    with pytest.raises(ValidationError):
        await actions.propose(ai, ceo, "task_create", {**TASK, "done": True})
    with pytest.raises(actions.ActionError, match="unknown_type"):
        await actions.propose(ai, ceo, "bank_transfer", {"amount": 5})
    assert (await people[0].post("/api/assistant/actions/nothing/approve")).status_code == 404


class Price(BaseModel):
    price: float


@pytest.fixture
def ceo_type(monkeypatch, ai):
    async def card(env, p):
        return actions.Card("ფასი", "Price", [])

    async def current(env, p):
        return await env.kv.get("test:price", "json")

    async def run(env, p, user):
        await env.kv.put("test:price", {"price": p.price})
        return {"ok": True}

    monkeypatch.setitem(actions.TYPES, "price", actions.Type(Price, "ceo", card, run, current))


async def test_the_manager_cannot_approve_what_is_only_for_the_ceo(ai, people, ceo_type):
    a = await actions.propose(ai, await auth.active_user(ai, "manager"), "price", {"price": 5})
    assert (await people[1].post(f"/api/assistant/actions/{a['id']}/approve")).status_code == 403
    assert (await people[1].get("/api/assistant/actions")).json() == {"actions": []}
    assert (await people[0].post(f"/api/assistant/actions/{a['id']}/approve")).json()["action"]["status"] == "done"


async def test_data_changed_meanwhile_is_not_overwritten(ai, people, ceo_type):
    await ai.kv.put("test:price", {"price": 1})
    a = await actions.propose(ai, await auth.active_user(ai, "ceo"), "price", {"price": 5})
    await ai.kv.put("test:price", {"price": 2})
    r = (await people[0].post(f"/api/assistant/actions/{a['id']}/approve")).json()["action"]
    assert (r["status"], r["reason"]) == ("failed", "changed")
    assert await ai.kv.get("test:price", "json") == {"price": 2}


async def test_an_action_stopped_in_the_middle_is_shown_as_failed(ai, people, card):
    async with ai.db.sessions() as s, s.begin():
        await s.execute(update(Action).values(status="approved", decided_at=now() - timedelta(hours=1)))
    await actions.expire(ai)
    async with ai.db.sessions() as s:
        assert (await s.get(Action, card["id"])).status == "failed"
