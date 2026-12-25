"""Texts → vectors, with Google's embedding model.

Documents and questions are marked differently, as Google's guide says (this model takes a text in front, not a task type).
Every text is its own request inside one batch: several texts in one request would come back as ONE combined vector.
"""

import logging

from app.ai import usage
from app.ai.rag.chunk import tokens
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
DIM, BATCH = 1536, 100
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:batchEmbedContents"


class EmbedError(Exception):
    pass


def as_document(title: str, text: str) -> str:
    return f"title: {title or 'none'} | text: {text}"


def as_question(text: str) -> str:
    return f"task: search result | query: {text}"


def vector_text(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


async def embed(env: Env, texts: list[str], user_id: int | None = None) -> list[list[float]]:
    """One vector for each text, in the same order. Raises usage.NoBudget or EmbedError."""
    model, key = env.settings.AI_MODEL_EMBED, env.settings.GEMINI_API_KEY
    if not key:
        raise EmbedError("GEMINI_API_KEY is not set")
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        part = texts[i : i + BATCH]
        await usage.check_budget(env)
        body = {"requests": [{"model": f"models/{model}", "content": {"parts": [{"text": t}]}, "outputDimensionality": DIM} for t in part]}
        try:
            r = await env.http.post(URL.format(m=model), json=body, headers={"x-goog-api-key": key}, timeout=20)
        except Exception as e:  # the error's text could hold the address, never the key: that is in a header
            raise EmbedError(type(e).__name__) from e
        if r.status_code != 200:
            raise EmbedError(f"HTTP {r.status_code}")
        got = [x.get("values") or [] for x in r.json().get("embeddings", [])]
        if len(got) != len(part) or any(len(v) != DIM for v in got):
            raise EmbedError(f"asked for {len(part)} vectors of {DIM}, got {len(got)} of {len(got[0]) if got else 0}")
        n = sum(map(tokens, part))
        await usage.record(env, "embed", user_id=user_id, agent="search", model=model, input_tokens=n, usd=usage.cost(model, n))
        out += got
    return out
