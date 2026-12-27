"""The list of places (app/ai/nav/registry.yaml) must match the real pages: nothing forgotten, nothing made up."""

import re
from pathlib import Path

import pytest
import yaml

from app.ai import nav
from app.ai.cache import KNOWLEDGE

ROOT = Path(__file__).parents[2]
PAGES = {f: (ROOT / "web" / f).read_text(encoding="utf-8") for f in ("app.js", "dashboard/app.js", "tasks-side.js")}
WHERE = yaml.safe_load((ROOT / "app/ai/evals.yaml").read_text(encoding="utf-8"))["where"]


def js_list(page: str, name: str) -> list[str]:
    return re.findall(r'"(\w+)"', re.search(rf"^const {name} = \[(.*?)\];", PAGES[page], re.M)[1])


def views(page: str, hash_: str) -> set[str]:
    return {p.view for p in nav.places().values() if p.page == page and p.hash == hash_ and p.kind in ("tab", "view")}


def test_every_tab_is_listed_and_no_other():
    for page, file in (("/dashboard/", "dashboard/app.js"), ("/pricecheck", "app.js")):
        listed = [p.hash for p in nav.places().values() if p.page == page and p.kind == "tab"]
        assert sorted(listed) == sorted(js_list(file, "TABS"))
        assert {p.hash for p in nav.places().values() if p.page == page} <= set(listed)


def test_every_inner_view_is_listed():
    assert views("/dashboard/", "debts") == set(js_list("dashboard/app.js", "DEBT_TABS"))
    assert views("/dashboard/", "documents") == {"all", "out"}
    assert views("/pricecheck", "storage") == {"compare", "syrve", "my", *js_list("app.js", "STORAGE_PARTS")}
    for box in ("all", "out"):
        assert f'"{box}"' in PAGES["dashboard/app.js"]


def test_marks_on_the_pages_and_the_list_are_the_same():
    on_pages = {m for text in PAGES.values() for m in re.findall(r'data-assist"?\s*[=:]\s*(?:[^",\n]*\?[^",\n]*:\s*)?"([^"]+)"', text)}
    assert on_pages == {p.target for p in nav.places().values() if p.target}


def test_a_button_has_a_mark_and_the_effects_are_told():
    for p in nav.places().values():
        assert (p.kind == "button") == bool(p.target), p.id
        assert p.kind == "button" or p.effect == "none", p.id


def test_the_page_code_never_presses_a_marked_place():
    """The assistant outlines a button; a person presses it."""
    for text in PAGES.values():
        assert not re.search(r"data-assist[^\n]*\.click\(\)", text)


def test_the_panel_never_presses_anything_and_never_writes_html():
    panel = (ROOT / "web/assistant.js").read_text(encoding="utf-8")
    assert not re.search(r"\.click\(|\.submit\(|requestSubmit|dispatchEvent\(new (Mouse|Pointer|Keyboard|Submit)Event|innerHTML|insertAdjacentHTML|document\.write|\beval\(", panel)


def test_user_settings_are_only_for_the_ceo():
    assert nav.allowed("pricecheck.settings.users", "ceo")
    assert nav.allowed("pricecheck.settings.users", "manager") is None
    assert "pricecheck.settings.users" not in {p.id for p in nav.search("მენეჯერისთვის შესვლა", "manager", 69)}
    assert nav.allowed("https://evil.example", "ceo") is None and nav.allowed(None, "ceo") is None


def test_the_how_to_texts_lead_to_real_places_in_both_languages():
    files = list(KNOWLEDGE.glob("*.md"))
    assert len(files) >= 8
    for f in files:
        _, head, body = f.read_text(encoding="utf-8").split("---\n", 2)
        meta = yaml.safe_load(head)
        assert meta["nav_id"] in nav.places(), f.name
        assert body.count("\n# ") + body.startswith("# ") == 2, f.name


def test_the_60_questions_lead_to_real_places():
    assert [len(WHERE[k]) for k in ("ka", "en")] == [30, 30]
    for q, *ids in WHERE["ka"] + WHERE["en"]:
        assert set(ids) <= set(nav.places()), q


@pytest.mark.parametrize("lang", ["ka", "en"])
def test_without_a_model_the_right_place_is_among_the_candidates(lang):
    """By letters only. With the search by meaning and the model the goal is 95% (python -m app.ai.evals)."""
    found = sum(any(p.id in ids for p in nav.search(q, "ceo")) for q, *ids in WHERE[lang])
    assert found >= 26, f"{found} of 30"


def test_going_at_once_is_never_wrong():
    for q, *ids in WHERE["ka"] + WHERE["en"]:
        p = nav.direct(q, "ceo")
        assert p is None or p.id in ids, (q, p.id)


def test_the_name_of_every_place_goes_there_at_once():
    for p in nav.places().values():
        for name in (p.title.ka, p.title.en, "სად არის " + p.title.ka + "?", "Open " + p.title.en):
            assert nav.direct(name, "ceo") is p, (name, p.id)


def test_a_question_about_a_value_is_not_a_question_about_a_place():
    fact = ("აპების ხარჯი აბა რა არის ?", "ფიქსირებული ხარჯები რა არის?", "ვალები?", "და ოქტომბერში?", "ნაშთები მაჩვენე", "რამდენი გავყიდეთ დღეს", "Debts?", "How much do we owe?", "what are the app costs")
    place = ("ვალები", "და ხარჯები რომ ვნახო?", "სად ჩანს აპების ხარჯი?", "გახსენი ვალები", "როგორ დავამტკიცო ზედნადები?", "რომელ ჩანართშია ვალები?", "პროდუქტის დამატება?", "რას ნიშნავს საკომისიო?",
             "how do I add a product?", "Where are the Wolt invoices?", "open debts")
    assert [q for q in fact if not nav.asks_fact(q)] == [] and [q for q in place if nav.asks_fact(q)] == []
    assert not nav.asks_how("how much do we owe") and nav.asks_how("how do I see how much we owe")
