"""How-to answers: written only from the guide's text."""

from app.ai.graph import clean, used_only
from app.ai.rag import search
from app.ai.rag.chunk import MOST, split_text, tokens
from tests.ai.conftest import ask, route

TEXT = "1. გახსენით „საწყობი“.\n2. დააჭირეთ „ინვენტარიზაციის ატვირთვა“."
P = [{"title_ka": "ინვენტარიზაცია", "title_en": "Stocktake", "nav_id": "pricecheck.storage.stocktake", "text": TEXT}]
Q = "როგორ გავაკეთო ინვენტარიზაცია თვის ბოლოს მარტომ?"


def _found(monkeypatch):
    async def find(env, question, **kw):
        return [search.Hit(1, "howto:stocktake", "ინვენტარიზაცია", "", None, TEXT, {**P[0], "language": "ka"}, 1.0, 50, 1, 0)]

    async def neighbours(env, hits, **kw):
        return hits

    monkeypatch.setattr(search, "find", find)
    monkeypatch.setattr(search, "with_neighbours", neighbours)


async def test_steps_come_with_their_source_and_the_place(people, script, monkeypatch):
    _found(monkeypatch)
    script.answers = [route("pricecheck.storage.stocktake", intent="how_to", navigate_now=False, standalone_question=Q), "1. გახსენით საწყობი [1]\n2. ატვირთეთ ფაილი [1][7]"]
    r = await ask(people[0], Q)
    assert r["text"] == "1. გახსენით საწყობი [1]\n2. ატვირთეთ ფაილი [1]"
    assert r["ids"] == ["pricecheck.storage.stocktake"] and "sources" in r["events"]
    assert (await ask(people[0], Q))["text"] == r["text"] and len(script.calls) == 2


async def test_how_with_written_steps_gives_the_steps_even_when_the_place_is_clear(people, script, monkeypatch):
    q = "როგორ ავტვირთო ინვენტარიზაციის ფაილი?"
    from app.ai import nav

    monkeypatch.setattr(nav, "direct", lambda question, role: nav.places()["pricecheck.storage.stocktake"])
    script.answers = [route("pricecheck.storage.stocktake", intent="how_to", standalone_question=q), "გახსენით საწყობი [1]"]

    async def nothing(env, question, **kw):
        return []

    monkeypatch.setattr(search, "find", nothing)
    assert (await ask(people[1], q))["now"] is True and len(script.answers) == 2  # no steps written: the place itself, without a model
    _found(monkeypatch)
    assert (await ask(people[0], q))["text"] == "გახსენით საწყობი [1]"


async def test_what_the_guide_does_not_describe_is_said_and_only_the_closest_place_is_offered(people, script, monkeypatch):
    _found(monkeypatch)
    script.answers = [route("pricecheck.storage.stocktake", intent="how_to", standalone_question=Q), "NONE"]
    r = await ask(people[0], Q)
    assert r["text"].startswith("ნაბიჯები გზამკვლევში არ წერია") and r["ids"] == ["pricecheck.storage.stocktake"] and r["now"] is False and "sources" not in r["events"]
    script.answers = [route(None, intent="how_to", standalone_question="სხვა"), "NONE"]
    r = await ask(people[0], "როგორ გავაკეთო სხვა რამე?")
    assert "არაფერი წერია" in r["text"] and r["ids"] == []


async def test_a_number_the_guide_does_not_have_is_not_shown(people, script, monkeypatch):
    _found(monkeypatch)
    script.answers = [route("pricecheck.storage.stocktake", intent="how_to", standalone_question=Q), "დათვალეთ 45 წუთში [1]"]
    r = await ask(people[0], Q)
    assert "45" not in r["text"] and r["text"].startswith("1. გახსენით")


def test_clean():
    assert clean("ნაბიჯი [1] და [3]", P) == "ნაბიჯი [1] და"
    assert clean("1. ერთი\n2. ორი\n3. სამი", P)
    assert clean("ღირს 12.50 ლარი", P) == ""


def test_only_the_sources_that_were_used_are_listed():
    assert used_only("ა [2]. ბ [2] გ [1]", ["one", "two", "three"]) == ("ა [1]. ბ [1] გ [2]", ["two", "one"])
    assert used_only("უნიშნო", ["one", "two"]) == ("უნიშნო", ["one"])


def test_long_texts_are_split_with_a_little_repeated():
    text = "# სათაური\n\n" + "\n".join(f"წინადადება ნომერი {i} საწყობის შესახებ, რომელიც საკმაოდ გრძელია." for i in range(120)) + "\n\n## მეორე\n\nმოკლე."
    parts = split_text(text)
    assert all(tokens(p.content) <= MOST for p in parts) and len(parts) > 3
    assert parts[-1].heading_path == "სათაური › მეორე" and parts[-1].content == "მოკლე."
    first, second = parts[0].content.split("\n"), parts[1].content.split("\n")
    assert first[-1] in second and not parts[0].metadata["cut_before"] and parts[0].metadata["cut_after"]
    joined = " ".join(p.content for p in parts)
    assert all(f"ნომერი {i} " in joined for i in range(120))


def test_one_very_long_line_is_cut_too():
    assert all(tokens(p.content) <= MOST for p in split_text("სიტყვა " * 3000))
