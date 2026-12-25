"""What the assistant costs: one row for every model call and every question. Texts are never kept here."""

import logging
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import yaml
from sqlalchemy import func, select

from app.ai.db import Usage
from app.core.clock import today
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
WARN_AT = 0.8


class NoBudget(Exception):
    """Today's limit (AI_DAILY_BUDGET_USD) is used up."""


@lru_cache
def prices() -> dict:
    return yaml.safe_load(Path(__file__).with_name("prices.yaml").read_text(encoding="utf-8"))["models"]


def cost(model: str, input_tokens: int, cached: int = 0, written: int = 0, output: int = 0) -> Decimal:
    """input_tokens: all of them, with the cached and the newly cached ones."""
    p = prices().get(model)
    if p is None:  # never free by mistake: count it as the dearest one we know
        log.warning("no price for model %s in prices.yaml", model)
        p = max(prices().values(), key=lambda x: x["output"])
    fresh = max(input_tokens - cached - written, 0)
    usd = fresh * p["input"] + cached * p["cached"] + written * p.get("cache_write", p["input"]) + output * p["output"]
    if input_tokens > 100_000:
        usd *= p.get("over_100k", 1)
    return Decimal(str(round(usd / 1_000_000, 6)))


async def record(env: Env, kind: str, **values) -> None:
    async with env.db.sessions() as s, s.begin():
        s.add(Usage(day=today(env), kind=kind, **values))


async def spent_today(env: Env) -> float:
    async with env.db.sessions() as s:
        return float((await s.execute(select(func.coalesce(func.sum(Usage.usd), 0)).where(Usage.day == today(env)))).scalar_one())


async def check_budget(env: Env) -> None:
    if await spent_today(env) >= env.settings.AI_DAILY_BUDGET_USD:
        raise NoBudget


async def near_limit(env: Env) -> bool:
    return await spent_today(env) >= env.settings.AI_DAILY_BUDGET_USD * WARN_AT


async def month(env: Env) -> dict:
    """The CEO's page: this month's total and its days, the newest first."""
    ym = today(env)[:7]
    questions = func.sum(func.iif(Usage.kind == "question", 1, 0)) if not env.db.is_postgres else func.count().filter(Usage.kind == "question")
    async with env.db.sessions() as s:
        rows = (await s.execute(select(Usage.day, questions, func.sum(Usage.usd)).where(Usage.day.startswith(ym)).group_by(Usage.day).order_by(Usage.day.desc()))).all()
    days = [{"day": f"{d[8:]}.{d[5:7]}", "questions": int(n or 0), "usd": f"{float(usd or 0):.3f}"} for d, n, usd in rows]
    return {"usd": f"{sum(float(r[2] or 0) for r in rows):.2f}", "questions": sum(d["questions"] for d in days), "days": days,
            "limit": env.settings.AI_DAILY_BUDGET_USD}
