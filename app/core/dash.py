"""Shared setup for the Dashboard's routers (everything under /api/dash).

Like the old Worker: every route needs the login, and an error from an outside service (Syrve, rs.ge, a bank,
Gmail) answers 502 {"error": message} instead of crashing.
"""

import logging
import re

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException

from app.core.clock import today
from app.core.deps import require_login
from app.core.env import Env
from app.core.web import ApiError, err

log = logging.getLogger("focacceria.dash")


class DashRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def run(request: Request):
            try:
                return await handler(request)
            except (ApiError, HTTPException, RequestValidationError):
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("dash %s failed: %s", request.url.path, e)
                return err(str(e) or e.__class__.__name__, 502)

        return run


def dash_router(tag: str) -> APIRouter:
    return APIRouter(prefix="/api/dash", tags=[tag], route_class=DashRoute, dependencies=[Depends(require_login)])


def day_or_empty(v) -> str:
    return v if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else ""


def date_range(env: Env, frm: str | None, to: str | None) -> tuple[str, str]:
    """A date range (inclusive); today by default; `to` never later than today. Raises "bad range"."""
    t = today(env)
    f = day_or_empty(frm) or t
    e = min(day_or_empty(to) or f, t)
    if f > e:
        raise ApiError("bad range", 400)
    return f, e
