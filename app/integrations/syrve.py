"""Syrve Office API (port of the Syrve part of dashboard.js).

Every use logs in, does its work and always logs out again, because each open session takes one API license.
"""

import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import quote, urlencode

from app.core.env import Env


class SyrveError(Exception):
    pass


def _decode(s: str) -> str:
    return (s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
            .replace("&apos;", "'").replace("&amp;", "&"))


_FIELD = re.compile(r"<([A-Za-z_][\w.\-]*)(?:\s[^>]*)?>([^<]*)</\1>|<([A-Za-z_][\w.\-]*)(?:\s[^>]*)?/>", re.ASCII)


def xml_records(xml: str, tag: str) -> list[dict]:
    """A list of {child: text} for every <tag>…</tag> record (Syrve's XML answers are flat)."""
    out = []
    for m in re.finditer(rf"<{re.escape(tag)}(?:\s[^>]*)?>([\s\S]*?)</{re.escape(tag)}>", xml):
        rec: dict = {}
        for f in _FIELD.finditer(m.group(1)):
            if f.group(1):
                rec.setdefault(f.group(1), _decode(f.group(2).strip()))
            elif f.group(3):
                rec.setdefault(f.group(3), "")
        out.append(rec)
    return out


def _qs(query: dict) -> str:
    pairs = []
    for k, v in query.items():
        if isinstance(v, list):
            pairs += [(k, x) for x in v]
        elif v is not None:
            pairs.append((k, v))
    return urlencode(pairs)


Get = Callable[..., Awaitable[str]]
Post = Callable[[str, Any], Awaitable[Any]]


async def with_syrve(env: Env, fn: Callable[[Get, Post], Awaitable[Any]]) -> Any:
    s = env.settings
    if not (s.SYRVE_URL and s.SYRVE_LOGIN and s.SYRVE_PASSWORD):
        raise SyrveError("Syrve is not configured (SYRVE_URL / SYRVE_LOGIN / SYRVE_PASSWORD)")
    base = s.SYRVE_URL.rstrip("/") + "/resto/api"
    pw = hashlib.sha1(s.SYRVE_PASSWORD.encode()).hexdigest()
    res = await env.http.get(f"{base}/auth?login={quote(s.SYRVE_LOGIN, safe='')}&pass={pw}")
    key = res.text.strip()
    if not res.is_success or not key or len(key) > 100:
        raise SyrveError(f"Syrve login failed ({res.status_code})")

    async def get(path: str, query: dict | None = None) -> str:
        r = await env.http.get(f"{base}{path}?{_qs({'key': key, **(query or {})})}")
        if not r.is_success:
            raise SyrveError(f"Syrve {path} → {r.status_code}: {r.text[:200]}")
        return r.text

    async def post(path: str, body: Any) -> Any:
        r = await env.http.post(f"{base}{path}?key={quote(key, safe='')}", content=json.dumps(body, ensure_ascii=False).encode(),
                                headers={"Content-Type": "application/json"})
        if not r.is_success:
            raise SyrveError(f"Syrve {path} → {r.status_code}: {r.text[:200]}")
        return json.loads(r.text)

    try:
        return await fn(get, post)
    finally:
        try:  # always log out, so the API license is freed
            await env.http.get(f"{base}/logout?key={key}")
        except Exception:  # noqa: BLE001
            pass
