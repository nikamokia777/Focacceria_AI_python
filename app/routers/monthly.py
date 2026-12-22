"""Dashboard → monthly results (Syrve, cached for 15 minutes)."""

from fastapi import Depends

from app.core.dash import dash_router
from app.core.deps import require_login
from app.core.env import Env
from app.core.web import ok
from app.services.syrve_reports import cached, syrve_monthly

router = dash_router("monthly")


@router.get("/syrve/monthly")
async def monthly(env: Env = Depends(require_login), fresh: str | None = None):
    return ok(await cached(env, "monthly4", 900, fresh == "1", lambda: syrve_monthly(env)))
