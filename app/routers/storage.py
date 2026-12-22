"""PriceCheck → „საწყობი“: Syrve stock, minimums, alarms, and MyStorage (stocktakes, History, Telegram purchases)."""

import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from app.core.deps import require_login
from app.core.env import Env
from app.core.web import err, ok, read_json
from app.services import mystorage, stock
from app.services.syrve_reports import local_date

router = APIRouter(prefix="/api/stock", tags=["storage"])


async def _stock_answer(env: Env, day: str, fresh: bool):
    data = await stock.build_stock(env, day=day, fresh=fresh)
    data["alarmProblem"] = await stock.check_stock_alarms(env, data) if data["live"] else ""
    return ok(data)


@router.get("")
async def stock_list(env: Env = Depends(require_login), date: str = "", fresh: str | None = None):
    return await _stock_answer(env, date, fresh == "1")


@router.post("")
async def stock_change(request: Request, env: Env = Depends(require_login), fresh: str | None = None):
    body = await read_json(request)
    if not isinstance(body, dict):
        return err("Expected { id, ... }")
    try:
        await stock.update_stock(env, body)
    except (stock.StockError, mystorage.MyError) as e:
        return err(str(e))
    return await _stock_answer(env, "", fresh == "1")  # edits are about today's stock


@router.get("/my")
async def my_overview(env: Env = Depends(require_login)):
    return ok(await mystorage.my_overview(env, await stock.my_ctx(env)))


@router.post("/my")
async def my_change(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    if not isinstance(body, dict):
        return err("Expected { action, ... }")
    ctx = await stock.my_ctx(env)
    try:
        if body.get("action") == "import":
            take = await mystorage.import_take(env, body, stock.syrve_at(env), ctx)
            return ok({**(await mystorage.my_overview(env, ctx)), "imported": take["id"]})
        await mystorage.take_action(env, body, lambda pid: stock.current_my(env, pid))
    except mystorage.MyError as e:
        return err(str(e))
    return ok(await mystorage.my_overview(env, ctx))


def _tg_range(env: Env, frm: str | None, to: str | None) -> tuple[str, str]:
    today = local_date(env)
    t = to if mystorage.is_day(to) else today
    f = frm if mystorage.is_day(frm) else mystorage.add_days(t, -29)
    t = min(t, today)
    return min(f, t), t


@router.get("/my/tg")
async def my_tg(request: Request, env: Env = Depends(require_login)):
    f, t = _tg_range(env, request.query_params.get("from"), request.query_params.get("to"))
    try:
        return ok(await mystorage.my_tg(env, f, t, await stock.my_ctx(env)))
    except mystorage.MyError as e:
        return err(str(e))


@router.post("/my/tg")
async def my_tg_change(request: Request, env: Env = Depends(require_login)):
    ctx = await stock.my_ctx(env)
    f, t = _tg_range(env, request.query_params.get("from"), request.query_params.get("to"))
    body = await read_json(request)
    if not isinstance(body, dict):
        return err("Expected { action, ... }")
    try:
        await mystorage.my_tg_action(env, body, ctx)
        return ok(await mystorage.my_tg(env, f, t, ctx))
    except mystorage.MyError as e:
        return err(str(e))


@router.get("/my/item")
async def my_item(request: Request, env: Env = Depends(require_login), id: str = ""):  # noqa: A002
    q = request.query_params
    t = q.get("to") if mystorage.is_day(q.get("to")) else local_date(env)
    f = q.get("from") if mystorage.is_day(q.get("from")) else mystorage.add_days(t, -30)
    try:
        return ok(await mystorage.my_item(env, id.lower(), f, t, await stock.my_ctx(env)))
    except mystorage.MyError as e:
        if str(e) == "not_found":
            return err("not_found", 404)
        raise


@router.get("/my/file")
async def my_file(env: Env = Depends(require_login), take: str = ""):
    f = await mystorage.take_file(env, take)
    if not f:
        return err("not_found", 404)
    ascii_name = re.sub(r'["\\]', "_", re.sub(r"[^\x20-\x7e]", "_", f["name"]))
    typ = ("application/vnd.ms-excel" if re.search(r"\.xls$", f["name"], re.I) else "text/csv" if re.search(r"\.csv$", f["name"], re.I)
           else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return Response(f["bytes"], headers={"content-type": typ, "cache-control": "no-store",
                                         "content-disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(f['name'], safe='')}"})
