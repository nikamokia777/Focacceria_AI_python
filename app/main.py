"""The Focacceria app: all API routers, the current web pages and the timers.

Run locally:  uv run uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import Settings, get_settings
from app.core.env import Env, make_env
from app.core.web import ApiError, err
from app.routers import ROUTERS

log = logging.getLogger("focacceria")
WEB_DIR = Path(__file__).resolve().parent.parent / "web"



def show_access_log() -> None:
    """Who changed what ("manager#2 POST /api/order") goes to the container's log. Only this logger: others could print addresses with keys."""
    access = logging.getLogger("focacceria.access")
    access.setLevel(logging.INFO)
    if not access.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        access.addHandler(handler)


def create_app(settings: Settings | None = None, env: Env | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.env = env or make_env(settings)
        show_access_log()
        scheduler = None
        if settings.RUN_JOBS:
            from app.jobs.scheduler import start_scheduler

            scheduler = start_scheduler(app.state.env)
        if settings.AI_ENABLED:
            from app.ai.runtime import start_assistant  # its libraries are only loaded when it is on

            await start_assistant(app.state.env)
        try:
            yield
        finally:
            if scheduler:
                scheduler.shutdown(wait=False)
            if app.state.env.ai:
                await app.state.env.ai.close()
            if env is None:
                await app.state.env.http.aclose()
                await app.state.env.db.close()

    app = FastAPI(title="Focacceria", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    if env is not None:
        app.state.env = env

    @app.exception_handler(ApiError)
    async def api_error(_: Request, e: ApiError):
        return err(e.error, e.status, **e.extra)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, e: StarletteHTTPException):
        return err({404: "Not found", 405: "Method not allowed"}.get(e.status_code, str(e.detail)), e.status_code)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_: Request, e: RequestValidationError):
        return err("Bad request", 400)

    @app.exception_handler(Exception)
    async def crash(request: Request, e: Exception):
        log.exception("unhandled error on %s", request.url.path)
        return err(str(e) or "Unknown server error", 500)

    for r in ROUTERS:
        app.include_router(r)

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"], include_in_schema=False)
    async def api_not_found(path: str):
        return err("Not found", 404)

    # Everything else: the current web pages from /web (like Cloudflare's static assets:
    # "/pricecheck" → pricecheck.html, "/dashboard/" → dashboard/index.html).
    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)  # HEAD: link checkers and uptime monitors
    async def static(path: str):
        base = WEB_DIR.resolve()
        p = path.strip("/")
        for cand in ((p, f"{p}.html", f"{p}/index.html") if p else ("index.html",)):
            f = (base / cand).resolve()
            if f.is_file() and f.is_relative_to(base):
                return FileResponse(f)
        f404 = base / "404.html"
        return FileResponse(f404, status_code=404) if f404.is_file() else err("Not found", 404)

    return app


app = create_app()
