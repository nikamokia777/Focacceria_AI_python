"""PriceCheck Storage over HTTP, with Syrve's answer already in the cache (no Syrve needed)."""

from app.core.js import ms
from app.services import mystorage, stock
from app.services.syrve_reports import local_date
from test_dashboard import login_client


async def seed_syrve(env):
    today = local_date(env)
    await env.kv.put(stock.CACHE_KEY, {"day": today, "asOf": today + "T10:00:00", "_at": ms(),
                                       "products": [["a1", "ფქვილი", "კგ", "მშრალი"], ["a2", "პომიდორი", "კგ", ""]],
                                       "bal": {"a1": {"st1": 3, "st2": 1}}, "stores": [{"id": "st1", "name": "მთავარი"}],
                                       "inventories": [], "inventoryError": ""})
    await env.kv.put("dash:cache:semi-base1", {"products": {}, "charts": {}, "_at": ms()})  # Syrve's recipe list, so MyStorage is complete
    return today


async def test_storage_needs_login(client):
    for path in ("/api/stock", "/api/stock/my", "/api/stock/my/tg", "/api/stock/my/item?id=a1", "/api/stock/my/file?take=x",
                 "/api/report/usage", "/api/semi"):
        assert (await client.get(path)).status_code == 401, path


async def test_storage_list_minimums_and_my(env):
    c = await login_client(env)
    today = await seed_syrve(env)
    r = await c.get("/api/stock")
    assert r.status_code == 200
    d = r.json()
    assert d["live"] and d["day"] == today and [i["syrve"] for i in d["items"]] == [4, 0] and d["alarmProblem"] == ""
    # a minimum above the amount → an alarm is due, but there is no Telegram group yet
    d = (await c.post("/api/stock", json={"id": "A1", "min": "5,5", "prio": "red", "store": "st1"})).json()
    a1 = d["items"][0]
    assert d["store"] == "st1" and a1["syrve"] == 3 and a1["syrveAll"] == 4 and a1["min"] == 5.5 and a1["prio"] == "red"
    assert d["alarmProblem"] == "no_group"
    # MyStorage has not started: a typed amount is refused
    r = await c.post("/api/stock", json={"id": "a1", "my": "4"})
    assert r.status_code == 400 and r.json() == {"error": "no_start"}
    assert (await c.post("/api/stock", json=[1])).json() == {"error": "Expected { id, ... }"}
    # the first stocktake (after closing today) starts MyStorage; its Excel file is kept
    r = await c.post("/api/stock/my", json={"action": "import", "day": today, "mode": "close", "file": "ნაშთი.xlsx", "data": "UEsDBA==",
                                           "rows": [{"id": "a1", "counted": "2,5"}, {"name": "პომიდორი", "counted": ""}, {"name": "უცნობი", "counted": 1}]})
    o = r.json()
    assert r.status_code == 200 and o["imported"] and o["t0"] == mystorage.add_days(today, 1)
    assert o["takes"][0]["miss"] == ["უცნობი"] and o["takes"][0]["hasFile"]
    f = await c.get("/api/stock/my/file", params={"take": o["imported"]})
    assert f.content == b"PK\x03\x04" and "filename*=UTF-8''%E1%83%9C" in f.headers["content-disposition"]
    assert (await c.get("/api/stock/my/file", params={"take": "nope"})).status_code == 404
    # a typed MyStorage amount becomes a hand edit
    d = (await c.post("/api/stock", json={"id": "a1", "my": "4"})).json()
    assert d["items"][0]["my"] == 4 and d["items"][0]["myParts"]["edit"] == 1.5
    item = (await c.get("/api/stock/my/item", params={"id": "a1"})).json()
    assert [m["kind"] for m in item["moves"]] == [] and item["t0"] == mystorage.add_days(today, 1)  # tomorrow's start: nothing shown yet
    assert (await c.get("/api/stock/my/item", params={"id": "zz"})).status_code == 404
    # stocktake buttons
    r = await c.post("/api/stock/my", json={"action": "nope", "take": o["imported"]})
    assert r.status_code == 400 and r.json() == {"error": "bad_action"}
    o = (await c.post("/api/stock/my", json={"action": "delete", "take": o["imported"]})).json()
    assert o["t0"] == "" and o["takes"] == [] and await env.kv.get(mystorage.FILE_KEY + "x") is None


async def test_my_tg_page_and_shelf(env):
    c = await login_client(env)
    await seed_syrve(env)
    d = (await c.get("/api/stock/my/tg", params={"from": "2026-10-10", "to": "2026-10-01"})).json()
    assert d["from"] == d["to"] == "2026-10-01" and d["items"][0] == {"id": "a1", "name": "ფქვილი", "unit": "კგ", "semi": False}
    d = (await c.post("/api/stock/my/tg", json={"action": "shelf", "item": "a2", "days": "3"})).json()
    assert d["shelf"] == {"a2": 3}
    r = await c.post("/api/stock/my/tg", json={"action": "shelf", "item": "a2", "days": "1.5"})
    assert r.status_code == 400 and r.json() == {"error": "bad_number"}
    r = await c.post("/api/stock/my/tg", json={"action": "delete", "kind": "buy", "id": "x"})
    assert r.status_code == 400 and r.json() == {"error": "not_found"}
