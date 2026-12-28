"""The assistant with made-up models: a script says what they answer, so no key and no internet are needed."""

import asyncio
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.ai.db import AiBase
from app.ai.runtime import Assistant
from app.core.env import make_env
from app.main import create_app
from app.services import auth

PG = make_url(os.environ["TEST_PG_URL"]) if os.environ.get("TEST_PG_URL") else None
CEO_PASSWORD, MANAGER_PASSWORD = "ceo-password-1", "manager-password-1"
USED = {"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100, "input_token_details": {"cache_read": 400}}


class Script:
    """What the models answer, in order: a dict (the filled-in form), a text, or an error to raise. `calls` keeps every request."""

    def __init__(self):
        self.answers: list = []
        self.calls: list[dict] = []
        self.bound: list[dict] = []

    def make(self, env, model, effort, max_tokens):
        return FakeChat(self, model)

    def next(self, model, messages):
        self.calls.append({"model": model, "messages": messages})
        assert self.answers, "the test didn't expect one more call of a model"
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


class FakeChat:
    def __init__(self, script, model):
        self.script, self.model = script, model

    def with_structured_output(self, schema, method, include_raw):
        assert method == "json_schema" and include_raw
        chat = self

        class Runner:
            async def ainvoke(self, messages):
                a = chat.script.next(chat.model, messages)
                if isinstance(a, AIMessage):
                    return {"raw": a, "parsed": None}
                return {"raw": AIMessage("{}", usage_metadata=USED), "parsed": schema(**a) if a is not None else None}

        return Runner()

    def bind_tools(self, tools, tool_choice=None):
        self.script.bound.append({"model": self.model, "tools": [t["function"]["name"] for t in tools], "choice": tool_choice})
        return self

    async def ainvoke(self, messages):
        return AIMessage(self.script.next(self.model, messages), usage_metadata=USED)

    async def astream(self, messages):
        a = self.script.next(self.model, messages)
        if isinstance(a, list):  # tools it asks for: [(name, arguments)]
            chunks = [{"name": n, "args": json.dumps(x, ensure_ascii=False), "id": f"call{i}", "index": i, "type": "tool_call_chunk"} for i, (n, x) in enumerate(a)]
            yield AIMessageChunk("", tool_call_chunks=chunks, usage_metadata=USED)
            return
        words = a.split(" ")
        for i, w in enumerate(words):
            last = i == len(words) - 1
            yield AIMessageChunk(w + "" * last + " " * (not last), usage_metadata=USED if last else None)


def route(nav_id=None, **over) -> dict:
    return {"standalone_question": "", "language": "ka", "intent": "navigate", "agents": [], "parts": [], "nav_id": nav_id, "nav_alt": None, "navigate_now": True, "clarify": None, **over}


@pytest.fixture
def script():
    return Script()


def fake_google(request: httpx.Request) -> httpx.Response:
    """Vectors made from the words: texts with the same words are near each other."""
    assert request.url.host == "generativelanguage.googleapis.com", f"a test tried to reach the internet: {request.url}"
    out = []
    for r in json.loads(request.content)["requests"]:
        v = [0.0] * 1536
        for w in re.findall(r"\w+", r["content"]["parts"][0]["text"].lower())[2:]:
            v[int(hashlib.md5(w[:5].encode()).hexdigest(), 16) % 1536] += 1.0
        size = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append({"values": [x / size for x in v]})
    return httpx.Response(200, json={"embeddings": out})


@pytest.fixture(scope="session")
def pg_template():
    """A PostgreSQL database with all migrations, copied for every test. Needs TEST_PG_URL: a server where databases may be made, e.g.
    docker run --rm -d -p 127.0.0.1:5436:5432 -e POSTGRES_PASSWORD=test --shm-size 1g pgvector/pgvector:1.0.0-pg18-trixie
    TEST_PG_URL=postgresql+asyncpg://postgres:test@127.0.0.1:5436/postgres"""
    if not PG:
        pytest.skip("TEST_PG_URL is not set")
    name = "foca_test_" + uuid4().hex[:8]
    asyncio.run(_sql(f"CREATE DATABASE {name}"))
    url = str(PG.set(database=name).render_as_string(hide_password=False))
    done = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=Path(__file__).parents[2], env={**os.environ, "DATABASE_URL": url}, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-2000:]
    yield name
    asyncio.run(_sql(f"DROP DATABASE {name} WITH (FORCE)"))


async def _sql(statement: str) -> None:
    engine = create_async_engine(PG, isolation_level="AUTOCOMMIT")
    async with engine.connect() as c:
        await c.execute(text(statement))
    await engine.dispose()


@pytest.fixture
async def pg_url(pg_template):
    name = pg_template + "_" + uuid4().hex[:8]
    await _sql(f"CREATE DATABASE {name} TEMPLATE {pg_template}")
    yield PG.set(database=name).render_as_string(hide_password=False)
    await _sql(f"DROP DATABASE {name} WITH (FORCE)")


KEYS = {"AI_ENABLED": True, "ANTHROPIC_API_KEY": "test", "GEMINI_API_KEY": "test"}


@pytest.fixture
async def pg(pg_url, tmp_path, script):
    """An app with the assistant switched on, on PostgreSQL."""
    from conftest import make_settings

    settings = make_settings(tmp_path, DATABASE_URL=pg_url, **KEYS)
    env = make_env(settings, http=httpx.AsyncClient(transport=httpx.MockTransport(fake_google)))
    env.ai = Assistant(env, script.make, pause=0)
    yield env
    await asyncio.gather(*env.background)
    await env.http.aclose()
    await env.db.close()


@pytest.fixture
async def small(make_env_with, script):
    """The same on SQLite: quick, but without the search in texts."""
    env = await make_env_with(**KEYS)
    async with env.db.engine.begin() as c:
        await c.run_sync(AiBase.metadata.create_all)
    env.ai = Assistant(env, script.make, pause=0)
    return env


@pytest.fixture(params=["small", "pg"])
def ai(request):
    """On both databases: every test that uses it runs twice."""
    return request.getfixturevalue(request.param)


async def _login(env, app, role, password):
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://focacceria.test", headers={"origin": "https://focacceria.test"})
    r = await c.post("/api/login", json={"role": role, "password": password})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
async def people(ai):
    """(the CEO's browser, the manager's browser)"""
    app = create_app(ai.settings, env=ai)
    await auth.set_password(ai, CEO_PASSWORD)
    ceo = await _login(ai, app, "ceo", CEO_PASSWORD)
    r = await ceo.post("/api/users", json={"name": "მენეჯერი", "password": "first-password-1"})
    assert r.status_code == 200, r.text
    manager = await _login(ai, app, "manager", "first-password-1")
    r = await manager.post("/api/password", json={"current": "first-password-1", "new": MANAGER_PASSWORD})
    assert r.status_code == 200, r.text
    yield ceo, manager
    await ceo.aclose()
    await manager.aclose()


def events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        out.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


async def ask(client, question, **body) -> dict:
    """Asks like the panel does. → {events, text, ids, now, thread, message, error}"""
    r = await client.post("/api/assistant/chat", json={"question": question, "lang": "ka", "page": "main", "tab": "", **body})
    assert r.status_code == 200, r.text
    ev = events(r.text)
    text = ""
    for name, d in ev:
        text = d["text"] if name == "replace" else text + d["text"] if name == "text" else text
    last = dict(ev)
    return {"events": [n for n, _ in ev], "all": ev, "actions": [d for n, d in ev if n == "action"], "sources": last.get("sources", {}).get("items", []), "text": text, "ids": last.get("navigate", {}).get("ids", []), "now": last.get("navigate", {}).get("now"),
            "thread": last["thread"]["id"], "message": last.get("done", {}).get("message_id"), "error": last.get("error", {}).get("code")}
