"""The one-time copy from Cloudflare KV, against a fake Cloudflare API (made-up data; the live site is never called)."""

import json
import time

import httpx
import pytest

from app.tools.import_kv import KvImportError, import_kv

NOW = time.time()
FAKE = {  # key → (stored bytes, expiration, metadata)
    "base_prices": (json.dumps([{"id": 1, "name": "რუკოლა"}], ensure_ascii=False).encode(), None, None),
    "dash:files:abc": (b"%PDF-1.4 binary \x00\xff", None, {"name": "ინვოისი.pdf", "size": 20}),
    "session:xyz": (b"1", NOW + 3600, None),
    "pending:old": (b"{}", NOW - 10, None),
    "dash:cache:stock2": (b"{}", NOW + 60, None),
    "a/b c?": (b"odd key", None, None),
}


def fake_cloudflare(state):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET", "the import must never write to Cloudflare"
        assert request.headers["authorization"] == "Bearer tok"
        path = request.url.raw_path.decode()
        assert path.startswith("/client/v4/accounts/acc/storage/kv/namespaces/ns/")
        if path.split("?")[0].endswith("/keys"):
            names = sorted(FAKE)
            cursor = request.url.params.get("cursor")
            page = names[3:] if cursor == "p2" else names[:3]
            result = [{"name": n, **({"expiration": int(FAKE[n][1])} if FAKE[n][1] else {}), **({"metadata": FAKE[n][2]} if FAKE[n][2] else {})}
                      for n in page]
            return httpx.Response(200, json={"success": True, "result": result, "result_info": {"cursor": "" if cursor else "p2"}})
        key = path.split("/values/", 1)[1]
        from urllib.parse import unquote
        name = unquote(key)
        state["reads"].append(name)
        if name == "session:xyz" and state["reads"].count(name) == 1:
            return httpx.Response(429)  # "too many requests" once: it waits and tries again
        return httpx.Response(200, content=FAKE[name][0])
    return handler


async def test_import_copies_everything_but_caches_and_expired(make_env_with, monkeypatch):
    import app.tools.import_kv as mod

    async def no_wait(_):
        return None
    monkeypatch.setattr(mod.asyncio, "sleep", no_wait)
    state = {"reads": []}
    env = await make_env_with(fake_cloudflare(state), CF_ACCOUNT_ID="acc", CF_KV_NAMESPACE_ID="ns", CF_API_TOKEN="tok")
    said = []
    dry = await import_kv(env, dry_run=True, say=said.append)
    assert dry["to_copy"] == 4 and state["reads"] == [] and await env.kv.get("base_prices") is None
    counts = await import_kv(env, say=said.append)
    assert counts == {"found": 6, "copied": 4, "cache_skipped": 1, "expired_skipped": 1, "failed": 0}
    assert (await env.kv.get("base_prices", "json"))[0]["name"] == "რუკოლა"
    assert await env.kv.get_with_meta("dash:files:abc", "bytes") == (b"%PDF-1.4 binary \x00\xff", {"name": "ინვოისი.pdf", "size": 20})
    assert await env.kv.get("a/b c?") == "odd key" and await env.kv.get("session:xyz") == "1"
    assert await env.kv.get("dash:cache:stock2") is None and await env.kv.get("pending:old") is None


async def test_import_needs_the_three_settings(env):
    with pytest.raises(KvImportError, match="CF_ACCOUNT_ID"):
        await import_kv(env)
