"""The Dashboard's „დოკუმენტები“ tab: Wolt / Glovo / Bolt reports read from Gmail (port of docs.js).

Gmail connection (Google OAuth: gmail.readonly to read the reports, gmail.send to send approved ones on):
  GET  /api/dash/gmail/connect     (login required) → Google's sign-in page
  GET  /api/gmail/callback         (open: Google returns here; checked by the one-time `state`)
  POST /api/dash/gmail/disconnect  forget the connection (documents and files stay)
Documents:
  GET  /api/dash/docs?src=&q=&from=&to=[&box=out]   the list (newest first) + connection and sync state
  POST /api/dash/docs/sync                read a little more from Gmail ({ pending } → the page asks again)
  GET  /api/dash/docs/body?id=            one email's content (read from Gmail when opened)
  GET  /api/dash/docs/file?fid=[&dl=1]    a saved file
  POST /api/dash/docs/send {id} · /docs/queue {ids} · /docs/settings {to, auto}

Which emails: only the originals from the three official senders with their report subjects (never Re:/Fwd:).
Files are copied into the storage, so they stay when an email is deleted.

Storage: gmail:auth · gmail:state:<state> (10 min) · docs:index · docs:file:<fid> (bytes + {name, type, size}) ·
docs:send { to, auto, since, added } · docs:sent { id: { at, to } | { err, at } }
"""

import asyncio
import base64
import re
import secrets
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote, unquote, urlencode, urlparse

from app.core.clock import today, tz_offset
from app.core.env import Env
from app.core.js import iso_of, js_str, ms, now_iso, parse_iso, to_num

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
SCOPE_SEND = "https://www.googleapis.com/auth/gmail.send"
SEND_KEY = "docs:send"
SENT_KEY = "docs:sent"
SEND_MAX = 24 * 1024 * 1024  # Gmail refuses emails over 25 MB
MAX_TO = 10
SEND_DEFAULTS = {"to": ["zizigig@gmail.com"], "auto": False, "since": "2026-12-15", "added": []}
AUTH_KEY = "gmail:auth"
STATE_PREFIX = "gmail:state:"
INDEX_KEY = "docs:index"
FILE_PREFIX = "docs:file:"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
TOKEN_URL = "https://oauth2.googleapis.com/token"
FILE_MAX = 10 * 1024 * 1024
TEXT_MAX = 1500
DAY_WRITES = 300  # the documents' own storage writes per day (kept from the old free-plan limit)
LIST_EVERY = 50 * 60 * 1000  # look for new emails at most this often (the button always looks)

SOURCES = [
    {"src": "wolt", "from": "info@wolt.com", "q": 'from:info@wolt.com subject:"payout report"', "subject": re.compile(r"payout report", re.I)},
    {"src": "glovo", "from": "no-reply@glovoapp.com", "q": 'from:no-reply@glovoapp.com subject:"invoicing report"', "subject": re.compile(r"invoicing report", re.I)},
    {"src": "bolt", "from": "info@bolt.eu", "q": 'from:info@bolt.eu "Bolt Food"', "subject": re.compile(r"bolt\s*food", re.I),
     "subject2": re.compile(r"ანგარიშ|report|statement", re.I)},
]

_sync_lock = asyncio.Lock()


class GmailError(Exception):
    def __init__(self, code: str, status: int | None = None):
        super().__init__(code)
        self.code = code
        self.status = status


# ── small helpers ────────────────────────────────────────────────────────────
def b64url_bytes(s) -> bytes:
    t = js_str(s or "").replace("-", "+").replace("_", "/")
    return base64.b64decode(t + "=" * (-len(t) % 4))


def b64url_text(s) -> str:
    return b64url_bytes(s).decode("utf-8", errors="replace")


def random_hex(n: int) -> str:
    return secrets.token_hex(n)


ENT = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'", "nbsp": " "}


def decode_entities(s) -> str:
    t = js_str(s or "")
    t = re.sub(r"&#x([0-9a-f]+);", lambda m: chr(int(m.group(1), 16)), t, flags=re.I)
    t = re.sub(r"&#(\d+);", lambda m: chr(int(m.group(1))), t)
    return re.sub(r"&([a-z]+);", lambda m: ENT.get(m.group(1).lower(), m.group(0)), t, flags=re.I)


def html_to_text(html) -> str:
    t = js_str(html or "")
    t = re.sub(r"<(head|style|script|title)[\s\S]*?</\1>", " ", t, flags=re.I)
    t = re.sub(r"<br\s*/?>|</(p|div|tr|li|h\d|table)>", "\n", t, flags=re.I)
    t = decode_entities(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\s*\n\s*", "\n", t)
    return re.sub(r"\n{2,}", "\n", t).strip()


def clean_name(s) -> str:
    t = re.sub(r"[\x00-\x1f\\/:*?\"<>|]+", " ", js_str(s or ""))
    return re.sub(r"\s+", " ", t).strip()[:120]


EXT_TYPE = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xls": "application/vnd.ms-excel", "csv": "text/csv", "zip": "application/zip", "txt": "text/plain"}
TYPE_EXT = {t: e for e, t in EXT_TYPE.items()}


def ext_of(name) -> str:
    m = re.search(r"\.([a-z0-9]{2,5})$", js_str(name), re.I)
    return m.group(1).lower() if m else ""


def find_period(s) -> dict | None:
    """dd/mm/yyyy - dd/mm/yyyy (also with dots) → { from, to } as YYYY-MM-DD"""
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})\s*[-–—]\s*(\d{1,2})[./](\d{1,2})[./](\d{4})", js_str(s or ""))
    if not m:
        return None

    def d(dd, mm, yy):
        return f"{yy}-{mm.zfill(2)}-{dd.zfill(2)}"

    return {"from": d(m.group(1), m.group(2), m.group(3)), "to": d(m.group(4), m.group(5), m.group(6))}


def classify(from_header, subject) -> str | None:
    """Which source an email belongs to (or None): official sender + report subject, never Re:/Fwd:."""
    fh = js_str(from_header or "")
    m = re.search(r"<([^>]+)>", fh)
    email = (m.group(1) if m else fh).strip().lower()
    subj = js_str(subject or "")
    if re.match(r"\s*(re|fwd?|fw)\s*:", subj, re.I):
        return None
    s = next((x for x in SOURCES if x["from"] == email), None)
    if not s or not s["subject"].search(subj) or (s.get("subject2") and not s["subject2"].search(subj)):
        return None
    return s["src"]


def _headers(p: dict) -> dict:
    return {js_str(h.get("name")).lower(): js_str(h.get("value") or "") for h in p.get("headers") or []}


def walk_payload(payload) -> dict:
    """Gmail's payload tree → { html, text, files: [{ name, type, attachmentId | data, size }] }"""
    out = {"html": "", "text": "", "files": []}

    def visit(p):
        if not p:
            return
        h = _headers(p)
        typ = js_str(p.get("mimeType") or "").lower()
        disp = h.get("content-disposition") or ""
        body = p.get("body") or {}
        if p.get("filename"):
            inline_image = typ.startswith("image/") and (h.get("content-id") or re.match(r"\s*inline", disp, re.I))
            if not inline_image:
                out["files"].append({"name": p["filename"], "type": typ, "attachmentId": body.get("attachmentId") or "",
                                     "data": body.get("data") or "", "size": body.get("size") or 0})
        elif typ == "text/html" and body.get("data") and not out["html"]:
            out["html"] = b64url_text(body["data"])
        elif typ == "text/plain" and body.get("data") and not out["text"]:
            out["text"] = b64url_text(body["data"])
        for c in p.get("parts") or []:
            visit(c)

    visit(payload)
    return out


def download_links(html) -> list:
    """The download links in Bolt's email: [{ label, url, kind: "xlsx" | "pdf" | "csv" | "doc" }]"""
    out = []
    for m in re.finditer(r"<a\b[^>]*\bhref\s*=\s*([\"'])(.*?)\1[^>]*>([\s\S]*?)</a>", js_str(html or ""), re.I):
        url = decode_entities(m.group(2)).strip()
        label = re.sub(r"\s+", " ", html_to_text(m.group(3))).strip()
        if not re.match(r"https://", url, re.I) or not label:
            continue
        kind = ("xlsx" if re.search(r"\bxlsx\b", label, re.I) else "csv" if re.search(r"\bcsv\b", label, re.I)
                else "pdf" if re.search(r"\bpdf\b", label, re.I)
                else "doc" if re.search(r"საფასურის დოკუმენტ|invoice|fee document|გადმოწერ|download", label, re.I) else "")
        if kind and not any(x["url"] == url for x in out):
            out.append({"label": label[:120], "url": url, "kind": kind})
    return out


# ── Google OAuth ─────────────────────────────────────────────────────────────
def configured(env: Env) -> bool:
    return bool(env.settings.GOOGLE_CLIENT_ID and env.settings.GOOGLE_CLIENT_SECRET)


def redirect_uri(origin: str) -> str:
    return origin + "/api/gmail/callback"


async def gmail_connect_url(env: Env, origin: str) -> str:
    """Where to send the CEO: Google's sign-in page (or back to the tab when Google keys are missing)."""
    if not configured(env):
        return "/dashboard/?gmail=not_configured#documents"
    state = random_hex(16)
    await env.kv.put(STATE_PREFIX + state, "1", ttl=600)
    q = urlencode({"client_id": env.settings.GOOGLE_CLIENT_ID, "redirect_uri": redirect_uri(origin), "response_type": "code",
                   "scope": SCOPE + " " + SCOPE_SEND, "access_type": "offline", "prompt": "consent", "include_granted_scopes": "false", "state": state})
    return "https://accounts.google.com/o/oauth2/v2/auth?" + q


_token_cache: dict | None = None  # one access token per running app (refreshing costs a call, not a write)


async def gmail_callback(env: Env, origin: str, params) -> str:
    """Google returns here; answers the address to send the browser back to."""
    global _token_cache

    def back(code):
        return f"/dashboard/?gmail={code}#documents"

    if not configured(env):
        return back("not_configured")
    state = params.get("state") or ""
    if not re.fullmatch(r"[a-f0-9]{32}", state) or not await env.kv.get(STATE_PREFIX + state):
        return back("expired")
    await env.kv.delete(STATE_PREFIX + state)
    if params.get("error"):
        return back("denied")
    code = params.get("code")
    if not code:
        return back("denied")
    s = env.settings
    r = await env.http.post(TOKEN_URL, data={"code": code, "client_id": s.GOOGLE_CLIENT_ID, "client_secret": s.GOOGLE_CLIENT_SECRET,
                                             "redirect_uri": redirect_uri(origin), "grant_type": "authorization_code"})
    tok = _json_or_empty(r)
    if not r.is_success or not tok.get("access_token"):
        return back("token_failed")
    scopes = js_str(tok.get("scope") or "").split(" ")
    if SCOPE not in scopes:
        return back("no_scope")  # the Gmail box was left unticked
    if not tok.get("refresh_token"):
        return back("no_refresh")
    prof = await env.http.get(GMAIL + "/profile", headers={"Authorization": "Bearer " + tok["access_token"]})
    email = js_str(_json_or_empty(prof).get("emailAddress") or "") if prof.is_success else ""
    await env.kv.put(AUTH_KEY, {"refresh": tok["refresh_token"], "email": email, "at": now_iso(), "canSend": SCOPE_SEND in scopes})
    _token_cache = {"refresh": tok["refresh_token"], "access": tok["access_token"], "exp": ms() + (to_num(tok.get("expires_in")) or 3600) * 1000 - 60_000}
    return back("ok" if SCOPE_SEND in scopes else "ok_nosend")


def _json_or_empty(r) -> dict:
    try:
        v = r.json()
    except ValueError:
        return {}
    return v if isinstance(v, dict) else {}


async def gmail_disconnect(env: Env) -> dict:
    global _token_cache
    auth = await env.kv.get(AUTH_KEY, "json")
    if auth and auth.get("refresh"):
        try:
            await env.http.post("https://oauth2.googleapis.com/revoke?token=" + quote(auth["refresh"], safe=""))
        except Exception:  # noqa: BLE001
            pass
    await env.kv.delete(AUTH_KEY)
    _token_cache = None
    return {"ok": True}


async def access_token(env: Env, auth: dict, ctx: dict) -> str:
    global _token_cache
    if _token_cache and _token_cache["refresh"] == auth["refresh"] and _token_cache["exp"] > ms():
        return _token_cache["access"]
    ctx["calls"] += 1
    s = env.settings
    r = await env.http.post(TOKEN_URL, data={"client_id": s.GOOGLE_CLIENT_ID, "client_secret": s.GOOGLE_CLIENT_SECRET,
                                             "refresh_token": auth["refresh"], "grant_type": "refresh_token"})
    tok = _json_or_empty(r)
    if not r.is_success or not tok.get("access_token"):
        if tok.get("error") == "invalid_grant":  # revoked, or the password changed: the CEO has to connect again
            await env.kv.put(AUTH_KEY, {**auth, "broken": True})
            raise GmailError("reconnect")
        raise GmailError("google_" + js_str(tok.get("error") or r.status_code))
    _token_cache = {"refresh": auth["refresh"], "access": tok["access_token"], "exp": ms() + (to_num(tok.get("expires_in")) or 3600) * 1000 - 60_000}
    return _token_cache["access"]


async def gmail_get(env: Env, auth: dict, ctx: dict, path: str) -> dict:
    global _token_cache
    token = await access_token(env, auth, ctx)
    ctx["calls"] += 1
    r = await env.http.get(GMAIL + path, headers={"Authorization": "Bearer " + token})
    if r.status_code == 401:
        _token_cache = None
        raise GmailError("google_401", 401)
    if not r.is_success:
        raise GmailError("gone" if r.status_code == 404 else f"gmail_{r.status_code}", r.status_code)
    return r.json()


# ── the index ────────────────────────────────────────────────────────────────
async def load_index(env: Env) -> dict:
    v = await env.kv.get(INDEX_KEY, "json")
    return {"items": [], "skip": [], "queue": [], "listing": {}, "listedAt": 0, "runAt": "", "error": "", "writes": {"day": "", "n": 0},
            **(v if isinstance(v, dict) else {})}


def writes_left(env: Env, idx: dict) -> int:
    day = today(env)
    if idx["writes"].get("day") != day:
        idx["writes"] = {"day": day, "n": 0}
    return DAY_WRITES - idx["writes"]["n"]


def _local_day(env: Env, iso: str) -> str:
    dt = parse_iso(iso) or datetime.now(UTC)
    return (dt + timedelta(hours=tz_offset(env))).strftime("%Y-%m-%d")


def _mail_date(msg: dict, header_date: str) -> str:
    n = to_num(msg.get("internalDate"))
    if n:
        return iso_of(datetime.fromtimestamp(n / 1000, UTC))
    try:
        return iso_of(parsedate_to_datetime(header_date).astimezone(UTC))
    except (TypeError, ValueError, IndexError):
        return now_iso()


async def sync_docs(env: Env, budget: int = 40, force: bool = False) -> dict:
    """One step: look for new emails (now and then, or when asked), then read queued ones while the call budget lasts."""
    auth = await env.kv.get(AUTH_KEY, "json")
    if not auth or not auth.get("refresh"):
        return {"error": "not_connected", "pending": 0, "added": 0}
    if auth.get("broken"):
        return {"error": "reconnect", "pending": 0, "added": 0}
    if not configured(env):
        return {"error": "not_configured", "pending": 0, "added": 0}
    async with _sync_lock:  # the hourly timer and the page's button never read at the same time
        return await _sync(env, auth, budget, force)


async def _sync(env: Env, auth: dict, budget: int, force: bool) -> dict:  # noqa: C901
    idx = await load_index(env)
    ctx = {"calls": 0}
    known = {*(d["id"] for d in idx["items"]), *idx["skip"], *idx["queue"]}
    added, error = 0, ""
    try:
        # 1. look for emails we don't have yet (all history the first time, a few days back after that)
        listing = len(idx["listing"]) > 0
        if force or listing or ms() - (to_num(idx["listedAt"]) or 0) > LIST_EVERY:
            for s in SOURCES:
                st = idx["listing"].get(s["src"], "missing") if listing else "missing"
                if st is None:
                    continue
                if not st or st == "missing":
                    newest = max((d["date"] for d in idx["items"] if d["src"] == s["src"]), default="")
                    after = ""
                    if newest and parse_iso(newest):
                        after = f" after:{ms(parse_iso(newest)) // 1000 - 3 * 86400}"
                    st = {"q": s["q"] + after, "page": ""}
                done = False
                while ctx["calls"] < budget / 2:
                    path = f"/messages?maxResults=500&q={quote(st['q'], safe='')}" + (f"&pageToken={quote(st['page'], safe='')}" if st["page"] else "")
                    r = await gmail_get(env, auth, ctx, path)
                    for m in r.get("messages") or []:
                        if m["id"] not in known:
                            known.add(m["id"])
                            idx["queue"].append(m["id"])
                    st["page"] = r.get("nextPageToken") or ""
                    if not st["page"]:
                        done = True
                        break
                idx["listing"][s["src"]] = None if done else st
            if all(p is None for p in idx["listing"].values()):
                idx["listing"] = {}
                idx["listedAt"] = ms()
        # 2. read queued emails, newest first (Gmail lists newest first)
        while idx["queue"] and ctx["calls"] <= budget - 8:  # a Bolt email can take ~7 calls
            if writes_left(env, idx) < 6:
                break
            mid = idx["queue"][0]
            try:
                msg = await gmail_get(env, auth, ctx, f"/messages/{mid}?format=full")
            except GmailError as e:
                if e.code == "gone" or e.status == 400:  # deleted / unreadable: skip
                    idx["queue"].pop(0)
                    continue
                raise
            h = _headers(msg.get("payload") or {})
            src = classify(h.get("from"), h.get("subject"))
            if not src:
                idx["skip"].append(mid)
                idx["queue"].pop(0)
                continue
            body = walk_payload(msg.get("payload"))
            text = re.sub(r"\s+", " ", body["text"] or html_to_text(body["html"])).strip()
            date = _mail_date(msg, h.get("date") or "")
            subject = h.get("subject") or ""
            doc = {"id": mid, "thread": msg.get("threadId") or mid, "src": src, "subject": subject[:300], "from": (h.get("from") or "")[:200],
                   "date": date, "day": _local_day(env, date), "period": find_period(subject) or find_period(text), "files": [], "links": [],
                   "text": text[:TEXT_MAX]}
            for f in body["files"]:  # attachments
                if f["data"]:
                    data = b64url_bytes(f["data"])
                elif f["attachmentId"]:
                    if f["size"] > FILE_MAX:
                        doc["links"].append({"label": f["name"], "url": "", "note": "too_big"})
                        continue
                    try:
                        a = await gmail_get(env, auth, ctx, f"/messages/{mid}/attachments/{f['attachmentId']}")
                    except GmailError as e:
                        if e.code != "gone":
                            raise
                        doc["links"].append({"label": f["name"], "url": "", "note": "failed"})
                        continue
                    data = b64url_bytes(a.get("data"))
                else:
                    continue
                doc["files"].append(await save_file(env, idx, data, clean_name(f["name"]) or "file", f["type"]))
            # Bolt: download the XLSX / PDF links (CSV is the same data as XLSX: kept as a link)
            for link in download_links(body["html"]) if src == "bolt" else []:
                if link["kind"] == "csv" or ctx["calls"] > budget - 2:
                    doc["links"].append({"label": link["label"], "url": link["url"], "note": "" if link["kind"] == "csv" else "later"})
                    continue
                got = await download(env, link, ctx, doc["day"])
                if got.get("bytes"):
                    doc["files"].append(await save_file(env, idx, got["bytes"], got["name"], got["type"], link["label"]))
                else:
                    doc["links"].append({"label": link["label"], "url": link["url"], "note": got["note"]})
            idx["items"].append(doc)
            idx["queue"].pop(0)
            added += 1
    except GmailError as e:
        error = e.code
    except Exception as e:  # noqa: BLE001
        error = str(e) or e.__class__.__name__
    capped = len(idx["queue"]) > 0 and writes_left(env, idx) < 6
    idx["runAt"] = now_iso()
    idx["error"] = error
    idx["writes"]["n"] += 1
    idx["items"].sort(key=lambda d: d["date"], reverse=True)
    await env.kv.put(INDEX_KEY, idx)
    return {"pending": len(idx["queue"]) + (1 if idx["listing"] else 0), "added": added, "capped": capped, "error": error}


async def save_file(env: Env, idx: dict, data: bytes, name: str, typ: str, label: str = "") -> dict:
    fid = random_hex(16)
    ext = ext_of(name)
    typ = js_str(typ or "").split(";")[0].strip().lower()
    if (not typ or typ == "application/octet-stream") and ext in EXT_TYPE:
        typ = EXT_TYPE[ext]
    if not ext and typ in TYPE_EXT:
        ext = TYPE_EXT[typ]
        name = f"{name}.{ext}"
    meta = {"name": clean_name(name) or "file", "type": typ or "application/octet-stream", "size": len(data)}
    await env.kv.put(FILE_PREFIX + fid, data, meta=meta)
    idx["writes"]["n"] += 1
    return {"fid": fid, **meta, **({"label": label} if label else {})}


async def download(env: Env, link: dict, ctx: dict, day: str) -> dict:
    """Follow a Bolt link; a page instead of a file means a login (or an expired link) is needed."""
    ctx["calls"] += 2  # the link usually redirects once
    try:
        r = await env.http.get(link["url"], headers={"User-Agent": "Mozilla/5.0 (Focacceria dashboard)"})
        if not r.is_success:
            return {"note": "expired" if r.status_code in (403, 404, 410) else "failed"}
        typ = js_str(r.headers.get("content-type") or "").split(";")[0].strip().lower()
        if typ == "text/html":
            return {"note": "login"}
        if (to_num(r.headers.get("content-length") or 0) or 0) > FILE_MAX:
            return {"note": "too_big"}
        data = r.content
        if not data:
            return {"note": "failed"}
        if len(data) > FILE_MAX:
            return {"note": "too_big"}
        cd = r.headers.get("content-disposition") or ""
        name = ""
        star = re.search(r"filename\*\s*=\s*UTF-8''([^;]+)", cd, re.I)
        if star:
            try:
                name = unquote(re.sub(r'^"|"$', "", star.group(1).strip()), errors="strict")
            except UnicodeDecodeError:
                name = ""
        if not name:
            m = re.search(r'filename\s*=\s*"?([^";]+)"?', cd, re.I)
            name = m.group(1) if m else ""
        if not name:
            last = unquote(urlparse(str(r.url) or link["url"]).path.split("/")[-1] or "", errors="strict")
            if ext_of(last):
                name = last
        ext = link["kind"] if link["kind"] in ("xlsx", "pdf") else TYPE_EXT.get(typ) or ""
        if not name:
            name = f"Bolt Food {day}" + (f".{ext}" if ext else "")
        return {"bytes": data, "name": name, "type": typ or EXT_TYPE.get(ext) or ""}
    except Exception:  # noqa: BLE001
        return {"note": "failed"}


# ── the hourly timer ─────────────────────────────────────────────────────────
async def scheduled_docs(env: Env) -> None:
    auth = await env.kv.get(AUTH_KEY, "json")
    if not auth or not auth.get("refresh") or auth.get("broken"):
        return
    used = 0
    st = await load_send(env)
    if st["auto"] and auth.get("canSend") and configured(env):
        used = await auto_send(env, auth, st)
    await sync_docs(env, budget=max(16, 40 - used))


# ── the list, one file, one email ────────────────────────────────────────────
def filter_docs(items: list, src: str = "", q: str = "", frm: str = "", to: str = "") -> list:
    words = [w for w in re.split(r"\s+", js_str(q).lower()) if w]

    def hay(d):
        return " ".join([d["subject"], d["from"], d["text"], *(f["name"] for f in d["files"]), *(lk["label"] for lk in d["links"])]).lower()

    return [d for d in items if (not src or d["src"] == src) and (not frm or d["day"] >= frm) and (not to or d["day"] <= to)
            and (not words or all(w in hay(d) for w in words))]


def _day(v) -> str:
    return v if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else ""


async def doc_list(env: Env, params) -> dict:
    auth, idx, st, sent = await asyncio.gather(env.kv.get(AUTH_KEY, "json"), load_index(env), load_send(env), load_sent(env))
    auth = auth or {}

    def waits(d):
        return is_waiting(d, st, sent)

    box = "out" if params.get("box") == "out" else "all"
    src = params.get("src") if any(s["src"] == params.get("src") for s in SOURCES) else ""
    q, frm, to = js_str(params.get("q") or "")[:100], _day(params.get("from")), _day(params.get("to"))
    in_range = filter_docs([d for d in idx["items"] if waits(d)] if box == "out" else idx["items"], "", q, frm, to)
    counts = {"all": len(in_range)}
    for s in SOURCES:
        counts[s["src"]] = sum(1 for d in in_range if d["src"] == s["src"])
    items = []
    for d in filter_docs(in_range, src):
        x = {k: v for k, v in d.items() if k != "text"}
        sd = sent.get(d["id"]) or {}
        items.append({**x, "snippet": (d.get("text") or "")[:160], "out": "sent" if sd.get("to") else "wait" if waits(d) else "",
                      "sentAt": sd["at"] if sd.get("to") else "", "sendErr": sd.get("err") or ""})
    pending = len(idx["queue"]) + (1 if idx["listing"] else 0)
    return {
        "configured": configured(env), "connected": bool(auth.get("refresh")), "broken": bool(auth.get("broken")), "email": auth.get("email") or "",
        "sync": {"runAt": idx["runAt"], "error": idx["error"], "pending": pending,
                 "capped": len(idx["queue"]) > 0 and idx["writes"].get("day") == today(env) and DAY_WRITES - idx["writes"].get("n", 0) < 6,
                 "total": len(idx["items"])},
        "counts": counts, "items": items, "box": box,
        "boxes": {"all": len(idx["items"]), "out": sum(1 for d in idx["items"] if waits(d))},
        "send": {"to": st["to"], "auto": st["auto"], "since": st["since"], "canSend": bool(auth.get("canSend"))},
    }


async def doc_file(env: Env, fid: str, download_it: bool):
    """→ (bytes, headers) or None when not found. The caller checks the id."""
    data, meta = await env.kv.get_with_meta(FILE_PREFIX + fid, "bytes")
    if not data:
        return None
    meta = meta or {}
    name = clean_name(meta.get("name")) or "file"
    typ = meta.get("type") or "application/octet-stream"
    inline = not download_it and typ == "application/pdf"
    ascii_name = re.sub(r'["\\]', "_", re.sub(r"[^\x20-\x7e]", "_", name))
    return data, {"Content-Type": typ, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                  "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}"}


async def doc_body(env: Env, mid: str) -> tuple[dict, int]:
    """The email's own content, read from Gmail when opened; the saved text if it is gone."""
    auth, idx = await asyncio.gather(env.kv.get(AUTH_KEY, "json"), load_index(env))
    doc = next((d for d in idx["items"] if d["id"] == mid), None)
    if not doc:
        return {"error": "not found"}, 404
    if not auth or not auth.get("refresh") or auth.get("broken") or not configured(env):
        return {"html": "", "text": doc["text"], "gone": False, "offline": True}, 200
    try:
        msg = await gmail_get(env, auth, {"calls": 0}, f"/messages/{mid}?format=full")
        body = walk_payload(msg.get("payload"))
        html = re.sub(r"<script[\s\S]*?</script>", "", js_str(body["html"] or ""), flags=re.I)
        return {"html": html, "text": body["text"] or ("" if html else doc["text"])}, 200
    except Exception as e:  # noqa: BLE001
        code = getattr(e, "code", None)
        return {"html": "", "text": doc["text"], "gone": code == "gone", "offline": code != "gone"}, 200


# ── sending approved documents on (gmail.send) ───────────────────────────────
EMAIL_RE = re.compile(r"[^\s@<>(),;:\"\[\]]+@[a-z0-9-]+(\.[a-z0-9-]+)+", re.I)


def _send_settings(v) -> dict:
    return {**SEND_DEFAULTS, "added": [], **(v if isinstance(v, dict) else {})}


async def load_send(env: Env) -> dict:
    return _send_settings(await env.kv.get(SEND_KEY, "json"))


async def load_sent(env: Env) -> dict:
    v = await env.kv.get(SENT_KEY, "json")
    return v if isinstance(v, dict) else {}


def is_waiting(d: dict, st: dict, sent: dict) -> bool:
    return not (sent.get(d["id"]) or {}).get("to") and (d["day"] >= st["since"] or d["id"] in st["added"])


async def save_send_settings(env: Env, body: dict) -> dict:
    outcome: dict = {}

    def change(v):
        st = _send_settings(v)
        if isinstance(body.get("to"), list):
            to = list(dict.fromkeys(x for x in (js_str(x or "").strip().lower() for x in body["to"]) if x))
            if not to:
                outcome["error"] = {"error": "no_recipients"}
                return None
            if len(to) > MAX_TO:
                outcome["error"] = {"error": "too_many_recipients"}
                return None
            bad = next((x for x in to if len(x) > 120 or not EMAIL_RE.fullmatch(x)), None)
            if bad:
                outcome["error"] = {"error": "bad_email", "email": bad}
                return None
            st["to"] = to
        if isinstance(body.get("auto"), bool):
            st["auto"] = body["auto"]
        outcome["st"] = st
        return st

    await env.kv.update(SEND_KEY, change)
    if "error" in outcome:
        return outcome["error"]
    return {"ok": True, "to": outcome["st"]["to"], "auto": outcome["st"]["auto"]}


async def queue_docs(env: Env, ids) -> dict:
    if not isinstance(ids, list):
        return {"error": "bad ids"}
    idx, sent = await asyncio.gather(load_index(env), load_sent(env))
    by_id = {d["id"]: d for d in idx["items"]}
    added = 0

    def change(v):
        nonlocal added
        st = _send_settings(v)
        for i in [js_str(x) for x in ids][:500]:
            d = by_id.get(i)
            if not d or (sent.get(i) or {}).get("to") or is_waiting(d, st, sent):
                continue
            st["added"].append(i)
            added += 1
        return st if added else None

    await env.kv.update(SEND_KEY, change)
    return {"ok": True, "added": added}


async def send_one(env: Env, mid: str, pre: dict | None = None) -> dict:
    """One document → one email; { ok, at, to } or { error }."""
    global _token_cache
    pre = pre or {}
    if not re.fullmatch(r"[a-zA-Z0-9]{1,64}", mid):
        return {"error": "bad id"}
    auth = pre.get("auth") or await env.kv.get(AUTH_KEY, "json")
    if not auth or not auth.get("refresh") or not configured(env):
        return {"error": "not_connected"}
    if auth.get("broken"):
        return {"error": "reconnect"}
    if not auth.get("canSend"):
        return {"error": "no_send"}
    idx, sent = await asyncio.gather(load_index(env), load_sent(env))
    st = pre.get("set") or await load_send(env)
    doc = next((d for d in idx["items"] if d["id"] == mid), None)
    if not doc:
        return {"error": "not found"}
    if (sent.get(mid) or {}).get("to"):
        return {"error": "already_sent", "at": sent[mid].get("at")}
    if not is_waiting(doc, st, sent):
        return {"error": "not_waiting"}
    ctx = pre.get("ctx") or {"calls": 0}
    error = ""
    try:
        files, total = [], 0
        for f in doc["files"]:  # the files, from the storage
            data = await env.kv.get(FILE_PREFIX + f["fid"], "bytes")
            if not data:
                continue
            total += len(data)
            if total > SEND_MAX:
                raise GmailError("too_big")
            files.append({"name": f["name"], "type": f["type"], "bytes": data})
        html, text = "", doc["text"]  # the original text (the saved text if the email is gone)
        try:
            msg = await gmail_get(env, auth, ctx, f"/messages/{mid}?format=full")
            b = walk_payload(msg.get("payload"))
            html = re.sub(r"<script[\s\S]*?</script>", "", js_str(b["html"] or ""), flags=re.I)
            text = b["text"] or (html_to_text(html) if html else doc["text"])
        except GmailError as e:
            if e.code != "gone":
                raise
        mime = build_mime(auth.get("email") or "", st["to"], doc["subject"], doc, html, text, files)
        token = await access_token(env, auth, ctx)
        ctx["calls"] += 1
        r = await env.http.post("https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send?uploadType=media", content=mime,
                                headers={"Authorization": "Bearer " + token, "Content-Type": "message/rfc822"})
        if r.status_code == 401:
            _token_cache = None
        if r.status_code == 403:
            raise GmailError("no_send")  # the send box was left unticked, or the scope was removed
        if not r.is_success:
            raise GmailError(f"gmail_{r.status_code}")
    except GmailError as e:
        error = e.code
    except Exception as e:  # noqa: BLE001
        error = str(e) or e.__class__.__name__
    at = now_iso()

    def mark(v):
        v = v if isinstance(v, dict) else {}
        v[mid] = {"err": error, "at": at} if error else {"at": at, "to": st["to"]}
        return v

    await env.kv.update(SENT_KEY, mark)
    return {"error": error} if error else {"ok": True, "at": at, "to": st["to"]}


async def auto_send(env: Env, auth: dict, st: dict) -> int:
    """The timer, with automatic sending on: the oldest waiting ones first, a few per run; returns the calls used."""
    idx, sent = await asyncio.gather(load_index(env), load_sent(env))
    waiting = [d for d in idx["items"] if is_waiting(d, st, sent) and (sent.get(d["id"]) or {}).get("err") != "too_big"][::-1]
    ctx = {"calls": 0}
    for d in waiting[:6]:
        if ctx["calls"] > 18:
            break
        r = await send_one(env, d["id"], {"auth": auth, "set": st, "ctx": ctx})
        if r.get("error") in ("no_send", "reconnect"):
            break
    return ctx["calls"]


# ── a MIME email (raw, sent with uploadType=media) ───────────────────────────
def b64_lines(data: bytes) -> bytes:
    """base64 with CRLF after every 76 characters."""
    s = base64.b64encode(data)
    if not s:
        return b""
    return b"".join(s[i:i + 76] + b"\r\n" for i in range(0, len(s), 76))


def _b64_text(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def encode_words(s, sep: str = "\r\n ") -> str:
    """RFC 2047 encoded words of at most ~45 bytes each (Georgian subjects / file names)."""
    s = js_str(s or "")
    if re.fullmatch(r"[\x20-\x7e]*", s) and len(s) < 70:
        return s
    words, cur = [], ""
    for ch in s:
        if len((cur + ch).encode("utf-8")) > 45:
            words.append(cur)
            cur = ""
        cur += ch
    if cur:
        words.append(cur)
    return sep.join(f"=?UTF-8?B?{_b64_text(w)}?=" for w in words)


def _header_safe(s) -> str:
    return re.sub(r"[\r\n]+", " ", js_str(s or ""))


def build_mime(frm: str, to: list, subject: str, doc: dict, html: str, text: str, files: list) -> bytes:
    mixed, alt = "mix_" + random_hex(12), "alt_" + random_hex(12)
    local = (parse_iso(doc["date"]) or datetime.now(UTC)) + timedelta(hours=4)
    stamp = local.strftime("%d.%m.%Y %H:%M")

    def esc(x):
        return js_str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    fwd_text = f"---------- Forwarded message ----------\nFrom: {doc['from']}\nDate: {stamp}\nSubject: {doc['subject']}\n\n"
    fwd_html = (f'<div style="color:#555;font-size:13px">---------- Forwarded message ----------<br>From: {esc(doc["from"])}<br>'
                f'Date: {esc(stamp)}<br>Subject: {esc(doc["subject"])}</div><br>')
    text_part = fwd_text + (text or "")
    html_part = fwd_html + (html or f'<pre style="white-space:pre-wrap;font-family:inherit">{esc(text or "")}</pre>')
    chunks: list[bytes] = []

    def put(*lines):
        chunks.append(("\r\n".join(lines) + "\r\n").encode("utf-8"))

    put(*([f"From: {_header_safe(frm)}"] if frm else []), f"To: {', '.join(_header_safe(x) for x in to)}",
        f"Subject: {encode_words(_header_safe(subject))}", "MIME-Version: 1.0", f'Content-Type: multipart/mixed; boundary="{mixed}"', "",
        f"--{mixed}", f'Content-Type: multipart/alternative; boundary="{alt}"', "",
        f"--{alt}", "Content-Type: text/plain; charset=UTF-8", "Content-Transfer-Encoding: base64", "")
    chunks.append(b64_lines(text_part.encode("utf-8")))
    put(f"--{alt}", "Content-Type: text/html; charset=UTF-8", "Content-Transfer-Encoding: base64", "")
    chunks.append(b64_lines(html_part.encode("utf-8")))
    put(f"--{alt}--")
    for f in files:
        name = clean_name(f["name"]) or "file"
        put(f"--{mixed}", f'Content-Type: {_header_safe(f["type"] or "application/octet-stream")}; name="{encode_words(name, " ")}"',
            f'Content-Disposition: attachment; filename="{encode_words(name, " ")}"', "Content-Transfer-Encoding: base64", "")
        chunks.append(b64_lines(f["bytes"]))
    put(f"--{mixed}--")
    return b"".join(chunks)


