"""The Telegram bot: texts and summaries against the old code, then whole conversations with a fake Telegram."""

import asyncio
import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.services import mystorage, stock, store, telegram
from app.services.telegram_texts import TEXTS
from js_compare.harness import OLD_SRC, needs_node, run_js, same
from test_dashboard import login_client

# ── against the old code ─────────────────────────────────────────────────────
EXTRA = """
export function allTexts(lang, args) {
  const o = {};
  for (const [k, v] of Object.entries(TEXTS[lang])) o[k] = typeof v === "function" ? v(...args) : v;
  return o;
}
export const wa = (kind, p) => WHATSAPP[kind](p);
"""


@pytest.fixture
def old_bot():
    """A copy of the old telegram.js with its inner helpers exported, next to the old modules it imports."""
    src = (OLD_SRC / "telegram.js").read_text(encoding="utf-8")
    for name in ("mySummary", "stockSummary", "goodsLine"):
        src = src.replace(f"\nfunction {name}(", f"\nexport function {name}(")
    copy = OLD_SRC / "_test_telegram.mjs"
    copy.write_text(src + EXTRA, encoding="utf-8")
    yield copy.name
    copy.unlink()


BASE = [{"id": 1, "name": "პომიდორი ჩერი", "nameRs": "", "code": "", "basePrice": 6.5, "supplier": "შპს ა", "phone": "599000001"},
        {"id": 2, "name": "პომიდორი", "nameRs": "Tomato", "code": "T1", "basePrice": "4", "supplier": "შპს ა", "phone": "599000001"},
        {"id": 3, "name": "მოცარელა", "nameRs": "", "code": "", "basePrice": 0, "supplier": "შპს ბ", "phone": ""},
        {"id": 4, "name": "ზე", "nameRs": "", "code": "", "basePrice": 3}]
GOODS = [{"name": "პომიდორი ჩერი 250გ", "code": "", "quantity": 3, "price": 7.0, "amount": 21, "unitId": "2", "unitText": ""},
         {"name": "რაღაც", "code": "t1", "quantity": 1.23456, "price": 4.004, "amount": 0, "unitId": "1", "unitText": ""},
         {"name": "მოცარელა <ახალი>", "code": "", "quantity": 2, "price": 10, "amount": 20, "unitId": "99", "unitText": "შეკვრა"},
         {"name": "უცნობი", "code": "", "quantity": 1, "price": 2.125, "amount": 0, "unitId": "3", "unitText": ""},
         {"name": "პომიდორი", "code": "", "quantity": 5, "price": 3.5, "amount": 17.5, "unitId": "2", "unitText": ""}] \
    + [{"name": f"სხვა {i}", "code": "", "quantity": 1, "price": 1, "amount": 1, "unitId": "1", "unitText": ""} for i in range(45)]
WAYBILL = {"number": "0000000101", "sellerName": "შპს ა & ბ", "fullAmount": 0, "status": "-1"}
MY_LINES = [{"name": "პომიდორი", "qty": 3, "unit": "კგ", "item": "a2", "itemName": "პომიდორი", "itemUnit": "кг", "itemQty": 3, "total": 18,
             "unitPrice": 6, "prevPrice": 5.5},
            {"name": "ხახვი", "qty": 2, "unit": "", "item": "a5", "itemName": "ხახვი", "itemUnit": "kg", "itemQty": 2, "total": 4, "unitPrice": 2, "prevPrice": 2},
            {"name": "ნიორი", "qty": None, "unit": "", "item": "a4", "itemName": "ნიორი", "itemUnit": "ც", "itemQty": None, "total": None},
            {"name": "რძე", "qty": 2, "unit": "ლ", "item": "a6", "itemName": "რძე", "itemUnit": "კგ", "itemQty": None, "total": 5},
            {"name": "უცნობი <x>", "qty": 1.5, "unit": "", "item": None},
            {"name": "ზეთი", "qty": 1, "unit": "ლ", "item": "a3", "itemName": "ზეთი", "itemUnit": "ლ", "itemQty": 1, "total": None},
            {"name": "ფქვილი", "qty": 2, "unit": "კგ", "item": "a1", "itemName": "ფქვილი", "itemUnit": "კგ", "itemQty": 2, "total": 3, "unitPrice": 1.5,
             "prevPrice": 1.62}]
COOK_LINES = [{"name": "პესტო", "qty": 2, "unit": "კგ", "item": "s1", "itemName": "პესტო ნ/ფ", "itemUnit": "კგ", "itemQty": 2, "exp": "2026-10-09"}]
ALARM = {"name": "ფქვილი <1>", "live": 2.3456, "min": 5, "unit": "კგ", "prio": "red"}
REC = {"number": "0000000101", "date": "2026-10-02", "comment": "დაზიანებული & ცუდი", "seller": "შპს ა", "total": "21.00", "by": "ნინო"}


@needs_node
def test_texts_and_summaries_same_as_old(old_bot):
    args = ["ნინო", "პესტო"]
    rows = telegram.compare_goods(GOODS, BASE)
    calls = [("allTexts", ["ka", args]), ("allTexts", ["en", args]), ("compareGoods", [GOODS, BASE]),
             ("buildSummary", ["$t", WAYBILL, rows]), ("buildSummary", ["$t", {**WAYBILL, "fullAmount": 99.995, "status": 1}, rows[:4]]),
             ("mySummary", ["$t", "buy", MY_LINES]), ("mySummary", ["$t", "cook", COOK_LINES]),
             ("stockSummary", ["$t", ALARM]), ("stockSummary", ["$t", {**ALARM, "prio": "", "unit": ""}]),
             ("wa", ["d", REC]), ("wa", ["a", REC]), ("wa", ["a", {"number": "1"}]), ("wa", ["d", {"number": "1"}])]
    # "$t" = the Georgian texts object of the old module
    src = (OLD_SRC / old_bot).read_text(encoding="utf-8")
    (OLD_SRC / old_bot).write_text(src + "\nconst $t = TEXTS.ka;\nexport const call = (fn, args) => ({ buildSummary, mySummary, stockSummary })[fn]($t, ...args);\n",
                                   encoding="utf-8")
    old = run_js(old_bot, [(fn, a) if not (a and a[0] == "$t") else ("call", [fn, a[1:]]) for fn, a in calls])
    t = telegram.texts(type("E", (), {"settings": type("S", (), {"BOT_LANG": ""})()})())
    tka = dict(TEXTS["ka"])

    def flat(d):  # JavaScript ignores extra arguments: give each text only as many as it takes
        return {k: (v(*args[:v.__code__.co_argcount]) if callable(v) else v) for k, v in d.items()}

    new = [flat(TEXTS["ka"]), flat(TEXTS["en"]), rows,
           telegram.build_summary(tka, WAYBILL, rows), telegram.build_summary(tka, {**WAYBILL, "fullAmount": 99.995, "status": 1}, rows[:4]),
           telegram.my_summary(tka, "buy", MY_LINES), telegram.my_summary(tka, "cook", COOK_LINES),
           telegram.stock_summary(tka, ALARM), telegram.stock_summary(tka, {**ALARM, "prio": "", "unit": ""}),
           telegram.WHATSAPP["d"](REC), telegram.WHATSAPP["a"](REC), telegram.WHATSAPP["a"]({"number": "1"}), telegram.WHATSAPP["d"]({"number": "1"})]
    for i, (a, b) in enumerate(zip(new, old, strict=True)):
        assert same(a, b), (calls[i][0], a, b)
    assert t["noCeo"] != tka["noCeo"]  # the CEO texts were changed on purpose (bug 5)


# ── conversations with a fake Telegram ───────────────────────────────────────
class FakeTelegram:
    """Answers the Bot API like Telegram and keeps every call."""

    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.next_id = 100

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.host != "api.telegram.org":
            raise AssertionError(f"unexpected call: {request.url}")
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content or b"{}")
        self.calls.append((method, body))
        self.next_id += 1
        return httpx.Response(200, json={"ok": True, "result": {"message_id": self.next_id}})

    def sent(self, method="sendMessage"):
        return [b for m, b in self.calls if m == method]


async def bot_env(make_env_with, **over):
    fake = FakeTelegram()
    env = await make_env_with(fake, **{"TELEGRAM_BOT_TOKEN": "123:abc", "GROUP_CHAT_ID": "-100", **over})
    return env, fake


IN_GROUP = {"message_id": 9, "chat": {"id": -100, "type": "group"}}  # Telegram sends the message a button is under


async def deliver(env, client, update: dict, secret: str | None = None):
    r = await client.post("/telegram-webhook", json=update,
                          headers={"x-telegram-bot-api-secret-token": secret or await telegram.webhook_secret(env)})
    await asyncio.gather(*list(env.background))
    return r


def msg(text, chat_type="group", chat_id=-100, user_id=7, first="ნინო", **extra):
    return {"message": {"message_id": 1, "chat": {"id": chat_id, "type": chat_type}, "from": {"id": user_id, "first_name": first}, "text": text, **extra}}


async def test_webhook_checks_the_secret(make_env_with):
    env, fake = await bot_env(make_env_with)
    c = await login_client(env)
    r = await c.post("/telegram-webhook", json={"message": {}}, headers={"x-telegram-bot-api-secret-token": "wrong"})
    assert r.status_code == 403 and r.json() == {"error": "Forbidden"}
    assert (await deliver(env, c, {})).json() == {"ok": True} and fake.calls == []


async def test_telegram_setup_needs_login_and_uses_public_url(make_env_with, client):
    """Bug 3: the setup address needs the login, and the webhook goes to PUBLIC_URL."""
    assert (await client.get("/api/telegram-setup")).status_code == 401
    env, fake = await bot_env(make_env_with, PUBLIC_URL="https://bakery.example.ge")
    c = await login_client(env)
    r = await c.get("/api/telegram-setup")
    assert r.status_code == 200 and r.json()["ok"] is True
    method, body = fake.calls[0]
    assert method == "setWebhook" and body["url"] == "https://bakery.example.ge/telegram-webhook" and len(body["secret_token"]) == 64


async def test_nobody_becomes_ceo_by_writing_start(make_env_with):
    """Bug 5: /start never registers anyone; the CEO is only CEO_CHAT_ID."""
    env, fake = await bot_env(make_env_with)
    c = await login_client(env)
    await deliver(env, c, msg("/start", chat_type="private", chat_id=555))
    assert "<code>555</code>" in fake.sent()[0]["text"] and await env.kv.get("ceo_chat_id") is None
    assert (await c.get("/api/status")).json()["ceoRegistered"] is False
    # a password from a stranger is deleted and refused
    await deliver(env, c, msg("/password secret123", chat_type="private", chat_id=555))
    assert fake.sent("deleteMessage") and fake.sent()[-1]["text"] == TEXTS["ka"]["pwNotCeo"]

    env2, fake2 = await bot_env(make_env_with, CEO_CHAT_ID="555")
    c2 = await login_client(env2)
    await deliver(env2, c2, msg("/start", chat_type="private", chat_id=555))
    await deliver(env2, c2, msg("/start", chat_type="private", chat_id=556))
    assert [m["text"] for m in fake2.sent()] == [TEXTS["ka"]["ceoRegistered"], TEXTS["ka"]["ceoTaken"]]
    assert (await c2.get("/api/status")).json()["ceoRegistered"] is True


async def test_shopping_list_goes_to_the_order(make_env_with):
    env, fake = await bot_env(make_env_with)
    c = await login_client(env)
    await store.save_base_prices(env, [{"id": 1, "name": "რუკოლა", "basePrice": 10}, {"id": 2, "name": "ჩერი პომიდორი", "basePrice": 6}])
    await deliver(env, c, msg("რუკოლა 2კგ\nჩერი 3 კგ\nბანანი 5 ცალი"))
    order = await store.load_order(env)
    assert [(i["productId"], i["qty"], i["unit"]) for i in order["items"]] == [(1, 2, "კგ"), (2, 3, "კგ")]
    text = fake.sent()[-1]["text"]
    assert TEXTS["ka"]["orderAdded"] in text and "ბანანი" in text
    assert await env.kv.get("group_chat_id") is None  # bug 1 fixed in Phase 0: the group comes only from GROUP_CHAT_ID


async def test_stock_alarm_approve_and_reject(make_env_with):
    env, fake = await bot_env(make_env_with)
    c = await login_client(env)
    item = {"id": "a1", "name": "ფქვილი", "unit": "კგ", "live": 2, "min": 5.5, "prio": "red", "link": {"id": 1}}
    token = await telegram.send_stock_alarm(env, -100, item)
    await env.kv.put(stock.ALARMS_KEY, {"a1": {"token": token, "state": "open"}})
    cq = {"id": "q1", "from": {"id": 7, "first_name": "გიო"}, "message": IN_GROUP, "data": f"sa:{token}"}
    await deliver(env, c, {"callback_query": cq})
    order = await store.load_order(env)
    assert order["items"][0]["productId"] == 1 and order["items"][0]["qty"] == 3.5
    assert (await env.kv.get(stock.ALARMS_KEY, "json"))["a1"]["state"] == "approved"
    await deliver(env, c, {"callback_query": cq})
    assert fake.sent("answerCallbackQuery")[-1]["text"] == TEXTS["ka"]["stockAlready"]
    # Disapprove → a "needs to check" task, then the next message is its comment
    token2 = await telegram.send_stock_alarm(env, -100, {**item, "id": "a2", "link": None})
    await deliver(env, c, {"callback_query": {**cq, "data": f"sr:{token2}"}})
    await deliver(env, c, msg("ჯერ კიდევ გვაქვს"))
    tasks = await env.kv.get(stock.TASKS_KEY, "json")
    assert tasks["overall"][0]["label"] == "check" and tasks["overall"][0]["note"] == "ჯერ კიდევ გვაქვს — გიო"


async def test_waybill_approve_reject_and_whatsapp(make_env_with):
    env, fake = await bot_env(make_env_with, CEO_CHAT_ID="555")
    c = await login_client(env)
    await store.save_settings(env, {"accountantPhone": "599 11 22 33"})
    pending = {"status": "open", "number": "0000000101", "summary": "S", "chatId": -100, "sourceMessageId": 1, "hasPhoto": True,
               "resultMessageId": 9, "createdAt": "2026-10-01T10:00:00.000Z", "seller": "შპს ა", "total": "21.00", "date": "2026-10-01",
               "baseIds": [], "rows": [{"n": "x", "s": "high"}]}
    await env.kv.put("pending:aaaaaaaaaaaa", pending)
    await env.kv.put("pending:bbbbbbbbbbbb", {**pending, "hasPhoto": False})
    cq = {"id": "q1", "from": {"id": 7, "first_name": "ნინო"}, "message": IN_GROUP, "data": "a:aaaaaaaaaaaa"}
    await deliver(env, c, {"callback_query": cq})
    rec = await store.get_log_record(env, "aaaaaaaaaaaa")
    assert rec["status"] == "approved" and rec["by"] == "ნინო"
    assert fake.sent("copyMessage") and fake.sent()[-1]["chat_id"] == "555"
    assert fake.sent()[-1]["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://focacceria.test/#history"
    # the accountant link opens WhatsApp with the message written, and is marked as sent
    r = await c.get("/wa/aaaaaaaaaaaa/a", follow_redirects=False)
    assert r.status_code == 302
    u = urlparse(r.headers["location"])
    assert u.netloc == "wa.me" and u.path == "/995599112233" and "0000000101" in parse_qs(u.query)["text"][0]
    await asyncio.gather(*list(env.background))
    assert (await store.get_log_record(env, "aaaaaaaaaaaa"))["accountantSentAt"]
    assert (await c.get("/wa/aaaaaaaaaaaa/d")).status_code == 404  # not rejected
    # reject → the reason is asked, then saved and sent to the CEO
    await deliver(env, c, {"callback_query": {**cq, "data": "r:bbbbbbbbbbbb"}})
    await deliver(env, c, msg("დაზიანებული ყუთი"))
    rec = await store.get_log_record(env, "bbbbbbbbbbbb")
    assert rec["status"] == "rejected" and rec["comment"] == "დაზიანებული ყუთი"
    assert fake.sent()[-1]["text"] == TEXTS["ka"]["reasonSaved"]


async def test_my_storage_message_and_confirm(make_env_with):
    env, fake = await bot_env(make_env_with)
    c = await login_client(env)
    from test_storage_routes import seed_syrve
    await seed_syrve(env)
    await deliver(env, c, msg("მივიღეთ:\nპომიდორი 3 კგ 15 ლარი\nრაღაც უცნობი 1"))
    text = fake.sent()[-1]["text"]
    assert "<b>პომიდორი</b> — 3 კგ · 15 ₾ (5.00 ₾/კგ)" in text and "❓" in text
    token = fake.sent()[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"].split(":")[1]
    await deliver(env, c, {"callback_query": {"id": "q", "from": {"id": 7, "first_name": "ნინო"}, "message": IN_GROUP, "data": f"myA:{token}"}})
    tg = await mystorage.load_tg(env)
    assert [(b["item"], b["qty"], b["total"]) for b in tg["buys"]] == [("a2", 3, 15), (None, None, None)]
