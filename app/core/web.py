"""Request / answer helpers shared by all routers. Answers look exactly like the old Worker's:
`{"error": "..."}` on failure, and never cached by the browser.
"""

import json
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from app.core.env import Env

NO_STORE = {"Cache-Control": "no-store"}


class ApiError(Exception):
    """Raise anywhere to answer {"error": message} with the given status."""

    def __init__(self, error: str, status: int = 400, extra: dict | None = None):
        super().__init__(error)
        self.error = error
        self.status = status
        self.extra = extra or {}


class JSResponse(JSONResponse):
    """JSON written like JavaScript writes it (Georgian letters as they are, no spaces)."""

    def render(self, content: Any) -> bytes:
        return json.dumps(content, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def ok(data: Any, status: int = 200, headers: dict | None = None) -> Response:
    return JSResponse(data, status_code=status, headers={**NO_STORE, **(headers or {})})


def err(message: str, status: int = 400, **extra) -> Response:
    return ok({"error": message, **extra}, status)


async def read_json(request: Request) -> Any:
    """The request body as JSON, or None when it isn't JSON (like the old readJson)."""
    try:
        return json.loads(await request.body() or b"null")
    except ValueError:
        return None


def get_env(request: Request) -> Env:
    return request.app.state.env


def client_ip(request: Request) -> str:
    """The visitor's address. Behind Cloudflare or a proxy the first X-Forwarded-For address is the real one."""
    for h in ("CF-Connecting-IP", "X-Real-IP"):
        if request.headers.get(h):
            return request.headers[h]
    fwd = request.headers.get("X-Forwarded-For", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def origin_of(request: Request, env: Env) -> str:
    """This app's public address: PUBLIC_URL when set, else the address the request came to."""
    return (env.settings.PUBLIC_URL or str(request.base_url)).rstrip("/")
