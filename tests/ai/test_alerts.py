"""The CEO's morning message: only what is new, once a day, no model, nothing from tests to Telegram."""

import pytest

from app.ai import alerts, evals_sample
from app.jobs import scheduler


@pytest.fixture
async def shop(small, monkeypatch):
    for k, v in {**evals_sample.settings(), "SYRVE_URL": "https://syrve.test", "CEO_CHAT_ID": "77", "TELEGRAM_BOT_TOKEN": "t"}.items():
        setattr(small.settings, k, v)
    evals_sample.instead_of_syrve(monkeypatch.setattr)
    await evals_sample.fill(small)
    await evals_sample.trouble(small)
    now = await alerts.stock.build_stock(small)

    async def same(env):  # the sample's Syrve knows only one day
        return now

    monkeypatch.setattr(alerts.stock, "build_stock", same)
    return small


@pytest.fixture
def sent(monkeypatch):
    out = []

    async def send(env, chat, text, **extra):
        out.append((chat, text))
        return {"ok": True}

    monkeypatch.setattr(alerts, "send", send)
    return out


async def tomorrow(env):
    env.settings.TZ_OFFSET = str(float(env.settings.TZ_OFFSET) + 24)


async def test_the_first_message(shop, sent):
    assert await alerts.morning(shop) == "sent"
    chat, text = sent[0]
    assert chat == "77" and "ბურატა" in text and "Glovo: <b>15.11 – 29.11</b>" in text and "ვერ წავიკითხე" in text
    assert "ახალი ვალები" not in text and "0900000001" not in text  # old debts are no news on the first day
    assert "ვერ შემოწმდა" not in text


async def test_the_same_things_are_not_told_twice(shop, sent):
    await alerts.morning(shop)
    assert await alerts.morning(shop) == "already"
    await tomorrow(shop)
    assert await alerts.morning(shop) == "nothing" and len(sent) == 1


async def test_a_new_debt_a_dearer_price_and_a_failed_job(shop, sent):
    await alerts.morning(shop)
    await tomorrow(shop)
    d = await shop.kv.get("dash:rsge:waybills", "json")
    d["months"]["2026-12"]["w"].append(["0900000099", "400000103", 700, "2026-12-25", 1])
    s = d["months"]["2026-12"]["s"].setdefault("400000103", ["შპს გემო პლიუსი", 0, 0, 0, 0, 0, 0])
    s[1], s[4] = s[1] + 700, s[4] + 1
    await shop.kv.put("dash:rsge:waybills", d)
    from app.services import bank, store

    await bank.bump_version(shop)
    await store.upsert_log(shop, {"token": "zz", "kind": "waybill", "number": "0900000099", "seller": "შპს გემო პლიუსი", "date": "2026-12-25", "createdAt": "2026-12-25T09:00:00Z", "status": "approved",
                                  "rows": [{"n": "სალიამი <მილანო>", "q": 5, "u": "ცალი", "p": 92.4, "b": 84, "s": "high"}]})
    await alerts.job_failed(shop, "bank sync")
    await alerts.job_failed(shop, "bank sync")
    assert await alerts.morning(shop) == "sent"
    text = sent[1][1]
    assert "შპს გემო პლიუსი: <b>+700 ₾</b>" in text and "სალიამი &lt;მილანო&gt;" in text and "84 ₾ → <b>92.40 ₾</b> (+10%)" in text and "ბანკის წაკითხვა: ბოლო 24 საათში 2-ჯერ" in text
    assert "ბურატა" not in text and "Glovo" not in text
    await tomorrow(shop)
    assert await alerts.morning(shop) == "nothing"


async def test_a_message_telegram_refused_is_told_again(shop, monkeypatch):
    async def refuse(env, chat, text, **extra):
        return {"ok": False, "error_code": 403}

    monkeypatch.setattr(alerts, "send", refuse)
    await scheduler.morning(shop)  # a timer never stops on an error
    assert await shop.kv.get(alerts.KEY, "json") is None and (await shop.kv.get(alerts.JOBS, "json"))["morning message"]["n"] == 1


async def test_one_silent_source_does_not_hide_the_others(shop, sent, monkeypatch):
    async def down(env):
        raise RuntimeError("password=secret")

    monkeypatch.setattr(alerts.stock, "build_stock", down)
    assert await alerts.morning(shop) == "sent"
    text = sent[0][1]
    assert "ვერ შემოწმდა: მარაგი იწურება" in text and "Glovo" in text and "secret" not in text


async def test_nothing_is_sent_without_a_chat_or_when_nothing_is_set_up(small, sent):
    assert await alerts.morning(small) == "off"
    small.settings.CEO_CHAT_ID, small.settings.TELEGRAM_BOT_TOKEN = "77", "t"
    assert await alerts.morning(small) == "nothing" and not sent


async def test_the_timer_is_at_nine_in_tbilisi(small):
    s = scheduler.start_scheduler(small)
    try:
        j = s.get_job("morning")
        assert (j.next_run_time.hour, j.next_run_time.minute, j.next_run_time.utcoffset().total_seconds()) == (9, 0, 4 * 3600)
    finally:
        s.shutdown(wait=False)
