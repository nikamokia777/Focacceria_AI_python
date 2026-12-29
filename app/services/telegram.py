"""The Telegram bot (port of telegram.js).

In the employees' group:
  • A photo of a waybill (or its number) → the bot pulls it from rs.ge, compares every line with the product list and
    replies with Approve / Reject buttons. Approve → History on the website; Reject → asks for the reason → Mistakes.
    Either way the CEO gets a short notice in their private chat.
  • A shopping list, one product per line ("რუკოლა 2კგ") → the products are ticked in the Orders tab.
  • Storage alarms (stock.py): Approve ticks the product in the order; Disapprove asks for a comment and adds a task.
  • MyStorage: „მივიღეთ:“ / „მოვამზადეთ:“ messages → what was understood + ✅ / ✏️.

In the CEO's private chat: /start · /password <new>

Changed on purpose (bug 5 of the report): the CEO is ONLY the chat in the CEO_CHAT_ID setting. Nobody becomes the CEO by
being the first to write /start, and /resetceo no longer exists. /start from anyone while CEO_CHAT_ID is empty answers
with their Chat ID, so the owner can copy it into the settings.

Who may use it: everyone in the one group set in GROUP_CHAT_ID, and in a private chat the CEO and the people in
TELEGRAM_STAFF_IDS. Anyone else only gets their own ID back. Every button counts once, also when two people tap together.
"""

import asyncio
import base64
import hashlib
import logging
import re
import secrets
from urllib.parse import quote

from app.core.env import Env
from app.core.js import clean_number, js_round, js_str, now_iso, to_fixed, to_num
from app.integrations.rsge import lookup_waybill, normalize_waybill_number
from app.core.kv import SKIP
from app.services import mystorage
from app.services.auth import AuthError, set_password
from app.services.orders import match_product, parse_order_message
from app.services.store import (apply_order_ops, get_log_record, load_base_prices, load_order, load_settings, patch_log,
                                receive_order_items, to_whatsapp_number, upsert_log)
from app.services.telegram_texts import TEXTS

log = logging.getLogger("focacceria.telegram")

PENDING_TTL = 60 * 60 * 24 * 14  # keep an unanswered waybill for 14 days
LINK_TTL = 60 * 60 * 24 * 90  # old "send later" WhatsApp buttons keep working for 90 days
COMMENT_TTL = 60 * 60 * 2  # wait up to 2 hours for a rejection reason
MAX_LINES = 40
MY_TTL = 60 * 60 * 24 * 3  # an unconfirmed „მივიღეთ:“ / „მოვამზადეთ:“ waits 3 days
STOCK_TTL = 60 * 60 * 24 * 30
UNITS = {"1": "ცალი", "2": "კგ", "3": "გრ", "4": "ლ", "5": "ტ"}

# Texts that changed with the CEO fix (bug 5); the rest come word for word from the old bot.
NEW_TEXTS = {
    "ka": {
        "noAccess": lambda uid: f"ეს ბოტი მხოლოდ ფოკაჩერიის თანამშრომლებისთვისაა.\nთქვენი ID: <code>{uid}</code>",
        "noAccessTap": "ეს ბოტი მხოლოდ თანამშრომლებისთვისაა.",
        "pwUsage": "გამოიყენეთ ასე:\n/password ახალი_პაროლი\n(12-დან 128 სიმბოლომდე)",
        "noCeo": "⚠️ დირექტორის ჩატი ჯერ არ არის მითითებული. დირექტორმა ბოტს პირად ჩატში /start უნდა გაუგზავნოს და მიღებული "
                 "ნომერი პარამეტრებში (CEO_CHAT_ID) ჩაწეროს.",
        "ceoNotSet": lambda cid: (f"დირექტორი პარამეტრებში ჯერ არ არის მითითებული.\nთქვენი Chat ID: <code>{cid}</code>\n"
                                  "თუ თქვენ ხართ დირექტორი, ეს ნომერი ჩაწერეთ .env ფაილში CEO_CHAT_ID-ად და გადატვირთეთ პროგრამა."),
    },
    "en": {
        "noAccess": lambda uid: f"This bot is only for Focacceria's staff.\nYour ID: <code>{uid}</code>",
        "noAccessTap": "This bot is only for staff.",
        "pwUsage": "Use it like this:\n/password new_password\n(12 to 128 characters)",
        "noCeo": "⚠️ The CEO's chat is not set yet. The CEO should send /start to the bot in a private chat and put the number "
                 "it answers into the settings (CEO_CHAT_ID).",
        "ceoNotSet": lambda cid: (f"The CEO is not set in the settings yet.\nYour Chat ID: <code>{cid}</code>\n"
                                  "If you are the CEO, put this number into the .env file as CEO_CHAT_ID and restart the app."),
    },
}


def texts(env: Env) -> dict:
    lang = "en" if env.settings.BOT_LANG == "en" else "ka"
    return {**TEXTS[lang], **NEW_TEXTS[lang]}


def _s(v) -> str:
    """`${v}` in a JavaScript template."""
    return js_str("undefined" if v is None else v)


# ── WhatsApp message texts (plain text — edit the wording here) ──────────────
def _wa_head(p: dict) -> str:
    date = f" ({_s(p.get('date'))})" if p.get("date") else ""
    return f"გამარჯობა!\nზედნადები № {_s(p.get('number'))}{date}"


WHATSAPP = {
    # kind "d": to the distributor about a rejected waybill
    "d": lambda p: f"{_wa_head(p)} — მიღებისას აღმოჩნდა პრობლემა:\n{_s(p.get('comment') or '—')}\n\nგთხოვთ დაგვიკავშირდეთ.",
    # kind "a": to the accountant about an approved waybill
    "a": lambda p: (f"{_wa_head(p)} შემოწმებულია და დადასტურებულია.\n"
                    + (f"მომწოდებელი: {_s(p.get('seller'))}\n" if p.get("seller") else "")
                    + (f"ჯამი: {_s(p.get('total'))} ₾\n" if p.get("total") else "")
                    + f"შეამოწმა: {_s(p.get('by') or '—')}"),
}

# The web address of this app (PUBLIC_URL, else the address Telegram's webhook call came to)
_origin = ""


# ── Telegram API ─────────────────────────────────────────────────────────────
def esc(s) -> str:
    return ("" if s is None else js_str(s)).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


BOT_REFUSED = "dash:bot:group-refused"  # the staff group refused the bot's last message; alerts.watch tells the CEO (task 0.10)


async def tg(env: Env, method: str, payload: dict) -> dict:
    res = await env.http.post(f"https://api.telegram.org/bot{env.settings.TELEGRAM_BOT_TOKEN}/{method}", json=payload)
    try:
        data = res.json()
    except ValueError:
        data = None
    data = data or {"ok": False, "description": f"HTTP {res.status_code}"}
    if method.startswith("send") and env.settings.GROUP_CHAT_ID.strip() and str(payload.get("chat_id")) == env.settings.GROUP_CHAT_ID.strip():
        await _note_group(env, bool(data.get("ok")))
    return data


async def _note_group(env: Env, ok: bool) -> None:
    """Remembers whether the group takes the bot's messages; written only when that changes. Never stops a message."""
    try:
        if bool(await env.kv.get(BOT_REFUSED, "json")) == ok:
            await (env.kv.delete(BOT_REFUSED) if ok else env.kv.put(BOT_REFUSED, {"at": now_iso()}))
    except Exception:  # noqa: BLE001
        log.warning("could not note whether the group took the message")


def send(env: Env, chat_id, text: str, **extra):
    return tg(env, "sendMessage", {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True, **extra})


def _reply_to(message_id) -> dict:
    return {"reply_to_message_id": message_id, "allow_sending_without_reply": True}


FORCE_REPLY = {"force_reply": True, "selective": True}


async def webhook_secret(env: Env) -> str:
    """A secret Telegram echoes back on every webhook call, so strangers can't fake updates."""
    if env.settings.TELEGRAM_WEBHOOK_SECRET:
        return env.settings.TELEGRAM_WEBHOOK_SECRET
    return hashlib.sha256(f"webhook:{env.settings.TELEGRAM_BOT_TOKEN}".encode()).hexdigest()


async def setup_webhook(env: Env, origin: str) -> dict:
    """One-time setup: tell Telegram where to deliver updates."""
    return await tg(env, "setWebhook", {"url": f"{origin}/telegram-webhook", "secret_token": await webhook_secret(env),
                                        "allowed_updates": ["message", "callback_query"]})


# ── Reading the waybill number from a photo ──────────────────────────────────
async def download_file(env: Env, file_id: str) -> str:
    info = await tg(env, "getFile", {"file_id": file_id})
    if not info.get("ok"):
        raise RuntimeError(info.get("description") or "getFile failed")
    res = await env.http.get(f"https://api.telegram.org/file/bot{env.settings.TELEGRAM_BOT_TOKEN}/{info['result']['file_path']}")
    if res.status_code >= 400:
        raise RuntimeError(f"file download HTTP {res.status_code}")
    return base64.b64encode(res.content).decode()


GEMINI_PROMPT = """This is a photo of a Georgian electronic waybill (სასაქონლო ზედნადები) from rs.ge, or of its number.
Find the waybill number (ზედნადების ნომერი). It is usually printed as "ელ-" followed by about 10 digits, e.g. ელ-0988938607.
Reply with ONLY the digits of the waybill number (keep leading zeros). If you cannot find one, reply with exactly NONE."""


async def read_waybill_number(env: Env, b64: str, mime_type: str) -> str:
    if not env.settings.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")
    body = {"contents": [{"parts": [{"text": GEMINI_PROMPT}, {"inline_data": {"mime_type": mime_type, "data": b64}}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 2000}}
    res, data = None, {}
    for attempt in range(3):
        res = await env.http.post(f"https://generativelanguage.googleapis.com/v1beta/models/{env.settings.AI_MODEL_PHOTO}:generateContent",
                                  params={"key": env.settings.GEMINI_API_KEY}, json=body)
        try:
            data = res.json()
        except ValueError:
            data = {}
        if res.status_code < 400:
            break
        transient = res.status_code == 429 or res.status_code >= 500
        if not transient or attempt == 2:
            break
        await asyncio.sleep(1 if attempt == 0 else 2.5)
    if res.status_code >= 400:
        raise RuntimeError(((data or {}).get("error") or {}).get("message") or "Gemini error")
    parts = ((((data or {}).get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    return normalize_waybill_number("".join(p.get("text") or "" for p in parts))


# ── Price comparison ─────────────────────────────────────────────────────────
def _norm(s) -> str:
    return ("" if s is None else js_str(s)).strip().lower()


def find_base(base_prices: list, item: dict) -> dict | None:
    code = _norm(item.get("code"))
    if code:
        by_code = next((b for b in base_prices if _norm(b.get("code")) == code), None)
        if by_code:
            return by_code
    name = _norm(item.get("name"))
    if not name:
        return None
    # the same name wins; otherwise the closest name that contains the other one
    # ("პომიდორი ჩერი" must not land on plain "პომიდორი" when both are in the list)
    best, best_score = None, 0
    for b in base_prices:
        for n in (_norm(b.get("name")), _norm(b.get("nameRs"))):
            if len(n) < 3:
                continue
            score = 1000 if n == name else (500 - abs(len(n) - len(name))) if (name in n or n in name) else 0
            if score > best_score:
                best, best_score = b, score
    return best


def compare_goods(goods: list, base_prices: list) -> list:
    out = []
    for g in goods:
        base = find_base(base_prices, g)
        bp = to_num(base.get("basePrice")) if base else None
        base_price = bp if bp is not None and bp > 0 else None  # a price never filled in (0) has nothing to compare with
        status = "noprice" if base else "unknown"
        diff = None
        if base_price is not None:
            diff = g["price"] - base_price
            status = "ok" if abs(diff) < 0.005 else "high" if diff > 0 else "low"
        out.append({**g, "basePrice": base_price, "diff": diff, "status": status, "supplier": (base or {}).get("supplier") or "",
                    "baseId": (base or {}).get("id"), "phone": (base or {}).get("phone") or ""})
    return out


def money(n) -> str:
    v = to_num(n if n else 0)
    return "NaN" if v is None else to_fixed(v, 2)


def qty(n) -> str:
    v = to_num(n if n else 0)
    return "NaN" if v is None else js_str(clean_number(js_round(v * 1000) / 1000))


def goods_line(t: dict, r: dict) -> str:
    unit = r.get("unitText") or UNITS.get(js_str(r.get("unitId"))) or ""
    head = f"{esc(r.get('name'))} — {qty(r.get('quantity'))}{' ' + esc(unit) if unit else ''} × {money(r.get('price'))}"
    if r["status"] in ("high", "low"):
        pct = f" ({'+' if r['diff'] > 0 else ''}{to_fixed((r['diff'] / r['basePrice']) * 100, 1)}%)" if r.get("basePrice") else ""
        return f"{'🔴 ▲' if r['status'] == 'high' else '🔵 ▼'} {head} | {t['base']}: {money(r['basePrice'])}{pct}"
    return f"• {head}"


def _rows_total(rows: list) -> float:
    s = 0
    for r in rows:
        s += r.get("amount") or r["price"] * r["quantity"]
    return s


def build_summary(t: dict, waybill: dict, rows: list) -> str:
    bad = [r for r in rows if r["status"] in ("high", "low")]
    unknown = [r for r in rows if r["status"] == "unknown"]
    no_price = [r for r in rows if r["status"] == "noprice"]
    ok_rows = [r for r in rows if r["status"] == "ok"]
    out = f"🧾 <b>{t['waybill']} № {esc(waybill.get('number'))}</b>\n"
    if waybill.get("sellerName"):
        out += f"{t['seller']}: {esc(waybill['sellerName'])}\n"
    out += f"{t['total']}: {money(waybill.get('fullAmount') or _rows_total(rows))} ₾\n"
    st = to_num(waybill.get("status"))
    if st is not None and st < 0:
        out += f"\n{t['cancelled']}\n"
    budget = MAX_LINES

    def section(title, lst):
        nonlocal out, budget
        if not lst:
            return
        out += f"\n<b>{title} ({len(lst)})</b>\n"
        shown = lst[:max(budget, 0)]
        for r in shown:
            out += goods_line(t, r) + "\n"
        budget -= len(shown)
        if len(lst) > len(shown):
            out += f"{t['more'](len(lst) - len(shown))}\n"

    section(f"⚠️ {t['mismatches']}", bad)
    section(f"❓ {t['newItems']}", unknown)
    section(f"➖ {t['noPriceItems']}", no_price)
    section(f"✅ {t['okItems']}", ok_rows)
    out += "\n" + (t["hasIssues"](len(bad)) if bad else "" if unknown or no_price else t["allOk"])
    return out.strip()


# ── Helpers ──────────────────────────────────────────────────────────────────
def display_name(user) -> str:
    user = user or {}
    full = " ".join(js_str(x) for x in (user.get("first_name"), user.get("last_name")) if x).strip()
    return full or (f"@{user['username']}" if user.get("username") else "—")


def most_common(lst: list) -> str:
    counts: dict = {}
    for x in lst:
        counts[x] = counts.get(x, 0) + 1
    best = ""
    for x, n in counts.items():
        if not best or n > counts[best]:
            best = x
    return best


def new_token() -> str:
    return secrets.token_hex(9)


async def ceo_chat_id(env: Env) -> str | None:
    """Bug 5 fixed: only the CEO_CHAT_ID setting, never "whoever wrote /start first"."""
    return env.settings.CEO_CHAT_ID or None


def may_use(env: Env, chat: dict | None) -> bool:
    """The staff group, or a private chat with the CEO or a person on the list (a private chat has the person's own ID)."""
    cid = js_str((chat or {}).get("id"))
    if not cid:
        return False
    if chat.get("type") == "private":
        return cid in {env.settings.CEO_CHAT_ID.strip(), *(x.strip() for x in env.settings.TELEGRAM_STAFF_IDS.split(","))}
    return cid == env.settings.GROUP_CHAT_ID.strip()


async def claim(env: Env, key: str, status: str, ttl: int, **fields) -> dict | None:
    """Takes an open question by changing its status under the key's lock. None when somebody was faster: only one tap counts."""
    out: dict = {}

    def change(p):
        if not isinstance(p, dict) or p.get("status") != "open":
            return SKIP
        out["p"] = {**p, "status": status, **fields}
        return out["p"]

    await env.kv.update(key, change, ttl=ttl)
    return out.get("p")


# ── Waybills ─────────────────────────────────────────────────────────────────
async def process_waybill(env: Env, msg: dict, number: str, has_photo: bool = False) -> None:
    """Look the waybill up, compare prices, post the result with buttons."""
    t = texts(env)
    chat_id = msg["chat"]["id"]
    reply = _reply_to(msg["message_id"])
    try:
        waybill = await lookup_waybill(env, number)
    except Exception as e:  # noqa: BLE001
        await send(env, chat_id, t["failed"](esc(str(e))), **reply)
        return
    if not waybill:
        await send(env, chat_id, t["notFound"](esc(number)), **reply)
        return
    rows = compare_goods(waybill["goods"], await load_base_prices(env))
    summary = build_summary(t, waybill, rows)
    token = new_token()
    sent = await send(env, chat_id, f"{summary}\n\n{t['ask']}", **reply, reply_markup={"inline_keyboard": [[
        {"text": t["approve"], "callback_data": f"a:{token}"}, {"text": t["reject"], "callback_data": f"r:{token}"}]]})
    if not sent.get("ok"):
        return
    await env.kv.put(f"pending:{token}", {
        "status": "open", "number": waybill.get("number") or number, "summary": summary, "chatId": chat_id,
        "sourceMessageId": msg["message_id"],  # the employee's photo / text
        "hasPhoto": has_photo,  # copy the photo to the CEO later
        "resultMessageId": sent["result"]["message_id"],  # the bot's message with buttons
        "createdAt": now_iso(), "seller": waybill.get("sellerName") or "", "sellerTin": waybill.get("sellerTin") or "",
        "total": money(waybill.get("fullAmount") or _rows_total(rows)),
        "date": js_str(waybill.get("deliveryDate") or waybill.get("beginDate") or waybill.get("createDate") or "")[:10],
        "baseIds": list(dict.fromkeys(r["baseId"] for r in rows if r["baseId"] is not None)),
        "distributorPhone": most_common([r["phone"] for r in rows if r["phone"]]),
        # compact copy of the lines for the website
        "rows": [{"n": r.get("name"), "c": r.get("code"), "q": r.get("quantity"), "u": r.get("unitText") or UNITS.get(js_str(r.get("unitId"))) or "",
                  "p": r.get("price"), "b": r["basePrice"], "s": r["status"]} for r in rows],
    }, ttl=PENDING_TTL)


def log_record(token: str, p: dict, extra: dict) -> dict:
    """The record shown on the website (History / Mistakes)."""
    return {"token": token, "kind": "waybill", "number": p.get("number"), "seller": p.get("seller") or "", "sellerTin": p.get("sellerTin") or "",
            "total": p.get("total") or "", "date": p.get("date") or "", "by": p.get("by") or "", "comment": p.get("comment") or "",
            "rows": p.get("rows") or [], "baseIds": p.get("baseIds") or [], "distributorPhone": p.get("distributorPhone") or "",
            "createdAt": p.get("createdAt") or now_iso(), **extra}


async def notify_ceo(env: Env, rec: dict, kind: str, extra_lines: list | None = None) -> bool:
    """Short notice to the CEO's private chat, with a button that opens the website."""
    t = texts(env)
    ceo = await ceo_chat_id(env)
    if not ceo:
        await send(env, rec["chatId"], t["noCeo"])
        return False
    if rec.get("hasPhoto"):
        await tg(env, "copyMessage", {"chat_id": ceo, "from_chat_id": rec["chatId"], "message_id": rec["sourceMessageId"]})
    heading = t["ceoApproved"](esc(rec.get("number"))) if kind == "a" else t["ceoRejected"](esc(rec.get("number")))
    text = f"<b>{heading}</b>\n"
    if rec.get("seller"):
        text += f"{t['seller']}: {esc(rec['seller'])}\n"
    if rec.get("total"):
        text += f"{t['total']}: {esc(rec['total'])} ₾\n"
    text += f"{t['checkedBy']}: {esc(rec.get('by'))}\n"
    if kind == "d":
        text += f"{t['reason']}: {esc(rec.get('comment') or '—')}\n"
    for line in [x for x in extra_lines or [] if x]:
        text += f"{line}\n"
    url = f"{_origin}/#{'history' if kind == 'a' else 'mistakes'}" if _origin.startswith("https://") else ""
    extra = {"reply_markup": {"inline_keyboard": [[{"text": t["openHistory"] if kind == "a" else t["openMistakes"], "url": url}]]}} if url else {}
    sent = await send(env, ceo, text.strip(), **extra)
    return bool(sent.get("ok"))


# ── WhatsApp links (/wa/<token>/<a|d>) ───────────────────────────────────────
def later_button(t: dict, token: str, kind: str) -> dict:
    return {"text": t["laterDistributor"] if kind == "d" else t["laterAccountant"], "url": f"{_origin}/wa/{token}/{kind}"}


async def distributor_number(env: Env, rec: dict) -> str:
    """Phone number of the distributor: taken from the products on this waybill."""
    ids = set(rec.get("baseIds") or [])
    phone = ""
    if ids:
        phone = most_common([p["phone"] for p in await load_base_prices(env) if p.get("id") in ids and p.get("phone")])
    return to_whatsapp_number(phone or rec.get("distributorPhone"))


async def update_ceo_message(env: Env, pending: dict, token: str, kind: str, status_line: str) -> None:
    """Messages sent before the website buttons had their WhatsApp buttons in Telegram."""
    t = texts(env)
    if not pending.get("ceoMessageId"):
        return
    await tg(env, "editMessageText", {"chat_id": pending.get("ceoChatId"), "message_id": pending["ceoMessageId"],
                                      "text": f"{_s(pending.get('ceoText'))}\n\n<b>{esc(status_line)}</b>", "parse_mode": "HTML",
                                      "disable_web_page_preview": True, "reply_markup": {"inline_keyboard": [[later_button(t, token, kind)]]}})


def encode_uri_component(s: str) -> str:
    return quote(s, safe="!'()*-._~")


async def whatsapp_link(env: Env, token: str, kind: str) -> tuple[int, str]:
    """→ (302, wa.me address), and records that it was sent; or (404, a small "link expired" page)."""
    t = texts(env)
    valid = re.fullmatch(r"[0-9a-f]{8,64}", token) is not None and kind in ("a", "d")
    rec = await get_log_record(env, token) if valid else None
    pending = None
    if valid and not rec:
        pending = await env.kv.get(f"pending:{token}", "json")
        rec = pending
    allowed = ("rejected", "resolved") if kind == "d" else ("approved",)
    if not rec or rec.get("status") not in allowed:
        return 404, ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                     f'<p style="font:16px sans-serif;padding:24px">{esc(t["linkExpired"])}</p>')
    number = await distributor_number(env, rec) if kind == "d" else to_whatsapp_number((await load_settings(env)).get("accountantPhone"))
    target = f"https://wa.me/{number}?text={encode_uri_component(WHATSAPP[kind](rec))}"

    async def mark():
        field = "distributorSentAt" if kind == "d" else "accountantSentAt"
        updated = await patch_log(env, token, lambda r: {**r, field: now_iso()})
        if pending and not updated:
            key = "distributorDecision" if kind == "d" else "accountantDecision"
            if pending.get(key) != "yes":
                pending[key] = "yes"
                await env.kv.put(f"pending:{token}", pending, ttl=LINK_TTL)
                await update_ceo_message(env, pending, token, kind, t["waOpened"])

    env.run_later(mark())
    return 302, target


async def handle_ceo_no(env: Env, cq: dict, kind: str, token: str | None) -> None:
    """"No" under an old Telegram WhatsApp question."""
    t = texts(env)
    key = f"pending:{token}"
    pending = await env.kv.get(key, "json") if token else None
    if not pending:
        await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"], "text": t["expired"], "show_alert": True})
        return
    dk = "distributorDecision" if kind == "d" else "accountantDecision"
    if not pending.get(dk):
        pending[dk] = "no"
        await env.kv.put(key, pending, ttl=LINK_TTL)
    await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"]})
    await update_ceo_message(env, pending, token, kind, t["notSent"])


# ── Approve / Reject buttons ─────────────────────────────────────────────────
async def handle_callback(env: Env, cq: dict) -> None:
    t = texts(env)
    parts = js_str(cq.get("data") or "").split(":")
    action, token = parts[0], (parts[1] if len(parts) > 1 else None)
    if not may_use(env, (cq.get("message") or {}).get("chat")):
        await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"], "text": t["noAccessTap"], "show_alert": True})
        return
    if action in ("an", "dn"):
        return await handle_ceo_no(env, cq, action[0], token)
    if action in ("sa", "sr"):
        return await handle_stock_callback(env, cq, action == "sa", token)
    if action in ("myA", "myE"):
        return await handle_my_callback(env, cq, action == "myA", token)
    key = f"pending:{token}"
    pending = await env.kv.get(key, "json") if token else None
    if not pending:
        await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"], "text": t["expired"], "show_alert": True})
        return
    name = display_name(cq.get("from"))
    if action in ("a", "r"):
        pending = await (claim(env, key, "approved", LINK_TTL, by=name) if action == "a" else claim(env, key, "awaiting_comment", PENDING_TTL, by=name))
        if not pending:
            await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"], "text": t["already"], "show_alert": True})
            return

    def edit_result(line: str):
        return tg(env, "editMessageText", {"chat_id": pending["chatId"], "message_id": pending["resultMessageId"],
                                           "text": f"{pending['summary']}\n\n<b>{esc(line)}</b>", "parse_mode": "HTML",
                                           "disable_web_page_preview": True})

    if action == "a":
        await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"]})
        await edit_result(t["approvedBy"](name))
        # ordered products on this waybill have arrived → take them off the order
        received = await receive_order_items(env, pending.get("baseIds"))
        received_items = []
        if received:
            by_id = {p["id"]: p for p in await load_base_prices(env)}
            received_items = [{"name": (by_id.get(it.get("productId")) or {}).get("name") or f"#{_s(it.get('productId'))}", "qty": it.get("qty"),
                               "unit": it.get("unit")} for it in received]
        await upsert_log(env, log_record(token, pending, {"status": "approved", "decidedAt": now_iso(), "receivedItems": received_items}))
        bad = sum(1 for r in pending.get("rows") or [] if r.get("s") in ("high", "low"))
        await notify_ceo(env, pending, "a", [t["hasIssues"](bad) if bad else "",
                                             t["receivedFromOrder"](len(received_items)) if received_items else ""])
        return
    if action == "r":
        await env.kv.put(f"await:{_s(pending['chatId'])}:{_s(cq['from']['id'])}", token, ttl=COMMENT_TTL)
        await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"]})
        await edit_result(t["rejectedBy"](name))
        # shows up in Mistakes right away; the reason is filled in when it arrives
        await upsert_log(env, log_record(token, pending, {"status": "rejected", "decidedAt": now_iso()}))
        await send(env, pending["chatId"], esc(t["askReason"](name).replace("%N%", _s(pending.get("number")))),
                   **_reply_to(pending["resultMessageId"]), reply_markup=FORCE_REPLY)
        return
    await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"]})


# ── Storage alarms ───────────────────────────────────────────────────────────
def amount_str(n, unit) -> str:
    return f"{qty(n)}{' ' + js_str(unit) if unit else ''}"


def stock_summary(t: dict, a: dict) -> str:
    lines = [f"<b>{t['stockAlarm']}</b>", f"<b>{esc(a.get('name'))}</b>",
             f"{t['stockLeft']}: <b>{esc(amount_str(a.get('live'), a.get('unit')))}</b> · {t['stockMin']}: {esc(amount_str(a.get('min'), a.get('unit')))}",
             t["prio"][a["prio"]] if a.get("prio") and a["prio"] in t["prio"] else ""]
    return "\n".join(x for x in lines if x)


async def send_stock_alarm(env: Env, chat_id, item: dict) -> str:
    """Post one alarm to the group; returns its token, or "" if Telegram refused."""
    t = texts(env)
    token = new_token()
    a = {"id": item["id"], "name": item["name"], "unit": item["unit"], "live": item["live"], "min": item["min"], "prio": item["prio"],
         "link": (item.get("link") or {}).get("id") or None, "chatId": chat_id, "status": "open"}
    r = await send(env, chat_id, stock_summary(t, a), reply_markup={"inline_keyboard": [[
        {"text": t["stockApprove"], "callback_data": f"sa:{token}"}, {"text": t["stockReject"], "callback_data": f"sr:{token}"}]]})
    if not r.get("ok"):
        log.error("stock alarm not sent: %s", r.get("description"))
        return ""
    a["messageId"] = r["result"]["message_id"]
    await env.kv.put(f"stockalarm:{token}", a, ttl=STOCK_TTL)
    return token


async def handle_stock_callback(env: Env, cq: dict, approve: bool, token: str | None) -> None:
    from app.services import stock

    t = texts(env)
    key = f"stockalarm:{token}"
    name = display_name(cq.get("from"))
    a = await claim(env, key, "approved" if approve else "rejected", STOCK_TTL, by=name) if token else None
    if not a:
        known = await env.kv.get(key) if token else None
        await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"], "text": t["stockAlready"] if known else t["linkExpired"], "show_alert": True})
        return
    await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"]})

    def edit(line):
        return tg(env, "editMessageText", {"chat_id": a["chatId"], "message_id": a["messageId"], "parse_mode": "HTML", "disable_web_page_preview": True,
                                           "text": f"{stock_summary(t, a)}\n\n<b>{esc(line)}</b>"})

    if approve:
        await stock.set_alarm_state(env, a["id"], token, "approved")
        if not a.get("link"):
            await edit(t["stockNoLink"](name))
            return
        order = await load_order(env)
        if any(it.get("productId") == a["link"] for it in order["items"]):
            await edit(t["stockInOrder"](name))
            return
        # enough to get back to the minimum (at least 1); the amount can be changed in Orders
        need = clean_number(max(js_round((a["min"] - a["live"]) * 100) / 100, 1))
        await apply_order_ops(env, [{"op": "set", "productId": a["link"], "qty": need, "unit": a["unit"], "by": name, "source": "telegram",
                                     "comment": f"{t['stockLeft']}: {amount_str(a['live'], a['unit'])} / {t['stockMin']}: {amount_str(a['min'], a['unit'])}"}])
        await edit(t["stockOrdered"](name))
        return
    a["taskId"] = await stock.add_check_task(env, t["stockTask"](a["name"]), name)
    await env.kv.put(key, a, ttl=STOCK_TTL)
    await stock.set_alarm_state(env, a["id"], token, "rejected")
    await env.kv.put(f"await:{_s(a['chatId'])}:{_s(cq['from']['id'])}", f"s:{token}", ttl=COMMENT_TTL)
    await edit(t["stockRejectedBy"](name))
    await send(env, a["chatId"], esc(t["askStockReason"](name, a["name"])), **_reply_to(a["messageId"]), reply_markup=FORCE_REPLY)


async def consume_stock_comment(env: Env, msg: dict, token: str) -> bool:
    from app.services import stock

    t = texts(env)
    key = f"stockalarm:{token}"
    a = await env.kv.get(key, "json")
    if not a or not a.get("taskId"):
        return False
    comment = msg["text"].strip()[:500]
    a["comment"] = comment
    await env.kv.put(key, a, ttl=STOCK_TTL)
    await stock.set_task_note(env, a["taskId"], f"{comment} — {_s(a.get('by'))}")
    await tg(env, "editMessageText", {"chat_id": a["chatId"], "message_id": a["messageId"], "parse_mode": "HTML", "disable_web_page_preview": True,
                                      "text": f"{stock_summary(t, a)}\n\n<b>{esc(t['stockRejectedBy'](_s(a.get('by'))))}</b>\n{t['comment']}: {esc(comment)}"})
    await send(env, msg["chat"]["id"], t["stockReasonSaved"], **_reply_to(msg["message_id"]))
    return True


async def try_consume_comment(env: Env, msg: dict) -> bool:
    """If this person owes us a rejection reason (or a corrected list), take this message as it."""
    t = texts(env)
    await_key = f"await:{_s(msg['chat']['id'])}:{_s((msg.get('from') or {}).get('id'))}"
    token = await env.kv.get(await_key)
    if not token:
        return False
    if token.startswith("s:"):
        await env.kv.delete(await_key)
        return await consume_stock_comment(env, msg, token[2:])
    if token.startswith("m:"):
        await env.kv.delete(await_key)
        return await consume_my_edit(env, msg, token[2:])
    key = f"pending:{token}"
    pending = await env.kv.get(key, "json")
    await env.kv.delete(await_key)
    if not pending or pending.get("status") != "awaiting_comment":
        return False
    comment = msg["text"].strip()
    pending["status"] = "rejected"
    pending["comment"] = comment
    await env.kv.put(key, pending, ttl=LINK_TTL)
    await tg(env, "editMessageText", {"chat_id": pending["chatId"], "message_id": pending["resultMessageId"],
                                      "text": f"{pending['summary']}\n\n<b>{esc(t['rejectedBy'](_s(pending.get('by'))))}</b>\n{t['reason']}: {esc(comment)}",
                                      "parse_mode": "HTML", "disable_web_page_preview": True})
    updated = await patch_log(env, token, lambda r: {**r, "comment": comment})
    if not updated:
        await upsert_log(env, log_record(token, pending, {"status": "rejected", "decidedAt": now_iso()}))
    if await notify_ceo(env, pending, "d"):
        await send(env, msg["chat"]["id"], t["reasonSaved"], **_reply_to(msg["message_id"]))
    return True


# ── MyStorage: bazaar purchases and cooked semi-finished goods ───────────────
UNIT_KA = {"кг": "კგ", "kg": "კგ", "л": "ლ", "l": "ლ", "шт": "ცალი", "pcs": "ცალი"}


def unit_ka(u) -> str:
    return UNIT_KA.get(js_str(u or "").lower()) or u or ""


def dmy(d) -> str:
    return ".".join(reversed(js_str(d or "").split("-")))


def my_summary(t: dict, kind: str, lines: list) -> str:
    out = [f"<b>{t['myCookTitle'] if kind == 'cook' else t['myBuyTitle']}</b>"]
    for ln in lines:
        amount = f" {qty(ln['qty'])}{' ' + esc(ln['unit']) if ln.get('unit') else ''}" if ln.get("qty") is not None else ""
        written = f"{esc(ln['name'])}{amount}"
        if not ln.get("item"):
            out.append(f"• ❓ {written} — {t['myUnknown']}")
            continue
        u = unit_ka(ln.get("itemUnit"))
        if ln.get("qty") is None:
            out.append(f"• ⚠️ <b>{esc(ln.get('itemName'))}</b> — {t['myNoQty']}")
            continue
        if ln.get("itemQty") is None:
            out.append(f"• ⚠️ <b>{esc(ln.get('itemName'))}</b>: {written} — {esc(t['myNoUnit'](u))}")
            continue
        s = f"• <b>{esc(ln.get('itemName'))}</b> — {qty(ln['itemQty'])} {esc(u)}"
        if kind == "buy":
            if ln.get("total"):
                s += f" · {qty(ln['total'])} ₾"
                if ln.get("unitPrice"):
                    s += f" ({to_fixed(ln['unitPrice'], 2)} ₾/{esc(u)}"
                    if ln.get("prevPrice"):
                        pct = clean_number(js_round((ln["unitPrice"] / ln["prevPrice"] - 1) * 1000) / 10)
                        s += f" · {'▲ +' if pct > 0 else '▼ '}{js_str(pct)}% {t['myVsPrev']}" if pct else f" · = {t['myVsPrev']}"
                    s += ")"
            else:
                s += f" · {t['myNoPrice']}"
        elif ln.get("exp"):
            s += f" · {t['myExp']} {dmy(ln['exp'])}"
        out.append(s)
    return "\n".join(out)


async def handle_my_message(env: Env, msg: dict, text: str, kind_hint: str | None = None) -> None:
    """A „მივიღეთ:“ / „მოვამზადეთ:“ message (or its correction): reply with what was understood + ✅ / ✏️."""
    from app.services import stock

    t = texts(env)
    reply = _reply_to(msg["message_id"])
    parsed = mystorage.parse_my_message(text, kind_hint)
    if not parsed or not parsed["lines"]:
        await send(env, msg["chat"]["id"], esc(t["myEmpty"]), **reply)
        return
    ctx = await stock.my_ctx(env)
    lines = await mystorage.resolve_message(env, parsed["kind"], parsed["lines"], ctx["items"])
    summary = my_summary(t, parsed["kind"], lines)
    token = new_token()
    sent = await send(env, msg["chat"]["id"], f"{summary}\n\n{t['myAsk']}", **reply, reply_markup={"inline_keyboard": [[
        {"text": t["myApprove"], "callback_data": f"myA:{token}"}, {"text": t["myEdit"], "callback_data": f"myE:{token}"}]]})
    if not sent.get("ok"):
        return
    await env.kv.put(f"mytg:{token}", {"status": "open", "kind": parsed["kind"], "lines": lines, "summary": summary, "chatId": msg["chat"]["id"],
                                       "resultMessageId": sent["result"]["message_id"], "by": display_name(msg.get("from")), "createdAt": now_iso()},
                     ttl=MY_TTL)


async def handle_my_callback(env: Env, cq: dict, approve: bool, token: str | None) -> None:
    t = texts(env)
    key = f"mytg:{token}"
    name = display_name(cq.get("from"))
    p = await (claim(env, key, "approved", MY_TTL, approvedBy=name) if approve else claim(env, key, "editing", MY_TTL)) if token else None
    if not p:
        known = await env.kv.get(key) if token else None
        await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"], "text": t["myAlready"] if known else t["expired"], "show_alert": True})
        return
    await tg(env, "answerCallbackQuery", {"callback_query_id": cq["id"]})
    if approve:
        await mystorage.add_tg_entries(env, p["kind"], p["lines"], name)
        await tg(env, "editMessageText", {"chat_id": p["chatId"], "message_id": p["resultMessageId"], "parse_mode": "HTML", "disable_web_page_preview": True,
                                          "text": f"{p['summary']}\n\n<b>{esc(t['myApprovedBy'](name))}</b>"})
        return
    # ✏️: the next message from this person is the corrected list
    await env.kv.put(f"await:{_s(p['chatId'])}:{_s(cq['from']['id'])}", f"m:{token}", ttl=COMMENT_TTL)
    await send(env, p["chatId"], esc(t["myAskEdit"](name)), **_reply_to(p["resultMessageId"]), reply_markup=FORCE_REPLY)


async def consume_my_edit(env: Env, msg: dict, token: str) -> bool:
    t = texts(env)
    key = f"mytg:{token}"
    p = await env.kv.get(key, "json")
    if not p or p.get("status") != "editing":
        return False
    p["status"] = "replaced"
    await env.kv.put(key, p, ttl=MY_TTL)
    await tg(env, "editMessageText", {"chat_id": p["chatId"], "message_id": p["resultMessageId"], "parse_mode": "HTML", "disable_web_page_preview": True,
                                      "text": f"<s>{p['summary']}</s>\n\n{t['myReplaced']}"})
    await handle_my_message(env, msg, msg["text"], p["kind"])
    return True


# ── Shopping lists ───────────────────────────────────────────────────────────
async def handle_order_message(env: Env, msg: dict, lines: list) -> None:
    t = texts(env)
    products = await load_base_prices(env)
    found, missing = [], []
    for line in lines:
        p = match_product(products, line["name"])
        if p:
            found.append((p, line))
        else:
            missing.append(line)
    if not found:
        return  # ordinary chat, not a shopping list
    by = display_name(msg.get("from"))
    await apply_order_ops(env, [{"op": "set", "productId": p["id"], "qty": line["qty"], "unit": line["unit"], "by": by, "source": "telegram"}
                                for p, line in found], products)

    def fmt(name, ln):
        return f"• {esc(name)} — {qty(ln['qty'])}{' ' + esc(ln['unit']) if ln.get('unit') else ''}"

    text = t["orderAdded"] + "\n" + "\n".join(fmt(p["name"], line) for p, line in found)
    if missing:
        text += f"\n\n{t['orderNotFound']}\n" + "\n".join(fmt(ln["name"], ln) for ln in missing) + f"\n{t['orderNotFoundHint']}"
    await send(env, msg["chat"]["id"], text, **_reply_to(msg["message_id"]))


# ── Commands ─────────────────────────────────────────────────────────────────
async def handle_private_command(env: Env, msg: dict, command: str) -> bool:
    t = texts(env)
    chat_id = js_str(msg["chat"]["id"])
    current = await ceo_chat_id(env)
    if command == "/start":
        if not current:  # bug 5: nobody becomes the CEO here; the owner copies this Chat ID into the settings
            await send(env, chat_id, t["ceoNotSet"](esc(chat_id)))
        else:
            await send(env, chat_id, t["ceoRegistered"] if js_str(current) == chat_id else t["ceoTaken"])
        return True
    if command == "/password":
        password = re.sub(r"^/password(@\S+)?", "", js_str(msg.get("text") or ""), flags=re.I).strip()
        if password:  # never leave a password visible in the chat, whatever happens next
            await tg(env, "deleteMessage", {"chat_id": chat_id, "message_id": msg["message_id"]})
        if js_str(current) != chat_id:
            await send(env, chat_id, t["pwNotCeo"])
            return True
        try:
            await set_password(env, password)
        except AuthError:  # too short or too long
            await send(env, chat_id, t["pwUsage"])
            return True
        await send(env, chat_id, t["pwSet"])
        return True
    return False


WAYBILL_NUMBER = re.compile(r"(?:ელ|el)?[\s\-–.№#]*[0-9]{8,12}(?:/[0-9]+)?", re.I)


async def handle_message(env: Env, msg: dict) -> None:
    t = texts(env)
    is_private = (msg.get("chat") or {}).get("type") == "private"
    text = (msg.get("text") or "").strip()
    command = re.split(r"[\s@]", text)[0].lower() if text.startswith("/") else ""
    if is_private and command and await handle_private_command(env, msg, command):
        return
    if command == "/chatid":  # open to everyone: the owner needs it to fill in GROUP_CHAT_ID and TELEGRAM_STAFF_IDS
        await send(env, msg["chat"]["id"], f"Chat ID: <code>{_s(msg['chat']['id'])}</code>")
        return
    if not may_use(env, msg.get("chat")):
        if is_private:  # a stranger, or a new employee who can send this number to the owner; other groups get no answer
            await send(env, msg["chat"]["id"], t["noAccess"](esc(msg["chat"]["id"])))
        return
    if command == "/help" or (command == "/start" and not is_private):
        await send(env, msg["chat"]["id"], esc(t["help"]))
        return
    if command == "/password" and not is_private:  # someone typed a password in the group: remove it straight away
        await tg(env, "deleteMessage", {"chat_id": msg["chat"]["id"], "message_id": msg["message_id"]})
        await send(env, msg["chat"]["id"], t["pwNotCeo"])
        return
    # a photo, or an image sent as a file
    photo = msg["photo"][-1] if msg.get("photo") else None
    doc = msg.get("document")
    image_doc = doc if doc and re.match(r"image/", doc.get("mime_type") or "") else None
    if photo or image_doc:
        reply = _reply_to(msg["message_id"])
        number = normalize_waybill_number(msg.get("caption"))  # a number typed as the caption wins
        if not number:
            try:
                b64 = await download_file(env, (photo or image_doc)["file_id"])
                number = await read_waybill_number(env, b64, (image_doc or {}).get("mime_type") or "image/jpeg")
            except Exception as e:  # noqa: BLE001
                await send(env, msg["chat"]["id"], t["failed"](esc(str(e))), **reply)
                return
        if not number:
            await send(env, msg["chat"]["id"], t["noNumber"], **reply)
            return
        await process_waybill(env, msg, number, True)
        return
    if not text or command:
        return
    if await try_consume_comment(env, msg):  # a pending rejection reason takes priority over everything else
        return
    if WAYBILL_NUMBER.fullmatch(text):  # a message that is just a waybill number, e.g. "ელ-0988938607"
        await process_waybill(env, msg, normalize_waybill_number(text))
        return
    if mystorage.my_kind(text):  # MyStorage (before shopping lists, which look alike)
        await handle_my_message(env, msg, text)
        return
    lines = parse_order_message(text)  # a shopping list: one product per line with an amount
    if lines:
        await handle_order_message(env, msg, lines)


async def handle_update(env: Env, update: dict, origin: str) -> None:
    global _origin
    if origin:
        _origin = origin
    if update.get("callback_query"):
        await handle_callback(env, update["callback_query"])
    elif update.get("message"):
        await handle_message(env, update["message"])
