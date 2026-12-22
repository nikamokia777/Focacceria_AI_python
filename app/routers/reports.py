"""PriceCheck „რეპორტი“ (stock used in a period) and „ნახევარფაბრიკატები“ (semi-finished goods with recipes)."""

from fastapi import APIRouter, Depends, Query

from app.core.deps import require_login
from app.core.env import Env
from app.core.web import err, ok
from app.services.expenses import is_day
from app.services.semi import build_semi
from app.services.syrve_reports import cached, local_date
from app.services.usage import fetch_detail_data, fetch_usage, usage_item

router = APIRouter(prefix="/api", tags=["reports"])


def _period(env: Env, frm: str | None, to: str | None) -> tuple[str, str, int] | None:
    t = local_date(env)
    f = frm if is_day(frm) else t[:8] + "01"
    e = min(to if is_day(to) else t, t)
    if f > e:
        return None
    return f, e, 60 if e >= t else 3600


@router.get("/report/usage")
async def usage(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None, fresh: str | None = None):
    p = _period(env, frm, to)
    if not p:
        return err("bad range")
    f, t, ttl = p
    return ok(await cached(env, f"usage2:{f}:{t}", ttl, fresh == "1", lambda: fetch_usage(env, f, t)))


@router.get("/report/usage/item")
async def usage_one(env: Env = Depends(require_login), id: str = "", frm: str | None = Query(None, alias="from"),  # noqa: A002
                    to: str | None = None, fresh: str | None = None):
    pid = id.lower()[:100]
    if not pid:
        return err("id required")
    p = _period(env, frm, to)
    if not p:
        return err("bad range")
    f, t, ttl = p
    data = await cached(env, f"usagedet2:{f}:{t}", ttl, fresh == "1", lambda: fetch_detail_data(env, f, t))
    return ok(await usage_item(env, pid, data, f, t))


@router.get("/semi")
async def semi(env: Env = Depends(require_login), fresh: str | None = None):
    return ok(await build_semi(env, fresh == "1"))
