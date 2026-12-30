"""Step 0 of the technical task (docs: Focacceria-technical-task.docx), one test group per task.

0.7: when Syrve's sales are missing, MyStorage is incomplete and no correction may be saved from it.
0.12: the real TBC keys are sent only to TBC's real address; the pages load nothing from other sites.
0.10: the CEO is told at once when something stops working, and once when it works again.
"""

import re
from pathlib import Path

import httpx
import pytest

from app.core.js import ms
from app.services import bank, mystorage, stock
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


# ── 0.12 ─────────────────────────────────────────────────────────────────────
async def test_0_12_tbc_keys_go_only_to_tbc(make_env_with):
    """Keys that TBC refuses are reported as wrong keys; they are never tried on TBC's test server."""
    hosts = []

    def tbc(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        return httpx.Response(401, json={"error": "invalid_client", "error_description": "Bad credentials"})

    env = await make_env_with(tbc, TBC_CLIENT_ID="real-id", TBC_CLIENT_SECRET="real-secret")
    with pytest.raises(RuntimeError, match="^tbc_bad_keys"):
        await bank.tbc_login(env, {"used": 0})
    assert hosts and set(hosts) == {"api.tbcbank.ge"}


WEB = Path(__file__).resolve().parents[1] / "web"


def test_0_12_pages_load_nothing_from_other_sites():
    """Scripts, styles and fonts come from our own server (web/vendor); a link a person clicks may still go out."""
    checks = [re.compile(r"""<(?:script|link)\b[^>]*\b(?:src|href)\s*=\s*["']?(?:https?:)?//""", re.I),  # a page tag that loads from elsewhere
              re.compile(r"""(?:url\(|@import)\s*["']?(?:https?:)?//""", re.I),  # a style that does
              re.compile(r"cdnjs|cdn\.sheetjs|unpkg\.com|jsdelivr|fonts\.googleapis|fonts\.gstatic")]  # code that builds such an address
    found = [f"{f.relative_to(WEB)}: {m.group(0)}" for f in WEB.rglob("*") if f.suffix in (".html", ".js", ".css") and "vendor" not in f.parts
             for rx in checks for m in rx.finditer(f.read_text(encoding="utf-8"))]
    assert found == []
    assert "<script>" not in (WEB / "index.html").read_text(encoding="utf-8")  # inline scripts are not allowed by the browser rule


def test_0_12_browser_rule_allows_only_this_site():
    caddy = (WEB.parent / "frontend" / "Caddyfile").read_text(encoding="utf-8")
    rule = re.search(r'Content-Security-Policy "([^"]+)"', caddy).group(1)
    parts = dict(p.strip().split(" ", 1) for p in rule.split(";"))
    assert parts["script-src"] == "'self'" and parts["default-src"] == "'self'" and parts["object-src"] == "'none'"
    assert "http" not in rule  # no outside address is allowed anywhere


VENDOR = {  # docs/vendor.md: sha384 of each copied library, checked against the publisher's when it was copied
    "xlsx-0.20.3.full.min.js": "EnyY0/GSHQGSxSgMwaIPzSESbqoOLSexfnSMN2AP+39Ckmn92stwABZynq1JyzdT",
    "react-18.2.0.production.min.js": "tMH8h3BGESGckSAVGZ82T9n90ztNXxvdwvdM6UoR56cYcf+0iGXBliJ29D+wZ/x8",
    "react-dom-18.2.0.production.min.js": "bm7MnzvK++ykSwVJ2tynSE5TRdN+xL418osEVF2DE/L/gfWHj91J2Sphe582B1Bh",
    "pdfjs-3.11.174/pdf.min.js": "/1qUCSGwTur9vjf/z9lmu/eCUYbpOTgSjmpbMQZ1/CtX2v/WcAIKqRv+U1DUCG6e",
    "pdfjs-3.11.174/pdf.worker.min.js": "SnzOobpRMLXZ52iJvZm/C0fYw0OQemTXzTjIsdsfMcrCtCEe9qgzxTd3RSklO5x2",
}


def test_0_12_the_copied_libraries_are_unchanged():
    import base64
    import hashlib

    for name, sri in VENDOR.items():
        assert base64.b64encode(hashlib.sha384((WEB / "vendor" / name).read_bytes()).digest()).decode() == sri, name
    css = (WEB / "vendor" / "fonts" / "noto-sans-georgian.css").read_text(encoding="utf-8")
    fonts = re.findall(r"url\((noto-sans-georgian/[^)]+\.woff2)\)", css)
    assert len(fonts) == 7 and all((WEB / "vendor" / "fonts" / f).stat().st_size > 1000 for f in fonts)
    css = (WEB / "vendor" / "fonts" / "montserrat.css").read_text(encoding="utf-8")  # the 2026 look's figures
    fonts = re.findall(r"url\((montserrat/[^)]+\.woff2)\)", css)
    assert len(fonts) == 5 and all((WEB / "vendor" / "fonts" / f).read_bytes()[:4] == b"wOF2" for f in fonts)
    assert "://" not in css



# ── 0.10 ─────────────────────────────────────────────────────────────────────
async def test_0_10_one_message_when_it_stops_and_one_when_it_works_again(env, monkeypatch):
    from app.ai import alerts
    from app.jobs import scheduler
    from app.services import docs, waybills

    env.settings.CEO_CHAT_ID, env.settings.TELEGRAM_BOT_TOKEN = "77", "t"
    sent, telegram_works, bank_works = [], [True], [False]

    async def send(e, chat, text, **extra):
        if telegram_works[0]:
            sent.append((chat, text))
        return {"ok": telegram_works[0]}

    async def bank_sync(e):
        if not bank_works[0]:
            raise RuntimeError("password=secret")

    async def nothing(e):
        return None

    monkeypatch.setattr(alerts, "send", send)
    monkeypatch.setattr(bank, "scheduled_bank_sync", bank_sync)
    monkeypatch.setattr(waybills, "scheduled_waybills", nothing)

    # Telegram refuses the first alert: it is tried again on the next run
    telegram_works[0] = False
    await scheduler.every_15_minutes(env)
    assert sent == [] and await env.kv.get(alerts.DOWN, "json") is None
    telegram_works[0] = True
    await scheduler.every_15_minutes(env)
    assert len(sent) == 1 and sent[0][0] == "77"
    assert "შეფერხება" in sent[0][1] and "ბანკის წაკითხვა" in sent[0][1] and "secret" not in sent[0][1]

    # still broken: nothing more; the hourly timer does not clear a 15-minute job
    await scheduler.every_15_minutes(env)
    monkeypatch.setattr(docs, "scheduled_docs", nothing)
    await scheduler.hourly(env)
    assert len(sent) == 1

    # works again: one message, with since when it was down
    bank_works[0] = True
    await scheduler.every_15_minutes(env)
    assert len(sent) == 2 and "აღდგა" in sent[1][1] and "ბანკის წაკითხვა: შეფერხებული იყო" in sent[1][1]
    await scheduler.every_15_minutes(env)
    assert len(sent) == 2 and await env.kv.get(alerts.DOWN, "json") == {}

    # a source that fails without the job failing (Gmail disconnected) is told too, once each way
    await env.kv.put(docs.AUTH_KEY, {"broken": True})
    await scheduler.every_15_minutes(env)
    await scheduler.every_15_minutes(env)
    assert len(sent) == 3 and "Gmail-ის კავშირი გაწყდა" in sent[2][1]
    await env.kv.put(docs.AUTH_KEY, {"refresh": "", "broken": False})
    await scheduler.every_15_minutes(env)
    assert len(sent) == 4 and "Gmail-ის კავშირი: შეფერხებული იყო" in sent[3][1]


async def test_0_10_nothing_is_sent_without_a_ceo_chat(env, monkeypatch):
    from app.ai import alerts

    monkeypatch.setattr(alerts, "send", lambda *a, **k: (_ for _ in ()).throw(AssertionError("sent")))
    assert await alerts.watch(env, {"bank sync": False}) == "off"


async def test_0_10_a_group_that_refuses_the_bot_and_a_silent_syrve_are_told(make_env_with, monkeypatch):
    from app.ai import alerts
    from app.services import menu, telegram

    group_takes = [False]

    def telegram_api(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.telegram.org"
        if group_takes[0]:
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
        return httpx.Response(403, json={"ok": False, "error_code": 403, "description": "Forbidden: bot was kicked from the group chat"})

    env = await make_env_with(telegram_api, CEO_CHAT_ID="77", TELEGRAM_BOT_TOKEN="t", GROUP_CHAT_ID="-100")
    told = []

    async def to_ceo(e, chat, text, **extra):
        told.append(text)
        return {"ok": True}

    monkeypatch.setattr(alerts, "send", to_ceo)
    assert not (await telegram.send(env, "-100", "ზედნადები")).get("ok")
    await alerts.watch(env, {})
    assert len(told) == 1 and "ჯგუფმა არ მიიღო" in told[0] and "kicked" not in told[0]
    group_takes[0] = True
    assert (await telegram.send(env, "-100", "ზედნადები")).get("ok")
    await alerts.watch(env, {})
    assert len(told) == 2 and "ბოტის შეტყობინებები ჯგუფში: შეფერხებული იყო" in told[1]

    # Syrve does not give the cost prices: the 15-minute job fails, so it is told like any failed job
    async def base(e, fresh):
        return {"products": {"d1": ["პიცა", "DISH", "კგ", "", 10]}, "charts": {}}

    async def costs(e, b, ids, budget):
        return menu.Costs({"unit": {}, "dish": {}}, "Syrve login failed")

    monkeypatch.setattr(menu, "load_base", base)
    monkeypatch.setattr(menu, "menu_costs", costs)
    with pytest.raises(RuntimeError, match="Syrve"):
        await menu.scheduled_menu_costs(env)
    await alerts.watch(env, {"menu costs": False})
    assert len(told) == 3 and "კერძების თვითღირებულება (Syrve)" in told[2] and "login" not in told[2]
