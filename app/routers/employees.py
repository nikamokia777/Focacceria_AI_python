"""Dashboard → „თანამშრომლები“: hours from Syrve and salaries seen in the bank."""

import re

from fastapi import Depends

from app.core.dash import dash_router
from app.core.deps import require_login
from app.core.env import Env
from app.core.web import err, ok
from app.services.salaries import build_salaries
from app.services.syrve_reports import cached, local_date, syrve_employees

router = dash_router("employees")


@router.get("/syrve/employees")
async def employees(env: Env = Depends(require_login), month: str | None = None, fresh: str | None = None):
    m = month or local_date(env)[:7]
    if not re.fullmatch(r"\d{4}-\d{2}", m):
        return err("bad month")
    return ok(await cached(env, "emp:" + m, 300, fresh == "1", lambda: syrve_employees(env, m)))


@router.get("/salaries")
async def salaries(env: Env = Depends(require_login)):
    return ok(await build_salaries(env))
