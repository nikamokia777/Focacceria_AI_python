"""Phase 0 of docs/ai-agents-task.md: safety and accounts. Each test showed the problem before it was fixed."""

import asyncio

import httpx
import pytest

from app.main import create_app
from app.services import auth, mystorage, stock, store, telegram
from conftest import PASSWORD
from test_telegram import TEXTS, bot_env, deliver, msg

GROUP = -100
STAFF, STRANGER, CEO = 7, 66, 555
MANAGER_PASSWORD = "manager-password-1"
NEW_PASSWORD = "a-brand-new-password"


def new_client(env) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(env.settings, env=env)), base_url="https://focacceria.test")


async def login(env, role="ceo", password=PASSWORD) -> httpx.AsyncClient:
    c = new_client(env)
    r = await c.post("/api/login", json={"role": role, "password": password})
    assert r.status_code == 200, r.text
    return c


async def ceo_and_manager(env):
    """Both people, each with a password of their own."""
    await auth.set_password(env, PASSWORD)
    ceo = await login(env)
    r = await ceo.post("/api/users", json={"name": "მენეჯერი", "password": "first-password-1"})
    assert r.status_code == 200, r.text
    manager = await login(env, "manager", "first-password-1")
    r = await manager.post("/api/password", json={"current": "first-password-1", "new": MANAGER_PASSWORD})
    assert r.status_code == 200, r.text
    return ceo, manager


def tap(data, user_id=STAFF, chat_id=GROUP, chat_type="group"):
    return {"callback_query": {"id": "q", "from": {"id": user_id, "first_name": "ნინო"}, "data": data,
                               "message": {"message_id": 9, "chat": {"id": chat_id, "type": chat_type}}}}


PENDING = {"status": "open", "number": "0000000101", "summary": "S", "chatId": GROUP, "sourceMessageId": 1, "hasPhoto": False,
           "resultMessageId": 9, "createdAt": "2026-10-01T10:00:00.000Z", "seller": "შპს ა", "total": "21.00", "date": "2026-10-01",
           "baseIds": [], "rows": []}


async def bot(make_env_with, **over):
    return await bot_env(make_env_with, **{"GROUP_CHAT_ID": str(GROUP), "CEO_CHAT_ID": str(CEO), "TELEGRAM_STAFF_IDS": "8, 9", **over})


# ── 1. only staff may use the bot ────────────────────────────────────────────
@pytest.mark.parametrize(("chat_id", "chat_type"), [(STRANGER, "private"), (-200, "group"), (-200, "supergroup")])
async def test_strangers_cannot_use_the_bot(make_env_with, chat_id, chat_type):
    env, fake = await bot(make_env_with)
    await store.save_base_prices(env, [{"id": 1, "name": "რუკოლა", "basePrice": 10}])
    await env.kv.put("pending:aaaaaaaaaaaa", PENDING)
    c = new_client(env)
    await deliver(env, c, msg("რუკოლა 2კგ", chat_type=chat_type, chat_id=chat_id, user_id=STRANGER))
    await deliver(env, c, msg("0988938607", chat_type=chat_type, chat_id=chat_id, user_id=STRANGER))  # rs.ge is never asked
    await deliver(env, c, msg("", chat_type=chat_type, chat_id=chat_id, user_id=STRANGER, photo=[{"file_id": "x"}]))
    await deliver(env, c, tap("a:aaaaaaaaaaaa", STRANGER, chat_id, chat_type))
    assert (await store.load_order(env))["items"] == []
    assert (await env.kv.get("pending:aaaaaaaaaaaa", "json"))["status"] == "open" and await store.load_log(env) == []
    assert not fake.sent("getFile")


async def test_button_without_its_chat_is_refused(make_env_with):
    env, _ = await bot(make_env_with)
    await env.kv.put("pending:aaaaaaaaaaaa", PENDING)
    update = tap("a:aaaaaaaaaaaa")
    del update["callback_query"]["message"]
    await deliver(env, new_client(env), update)
    assert (await env.kv.get("pending:aaaaaaaaaaaa", "json"))["status"] == "open"


@pytest.mark.parametrize(("user_id", "chat_id", "chat_type"), [(STAFF, GROUP, "supergroup"), (8, 8, "private"), (CEO, CEO, "private")])
async def test_staff_can_use_the_bot(make_env_with, user_id, chat_id, chat_type):
    env, _ = await bot(make_env_with)
    await store.save_base_prices(env, [{"id": 1, "name": "რუკოლა", "basePrice": 10}])
    await env.kv.put("pending:aaaaaaaaaaaa", PENDING)
    c = new_client(env)
    await deliver(env, c, msg("რუკოლა 2კგ", chat_type=chat_type, chat_id=chat_id, user_id=user_id))
    await deliver(env, c, tap("a:aaaaaaaaaaaa", user_id, chat_id, chat_type))
    assert len((await store.load_order(env))["items"]) == 1
    assert (await store.get_log_record(env, "aaaaaaaaaaaa"))["status"] == "approved"


async def test_a_stranger_is_told_only_their_own_id(make_env_with):
    """So a new employee can send the number to the owner, who adds it to TELEGRAM_STAFF_IDS."""
    env, fake = await bot(make_env_with)
    await deliver(env, new_client(env), msg("გამარჯობა", chat_type="private", chat_id=STRANGER, user_id=STRANGER))
    assert len(fake.sent()) == 1 and str(STRANGER) in fake.sent()[0]["text"]


# ── 2. the alarm group comes only from the settings ──────────────────────────
async def test_a_new_group_does_not_become_the_alarm_group(make_env_with):
    env, _ = await bot(make_env_with, GROUP_CHAT_ID="")
    await env.kv.put("group_chat_id", "-999")  # remembered by the old version
    await deliver(env, new_client(env), msg("გამარჯობა", chat_id=-200, user_id=STRANGER))
    assert await env.kv.get("group_chat_id") == "-999"
    assert not await stock.group_chat_id(env)


# ── 3. one waybill counts once ───────────────────────────────────────────────
def approved(token, number, at="2026-12-06T10:00:00.000Z", status="approved"):
    return {"token": token, "kind": "waybill", "number": number, "status": status, "seller": "შპს ა", "sellerTin": "1", "decidedAt": at,
            "rows": [{"n": "ფქვილი", "c": "", "q": 10, "u": "კგ", "p": 2}]}


async def test_waybill_approved_twice_counts_once(env):
    await store.upsert_log(env, approved("t1", "0000000101"))
    await store.upsert_log(env, approved("t2", "ელ-0000000101", "2026-12-07T10:00:00.000Z"))
    await store.upsert_log(env, approved("t3", "0000000102"))
    assert set(await mystorage.sync_approved(env)) == {"t1", "t3"}  # the first approval stays
    assert set(await mystorage.sync_approved(env)) == {"t1", "t3"}


async def test_waybills_already_counted_twice_are_repaired(env):
    line = {"seller": "", "tin": "", "lines": []}
    await env.kv.put(mystorage.WB_KEY, {"items": {"t2": {"n": "0000000101", "at": "2026-12-07 10:00", **line}, "t1": {"n": "0000000101", "at": "2026-12-06 10:00", **line},
                                                  "t9": {"n": "", "at": "2026-12-06 10:00", **line}, "t8": {"n": "", "at": "2026-12-06 10:00", **line}}})
    assert set(await mystorage.sync_approved(env)) == {"t1", "t8", "t9"}  # waybills without a number are never treated as the same one


async def test_second_approval_counts_when_the_first_is_taken_back(env):
    await store.upsert_log(env, approved("t1", "0000000101"))
    await store.upsert_log(env, approved("t2", "0000000101", "2026-12-07T10:00:00.000Z"))
    await mystorage.sync_approved(env)
    await store.upsert_log(env, approved("t1", "0000000101", status="rejected"))
    assert set(await mystorage.sync_approved(env)) == {"t2"}


async def test_two_people_pressing_approve_together(make_env_with):
    """The same message, two taps at the same moment: one decision, one notice to the CEO."""
    env, fake = await bot(make_env_with)
    await env.kv.put("pending:aaaaaaaaaaaa", PENDING)
    c, secret = new_client(env), await telegram.webhook_secret(env)
    await asyncio.gather(*(c.post("/telegram-webhook", json=tap("a:aaaaaaaaaaaa", u), headers={"x-telegram-bot-api-secret-token": secret}) for u in (7, 8, 9)))
    await asyncio.gather(*list(env.background))
    assert len([m for m in fake.sent() if m["chat_id"] == str(CEO)]) == 1


# ── 4. the login limit, and longer passwords ─────────────────────────────────
async def test_login_limit_holds_for_simultaneous_tries(client, env):
    await auth.set_password(env, PASSWORD)
    codes = [r.status_code for r in await asyncio.gather(*(client.post("/api/login", json={"password": f"bad-{i}"}) for i in range(40)))]
    assert codes.count(401) == 10 and codes.count(429) == 30


async def test_login_limit_cannot_be_reset_with_a_made_up_address(client, env):
    """The site is behind Caddy now, not Cloudflare: these headers come straight from the visitor."""
    await auth.set_password(env, PASSWORD)
    codes = []
    for i in range(12):
        r = await client.post("/api/login", json={"password": "bad"}, headers={"CF-Connecting-IP": f"10.0.0.{i}", "X-Real-IP": f"10.0.1.{i}"})
        codes.append(r.status_code)
    assert codes[-1] == 429


async def test_right_passwords_do_not_use_up_the_limit(client, env):
    await auth.set_password(env, PASSWORD)
    for _ in range(15):
        assert (await client.post("/api/login", json={"password": PASSWORD})).status_code == 200


async def test_bot_refuses_short_passwords(make_env_with):
    env, fake = await bot(make_env_with)
    c = new_client(env)
    await deliver(env, c, msg("/password short-pass1", chat_type="private", chat_id=CEO, user_id=CEO))
    assert "12" in fake.sent()[-1]["text"] and not await auth.password_is_set(env)
    await deliver(env, c, msg(f"/password {NEW_PASSWORD}", chat_type="private", chat_id=CEO, user_id=CEO))
    assert fake.sent()[-1]["text"] == TEXTS["ka"]["pwSet"]
    await login(env, "ceo", NEW_PASSWORD)


# ── 5. pages that tell strangers about the app ───────────────────────────────
async def test_documentation_and_status_are_closed(client):
    for path in ("/api/docs", "/api/openapi.json", "/docs", "/redoc", "/openapi.json"):
        assert (await client.get(path)).status_code == 404, path
    assert (await client.get("/api/status")).status_code == 401
    assert (await client.get("/api/health")).status_code == 200


# ── 6. two people editing the same list ──────────────────────────────────────
async def test_products_are_not_overwritten_by_an_older_page(env):
    a, b = await ceo_and_manager(env)
    first = (await a.post("/api/base-prices", json={"items": [{"id": 1, "name": "ფქვილი", "basePrice": 1}]})).json()
    seen = (await b.get("/api/base-prices")).json()
    assert seen["version"] == first["version"]
    saved = await a.post("/api/base-prices", json={"items": [{"id": 1, "name": "ფქვილი", "basePrice": 2}], "version": first["version"]})
    assert saved.status_code == 200 and saved.json()["version"] != first["version"]
    late = await b.post("/api/base-prices", json={"items": [{"id": 1, "name": "ფქვილი", "basePrice": 9}], "version": seen["version"]})
    assert late.status_code == 409 and late.json()["error"] == "conflict"
    assert (await store.load_base_prices(env))[0]["basePrice"] == 2


async def test_dashboard_data_is_not_overwritten_by_an_older_page(env):
    a, b = await ceo_and_manager(env)
    url = "/api/dash/data/fixed"
    v0 = (await a.get(url)).json()["version"]
    assert (await a.put(url, json={"value": {"n": 1}, "version": v0, "page": "pa"})).status_code == 200
    late = await b.put(url, json={"value": {"n": 2}, "version": v0, "page": "pb"})
    assert late.status_code == 409 and late.json()["error"] == "conflict"
    # the same page saving again before it heard the answer to its first save is not a conflict with itself
    assert (await a.put(url, json={"value": {"n": 3}, "version": v0, "page": "pa"})).status_code == 200
    got = (await b.get(url)).json()
    assert got["value"] == {"n": 3}
    assert (await b.put(url, json={"value": {"n": 4}, "version": got["version"], "page": "pb"})).status_code == 200
    assert (await a.put(url, json={"value": {"n": 5}, "version": v0, "page": "pa"})).status_code == 409


async def test_simultaneous_saves_one_wins(env):
    a, b = await ceo_and_manager(env)
    v = (await a.get("/api/dash/data/fixed")).json()["version"]
    rs = await asyncio.gather(*(c.put("/api/dash/data/fixed", json={"value": {"n": i}, "version": v, "page": f"p{i}"}) for i, c in enumerate([a, b] * 5)))
    assert sorted(r.status_code for r in rs) == [200] + [409] * 9


async def test_a_task_added_by_the_bot_is_not_a_conflict(env):
    a, _ = await ceo_and_manager(env)
    url = "/api/dash/data/tasks"
    await a.put(url, json={"value": {"daily": [], "overall": [{"id": "a"}]}, "version": 0, "page": "pa"})
    seen = (await a.get(url)).json()
    await asyncio.sleep(0.01)
    tid = await stock.add_check_task(env, "შემოწმება", "ბოტი")
    r = await a.put(url, json={"value": {"daily": [], "overall": [{"id": "a", "done": True}]}, "version": seen["version"], "loadedAt": seen["at"], "page": "pz"})
    assert r.status_code == 200
    assert [t["id"] for t in (await a.get(url)).json()["value"]["overall"]] == ["a", tid]


# ── 7. the photo model is a setting ──────────────────────────────────────────
async def test_photo_model_comes_from_the_settings(make_env_with):
    seen = []

    def gemini(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "0988938607"}]}}]})

    env = await make_env_with(gemini, GEMINI_API_KEY="k", AI_MODEL_PHOTO="some-model")
    assert await telegram.read_waybill_number(env, "AAAA", "image/jpeg") == "0988938607"
    assert seen == ["/v1beta/models/some-model:generateContent"]


# ── 8. personal logins ───────────────────────────────────────────────────────
async def test_the_old_shared_password_becomes_the_ceos_first_one(client, env):
    salt = "00112233445566778899aabbccddeeff"
    await env.kv.put(auth.PW_KEY, {"salt": salt, "hash": auth.hash_password("hello1234", salt), "v": 3})
    r = await client.post("/api/login", json={"role": "ceo", "password": "hello1234"})
    assert r.status_code == 200 and r.json() == {"ok": True, "mustChange": True}
    # nothing else works until it is changed
    r = await client.get("/api/order")
    assert r.status_code == 403 and r.json() == {"error": "must_change_password"}
    assert (await client.post("/api/password", json={"current": "wrong", "new": NEW_PASSWORD})).json() == {"error": "wrong"}
    assert (await client.post("/api/password", json={"current": "hello1234", "new": "short"})).json()["error"] == "too_short"
    assert (await client.post("/api/password", json={"current": "hello1234", "new": NEW_PASSWORD})).status_code == 200
    assert (await client.get("/api/order")).status_code == 200  # still logged in on this device
    assert (await new_client(env).post("/api/login", json={"role": "ceo", "password": "hello1234"})).status_code == 401
    await login(env, "ceo", NEW_PASSWORD)


async def test_the_same_password_cannot_be_kept(env):
    await auth.set_password(env, PASSWORD)
    c = await login(env)
    assert (await c.post("/api/password", json={"current": PASSWORD, "new": PASSWORD})).json() == {"error": "same"}


async def test_password_change_logs_out_the_other_devices(env):
    await auth.set_password(env, PASSWORD)
    here, there = await login(env), await login(env)
    assert (await here.post("/api/password", json={"current": PASSWORD, "new": NEW_PASSWORD})).status_code == 200
    assert (await here.get("/api/order")).status_code == 200 and (await there.get("/api/order")).status_code == 401


async def test_password_change_counts_wrong_tries(env):
    await auth.set_password(env, PASSWORD)
    c = await login(env)
    codes = [(await c.post("/api/password", json={"current": f"bad-{i}", "new": NEW_PASSWORD})).status_code for i in range(12)]
    assert codes[-1] == 429


async def test_ceo_and_manager_log_in_and_the_server_knows_who(env):
    ceo, manager = await ceo_and_manager(env)
    assert (await ceo.get("/api/me")).json()["user"]["role"] == "ceo"
    me = (await manager.get("/api/me")).json()["user"]
    assert me["role"] == "manager" and me["name"] == "მენეჯერი"
    # one person's password does not open the other's account
    assert (await new_client(env).post("/api/login", json={"role": "ceo", "password": MANAGER_PASSWORD})).status_code == 401
    assert (await new_client(env).post("/api/login", json={"role": "manager", "password": PASSWORD})).status_code == 401
    assert (await new_client(env).post("/api/login", json={"role": "boss", "password": PASSWORD})).status_code == 401


async def test_changes_are_logged_with_the_person(env, caplog):
    _, manager = await ceo_and_manager(env)
    caplog.set_level("INFO", logger="focacceria.access")
    await manager.post("/api/order", json={"ops": []})
    line = next(r.getMessage() for r in caplog.records if "/api/order" in r.getMessage())
    assert "manager" in line and "POST" in line


async def test_only_the_ceo_manages_users(env):
    ceo, manager = await ceo_and_manager(env)
    assert (await manager.get("/api/users")).status_code == 403
    assert (await manager.post("/api/users", json={"name": "x", "password": NEW_PASSWORD})).status_code == 403
    users = (await ceo.get("/api/users")).json()["users"]
    assert [u["role"] for u in users] == ["ceo", "manager"] and not any("hash" in k for u in users for k in u)
    uid = users[1]["id"]
    assert (await manager.post(f"/api/users/{uid}", json={"active": True})).status_code == 403
    assert (await ceo.post("/api/users", json={"name": "y", "password": NEW_PASSWORD})).json() == {"error": "manager_exists"}


async def test_disabled_manager_is_out_at_once(env):
    ceo, manager = await ceo_and_manager(env)
    uid = (await ceo.get("/api/users")).json()["users"][1]["id"]
    assert (await ceo.post(f"/api/users/{uid}", json={"active": False})).status_code == 200
    assert (await manager.get("/api/order")).status_code == 401
    assert (await new_client(env).post("/api/login", json={"role": "manager", "password": MANAGER_PASSWORD})).status_code == 401
    # another person takes the job
    r = await ceo.post("/api/users", json={"name": "ახალი", "password": "second-manager-1"})
    assert r.status_code == 200
    await login(env, "manager", "second-manager-1")
    assert (await ceo.post(f"/api/users/{uid}", json={"active": True})).json() == {"error": "manager_exists"}


async def test_ceo_gives_the_manager_a_new_password(env):
    ceo, manager = await ceo_and_manager(env)
    uid = (await ceo.get("/api/users")).json()["users"][1]["id"]
    assert (await ceo.post(f"/api/users/{uid}", json={"password": "short"})).json()["error"] == "too_short"
    assert (await ceo.post(f"/api/users/{uid}", json={"password": "given-by-the-ceo"})).status_code == 200
    assert (await manager.get("/api/order")).status_code == 401
    r = await new_client(env).post("/api/login", json={"role": "manager", "password": "given-by-the-ceo"})
    assert r.json() == {"ok": True, "mustChange": True}


async def test_the_ceo_cannot_lock_themself_out(env):
    ceo, _ = await ceo_and_manager(env)
    uid = (await ceo.get("/api/users")).json()["users"][0]["id"]
    assert (await ceo.post(f"/api/users/{uid}", json={"active": False})).status_code == 400
    assert (await ceo.get("/api/order")).status_code == 200


async def test_bot_password_recovers_only_the_ceo(make_env_with):
    env, _ = await bot(make_env_with)
    ceo, manager = await ceo_and_manager(env)
    await deliver(env, ceo, msg(f"/password {NEW_PASSWORD}", chat_type="private", chat_id=CEO, user_id=CEO))
    assert (await ceo.get("/api/order")).status_code == 401 and (await manager.get("/api/order")).status_code == 200
    await login(env, "ceo", NEW_PASSWORD)


async def test_passwords_are_stored_as_argon2(env):
    await auth.set_password(env, PASSWORD)
    user = await auth.active_user(env, "ceo")
    assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash
