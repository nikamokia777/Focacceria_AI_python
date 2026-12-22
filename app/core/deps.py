"""Shared FastAPI dependencies: the Env and the login check."""

from fastapi import Depends, Request

from app.core.env import Env
from app.core.web import ApiError, get_env
from app.services import auth


async def require_login(request: Request, env: Env = Depends(get_env)) -> Env:
    """Protected routes: answer 401 {"error": "unauthorized"} without a valid login cookie."""
    if not await auth.is_logged_in(env, request.cookies.get(auth.COOKIE)):
        raise ApiError("unauthorized", 401)
    return env
