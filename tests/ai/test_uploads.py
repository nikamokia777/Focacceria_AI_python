"""An attached photo, PDF or Excel file: read, checked and corrected by the person, then asked about. The file itself is never kept,
the differences are worked out by Python, and nobody else can use what was read."""

import base64
import io
import json
from datetime import timedelta

import pytest
from langchain_core.messages import HumanMessage
from openpyxl import Workbook
from PIL import Image
from sqlalchemy import func, select, update

from app.ai import evals_sample, uploads, usage
from app.ai.db import Upload, now
from tests.ai.conftest import ask, route

WAYBILL = {"kind": "waybill", "readable": True, "description": "ზედნადები შპს გემო პლიუსიდან.", "number": "ელ-1032148480", "date": "28/12/2026", "seller": "შპს გემო პლიუსი",
           "buyer": "შპს ფოკაჩერია", "total": 56.5, "unsure": ["date"], "text": None,
           "lines": [{"name": "მოცარელა ბლოკი", "code": None, "unit": "კგ", "quantity": 2, "price": 28.25, "sum": 56.5, "unsure": False}]}
SALE = {**WAYBILL, "seller": "შპს ფოკაჩერია", "buyer": "შპს რიტუალს სფეის", "lines": [{"name": "სენდვიჩი მორტადელა", "code": "1", "unit": "ცალი", "quantity": 6, "price": 10, "sum": 60, "unsure": False}],
        "total": 60}


def photo(gps: bool = True, size=(3000, 2000)) -> bytes:
    im = Image.new("RGB", size, (200, 180, 160))
    exif = Image.Exif()
    if gps:
        exif[0x010F] = "PhoneMaker"  # the phone
        exif[0x0132] = "2026:12:29 10:00:00"
    out = io.BytesIO()
    im.save(out, "JPEG", exif=exif)
    return out.getvalue()


def excel() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["#", "დასახელება", "კოდი", "მომწოდებელი", "საკონტაქტო", "ზომა", "ფასი"])
    ws.append([1, "მოცარელა ბლოკი", "4001", "შპს გემო პლიუსი", "გიორგი 599 123 456", "1 კგ", 27])
    ws.append([2, "ახალი ყველი", None, "შპს გემო პლიუსი", "599 123 456", "1 კგ", 40])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def attach(who, data: bytes, name="photo.jpg", lang="ka"):
    return await who.post("/api/assistant/uploads", params={"lang": lang, "name": name}, content=data)


@pytest.fixture
async def shop(ai):
    await evals_sample.fill(ai)
    return ai


def sent_image(script) -> bytes:
    block = next(b for b in script.calls[-1]["messages"][-1].content if b["type"] == "image")
    return base64.b64decode(block["base64"])


@pytest.mark.parametrize("data,name,kind", [(b"\xff\xd8\xff\xe0x", "a.jpg", "photo"), (b"\x89PNG\r\n\x1a\nx", "a", "photo"), (b"RIFF0000WEBPx", "a", "photo"), (b"%PDF-1.7", "a", "pdf"),
                                            (b"PK\x03\x04x", "a.xlsx", "excel"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "a.xls", "xls"), ("სახელი;ფასი\n".encode(), "a.csv", "csv"),
                                            (b"MZ\x90\x00", "a.exe", None), (b"\xff\xfe\x00", "a.csv", None)])
def test_a_file_is_known_by_its_first_bytes(data, name, kind):
    assert uploads.kind_of(data, name) == kind


async def test_a_photo_is_read_checked_corrected_and_asked_about(people, shop, script):
    script.answers = [WAYBILL]
    r = await attach(people[0], photo())
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["file"] == "photo" and got["reading"]["lines"][0]["price"] == 28.25 and got["reading"]["unsure"] == ["date"] and got["ask"].startswith("შეამოწმე")
    # the model got a smaller photo, without the place and the phone
    sent = Image.open(io.BytesIO(sent_image(script)))
    assert max(sent.size) == 2000 and not sent.getexif() and script.calls[-1]["model"] == "claude-opus-5-5"
    async with shop.db.sessions() as s:
        u = (await s.execute(select(Upload))).scalars().one()
    assert u.thread_id is None and "data" not in json.dumps(u.reading)
    # the person corrects the price and asks without writing anything: the question for its kind is asked
    lines = [{**got["reading"]["lines"][0], "price": 29.25, "sum": 58.5}]
    script.answers = [route(standalone_question=got["ask"], intent="data", agents=["purchasing"], navigate_now=False), "ფასები შევამოწმე.", "მოცარელას ფასი შეთანხმებულზე მეტია."]
    a = await ask(people[0], "", upload={"id": got["id"], "total": 58.5, "date": "28/12/2026", "lines": lines})
    assert a["error"] is None and a["text"].startswith("მოცარელას ფასი")
    router = script.calls[-3]["messages"][-1].content
    assert "Attached by the person: a photo: waybill, number ელ-1032148480, seller შპს გემო პლიუსი" in router
    specialist = next(m.content for m in script.calls[-1]["messages"] if isinstance(m, HumanMessage))
    assert "მოცარელა ბლოკი | კგ | 2 | 29.25 | 58.5" in specialist and "agreed 26.5" in specialist and "more than agreed: 2.75 for one, 5.5 for the line" in specialist
    assert "checked by the person" in specialist and "The lines add up to 58.5 = the total on the document." in specialist and "Hard to read: date" in specialist
    kept = (await people[0].get(f"/api/assistant/threads/{a['thread']}")).json()["messages"]
    assert kept[0]["upload"] == {"kind": "waybill", "file": "photo", "title": "ელ-1032148480 · შპს გემო პლიუსი", "lines": 1}
    # the same question again is a new answer, never a saved one: another photo would say other things
    script.answers = [route(standalone_question=got["ask"], intent="data", agents=["purchasing"], navigate_now=False), "ფასები შევამოწმე.", "ისევ მეტია."]
    assert (await ask(people[0], "", upload={"id": got["id"]}, thread_id=a["thread"]))["text"] == "ისევ მეტია."
    assert (await people[0].delete(f"/api/assistant/threads/{a['thread']}")).status_code == 200
    async with shop.db.sessions() as s:
        assert (await s.execute(select(func.count()).select_from(Upload))).scalar() == 0


async def test_our_own_sale_is_not_compared_with_purchase_prices(people, shop, script):
    script.answers = [SALE]
    got = (await attach(people[0], photo(gps=False, size=(800, 600)))).json()
    assert got["ask"] == "რას მეტყვი ამ ზედნადებზე?"
    script.answers = [route(standalone_question="?", intent="navigate", agents=[], navigate_now=True), "ვნახე.", "ეს ჩვენი გაყიდვაა."]
    a = await ask(people[0], "რა არის ეს?", upload={"id": got["id"]})
    specialist = next(m.content for m in script.calls[-1]["messages"] if isinstance(m, HumanMessage))
    assert a["text"] == "ეს ჩვენი გაყიდვაა." and "Focacceria is the SELLER" in specialist and "agreed" not in specialist  # a page was never the answer
    assert script.bound[-1]["tools"] and "propose_order_lines" in script.bound[-1]["tools"]  # the router chose nobody: purchasing answers


async def test_an_excel_file_is_read_by_python_alone_without_contacts(people, shop, script):
    r = await attach(people[1], excel(), "ფასები.xlsx")
    got = r.json()
    assert r.status_code == 200 and not script.calls  # no model
    assert got["file"] == "excel" and got["reading"]["kind"] == "price_list" and got["reading"]["exact"] and got["reading"]["count"] == 2
    assert got["reading"]["dropped"] == ["საკონტაქტო"] and "599" not in json.dumps(got)
    script.answers = [route(standalone_question="?", intent="data", agents=["purchasing"], navigate_now=False), "შევადარე.", "ერთი პროდუქტი ძვირია."]
    await ask(people[1], "", upload={"id": got["id"], "lines": [{"name": "სხვა", "price": 1}]})  # an exact reading isn't corrected
    specialist = next(m.content for m in script.calls[-1]["messages"] if isinstance(m, HumanMessage))
    assert "მოცარელა ბლოკი | 1 კგ | ? | 27 | ? | supplier შპს გემო პლიუსი" in specialist and "more than agreed: 0.5 for one" in specialist and "ახალი ყველი" in specialist and "not in our product list" in specialist
    assert "სხვა" not in specialist and "599" not in specialist and "read exactly by the app" in specialist


async def test_what_can_not_be_read(people, shop, script):
    many_pages = b"%PDF-1.4\n" + b"<< /Type /Page >>\n" * 11
    for data, name, status, code in ((b"", "a.jpg", 400, "empty"), (b"MZ\x90\x00", "a.exe", 415, "type"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "a.xls", 415, "xls"),
                                     (b"\xff\xd8\xff" + b"0" * (uploads.LARGEST + 1), "a.jpg", 413, "too_big"), (b"\xff\xd8\xff" + b"0" * 20, "a.jpg", 415, "type"),
                                     (many_pages, "a.pdf", 413, "pages"), (b"PK\x03\x04broken", "a.xlsx", 415, "type")):
        r = await attach(people[0], data, name)
        assert (r.status_code, r.json()["error"]) == (status, code), name
    assert not script.calls


async def test_nobody_else_can_use_what_was_read(people, shop, script, client):
    script.answers = [WAYBILL]
    got = (await attach(people[0], photo(gps=False, size=(600, 400)))).json()
    r = await people[1].post("/api/assistant/chat", json={"question": "ეს რა არის?", "lang": "ka", "upload": {"id": got["id"]}})
    assert (r.status_code, r.json()["error"]) == (400, "upload")
    assert (await client.post("/api/assistant/uploads", content=photo())).status_code in (401, 404)
    assert (await people[0].post("/api/assistant/uploads", content=photo(), headers={"origin": "https://evil.example"})).status_code == 403


async def test_when_the_models_are_down_or_the_budget_is_used(people, shop, script):
    script.answers = [TimeoutError("slow")] * 6
    r = await attach(people[0], photo(gps=False, size=(600, 400)))
    assert (r.status_code, r.json()["error"]) == (503, "down")
    assert {c["model"] for c in script.calls} == {"claude-opus-5-5", "claude-sonnet-5-6"}
    shop.settings.AI_DAILY_BUDGET_USD = 0.0001
    await usage.record(shop, "call", agent="x", model="x", usd=1)
    r = await attach(people[0], photo(gps=False, size=(600, 400)))
    assert (r.status_code, r.json()["error"]) == (503, "budget")


async def test_unasked_readings_are_tidied(people, shop, script):
    script.answers = [WAYBILL]
    await attach(people[0], photo(gps=False, size=(600, 400)))
    async with shop.db.sessions() as s, s.begin():
        await s.execute(update(Upload).values(created_at=now() - timedelta(days=2)))
    await uploads.tidy(shop)
    async with shop.db.sessions() as s:
        assert (await s.execute(select(func.count()).select_from(Upload))).scalar() == 0


def test_python_checks_the_sums():
    r = {"kind": "invoice", "total": 100, "lines": [{"name": "ფქვილი", "unit": "ცალი", "quantity": 2, "price": 30, "sum": 70}, {"name": "ფქვილი 00 კარგი", "unit": "ცალი", "quantity": 1, "price": 61, "sum": 61}]}
    products = [{"name": "ფქვილი 00", "supplier": "შპს ნიკალა", "unit": "25 კგ", "basePrice": 60}]
    lines, checks = uploads._compare(r, products)
    assert "„ფქვილი“: 2 × 30 = 60, but its sum on the document is 70." in checks
    assert "The lines add up to 131, but the total on the document is 100." in checks
    assert any("by a similar name: check that it is the same product" in x and "more than agreed per package: 1 for one" in x for x in lines)
    assert lines[0].startswith("1. ფქვილი | ") and "less than agreed per package: 30 for one, 60 for the line" in lines[0]  # the biggest difference first


def test_a_kilo_is_compared_with_a_kilo_never_with_a_pack():
    products = [{"name": "პროშუტო კრუდო", "unit": "6.5 კგ", "netSize": 6.5, "netUnit": "კგ", "basePrice": 507}, {"name": "ფქვილი 00", "unit": "25 კგ", "basePrice": 60}]
    r = {"kind": "price_list", "lines": [{"name": "პროშუტო კრუდო", "unit": "1 კგ", "price": 45}, {"name": "ფქვილი 00", "unit": "კგ", "quantity": 50, "price": 2.5},
                                         {"name": "ფქვილი 00", "unit": "0.38", "price": 9}]}
    lines, checks = uploads._compare(r, products)
    assert "less than agreed per 1 კგ (agreed 78, here 45): 33 for one" in lines[0]
    assert "more than agreed per 1 კგ (agreed 2.4, here 2.5): 0.1 for one, 5 for the line" in lines[1]
    assert "not compared: the packages differ (ours 25 კგ, here 0.38)" in lines[2]
    assert "Charged more than agreed: 5 GEL in all. Less than agreed: 0 GEL." in checks
    _, checks = uploads._compare({"kind": "price_list", "lines": [r["lines"][0]]}, products)
    assert "It has no quantities: each difference is for one unit only, and there is no total difference." in checks
