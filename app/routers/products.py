"""PriceCheck → „პროდუქტები“, „დისტრიბუცია“, „ბაზარი“ (one product list) and the app settings."""

from fastapi import APIRouter, Depends, Request

from app.core.deps import require_login
from app.core.env import Env
from app.core.kv import Conflict
from app.core.web import err, ok, read_json
from app.services import store

router = APIRouter(prefix="/api", tags=["products"])


@router.get("/base-prices")
async def get_products(env: Env = Depends(require_login)):
    items, version = await store.load_products(env)
    return ok({"items": items, "version": version})


@router.post("/base-prices")
async def save_products(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return err("Expected { items: [...] }")
    if len(items) > 5000:
        return err("Too many products")
    try:
        items, version = await store.save_products(env, items, body.get("version"), body.get("page"), request.state.user.name)
    except Conflict as e:
        return err("conflict", 409, by=e.by)
    return ok({"items": items, "version": version})


@router.get("/settings")
async def get_settings(env: Env = Depends(require_login)):
    return ok({"settings": store.public_settings(await store.load_settings(env))})


@router.post("/settings")
async def save_settings(request: Request, env: Env = Depends(require_login)):
    body = await read_json(request)
    # like the old check `typeof body.settings !== "object"` (null and lists count as objects there)
    if not isinstance(body, dict) or "settings" not in body or not (body["settings"] is None or isinstance(body["settings"], dict | list)):
        return err("Expected { settings: {...} }")
    return ok({"settings": store.public_settings(await store.save_settings(env, body["settings"]))})
