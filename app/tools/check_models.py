"""One tiny call to each of the assistant's three models: are the names and the keys right? Run by hand, costs less than a cent.

  uv run python -m app.tools.check_models
"""

import asyncio
import sys

from langchain_core.messages import HumanMessage

from app.ai.llm import _status, make_chat
from app.ai.rag.embed import DIM, URL
from app.core.config import get_settings
from app.core.env import make_env


async def main() -> int:
    env = make_env(get_settings())
    s = env.settings
    bad = 0

    async def chat(model):
        r = await make_chat(env, model, "low", 1000).ainvoke([HumanMessage("Reply with the single word: ok")])
        return str(r.text).strip()[:20]

    async def vectors(model):
        body = {"requests": [{"model": f"models/{model}", "content": {"parts": [{"text": t}]}, "outputDimensionality": DIM} for t in ("ვალები", "debts")]}
        r = await env.http.post(URL.format(m=model), json=body, headers={"x-goog-api-key": s.GEMINI_API_KEY})
        r.raise_for_status()
        sizes = [len(e["values"]) for e in r.json()["embeddings"]]
        if sizes != [DIM, DIM]:
            raise ValueError(f"2 texts gave vectors of {sizes}, expected 2 of {DIM}")
        return f"2 texts, 2 vectors of {DIM}"

    for setting, model, call in (("AI_MODEL_FAST", s.AI_MODEL_FAST, chat), ("AI_MODEL_SMART", s.AI_MODEL_SMART, chat), ("AI_MODEL_EMBED", s.AI_MODEL_EMBED, vectors)):
        try:
            print(f"OK    {setting}={model}: {await call(model)}")
        except Exception as e:  # noqa: BLE001 — only its kind and status: the text could repeat a part of the key
            status = _status(e) or getattr(getattr(e, "response", None), "status_code", None)
            why = {401: "the key is wrong", 403: "the key may not use it", 404: "no such model: correct the setting", 429: "no credit left, or too many calls"}.get(status, "")
            print(f"FAIL  {setting}={model}: {type(e).__name__}, status {status} {why}{e if isinstance(e, ValueError) and status is None else ''}")
            bad += 1
    await env.http.aclose()
    await env.db.close()
    return bad


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
