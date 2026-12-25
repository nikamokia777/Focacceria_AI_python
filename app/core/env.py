"""`Env` is what every service gets as its first argument, like `env` in the old Worker code:
the settings, the storage and one shared HTTP client for the outside services.
"""

from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import Settings
from app.core.db import Database
from app.core.kv import KV


@dataclass
class Env:
    settings: Settings
    db: Database
    kv: KV
    http: httpx.AsyncClient
    # where background work started from a request is kept until it ends (like ctx.waitUntil)
    background: set = field(default_factory=set)
    # the assistant's models, graph and memory (app/ai/runtime.py); None while it is switched off
    ai: Any = None

    @property
    def s(self) -> Settings:
        return self.settings

    def run_later(self, coro) -> None:
        """Start work that may finish after the answer has been sent (ctx.waitUntil in the Worker)."""
        import asyncio
        import logging

        async def guarded():
            try:
                await coro
            except Exception:  # noqa: BLE001 — it must never break the request that started it
                logging.getLogger("focacceria").exception("background task failed")

        task = asyncio.create_task(guarded())
        self.background.add(task)
        task.add_done_callback(self.background.discard)


def make_env(settings: Settings, db: Database | None = None, http: httpx.AsyncClient | None = None) -> Env:
    db = db or Database(settings.DATABASE_URL)
    return Env(
        settings=settings,
        db=db,
        kv=KV(db),
        # follow_redirects: the old code used fetch(), which follows redirects too
        http=http or httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=15.0), follow_redirects=True),
    )
