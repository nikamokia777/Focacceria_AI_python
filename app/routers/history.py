"""PriceCheck → „ისტორია“ and „შეცდომები“: approved / rejected waybills and received orders."""

from fastapi import APIRouter, Depends, Request

from app.core.deps import require_login
from app.core.env import Env
from app.core.js import js_str, now_iso
from app.core.web import err, ok, read_json
from app.services import store

router = APIRouter(prefix="/api", tags=["history"])


@router.get("/log")
async def get_log(env: Env = Depends(require_login)):
    return ok({"items": await store.load_log(env)})


@router.post("/log/action")
async def log_action(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    body = body if isinstance(body, dict) else {}
    token = js_str(body.get("token"))
    action = body.get("action")
    at = now_iso()
    if action == "resolve":
        updated = await store.patch_log(
            env, token, lambda r: {**r, "status": "resolved", "resolvedAt": at} if r.get("status") == "rejected" else None
        )
    elif action == "reopen":
        updated = await store.patch_log(
            env, token, lambda r: {**r, "status": "rejected", "resolvedAt": None} if r.get("status") == "resolved" else None
        )
    else:
        return err("Unknown action")
    if not updated:
        return err("not_found", 404)
    return ok({"item": updated})
