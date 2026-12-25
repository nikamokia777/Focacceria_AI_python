"""Personal logins: the CEO and the manager.

Each person has a row in `users` with their own password (Argon2id). A login makes a session (`session:<token>` in kv,
90 days) that remembers whose it is; changing a password or switching a person off ends their sessions at once.

The site used to have one shared password (kv key `app_password`, set with /password in the bot's private chat). It becomes the
CEO's first password and has to be changed after the first login. /password still sets the CEO's password: that is the
way back in when it is forgotten.
"""

import asyncio
import hashlib
import hmac
import re
import secrets
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.db import User
from app.core.env import Env
from app.core.js import clip, js_str, to_num
from app.core.kv import SKIP

PW_KEY = "app_password"  # the old shared password; only read, to make the CEO's account
SESSION_TTL = 60 * 60 * 24 * 90  # stay logged in for 90 days
COOKIE = "pc_session"
MAX_FAILS = 10  # wrong attempts per address …
FAIL_WINDOW = 60 * 15  # … per 15 minutes
MIN_PASSWORD, MAX_PASSWORD = 12, 128
TOKEN_RE = re.compile(r"^[0-9a-f]{40}$")
ROLES = ("ceo", "manager")
CEO_NAME = "დირექტორი"
OLD_HASH = "pbkdf2$"  # "pbkdf2$<salt>$<hash>": the shared password's hash, as it came from the old site

_hasher = PasswordHasher()
_hashing = asyncio.Semaphore(2)  # Argon2 needs 64 MB each time: many tries at once must not fill the server's memory


class AuthError(Exception):
    """code: wrong · too_many · not_set · too_short · too_long · same · bad_name · manager_exists · not_found · own_account"""


# ── passwords ────────────────────────────────────────────────────────────────
def hash_password(password: str, salt: str) -> str:
    """The old site's hash (PBKDF2). Only used to check the old shared password once."""
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 20000, 32).hex()


def check_length(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AuthError("too_short")
    if len(password) > MAX_PASSWORD:
        raise AuthError("too_long")


def _verify(stored: str, password: str) -> bool:
    if stored.startswith(OLD_HASH):
        _, salt, want = stored.split("$", 2)
        return hmac.compare_digest(hash_password(password, salt), want)
    try:
        return _hasher.verify(stored, password)
    except (VerificationError, InvalidHashError):
        return False


async def _hash(password: str) -> str:
    async with _hashing:
        return await asyncio.to_thread(_hasher.hash, password)


@lru_cache
def _nobody() -> str:
    return _hasher.hash(secrets.token_hex(16))


async def _matches(user: User | None, password) -> bool:
    """Takes as long for a missing account as for a real one, so the answer doesn't show which accounts exist."""
    async with _hashing:
        ok = await asyncio.to_thread(lambda: _verify(user.password_hash if user else _nobody(), js_str(password)[:1000]))
    return ok and user is not None


# ── users ────────────────────────────────────────────────────────────────────
def public(u: User) -> dict:
    return {"id": u.id, "name": u.name, "role": u.role, "active": u.active, "mustChange": u.must_change,
            "createdAt": u.created_at.isoformat() if u.created_at else None}


async def _find_active(env: Env, role: str) -> User | None:
    async with env.db.sessions() as s:
        return (await s.execute(select(User).where(User.role == role, User.active.is_(True)))).scalar_one_or_none()


async def _add(env: Env, **values) -> User | None:
    """None when that role already has an active person (the database allows only one)."""
    try:
        async with env.db.sessions() as s, s.begin():
            user = User(**values)
            s.add(user)
        return user
    except IntegrityError:
        return None


async def _change(env: Env, uid: int, **values) -> User:
    try:
        async with env.db.sessions() as s, s.begin():
            user = await s.get(User, uid, with_for_update=True)
            if not user:
                raise AuthError("not_found")
            if "password_hash" in values or "active" in values:
                user.session_version += 1  # logs this person out everywhere
            for k, v in values.items():
                setattr(user, k, v)
        return user
    except IntegrityError:
        raise AuthError("manager_exists") from None


async def active_user(env: Env, role: str) -> User | None:
    user = await _find_active(env, role) if role in ROLES else None
    if user or role != "ceo":
        return user
    old = await env.kv.get(PW_KEY, "json")
    if not isinstance(old, dict) or not old.get("hash"):
        return None
    made = await _add(env, name=CEO_NAME, role="ceo", password_hash=f"{OLD_HASH}{old['salt']}${old['hash']}", must_change=True)
    return made or await _find_active(env, "ceo")


async def password_is_set(env: Env) -> bool:
    return bool(await active_user(env, "ceo"))


async def set_password(env: Env, password: str) -> int:
    """The CEO's password, from the bot (/password) or app.tools.ceo_password. Logs the CEO out everywhere."""
    check_length(password)
    hashed = await _hash(password)
    user = await active_user(env, "ceo") or await _add(env, name=CEO_NAME, role="ceo", password_hash=hashed) or await _find_active(env, "ceo")
    return (await _change(env, user.id, password_hash=hashed, must_change=False)).session_version


async def list_users(env: Env) -> list[dict]:
    async with env.db.sessions() as s:
        users = (await s.execute(select(User).order_by(User.active.desc(), User.role, User.id))).scalars().all()
    return [public(u) for u in users]


def _name(v) -> str:
    name = clip(v, 80)
    if not name:
        raise AuthError("bad_name")
    return name


async def add_manager(env: Env, name, password) -> dict:
    name, password = _name(name), js_str(password)
    check_length(password)
    # the CEO knows this first password, so the manager has to choose their own
    user = await _add(env, name=name, role="manager", password_hash=await _hash(password), must_change=True)
    if not user:
        raise AuthError("manager_exists")
    return public(user)


async def edit_user(env: Env, uid: int, body: dict) -> dict:
    """The CEO changes a person: { name?, active?, password? }"""
    async with env.db.sessions() as s:
        user = await s.get(User, uid)
    if not user:
        raise AuthError("not_found")
    if user.role == "ceo" and ("active" in body or "password" in body):
        raise AuthError("own_account")  # the CEO's own password is changed with the current one
    values: dict = {}
    if "name" in body:
        values["name"] = _name(body["name"])
    if "active" in body:
        values["active"] = body["active"] is True
    if "password" in body:
        check_length(js_str(body["password"]))
        values.update(password_hash=await _hash(js_str(body["password"])), must_change=True)
    return public(await _change(env, uid, **values))


# ── sessions ─────────────────────────────────────────────────────────────────
async def current_user(env: Env, token: str | None) -> User | None:
    if not token or not TOKEN_RE.match(token):
        return None
    session = await env.kv.get(f"session:{token}", "json")
    if not isinstance(session, dict) or not isinstance(session.get("u"), int):
        return None  # also the old site's sessions, which belong to nobody
    async with env.db.sessions() as s:
        user = await s.get(User, session["u"])
    return user if user and user.active and user.session_version == session.get("v") else None


def cookie(env: Env, token: str, max_age: int) -> str:
    secure = "" if env.settings.INSECURE_COOKIES else " Secure;"
    return f"{COOKIE}={token}; Path=/; HttpOnly;{secure} SameSite=Lax; Max-Age={max_age}"


async def _start_session(env: Env, user: User) -> str:
    token = secrets.token_hex(20)
    await env.kv.put(f"session:{token}", {"u": user.id, "v": user.session_version}, ttl=SESSION_TTL)
    return cookie(env, token, SESSION_TTL)


async def _count_try(env: Env, who: str) -> None:
    """Counts a try BEFORE the password is checked, under the key's lock, so many tries at the same moment can't pass together."""
    allowed = []

    def change(cur):
        n = to_num(cur) or 0
        if n >= MAX_FAILS:
            return SKIP  # not written, so the 15 minutes run out
        allowed.append(1)
        return str(n + 1)

    await env.kv.update(f"loginfail:{who}", change, kind="text", ttl=FAIL_WINDOW)
    if not allowed:
        raise AuthError("too_many")


async def _was_right(env: Env, who: str) -> None:
    """A right password doesn't count as a wrong try."""
    await env.kv.update(f"loginfail:{who}", lambda cur: str(max((to_num(cur) or 0) - 1, 0)), kind="text", ttl=FAIL_WINDOW)


async def login(env: Env, ip: str, role, password) -> dict:
    """→ {cookie, mustChange}; raises AuthError not_set / wrong / too_many"""
    role = role or "ceo"  # a page from before the personal logins sends only the password
    user = await active_user(env, role) if isinstance(role, str) else None
    if not user and not await password_is_set(env):
        raise AuthError("not_set")
    await _count_try(env, ip)
    if not await _matches(user, password):
        raise AuthError("wrong")
    await _was_right(env, ip)
    return {"cookie": await _start_session(env, user), "mustChange": user.must_change}


async def change_password(env: Env, user: User, current, new) -> str:
    """The person's own password. Logs out their other devices; → the cookie of a new session for this one."""
    new = js_str(new)
    check_length(new)
    await _count_try(env, f"user{user.id}")
    if not await _matches(user, current):
        raise AuthError("wrong")
    await _was_right(env, f"user{user.id}")
    if new == js_str(current):
        raise AuthError("same")
    return await _start_session(env, await _change(env, user.id, password_hash=await _hash(new), must_change=False))


async def logout(env: Env, token: str | None) -> str:
    if token and TOKEN_RE.match(token):
        await env.kv.delete(f"session:{token}")
    return cookie(env, "", 0)
