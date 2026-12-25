"""Things the assistant prepares and a person decides.

A model can only propose a type from TYPES with checked fields. It is written down as "pending"; the panel shows a card with the old and
the new values. Only the Approve button on that card, pressed by a person with the right role, runs it: then plain Python calls the
same service function the page uses. No model runs in between. The first decision counts. After 48 hours a card runs out.
Nothing here can send money, and nothing may be added that does.

Each specialist's types come with that specialist. Phase 1 has one, `task_create`.
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.ai.access import may_decide
from app.ai.cache import digest
from app.ai.db import Action, Audit, now, utc
from app.core.clock import today, tz_offset
from app.core.db import User
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
HOURS = 48


class ActionError(Exception):
    """code: not_found · forbidden · decided (somebody was first) · expired · unknown_type"""

    def __init__(self, code: str, action: dict | None = None):
        super().__init__(code)
        self.action = action


@dataclass
class Card:
    summary_ka: str
    summary_en: str
    rows: list[dict]  # {label_ka, label_en, before?, after}


@dataclass
class Type:
    fields: type[BaseModel]
    role: str  # the lowest role that may approve
    card: Callable[[Env, Any], Awaitable[Card]]
    run: Callable[[Env, Any, User], Awaitable[dict]]
    current: Callable[[Env, Any], Awaitable[dict | None]] | None = None  # the data it changes, to notice when somebody changed it meanwhile


# ── task_create ──────────────────────────────────────────────────────────────
class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    assignee: str = Field("", max_length=80)
    due: date | None = None


async def _task_card(env: Env, p: TaskCreate) -> Card:
    rows = [{"label_ka": "დავალება", "label_en": "Task", "after": p.title}]
    if p.assignee:
        rows.append({"label_ka": "პასუხისმგებელი", "label_en": "Assignee", "after": p.assignee})
    if p.due:
        rows.append({"label_ka": "ვადა", "label_en": "Due", "after": p.due.strftime("%d.%m.%Y")})
    return Card("ახალი დავალება", "New task", rows)


async def _task_run(env: Env, p: TaskCreate, user: User) -> dict:
    from app.services.stock import add_task

    return {"task": await add_task(env, p.title, user.name, p.assignee, p.due.isoformat() if p.due else "")}


TYPES: dict[str, Type] = {"task_create": Type(TaskCreate, "manager", _task_card, _task_run)}


# ── the life of an action ────────────────────────────────────────────────────
def _note(s, action_id: str, event: str, user_id: int | None = None, **detail) -> None:
    s.add(Audit(action_id=action_id, event=event, user_id=user_id, detail=detail))


async def public(env: Env, a: Action) -> dict:
    def local(at, how="%d.%m, %H:%M"):
        return (utc(at) + timedelta(hours=tz_offset(env))).strftime(how)

    decided = ""
    if a.decided_at:
        async with env.db.sessions() as s:
            who = await s.get(User, a.decided_by) if a.decided_by else None
        decided = ", ".join(filter(None, [who.name if who else "", local(a.decided_at)]))
    return {"id": a.id, "type": a.type, "status": a.status, "summary_ka": a.summary_ka, "summary_en": a.summary_en, "rows": a.rows, "expires": local(a.expires_at),
            "decided": decided, "reason": (a.result or {}).get("reason", "")}


async def propose(env: Env, user: User, kind: str, payload: dict) -> dict:
    """Writes down a proposal. The same proposal by the same person on the same day is one card, not two."""
    t = TYPES.get(kind)
    if not t:
        raise ActionError("unknown_type")
    p = t.fields.model_validate(payload)
    clean = p.model_dump(mode="json")
    card, before = await t.card(env, p), await t.current(env, p) if t.current else None
    idem = digest("action", kind, clean, user.id, today(env))
    a = Action(type=kind, payload=clean, summary_ka=card.summary_ka, summary_en=card.summary_en, rows=card.rows, before=before, required_role=t.role,
               status="pending", created_by=user.id, created_at=now(), expires_at=now() + timedelta(hours=HOURS), idempotency_key=idem)
    try:
        async with env.db.sessions() as s, s.begin():
            s.add(a)
            await s.flush()
            _note(s, a.id, "proposed", user.id, type=kind, payload=clean, before=before)
    except IntegrityError:
        async with env.db.sessions() as s:
            a = (await s.execute(select(Action).where(Action.idempotency_key == idem))).scalar_one()
    return await public(env, a)


async def pending(env: Env, user: User) -> list[dict]:
    async with env.db.sessions() as s:
        rows = (await s.execute(select(Action).where(Action.status == "pending", Action.expires_at > now()).order_by(Action.created_at))).scalars().all()
    return [await public(env, a) for a in rows if may_decide(user.role, a.required_role)]


async def _move(env: Env, aid: str, frm: str, to: str, event: str, user_id: int | None = None, detail: dict | None = None, **values) -> bool:
    """One step, only when the action is still in `frm`. The database lets exactly one of two simultaneous tries through."""
    async with env.db.sessions() as s, s.begin():
        done = await s.execute(update(Action).where(Action.id == aid, Action.status == frm).values(status=to, **values))
        if done.rowcount:
            _note(s, aid, event, user_id, **(detail or {}))
    return bool(done.rowcount)


async def _load(env: Env, aid: str) -> Action | None:
    async with env.db.sessions() as s:
        return await s.get(Action, aid)


async def decide(env: Env, user: User, aid: str, yes: bool) -> dict:
    """A person pressed Approve or Reject. → the action as it is now; raises ActionError."""
    a = await _load(env, aid)
    if not a:
        raise ActionError("not_found")
    if not may_decide(user.role, a.required_role):
        raise ActionError("forbidden")
    if a.status == "pending" and utc(a.expires_at) <= now():
        await _move(env, aid, "pending", "expired", "expired")
        raise ActionError("expired", await public(env, await _load(env, aid)))
    first = await _move(env, aid, "pending", "approved" if yes else "rejected", "approved" if yes else "rejected", user.id, decided_by=user.id, decided_at=now())
    if not first:
        raise ActionError("decided", await public(env, await _load(env, aid)))
    if yes:
        await _run(env, user, a)
    return await public(env, await _load(env, aid))


async def _run(env: Env, user: User, a: Action) -> None:
    t = TYPES[a.type]
    p = t.fields.model_validate(a.payload)
    try:
        current = await t.current(env, p) if t.current else None
        if current != a.before:
            await _move(env, a.id, "approved", "failed", "changed", user.id, {"before": a.before, "now": current}, result={"reason": "changed", "now": current})
            return
        result = await t.run(env, p, user)
    except Exception as e:  # noqa: BLE001 — the person must see that it didn't work
        log.exception("action %s (%s) failed", a.id, a.type)
        await _move(env, a.id, "approved", "failed", "failed", user.id, {"error": type(e).__name__}, result={"reason": "error"})
        return
    await _move(env, a.id, "approved", "done", "done", user.id, result, result=result)


async def expire(env: Env) -> None:
    async with env.db.sessions() as s:
        ids = list((await s.execute(select(Action.id).where(Action.status == "pending", Action.expires_at <= now()))).scalars())
        # approved, but the app was stopped in the middle: nobody knows if it was done, so a person has to look
        stuck = list((await s.execute(select(Action.id).where(Action.status == "approved", Action.decided_at < now() - timedelta(minutes=10)))).scalars())
    for i in ids:
        await _move(env, i, "pending", "expired", "expired")
    for i in stuck:
        await _move(env, i, "approved", "failed", "failed", detail={"error": "stopped in the middle"}, result={"reason": "unknown"})
