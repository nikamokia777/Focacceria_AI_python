"""Dashboard → „ვალები“: rs.ge waybills against bank transfers, the CEO's decisions, bank settings and „ხარჯები“."""

import json

from fastapi import Depends, Query, Request

from app.core.deps import require_login
from app.core.dash import dash_router
from app.core.env import Env
from app.core.kv import dumps
from app.core.web import err, ok, read_json
from app.services import bank, debts, expenses, waybills

router = dash_router("debts")
DEBTS_RESULT_KEY = "dash:cache:debts-result8"  # the last Debts answer, kept until the data version changes


@router.get("/syrve/debts")
async def debts_list(env: Env = Depends(require_login), fresh: str | None = None):
    # rs.ge waybills: a little of what is missing per request (the page asks again); Refresh re-reads the current month
    wb = await waybills.sync_waybills(env, budget=24, current=fresh == "1")
    version = await bank.load_version(env)
    saved = await env.kv.get(DEBTS_RESULT_KEY)
    if saved and saved.startswith(version + "\n"):
        result = json.loads(saved[len(version) + 1:])
    else:
        await debts.drop_old_debts_data(env)
        result = await debts.build_debts(env)
        await env.kv.put(DEBTS_RESULT_KEY, version + "\n" + dumps(result))
    # the sync states change on every sync, even when the debts don't: always send the current ones
    state = await bank.load_bank_state(env)
    result["bank"].update({"lastSyncAt": state["lastSyncAt"], "errors": state["errors"], "notes": state["notes"], "cursors": state["cursors"]})
    result["waybills"] = wb
    return ok(result)


@router.post("/debts/decide")
async def decide(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    r = await debts.save_decision(env, body if isinstance(body, dict) else {})
    return ok(r, 400 if r.get("error") else 200)


@router.get("/debts/waybill")
async def waybill(env: Env = Depends(require_login), n: str | None = None, a: str | None = None):
    r = await waybills.waybill_goods(env, n, a)
    return ok(r) if r else err("waybill_not_found", 404)


@router.get("/bank/settings")
async def bank_settings(env: Env = Depends(require_login)):
    return ok({"settings": await bank.load_bank_settings(env), "configured": bank.bank_configured(env)})


@router.put("/bank/settings")
async def save_bank_settings(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    return ok({"settings": await bank.save_bank_settings(env, body if isinstance(body, dict) else {})})


@router.post("/bank/sync")
async def bank_sync(env: Env = Depends(require_login)):
    return ok(await bank.sync_step(env))


@router.get("/expenses")
async def expenses_list(env: Env = Depends(require_login), frm: str | None = Query(None, alias="from"), to: str | None = None, fresh: str | None = None):
    if not expenses.is_day(frm) or not expenses.is_day(to) or frm > to:
        return err("bad range")
    return ok(await expenses.build_expenses(env, frm, to, fresh == "1"))


@router.post("/expenses")
async def expenses_change(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    if not isinstance(body, dict):
        return err("Expected { action }")
    if body.get("action") == "mark":
        r = await expenses.save_mark(env, body)
        return ok(r) if r else err("id or rk required")
    if body.get("action") == "card":
        r = await expenses.save_card_name(env, body)
        return ok(r) if r else err("key required")
    return err("bad action")
