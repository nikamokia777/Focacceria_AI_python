"""Dashboard routes over HTTP: typed data, PDF files, errors, and the bank sync with a fake bank."""

import json

import httpx

from app.core.env import Env
from app.main import create_app
from app.services import auth, bank
from conftest import PASSWORD


async def login_client(env: Env) -> httpx.AsyncClient:
    app = create_app(env.settings, env=env)
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://focacceria.test")
    await auth.set_password(env, PASSWORD)
    assert (await c.post("/api/login", json={"password": PASSWORD})).status_code == 200
    return c


async def test_dash_needs_login(client):
    for path in ("/api/dash/data/fixed", "/api/dash/syrve/live", "/api/dash/docs", "/api/dash/salaries"):
        r = await client.get(path)
        assert r.status_code == 401 and r.json() == {"error": "unauthorized"}, path


async def test_data_round_trip(authed, env):
    r = await authed.put("/api/dash/data/fixed", json={"value": {"items": [{"id": 1, "name": "ქირა", "amount": 1500}]}})
    assert r.status_code == 200 and r.json() == {"ok": True}
    r = await authed.get("/api/dash/data/fixed")
    assert r.json()["value"] == {"items": [{"id": 1, "name": "ქირა", "amount": 1500}]} and r.json()["at"].endswith("Z")
    assert r.headers["cache-control"] == "no-store"
    assert (await authed.get("/api/dash/data/nope")).status_code == 404
    assert (await authed.put("/api/dash/data/fixed", json={"nothing": 1})).json() == {"error": "Expected { value }"}
    big = await authed.put("/api/dash/data/fixed", json={"value": "x" * 1_000_001})
    assert big.status_code == 400 and big.json() == {"error": "Too much data"}


async def test_staff_bumps_debts_version(authed, env):
    before = await bank.load_version(env)
    await authed.put("/api/dash/data/staff", json={"value": {"employees": []}})
    assert await bank.load_version(env) != before


async def test_tasks_keep_what_the_bot_added(authed, env):
    """A page loaded at 10:00 saves its list; the bot added a task at 10:05 → it is kept."""
    await env.kv.put("dash:data:tasks", {"overall": [{"id": "a", "note": "old"}, {"id": "b", "note": "bot note", "botAt": "2026-12-21T10:05:00Z"}]})
    r = await authed.put("/api/dash/data/tasks", json={"value": {"overall": [{"id": "a", "note": "edited"}]}, "loadedAt": "2026-12-21T10:00:00Z"})
    assert r.status_code == 200
    saved = await env.kv.get("dash:data:tasks", "json")
    assert [t["id"] for t in saved["overall"]] == ["a", "b"] and saved["overall"][0]["note"] == "edited"


async def test_pdf_files(authed):
    assert (await authed.post("/api/dash/files?name=a.pdf", content=b"not a pdf")).status_code == 415
    assert (await authed.post("/api/dash/files", content=b"")).json() == {"error": "empty"}
    r = await authed.post("/api/dash/files?name=ხელშეკრულება:1.pdf", content=b"%PDF-1.4 test")
    meta = r.json()
    assert r.status_code == 200 and meta["name"] == "ხელშეკრულება 1.pdf" and meta["size"] == 13
    got = await authed.get(f"/api/dash/files/{meta['id']}")
    assert got.content == b"%PDF-1.4 test" and got.headers["content-type"] == "application/pdf"
    assert (await authed.get("/api/dash/files/zzz")).json() == {"error": "bad id"}
    assert (await authed.delete(f"/api/dash/files/{meta['id']}")).json() == {"ok": True}
    assert (await authed.get(f"/api/dash/files/{meta['id']}")).status_code == 404


async def test_ranges_and_unknown_paths(authed):
    r = await authed.get("/api/dash/syrve/live?from=2026-12-10&to=2026-12-01")
    assert r.status_code == 400 and r.json() == {"error": "bad range"}
    assert (await authed.get("/api/dash/syrve/employees?month=2026-1")).json() == {"error": "bad month"}
    assert (await authed.get("/api/dash/expenses?from=2026-13-01&to=2026-12-01")).json() == {"error": "bad range"}
    r = await authed.get("/api/dash/no/such/thing")
    assert r.status_code == 404 and r.json() == {"error": "Not found"}


async def test_outside_service_error_is_502(authed):
    """Syrve isn't set up in tests: the Dashboard answers 502 with the reason, like the old Worker."""
    r = await authed.get("/api/dash/syrve/monthly")
    assert r.status_code == 502 and "Syrve is not configured" in r.json()["error"]


async def test_debts_page_without_bank(authed):
    r = await authed.get("/api/dash/syrve/debts")
    body = r.json()
    assert r.status_code == 200 and body["total"] == 0 and body["waybills"] == {"configured": False}


async def test_bank_settings(authed):
    r = await authed.put("/api/dash/bank/settings", json={"bogAccounts": "ge11bg0000000000000001, bad; GE11BG0000000000000001", "historyFrom": "2026-09-01"})
    assert r.json() == {"settings": {"bogAccounts": ["GE11BG0000000000000001"], "historyFrom": "2026-09-01"}}
    r = await authed.get("/api/dash/bank/settings")
    assert r.json()["configured"] == {"bog": False, "tbc": False}


async def test_bank_sync_with_fake_bog(make_env_with):
    """One sync step reads BOG's statement, keeps outgoing and incoming payments apart and remembers where it stopped."""
    calls = []

    def bog(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.host == "account.bog.ge":
            return httpx.Response(200, json={"access_token": "t"})
        records = [
            {"EntryId": "1", "EntryDate": "2026-12-01T00:00:00", "EntryAmountDebit": 120.5, "DocumentNomination": "ინვოისი",
             "BeneficiaryDetails": {"Name": "შპს მომწოდებელი", "Inn": "204000001", "AccountNumber": "GE22TB0000000000000002"}, "SenderDetails": {"Inn": "400000001"}},
            {"EntryId": "2", "EntryDate": "2026-12-02T00:00:00", "EntryAmountCredit": 300, "DocumentNomination": "Wolt payout",
             "SenderDetails": {"Name": "WOLT GEORGIA", "Inn": "405000000"}, "BeneficiaryDetails": {"Inn": "400000001"}},
            {"EntryId": "3", "EntryDate": "2026-12-03T00:00:00", "EntryAmountDebit": 499,
             "EntryComment": "გადახდა - თანხა: GEL 499; MCC: 5732; ობიექტი: SHOP; თარიღი: 02/12/2026 19:21:13; ბარათის ნომერი: 55832*******3094"},
        ]
        frm, to = request.url.path.split("/")[-2:]  # like the real bank, only the asked period (a sync can span 2 months)
        records = [x for x in records if frm <= x["EntryDate"][:10] <= to]
        return httpx.Response(200, json={"Id": 7, "Count": len(records), "Records": records})

    env = await make_env_with(bog, BOG_CLIENT_ID="id", BOG_CLIENT_SECRET="secret", TZ_OFFSET="4")
    await bank.save_bank_settings(env, {"bogAccounts": ["GE11BG0000000000000001"], "historyFrom": "2026-12-01"})
    r = await bank.sync_step(env)
    assert r["saved"] == 2 and not r["state"]["errors"], r
    rows = await bank.load_payments(env, "2026-12-01")
    assert [x[0] for x in rows] == ["bog:1", "bog:3"]
    assert rows[1][3] == "c:SHOP" and rows[1][5][0] == "3094"
    incoming = await bank.load_incoming(env)
    assert incoming == [["bog:2", "2026-12-02", 30000, "wolt", "WOLT GEORGIA"]]
    agg = await env.kv.get(bank.AGG_KEY, "json")
    assert agg["t:204000001"][:2] == [1, 12050]
    # a second run reads the overlap again but saves nothing twice
    await bank.sync_step(env)
    assert len(await bank.load_payments(env, "2026-12-01")) == 2
    assert json.dumps(calls).count("statement") >= 2
