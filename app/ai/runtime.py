"""Starts and stops the assistant with the app: the models, the graph, the memory of the chats and the daily tidying."""

import asyncio
import logging
import sys
from datetime import timedelta

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url

from app.ai import actions, cache, files, uploads
from app.ai.db import Message, Thread, now
from app.ai.graph import build
from app.ai.llm import Models, make_chat
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
KEEP_DAYS = 90


class Assistant:
    def __init__(self, env: Env, make=make_chat, pause: float = 1.0, saver=None, pool=None):
        self.env, self.pool, self.saver = env, pool, saver or InMemorySaver()
        self.models = Models(env, make, pause)
        self.graph = build(env, self.models, self.saver)
        self.tidying: asyncio.Task | None = None
        self.loading: asyncio.Task | None = None

    async def close(self) -> None:
        if self.tidying:
            self.tidying.cancel()
            await asyncio.gather(self.tidying, return_exceptions=True)
        if self.pool:
            await self.pool.close()

    async def forget(self, ids: list[str]) -> None:
        """Deletes chats: the messages and the graph's memory of them."""
        async with self.env.db.sessions() as s, s.begin():
            await files.forget(s, ids)
            await uploads.forget(s, ids)
            await s.execute(delete(Message).where(Message.thread_id.in_(ids)))
            await s.execute(delete(Thread).where(Thread.id.in_(ids)))
        for i in ids:
            await self.saver.adelete_thread(i)

    async def tidy(self) -> None:
        async with self.env.db.sessions() as s:
            old = list((await s.execute(select(Thread.id).where(Thread.updated_at < now() - timedelta(days=KEEP_DAYS)))).scalars())
        await self.forget(old)
        await cache.clean(self.env)
        await actions.expire(self.env)
        await files.tidy(self.env)
        await uploads.tidy(self.env)

    async def _daily(self) -> None:
        from app.ai.rag.ingest import ingest_all

        while True:
            for job in (self.tidy, lambda: ingest_all(self.env)) if self.env.db.is_postgres else (self.tidy,):
                try:
                    await job()
                except Exception:  # noqa: BLE001 — the chat works without it; tomorrow is another try
                    log.exception("the assistant's daily work failed")
            await asyncio.sleep(24 * 3600)


async def _saver(env: Env):
    """The chats' memory in PostgreSQL, with its own small pool (LangGraph uses psycopg, the app uses asyncpg)."""
    if not env.db.is_postgres:
        return None, None
    if sys.platform == "win32" and isinstance(asyncio.get_running_loop(), asyncio.ProactorEventLoop):
        log.warning("psycopg can't work with this Windows event loop: chats are remembered only until a restart (in Docker they are kept)")
        return None, None
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    url = make_url(env.db.url).set(drivername="postgresql").render_as_string(hide_password=False)
    pool = AsyncConnectionPool(url, min_size=1, max_size=4, open=False, kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    await pool.open()
    saver = AsyncPostgresSaver(pool)
    await saver.setup()  # makes or upgrades its own tables
    return saver, pool


def _load(env: Env) -> None:
    """The models' libraries take seconds to load: done at the start, so the first person who asks doesn't wait for it."""
    for m in (env.settings.AI_MODEL_FAST, env.settings.AI_MODEL_SMART):
        try:
            make_chat(env, m, "low", 100)
        except Exception as e:  # noqa: BLE001 — without a key: the chat says so itself
            log.warning("%s could not be prepared (%s)", m, type(e).__name__)


async def start_assistant(env: Env) -> None:
    saver, pool = await _saver(env)
    env.ai = Assistant(env, saver=saver, pool=pool)
    env.ai.loading = asyncio.create_task(asyncio.to_thread(_load, env))
    env.ai.tidying = asyncio.create_task(env.ai._daily())
