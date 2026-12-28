"""The Lawyer, the contracts and Marketing on the made-up restaurant with made-up models."""

import json
import zipfile

import pytest

from app.ai import actions, evals_sample, tools
from app.ai.check import Known, other_language, wrong
from app.ai.specialist import Person
from app.services import auth, contracts
from app.services.company import load_company
from app.tools.contract_import import text_of
from tests.ai.conftest import ask, route

CEO, MANAGER = Person(1, "ceo"), Person(2, "manager")


@pytest.fixture
async def shop(small, monkeypatch):
    for k, v in evals_sample.settings().items():
        setattr(small.settings, k, v)
    evals_sample.instead_of_syrve(monkeypatch.setattr)
    await evals_sample.fill(small)
    return small


@pytest.fixture
async def ai(shop):
    return shop


async def look(env, tool, user=CEO, /, **args):
    out, r = await tools.call(env, tools.by_name()[tool], args, user)
    assert out["ok"], out
    return out["data"], r


async def why_not(env, tool, user=CEO, /, **args):
    out, _ = await tools.call(env, tools.by_name()[tool], args, user)
    assert not out["ok"], out
    return out["reason"]


# ── contracts ────────────────────────────────────────────────────────────────
def test_a_contract_is_cut_into_clauses():
    c = {x["n"]: x["text"] for x in contracts.clauses(evals_sample.RENT)}
    assert list(c) == ["", "1", "1.1", "2", "2.1", "2.2", "3", "3.1", "3.2", "3.3", "4", "4.1", "4.2", "5", "5.1", "5.2"] and "31.12.2027" in c["2.1"]
    assert [x["n"] for x in contracts.clauses("მუხლი 7. ვადა\n2026 წლის 1 მაისიდან\n120 კვ.მ ფართი\nArticle 8 Term")] == ["7", "8"]  # a year or an amount is no clause


async def test_a_clause_by_subject_by_number_and_the_whole(shop, monkeypatch):
    from app.ai.tools import legal

    d, _ = await look(shop, "contract_text", contract="იჯარის", about="შეწყვეტა")
    assert "4.1" in [x["clause"] for x in d["found"]] and len(d["found"]) <= legal.BEST
    d, _ = await look(shop, "contract_text", contract="იჯარის", about="ვადა")
    assert {"2", "2.1", "2.2"} <= {x["clause"] for x in d["found"]}  # „ვადა“ stands only in the heading of 2.1
    d, _ = await look(shop, "contract_text", contract="იჯარის ხელშეკრულება", clause="3")
    assert [x["clause"] for x in d["found"]] == ["3", "3.1", "3.2", "3.3"]
    monkeypatch.setattr(legal, "PART", 120)
    first, _ = await look(shop, "contract_text", contract="იჯარის ხელშეკრულება")
    every = [x["clause"] for n in range(1, first["parts_in_all"] + 1) for x in (await look(shop, "contract_text", contract="იჯარის ხელშეკრულება", part=n))[0]["found"]]
    assert first["parts_in_all"] > 1 and len(every) == first["clauses_in_all"]
    assert "say which contract" in await why_not(shop, "contract_text") and "no clause 9" in await why_not(shop, "contract_text", contract="იჯარის ხელშეკრულება", clause="9")


async def test_contracts_are_only_for_the_ceo_and_hold_no_private_numbers(shop):
    for t in ("contracts_list", "contract_text"):
        assert "only for the CEO" in await why_not(shop, t, MANAGER)
    texts = json.dumps([(await look(shop, "contract_text", contract=c))[0] for c in ("იჯარის ხელშეკრულება", "შრომითი ხელშეკრულება, მზარეული")])
    assert not any(x in texts for x in ("01000000001", "GE00TB", "400000999"))


async def test_a_newer_text_replaces_the_old_one_and_it_can_be_removed(small):
    await contracts.save_contract(small, "იჯარა", "1. ვადა ერთი წელი. " * 10)
    await contracts.save_contract(small, " იჯარა ", "1. ვადა ორი წელი. " * 10)
    [c] = (await contracts.load_contracts(small)).values()
    assert "ორი" in c["clauses"][0]["text"] and await contracts.remove_contract(small, "იჯარა") and not await contracts.load_contracts(small)
    assert "no contract is saved" in await why_not(small, "contracts_list")
    with pytest.raises(ValueError):
        await contracts.save_contract(small, "სურათი", "")


def test_a_word_file_is_read(tmp_path):
    f = tmp_path / "c.docx"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:p><w:r><w:t>1. ვადა &amp; ქირა</w:t></w:r></w:p><w:p><w:r><w:t>2. </w:t></w:r><w:r><w:t>სხვა</w:t></w:r></w:p></w:document>")
    assert text_of(f) == "1. ვადა & ქირა\n2. სხვა\n"


def test_the_days_of_a_contract_are_known():
    k = Known("მოქმედებს 2024 წლის 1 იანვრიდან 31.12.2027-ის ჩათვლით")
    assert wrong("31.12.2027, 2027 წლის 31 დეკემბერი, 01.01.2024", k) == [] and wrong("30.12.2027", k)


async def test_the_lawyer_answers_and_python_adds_who_confirms(people, script):
    q = "როდის მთავრდება იჯარა?"
    r_ = route(standalone_question=q, intent="legal", agents=["lawyer"], navigate_now=False)
    script.answers = [r_, [("contract_text", {"contract": "იჯარის ხელშეკრულება", "about": "ვადა"})], "იჯარა მთავრდება **31.12.2027**-ს, პუნქტი 2.1 [1]."]
    r = await ask(people[0], q)
    assert "31.12.2027" in r["text"] and "იურისტთან" in r["text"]
    script.answers = [r_]
    assert "დირექტორ" in (await ask(people[1], q))["text"]


async def test_a_law_that_is_not_saved_is_named_not_guessed(shop):
    assert "not saved in the app yet" in await why_not(shop, "search_rules", query="ჰიგიენა", document="food_hygiene_rules")


# ── marketing ────────────────────────────────────────────────────────────────
async def test_what_an_offer_costs(shop):
    m, _ = await look(shop, "menu_margins", MANAGER, sort="most_sold", limit=1)
    d = m["dishes"][0]
    o, _ = await look(shop, "offer_cost", MANAGER, dish=d["dish"], discount_percent=20)
    net = d["price"] * 0.8 / 1.18
    assert o["price_in_the_offer"] == pytest.approx(d["price"] * 0.8) and o["margin_gel_in_the_offer"] == pytest.approx(net - d["cost"], abs=0.02)
    need = o["portions_needed_in_30_days_to_earn_the_same"]
    now, then = d["price"] / 1.18 - d["cost"], net - d["cost"]
    assert need * then >= d["sold"] * now - 0.01 * d["sold"] > (need - 1) * then - 0.02 * d["sold"]
    two, _ = await look(shop, "offer_cost", MANAGER, dish=d["dish"], buy=2, free=1)
    assert two["price_in_the_offer"] == pytest.approx(d["price"] * 2 / 3, abs=0.01)
    lost, _ = await look(shop, "offer_cost", MANAGER, dish=d["dish"], new_price=0.5)
    assert lost["every_portion_loses"] and "portions_needed_in_30_days_to_earn_the_same" not in lost
    assert "exactly one offer" in await why_not(shop, "offer_cost", MANAGER, dish=d["dish"]) and "no dish like" in await why_not(shop, "offer_cost", MANAGER, dish="ხინკალი", new_price=5)


async def test_ratings(shop):
    d, r = await look(shop, "ratings", MANAGER)
    assert {x["app"]: (x["rating"], x["change"]) for x in d["ratings"]} == {"Wolt": (9.4, 0.3), "Glovo": (4.3, -0.2)} and any("paste" in w for w in r.warnings)


async def test_the_managers_marketing_limit(shop, people):
    d, _ = await look(shop, "campaign_budget", MANAGER, amount=100)
    assert d["needs_the_ceo"] and d["limit_without_the_ceo"] is None  # nothing is set: every budget
    assert "only for the CEO" in await why_not(shop, "propose_marketing_limit", MANAGER, limit=5000)
    ceo, manager = await auth.active_user(shop, "ceo"), await auth.active_user(shop, "manager")
    _, r = await look(shop, "propose_marketing_limit", CEO, limit=300)
    with pytest.raises(actions.ActionError):
        await actions.decide(shop, manager, r.action["id"], True)
    await actions.decide(shop, ceo, r.action["id"], True)
    c = await load_company(shop)
    assert c["marketing_limit"] == 300 and c["vat"]
    assert not (await look(shop, "campaign_budget", MANAGER, amount=300))[0]["needs_the_ceo"] and (await look(shop, "campaign_budget", MANAGER, amount=300.5))[0]["needs_the_ceo"]


def test_a_percent_after_a_month_is_not_a_day():
    k = Known("2026-10 29 2026-11 29.1")
    assert wrong("ნოემბერი 29.1%, ოქტომბერი 29%, October 29 ₾", k) == [] and wrong("ოქტომბერი 29", k) and wrong("ოქტომბერი 31%", k)


def test_a_gap_in_a_draft_stays_a_gap_and_a_small_number_is_not_a_big_one():
    from app.ai.specialist import tidy

    assert tidy("ბრუნდება [10] სამუშაო დღეში, [0.1]% დღეში [1]. ეს [7] არ არის [2].", 1) == "ბრუნდება […] სამუშაო დღეში, […]% დღეში [1]. ეს არ არის."
    k = Known("1 5 1250 0.5")
    assert wrong("0.1", k) == ["0.1"] and wrong("0.5% 1,250 1.250 1 250.00", k) == [] and wrong("12.50", k)


def test_a_pasted_review_is_answered_in_its_language():
    said = "Thank you for your visit and for telling us about the waiter."
    assert other_language(said, "ka", "უპასუხე: The sandwich was great but the waiter was rude, not nice to you") == []
    assert other_language(said, "ka", "რა ვუპასუხო სტუმარს?") == [said]


async def test_the_manager_may_ask_marketing(people, script):
    q = "რა რეიტინგი გვაქვს?"
    script.answers = [route(standalone_question=q, intent="data", agents=["marketing"], navigate_now=False), [("ratings", {})], "Wolt-ზე **9.4** გვაქვს [1]."]
    r = await ask(people[1], q)
    assert "9.4" in r["text"] and r["ids"] == ["dashboard.ratings"]
