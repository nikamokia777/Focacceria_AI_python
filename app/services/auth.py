"""The website password (port of auth.js).

The CEO sets the password with "/password <new password>" in the bot's private chat. Only a salted hash is
stored. Setting a new password logs every device out. The hash is the same PBKDF2 as before, so the current
password keeps working after the data is imported.
"""

import hashlib
import hmac
import re
import secrets

from app.core.env import Env
from app.core.js import js_str, now_iso, to_num

PW_KEY = "app_password"
SESSION_TTL = 60 * 60 * 24 * 90  # stay logged in for 90 days
COOKIE = "pc_session"
MAX_FAILS = 10  # wrong attempts per address …
FAIL_WINDOW = 60 * 15  # … per 15 minutes
TOKEN_RE = re.compile(r"^[0-9a-f]{40}$")


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 20000, 32).hex()


async def password_is_set(env: Env) -> bool:
    return bool(await env.kv.get(PW_KEY))


async def set_password(env: Env, password: str) -> int:
    def change(current):
        salt = secrets.token_hex(16)
        return {
            "salt": salt,
            "hash": hash_password(password, salt),
            "v": ((current or {}).get("v") or 0) + 1,  # a new version logs out all existing sessions
            "setAt": now_iso(),
        }

    record = await env.kv.update(PW_KEY, change)
    return record["v"]


async def is_logged_in(env: Env, token: str | None) -> bool:
    if not token or not TOKEN_RE.match(token):
        return False
    session = await env.kv.get(f"session:{token}", "json")
    pw = await env.kv.get(PW_KEY, "json")
    return bool(session and pw and isinstance(session, dict) and session.get("v") == pw.get("v"))


def cookie(env: Env, token: str, max_age: int) -> str:
    secure = "" if env.settings.INSECURE_COOKIES else " Secure;"
    return f"{COOKIE}={token}; Path=/; HttpOnly;{secure} SameSite=Lax; Max-Age={max_age}"


async def login(env: Env, ip: str, password) -> dict:
    """{ok, cookie} or {ok: False, error: "not_set" | "wrong" | "too_many"}"""
    pw = await env.kv.get(PW_KEY, "json")
    if not pw:
        return {"ok": False, "error": "not_set"}
    fail_key = f"loginfail:{ip}"
    fails = to_num(await env.kv.get(fail_key)) or 0
    if fails >= MAX_FAILS:
        return {"ok": False, "error": "too_many"}
    if not hmac.compare_digest(hash_password(js_str(password), pw["salt"]), pw["hash"]):
        await env.kv.update(fail_key, lambda cur: str((to_num(cur) or 0) + 1), kind="text", ttl=FAIL_WINDOW)
        return {"ok": False, "error": "wrong"}
    token = secrets.token_hex(20)
    await env.kv.put(f"session:{token}", {"v": pw["v"]}, ttl=SESSION_TTL)
    return {"ok": True, "cookie": cookie(env, token, SESSION_TTL)}


async def logout(env: Env, token: str | None) -> str:
    if token and TOKEN_RE.match(token):
        await env.kv.delete(f"session:{token}")
    return cookie(env, "", 0)
