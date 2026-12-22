"""Key-value storage on top of the database, shaped like Cloudflare KV (get / put / delete, expiry, metadata).

The one addition is `update()`: read, change and write one key while it is locked. On PostgreSQL the lock is a
transaction-level advisory lock, so it also holds across several app processes; on SQLite (tests) the
database itself allows only one writer at a time, and an in-process lock does the rest.
"""

import asyncio
import inspect
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Database, KvEntry

SKIP = object()  # return this from an update function to leave the value unchanged


def _now() -> datetime:
    return datetime.now(UTC)


def _encode(value: Any) -> bytes:
    if isinstance(value, bytes | bytearray | memoryview):
        return bytes(value)
    if isinstance(value, str):
        return value.encode("utf-8")
    return dumps(value).encode("utf-8")


def dumps(value: Any) -> str:
    """JSON the way JavaScript's JSON.stringify writes it (no spaces, Georgian letters kept as they are)."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _alive(row: KvEntry | None) -> bool:
    if row is None:
        return False
    exp = row.expires_at
    if exp is None:
        return True
    if exp.tzinfo is None:  # SQLite gives back times without a zone
        exp = exp.replace(tzinfo=UTC)
    return exp > _now()


def _decode(raw: bytes, kind: str) -> Any:
    if kind == "bytes":
        return raw
    s = raw.decode("utf-8")
    if kind == "json":
        try:
            return json.loads(s)
        except ValueError:
            return None
    return s


class KV:
    def __init__(self, db: Database):
        self.db = db
        self._locks: dict[str, asyncio.Lock] = {}

    # ── plain reads / writes ──────────────────────────────────────────────────
    async def get(self, key: str, kind: str = "text") -> Any:
        """kind: "text" (str), "json" (parsed; None when it isn't JSON) or "bytes"."""
        async with self.db.sessions() as s:
            row = await s.get(KvEntry, key)
            return _decode(row.value, kind) if _alive(row) else None

    async def get_with_meta(self, key: str, kind: str = "text") -> tuple[Any, dict | None]:
        async with self.db.sessions() as s:
            row = await s.get(KvEntry, key)
            if not _alive(row):
                return None, None
            return _decode(row.value, kind), row.meta

    async def put(self, key: str, value: Any, ttl: int | None = None, meta: dict | None = None) -> None:
        """value: str, bytes or anything JSON can hold. ttl: seconds until it disappears (None = never)."""
        async with self.db.sessions() as s, s.begin():
            await self._write(s, key, value, ttl, meta)

    async def delete(self, key: str) -> None:
        async with self.db.sessions() as s, s.begin():
            await s.execute(delete(KvEntry).where(KvEntry.key == key))

    async def get_many(self, keys: list[str], kind: str = "json") -> dict[str, Any]:
        if not keys:
            return {}
        async with self.db.sessions() as s:
            rows = (await s.execute(select(KvEntry).where(KvEntry.key.in_(keys)))).scalars().all()
            return {r.key: _decode(r.value, kind) for r in rows if _alive(r)}

    async def delete_expired(self) -> int:
        async with self.db.sessions() as s, s.begin():
            res = await s.execute(delete(KvEntry).where(KvEntry.expires_at.is_not(None), KvEntry.expires_at < _now()))
            return res.rowcount or 0

    # ── read → change → write, locked ─────────────────────────────────────────
    async def update(
        self,
        key: str,
        fn: Callable[[Any], Any] | Callable[[Any], Awaitable[Any]],
        kind: str = "json",
        ttl: int | None = None,
    ) -> Any:
        """Calls fn(current value) and saves what it returns (unless it returns SKIP or None).

        Returns the saved value (or the unchanged one). fn may change the value in place and return it.
        Nobody else can change this key until fn is done, so keep fn quick (no calls to outside services).
        """
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock, self.db.sessions() as s, s.begin():
            if self.db.is_postgres:
                await s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": key})
            row = await s.get(KvEntry, key, populate_existing=True)
            current = _decode(row.value, kind) if _alive(row) else None
            new = fn(current)
            if inspect.isawaitable(new):
                new = await new
            if new is SKIP or new is None:
                return current
            await self._write(s, key, new, ttl, row.meta if row is not None and _alive(row) else None)
            return new

    async def _write(self, s: AsyncSession, key: str, value: Any, ttl: int | None, meta: dict | None) -> None:
        values = {
            "key": key,
            "value": _encode(value),
            "meta": meta,
            "expires_at": _now() + timedelta(seconds=ttl) if ttl else None,
        }
        ins = pg_insert(KvEntry) if self.db.is_postgres else sqlite_insert(KvEntry)
        stmt = ins.values(**values).on_conflict_do_update(
            index_elements=[KvEntry.key],
            set_={k: v for k, v in values.items() if k != "key"},
        )
        await s.execute(stmt)
