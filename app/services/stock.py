"""The Storage tab in PriceCheck: Syrve's stores and MyStorage (our own count, mystorage.py). Port of stock.js.

Syrve is only READ. Each item shows Syrve's amount and MyStorage's; typing a new MyStorage amount stores a hand edit.
Each product can have a minimum; when its amount falls to it, the bot posts an alarm in the employees' group with
Approve / Disapprove. The alarm fires once and re-arms when the amount is above the minimum again.
A past day is read-only: Syrve's stock at the end of that day.

Storage keys: stock:cfg { store, items: { <syrveProductId>: { min, prio, link, prods } } } · stock:alarms ·
dash:cache:stock2 (today, 1 minute) · dash:cache:stock2:<day> (a past day, 10 minutes)
"""

import asyncio
import json
import re
import secrets
from datetime import date, timedelta

from app.core.clock import shifted_now
from app.core.env import Env
from app.core.js import js_str, ms, now_iso, rnd, to_num
from app.integrations.syrve import with_syrve, xml_records
from app.services import mystorage
from app.services.orders import match_product, norm_name
from app.services.semi import load_semi_base
from app.services.store import load_base_prices
from app.services.syrve_reports import ddmmyyyy, err_text, local_date

CFG_KEY = "stock:cfg"
ALARMS_KEY = "stock:alarms"
CACHE_KEY = "dash:cache:stock2"
CACHE_TTL = 60  # seconds, today
PAST_CACHE_TTL = 600  # seconds, a past day
INVENTORY_DAYS = 62  # how far back to look for reconciliations
MAX_ALARMS_PER_RUN = 10
PRIORITIES = ["red", "yellow", "cyan"]
STOCK_TYPES = {"GOODS", "PREPARED"}  # Syrve product types kept in stores
TASKS_KEY = "dash:data:tasks"


class StockError(Exception):
    """no_start / bad_number / not_found: answered 400 by the router."""


def _num(v) -> float:
    return to_num(js_str("" if v is None else v).replace(",", ".", 1)) or 0


def r3(n):
    return rnd(n, 3)


def add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def stock_day(env: Env, day) -> str:
    """The day the Storage tab shows: "YYYY-MM-DD" before today, anything else (missing, future) = today."""
    today = local_date(env)
    day = js_str(day or "")
    return day if mystorage.is_day(day) and day < today else today


def _stamp(s) -> str:
    """Syrve dates come as "2026-10-01T23:00:00(+04:00)" or "01.10.2026 23:00" → "YYYY-MM-DDTHH:MM"."""
    s = js_str(s or "").strip()
    m = re.match(r"(\d{2})\.(\d{2})\.(\d{4})(?:\s+(\d{2}):(\d{2}))?", s)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}T{m.group(4) or '00'}:{m.group(5) or '00'}"
    return s[:16]


# ── settings ─────────────────────────────────────────────────────────────────
def _cfg(c) -> dict:
    c = c if isinstance(c, dict) else {}
    return {"store": c.get("store") or "", "items": c.get("items") or {}}


async def load_cfg(env: Env) -> dict:
    return _cfg(await env.kv.get(CFG_KEY, "json"))


async def load_alarms(env: Env) -> dict:
    return (await env.kv.get(ALARMS_KEY, "json")) or {}


# ── Syrve ────────────────────────────────────────────────────────────────────
async def _fetch_syrve(env: Env, day: str) -> dict:
    """Syrve's stock at the end of `day` (today = everything booked so far)."""
    live = day == local_date(env)
    as_of = shifted_now(env).strftime("%Y-%m-%dT%H:%M:%S") if live else day + "T23:59:59"
    frm = add_days(day, -INVENTORY_DAYS)
    # the end of `day` is asked as the start of the next day: the same numbers as Syrve Office's "Stock balance as of <day>"
    timestamp = add_days(day, 1) + "T00:00:00"

    async def work(get, post):
        bal: dict = {}  # productId → { storeId: amount }
        for b in json.loads(await get("/v2/reports/balance/stores", {"timestamp": timestamp})):
            p = js_str(b.get("product") or "").lower()
            if not p:
                continue
            s = js_str(b.get("store") or "").lower()
            x = bal.setdefault(p, {})
            x[s] = r3((x.get(s) or 0) + _num(b.get("amount")))
        units, groups = {}, {}
        try:
            for u in json.loads(await get("/v2/entities/list", {"rootType": "MeasureUnit"})):
                units[js_str(u.get("id")).lower()] = u.get("name") or u.get("code") or ""
        except Exception:  # noqa: BLE001
            pass
        try:
            for g in json.loads(await get("/v2/entities/products/group/list")):
                groups[js_str(g.get("id")).lower()] = g.get("name") or ""
        except Exception:  # noqa: BLE001
            pass
        products = []
        for p in json.loads(await get("/v2/entities/products/list", {"includeDeleted": "false"})):
            pid = js_str(p.get("id") or "").lower()
            if not pid or p.get("deleted") is True:
                continue
            if p.get("type") not in STOCK_TYPES and pid not in bal:
                continue
            products.append([pid, p.get("name") or p.get("num") or pid, units.get(js_str(p.get("mainUnit") or "").lower()) or "",
                             groups.get(js_str(p.get("parent") or "").lower()) or ""])
        stores = []
        try:
            stores = [{"id": s["id"].lower(), "name": s.get("name") or s.get("code") or s["id"]}
                      for s in xml_records(await get("/corporation/stores"), "corporateItemDto") if s.get("id") and (not s.get("type") or s["type"] == "STORE")]
        except Exception:  # noqa: BLE001
            pass
        inventories, inventory_error = [], ""
        try:  # reconciliations = Syrve "inventory" documents; one row per product that differed
            xml = await get("/reports/storeOperations", {"dateFrom": ddmmyyyy(frm), "dateTo": ddmmyyyy(day), "documentTypes": "INCOMING_INVENTORY",
                                                         "productDetalization": "true", "showCostCorrections": "false"})
            docs: dict = {}
            for r in xml_records(xml, "storeReportItemDto"):
                key = r.get("documentId") or r.get("documentNum") or r.get("date")
                if not key:
                    continue
                if key not in docs:
                    docs[key] = {"num": r.get("documentNum") or "", "date": _stamp(r.get("date") or r.get("dateTime")),
                                 "store": js_str(r.get("primaryStore") or r.get("store") or "").lower(), "d": {}}
                p = js_str(r.get("product") or "").lower()
                if not p:
                    continue
                amount = _num(r.get("amount"))
                if r.get("incoming") == "false":
                    amount = -abs(amount)
                elif r.get("incoming") == "true":
                    amount = abs(amount)
                d = docs[key]["d"]
                d[p] = r3((d.get(p) or 0) + amount)
            inventories = list(docs.values())
        except Exception as e:  # noqa: BLE001
            inventory_error = err_text(e)
        return {"day": day, "asOf": as_of, "products": products, "bal": bal, "stores": stores, "inventories": inventories, "inventoryError": inventory_error}

    return await with_syrve(env, work)


async def syrve_stock(env: Env, fresh: bool = False, keep: bool = True, day: str | None = None) -> dict:
    """The cached Syrve answer for `day` (default today); keep=False reads fresh data without writing the cache (timer)."""
    day = day or local_date(env)
    live = day == local_date(env)
    key = CACHE_KEY if live else CACHE_KEY + ":" + day
    if not fresh:
        hit = await env.kv.get(key, "json")
        if isinstance(hit, dict) and hit.get("day") == day and ms() - (hit.get("_at") or 0) < (CACHE_TTL if live else PAST_CACHE_TTL) * 1000:
            return hit
    value = await _fetch_syrve(env, day)
    value["_at"] = ms()
    if keep:
        await env.kv.put(key, value, ttl=3600)
    return value


# ── the Storage list ─────────────────────────────────────────────────────────
async def build_stock(env: Env, day: str | None = None, fresh: bool = False, keep: bool = True) -> dict:
    day = stock_day(env, day)
    live = day == local_date(env)
    syrve, cfg, alarms, products = await asyncio.gather(syrve_stock(env, fresh, keep, day), load_cfg(env), load_alarms(env), load_base_prices(env))
    store = cfg["store"] if any(s["id"] == cfg["store"] for s in syrve["stores"]) else ""
    invs = sorted([d for d in syrve["inventories"] if (not store or not d["store"] or d["store"] == store) and d["date"][:10] <= day],
                  key=lambda d: d["date"], reverse=True)
    last_inv = invs[0] if invs else None
    by_id = {p["id"]: p for p in products}
    by_name: dict = {}
    for p in products:
        for n in (p.get("name"), p.get("nameRs")):
            if n and norm_name(n) not in by_name:
                by_name[norm_name(n)] = p
    my = {"info": None, "byId": {}}
    if live:  # MyStorage (today only); it counts the whole warehouse, so it is compared with all stores together
        try:
            my = await mystorage.build_my(env, [{"id": i, "name": n, "unit": u} for i, n, u, *_ in syrve["products"]], cfg, products, fresh)
        except Exception as e:  # noqa: BLE001
            my = {"info": {"error": err_text(e)}, "byId": {}}
    items = []
    for pid, name, unit, group in syrve["products"]:
        c = cfg["items"].get(pid) or {}
        bal = syrve["bal"].get(pid) or {}
        total = 0
        for v in bal.values():
            total += v
        amount = r3(_num(bal.get(store)) if store else total)
        m = my["byId"].get(pid)
        link, auto = None, False
        if c.get("link") and c["link"] != "none":
            link = by_id.get(to_num(c["link"]))
        elif not c.get("link"):
            link = by_name.get(norm_name(name)) or (match_product(products, name) if c.get("min") is not None else None)
            auto = bool(link)
        items.append({
            "id": pid, "name": name, "unit": unit, "group": group, "syrve": amount, "syrveAll": r3(total),
            "my": m["my"] if m else None, "myRaw": r3(m["raw"]) if m else None,
            "myParts": {"base": m["base"], "in": m["in"], "buy": m["buy"], "cook": m["cook"], "sale": m["sale"], "wo": m["wo"], "edit": m["edit"],
                        "warn": m["warn"], "lastIn": m["lastIn"], "semi": bool(m.get("semi")), "exp": m.get("exp")} if m and m["tracked"] else None,
            "live": m["my"] if m and m["tracked"] else amount,  # the amount minimums and alarms use
            "min": c.get("min") if live else None, "prio": c.get("prio") or "",
            "link": {"id": link["id"], "name": link["name"], "auto": auto} if link else None, "noLink": c.get("link") == "none",
            "inv": last_inv["d"][pid] if last_inv and pid in last_inv["d"] else None,
            "alarm": ((alarms.get(pid) or {}).get("state") or "") if live else "",
        })
    return {"day": day, "live": live, "today": local_date(env), "asOf": syrve["asOf"], "store": store, "stores": syrve["stores"], "items": items,
            "inventory": {"num": last_inv["num"], "date": last_inv["date"], "count": len(last_inv["d"])} if last_inv else None,
            "inventoryError": syrve["inventoryError"], "my": my["info"],
            "products": [{"id": p["id"], "name": p["name"], "supplier": p.get("supplier"), "code": p.get("code")} for p in products]}


async def update_stock(env: Env, body: dict) -> None:
    """body: { id, min?, prio?, link?, prods?, my? } or { store }"""
    pid = js_str(body.get("id") or "").lower()

    def change(raw):
        cfg = _cfg(raw)
        if "store" in body:
            cfg["store"] = js_str(body.get("store") or "").lower()
        if pid:
            c = dict(cfg["items"].get(pid) or {})
            if "min" in body:
                v = None if body["min"] is None or body["min"] == "" else _num(body["min"])  # like the old code, text that isn't a number counts as 0
                if v is not None and v not in (float("inf"), float("-inf")) and v >= 0 and js_str(body["min"]).strip() != "":
                    c["min"] = r3(v)
                else:
                    c.pop("min", None)
            if "prio" in body:
                if body["prio"] in PRIORITIES:
                    c["prio"] = body["prio"]
                else:
                    c.pop("prio", None)
            if "link" in body:
                n = to_num(body["link"]) if not isinstance(body["link"], (dict, list)) else None
                if body["link"] == "none":
                    c["link"] = "none"
                elif n is not None and n > 0:
                    c["link"] = n
                else:
                    c.pop("link", None)
            if isinstance(body.get("prods"), list):  # the products whose approved waybills count in MyStorage
                ids = [to_num(x) for x in body["prods"]]
                c["prods"] = list(dict.fromkeys(int(x) for x in ids if isinstance(x, int) and not isinstance(x, bool) and x > 0))[:20]
            c.pop("corr", None)  # old hand corrections on top of Syrve (before MyStorage) are dropped
            c.pop("corrAt", None)
            if c:
                cfg["items"][pid] = c
            else:
                cfg["items"].pop(pid, None)
        return cfg

    await env.kv.update(CFG_KEY, change)
    # a hand edit of MyStorage: typed − what MyStorage shows now
    if pid and "my" in body and js_str("" if body["my"] is None else body["my"]).strip() != "":
        v = to_num(js_str(body["my"]).replace(",", ".", 1))
        if v is None or v in (float("inf"), float("-inf")):
            raise StockError("bad_number")
        data = await build_stock(env)
        it = next((x for x in data["items"] if x["id"] == pid), None)
        if not it:
            raise StockError("not_found")
        if it["myRaw"] is None:
            raise StockError("no_start")
        if my_incomplete(data):
            raise StockError("syrve_missing")
        delta = r3(v - it["myRaw"])
        if delta:
            await mystorage.add_edit(env, pid, delta, it["my"], v)


# ── MyStorage: what mystorage.py needs ───────────────────────────────────────
async def my_ctx(env: Env) -> dict:
    async def semi_or_none():
        try:
            return await load_semi_base(env)
        except Exception:  # noqa: BLE001
            return None

    syrve, cfg, products, semi_base = await asyncio.gather(syrve_stock(env), load_cfg(env), load_base_prices(env), semi_or_none())

    def typ(pid):
        return (((semi_base or {}).get("products") or {}).get(pid) or [None, None, ""])[2] or ""

    return {"items": [{"id": i, "name": n, "unit": u, "group": g, "semi": typ(i) == "PREPARED"} for i, n, u, g in syrve["products"]],
            "cfg": cfg, "products": products}


def syrve_at(env: Env):
    """Syrve's stock at boundary B (B 00:00 = the end of the day before; today or later = now), all stores."""
    async def at(b):
        return await syrve_stock(env, day=stock_day(env, mystorage.add_days(b, -1)))
    return at


def my_incomplete(data: dict) -> bool:
    """Syrve's sales or write-offs didn't come: MyStorage shows too much, so nothing may be corrected from it (task 0.7)."""
    return bool((data.get("my") or {}).get("error"))


async def current_my(env: Env, pid: str):
    data = await build_stock(env)
    if my_incomplete(data):
        raise mystorage.MyError("syrve_missing")
    it = next((x for x in data["items"] if x["id"] == pid), None)
    return it["my"] if it else None


# ── alarms ───────────────────────────────────────────────────────────────────
async def group_chat_id(env: Env):
    """Only from the settings: a group the bot is added to must not take over the alarms."""
    return env.settings.GROUP_CHAT_ID.strip() or None


async def check_stock_alarms(env: Env, data: dict) -> str:
    """Post an alarm for every product at or below its minimum; re-arm the ones that recovered.
    Returns "no_group" when there is no Telegram group to post to yet."""
    from app.services.telegram import send_stock_alarm

    alarms = await load_alarms(env)
    chat_id = await group_chat_id(env)
    changed, sent, problem = False, 0, ""
    for it in data["items"]:
        low = it["min"] is not None and it["live"] <= it["min"]
        if not low:
            if it["id"] in alarms:
                del alarms[it["id"]]
                changed = True
                it["alarm"] = ""
            continue
        if it["id"] in alarms:
            continue
        if not chat_id or not env.settings.TELEGRAM_BOT_TOKEN:
            problem = "no_group"
            continue
        if sent >= MAX_ALARMS_PER_RUN:
            break  # the rest go out on the next check
        token = await send_stock_alarm(env, chat_id, it)
        sent += 1
        if token:
            alarms[it["id"]] = {"token": token, "state": "open", "at": now_iso()}
            it["alarm"] = "open"
            changed = True
    if changed:
        await env.kv.put(ALARMS_KEY, alarms)
    return problem


async def set_alarm_state(env: Env, product_id: str, token: str, state: str) -> None:
    """Called by the bot when someone taps Approve / Disapprove."""
    def change(alarms):
        a = (alarms or {}).get(product_id) if isinstance(alarms, dict) else None
        if not a or a.get("token") != token:
            return None
        a["state"] = state
        return alarms

    await env.kv.update(ALARMS_KEY, change)


async def add_check_task(env: Env, title: str, by: str) -> str:
    """A disapproved alarm becomes a Dashboard task labelled "needs to check"."""
    return await add_task(env, title, by, label="check")


async def add_task(env: Env, title: str, by: str, assignee: str = "", due: str = "", label: str = "") -> str:
    """One more overall task. `botAt` keeps it when a page with an older list saves (keep_bot_tasks)."""
    tid = "st" + secrets.token_hex(4)
    task = {"id": tid, "title": title, "assignee": assignee, "due": due, "done": False, "createdAt": local_date(env), "label": label, "by": by, "note": "",
            "botAt": now_iso()}

    def change(d):
        d = d if isinstance(d, dict) else {}
        tasks = {"daily": d.get("daily") or [], "overall": d.get("overall") or []}
        tasks["overall"].append(task)
        return tasks

    await env.kv.update(TASKS_KEY, change)
    return tid


async def set_task_note(env: Env, tid: str, note: str) -> bool:
    found = {"ok": False}

    def change(d):
        x = next((v for v in ((d or {}).get("overall") or []) if v.get("id") == tid), None) if isinstance(d, dict) else None
        if not x:
            return None
        x["note"] = note
        x["botAt"] = now_iso()
        found["ok"] = True
        return d

    await env.kv.update(TASKS_KEY, change)
    return found["ok"]


async def scheduled_stock_check(env: Env) -> None:
    """Timer (every 15 minutes): keep the approved waybills, then fresh Syrve numbers for the alarms."""
    await mystorage.sync_approved(env)
    cfg = await load_cfg(env)
    if not any("min" in c for c in cfg["items"].values()):
        return  # no minimums set yet
    data = await build_stock(env, fresh=True, keep=False)
    await check_stock_alarms(env, data)
