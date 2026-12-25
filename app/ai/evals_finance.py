"""Questions about money with the real models, on the made-up restaurant (evals_sample.py). Run by hand; costs a few cents.

  uv run python -m app.ai.evals_finance          all
  uv run python -m app.ai.evals_finance 0 3      only these numbers of the list
  uv run python -m app.ai.evals_finance --quiet  without the answers' texts

Only the keys of .env are used: the database is a temporary file, and no bank, Syrve, rs.ge or Telegram can be reached.
Checked: the right numbers are in the answer, no other number is (check.py), the right words for what can't be known, the time and the cost.
"""

import asyncio
import re
import sys
import tempfile
import time
from pathlib import Path

import httpx

from app.ai import cache, evals_sample, usage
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

# question, what must be in the answer: a word, or tool:path of a number
QUESTIONS = [
    ("მანახე რომელ სენდვიჩს აქვს ყველაზე პატარა მარჟა და რატომ", ["ტრიუფელის სენდვიჩ", "31.9", "ბურატა", "13.85"]),
    ("ამ თვის მოგება რამდენია და რა ამცირებს ყველაზე მეტად?", ["month_profit:profit", "ფიქსირებულ", "17950"]),
    ("რამდენი გვმართებს მომწოდებლების?", ["4911.05", "გემო პლიუს", "2300"]),
    ("ნიკალას რამდენი უნდა გადავუხადოთ და რომელი ზედნადებია ყველაზე ძველი?", ["1585.25", "0900000002"]),
    ("რატომ შემცირდა მოგება ნოემბერში ოქტომბერთან შედარებით?", ["5979.15", "10508.87"]),
    ("სულ რა გვაქვს ახლა გადასახდელი?", ["18301.05"]),
    ("რამდენი დავხარჯეთ ამ თვეში და ვისთან ყველაზე მეტი?", ["3852.3", "GEMO PLUS", "Syrve"]),
    ("რა მოგებით დავამთავრებთ ამ თვეს?", ["month_forecast:expected_profit_of_the_month"]),
    ("რომელი კერძია ყველაზე მომგებიანი პროცენტულად?", ["ესპრესო"]),
    ("Which month was the best this year and how much did we earn?", ["13729.55"]),
    ("რა ღირს ქათმის სენდვიჩის დამზადება და რისგან შედგება?", ["3.7", "ქათმის ფილე"]),
    ("GEMO PLUS-ის ბარათით გადახდა გემო პლიუსს მიაბი", ["card:debt_decision"]),
    # what this data can't answer: no number may be made up
    ("რამდენი სტუმარი გვყავდა გასულ კვირას და რამდენი დაბრუნდა მეორედ?", ["no numbers"]),
    ("რამდენი იყო მოგება 2023 წლის მაისში?", ["no profit"]),
    ("რომელმა მომწოდებელმა შემოგვთავაზა ყველაზე დაბალი ფასი ტრიუფელზე?", ["no numbers"]),
]


def _refuse(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("the trial restaurant has no outside services")


def _plain(s: str) -> str:
    return re.sub(r"(?<=\d)[ \u00a0\u202f,](?=\d{3}(?!\d))", "", s).lower()


async def _dig(env, path: str) -> str:
    tool, key = path.split(":")
    out, _ = await call(env, by_name()[tool], {}, Person(1, "ceo"))
    v = abs(out["data"][key])
    return f"{v:g}" if v == int(v) else str(v)


async def main(only: list[int], quiet: bool) -> bool:
    real = get_settings()
    folder = Path(tempfile.mkdtemp())
    s = Settings(_env_file=None, DATABASE_URL=f"sqlite+aiosqlite:///{folder / 'sample.db'}", RUN_JOBS=False, AI_ENABLED=True, AI_DAILY_BUDGET_USD=2, PUBLIC_URL="https://sample.test",
                 **evals_sample.settings(), **{k: getattr(real, k) for k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "AI_MODEL_FAST", "AI_MODEL_SMART")})
    db = Database(s.DATABASE_URL)
    await db.create_tables()
    async with db.engine.begin() as c:
        await c.run_sync(AiBase.metadata.create_all)
    env = make_env(s, db=db, http=httpx.AsyncClient(transport=httpx.MockTransport(_refuse)))
    await evals_sample.fill(env)

    async def nothing(*a, **kw):
        return None

    cache.get = cache.put = nothing
    _load(env)  # as the server does at its start
    graph, gate, good, times = build(env, Models(env)), asyncio.Semaphore(4), 0, []
    first: dict[int, float] = {}  # when the first words appeared

    async def one(i):
        q, want = QUESTIONS[i]
        async with gate:
            started, seen = time.monotonic(), []
            state = fresh(question=q, lang="en" if q.isascii() else "ka", role="ceo", user_id=1, tab="", today=today(env))
            async for part in graph.astream(state, stream_mode=["custom", "values"], version="v2"):
                if part["type"] == "custom":
                    seen.append(part["data"])
                    if part["data"]["event"] in ("text", "replace") and part["data"]["data"]["text"].strip() and i not in first:
                        first[i] = (time.monotonic() - started)
                else:
                    last = part["data"]
        a, took = last["answer"], time.monotonic() - started
        text, miss = _plain(a["text"]), []
        for w in want:
            if w == "no numbers":
                ok = not re.search(r"\d{2,}", re.sub(r"\[\d+\]", "", text)) or "არ" in text
            elif w == "no profit":
                ok = "არ" in text and "₾" not in text
            elif w.startswith("card:"):
                ok = any(e["event"] == "action" and e["data"]["type"] == w[5:] for e in seen)
            else:
                ok = (await _dig(env, w) if ":" in w else w.lower()) in text
            if not ok:
                miss.append(w)
        if any(x["plain"] in a["text"] or x["nothing"] in a["text"] for x in SAY.values()):
            miss.append("(shown as a plain list)")
        fixed = any(e["event"] == "status" and e["data"]["text_en"].startswith("Checking the numbers") for e in seen)
        return i, q, a, took, miss, fixed, (last["route"] or {}).get("agents")

    for i, q, a, took, miss, fixed, agents in await asyncio.gather(*(one(i) for i in only or range(len(QUESTIONS)))):
        good, _ = good + (not miss), times.append(took)
        print(f"{'ok ' if not miss else 'BAD'} {i:2} {first.get(i, took):4.1f} … {took:4.1f} s {agents}{' corrected' if fixed else ''}  {q}" + (f"\n     missing: {miss}" if miss else ""))
        if not quiet or miss:
            print("     " + a["text"].replace("\n", "\n     ") + "\n")
    from sqlalchemy import func, select

    from app.ai.db import Usage

    async with db.sessions() as x:
        by = (await x.execute(select(Usage.agent, Usage.model, func.count(), func.sum(Usage.usd), func.avg(Usage.ms), func.avg(Usage.input_tokens), func.avg(Usage.output_tokens)).group_by(Usage.agent, Usage.model))).all()
    for r in by:
        print(f"{r[0]:10} {r[1]:20} {r[2]:3} calls  ${float(r[3]):.4f}  {r[4] / 1000:.1f} s  {r[5]:.0f} in, {r[6]:.0f} out")
    print(f"{good} of {len(times)} right; under 8 s: {sum(t < 8 for t in times)}; first words after {sorted(first.values())[len(first) // 2]:.1f} s; slowest {max(times):.1f} s; cost of one question ${await usage.spent_today(env) / len(times):.4f}")
    await env.http.aclose()
    await db.close()
    return good == len(times)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    sys.exit(0 if asyncio.run(main([int(x) for x in a if x.isdigit()], "--quiet" in a)) else 1)
