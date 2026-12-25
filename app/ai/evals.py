"""The 60 "where is" questions (evals.yaml) with the real models. Goal: at least 95%. Run by hand; costs a few cents.

  uv run python -m app.ai.evals            all
  uv run python -m app.ai.evals ka 10      the first 10 Georgian ones

Needs the keys and the PostgreSQL database with the app guide in it (the app puts it there at start).
Saved answers are not used, so it always measures the models.
"""

import asyncio
import sys
from pathlib import Path

import yaml

from app.ai import cache, usage
from app.ai.graph import build, fresh
from app.ai.llm import Models
from app.ai.rag.ingest import ingest_app_guide
from app.core.clock import today
from app.core.config import get_settings
from app.core.env import make_env

GOAL = 0.95


async def main(langs: list[str], most: int) -> bool:
    env = make_env(get_settings())
    print("app guide:", await ingest_app_guide(env))

    async def nothing(*a, **kw):
        return None

    cache.get = cache.put = nothing
    graph = build(env, Models(env))
    questions = yaml.safe_load(Path(__file__).with_name("evals.yaml").read_text(encoding="utf-8"))["where"]
    before, right, total, gate = await usage.spent_today(env), 0, 0, asyncio.Semaphore(5)

    async def one(lang, q, ids):
        async with gate:
            out = await graph.ainvoke(fresh(question=q, lang=lang, role="ceo", user_id=0, tab="", today=today(env)))
        got = out["answer"]["places"]
        return bool(got) and got[0] in ids or len(got) == 2 and got[1] in ids, q, ids, got

    for lang in langs:
        rs = await asyncio.gather(*(one(lang, q, ids) for q, *ids in questions[lang][:most]))
        good = sum(r[0] for r in rs)
        print(f"{lang}: {good} of {len(rs)}")
        for ok, q, ids, got in rs:
            if not ok:
                print(f"   {q}  expected {ids}, got {got}")
        right, total = right + good, total + len(rs)
    print(f"together {right / total:.0%} (goal {GOAL:.0%}), cost ${await usage.spent_today(env) - before:.4f}")
    await env.http.aclose()
    await env.db.close()
    return right / total >= GOAL


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main([a[0]] if a else ["ka", "en"], int(a[1]) if len(a) > 1 else 30)) else 1)
