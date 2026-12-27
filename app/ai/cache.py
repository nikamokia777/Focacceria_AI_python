"""Finished answers, used again. A repeated question then costs nothing.

An answer is found by its key: role, language, the question's words, the talk before it, the version of the prompts and the app
guide, and the date. It is used only while the data it was made from (`depends`, kv keys) is unchanged and it has not run out.
A manager's key is never the CEO's key, so an answer can't cross from one to the other.
"""

import hashlib
import json
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.ai import nav
from app.ai.db import Answer, now, utc
from app.core.clock import today
from app.core.env import Env

HERE = Path(__file__).parent
KNOWLEDGE = HERE.parents[1] / "knowledge" / "app"
LAWS = KNOWLEDGE.parent / "law"
DAY = 24 * 3600


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


@lru_cache
def version() -> str:
    """Changes when a prompt, an agent, the list of places, a how-to text, a law or the assistant's code changes."""
    files = sorted([*HERE.rglob("*.md"), *HERE.rglob("*.yaml"), *HERE.rglob("*.py"), *KNOWLEDGE.glob("*.md"), *LAWS.glob("*.md")])
    return digest([(f.name, hashlib.sha256(f.read_bytes()).hexdigest()) for f in files])


def key(env: Env, *, role: str, lang: str, question: str, talk: list | None = None, kind: str = "answer") -> str:
    s = env.settings
    return digest(kind, role, lang, nav.normal(question), talk or [], version(), s.AI_MODEL_FAST, s.AI_MODEL_SMART, s.AI_MODEL_EMBED, today(env))


async def get(env: Env, k: str) -> dict | None:
    async with env.db.sessions() as s:
        row = await s.get(Answer, k)
    if not row or utc(row.expires_at) <= now() or await env.kv.stamp(row.depends) != row.stamp:
        return None
    return row.answer


async def put(env: Env, k: str, answer: dict, *, depends: list[str] = (), stamp: str = "", seconds: int = DAY) -> None:
    """stamp: kv.stamp(depends) taken BEFORE the data was read, so a change in between is noticed."""
    values = {"key": k, "answer": answer, "depends": list(depends), "stamp": stamp, "expires_at": now() + timedelta(seconds=seconds), "created_at": now()}
    stmt = (pg_insert if env.db.is_postgres else sqlite_insert)(Answer).values(**values)
    async with env.db.sessions() as s, s.begin():
        await s.execute(stmt.on_conflict_do_update(index_elements=[Answer.key], set_={c: stmt.excluded[c] for c in values if c != "key"}))


async def clean(env: Env) -> None:
    async with env.db.sessions() as s, s.begin():
        await s.execute(delete(Answer).where(Answer.expires_at <= now()))
