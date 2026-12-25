"""Login: /api/session, /api/login, /api/logout (open to everyone); /api/me and /api/password (the person logged in)."""

from fastapi import APIRouter, Depends, Request

from app.core.deps import require_user
from app.core.env import Env
from app.core.web import client_ip, err, get_env, ok, read_json
from app.services import auth

router = APIRouter(prefix="/api", tags=["login"])
STATUS = {"too_many": 429, "wrong": 401, "not_set": 401}


@router.get("/session")
async def session(request: Request, env: Env = Depends(get_env)):
    user = await auth.current_user(env, request.cookies.get(auth.COOKIE))
    return ok({"authed": bool(user), "passwordSet": await auth.password_is_set(env)})


@router.api_route("/login", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def login(request: Request, env: Env = Depends(get_env)):
    if request.method != "POST":
        return err("Method not allowed", 405)
    body = await read_json(request)
    body = body if isinstance(body, dict) else {}
    try:
        result = await auth.login(env, client_ip(request), body.get("role"), body.get("password"))
    except auth.AuthError as e:
        return err(str(e), STATUS.get(str(e), 400))
    return ok({"ok": True, **({"mustChange": True} if result["mustChange"] else {})}, headers={"Set-Cookie": result["cookie"]})


@router.api_route("/logout", methods=["GET", "POST"])
async def logout(request: Request, env: Env = Depends(get_env)):
    return ok({"ok": True}, headers={"Set-Cookie": await auth.logout(env, request.cookies.get(auth.COOKIE))})


@router.get("/me")
async def me(request: Request, env: Env = Depends(require_user)):
    return ok({"user": auth.public(request.state.user), "assistant": env.ai is not None})


@router.post("/password")
async def change_password(request: Request, env: Env = Depends(require_user)):
    """{ current, new }"""
    body = await read_json(request)
    body = body if isinstance(body, dict) else {}
    try:
        cookie = await auth.change_password(env, request.state.user, body.get("current"), body.get("new"))
    except auth.AuthError as e:
        # 400, not 401, for a wrong current password: the page must not think the login has ended
        return err(str(e), 429 if str(e) == "too_many" else 400)
    return ok({"ok": True}, headers={"Set-Cookie": cookie})
