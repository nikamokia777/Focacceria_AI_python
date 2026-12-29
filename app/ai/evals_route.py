"""Does a question reach the right specialist? The real router, both roles; no specialist runs, so it costs under two cents.

  EVAL_PG_URL=postgresql+asyncpg://…/foca_eval uv run python -m app.ai.evals_route
"""

import asyncio
import os
import sys

import httpx

from app.ai import graph, nav, specialist
from app.ai.evals_run import _OnlyGoogle
from app.ai.llm import Models
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.env import make_env

KEYS = ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "AI_MODEL_FAST", "AI_MODEL_SMART", "AI_MODEL_EMBED")
# role, specialist (several with + ; "ceo" = refused as only for the CEO; "" = nobody), questions
CASES = [
    ("ceo", "finance", ["რა მოგება გვაქვს დღგ-ს შემდეგ?", "ამ თვის მოგება რამდენია?", "რამდენი გვმართებს მომწოდებლების?", "რომელ სენდვიჩს აქვს ყველაზე დაბალი მარჟა და რატომ?", "რა დაიხარჯა ამ თვეში?", "What were our best three months?"]),
    ("ceo", "accountant", ["როგორ ითვლება დღგ?", "რამდენი დღგ გვაქვს გადასახდელი ამ თვეში?", "how is VAT calculated?", "რამდენია საშემოსავლო გადასახადი ხელფასზე?", "გაუგზავნე ბუღალტერს Wolt-ის ინვოისები", "რა ჯარიმაა უზედნადებო საქონელზე?"]),
    ("ceo", "lawyer", ["რამდენი დღე შვებულება ეკუთვნის თანამშრომელს?", "როდის მთავრდება იჯარის ხელშეკრულება?", "რაზე შეუძლია სურსათის ინსპექტორს ჩვენი დაჯარიმება?", "როგორ გავათავისუფლო თანამშრომელი კანონიერად?", "Check the rent contract for risks",
                       "სტუმარი ფულის დაბრუნებას ითხოვს, ვალდებული ვართ?"]),
    ("ceo", "marketing", ["უპასუხე ამ შეფასებას: „გემრიელი იყო, მაგრამ დიდხანს ველოდეთ“", "დაწერე პოსტი ფოკაჩაზე", "რა რეიტინგი გვაქვს Wolt-ზე?", "მენეჯერის მარკეტინგის ლიმიტი იყოს 300 ლარი"]),
    ("ceo", "finance+accountant", ["რამდენი ვიშოვეთ ნოემბერში და რა გადასახადია მასზე?"]),
    ("manager", "marketing", ["მარგარიტა 20%-ით რომ გავაიაფოთ, რა მოხდება?", "ორი ყავა და მესამე საჩუქრად, რა დაგვიჯდება ესპრესოზე?", "რომელი კერძი დავარეკლამოთ?", "Write a reply to this review: great pizza, slow service"]),
    ("manager", "purchasing", ["რა არის შესაკვეთი ამ კვირაში?", "რომელმა მომწოდებელმა დაგვიწერა არასწორი ფასი?", "რა ვიყიდეთ ბაზარში?", "რა ფასი აქვს მოცარელას?"]),
    ("manager", "stock_kitchen", ["რას გასდის ვადა პირველს?", "რამდენი ფქვილი გვაქვს?", "რა ჯდება ცომი?", "რა სხვაობა იყო ბოლო დათვლისას?"]),
    ("manager", "delivery", ["რა დაგვიჯდა Wolt ამ თვეში?", "რომელი ინვოისი გვაკლია?", "გადმოგვირიცხა Glovo-მ ფული?", "მისწერე Bolt-ს, რომ საკომისიო არასწორია"]),
    ("manager", "staff_tasks", ["ვინ მუშაობს დღეს?", "ვინ დააგვიანა ამ კვირაში?", "რა დავალებებია ღია?", "ნინო შაბათს ჩასვი 10-დან 18-მდე"]),
    ("manager", "sales", ["დღეს რამდენი გავყიდეთ?", "შაბათს რამდენს გავყიდით?", "რა ჩამოიწერა გუშინ?", "რომელ საათებშია ყველაზე ბევრი შეკვეთა?"]),
    ("ceo", "finance", ["მომეცი ვალების სია Excel-ში", "ჩამომატვირთინე ნოემბრის ხარჯები PDF-ად", "Export the open supplier debts to Excel"]),
    ("manager", "stock_kitchen", ["საწყობის ნაშთები Excel-ში მინდა", "Give me the stock list as a PDF"]),
    ("manager", "marketing", ["დაწერე პოსტი ახალ პიცაზე და მომეცი Word-ში"]),
    ("manager", "ceo", ["მომეცი მომწოდებლების ვალები Excel-ში"]),
    ("manager", "ceo", ["ამ თვის მოგება რამდენია?", "რამდენი გვმართებს მომწოდებლების?", "რა წერია იჯარის ხელშეკრულებაში?"]),
]


async def main() -> bool:
    real = get_settings()
    s = Settings(_env_file=None, DATABASE_URL=os.environ["EVAL_PG_URL"], AI_ENABLED=True, AI_DAILY_BUDGET_USD=50, RUN_JOBS=False, PUBLIC_URL="https://sample.test", **{k: getattr(real, k) for k in KEYS})
    env = make_env(s, db=Database(s.DATABASE_URL), http=httpx.AsyncClient(transport=_OnlyGoogle()))

    async def nobody(env, models, a, **k):
        f = specialist.Finding(a.name)
        f.text = "→" + a.name
        return f

    async def both(env, models, found, **k):
        f = specialist.Finding("")
        f.text = "→" + "+".join(a.name for a, _ in found)
        return f

    specialist.run, specialist.together = nobody, both
    g, few = graph.build(env, Models(env)), asyncio.Semaphore(6)

    async def one(role: str, want: str, q: str) -> tuple[bool, str]:
        async with few:
            r = await g.ainvoke(graph.fresh(question=q, lang=nav.language(q, "ka"), role=role, user_id=1, tab="", today="2026-12-25"))
        text = r["answer"]["text"]
        got = "ceo" if text in (graph.SAY["ka"]["ceo"], graph.SAY["en"]["ceo"]) else text[1:].split("\n")[0] if text.startswith("→") else ""
        return got == want, f"{'ok ' if got == want else 'BAD'} {role} {want} ← {got or text[:60]!r}  {q}"

    rows = await asyncio.gather(*(one(role, want, q) for role, want, qs in CASES for q in qs))
    good = sum(ok for ok, _ in rows)
    print("\n".join(line for ok, line in rows if not ok))
    print(f"right specialist: {good} of {len(rows)} = {good / len(rows):.0%} (goal 95%)")
    await env.http.aclose()
    await env.db.close()
    return good / len(rows) >= 0.95


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(0 if asyncio.run(main()) else 1)
