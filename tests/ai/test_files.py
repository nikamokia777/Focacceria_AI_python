"""Files for download: the numbers are the site's own, every format opens, and only the person who asked gets it."""

import io
from datetime import timedelta

import pytest
from docx import Document
from openpyxl import load_workbook
from sqlalchemy import func, select, update

from app.ai import evals_sample, files, nav, specialist, tools
from app.ai.db import File, now
from app.ai.specialist import Person
from tests.ai.conftest import ask, route

CEO, MANAGER = Person(1, "ceo"), Person(2, "manager")
DEBTS = {"what": "თითო მომწოდებლის ვალი", "title": "მომწოდებლების ვალები", "kind": "excel", "totals": ["ვალი, ₾"],
         "sql": 'SELECT supplier AS "მომწოდებელი", owed AS "ვალი, ₾" FROM debts WHERE owed > 0 ORDER BY owed DESC'}
TABLE = {"title": "სია: ვალები / 2026", "columns": ["სახელი", "დღე", "ცალი", "ფასი, ₾"], "rows": [["=1+1", "2026-12-25", 3, 1234.5], ["ყველი\x07", None, None, 2.0]],
         "totals": {"ფასი, ₾": 1236.5}, "total_word": "სულ", "notes_word": "განმარტება", "notes": ["პერიოდი: 01.12.2026 – 25.12.2026"]}


async def _fill(env, monkeypatch):
    for k, v in evals_sample.settings().items():
        setattr(env.settings, k, v)
    evals_sample.instead_of_syrve(monkeypatch.setattr)
    await evals_sample.fill(env)
    return env


@pytest.fixture
async def shop(small, monkeypatch):
    return await _fill(small, monkeypatch)


@pytest.fixture
async def shop_pg(pg, monkeypatch):
    return await _fill(pg, monkeypatch)


@pytest.fixture(params=["shop", "shop_pg"])
def ai(request):
    return request.getfixturevalue(request.param)


async def make(env, name="make_file", user=CEO, **args):
    return await tools.call(env, tools.by_name()[name], args, user)


def asks(q, **over):
    return route(standalone_question=q, intent="data", agents=["finance"], navigate_now=False, **over)


# ── the formats ──────────────────────────────────────────────────────────────
def test_excel_holds_numbers_dates_and_no_formulas():
    f = files.make(TABLE, "excel")
    wb = load_workbook(io.BytesIO(f.data))
    ws = wb.worksheets[0]
    assert f.name == "სია ვალები 2026.xlsx" and [c.value for c in ws[1]] == TABLE["columns"]
    assert ws["A2"].value == "=1+1" and ws["A2"].data_type == "s"  # a name can't become a formula
    assert ws["A3"].value == "ყველი" and ws["B2"].value.strftime("%d.%m.%Y") == "25.12.2026" and ws["C2"].value == 3
    assert [ws["D2"].value, ws["D3"].value, ws["A4"].value, ws["D4"].value] == [1234.5, 2, "სულ", 1236.5]
    assert [r[0].value for r in wb.worksheets[1].iter_rows()] == [TABLE["title"], *TABLE["notes"]]


def test_word_and_pdf_hold_the_same():
    d = Document(io.BytesIO(files.make(TABLE, "word").data))
    rows = [[c.text for c in r.cells] for r in d.tables[0].rows]
    assert rows == [TABLE["columns"], ["=1+1", "25.12.2026", "3", "1 234.50"], ["ყველი", "", "", "2.00"], ["სულ", "", "", "1 236.50"]]
    f = files.make(TABLE, "pdf")
    assert f.data.startswith(b"%PDF") and f.name.endswith(".pdf")


@pytest.mark.parametrize("kind", ["word", "pdf"])
def test_a_text_with_lists_and_bold(kind):
    c = {"title": "წერილი", "text": "გამარჯობა,\n\n**მოცარელა** 47.50 ₾ ღირს.\n- პირველი\n- **მეორე** 🙂\n1. ნაბიჯი\nპატივისცემით"}
    f = files.make(c, kind)
    if kind == "word":
        ps = Document(io.BytesIO(f.data)).paragraphs
        assert [p.text for p in ps] == ["წერილი", "გამარჯობა,", "მოცარელა 47.50 ₾ ღირს.", "პირველი", "მეორე 🙂", "1. ნაბიჯი", "პატივისცემით"]
        assert ps[2].runs[0].bold and not ps[2].runs[1].bold
    with pytest.raises(ValueError):
        files.make(c, "excel")


def test_the_pdf_font_has_no_lari_sign_so_the_word_is_written():
    assert files._printable("ვალი, ₾ და 5 ₾ 🙂") == "ვალი, ლარი და 5 ლარი "
    assert all(ord(c) in files._letters() for c in "აბგდევზთიკლმნოპჟრსტუფქღყშჩცძწჭხჯჰ„“–—№•…")


def test_a_long_or_wide_list_is_only_for_excel():
    long = {**TABLE, "rows": TABLE["rows"] * 501}
    assert files.formats(long) == ["excel"] and files.formats({**TABLE, "columns": ["a"] * 11}) == ["excel"]
    assert len(load_workbook(io.BytesIO(files.make(long, "excel").data)).worksheets[0]["A"]) == 1004


# ── the tools ────────────────────────────────────────────────────────────────
async def test_the_file_has_every_row_and_the_total_of_the_page(shop):
    out, r = await make(shop, **DEBTS)
    real = (await make(shop, "supplier_debts"))[0]["data"]
    c = await files.content_of(shop, CEO, r.file["id"])
    assert out["ok"] and c["totals"] == {"ვალი, ₾": real["total_owed"]} == out["data"]["totals"]
    assert r.file["formats"] == ["excel", "word", "pdf"] and r.file["rows"] == len(c["rows"]) == out["data"]["rows_in_file"]
    assert out["source"]["nav_id"] == "dashboard.debts"


async def test_more_than_thirty_rows_go_into_the_file_and_five_to_the_model(shop):
    out, r = await make(shop, what="გაყიდვები დღეებით", title="გაყიდვები", kind="pdf", sql='SELECT day AS "დღე", sales AS "გაყიდვა, ₾" FROM days ORDER BY day', totals=["გაყიდვა, ₾"])
    whole = (await make(shop, "analyze", what="ჯამი", sql="SELECT SUM(sales) AS x FROM days"))[0]["data"]["rows"][0]["x"]
    assert r.file["rows"] > 300 and len(out["data"]["first_rows"]) == 5 and out["data"]["totals"]["გაყიდვა, ₾"] == whole
    assert files.make(await files.content_of(shop, CEO, r.file["id"]), "pdf").data.startswith(b"%PDF")


async def test_what_can_not_be_a_file(shop):
    async def reason(**over):
        return (await make(shop, **{**DEBTS, **over}))[0]["reason"]

    assert "no column x" in await reason(totals=["x"])
    assert "holds texts" in await reason(totals=["მომწოდებელი"])
    assert "no file was made" in await reason(sql="SELECT supplier FROM debts WHERE owed > 99999999", totals=[])
    assert "can't be run" in await reason(sql="DELETE FROM debts", totals=[])
    async with shop.db.sessions() as s:
        assert not (await s.execute(select(func.count()).select_from(File))).scalar()


async def test_the_manager_gets_no_ceo_data_into_a_file(shop):
    assert "only for the CEO" in (await make(shop, user=MANAGER, **DEBTS))[0]["reason"]
    assert "can't be run" in (await make(shop, "make_file_goods", MANAGER, **DEBTS))[0]["reason"]
    out, r = await make(shop, "make_file_goods", MANAGER, what="ნაშთები", title="ნაშთები", kind="excel", sql="SELECT item, current, unit FROM stock ORDER BY item")
    assert out["ok"] and r.file["rows"] > 0


# ── in the chat ──────────────────────────────────────────────────────────────
async def test_a_question_for_a_file_from_beginning_to_end(people, script, ai):
    q = "მომეცი ვალების სია Excel-ში"
    script.answers = [asks(q), [("make_file", DEBTS)], "ფაილი მზადაა. მასში ყველა მომწოდებლის ვალია [1].", asks(q), [("make_file", DEBTS)], "ფაილი მზადაა [1]."]
    r = await ask(people[0], q)
    f = dict(r["all"])["file"]
    assert r["text"].startswith("ფაილი მზადაა.") and f["title"] == DEBTS["title"] and r["events"].count("file") == 1
    for kind, start in (("excel", b"PK"), ("word", b"PK"), ("pdf", b"%PDF")):
        d = await people[0].get(f"/api/assistant/files/{f['id']}/{kind}")
        assert d.status_code == 200 and d.content.startswith(start) and "attachment" in d.headers["content-disposition"] and d.headers["cache-control"] == "private, no-store"
    for who, path in ((people[1], f"{f['id']}/excel"), (people[0], f"{f['id']}/exe"), (people[0], "0" * 32 + "/excel")):
        assert (await who.get("/api/assistant/files/" + path)).status_code == 404
    # it is there again when the chat is opened, and goes when the chat is deleted
    kept = (await people[0].get(f"/api/assistant/threads/{r['thread']}")).json()["messages"]
    assert kept[1]["files"] == [f]
    again = await ask(people[0], q)  # never from a saved answer: that file belongs to one chat
    assert dict(again["all"])["file"]["id"] != f["id"]
    assert (await people[0].delete(f"/api/assistant/threads/{r['thread']}")).status_code == 200
    assert (await people[0].get(f"/api/assistant/files/{f['id']}/excel")).status_code == 404
    assert (await people[0].get(f"/api/assistant/files/{dict(again['all'])['file']['id']}/excel")).status_code == 200


@pytest.mark.parametrize("q", ["ვალები Excel-ში", "Export the open supplier debts to Excel", "ჩამომიტვირთე ვალები ექსელში"])
async def test_a_file_is_made_even_where_the_page_has_its_own_button(people, script, ai, q):
    script.answers = [asks(q), [("make_file", DEBTS)], "ფაილი მზადაა [1]."]
    assert "file" in (await ask(people[0], q))["events"]


def test_the_way_to_a_button_is_no_request_for_a_file():
    assert not any(map(nav.asks_file, ["სად ჩამოვტვირთო ვალები?", "როგორ ჩამოვტვირთო ხარჯები Excel-ში?", "How do I export the menu to Excel?", "ვალები?"]))
    assert nav.asks_file("მომეცი ვალების სია Excel-ში") and nav.asks_file("ეს PDF-ში მომეცი")


async def test_nobody_outside_gets_a_file(client):
    assert (await client.get("/api/assistant/files/" + "0" * 32 + "/excel")).status_code in (401, 404)


async def test_a_text_with_an_invented_number_becomes_no_file(people, script, ai):
    q = "მომეცი ვალების შეჯამება Word-ში"
    good = "ვალების შეჯამება მომწოდებლების მიხედვით."
    script.answers = [asks(q), [("supplier_debts", {})], [("write_document", {"title": "ვალები", "kind": "word", "text": "სულ გვმართებს 987654.32 ₾ ყველასთან ერთად."})],
                      [("write_document", {"title": "ვალები", "kind": "word", "text": good})], "ფაილი მზადაა."]
    r = await ask(people[0], q)
    assert r["events"].count("file") == 1
    told = str(script.calls[3]["messages"])
    assert "no file was made" in told and "987654.32" in told
    f = dict(r["all"])["file"]
    assert f["formats"] == ["word", "pdf"] and (await people[0].get(f"/api/assistant/files/{f['id']}/word")).status_code == 200


async def test_a_corrected_file_replaces_the_first_but_two_months_are_two_files(people, script, ai):
    q = "მომეცი ვალები და გაყიდვები Excel-ში"
    sales = {"what": "გაყიდვები", "kind": "excel", "sql": "SELECT day, sales FROM days"}
    calls = [{**DEBTS}, {**DEBTS, "title": DEBTS["title"] + " (შესწორებული)"}, {**sales, "title": "გაყიდვები, ოქტომბერი"}, {**sales, "title": "გაყიდვები, ნოემბერი"}]
    script.answers = [asks(q), *[[("make_file", c)] for c in calls[:2]], [("make_file", c) for c in calls[2:]], "ფაილები მზადაა [1]."]
    r = await ask(people[0], q)
    assert [d["title"] for n, d in r["all"] if n == "file"] == [c["title"] for c in calls[1:]]


async def test_a_file_that_was_not_made_is_not_promised(people, script, ai):
    q = "ვალები?"
    script.answers = [asks(q), [("supplier_debts", {})], "ვალები ვნახე. ფაილი მზადაა, ჩამოტვირთეთ."]
    assert (await ask(people[0], q))["text"] == "ვალები ვნახე."
    assert specialist.no_false_file("The file is ready. Bye.", []) == "Bye." and specialist.no_false_file("The file is ready.", [{}]) == "The file is ready."


async def test_files_of_unfinished_answers_go_after_a_day(ai):
    old, new = [(await make(ai, **DEBTS))[1].file["id"] for _ in range(2)]
    async with ai.db.sessions() as s, s.begin():
        await s.execute(update(File).where(File.id == old).values(created_at=now() - timedelta(days=2)))
    await ai.ai.tidy()
    assert await files.content_of(ai, CEO, old) is None and await files.content_of(ai, CEO, new)
