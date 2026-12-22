"""Login: /api/session, /api/login, /api/logout (open to everyone)."""

from fastapi import APIRouter, Depends, Request

from app.core.env import Env
from app.core.web import client_ip, err, get_env, ok, read_json
from app.services import auth

router = APIRouter(prefix="/api", tags=["login"])


@router.get("/session")
async def session(request: Request, env: Env = Depends(get_env)):
    authed = await auth.is_logged_in(env, request.cookies.get(auth.COOKIE))
    return ok({"authed": authed, "passwordSet": await auth.password_is_set(env)})


@router.api_route("/login", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def login(request: Request, env: Env = Depends(get_env)):
    if request.method != "POST":
        return err("Method not allowed", 405)
    body = await read_json(request)
    result = await auth.login(env, client_ip(request), body.get("password") if isinstance(body, dict) else None)
    if not result["ok"]:
        return err(result["error"], 429 if result["error"] == "too_many" else 401)
    return ok({"ok": True}, headers={"Set-Cookie": result["cookie"]})


@router.api_route("/logout", methods=["GET", "POST"])
async def logout(request: Request, env: Env = Depends(get_env)):
    return ok({"ok": True}, headers={"Set-Cookie": await auth.logout(env, request.cookies.get(auth.COOKIE))})
