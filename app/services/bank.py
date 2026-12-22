"""GEL payments from Bank of Georgia and TBC (port of bank.js). Only READS statements; nothing here can send money.

Outgoing payments feed Debts and expenses; incoming ones are kept apart (to check Wolt / Glovo / Bolt transfers).

Storage keys (same layout as before, so the old data imports 1:1):
  dash:bank:settings    { bogAccounts: [iban], historyFrom: "YYYY-MM-DD" }
  dash:bank:state2      { cursors: { "bog:<iban>" | "tbc": "YYYY-MM-DD" }, lastSyncAt, errors, notes }
  dash:bank:rcp         { <recipientKey>: [name, tin, iban, bankCode, own(0|1)] }
  dash:bank:v2:<year>   [[id, day, tetri, recipientKey, purpose, card?, account?], ...]
  dash:bank:agg         { <recipientKey>: [count, totalTetri, lastDate, lastPurpose, banks(1=BOG,2=TBC)] }
  dash:bank:in:<year>   [[id, day, tetri, "wolt" | "glovo" | "bolt" | "", sender], ...]
"""

import asyncio
import base64
import json
import re
from datetime import UTC, date, datetime, timedelta
from urllib.parse import quote, urlencode

from app.core.clock import today as local_today
from app.core.env import Env
from app.core.js import js_round, js_str, ms, now_iso, round2, to_num
from app.core.kv import SKIP

SETTINGS_KEY = "dash:bank:settings"
STATE_KEY = "dash:bank:state2"
RCP_KEY = "dash:bank:rcp"
TX_PREFIX = "dash:bank:v2:"
AGG_KEY = "dash:bank:agg"
VER_KEY = "dash:bank:ver"  # changes whenever anything the debts depend on changes
CARDS_REREAD_KEY = "dash:bank:cards1"
ACCOUNT_REREAD_KEY = "dash:bank:acct1"
IN_PREFIX = "dash:bank:in:"
INCOMING_REREAD_KEY = "dash:bank:in1"
INCOMING_FROM = "2026-04-29"  # the first delivery-app invoice we have starts here
CHUNK_DAYS = 31
STEP_FETCH_BUDGET = 30  # bank requests per sync step (BOG throttles when asked too fast)
OVERLAP_DAYS = 3  # re-read the last few days so late bookings are caught

BOG_TOKEN_URL = "https://account.bog.ge/auth/realms/bog/protocol/openid-connect/token"
BOG_API_URL = "https://api.businessonline.ge/api"
TBC_API_URL = "https://api.tbcbank.ge"
TBC_LOGIN_KEY = "dash:bank:tbc-login"
TBC_TEST_URL = "https://test-api.tbcbank.ge"

_sync_lock = asyncio.Lock()  # the timer and the Debts page never sync at the same moment


class BudgetSpent(Exception):
    pass


async def bump_version(env: Env) -> None:
    await env.kv.put(VER_KEY, str(ms()))


async def load_version(env: Env) -> str:
    return (await env.kv.get(VER_KEY)) or "0"


# ── settings / state ─────────────────────────────────────────────────────────
def bank_configured(env: Env) -> dict:
    s = env.settings
    return {"bog": bool(s.BOG_CLIENT_ID and s.BOG_CLIENT_SECRET), "tbc": bool(s.TBC_CLIENT_ID and s.TBC_CLIENT_SECRET)}


async def load_bank_settings(env: Env) -> dict:
    s = await env.kv.get(SETTINGS_KEY, "json")
    s = s if isinstance(s, dict) else {}
    return {"bogAccounts": s["bogAccounts"] if isinstance(s.get("bogAccounts"), list) else [], "historyFrom": s.get("historyFrom") or ""}


def _utc_year() -> int:
    return datetime.now(UTC).year


async def save_bank_settings(env: Env, inp: dict) -> dict:
    inp = inp if isinstance(inp, dict) else {}
    raw = inp.get("bogAccounts")
    items = raw if isinstance(raw, list) else re.split(r"[\s,;]+", js_str(raw or ""))
    ibans = []
    for x in items:
        v = re.sub(r"\s+", "", js_str(x).strip().upper())
        if re.fullmatch(r"GE\d{2}[A-Z]{2}\d{16}", v, re.ASCII) and v not in ibans:
            ibans.append(v)
    hf = inp.get("historyFrom")
    history_from = hf if isinstance(hf, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", hf) else ""
    prev = await load_bank_settings(env)
    nxt = {"bogAccounts": ibans, "historyFrom": history_from}
    await env.kv.put(SETTINGS_KEY, nxt)
    if prev["historyFrom"] != nxt["historyFrom"]:  # a new start date restarts the history from that date
        await env.kv.put(STATE_KEY, {"cursors": {}, "lastSyncAt": None, "errors": {}})
        await env.kv.put(AGG_KEY, "{}")
        y1 = _utc_year()
        for y in range(2010, y1 + 1):
            await env.kv.delete(TX_PREFIX + str(y))
        for y in range(int(INCOMING_FROM[:4]), y1 + 1):
            await env.kv.delete(IN_PREFIX + str(y))
    await bump_version(env)
    return nxt


async def load_bank_state(env: Env) -> dict:
    s = await env.kv.get(STATE_KEY, "json")
    s = s if isinstance(s, dict) else {}
    return {"cursors": s.get("cursors") or {}, "lastSyncAt": s.get("lastSyncAt") or None, "errors": s.get("errors") or {}, "notes": s.get("notes") or {}}


def shop_key(name) -> str:
    return re.sub(r"\s+", " ", js_str(name or "").upper()).strip()[:60]


def recipient_key(tx: dict) -> str:
    if tx.get("card"):
        return "c:" + shop_key(tx.get("name"))
    if tx.get("tin"):
        return "t:" + tx["tin"]
    if tx.get("iban"):
        return "i:" + tx["iban"].upper()
    return "n:" + (tx.get("name") or "").lower()


async def load_bank_data(env: Env) -> dict:
    return {"recipients": (await env.kv.get(RCP_KEY, "json")) or {}, "agg": (await env.kv.get(AGG_KEY, "json")) or {}}


def _years(history_from) -> range:
    y0 = int((history_from or "2015")[:4])
    return range(y0, _utc_year() + 1)


async def load_recipient_payments(env: Env, history_from, rk: str) -> list:
    out = []
    for y in _years(history_from):
        for r in (await env.kv.get(TX_PREFIX + str(y), "json")) or []:
            if r[3] == rk:
                out.append(r)
    return out


async def load_payments(env: Env, history_from) -> list:
    keys = [TX_PREFIX + str(y) for y in _years(history_from)]
    got = await env.kv.get_many(keys)
    return [r for k in keys for r in (got.get(k) or [])]


# ── incoming payments (apps.py) ──────────────────────────────────────────────
async def load_incoming(env: Env) -> list:
    keys = [IN_PREFIX + str(y) for y in range(int(INCOMING_FROM[:4]), _utc_year() + 1)]
    got = await env.kv.get_many(keys)
    return [r for k in keys for r in (got.get(k) or [])]


async def save_incoming(env: Env, lst: list) -> None:
    by_year: dict = {}
    for x in lst:
        if x["date"] >= INCOMING_FROM:
            by_year.setdefault(x["date"][:4], []).append(x)
    for year, rows in by_year.items():
        def change(cur, rows=rows):
            cur = cur if isinstance(cur, list) else []
            seen = {r[0] for r in cur}
            before = len(cur)
            for x in rows:
                if x["id"] in seen:
                    continue
                seen.add(x["id"])
                cur.append([x["id"], x["date"], js_round(x["amount"] * 100), x["app"], x["name"][:50]])
            return cur if len(cur) > before else SKIP

        await env.kv.update(IN_PREFIX + year, change)


def paying_app(*texts) -> str:
    """Which app a payment is from: by the sender's name, else by the text of the payment."""
    for s in texts:
        if re.search(r"wolt|ვოლტ", s, re.I):
            return "wolt"
        if re.search(r"glovo|გლოვო", s, re.I):
            return "glovo"
        if re.search(r"(^|[^a-z])bolt|ბოლტ", s, re.I):
            return "bolt"
    return ""


async def save_payments(env: Env, lst: list) -> None:
    rcp_changed = False
    by_year: dict = {}
    keyed = []
    for tx in lst:
        key = recipient_key(tx)
        keyed.append((key, [tx["name"], tx["tin"], tx["iban"], tx["bankCode"], 1 if tx.get("own") else 0], tx))
        row = [tx["id"], tx["date"], js_round(tx["amount"] * 100), key, (tx.get("purpose") or "")[:80]]
        if tx.get("card") or tx.get("account"):
            row.append(tx.get("card") or None)
        if tx.get("account"):
            row.append(tx["account"])
        by_year.setdefault(tx["date"][:4], []).append(row)

    def change_rcp(rcp):
        nonlocal rcp_changed
        rcp = rcp if isinstance(rcp, dict) else {}
        for key, rec, tx in keyed:
            if key not in rcp or (not rcp[key][0] and tx["name"]):
                rcp[key] = rec
                rcp_changed = True
        return rcp if rcp_changed else SKIP

    await env.kv.update(RCP_KEY, change_rcp)
    new_rows: list = []
    replaced = False
    for year, rows in by_year.items():
        def change_year(cur, rows=rows):
            nonlocal replaced
            cur = cur if isinstance(cur, list) else []
            seen = {r[0]: i for i, r in enumerate(cur)}
            added = False
            for r in rows:
                if r[0] in seen:
                    # a row stored before cards / accounts were kept: replace it; the running totals stay as they were
                    i = seen[r[0]]
                    if (len(r) > 5 and r[5]) or (len(r) > 6 and r[6]):
                        if json.dumps(cur[i], ensure_ascii=False) != json.dumps(r, ensure_ascii=False):
                            cur[i] = r
                            added = True
                            replaced = True
                    continue
                cur.append(r)
                seen[r[0]] = len(cur) - 1
                added = True
                new_rows.append(r)
            return cur if added else SKIP

        await env.kv.update(TX_PREFIX + year, change_year)

    agg_changed = replaced or bool(new_rows)
    if new_rows:
        def change_agg(agg):
            agg = agg if isinstance(agg, dict) else {}
            for r in new_rows:  # the running totals per recipient
                a = agg.setdefault(r[3], [0, 0, "", "", 0])
                a[0] += 1
                a[1] += r[2]
                if r[1] >= a[2]:
                    a[2] = r[1]
                    a[3] = r[4]
                a[4] |= 2 if r[0].startswith("tbc:") else 1
            return agg

        await env.kv.update(AGG_KEY, change_agg)
    if agg_changed or rcp_changed:
        await bump_version(env)


# ── dates ────────────────────────────────────────────────────────────────────
def add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def _g(obj, name):
    """Case-insensitive field read (the banks' examples mix camelCase and PascalCase)."""
    if not isinstance(obj, dict):
        return None
    if name in obj:
        return obj[name]
    k = next((x for x in obj if x.lower() == name.lower()), None)
    return obj[k] if k is not None else None


def _s(v) -> str:
    return "" if v is None else js_str(v).strip()


def _n(v):
    return to_num(v) or 0


def _basic(i: str, s: str) -> str:
    return "Basic " + base64.b64encode(f"{i}:{s}".encode("latin-1")).decode()


# ── tokens ───────────────────────────────────────────────────────────────────
async def client_token(env: Env, url: str, cid, secret, extra_body: str = "") -> str:
    cid, secret = js_str(cid or "").strip(), js_str(secret or "").strip()  # copy-paste often adds spaces
    res = await env.http.post(url, content="grant_type=client_credentials" + extra_body,
                              headers={"Content-Type": "application/x-www-form-urlencoded", "Authorization": _basic(cid, secret)})
    try:
        body = res.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    if not res.is_success or not body.get("access_token"):
        raise RuntimeError(f"login failed ({res.status_code}) {body.get('error_description') or body.get('error') or ''}".strip())
    return body["access_token"]


async def _try_token(env: Env, url: str, cid: str, secret: str, extra_body: str = "", apikey: bool = False) -> dict:
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Authorization": _basic(cid, secret)}
    body = "grant_type=client_credentials" + extra_body
    if apikey:
        headers["apikey"] = cid
        body += f"&client_id={quote(cid, safe='')}&client_secret={quote(secret, safe='')}"
    try:
        res = await env.http.post(url, content=body, headers=headers)
        text = res.text
        try:
            j = json.loads(text)
        except ValueError:
            j = {}
        j = j if isinstance(j, dict) else {}
        if res.is_success and j.get("access_token"):
            return {"ok": True, "token": j["access_token"]}
        msg = j.get("error_description") or j.get("message") or j.get("error") or j.get("title") or text[:120]
        return {"ok": False, "status": res.status_code, "msg": js_str(msg or "").strip()}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "status": 0, "msg": str(e)}


async def tbc_login(env: Env, budget: dict) -> dict:
    """TBC login with self-diagnosis: keys as given, swapped, or also in the body (the one that works is remembered)."""
    cid, secret = env.settings.TBC_CLIENT_ID.strip(), env.settings.TBC_CLIENT_SECRET.strip()
    base = (env.settings.TBC_API_URL or TBC_API_URL).rstrip("/")
    variants = [{"name": "normal", "id": cid, "secret": secret}, {"name": "swapped", "id": secret, "secret": cid},
                {"name": "apikey", "id": cid, "secret": secret, "apikey": True}]
    remembered = await env.kv.get(TBC_LOGIN_KEY)
    if remembered:
        variants.sort(key=lambda v: v["name"] != remembered)
    first = None
    for v in variants:
        budget["used"] += 1
        r = await _try_token(env, base + "/oauth/token", v["id"], v["secret"], "&scope=bab_accounts", v.get("apikey", False))
        if r["ok"]:
            if remembered != v["name"]:
                await env.kv.put(TBC_LOGIN_KEY, v["name"])
            return {"token": r["token"], "note": "tbc_swapped" if v["name"] == "swapped" else ""}
        first = first or r
        if r["status"] == 0 or r["status"] >= 500:
            break  # TBC unreachable / down
    if first and (first["status"] == 0 or first["status"] >= 500):
        raise RuntimeError(f"tbc_down|{first['status']}|{first['msg']}")
    for v in variants[:2]:  # explain: are these TBC *test* keys?
        budget["used"] += 1
        r = await _try_token(env, TBC_TEST_URL + "/oauth/token", v["id"], v["secret"], "&scope=bab_accounts")
        if r["ok"]:
            raise RuntimeError("tbc_test_keys||")
    m = ((first or {}).get("msg") or "").lower()
    if "clientid" in m or "client id" in m or "invalid client" in m:
        raise RuntimeError(f"tbc_unknown_id|{first['status']}|{first['msg']}")
    raise RuntimeError(f"tbc_bad_keys|{(first or {}).get('status') or ''}|{(first or {}).get('msg') or ''}")


# ── Bank of Georgia ──────────────────────────────────────────────────────────
GEO = re.compile(r"[Ⴀ-ჿ]")


def parse_card(texts: list) -> dict | None:
    """A card purchase: { shop, card: [last4, "YYYY-MM-DD", shopInGeorgian, mcc] } or None."""
    lst = [x for x in (_s(t) for t in texts) if x]
    alls = " ; ".join(lst)
    m = re.search(r"ბარათის\s*(?:No|ნომერი)\s*:?\s*[\d*xX]*(\d{4})(?![\d*xX])", alls)
    if not m:
        return None
    last4 = m.group(1)
    shops = [x.strip() for x in ((re.search(r"(?:ობიექტი|მერჩანტის დასახელება)\s*:\s*([^;]+)", s) or [None, None])[1] for s in lst) if x]
    if not shops:
        return None
    shop = shops[0].split(",")[0].strip()
    if not shop:
        return None
    ka = next((s for s in shops if GEO.search(s)), "")
    d = re.search(r"თარიღი\s*:\s*(\d{2})/(\d{2})/(\d{4})", alls)
    mm = re.search(r"MCC\s*:\s*(\d{3,4})", alls)
    return {"shop": shop, "card": [last4, f"{d.group(3)}-{d.group(2)}-{d.group(1)}" if d else "", "" if ka == shop else ka.split(",")[0].strip(),
                                   mm.group(1) if mm else ""]}


def _bog_incoming(r) -> dict | None:
    credit = _n(_g(r, "entryAmountCredit"))
    rid = _s(_g(r, "entryId")) or _s(_g(r, "documentKey"))
    if credit <= 0 or not rid:
        return None
    snd, ben = _g(r, "senderDetails") or {}, _g(r, "beneficiaryDetails") or {}
    tin = _s(_g(snd, "inn"))
    if tin and tin == _s(_g(ben, "inn")):
        return None  # between our own accounts
    name = _s(_g(snd, "name"))
    return {"in": True, "id": "bog:" + rid, "date": _s(_g(r, "entryDate"))[:10], "amount": credit, "name": name,
            "app": paying_app(name, f"{_s(_g(r, 'documentNomination'))} {_s(_g(r, 'entryComment'))}")}


def bog_record(r, iban: str) -> dict | None:
    debit = _n(_g(r, "entryAmountDebit"))
    if debit <= 0:
        return _bog_incoming(r)
    ben, snd = _g(r, "beneficiaryDetails") or {}, _g(r, "senderDetails") or {}
    rid = _s(_g(r, "entryId")) or _s(_g(r, "documentKey"))
    if not rid:
        return None
    tin = _s(_g(ben, "inn"))
    purpose = _s(_g(r, "documentNomination")) or _s(_g(r, "entryComment"))
    if not tin:
        c = parse_card([_g(r, "entryComment"), _g(r, "documentNomination"), _g(r, "documentInformation")])
        if c:
            return {"id": "bog:" + rid, "bank": "BOG", "account": iban, "date": _s(_g(r, "entryDate"))[:10], "amount": round2(debit),
                    "name": c["shop"], "tin": "", "iban": "", "bankCode": "", "purpose": purpose, "own": False, "card": c["card"]}
    return {"id": "bog:" + rid, "bank": "BOG", "account": iban, "date": _s(_g(r, "entryDate"))[:10], "amount": round2(debit),
            "name": _s(_g(ben, "name")), "tin": tin, "iban": _s(_g(ben, "accountNumber")), "bankCode": _s(_g(ben, "bankCode")),
            "purpose": purpose, "own": bool(tin) and tin == _s(_g(snd, "inn"))}


async def bog_chunk(env: Env, token: str, iban: str, frm: str, to: str, budget: dict) -> list:
    base = (env.settings.BOG_API_URL or BOG_API_URL).rstrip("/")
    headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
    first = await env.http.get(f"{base}/v2/statement/{iban}/GEL/{frm}/{to}", headers=headers)
    budget["used"] += 1
    if not first.is_success:
        raise RuntimeError(f"BOG statement {first.status_code}: {first.text[:150]}")
    body = first.json()
    records = list(_g(body, "records") or [])
    sid = _g(body, "id")
    tc = _g(body, "totalCount")
    total = _n(tc if tc is not None else _g(body, "count"))
    page = 2
    while len(records) < total and sid is not None:
        if budget["used"] >= STEP_FETCH_BUDGET:
            raise BudgetSpent()
        res = await env.http.get(f"{base}/v2/statement/{iban}/GEL/{sid}/{page}", headers=headers)
        budget["used"] += 1
        if not res.is_success:
            raise RuntimeError(f"BOG statement page {res.status_code}")
        more = res.json()
        recs = more if isinstance(more, list) else (_g(more, "records") or [])
        if not recs:
            break
        records += recs
        page += 1
    return [x for x in (bog_record(r, iban) for r in records) if x and x.get("date")]


# ── TBC ──────────────────────────────────────────────────────────────────────
def tbc_record(t) -> dict | None:
    if _s(_g(t, "currency")).upper() != "GEL":
        return None
    p = _g(t, "partnerAccountInfo") or {}
    rid = _s(_g(t, "movementId")) or _s(_g(t, "transactionReference"))
    if not rid:
        return None
    if _g(t, "isDebit") is False:
        name = _s(_g(p, "partnerName"))
        return {"in": True, "id": "tbc:" + rid, "date": _s(_g(t, "date"))[:10], "amount": abs(_n(_g(t, "amount"))), "name": name,
                "app": paying_app(name, f"{_s(_g(t, 'purpose'))} {_s(_g(t, 'additionalDescription'))}")}
    if _g(t, "isDebit") is not True:
        return None
    return {"id": "tbc:" + rid, "bank": "TBC", "account": _s(_g(t, "accountNumber")) or "", "date": _s(_g(t, "date"))[:10],
            "amount": round2(abs(_n(_g(t, "amount")))), "name": _s(_g(p, "partnerName")), "tin": _s(_g(p, "taxCode")),
            "iban": _s(_g(p, "accountIban")), "bankCode": "",
            "purpose": " · ".join(x for x in (_s(_g(t, "purpose")), _s(_g(t, "additionalDescription"))) if x), "own": False}


async def tbc_chunk(env: Env, token: str, frm: str, to: str, budget: dict) -> list:
    base = (env.settings.TBC_API_URL or TBC_API_URL).rstrip("/")
    out = []
    page = 0
    while True:
        if budget["used"] >= STEP_FETCH_BUDGET:
            raise BudgetSpent()
        qs = urlencode({"PeriodFrom": frm + "T00:00:00", "PeriodTo": to + "T23:59:59", "PageIndex": str(page), "PageSize": "700"})
        res = await env.http.get(f"{base}/bab/v1/accounts/movements?{qs}", headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
        budget["used"] += 1
        if not res.is_success:
            raise RuntimeError(f"TBC movements {res.status_code}: {res.text[:150]}")
        body = res.json()
        txs = _g(body, "transactions") or []
        out += txs
        total = _n(_g(body, "total"))
        if not txs or (page + 1) * 700 >= total:
            break
        page += 1
    return [x for x in (tbc_record(t) for t in out) if x and x.get("date")]


# ── sync one step ────────────────────────────────────────────────────────────
async def scheduled_bank_sync(env: Env) -> None:
    cfg = bank_configured(env)
    if not cfg["bog"] and not cfg["tbc"]:
        return
    if not (await load_bank_settings(env))["historyFrom"]:
        return
    await sync_step(env)


async def sync_step(env: Env) -> dict:
    """Reads up to ~30 bank requests' worth of history, saves it and remembers where it stopped.
    Call again until { done: true } (the Debts tab does this by itself)."""
    async with _sync_lock:
        return await _sync_step(env)


async def _sync_step(env: Env) -> dict:
    cfg = bank_configured(env)
    settings = await load_bank_settings(env)
    state = await load_bank_state(env)
    if not cfg["bog"] and not cfg["tbc"]:
        return {"done": True, "configured": cfg, "state": state, "message": "no_bank_secrets"}
    if not settings["historyFrom"]:
        return {"done": True, "configured": cfg, "state": state, "message": "no_start_date"}
    end = local_today(env)
    sources = []
    if cfg["tbc"]:
        sources.append({"key": "tbc"})
    if cfg["bog"]:
        sources += [{"key": "bog:" + i, "iban": i} for i in settings["bogAccounts"]]
    cursors = state["cursors"]
    reread = cfg["bog"] and not await env.kv.get(CARDS_REREAD_KEY)
    if reread:
        for s in sources:
            if s.get("iban"):
                cursors.pop(s["key"], None)
    reread_accounts = not await env.kv.get(ACCOUNT_REREAD_KEY)
    if reread_accounts:
        for s in sources:
            cursors.pop(s["key"], None)
    reread_incoming = not await env.kv.get(INCOMING_REREAD_KEY)
    if reread_incoming:
        for s in sources:
            if (cursors.get(s["key"]) or "") > INCOMING_FROM:
                cursors[s["key"]] = INCOMING_FROM
    # the account furthest behind first (TBC stays first: one quick request when caught up)
    sources.sort(key=lambda s: ("0" if s["key"] == "tbc" else "1") + (cursors.get(s["key"]) or settings["historyFrom"]))
    budget = {"used": 0}
    tokens: dict = {}
    collected, incoming = [], []
    before = json.dumps([state["errors"], state["notes"]], sort_keys=False, ensure_ascii=False)
    state["errors"] = {}
    state["notes"] = {}
    s = env.settings
    for src in sources:
        cursor = cursors.get(src["key"]) or settings["historyFrom"]
        if cursor < settings["historyFrom"]:
            cursor = settings["historyFrom"]
        try:
            while cursor <= end and budget["used"] < STEP_FETCH_BUDGET:
                to = min(add_days(cursor, CHUNK_DAYS - 1), end)
                if src["key"] == "tbc":
                    if not tokens.get("tbc"):
                        login = await tbc_login(env, budget)
                        tokens["tbc"] = login["token"]
                        if login["note"]:
                            state["notes"] = {**state["notes"], "tbc": login["note"]}
                    recs = await tbc_chunk(env, tokens["tbc"], cursor, to, budget)
                else:
                    if not tokens.get("bog"):
                        tokens["bog"] = await client_token(env, s.BOG_TOKEN_URL or BOG_TOKEN_URL, s.BOG_CLIENT_ID, s.BOG_CLIENT_SECRET)
                    budget["used"] += 1
                    recs = await bog_chunk(env, tokens["bog"], src["iban"], cursor, to, budget)
                for x in recs:
                    (incoming if x.get("in") else collected).append(x)
                if to >= end:
                    cursor = add_days(end, -OVERLAP_DAYS)  # caught up: next time re-read the last days
                    break
                cursor = add_days(to, 1)
            cursors[src["key"]] = cursor
        except BudgetSpent:
            cursors[src["key"]] = cursor
        except Exception as e:  # noqa: BLE001
            state["errors"][src["key"]] = (str(e) or e.__class__.__name__)[:200]
            cursors[src["key"]] = cursor
    if collected:
        await save_payments(env, collected)
    if incoming:
        await save_incoming(env, incoming)
    lim = add_days(end, -OVERLAP_DAYS)
    done = all((cursors.get(x["key"]) or "") >= lim for x in sources) or bool(state["errors"])
    state["lastSyncAt"] = now_iso()
    await env.kv.put(STATE_KEY, state)
    if reread:
        await env.kv.put(CARDS_REREAD_KEY, now_iso())
    if reread_accounts:
        await env.kv.put(ACCOUNT_REREAD_KEY, now_iso())
    if reread_incoming:
        await env.kv.put(INCOMING_REREAD_KEY, now_iso())
    if json.dumps([state["errors"], state["notes"]], ensure_ascii=False) != before:
        await bump_version(env)
    return {"done": done, "configured": cfg, "state": state, "saved": len(collected),
            "behind": [{"source": x["key"], "at": cursors.get(x["key"])} for x in sources if (cursors.get(x["key"]) or "") < lim]}
