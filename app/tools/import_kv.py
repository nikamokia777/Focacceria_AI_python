"""One-time copy of the live data from Cloudflare KV into this app's database.

It only READS from Cloudflare (list keys, read values); nothing on the live site changes.

Needs three values in .env (delete them again afterwards):
  CF_ACCOUNT_ID        the Cloudflare account ID (Workers & Pages → right side of the overview)
  CF_KV_NAMESPACE_ID   the ID of the KV namespace bound as STORE (Storage & Databases → KV)
  CF_API_TOKEN         a token with only the permission "Workers KV Storage: Read"

Run from the project folder:
  uv run python -m app.tools.import_kv --dry-run    only counts what would be copied
  uv run python -m app.tools.import_kv              copies everything (keys already here are overwritten)

Short-lived page caches ("dash:cache:…") are skipped unless --with-cache is given: the app rebuilds them by itself.
Keys whose time is already up are skipped; the others keep the time they have left.
"""

import argparse
import asyncio
import time
from urllib.parse import quote

from app.core.env import Env

API = "https://api.cloudflare.com/client/v4/accounts/{acct}/storage/kv/namespaces/{ns}"
CACHE_PREFIX = "dash:cache:"
PARALLEL = 6  # values read at the same time (Cloudflare allows about 1,200 calls in 5 minutes)


class KvImportError(RuntimeError):
    pass


async def _call(env: Env, url: str, **params):
    """GET with the token; waits and retries when Cloudflare says "too many requests"."""
    for attempt in range(6):
        r = await env.http.get(url, params=params or None, headers={"Authorization": f"Bearer {env.settings.CF_API_TOKEN}"})
        if r.status_code == 429 or r.status_code >= 500:
            await asyncio.sleep(min(2 ** attempt, 30))
            continue
        return r
    return r


async def list_keys(env: Env) -> list[dict]:
    """Every key with its expiration (epoch seconds) and metadata."""
    base = API.format(acct=env.settings.CF_ACCOUNT_ID, ns=env.settings.CF_KV_NAMESPACE_ID)
    keys, cursor = [], ""
    while True:
        r = await _call(env, base + "/keys", limit=1000, **({"cursor": cursor} if cursor else {}))
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code >= 400 or not data.get("success"):
            errors = "; ".join(e.get("message", "") for e in data.get("errors") or []) or f"HTTP {r.status_code}"
            raise KvImportError(f"Cloudflare refused the key list: {errors}")
        keys += data.get("result") or []
        cursor = (data.get("result_info") or {}).get("cursor") or ""
        if not cursor:
            return keys


async def import_kv(env: Env, dry_run: bool = False, with_cache: bool = False, say=print) -> dict:
    s = env.settings
    if not (s.CF_ACCOUNT_ID and s.CF_KV_NAMESPACE_ID and s.CF_API_TOKEN):
        raise KvImportError("Put CF_ACCOUNT_ID, CF_KV_NAMESPACE_ID and CF_API_TOKEN into .env first.")
    base = API.format(acct=s.CF_ACCOUNT_ID, ns=s.CF_KV_NAMESPACE_ID)
    keys = await list_keys(env)
    now = time.time()
    counts = {"found": len(keys), "copied": 0, "cache_skipped": 0, "expired_skipped": 0, "failed": 0}
    todo = []
    for k in keys:
        if not with_cache and k["name"].startswith(CACHE_PREFIX):
            counts["cache_skipped"] += 1
        elif k.get("expiration") and k["expiration"] <= now:
            counts["expired_skipped"] += 1
        else:
            todo.append(k)
    say(f"{counts['found']} keys on Cloudflare: {len(todo)} to copy, {counts['cache_skipped']} page caches and "
        f"{counts['expired_skipped']} expired ones skipped.")
    if dry_run:
        counts["to_copy"] = len(todo)
        return counts
    gate = asyncio.Semaphore(PARALLEL)
    failed: list[str] = []

    async def copy(k: dict):
        async with gate:
            r = await _call(env, f"{base}/values/{quote(k['name'], safe='')}")
            if r.status_code != 200:
                failed.append(f"{k['name']} (HTTP {r.status_code})")
                return
            ttl = max(int(k["expiration"] - time.time()), 1) if k.get("expiration") else None
            await env.kv.put(k["name"], r.content, ttl=ttl, meta=k.get("metadata") or None)
            counts["copied"] += 1
            if counts["copied"] % 200 == 0:
                say(f"… {counts['copied']} copied")

    await asyncio.gather(*(copy(k) for k in todo))
    counts["failed"] = len(failed)
    for f in failed[:20]:
        say("not copied: " + f)
    say(f"Done: {counts['copied']} copied, {counts['failed']} not copied.")
    return counts


async def _main(args) -> None:
    from app.core.config import get_settings
    from app.core.env import make_env

    env = make_env(get_settings())
    await env.db.create_tables()  # an empty database gets its table first
    try:
        await import_kv(env, dry_run=args.dry_run, with_cache=args.with_cache)
    finally:
        await env.http.aclose()
        await env.db.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Copy the live data from Cloudflare KV into this app's database (read-only on Cloudflare).")
    p.add_argument("--dry-run", action="store_true", help="only count what would be copied")
    p.add_argument("--with-cache", action="store_true", help="also copy the short-lived page caches")
    try:
        asyncio.run(_main(p.parse_args()))
    except KvImportError as e:
        raise SystemExit(str(e)) from None
