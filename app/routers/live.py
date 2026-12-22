"""Dashboard → „დღეს“ (live sales), payment types and write-offs, for a date range. Ranges with today refresh every minute."""

from fastapi import Depends, Query

from app.core.dash import dash_router, date_range
from app.core.deps import require_login
from app.core.env import Env
from app.core.web import err, ok
from app.services.syrve_reports import WRITEOFF_KINDS, cached, local_date, syrve_live, syrve_pay_type, syrve_writeoffs

router = dash_router("live")


def _ttl(env: Env, to: str) -> int:
    return 60 if to >= local_date(env) else 3600


@router.get("/syrve/live")
async def live(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None, fresh: str | None = None):
    f, t = date_range(env, frm, to)
    return ok(await cached(env, f"live4:{f}:{t}", _ttl(env, t), fresh == "1", lambda: syrve_live(env, f, t)))


@router.get("/syrve/writeoff")
async def writeoff(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None,
                   kind: str = "", fresh: str | None = None):
    f, t = date_range(env, frm, to)
    if not any(k["kind"] == kind for k in WRITEOFF_KINDS):
        return err("kind required")
    return ok(await cached(env, f"wo:{f}:{t}:{kind}", _ttl(env, t), fresh == "1", lambda: syrve_writeoffs(env, f, t, kind)))


@router.get("/syrve/paytype")
async def pay_type(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None,
                   name: str = "", fresh: str | None = None):
    f, t = date_range(env, frm, to)
    name = name[:100]
    if not name:
        return err("name required")
    return ok(await cached(env, f"pay:{f}:{t}:{name}", _ttl(env, t), fresh == "1", lambda: syrve_pay_type(env, f, t, name)))
