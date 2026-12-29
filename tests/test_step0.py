"""Step 0 of the technical task (docs: Focacceria-technical-task.docx), one test group per task.

0.7: when Syrve's sales are missing, MyStorage is incomplete and no correction may be saved from it.
0.12: the real TBC keys are sent only to TBC's real address; the pages load nothing from other sites.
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

