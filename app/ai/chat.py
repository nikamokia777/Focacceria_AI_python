"""One question from the panel: the limits, the graph, the events for the panel, and what is kept.

The server's log gets IDs, times and costs only, never the question or the answer.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator

from sqlalchemy import select, update

from app.ai import actions, files, nav, uploads, usage
from app.ai.db import Message, Thread, new_id, now, utc
from app.ai.graph import fresh
from app.core.clock import shifted_now, today, tz_offset
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
MAX_QUESTION = 2000
MANY, MINUTES = 20, 5
WHOLE_SECONDS = 90


class Refused(Exception):
    """code: empty · too_long · limit · busy · upload"""


async def count(env: Env, user_id: int, what: str = "limit") -> None:
    """20 questions in 5 minutes for each person. Counted under the key's lock, so many at the same moment can't pass together."""
    allowed = []

    def change(times):
        at = time.time()
        times = [t for t in times or [] if t > at - MINUTES * 60]
        if len(times) < MANY:
            allowed.append(1)
            times.append(at)
        return times

    await env.kv.update(f"ai:{what}:{user_id}", change, ttl=MINUTES * 60)
    if not allowed:
        raise Refused("limit")


async def _own(env: Env, thread_id, user_id: int) -> Thread | None:
    if not isinstance(thread_id, str) or len(thread_id) != 32:
        return None
    async with env.db.sessions() as s:
        t = await s.get(Thread, thread_id)
    return t if t and t.user_id == user_id else None


async def prepare(env: Env, user, body: dict) -> dict:
    """Checks a question before the answer starts. → what ask() needs; raises Refused."""
    question = str(body.get("question") or "").strip()
    att = body.get("upload") if isinstance(body.get("upload"), dict) else None
    u = None
    if att:  # what the person checked and corrected is what counts
        u = await uploads.fix(env, user, att.get("id"), {k: v for k, v in att.items() if k != "id"})
        if not u:
            raise Refused("upload")
        question = question or uploads.default_question(u.reading, "en" if body.get("lang") == "en" else "ka")
    if not question:
        raise Refused("empty")
    if len(question) > MAX_QUESTION:
        raise Refused("too_long")
    thread = await _own(env, body.get("thread_id"), user.id)
    tid = thread.id if thread else new_id()
    mine = []

    def take(cur):
        if cur:
            return None  # an answer in this chat is still being written
        mine.append(1)
        return "1"

    await env.kv.update(f"ai:busy:{tid}", take, kind="text", ttl=WHOLE_SECONDS + 10)
    if not mine:
        raise Refused("busy")
    try:
        await count(env, user.id)
    except Refused:
        await env.kv.delete(f"ai:busy:{tid}")
        raise
    lang = nav.language(question, "en" if body.get("lang") == "en" else "ka")
    return {"thread_id": tid, "question": question, "lang": lang, "tab": str(body.get("page") or "")[:40] + " " + str(body.get("tab") or "")[:40], "upload": u}


async def ask(env: Env, user, q: dict) -> AsyncIterator[tuple[str, dict]]:
    """The events of one answer: thread, status, text, replace, sources, action, file, navigate, note, then done or error."""
    tid, started = q["thread_id"], time.monotonic()
    u = q.get("upload")
    attached = {"attached": await uploads.for_question(env, u), "attached_about": uploads.about(u), "attached_agent": uploads.agent_for(u)} if u else {}
    state = fresh(question=q["question"], lang=q["lang"], role=user.role, user_id=user.id, tab=q["tab"].strip(), today=today(env), **attached)
    config = {"configurable": {"thread_id": tid}, "recursion_limit": 12}
    try:
        yield "thread", {"id": tid}
        yield "status", {"text_ka": "ვფიქრობ…", "text_en": "Thinking…"}
        last: dict = {}
        async with asyncio.timeout(WHOLE_SECONDS):
            # durability "exit": the memory is written once, at the end
            async for part in env.ai.graph.astream(state, config, stream_mode=["custom", "values"], version="v2", durability="exit"):
                if part["type"] == "custom":
                    yield part["data"]["event"], part["data"]["data"]
                else:
                    last = part["data"]
        mid = await _keep(env, user, q, last["answer"])
        await usage.record(env, "question", user_id=user.id, cache_hit=last["cached"], ms=int((time.monotonic() - started) * 1000))
        if user.role == "ceo" and await usage.near_limit(env):
            yield "note", {"code": "near_limit"}
        yield "done", {"message_id": mid}
    except Exception as e:  # noqa: BLE001 — the panel must hear about it; the text of the question stays out of the log
        log.error("chat %s failed after %d ms: %s", tid, (time.monotonic() - started) * 1000, type(e).__name__, exc_info=not isinstance(e, TimeoutError))
        yield "error", {"code": "other"}
    finally:
        env.run_later(env.kv.delete(f"ai:busy:{tid}"))  # also when the person pressed Stop and this work is being cancelled


async def _keep(env: Env, user, q: dict, answer: dict) -> str:
    mid, made = new_id(), answer.get("files") or []
    async with env.db.sessions() as s, s.begin():
        if not await s.get(Thread, q["thread_id"]):
            s.add(Thread(id=q["thread_id"], user_id=user.id, title=q["question"][:200], updated_at=now()))
            await s.flush()
        else:
            await s.execute(update(Thread).where(Thread.id == q["thread_id"]).values(updated_at=now()))
        at = now()
        u = q.get("upload")
        s.add(Message(thread_id=q["thread_id"], role="user", text=q["question"], extra={"upload": uploads.summary(u)} if u else {}, created_at=at))
        s.add(Message(id=mid, thread_id=q["thread_id"], role="assistant", text=answer["text"], created_at=at.replace(microsecond=min(at.microsecond + 1, 999_999)),
                      extra={"places": answer["places"], "sources": answer["sources"], **({"actions": answer["actions"]} if answer.get("actions") else {}), **({"files": made} if made else {})}))
        if made:
            await files.keep(s, [f["id"] for f in made], user.id, q["thread_id"])
        if u:
            await uploads.keep(s, u.id, user.id, q["thread_id"])
    return mid


# ── earlier chats ────────────────────────────────────────────────────────────
def when(env: Env, at) -> str:
    from datetime import timedelta

    local, day = utc(at) + timedelta(hours=tz_offset(env)), shifted_now(env)
    return local.strftime("%H:%M" if local.date() == day.date() else "%d.%m, %H:%M")


async def threads(env: Env, user) -> list[dict]:
    async with env.db.sessions() as s:
        rows = (await s.execute(select(Thread).where(Thread.user_id == user.id).order_by(Thread.updated_at.desc()).limit(50))).scalars().all()
    return [{"id": t.id, "title": t.title, "when": when(env, t.updated_at)} for t in rows]


async def messages(env: Env, user, thread_id: str) -> list[dict] | None:
    if not await _own(env, thread_id, user.id):
        return None
    async with env.db.sessions() as s:
        # a question and its answer are saved at one moment: the question comes first
        rows = (await s.execute(select(Message).where(Message.thread_id == thread_id).order_by(Message.created_at, Message.role.desc()))).scalars().all()
    cards = {c["id"]: c for c in await actions.by_ids(env, user, [i for m in rows for i in (m.extra or {}).get("actions", [])])}
    out = []
    for m in rows:
        more = dict(m.extra or {})
        if "actions" in more:  # the cards as they are now: approved ones show who approved
            more["actions"] = [cards[i] for i in more["actions"] if i in cards]
        out.append({"role": m.role, "text": m.text, **({"upload": more["upload"]} if "upload" in more else {})} if m.role == "user" else {"role": m.role, "text": m.text, "id": m.id, "rated": m.rating, **more})
    return out


async def remove(env: Env, user, thread_id: str) -> bool:
    if not await _own(env, thread_id, user.id):
        return False
    await env.ai.forget([thread_id])
    return True


async def rate(env: Env, user, message_id, value, comment) -> bool:
    if value not in (1, -1) or not isinstance(message_id, str):
        return False
    mine = select(Thread.id).where(Thread.user_id == user.id)
    async with env.db.sessions() as s, s.begin():
        done = await s.execute(update(Message).where(Message.id == message_id, Message.role == "assistant", Message.thread_id.in_(mine))
                               .values(rating=value, comment=str(comment or "")[:500]))
    return bool(done.rowcount)
