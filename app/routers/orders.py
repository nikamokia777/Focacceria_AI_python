"""PriceCheck → „შეკვეთები“: the current shopping list."""

from fastapi import APIRouter, Depends, Request

from app.core.deps import require_login
from app.core.env import Env
from app.core.web import err, ok, read_json
from app.services import store

router = APIRouter(prefix="/api", tags=["orders"])


@router.get("/order")
async def get_order(env: Env = Depends(require_login)):
    return ok({"order": await store.load_order(env)})


@router.post("/order")
async def change_order(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    ops = body.get("ops") if isinstance(body, dict) else None
    if not isinstance(ops, list) or len(ops) > 500:
        return err("Expected { ops: [...] }")
    return ok({"order": await store.apply_order_ops(env, ops)})
