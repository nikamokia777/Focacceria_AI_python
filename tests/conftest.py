"""Shared test setup: a fresh app on a temporary SQLite database for every test, with no outside services.

Run (in the project folder):
  uv run pytest
"""

import httpx
import pytest

from app.core.config import Settings
from app.core.db import Database
from app.core.env import make_env
from app.main import create_app
from app.services import auth

PASSWORD = "test-password-123"


def make_settings(tmp_path, **over) -> Settings:
    base = dict(
        DATABASE_URL=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        RUN_JOBS=False,
        INSECURE_COOKIES=True,
        PUBLIC_URL="https://focacceria.test",
        TZ_OFFSET="4",
    )
    base.update(over)
    return Settings(_env_file=None, **base)


@pytest.fixture
async def env(tmp_path):
    settings = make_settings(tmp_path)
    db = Database(settings.DATABASE_URL)
    await db.create_tables()
    e = make_env(settings, db=db, http=httpx.AsyncClient(transport=httpx.MockTransport(_no_internet)))
    yield e
    await e.http.aclose()
    await db.close()


def _no_internet(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"a test tried to reach the internet: {request.url}")


@pytest.fixture
async def client(env):
    app = create_app(env.settings, env=env)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://focacceria.test") as c:
        yield c


@pytest.fixture
async def authed(client, env):
    """A client that is logged in."""
    await auth.set_password(env, PASSWORD)
    r = await client.post("/api/login", json={"password": PASSWORD})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
async def make_env_with(tmp_path):
    """make_env_with(handler=None, **settings) → an env with extra settings and, optionally, fake outside services."""
    made = []

    async def factory(handler=None, **over):
        settings = make_settings(tmp_path, **over)
        db = Database(settings.DATABASE_URL.replace("test.db", f"test{len(made)}.db"))
        await db.create_tables()
        e = make_env(settings, db=db, http=httpx.AsyncClient(transport=httpx.MockTransport(handler or _no_internet)))
        made.append(e)
        return e

    yield factory
    for e in made:
        await e.http.aclose()
        await e.db.close()
