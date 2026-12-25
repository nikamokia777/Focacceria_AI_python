"""Puts the app guide into the database: every place of nav/registry.yaml and every how-to of knowledge/app/.

Runs by itself when the app starts with the assistant on. Only what changed is written and only new pieces get a vector, so most
starts cost nothing. By hand:  uv run python -m app.ai.rag.ingest
"""

import asyncio
import logging
import re
from dataclasses import dataclass

import yaml
from sqlalchemy import text

from app.ai import nav
from app.ai.cache import KNOWLEDGE, digest
from app.ai.rag.chunk import Chunk, split_text, tokens
from app.ai.rag.embed import EmbedError, as_document, embed, vector_text
from app.ai.usage import NoBudget
from app.core.env import Env

log = logging.getLogger("focacceria.ai")


@dataclass
class Document:
    collection: str
    key: str
    title: str
    chunks: list[Chunk]
    roles: list[str]
    language: str = "ka"

    def hash(self) -> str:
        return digest(self.title, self.language, self.roles, [(c.heading_path, c.article, c.content, c.metadata) for c in self.chunks])


def app_guide() -> list[Document]:
    docs = []
    for p in nav.places().values():
        body = "\n".join([f"{p.title.ka} / {p.title.en}", p.description.ka, p.description.en, *p.questions])
        docs.append(Document("app_guide", f"nav:{p.id}", p.title.ka, [Chunk(body, metadata={"nav_id": p.id})], list(p.roles), "both"))
    for f in sorted(KNOWLEDGE.glob("*.md")):
        _, head, body = f.read_text(encoding="utf-8").split("---\n", 2)
        meta = yaml.safe_load(head)
        chunks = split_text(body)
        for c in chunks:
            c.metadata.update(nav_id=meta["nav_id"], language="ka" if re.search(r"[\u10d0-\u10ff]", c.heading_path) else "en",
                              title_ka=meta["title_ka"], title_en=meta["title_en"])
        docs.append(Document("app_guide", f"howto:{f.stem}", meta["title_ka"], chunks, meta["roles"], "both"))
    return docs


async def store(env: Env, collection: str, docs: list[Document]) -> dict:
    """Writes the changed documents and removes the ones that are gone. The collection is locked, so two starts can't mix."""
    done = {"same": 0, "written": 0, "removed": 0}
    async with env.db.sessions() as s, s.begin():
        await s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": "ai_ingest:" + collection})
        old = dict((await s.execute(text("SELECT key, content_hash FROM ai_documents WHERE collection = :c"), {"c": collection})).all())
        for d in docs:
            h = d.hash()
            if old.pop(d.key, None) == h:
                done["same"] += 1
                continue
            await s.execute(text("DELETE FROM ai_documents WHERE collection = :c AND key = :k"), {"c": collection, "k": d.key})
            did = (await s.execute(text("INSERT INTO ai_documents (collection, key, title, language, content_hash, roles) VALUES (:c, :k, :t, :l, :h, :r) RETURNING id"),
                                   {"c": collection, "k": d.key, "t": d.title, "l": d.language, "h": h, "r": d.roles})).scalar_one()
            for i, c in enumerate(d.chunks):
                await s.execute(text("""INSERT INTO ai_chunks (document_id, ordinal, heading_path, article, content, token_count, content_hash, metadata)
                                        VALUES (:d, :i, :p, :a, :c, :n, :h, CAST(:m AS jsonb))"""),
                                {"d": did, "i": i, "p": c.heading_path, "a": c.article, "c": c.content, "n": tokens(c.content),
                                 "h": digest(d.title, c.heading_path, c.article, c.content), "m": _json(c.metadata)})
            done["written"] += 1
        for k in old:
            await s.execute(text("DELETE FROM ai_documents WHERE collection = :c AND key = :k"), {"c": collection, "k": k})
            done["removed"] += 1
    return done


def _json(x) -> str:
    import json

    return json.dumps(x, ensure_ascii=False)


async def add_vectors(env: Env) -> int:
    """For the pieces that have none yet, or one from another model (vectors of two models can't be compared)."""
    model, n = env.settings.AI_MODEL_EMBED, 0
    while True:
        async with env.db.sessions() as s:
            rows = (await s.execute(text("""SELECT c.id, d.title, c.heading_path, c.article, c.content FROM ai_chunks c JOIN ai_documents d ON d.id = c.document_id
                                            WHERE c.embedding IS NULL OR c.embedding_model IS DISTINCT FROM :m ORDER BY c.id LIMIT 100"""), {"m": model})).all()
        if not rows:
            return n
        texts = [as_document(r.title, "\n".join(filter(None, [r.heading_path, r.article, r.content]))) for r in rows]
        vectors = await embed(env, texts)
        async with env.db.sessions() as s, s.begin():
            await s.execute(text("UPDATE ai_chunks SET embedding = CAST(:v AS vector), embedding_model = :m WHERE id = :id"),
                            [{"v": vector_text(v), "m": model, "id": r.id} for r, v in zip(rows, vectors, strict=True)])
        n += len(rows)


async def ingest_app_guide(env: Env) -> dict:
    """Without a key or a budget the texts are still searched by their words; the vectors are added at a later start."""
    done = await store(env, "app_guide", app_guide())
    try:
        done["vectors"] = await add_vectors(env)
    except (EmbedError, NoBudget) as e:
        log.warning("app guide: no vectors yet (%s)", e or type(e).__name__)
        done["vectors"] = None
    log.info("app guide: %s", done)
    return done


async def _main() -> None:
    from app.core.config import get_settings
    from app.core.env import make_env

    env = make_env(get_settings())
    try:
        print(await ingest_app_guide(env))
    finally:
        await env.http.aclose()
        await env.db.close()


if __name__ == "__main__":
    asyncio.run(_main())
