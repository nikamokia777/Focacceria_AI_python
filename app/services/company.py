"""What is true about the company and changes the answer to a legal question. Only the CEO changes it (through a card of the assistant)."""

from app.core.env import Env

KEY = "ai:company"
CATEGORIES = ("I", "II", "III", "IV")  # of the law on accounting, reporting and audit; its limits are read there, never written here


async def load_company(env: Env) -> dict:
    saved = await env.kv.get(KEY, "json")
    return {"form": "LLC", "vat": True, "category": "", "marketing_limit": None, **(saved if isinstance(saved, dict) else {})}


async def save_category(env: Env, category: str) -> dict:
    if category not in CATEGORIES:
        raise ValueError("unknown category")
    return await env.kv.update(KEY, lambda v: {**(v if isinstance(v, dict) else {}), "category": category})


async def save_marketing_limit(env: Env, limit: float) -> dict:
    """Up to this sum (GEL) the manager decides about a campaign's budget; above it the CEO."""
    return await env.kv.update(KEY, lambda v: {**(v if isinstance(v, dict) else {}), "marketing_limit": limit})
