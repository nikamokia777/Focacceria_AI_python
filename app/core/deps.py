"""Shared FastAPI dependencies: the Env and the login checks. The person is kept in `request.state.user`."""

import logging

from fastapi import Depends, Request

from app.core.env import Env
from app.core.web import ApiError, get_env
from app.services import auth

access = logging.getLogger("focacceria.access")


async def require_user(request: Request, env: Env = Depends(get_env)) -> Env:
    """Logged in, even when the password still has to be changed. Answers 401 {"error": "unauthorized"} otherwise."""
    user = await auth.current_user(env, request.cookies.get(auth.COOKIE))
    if not user:
        raise ApiError("unauthorized", 401)
    request.state.user = user
    if request.method != "GET":  # who changed something; never what was in it
        access.info("%s#%s %s %s", user.role, user.id, request.method, request.url.path)
    return env


async def require_login(request: Request, env: Env = Depends(require_user)) -> Env:
    """Every protected route: a first password given by someone else must be changed before anything else works."""
    if request.state.user.must_change:
        raise ApiError("must_change_password", 403)
    return env


async def require_ceo(request: Request, env: Env = Depends(require_login)) -> Env:
    if request.state.user.role != "ceo":
        raise ApiError("forbidden", 403)
    return env
