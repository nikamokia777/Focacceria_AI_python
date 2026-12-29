"""The CEO's morning message in Telegram, 09:00 Tbilisi time (app/jobs/scheduler.py, so only while RUN_JOBS=true).

Plain Python rules, no model. It tells only what is new since the last message: goods that fell to their minimum, new unpaid waybills,
prices above the agreed ones, invoices of Wolt, Glovo and Bolt that should have come, jobs that failed. Nothing new = no message.
It reads through the same services as the pages and changes nothing but its own memory (KEY), which is written only after Telegram took the message.

Task 0.10, watch(): after every timer run, one message when something stops working and one when it works again (so within 15 minutes),
nothing while it stays the same. Its memory (DOWN) is also written only after Telegram took the message, so a refused one is tried again.
"""

import asyncio
import logging

from app.ai.tools import NotFound, money
from app.ai.tools import delivery
from app.ai.tools import finance as money_tools
from app.ai.tools import purchasing as buying
from app.core.clock import shifted_now, today
from app.core.env import Env
from app.core.js import now_iso, rnd
from app.services import apps, bank, docs, stock, waybills
from app.services.telegram import BOT_REFUSED, ceo_chat_id, esc, send

log = logging.getLogger("focacceria.jobs")
KEY = "dash:alerts:morning"
JOBS = "dash:jobs:failed"
DOWN = "dash:alerts:down"  # what does not work now: {key: {"since": "dd.mm HH:MM", "label": ...}}
MOST = 8  # lines in one part
RECENT = 14  # days: an older waybill is no news

T = {
    "ka": {"title": "დილის შეტყობინება", "low": "მარაგი იწურება", "debts": "ახალი ვალები", "prices": "ფასი შეთანხმებულზე მაღალია", "invoices": "აპების ინვოისები აკლია", "jobs": "ვერ შესრულდა",
           "min": "მინიმუმი", "waybills": "ზედნადები", "owed": "სულ ვალი", "more": "და კიდევ {}", "came": "მოვიდა, მაგრამ ვერ წავიკითხე", "sales": "გაყიდვები", "times": "ბოლო 24 საათში {}-ჯერ",
           "part": "ვერ შემოწმდა: {}", "bank": "ბანკის წაკითხვა ({})", "rsge": "rs.ge-ს წაკითხვა", "gmail": "Gmail-ის კავშირი გაწყდა: დაუკავშირეთ თავიდან, „დოკუმენტები“",
           "stopped": "შეფერხება", "back": "აღდგა", "since": "შეფერხებული იყო {}-დან", "gmail_short": "Gmail-ის კავშირი",
           "bot": "ბოტის შეტყობინება ჯგუფმა არ მიიღო (ბოტი ჯგუფიდან ამოღებულია ან მას უფლება აღარ აქვს)", "bot_short": "ბოტის შეტყობინებები ჯგუფში"},
    "en": {"title": "Morning message", "low": "Stock is running out", "debts": "New debts", "prices": "Price above the agreed one", "invoices": "Invoices of the apps are missing", "jobs": "Failed",
           "min": "minimum", "waybills": "waybills", "owed": "owed in total", "more": "and {} more", "came": "came, but could not be read", "sales": "sales", "times": "{} times in the last 24 hours",
           "part": "could not be checked: {}", "bank": "reading the bank ({})", "rsge": "reading rs.ge", "gmail": "Gmail is disconnected: connect it again in „Documents“",
           "stopped": "Stopped working", "back": "Works again", "since": "down since {}", "gmail_short": "Gmail connection",
           "bot": "The group did not take the bot's message (the bot was removed or lost its rights)", "bot_short": "The bot's messages to the group"},
}
JOB_NAMES = {"stock check": "მარაგის შემოწმება (Syrve)", "menu costs": "კერძების თვითღირებულება (Syrve)", "bank sync": "ბანკის წაკითხვა", "waybills sync": "ზედნადებების წაკითხვა", "docs sync": "დოკუმენტების წაკითხვა",
             "clean-up of expired data": "ძველი მონაცემების გასუფთავება", "morning message": "დილის შეტყობინება"}


def _d(day: str) -> str:
    return ".".join(reversed(day[5:].split("-")))


# ── the rules: (env, words, what was told before or None the first time) → (lines, what is told now) ──────────────────
async def low_stock(env: Env, t: dict, told: list | None) -> tuple[list[str], list]:
    if not env.settings.SYRVE_URL:
        return [], []
    low = [i for i in (await stock.build_stock(env))["items"] if i["min"] is not None and i["live"] <= i["min"]]
    new = [i for i in low if i["id"] not in (told or [])]
    return [f"{esc(i['name'])}: <b>{rnd(i['live'], 2):g} {esc(i['unit'])}</b> ({t['min']} {i['min']:g})" for i in new], [i["id"] for i in low]


async def new_debts(env: Env, t: dict, told: list | None) -> tuple[list[str], list]:
    d = await money_tools.load_debts(env)
    money_tools._debts_state(env, d)  # raises when the banks or the waybills are not set up
    since = apps.add_days(today(env), -1 if told is None else -RECENT)
    lines, now = [], []
    for s in d["suppliers"]:
        if s["owed"] <= 0:
            continue
        open_ = money_tools._open_waybills(s)
        now += [w["waybill"] for w in open_]
        if new := [w for w in open_ if w["date"] >= since and w["waybill"] not in (told or [])]:
            lines.append((sum(w["still_unpaid"] for w in new), f"{esc(s['name'])}: <b>+{money(sum(w['still_unpaid'] for w in new))}</b> ({len(new)} {t['waybills']}), {t['owed']} {money(s['owed'])}"))
    return [x for _, x in sorted(lines, reverse=True)], now


async def higher_prices(env: Env, t: dict, told: list | None) -> tuple[list[str], list]:
    since = apps.add_days(today(env), -1 if told is None else -RECENT)
    lines, now = [], []
    for r in await buying._checked(env):
        if buying._day(r) < apps.add_days(today(env), -RECENT):
            continue
        for x in r.get("rows") or []:
            if x.get("s") != "high" or not x.get("b"):
                continue
            key = f"{r.get('number')}:{x.get('n')}"
            now.append(key)
            if key not in (told or []) and buying._day(r) >= since:
                up = rnd((x["p"] / x["b"] - 1) * 100, 1)
                lines.append(f"{esc(x.get('n') or '?')}, {esc(r.get('seller') or '?')}: {money(x['b'])} → <b>{money(x['p'])}</b> (+{up:g}%), {_d(buying._day(r))}")
    return lines, now


async def app_invoices(env: Env, t: dict, told: list | None) -> tuple[list[str], list]:
    if not env.settings.SYRVE_URL:
        return [], []
    d, lines, now = await delivery.load(env), [], []
    for m in apps.missing_invoices(d["inv"], d["daily"], today(env)):
        if m["late"]:
            now.append(key := f"{m['src']}:{m['from']}")
            if key not in (told or []):
                lines.append(f"{delivery.APPS[m['src']]}: <b>{_d(m['from'])} – {_d(m['to'])}</b>, {t['sales']} {money(m['sales'])}")
    for x in d["failed"]:
        now.append(x["id"])
        if x["id"] not in (told or []):
            lines.append(f"{delivery.APPS[x['src']]}, {_d(x['day'] or today(env))}: {t['came']}")
    return lines, now


async def failed_jobs(env: Env, t: dict, told: list | None) -> tuple[list[str], list]:
    ka = t is T["ka"]
    lines = [f"{esc(JOB_NAMES.get(n, n) if ka else n)}: {t['times'].format(x['n'])}" for n, x in (await env.kv.get(JOBS, "json") or {}).items()]
    if any(bank.bank_configured(env).values()):
        lines += [t["bank"].format(k.split(":")[0].upper()) for k in (await bank.load_bank_state(env))["errors"]]
    if (await waybills.load_waybills(env))["error"]:
        lines.append(t["rsge"])
    if (await env.kv.get(docs.AUTH_KEY, "json") or {}).get("broken"):
        lines.append(t["gmail"])
    return list(dict.fromkeys(lines)), []


RULES = {"low": low_stock, "debts": new_debts, "prices": higher_prices, "invoices": app_invoices, "jobs": failed_jobs}


async def build(env: Env) -> tuple[str, dict]:
    """→ (the message, "" when there is nothing new; what to remember when it is sent). Sends and saves nothing."""
    t = T["en" if env.settings.BOT_LANG == "en" else "ka"]
    old = (await env.kv.get(KEY, "json") or {}).get("told") or {}
    parts, told, broken = {}, {}, []
    for k, rule in RULES.items():
        try:
            parts[k], told[k] = await rule(env, t, old.get(k))
        except NotFound:  # not set up: nothing to watch there
            parts[k] = []
        except Exception as e:  # noqa: BLE001 — one source that doesn't answer must not hide the others
            log.warning("morning message, %s: %s", k, type(e).__name__)
            parts[k], broken = [], [*broken, k]
            if k in old:
                told[k] = old[k]
    parts["jobs"] += [t["part"].format(t[k].lower()) for k in broken]
    out = []
    for k, lines in parts.items():
        if lines:
            rest = [t["more"].format(len(lines) - MOST)] if len(lines) > MOST else []
            out.append(f"<b>{t[k]}</b>\n" + "\n".join(f"• {x}" for x in [*lines[:MOST], *rest]))
    return "\n\n".join([f"<b>{t['title']}</b> · {_d(today(env))}", *out]) if out else "", told


async def morning(env: Env) -> str:
    """→ sent · nothing · already · off"""
    chat = await ceo_chat_id(env)
    if not chat or not env.settings.TELEGRAM_BOT_TOKEN:
        return "off"
    day = today(env)
    if (await env.kv.get(KEY, "json") or {}).get("day") == day:
        return "already"  # the app was restarted in the same minute
    jobs = await env.kv.get(JOBS, "json") or {}
    text, told = await build(env)
    if text and not (r := await send(env, chat, text)).get("ok"):
        raise RuntimeError(f"Telegram did not take the message: {r.get('error_code')}")
    await env.kv.put(KEY, {"day": day, "at": now_iso(), "told": told})
    if jobs:  # told; a failure that came meanwhile stays for tomorrow
        await env.kv.update(JOBS, lambda now: {n: x for n, x in (now or {}).items() if x != jobs.get(n)})
    return "sent" if text else "nothing"


async def job_failed(env: Env, name: str) -> None:
    """The timers call this. Only the job's name, the time and how often are kept, never the error's text."""
    at = now_iso()

    def change(d):
        d = {n: x for n, x in (d or {}).items() if x["at"][:10] >= apps.add_days(at[:10], -1)}
        d[name] = {"n": (d.get(name) or {}).get("n", 0) + 1, "at": at}
        return d

    await env.kv.update(JOBS, change)


# ── task 0.10: an alert when something stops, and when it works again ────────
_watch_lock = asyncio.Lock()  # the 15-minute and the hourly timer may finish at the same moment


async def _problems(env: Env, t: dict, ran: dict, old: dict) -> dict:
    """→ {key: label} of what does not work now. A job that did not run this time stays as it was."""
    ka = t is T["ka"]
    now = {k: v["label"] for k, v in old.items() if k.startswith("job:") and k[4:] not in ran}
    now |= {f"job:{n}": JOB_NAMES.get(n, n) if ka else n for n, ok in ran.items() if not ok}
    if any(bank.bank_configured(env).values()):  # a bank that answers with an error: the job itself still ends well
        for k in (await bank.load_bank_state(env))["errors"]:
            name = k.split(":")[0]  # "bog:<account>" → "bog": the account number is never shown
            now[f"bank:{name}"] = t["bank"].format(name.upper())
    if (await waybills.load_waybills(env))["error"]:
        now["rsge"] = t["rsge"]
    if (await env.kv.get(docs.AUTH_KEY, "json") or {}).get("broken"):
        now["gmail"] = t["gmail_short"]
    if await env.kv.get(BOT_REFUSED, "json"):
        now["bot"] = t["bot_short"]
    return now


async def watch(env: Env, ran: dict) -> str:
    """ran = {job name: it ended well}. → sent · nothing · off. Only names and times are told, never an error's text."""
    chat = await ceo_chat_id(env)
    if not chat or not env.settings.TELEGRAM_BOT_TOKEN:
        return "off"
    t = T["en" if env.settings.BOT_LANG == "en" else "ka"]
    async with _watch_lock:
        old = await env.kv.get(DOWN, "json") or {}
        now = await _problems(env, t, ran, old)
        stamp, state, out = shifted_now(env).strftime("%d.%m %H:%M"), dict(old), "nothing"
        if new := [k for k in now if k not in old]:
            lines = [t[k] if k in ("gmail", "bot") else now[k] for k in new]
            if (await send(env, chat, f"<b>{t['stopped']}</b> · {stamp}\n" + "\n".join(f"• {esc(x)}" for x in lines))).get("ok"):
                state |= {k: {"since": stamp, "label": now[k]} for k in new}
                out = "sent"
        if back := [k for k in old if k not in now]:
            lines = [f"{esc(old[k]['label'])}: {t['since'].format(old[k]['since'])}" for k in back]
            if (await send(env, chat, f"<b>{t['back']}</b> · {stamp}\n" + "\n".join(f"• {x}" for x in lines))).get("ok"):
                state = {k: v for k, v in state.items() if k not in back}
                out = "sent"
        if state != old:
            await env.kv.put(DOWN, state)
    return out
