"""The search in PostgreSQL: the app guide, roles, words, vectors, and the index with 50,000 pieces. Needs TEST_PG_URL (see conftest.py)."""

import asyncio
import os
import json
import time

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.ai import nav
from app.ai.rag import embed, ingest, search
from app.ai.rag.chunk import Chunk
from app.ai.rag.ingest import Document
from app.services import auth
from tests.ai.conftest import fake_google

TODAY = "2026-12-25"


async def find(env, q, collection="app_guide", role="ceo", on=TODAY):
    return await search.find(env, q, collection=collection, role=role, on=on)


async def run(env, sql, **p):
    async with env.db.sessions() as s, s.begin():
        r = await s.execute(text(sql), p)
        return r.all() if r.returns_rows else r.rowcount


async def test_the_guide_goes_in_once_and_only_changes_are_written_again(pg, monkeypatch):
    first = await ingest.ingest_app_guide(pg)
    assert first["written"] == len(ingest.app_guide()) and first["vectors"] >= first["written"]
    assert await ingest.ingest_app_guide(pg) == {"same": first["written"], "written": 0, "removed": 0, "vectors": 0}
    docs = ingest.app_guide()[1:]
    docs[0].title += "!"
    monkeypatch.setattr(ingest, "app_guide", lambda: docs)
    again = await ingest.ingest_app_guide(pg)
    assert (again["written"], again["removed"], again["vectors"]) == (1, 1, 1)


async def test_two_starts_at_once_do_not_mix(pg):
    a, b = await asyncio.gather(ingest.store(pg, "x", ingest.app_guide()), ingest.store(pg, "x", ingest.app_guide()))
    assert sorted([a["written"], b["written"]]) == [0, len(ingest.app_guide())]


async def test_without_google_words_still_find(pg):
    pg.settings.GEMINI_API_KEY = ""
    assert (await ingest.ingest_app_guide(pg))["vectors"] is None
    hits = await find(pg, "სად არის ინვენტარიზაციის ატვირთვა")
    assert "pricecheck.storage.stocktake" in [h.metadata["nav_id"] for h in hits[:3]]


async def test_the_manager_does_not_find_ceo_places(pg):
    await ingest.ingest_app_guide(pg)
    q = nav.places()["pricecheck.settings.users"].questions[0]
    assert "nav:pricecheck.settings.users" in [h.key for h in await find(pg, q)]
    assert "nav:pricecheck.settings.users" not in [h.key for h in await find(pg, q, role="manager")]


async def test_a_question_that_was_searched_is_not_sent_to_google_again(pg):
    await ingest.ingest_app_guide(pg)
    n = [0]

    def count(request):
        n[0] += 1
        return fake_google(request)

    pg.http = httpx.AsyncClient(transport=httpx.MockTransport(count))
    a, b = await find(pg, "სად ვნახო ვალები"), await find(pg, "სად ვნახო ვალები")
    assert n[0] == 1 and [h.id for h in a] == [h.id for h in b]


async def test_fewer_vectors_than_texts_is_an_error(pg):
    """This model joins several texts of one request into one vector. If Google ever does that here, we must notice."""
    pg.http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"embeddings": [{"values": [0.1] * 1536}]})))
    with pytest.raises(embed.EmbedError, match="asked for 2"):
        await embed.embed(pg, ["a", "b"])
    sent = []
    pg.http = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: (sent.append(r), fake_google(r))[1]))
    assert len(await embed.embed(pg, [f"text {i}" for i in range(150)])) == 150
    assert [len(json.loads(r.content)["requests"]) for r in sent] == [100, 50]
    assert all("test" not in str(r.url) and r.headers["x-goog-api-key"] == "test" for r in sent)


LAW = [Document("law_ka", "labour", "შრომის კოდექსი", [
    Chunk("სამუშაო დროის ხანგრძლივობა კვირაში ორმოცი საათია.", "თავი VI", "24", {"cut_before": False, "cut_after": True}),
    Chunk("ზეგანაკვეთური სამუშაო ანაზღაურდება გაზრდილი განაკვეთით.", "თავი VI", "24", {"cut_before": True, "cut_after": False}),
    Chunk("შვებულების ხანგრძლივობა წელიწადში ოცდაოთხი დღეა.", "თავი VII", "31")], ["ceo"])]


async def test_an_article_is_found_by_its_number_and_brings_its_other_half(pg):
    await ingest.store(pg, "law_ka", LAW)
    await ingest.add_vectors(pg)
    hits = await find(pg, "რას ამბობს მუხლი 24 ზეგანაკვეთურზე?", "law_ka")
    assert hits[0].article == "24"
    full = await search.with_neighbours(pg, hits[:1])
    assert [h.article for h in full] == ["24", "24"] and [h.ordinal for h in full] == [0, 1]
    assert await find(pg, "მუხლი 24", "law_ka", role="manager") == []


async def test_an_old_law_is_not_used_for_today(pg):
    await ingest.store(pg, "law_ka", LAW)
    await run(pg, "UPDATE ai_documents SET valid_to = '2026-06-30'")
    assert await find(pg, "შვებულების ხანგრძლივობა", "law_ka") == []
    assert await find(pg, "შვებულების ხანგრძლივობა", "law_ka", on="2026-05-01")


async def test_nothing_close_means_nothing(pg):
    await ingest.store(pg, "law_ka", LAW)
    await ingest.add_vectors(pg)
    assert await find(pg, "zebra xylophone quartz", "law_ka") == []


async def test_signs_in_a_question_do_not_break_the_search(pg):
    await ingest.ingest_app_guide(pg)
    for q in ("'; DROP TABLE ai_chunks; --", "a & | ! ( ) : * <->", "%_\\", "???", "🍕", "ვალი:* & !ხარჯი"):
        await find(pg, q)
    assert (await run(pg, "SELECT count(*) FROM ai_chunks"))[0][0] > 70


@pytest.mark.parametrize("sql", ["UPDATE ai_audit SET event = 'x'", "DELETE FROM ai_audit", "TRUNCATE ai_audit"])
async def test_the_audit_cannot_be_changed(pg, sql):
    from app.ai import actions

    await auth.set_password(pg, "ceo-password-1")
    await actions.propose(pg, await auth.active_user(pg, "ceo"), "task_create", {"title": "x"})
    with pytest.raises(DBAPIError, match="cannot be changed"):
        await run(pg, sql)
    assert (await run(pg, "SELECT event FROM ai_audit"))[0][0] == "proposed"


def test_a_talk_survives_a_restart(pg_url, tmp_path):
    """The graph's memory in PostgreSQL. psycopg needs the older kind of event loop on Windows, so this test starts its own."""
    from conftest import make_settings

    from app.ai.graph import fresh
    from app.ai.runtime import Assistant, _saver
    from app.core.env import make_env

    async def one_start(question):
        env = make_env(make_settings(tmp_path, DATABASE_URL=pg_url), http=httpx.AsyncClient(transport=httpx.MockTransport(fake_google)))
        saver, pool = await _saver(env)
        assert saver is not None
        a = Assistant(env, saver=saver, pool=pool)
        try:
            state = fresh(question=question, lang="ka", role="ceo", user_id=1, tab="", today=TODAY)
            out = await a.graph.ainvoke(state, {"configurable": {"thread_id": "t"}}, durability="exit")
            if question == "რეიტინგები":
                await a.forget(["t"])
                assert await saver.aget_tuple({"configurable": {"thread_id": "t"}}) is None
            return [m["text"] for m in out["history"] if m["role"] == "user"]
        finally:
            await a.close()
            await env.http.aclose()
            await env.db.close()

    def start(q):
        return asyncio.run(one_start(q), loop_factory=asyncio.SelectorEventLoop)

    assert start("ვალები") == ["ვალები"]
    assert start("რეიტინგები") == ["ვალები", "რეიტინგები"]


# 50,000 pieces take about five minutes: BIG_INDEX=1, before a hand-over and after any change to the index or the search
N, QUERIES = 50_000 if os.environ.get("BIG_INDEX") else 10_000, 100


async def test_with_many_pieces_the_index_is_used_and_finds_what_a_full_search_finds(pg):
    """At least 95% of the ten nearest, also when a filter leaves only a twentieth of the pieces.
    The vectors are made in the database: a subject, a side subject and noise, close to how real texts are spread."""
    async with pg.db.engine.connect() as c:
        async def do(sql, **p):
            return await c.execute(text(sql), p)

        started = time.monotonic()
        await do("SELECT setseed(0.42)")
        await do("""INSERT INTO ai_documents (collection, key, title, content_hash, roles)
                    SELECT CASE WHEN g % 20 = 0 THEN 'small' ELSE 'big' END, 'd' || g, 'd', 'h', '{ceo}' FROM generate_series(1, 500) g""")
        await do("""CREATE TEMP TABLE parts AS
                    SELECT g.id, (SELECT array_agg(random() - 0.5 + x.i * 0 + g.id * 0) FROM generate_series(1, 1536) x(i))::vector(1536) AS v
                    FROM generate_series(0, 2999) g(id)""")
        await do("CREATE UNIQUE INDEX ON parts (id)")
        await do("ANALYZE parts")
        index = (await do("SELECT pg_get_indexdef('ix_ai_chunks_embedding'::regclass)")).scalar_one()
        await do("DROP INDEX ix_ai_chunks_embedding")
        mix = "(a.v + b.v + n.v)"
        await do(f"""INSERT INTO ai_chunks (document_id, ordinal, content, token_count, content_hash, embedding, embedding_model)
                     SELECT d.id, g.i, 'x', 1, 'h', {mix}, 'gemini-embedding-2'
                     FROM (SELECT i, floor(random() * 300)::int AS a, 300 + floor(random() * 700)::int AS b, 1000 + floor(random() * 2000)::int AS n
                           FROM generate_series(1, {N}) i OFFSET 0) g
                     JOIN (SELECT id, row_number() OVER (ORDER BY id) AS k FROM ai_documents) d ON d.k = 1 + g.i % 500
                     JOIN parts a ON a.id = g.a JOIN parts b ON b.id = g.b JOIN parts n ON n.id = g.n""")
        print(f"\npieces made in {time.monotonic() - started:.0f} s")
        started = time.monotonic()
        await do("SET maintenance_work_mem = '800MB'")
        await do("SET max_parallel_maintenance_workers = 7")
        await do(index)
        print(f"index built in {time.monotonic() - started:.0f} s")
        await do("ANALYZE ai_chunks")
        await do("ANALYZE ai_documents")
        vectors = [r[0] for r in await do(f"""SELECT {mix}::text FROM generate_series(1, {QUERIES}) q
                                              JOIN parts a ON a.id = q * 7 % 300 JOIN parts b ON b.id = 300 + q * 11 % 700 JOIN parts n ON n.id = 1000 + q * 13 % 2000""")]
        await c.commit()
        from datetime import date

        async def nearest(v, collection, exact):
            for setting in search.INDEX_SETTINGS:
                await do(setting)
            # a small group is quicker (and exact) without the index, and PostgreSQL knows it: here the index must show what it can
            await do(f"SET LOCAL {'enable_indexscan' if exact else 'enable_sort'} = off")
            p = {"v": v, "collections": [collection], "keys": [], "only": "", "role": "ceo", "on": date.fromisoformat(TODAY), "model": "gemini-embedding-2", "max": 2}
            plan = "\n".join(r[0] for r in await do("EXPLAIN " + search.NEAR, **p))
            assert ("ix_ai_chunks_embedding" in plan) is not exact, plan
            ids = [r[0] for r in await do(search.NEAR, **p)]
            await c.rollback()
            return ids

        for collection in ("big", "small"):
            same, started = 0, time.monotonic()
            for v in vectors:
                fast, full = await nearest(v, collection, False), await nearest(v, collection, True)
                assert len(fast) == search.EACH
                same += len(set(fast[:10]) & set(full[:10]))
            assert same / (10 * QUERIES) >= 0.95, f"{collection}: {same / (10 * QUERIES):.1%}"
            print(f"{collection}: {same / (10 * QUERIES):.1%} in {time.monotonic() - started:.0f} s")
