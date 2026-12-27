"""Finding the pieces of text that answer a question. Three searches at once: by meaning (vectors, HNSW index), by words, and by
similar letters (Georgian has many word endings, and PostgreSQL doesn't know them). Their lists are joined by rank (RRF).

Only for texts. Debts, prices and stock never come from here: they come from the tools.
"""

import re
from dataclasses import dataclass

from sqlalchemy import text

from app.ai import cache
from app.ai.rag.embed import EmbedError, as_question, embed, vector_text
from app.ai.usage import NoBudget
from app.core.env import Env

EACH, BEST, MOST_TOKENS = 20, 5, 3000
RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹"
ARTICLE = re.compile(rf"მუხლი\s*(\d+[{RAISED}]*)|(\d+[{RAISED}]*)-?ე?\s+მუხლი|article\s+(\d+[{RAISED}]*)")
RRF = 60  # the usual constant: how fast a lower place loses its worth
MAX_DISTANCE = 0.55  # cosine distance; farther than this is about something else
MIN_LETTERS = 0.45  # word_similarity, 0 … 1
WEEK = 7 * 24 * 3600
INDEX_SETTINGS = ("SET LOCAL hnsw.ef_search = 200", "SET LOCAL hnsw.iterative_scan = relaxed_order")

ALLOWED = """d.collection = ANY(:collections) AND (cardinality(CAST(:keys AS text[])) = 0 OR d.key = ANY(CAST(:keys AS text[])))
    AND (CAST(:only AS text) = '' OR c.article = :only) AND d.status = 'active' AND :role = ANY(d.roles)
    AND (d.valid_from IS NULL OR d.valid_from <= :on) AND (d.valid_to IS NULL OR d.valid_to >= :on)"""
JOIN = "FROM ai_chunks c JOIN ai_documents d ON d.id = c.document_id WHERE"
# the distance limit stays outside: inside, the index would go on looking through everything for pieces that aren't there
NEAR = f"""WITH near AS MATERIALIZED (
    SELECT c.id, c.embedding <=> CAST(:v AS vector) AS far {JOIN} c.embedding_model = :model AND {ALLOWED}
    ORDER BY c.embedding <=> CAST(:v AS vector) LIMIT {EACH})
SELECT id FROM near WHERE far <= :max ORDER BY far"""


@dataclass
class Hit:
    id: int
    key: str
    title: str
    heading_path: str
    article: str | None
    content: str
    metadata: dict
    score: float
    tokens: int
    document_id: int
    ordinal: int


async def _vector(env: Env, question: str, user_id) -> str | None:
    try:
        return vector_text((await embed(env, [as_question(question)], user_id))[0])
    except (EmbedError, NoBudget):
        return None  # the other two searches still work


def _words(question: str) -> str:
    """Any of the words may match; the more of them, the better the place."""
    return " | ".join(dict.fromkeys(w for w in re.findall(r"\w+", question.lower()) if len(w) > 2))


async def _ranks(env: Env, question: str, p: dict, vector: str | None) -> list[tuple[int, float]]:
    lists: list[list[int]] = []
    async with env.db.sessions() as s, s.begin():
        # the filters are applied while walking the index: without this, few results could be left after them
        for setting in INDEX_SETTINGS:
            await s.execute(text(setting))
        named = ARTICLE.search(question.lower())
        if named:
            number = next(g for g in named.groups() if g)
            exact = [r.id for r in await s.execute(text(f"SELECT c.id {JOIN} c.article = :a AND {ALLOWED} ORDER BY c.document_id, c.ordinal LIMIT {EACH}"), {**p, "a": number})]
            lists += [exact, exact]  # counts double: the person named it
        if vector:
            near = await s.execute(text(NEAR), {**p, "v": vector, "model": env.settings.AI_MODEL_EMBED, "max": MAX_DISTANCE})
            lists.append([r.id for r in near])
        if words := _words(question):
            lists.append([r.id for r in await s.execute(text(f"""
                SELECT c.id {JOIN} c.tsv @@ to_tsquery('simple', :w) AND {ALLOWED}
                ORDER BY ts_rank_cd(c.tsv, to_tsquery('simple', :w)) DESC, c.id LIMIT {EACH}"""), {**p, "w": words})])
        await s.execute(text(f"SET LOCAL pg_trgm.word_similarity_threshold = {MIN_LETTERS}"))
        lists.append([r.id for r in await s.execute(text(f"""
            SELECT c.id {JOIN} :q <% c.content AND {ALLOWED} ORDER BY :q <<-> c.content, c.id LIMIT {EACH}"""), {**p, "q": question})])
    total: dict[int, float] = {}
    for ids in lists:
        for place, i in enumerate(ids):
            total[i] = total.get(i, 0) + 1 / (RRF + place + 1)
    return sorted(total.items(), key=lambda x: -x[1])


async def _load(env: Env, ids: list[int]) -> dict[int, Hit]:
    async with env.db.sessions() as s:
        rows = await s.execute(text("""SELECT c.id, d.key, d.title, c.heading_path, c.article, c.content, c.metadata, c.token_count, c.document_id, c.ordinal
                                       FROM ai_chunks c JOIN ai_documents d ON d.id = c.document_id WHERE c.id = ANY(:ids)"""), {"ids": ids})
        return {r.id: Hit(r.id, r.key, r.title, r.heading_path, r.article, r.content, r.metadata, 0.0, r.token_count, r.document_id, r.ordinal) for r in rows}


async def find(env: Env, question: str, *, collection: str | tuple[str, ...], role: str, on: str, user_id: int | None = None, n: int = EACH, keys: list[str] | None = None, article: str = "") -> list[Hit]:
    """The best pieces, the closest first. Nothing close enough → an empty list. on: the date a law must be in force; keys and article: only in these."""
    if not env.db.is_postgres:
        return []
    from datetime import date

    collections = [collection] if isinstance(collection, str) else list(collection)
    async with env.db.sessions() as s:
        version = (await s.execute(text("SELECT count(*) || '-' || coalesce(max(id), 0) FROM ai_documents WHERE collection = ANY(:c)"), {"c": collections})).scalar_one()
    k = cache.digest("find", question, collections, keys, article, role, on, version, env.settings.AI_MODEL_EMBED)
    saved = await cache.get(env, k)
    if saved is None:
        vector = await _vector(env, question, user_id)
        ranks = await _ranks(env, question, {"collections": collections, "keys": keys or [], "only": article, "role": role, "on": date.fromisoformat(on)}, vector)
        saved = {"ranks": [[i, x] for i, x in ranks]}
        if vector:  # without the search by meaning the result is weaker: try again next time
            await cache.put(env, k, saved, seconds=WEEK)
    ranks = saved["ranks"][:n]
    loaded = await _load(env, [i for i, _ in ranks])
    out = []
    for i, x in ranks:
        if i in loaded:
            loaded[i].score = x
            out.append(loaded[i])
    return out


async def article(env: Env, number: str, *, keys: list[str], role: str, on: str) -> list[Hit]:
    """All pieces of one article, in order."""
    from datetime import date

    if not env.db.is_postgres:
        return []
    async with env.db.sessions() as s:
        ids = list((await s.execute(text(f"SELECT c.id {JOIN} c.article = :a AND {ALLOWED} ORDER BY c.document_id, c.ordinal"),
                                    {"a": number, "collections": ["law", "accounting"], "keys": keys, "only": number, "role": role, "on": date.fromisoformat(on)})).scalars())
    loaded = await _load(env, ids)
    return [loaded[i] for i in ids]


async def with_neighbours(env: Env, hits: list[Hit], most: int = BEST, most_tokens: int = MOST_TOKENS) -> list[Hit]:
    """What a model gets: at most 5 pieces and 3,000 tokens. A piece cut in the middle brings its neighbours from the same article."""
    async with env.db.sessions() as s:
        out: list[Hit] = []
        for h in hits:
            want = [h.ordinal - 1] * bool(h.metadata.get("cut_before")) + [h.ordinal] + [h.ordinal + 1] * bool(h.metadata.get("cut_after"))
            ids = [h.id]
            if len(want) > 1:
                ids = list((await s.execute(text("""SELECT id FROM ai_chunks WHERE document_id = :d AND ordinal = ANY(:o) AND heading_path = :p
                                                    AND article IS NOT DISTINCT FROM :a ORDER BY ordinal"""),
                                            {"d": h.document_id, "o": want, "p": h.heading_path, "a": h.article})).scalars())
            have = {x.id for x in out}
            more = await _load(env, [i for i in ids if i not in have])
            for x in sorted(more.values(), key=lambda x: (x.id != h.id, x.ordinal)):  # the found piece itself first
                if len(out) < most and sum(o.tokens for o in out) + x.tokens <= most_tokens:
                    out.append(x)
    order: dict[int, int] = {}
    for x in out:
        order.setdefault(x.document_id, len(order))
    return sorted(out, key=lambda x: (order[x.document_id], x.ordinal))
