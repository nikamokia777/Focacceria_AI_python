"""GET /api/health: is the app up and can it reach the database? (used by Docker and by the deploy check)"""

from fastapi import APIRouter, Depends
from sqlalchemy import text

from app.core.env import Env
from app.core.web import err, get_env, ok

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health(env: Env = Depends(get_env)):
    try:
        async with env.db.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        return err("database unreachable", 503)
    return ok({"ok": True})
