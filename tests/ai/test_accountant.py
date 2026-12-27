"""The Accountant: the laws, the citation check, its papers and cards, and two specialists on one question. The models are made up, the laws are real."""

import json

import httpx
import pytest

from app.ai import actions, check, evals_sample, specialist
from app.ai.llm import ModelsDown
from app.ai.rag import ingest, law, search
from app.ai.rag.chunk import tokens
from app.ai.specialist import Person, built
from app.ai.tools.documents import doc_ref
from app.services import auth, docs, waybills
from app.services.company import load_company
from app.tools import law_import
from tests.ai.conftest import ask, fake_google, route
from tests.ai.test_finance import MANAGER, look
from tests.ai.test_llm import failure

TAX = law.by_key("1043717-249")
CONFIRM = "სანამ იმოქმედებთ, დაადასტურეთ ბუღალტერთან."


# ── the texts of the laws ────────────────────────────────────────────────────
def test_the_laws_are_complete_and_every_piece_is_of_one_article():
    count = {}
    for x in law.laws():
        assert x.url.startswith("https://matsne.gov.ge/") and x.valid_from <= x.checked and x.body.count("\n### ") > 30
        pieces = law.chunks(x)
        count[x.title_en] = len({c.article for c in pieces})
        assert all(c.article and tokens(c.content) <= 800 for c in pieces)
        for part in x.body.split("\n### ")[1:]:  # an article without a piece was removed from the law, and the law says so
            assert part.split()[1].rstrip(".") in {c.article for c in pieces} or "ამოღებულია" in part or "ძალადაკარგულია" in part, part[:80]
    assert set(count) == {"Tax Code", "Labour Code", "Law on Funded Pensions", "Law on Accounting, Reporting and Audit"}
    by = {c.article for c in law.chunks(TAX)}
    assert {"98", "98¹", "133²", "95³"} <= by and "1332" not in by


def test_an_article_cut_in_pieces_keeps_its_list_together():
    points = [f"{x}) " + "სიტყვა " * 60 + ";" for x in "აბგდევზთიკ"]
    pieces = law.article_chunks("7", "მუხლი 7", ["1. აკრძალულია:", *points, "2. მოკლე წესი.", "3. (ამოღებულია – 08.11.2011, №5202)."])
    assert len(pieces) > 2 and all(p.content.startswith("1. აკრძალულია:") for p in pieces[:-1])
    assert "2. მოკლე წესი." in pieces[-1].content and not any("ამოღებულია" in p.content for p in pieces)
    assert pieces[0].metadata["cut_after"] and pieces[0].metadata["part"] == f"1/{len(pieces)}"


def test_a_text_that_is_printed_before_it_is_in_force():
    t = "განაკვეთია 5 პროცენტი. (ამოქმედდეს 2027 წლის 1 იანვრიდან)"
    assert law.later(t, "2026-12-27") and not law.later(t, "2027-01-01")


def test_the_importer_keeps_raised_numbers_and_drops_the_notes_of_changes():
    lines = ["კარი I. ზოგადი ნაწილი", "", "მუხლი 5. ვადა", "", "1. ვადა არის 10 დღე და", "გრძელდება შემდეგ სტრიქონზე.", "https://www.matsne.gov.ge 12",
             "საქართველოს 2024 წლის 27 ივნისის კანონი №4285 – ვებგვერდი, 01.07.2024წ.", "", "მუხლი 5¹. სხვა ვადა", "", "1. 20 დღე.", "", "საქართველოს პრეზიდენტი", "ვინმე"]
    body, found = law_import.structure(lines)
    assert body == ["# კარი I. ზოგადი ნაწილი", "### მუხლი 5. ვადა", "1. ვადა არის 10 დღე და გრძელდება შემდეგ სტრიქონზე.", "### მუხლი 5¹. სხვა ვადა", "1. 20 დღე."]
    assert found["articles"] == ["5", "5¹"] and found["dates"] == {"5": "2024-06-27"}


# ── every article, rate and deadline beside its source ───────────────────────
LAWS = {1: {"article": "166", "text": "დღგ-ის განაკვეთია 18 პროცენტი."}, 2: {"article": "168", "text": "1. არაუგვიანეს მომდევნო თვის 15 რიცხვისა, 62-ე მუხლის შესაბამისად"}}
DATA = check.Known("profit 5979.15", "2026-12-27")


@pytest.mark.parametrize("line, bad", [
    ("დღგ არის 18% (166-ე მუხლი) [1]", []),
    ("დღგ არის 18% (166-ე მუხლი)", ["166-ე მუხლ", "18"]),  # no source
    ("დღგ არის 18% [2]", ["18"]),  # the source beside it says something else
    ("168-ე მუხლით 15 რიცხვამდე [2]", []),
    ("62-ე მუხლით [2]", []),  # named by the cited passage
    ("168¹ მუხლით [2]", ["168¹ მუხლ"]),  # another article than 168
    ("Article 166 says 18 [1]", []),
    ("მოგება 5979.15 ₾", []),  # the restaurant's own number needs no law
])
def test_what_a_line_says_about_a_law_needs_its_source(line, bad):
    assert check.uncited(line, LAWS, DATA) == bad


def test_a_line_without_a_marker_gets_the_one_that_is_cited_below():
    text = "დღგ არის **18%**:\n- 166-ე მუხლი [1]\nმოგება 5979.15 ₾"
    assert check.mark(text, LAWS, DATA) == "დღგ არის **18%** [1]:\n- 166-ე მუხლი [1]\nმოგება 5979.15 ₾"
    alone = "დღგ არის 18%"  # nothing is cited: it stays wrong
    assert check.mark(alone, LAWS, DATA) == alone and check.uncited(alone, LAWS, DATA)


# ── its papers and cards, on the made-up restaurant ──────────────────────────
@pytest.fixture
async def shop(small):
    for k, v in evals_sample.settings().items():
        setattr(small.settings, k, v)
    await evals_sample.fill(small)
    return small


@pytest.fixture
async def ai(shop):
    return shop


async def test_the_papers_for_the_accountant(shop):
    out, _ = await look(shop, "documents_list", only_unsent=True, app="glovo")
    assert {d["app"] for d in out["data"]["list"]} == {"Glovo"} and all(d["state"] != "sent" for d in out["data"]["list"])
    assert "sample.test" not in str(out)  # nobody's address goes to a model
    out, _ = await look(shop, "waybills_month")
    m = (await waybills.load_waybills(shop))["months"]["2026-12"]
    assert out["data"]["confirmed"]["amount"] == round(sum(v[1] for v in m["s"].values()), 2) and any("VAT" in w for w in out["warnings"])
    assert not any(tin in str(out) for tin in m["s"])
    out, _ = await look(shop, "waybills_month", month="2019-01")
    assert not out["ok"] and "2019-01" in out["reason"]


async def unsent(env):
    sent = await docs.load_sent(env)
    return next(d for d in (await docs.load_index(env))["items"] if d["id"] not in sent)


async def sending(env, monkeypatch, ok=True):
    """A card for one document, and a Gmail that only writes down what it was asked."""
    d, asked = await unsent(env), []

    async def send_one(env_, mid, pre=None):
        asked.append(mid)
        return {"ok": True} if ok else {"error": "send_failed"}

    monkeypatch.setattr(docs, "send_one", send_one)
    out, r = await look(env, "propose_send_documents", refs=[doc_ref(d["id"])])
    assert out["ok"], out
    return d, r.action, asked


async def test_documents_are_sent_only_after_a_click_and_only_to_the_address_of_the_app(shop, people, monkeypatch):
    d, card, asked = await sending(shop, monkeypatch)
    assert asked == [] and card["rows"][0]["after"] == "accountant@sample.test"
    assert (await people[1].post(f"/api/assistant/actions/{card['id']}/approve")).status_code == 403 and asked == []
    r = await people[0].post(f"/api/assistant/actions/{card['id']}/approve")
    assert r.json()["action"]["status"] == "done" and asked == [d["id"]]
    await people[0].post(f"/api/assistant/actions/{card['id']}/approve")
    assert asked == [d["id"]]  # a second click sends nothing


async def test_another_recipient_or_a_document_sent_meanwhile_stops_the_card(shop, people, monkeypatch):
    d, card, asked = await sending(shop, monkeypatch)
    st = await shop.kv.get(docs.SEND_KEY, "json")
    await shop.kv.put(docs.SEND_KEY, {**st, "to": ["other@sample.test"]})
    r = await people[0].post(f"/api/assistant/actions/{card['id']}/approve")
    assert r.json()["action"]["status"] == "failed" and asked == []
    await shop.kv.put(docs.SENT_KEY, {**(await shop.kv.get(docs.SENT_KEY, "json")), d["id"]: {"at": "2026-12-25T10:00:00.000Z", "to": ["x@sample.test"]}})
    out, _ = await look(shop, "propose_send_documents", refs=[doc_ref(d["id"])])
    assert not out["ok"] and "already sent" in out["reason"]


async def test_a_letter_that_did_not_go_is_not_called_sent(shop, people, monkeypatch):
    _, card, asked = await sending(shop, monkeypatch, ok=False)
    r = await people[0].post(f"/api/assistant/actions/{card['id']}/approve")
    assert r.json()["action"]["status"] == "failed" and len(asked) == 1


async def test_the_model_cannot_give_an_address(shop):
    with pytest.raises(ValueError):
        await actions.propose(shop, await auth.active_user(shop, "ceo"), "docs_send", {"ids": ["a"], "to": ["thief@sample.test"]})


async def test_the_category_is_asked_for_until_the_ceo_approves_it(shop, people, script):
    assert (await load_company(shop))["category"] == ""
    out, r = await look(shop, "propose_company_category", category="IV")
    assert out["ok"] and (await load_company(shop))["category"] == ""
    await people[0].post(f"/api/assistant/actions/{r.action['id']}/approve")
    assert (await load_company(shop))["category"] == "IV"
    script.answers = [accountant("IV კატეგორია ვართ", intent="action"), [("propose_company_category", {"category": "III"})], "ბარათი დამტკიცებას ელოდება."]
    r = await ask(people[0], "IV კატეგორია ვართ")
    assert [a["type"] for a in r["actions"]] == ["company_category"] and script.bound[-1]["choice"] == "none"  # a card is made: no more lookups
    script.answers = [accountant("დაუდასტურებელი ზედნადებები?"), [("waybills_month", {})], "არ ვიცი."]
    await ask(people[0], "დაუდასტურებელი ზედნადებები?")
    assert "size category of the accounting law: IV" in str(script.calls[-1]["messages"][1].content)


# ── two specialists on one question ──────────────────────────────────────────
BOTH = "რა მარჟა აქვს სენდვიჩს და რამდენი ზედნადებია დასადასტურებელი?"
MARGIN, PAPERS, JOINED = "მარჟა 31.9% [1]", "დაუდასტურებელი 0 [1]", "მარჟა 31.9% [1], დაუდასტურებელი 0 [2]"


def accountant(q=BOTH, agents=("accountant",), **over):
    return route(**{"standalone_question": q, "intent": "data", "agents": list(agents), "navigate_now": False, **over})


async def run_two(env, monkeypatch, fail=()):
    """The graph with specialists that answer at once."""
    async def run(env_, models, agent, *, question, lang, talk, user, others=()):
        if agent.name in fail:
            raise fail[agent.name]
        nav = {"finance": "dashboard.menu", "accountant": "dashboard.debts"}[agent.name]
        text, data = {"finance": (MARGIN, "31.9"), "accountant": (PAPERS, '"waybills": 0')}[agent.name]
        assert others == tuple({"finance", "accountant"} - {agent.name})
        return specialist.Finding(text, [{"label_ka": nav, "label_en": nav, "nav_id": nav}], keep=True, data=[data], closing=CONFIRM if agent.name == "accountant" else "")
    monkeypatch.setattr(specialist, "run", run)


async def test_two_answers_become_one(shop, people, script, monkeypatch):
    await run_two(shop, monkeypatch)
    script.answers = [accountant(agents=("finance", "accountant")), JOINED]
    r = await ask(people[0], BOTH)
    assert r["text"] == f"{JOINED}\n\n{CONFIRM}" and [s["nav_id"] for s in r["sources"]] == ["dashboard.menu", "dashboard.debts"]
    assert "[2]" in str(script.calls[-1]["messages"][-1].content)  # the second one's source got a new number
    await ask(people[0], BOTH)
    assert len(script.calls) == 2  # saved


async def test_a_changed_number_or_no_model_shows_both_answers_as_they_were(shop, people, script, monkeypatch):
    await run_two(shop, monkeypatch)
    script.answers = [accountant(agents=("finance", "accountant")), "მარჟა 97.3% [1]"]
    r = await ask(people[0], BOTH)
    assert "97.3" not in r["text"] and MARGIN in r["text"] and "დაუდასტურებელი 0 [2]" in r["text"] and "**ბუღალტერია**" in r["text"]


async def test_an_answer_from_a_law_has_a_link_and_no_button(shop, people, script, monkeypatch):
    async def run(*a, **kw):
        return specialist.Finding("დღგ არის 18% [1]", [{"label_ka": "x", "label_en": "x", "url": TAX.url, "article": "166"}], keep=True, closing=CONFIRM)

    monkeypatch.setattr(specialist, "run", run)
    script.answers = [accountant("რა არის დღგ?", nav_id="dashboard.fixed")]
    r = await ask(people[0], "რა არის დღგ?")
    assert r["ids"] == [] and r["sources"][0]["url"] == TAX.url and r["text"].endswith(CONFIRM)


async def test_when_one_fails_the_other_still_answers_and_it_is_said(shop, people, script, monkeypatch):
    await run_two(shop, monkeypatch, fail={"finance": ModelsDown("x")})
    script.answers = [accountant(agents=("finance", "accountant"))] * 2
    r = await ask(people[0], BOTH)
    assert r["text"] == f"{PAPERS}\n\nეს ნაწილი აკლია, ახლა ვერ მოვამზადე: ფინანსები.\n\n{CONFIRM}"
    await ask(people[0], BOTH)
    assert len(script.calls) == 2  # half an answer is not saved


async def test_a_question_for_the_lawyer_goes_to_the_accountant_until_there_is_one(shop, people, script):
    q = "რამდენი დღე შვებულება ეკუთვნის?"
    script.answers = [accountant(q, ("lawyer",)), [("waybills_month", {})], "არ ვიცი.", accountant(q, ("lawyer",))]
    assert "არ ვიცი." in (await ask(people[0], q))["text"] and len(script.calls) == 3
    assert "არ ვიცი." not in (await ask(people[1], q))["text"] and len(script.calls) == 4  # not for the manager


# ── the search in the laws: PostgreSQL ───────────────────────────────────────
@pytest.fixture
async def books(pg, monkeypatch):
    monkeypatch.setattr(ingest, "PAUSE", 0)
    some = {"166", "167", "168", "98", "98¹", "133²", "286"}
    monkeypatch.setattr(ingest, "law_books", lambda c, whole=ingest.law_books: [ingest.Document(d.collection, d.key, d.title, [x for x in d.chunks if d.key != TAX.key or x.article in some][:60],
                        d.roles, url=d.url, version=d.version, valid_from=d.valid_from, valid_to=d.valid_to) for d in whole(c)])
    await ingest.ingest_all(pg)
    return pg


async def test_a_rule_is_found_with_its_article_and_version(books):
    out, r = await look(books, "search_rules", query="დღგ-ის განაკვეთი", document="tax_code")
    p = next(p for p in out["data"]["passages"] if p["article"] == "166")
    assert "18 პროცენტი" in p["text"] and p["version_of"] == TAX.valid_from
    s = next(s for s in r.passages if s["article"] == "166")
    assert s["url"] == TAX.url and "მუხლი 166" in s["label_ka"] and ".".join(reversed(TAX.valid_from.split("-"))) in s["label_ka"]
    assert len(out["data"]["passages"]) <= 5
    for number in ("133²", "133^2"):
        out, _ = await look(books, "search_rules", query="x y", document="tax_code", article=number)
        assert {p["article"] for p in out["data"]["passages"]} == {"133²"}
    out, _ = await look(books, "search_rules", query="ვადა", document="tax_code", article="999")
    assert not out["ok"] and "999" in out["reason"]
    out, _ = await look(books, "search_rules", MANAGER, query="დღგ-ის განაკვეთი")
    assert out == {"ok": False, "reason": "access denied: this is only for the CEO"}


async def test_an_earlier_date_says_what_is_not_known(books):
    number, changed = next((a, d) for a, d in TAX.changed.items() if a in {"166", "168", "98", "286"} and d > "2015-01-01")
    out, _ = await look(books, "search_rules", query="ვადა განაკვეთი", document="tax_code", article=number, on_date="2015-01-01")
    assert any(f"Article {number} was changed on {changed}" in w for w in out["warnings"])


async def test_a_new_version_takes_over_on_its_day_and_costs_only_its_changes(books, monkeypatch):
    old = ingest.law_books("law")
    tax = next(d for d in old if d.key == TAX.key)
    i = next(i for i, c in enumerate(tax.chunks) if c.article == "166")
    chunks = [*tax.chunks]
    chunks[i] = type(chunks[i])("დღგ-ის განაკვეთია 77 პროცენტი.", chunks[i].heading_path, "166", dict(chunks[i].metadata))
    new = ingest.Document("law", "1043717-250", tax.title, chunks, tax.roles, url=tax.url, version="250", valid_from="2026-12-20", valid_to=None)
    tax.valid_to = "2026-12-19"
    n = [0]

    def count(request):
        n[0] += len(json.loads(request.content)["requests"])
        return fake_google(request)

    books.http = httpx.AsyncClient(transport=httpx.MockTransport(count))
    await ingest.store(books, "law", [*old, new])
    await ingest.add_vectors(books)

    async def rate(on):
        return next(h.content for h in await search.article(books, "166", keys=[TAX.key, "1043717-250"], role="ceo", on=on))

    assert "77" in await rate("2026-12-27") and "18" in await rate("2026-12-18") and n[0] <= 2


async def test_a_whole_answer_from_the_law(books, script, monkeypatch):
    q = "რამდენი პროცენტია დღგ?"
    said = []
    monkeypatch.setattr(specialist, "get_stream_writer", lambda: said.append)
    call = [("search_rules", {"query": "დღგ-ის განაკვეთი", "document": "tax_code", "article": "166"})]
    run = lambda: specialist.run(books, books.ai.models, built()["accountant"], question=q, lang="ka", talk=[], user=Person(1, "ceo"))  # noqa: E731
    script.answers = [call, "დღგ არის 18% (საგადასახადო კოდექსის 166-ე მუხლი) [1]."]
    f = await run()
    assert f.keep and f.closing == CONFIRM and f.sources[0]["url"] == TAX.url and "nav_id" not in f.sources[0]
    script.answers = [call, "დღგ არის 20% [1].", "დღგ არის 18%."]  # a rate from memory, then no source: the articles are shown instead
    f = await run()
    assert "20" not in f.text and "მუხლი 166" in f.text and "[1]" in f.text and not f.keep
    script.answers = [call, *[failure(503)] * 6]
    assert "მუხლი 166" in (await run()).text
