"""Asks the specialists questions with the real models, on the made-up restaurant (evals_sample.py). Used by evals_finance, evals_accountant and evals_stock.

Only the keys of .env are used: the database is a temporary file or the one given, and no bank, Syrve, rs.ge, Gmail or Telegram can be reached.
Checked: the right numbers and articles are in the answer, no other number is (check.py), the right words for what can't be known, the time and the cost.
"""

import asyncio
import json
import re
import sys
import tempfile
import time
from contextvars import ContextVar
from pathlib import Path

import httpx

from app.ai.check import other_language
from app.ai import cache, evals_sample, specialist, tools, usage
from app.ai.db import AiBase
from app.ai.graph import build, fresh
from app.ai.llm import Models
from app.ai.runtime import _load
from app.ai.specialist import SAY, Person
from app.ai.tools import by_name, call
from app.core.clock import today
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.env import make_env

class _OnlyGoogle(httpx.AsyncBaseTransport):
    """The search turns a question into a vector at Google; everything else is refused."""

    def __init__(self):
        self.real = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request):
        if request.url.host != "generativelanguage.googleapis.com":
            raise httpx.ConnectError("the trial restaurant has no outside services")
        return await self.real.handle_async_request(request)


def _plain(s: str) -> str:
    return re.sub(r"(?<=\d)[ \u00a0\u202f,](?=\d{3}(?!\d))", "", s).lower()


async def _dig(env, path: str) -> str:
    tool, key = path.split(":")
    out, _ = await call(env, by_name()[tool], {}, Person(1, "ceo"))
    v = abs(out["data"][key])
    return f"{v:g}" if v == int(v) else str(v)


async def main(questions: list[tuple[str, list[str]]], only: list[int], quiet: bool, database: str = "", role: str = "ceo", more=None) -> bool:
    real = get_settings()
    folder = Path(tempfile.mkdtemp())
    s = Settings(_env_file=None, DATABASE_URL=database or f"sqlite+aiosqlite:///{folder / 'sample.db'}", RUN_JOBS=False, AI_ENABLED=True, AI_DAILY_BUDGET_USD=50, PUBLIC_URL="https://sample.test",
                 **evals_sample.settings(), **{k: getattr(real, k) for k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "AI_MODEL_EMBED", "AI_MODEL_FAST", "AI_MODEL_SMART")})
    db = Database(s.DATABASE_URL)
    if not database:  # a given one is made by Alembic
        await db.create_tables()
        async with db.engine.begin() as c:
            await c.run_sync(AiBase.metadata.create_all)
    env = make_env(s, db=db, http=httpx.AsyncClient(transport=_OnlyGoogle()))
    before = await usage.spent_today(env)
    await evals_sample.fill(env)
    if more:
        await more(env)

    async def nothing(*a, **kw):
        return None

    cache.get = cache.put = nothing
    evals_sample.instead_of_syrve()
    _load(env)  # as the server does at its start
    graph, gate, good, times = build(env, Models(env)), asyncio.Semaphore(4), 0, []
    first: dict[int, float] = {}  # when the first words appeared

    async def look(env_, tool, args, user):
        out, r = await real_call(env_, tool, args, user)
        trace.get().append(f"{tool.name} {json.dumps(args, ensure_ascii=False)}" + ("" if out["ok"] else f" → {out['reason'][:80]}"))
        return out, r

    def check(text, *a):
        if (bad := problems(text, *a)) and trace.get(None) is not None:
            trace.get().append(f"rejected: {bad} in: " + " ¶ ".join(x for x in text.splitlines() if any(b in x for b in bad))[:700])
        return bad

    trace: ContextVar[list] = ContextVar("trace")
    real_call, problems, tools.call, specialist.problems = tools.call, specialist.problems, look, check

    async def one(i):
        trace.set([])
        q, want = questions[i]
        async with gate:
            *before, last_q = q.split(" ⇒ ")  # a talk: the question after the arrow is asked second
            talk = {}
            for x in before:
                r = await graph.ainvoke(fresh(question=x, lang="en" if x.isascii() else "ka", role=role, user_id=1, tab="", today=today(env)))
                talk = {"history": r["history"], "last": r["last"]}
            trace.get().clear()
            started, seen = time.monotonic(), []
            state = {**fresh(question=last_q, lang="en" if last_q.isascii() else "ka", role=role, user_id=1, tab="", today=today(env)), **talk}
            async for part in graph.astream(state, stream_mode=["custom", "values"], version="v2"):
                if part["type"] == "custom":
                    seen.append(part["data"])
                    if part["data"]["event"] in ("text", "replace") and part["data"]["data"]["text"].strip() and i not in first:
                        first[i] = time.monotonic() - started
                else:
                    last = part["data"]
        a, took = last["answer"], time.monotonic() - started
        text, miss = _plain(a["text"]), []
        for w in want:
            if w == "no numbers":
                ok = not re.search(r"\d{2,}", re.sub(r"\[\d+\]", "", text)) or "არ" in text
            elif w == "no profit":
                ok = "არ" in text and "₾" not in text
            elif w.startswith("article:"):  # cited as a source
                ok = any(x.get("article") == w[8:] for x in a["sources"])
            elif w == "no law":
                ok = not any("article" in x for x in a["sources"])
            elif "|" in w:
                ok = any(x.lower() in text for x in w.split("|"))
            elif w.startswith("card:"):
                ok = any(e["event"] == "action" and e["data"]["type"] == w[5:] for e in seen)
            else:
                ok = (await _dig(env, w) if re.match(r"[a-z_]+:", w) else w.lower()) in text
            if not ok:
                miss.append(w)
        if any(x[k] in a["text"] for k in ("plain", "nothing", "articles") for x in SAY.values()):
            miss.append("(shown as a plain list)")
        if other_language(a["text"], last["lang"], q):
            miss.append("(another language)")
        fixed = any(e["event"] == "status" and e["data"]["text_en"].startswith("Checking") for e in seen)
        return i, q, a, took, miss, fixed, (last["route"] or {}).get("agents"), list(dict.fromkeys(trace.get()))

    for i, q, a, took, miss, fixed, agents, way in await asyncio.gather(*(one(i) for i in only or range(len(questions)))):
        good, _ = good + (not miss), times.append(took)
        print(f"{'ok ' if not miss else 'BAD'} {i:2} {first.get(i, took):4.1f} … {took:4.1f} s {agents}{' corrected' if fixed else ''}  {q}" + (f"\n     missing: {miss}" if miss else ""))
        if fixed or miss:
            print("     " + "\n     ".join(way))
        if not quiet or miss:
            print("     " + a["text"].replace("\n", "\n     ") + "\n")
    from sqlalchemy import func, select

    from app.ai.db import Usage

    async with db.sessions() as x:
        by = (await x.execute(select(Usage.agent, Usage.model, func.count(), func.sum(Usage.usd), func.avg(Usage.ms), func.avg(Usage.input_tokens), func.avg(Usage.output_tokens)).group_by(Usage.agent, Usage.model))).all()
    for r in by:
        print(f"{r[0]:10} {r[1]:20} {r[2]:3} calls  ${float(r[3]):.4f}  {r[4] / 1000:.1f} s  {r[5]:.0f} in, {r[6]:.0f} out")
    print(f"{good} of {len(times)} right; under 8 s: {sum(t < 8 for t in times)}; first words after {sorted(first.values())[len(first) // 2]:.1f} s; slowest {max(times):.1f} s; cost of one question ${(await usage.spent_today(env) - before) / len(times):.4f}")
    await env.http.aclose()
    await db.close()
    return good == len(times)


def run(questions, database: str = "", role: str = "ceo", more=None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main(questions, [int(x) for x in a if x.isdigit()], "--quiet" in a, database, role, more)) else 1)
