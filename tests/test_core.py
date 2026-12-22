"""Login, products, settings, orders and history: same answers as the old Worker, and no lost changes."""

import asyncio

from app.core.kv import SKIP
from app.services import auth, store
from conftest import PASSWORD


async def test_session_and_login(client, env):
    r = await client.get("/api/session")
    assert r.json() == {"authed": False, "passwordSet": False}
    assert (await client.post("/api/login", json={"password": "x"})).json() == {"error": "not_set"}

    await auth.set_password(env, PASSWORD)
    r = await client.post("/api/login", json={"password": "wrong"})
    assert r.status_code == 401 and r.json() == {"error": "wrong"}
    r = await client.post("/api/login", json={"password": PASSWORD})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert "HttpOnly" in r.headers["set-cookie"] and "Max-Age=7776000" in r.headers["set-cookie"]
    assert (await client.get("/api/session")).json() == {"authed": True, "passwordSet": True}

    # a new password logs every device out
    await auth.set_password(env, "another-password")
    assert (await client.get("/api/session")).json()["authed"] is False


async def test_login_limit(client, env):
    await auth.set_password(env, PASSWORD)
    for _ in range(10):
        assert (await client.post("/api/login", json={"password": "bad"})).status_code == 401
    r = await client.post("/api/login", json={"password": PASSWORD})
    assert r.status_code == 429 and r.json() == {"error": "too_many"}


async def test_old_password_hash_still_works(client, env):
    """A password record made by the old Worker (PBKDF2-SHA256, 20 000 rounds) is accepted as it is."""
    salt = "00112233445566778899aabbccddeeff"
    await env.kv.put(auth.PW_KEY, {"salt": salt, "hash": auth.hash_password("hello1234", salt), "v": 3})
    assert (await client.post("/api/login", json={"password": "hello1234"})).status_code == 200


async def test_protected_needs_login(client):
    for path in ("/api/base-prices", "/api/order", "/api/log", "/api/settings"):
        r = await client.get(path)
        assert r.status_code == 401 and r.json() == {"error": "unauthorized"}, path
    assert (await client.get("/api/nothing-here")).status_code == 404


async def test_products(authed):
    items = [
        {"id": 1, "name": " ფქვილი ", "basePrice": "12.5", "unit": "unit", "type": "bazaar"},
        {"id": 1, "name": "კარაქი", "netSize": -3, "netUnit": "xx"},
        {"name": "   "},
    ]
    r = await authed.post("/api/base-prices", json={"items": items})
    got = r.json()["items"]
    assert [p["id"] for p in got] == [1, 2]  # the repeated id was repaired, the empty name dropped
    assert got[0]["name"] == "ფქვილი" and got[0]["basePrice"] == 12.5 and got[0]["unit"] == "" and got[0]["type"] == "bazaar"
    assert got[1]["netSize"] == 0 and got[1]["netUnit"] == "კგ" and got[1]["isAlt"] is False
    assert (await authed.get("/api/base-prices")).json()["items"] == got
    assert (await authed.post("/api/base-prices", json={"x": 1})).json() == {"error": "Expected { items: [...] }"}


async def test_settings(authed):
    assert (await authed.get("/api/settings")).json() == {"settings": {"accountantPhone": ""}}
    r = await authed.post("/api/settings", json={"settings": {"accountantPhone": " 555 12 34 56 "}})
    assert r.json() == {"settings": {"accountantPhone": "555 12 34 56"}}
    assert (await authed.post("/api/settings", json={"settings": "x"})).status_code == 400


async def test_order_ops_and_received_goes_to_history(authed, env):
    await store.save_base_prices(env, [{"id": 7, "name": "რუკოლა", "supplier": "ბაზარი", "basePrice": 10}])
    r = await authed.post("/api/order", json={"ops": [{"op": "set", "productId": "7", "qty": "1,5", "unit": "კგ"}]})
    line = r.json()["order"]["items"][0]
    assert line["productId"] == 7 and line["qty"] == 1.5 and line["status"] == "new" and line["source"] == "app"

    await authed.post("/api/order", json={"ops": [{"op": "sent", "productIds": [7]}]})
    r = await authed.post("/api/order", json={"ops": [{"op": "set", "productId": 7, "qty": 2}]})
    assert r.json()["order"]["items"][0]["status"] == "new"  # changed after sending → needs resending

    r = await authed.post("/api/order", json={"ops": [{"op": "received", "productIds": [7]}]})
    assert r.json()["order"]["items"] == []
    log = (await authed.get("/api/log")).json()["items"]
    assert log[0]["kind"] == "order" and log[0]["supplier"] == "ბაზარი" and log[0]["total"] == "20.00"


async def test_parallel_orders_are_all_kept(env):
    """Report point 6: the old app kept 1 of 5 orders added at the same moment."""
    await asyncio.gather(*(store.apply_order_ops(env, [{"op": "set", "productId": i}]) for i in range(1, 6)))
    assert sorted(it["productId"] for it in (await store.load_order(env))["items"]) == [1, 2, 3, 4, 5]


async def test_parallel_log_records_are_all_kept(env):
    await asyncio.gather(*(store.upsert_log(env, {"token": f"t{i}"}) for i in range(20)))
    assert len(await store.load_log(env)) == 20


async def test_log_action(authed, env):
    await store.upsert_log(env, {"token": "abc", "status": "rejected"})
    r = await authed.post("/api/log/action", json={"token": "abc", "action": "resolve"})
    assert r.json()["item"]["status"] == "resolved" and r.json()["item"]["resolvedAt"]
    r = await authed.post("/api/log/action", json={"token": "abc", "action": "reopen"})
    assert r.json()["item"] == {"token": "abc", "status": "rejected", "resolvedAt": None}
    assert (await authed.post("/api/log/action", json={"token": "zzz", "action": "resolve"})).status_code == 404
    assert (await authed.post("/api/log/action", json={"token": "abc", "action": "?"})).status_code == 400


async def test_kv_expiry_and_skip(env):
    await env.kv.put("a", "1", ttl=-1)
    assert await env.kv.get("a") is None
    await env.kv.put("b", {"x": 1})
    assert await env.kv.update("b", lambda v: SKIP) == {"x": 1}
    assert await env.kv.get("b", "json") == {"x": 1}


async def test_whatsapp_number():
    assert store.to_whatsapp_number("555 12 34 56") == "995555123456"
    assert store.to_whatsapp_number("+995 555 123 456") == "995555123456"
    assert store.to_whatsapp_number("00995555123456") == "995555123456"
    assert store.to_whatsapp_number("12") == ""


async def test_pages_are_served(client):
    for path in ("/", "/dashboard/", "/pricecheck", "/privacy"):
        r = await client.get(path)
        assert r.status_code == 200 and "<html" in r.text.lower(), path
    assert (await client.get("/../pyproject.toml")).status_code == 404


async def test_timers_run_without_outside_services(env):
    """Nothing is set up (no Syrve, bank, rs.ge or Gmail): every timer job quietly does nothing, and expired data is cleaned up."""
    from app.jobs.scheduler import every_15_minutes, hourly

    from datetime import UTC, datetime

    from sqlalchemy import update

    from app.core.db import KvEntry

    await env.kv.put("old", "x", ttl=60)
    async with env.db.sessions() as s:  # pretend the minute has passed
        await s.execute(update(KvEntry).where(KvEntry.key == "old").values(expires_at=datetime(2020, 1, 1, tzinfo=UTC)))
        await s.commit()
    await every_15_minutes(env)
    await hourly(env)
    assert await env.kv.get("old") is None


async def test_pages_answer_head(client):
    """Uptime monitors and link checkers ask with HEAD; Cloudflare answered those like GET."""
    r = await client.head("/")
    assert r.status_code == 200 and r.content == b""


async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"ok": True}
