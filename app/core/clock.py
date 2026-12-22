"""Local time for "today", like the old `new Date(Date.now() + TZ_OFFSET * 3600000)` (Tbilisi = UTC+4)."""

from datetime import UTC, datetime, timedelta

from app.core.js import to_num


def tz_offset(env) -> float:
    raw = env.settings.TZ_OFFSET
    if raw is None or str(raw).strip() == "":
        return 4
    n = to_num(raw)
    return n if n is not None else 4


def shifted_now(env) -> datetime:
    """UTC now moved by the offset: its date and clock are the local ones (keeps the old code's arithmetic)."""
    return datetime.now(UTC) + timedelta(hours=tz_offset(env))


def today(env) -> str:
    return shifted_now(env).strftime("%Y-%m-%d")
