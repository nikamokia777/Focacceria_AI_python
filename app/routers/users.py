"""The people who can log in. Only the CEO sees and changes this list (Settings window on PriceCheck).

GET  /api/users                 → { users: [{ id, name, role, active, mustChange, createdAt }] }
POST /api/users                 { name, password } → a new manager, who must change the password at the first login
POST /api/users/<id>            { name?, active?, password? }
"""

from fastapi import APIRouter, Depends, Request

from app.core.deps import require_ceo
from app.core.env import Env
from app.core.web import err, ok, read_json
from app.services import auth

router = APIRouter(prefix="/api/users", tags=["users"])


async def _answer(env: Env, work):
    try:
        await work
    except auth.AuthError as e:
        return err(str(e), {"not_found": 404, "manager_exists": 409}.get(str(e), 400))
    return ok({"users": await auth.list_users(env)})


@router.get("")
async def users(env: Env = Depends(require_ceo)):
    return ok({"users": await auth.list_users(env)})


@router.post("")
async def add(request: Request, env: Env = Depends(require_ceo)):
    body = await read_json(request)
    body = body if isinstance(body, dict) else {}
    return await _answer(env, auth.add_manager(env, body.get("name"), body.get("password")))


@router.post("/{uid}")
async def edit(uid: int, request: Request, env: Env = Depends(require_ceo)):
    body = await read_json(request)
    if not isinstance(body, dict):
        return err("Expected { name?, active?, password? }")
    return await _answer(env, auth.edit_user(env, uid, body))
