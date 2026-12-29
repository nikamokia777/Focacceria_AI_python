"""Step 0 of the technical task (docs: Focacceria-technical-task.docx), one test group per task.

0.7: when Syrve's sales are missing, MyStorage is incomplete and no correction may be saved from it.
"""

from app.core.js import ms
from app.services import mystorage, stock
from test_dashboard import login_client
from test_storage_routes import seed_syrve


async def _syrve_answers(env, today, sold):
    """Syrve's sales of today and its recipe list, already in the cache, as if Syrve had answered."""
    await env.kv.put(f"dash:cache:myout2:{today}:{today}", {"by": {"a1": {today: [sold, 0]}}, "dish": {}, "dishError": "", "_at": ms()})


async def _syrve_down(env, today):
    """Tests have no Syrve address, so without the cache every Syrve read fails like a Syrve that doesn't answer."""
    await env.kv.delete(f"dash:cache:myout2:{today}:{today}")


async def test_0_7_corrections_wait_for_syrve_sales(env):
    c = await login_client(env)
    today = await seed_syrve(env)
    yesterday = mystorage.add_days(today, -1)  # a stocktake before opening compares with Syrve's stock at the end of yesterday
    await env.kv.put(f"{stock.CACHE_KEY}:{yesterday}", {**(await env.kv.get(stock.CACHE_KEY, "json")), "day": yesterday})
    # MyStorage starts today before opening, so today's sales must come from Syrve
    r = await c.post("/api/stock/my", json={"action": "import", "day": today, "mode": "open", "rows": [{"id": "a1", "counted": "10"}]})
    assert r.status_code == 200 and r.json()["t0"] == today

    # Syrve answers: 2 kg sold → 8 kg; a typed amount and a second stocktake are taken
    await _syrve_answers(env, today, 2)
    d = (await c.get("/api/stock")).json()
    assert d["my"]["error"] == "" and d["items"][0]["my"] == 8
    d = (await c.post("/api/stock", json={"id": "a1", "my": "7"})).json()
    assert d["items"][0]["my"] == 7 and d["items"][0]["myParts"]["edit"] == -1
    r = await c.post("/api/stock/my", json={"action": "import", "day": today, "mode": "close", "rows": [{"id": "a1", "counted": "6"}]})
    assert r.status_code == 200
    take = r.json()["imported"]

    # Syrve stops answering: the sales are missing, so MyStorage shows too much and says so
    await _syrve_down(env, today)
    d = (await c.get("/api/stock")).json()
    assert d["my"]["error"] and d["items"][0]["my"] == 9  # 10 counted, sales missing, −1 by hand
    edits_before = (await mystorage.load_state(env))["edits"]

    # a typed amount would be wrong by the missing sales: refused, nothing saved
    r = await c.post("/api/stock", json={"id": "a1", "my": "7"})
    assert r.status_code == 400 and r.json() == {"error": "syrve_missing"}
    # a new stocktake would compare the count with a wrong MyStorage: refused, nothing kept
    r = await c.post("/api/stock/my", json={"action": "import", "day": today, "mode": "close", "rows": [{"id": "a1", "counted": "5"}]})
    assert r.status_code == 400 and r.json() == {"error": "syrve_missing"}
    assert len((await c.get("/api/stock/my")).json()["takes"]) == 2
    # "give MyStorage the counted amount" from the stocktake: refused too
    r = await c.post("/api/stock/my", json={"action": "fix", "take": take, "id": "a1"})
    assert r.status_code == 400 and r.json() == {"error": "syrve_missing"}
    assert (await mystorage.load_state(env))["edits"] == edits_before

    # what doesn't use the count still works: a minimum, and marking a stocktake line as checked
    d = (await c.post("/api/stock", json={"id": "a1", "min": "3"})).json()
    assert d["items"][0]["min"] == 3
    r = await c.post("/api/stock/my", json={"action": "confirm", "take": take, "side": "s", "ids": ["a1"]})
    assert r.status_code == 200

    # Syrve answers again: the same correction is saved
    await _syrve_answers(env, today, 2)
    r = await c.post("/api/stock/my", json={"action": "fix", "take": take, "id": "a1"})
    assert r.status_code == 200
    assert (await c.get("/api/stock")).json()["items"][0]["my"] == 6
