"""Data shared by the website and the Telegram bot (port of store.js).

Keys:
  base_prices   all products (distributor + bazaar), the list the bot checks waybills against
  settings      app settings (accountant's WhatsApp number)
  order         the current shopping list (ticked products)
  waybill_log   approved / rejected waybills and received orders (History + Mistakes tabs)

Every change goes through kv.update(), so the website and the bot can't overwrite each other.
"""

import re

from app.core.env import Env
from app.core.js import clip, now_iso, num, random_id, to_fixed, to_num, truthy
from app.core.kv import SKIP, version_of

PRICES_KEY = "base_prices"
SETTINGS_KEY = "settings"
ORDER_KEY = "order"
LOG_KEY = "waybill_log"
LOG_LIMIT = 600
NET_UNITS = ["კგ", "ლ", "ც"]


# ── Products ─────────────────────────────────────────────────────────────────
async def load_base_prices(env: Env) -> list:
    lst = await env.kv.get(PRICES_KEY, "json")
    return lst if isinstance(lst, list) else []


async def load_products(env: Env) -> tuple[list, int]:
    """The list and its version, which the page sends back when it saves."""
    lst, meta = await env.kv.get_with_meta(PRICES_KEY, "json")
    return (lst if isinstance(lst, list) else []), version_of(meta)


def clean_product(p: dict, i: int = 0) -> dict:
    unit = p.get("unit")
    return {
        "id": num(p.get("id"), i + 1),
        "type": "bazaar" if p.get("type") == "bazaar" else "distributor",
        "category": clip(p.get("category"), 60),
        "name": clip(p.get("name")),
        "nameRs": clip(p.get("nameRs")),
        "code": clip(p.get("code"), 60),
        "supplier": clip(p.get("supplier"), 120),
        "contactName": clip(p.get("contactName"), 80),
        "phone": clip(p.get("phone"), 40),
        "unit": "" if unit == "unit" else clip(unit, 40),  # size / pack, e.g. "1 კგ" ("unit" was the old default)
        "netSize": max(0, num(p.get("netSize"))),
        "netUnit": p.get("netUnit") if p.get("netUnit") in NET_UNITS else NET_UNITS[0],
        "basePrice": max(0, num(p.get("basePrice"))),
        "altSupplier": clip(p.get("altSupplier"), 120),
        "comment": clip(p.get("comment"), 300),
        "isAlt": truthy(p.get("isAlt")),
    }


async def save_base_prices(env: Env, items: list) -> list:
    return (await save_products(env, items))[0]


async def save_products(env: Env, items: list, version=None, page=None, by: str = "") -> tuple[list, int]:
    """Saves the whole list. Raises Conflict when somebody else saved it after this page had loaded it."""
    clean = [
        clean_product(p, i)
        for i, p in enumerate(x for x in items if isinstance(x, dict) and isinstance(x.get("name"), str) and x["name"].strip())
    ]
    # ids must be unique: repair duplicates instead of losing products
    seen: set = set()
    nxt = max([p["id"] for p in clean], default=0) + 1
    for p in clean:
        if p["id"] in seen:
            p["id"] = nxt
            nxt += 1
        seen.add(p["id"])
    return await env.kv.save_from_page(PRICES_KEY, lambda _: clean, version, page, by)


# ── Settings ─────────────────────────────────────────────────────────────────
async def load_settings(env: Env) -> dict:
    saved = await env.kv.get(SETTINGS_KEY, "json")
    return {"accountantPhone": "", **(saved if isinstance(saved, dict) else {})}


def public_settings(s: dict) -> dict:
    return {"accountantPhone": s.get("accountantPhone") or ""}


async def save_settings(env: Env, settings) -> dict:
    def change(saved):
        current = {"accountantPhone": "", **(saved if isinstance(saved, dict) else {})}
        given = settings.get("accountantPhone") if isinstance(settings, dict) else None
        return {**current, "accountantPhone": clip(current["accountantPhone"] if given is None else given, 40)}

    return await env.kv.update(SETTINGS_KEY, change)


# ── Current order (shopping list) ────────────────────────────────────────────
# { items: [{ productId, qty, unit, comment, status: "new"|"sent", sentAt, by, source, addedAt }], updatedAt }
def _order_of(o) -> dict:
    o = o if isinstance(o, dict) else {}
    return {"items": o["items"] if isinstance(o.get("items"), list) else [], "updatedAt": o.get("updatedAt") or None}


async def load_order(env: Env) -> dict:
    return _order_of(await env.kv.get(ORDER_KEY, "json"))


def _qty(v) -> float | int:
    n = to_num(str(v).replace(",", ".", 1) if isinstance(v, str) else v)
    return max(0, n or 0)


async def apply_order_ops(env: Env, ops: list, products: list | None = None) -> dict:
    """Apply changes to the latest saved order (the website and the bot never overwrite each other).

      { op: "set", productId, qty?, unit?, comment?, by?, source? }  add or update a line
      { op: "remove", productId } · { op: "clear" }
      { op: "sent", productIds }        WhatsApp sent to the supplier
      { op: "received", productIds }    goods arrived → History
    """
    received: list = []

    def change(saved):
        order = _order_of(saved)
        items = order["items"]
        for op in ops or []:
            if not isinstance(op, dict):
                continue
            pid = to_num(op.get("productId"))
            idx = next((i for i, it in enumerate(items) if it.get("productId") == pid), -1)
            kind = op.get("op")
            if kind == "set" and pid:
                prev = items[idx] if idx >= 0 else None
                line = {
                    "productId": pid,
                    "qty": _qty(op["qty"]) if "qty" in op else (prev.get("qty", 1) if prev else 1),
                    "unit": clip(op["unit"], 20) if "unit" in op else ((prev.get("unit") if prev else None) or ""),
                    "comment": clip(op["comment"], 200) if "comment" in op else ((prev.get("comment") if prev else None) or ""),
                    "status": (prev or {}).get("status") or "new",
                    "sentAt": (prev or {}).get("sentAt") or None,
                    "by": (prev or {}).get("by") or clip(op.get("by"), 80),
                    "source": (prev or {}).get("source") or ("telegram" if op.get("source") == "telegram" else "app"),
                    "addedAt": (prev or {}).get("addedAt") or now_iso(),
                }
                # changing a line that was already sent makes it "new" again (needs resending)
                if prev and prev.get("status") == "sent" and (line["qty"] != prev.get("qty") or line["unit"] != prev.get("unit")):
                    line["status"] = "new"
                    line["sentAt"] = None
                if idx >= 0:
                    items[idx] = line
                else:
                    items.append(line)
            elif kind == "remove" and idx >= 0:
                items.pop(idx)
            elif kind == "clear":
                items.clear()
            elif kind == "sent":
                ids = {to_num(x) for x in op.get("productIds") or []}
                at = now_iso()
                for it in items:
                    if it.get("productId") in ids:
                        it["status"] = "sent"
                        it["sentAt"] = at
            elif kind == "received":
                ids = {to_num(x) for x in op.get("productIds") or []}
                received.extend(it for it in items if it.get("productId") in ids)
                items[:] = [it for it in items if it.get("productId") not in ids]
        order["updatedAt"] = now_iso()
        return order

    order = await env.kv.update(ORDER_KEY, change)

    # Goods received by hand (e.g. from the bazaar, which has no rs.ge waybill) go to History.
    if received:
        lst = products if products is not None else await load_base_prices(env)
        by_id = {p.get("id"): p for p in lst}
        groups: dict[str, list] = {}
        for it in received:
            p = by_id.get(it.get("productId"))
            supplier = (p or {}).get("supplier") or "—"
            groups.setdefault(supplier, []).append({
                "name": (p or {}).get("name") or f"#{it.get('productId')}",
                "qty": it.get("qty"),
                "unit": it.get("unit"),
                "comment": it.get("comment"),
                "price": (p or {}).get("basePrice") or 0,
            })
        for supplier, items in groups.items():
            await upsert_log(env, {
                "token": "o" + random_id(),
                "kind": "order",
                "status": "received",
                "supplier": supplier,
                "items": items,
                "total": to_fixed(sum((x["price"] or 0) * (num(x["qty"])) for x in items), 2),
                "createdAt": now_iso(),
                "decidedAt": now_iso(),
            })
    return order


async def receive_order_items(env: Env, product_ids: list) -> list:
    """When a waybill is approved, the ordered products it contains count as received."""
    ids = {to_num(x) for x in product_ids or []}
    if not ids:
        return []
    done: list = []

    def change(saved):
        order = _order_of(saved)
        done.extend(it for it in order["items"] if it.get("productId") in ids)
        if not done:
            return SKIP
        order["items"] = [it for it in order["items"] if it.get("productId") not in ids]
        order["updatedAt"] = now_iso()
        return order

    await env.kv.update(ORDER_KEY, change)
    return done


# ── Waybill log (History + Mistakes) ─────────────────────────────────────────
async def load_log(env: Env) -> list:
    lst = await env.kv.get(LOG_KEY, "json")
    return lst if isinstance(lst, list) else []


async def get_log_record(env: Env, token: str) -> dict | None:
    return next((r for r in await load_log(env) if r.get("token") == token), None)


async def upsert_log(env: Env, record: dict) -> dict:
    """Insert or replace a record (newest first)."""
    out: dict = {}

    def change(saved):
        lst = saved if isinstance(saved, list) else []
        idx = next((i for i, r in enumerate(lst) if r.get("token") == record.get("token")), -1)
        if idx >= 0:
            lst[idx] = {**lst[idx], **record}
            out["r"] = lst[idx]
        else:
            lst.insert(0, record)
            out["r"] = record
        return lst[:LOG_LIMIT]

    await env.kv.update(LOG_KEY, change)
    return out["r"]


async def patch_log(env: Env, token: str, fn) -> dict | None:
    """Change one record; fn gets a copy and returns the changed record (or None to leave it)."""
    out: dict = {"r": None}

    def change(saved):
        lst = saved if isinstance(saved, list) else []
        idx = next((i for i, r in enumerate(lst) if r.get("token") == token), -1)
        if idx < 0:
            return SKIP
        updated = fn(dict(lst[idx]))
        if not updated:
            out["r"] = lst[idx]
            return SKIP
        lst[idx] = updated
        out["r"] = updated
        return lst

    await env.kv.update(LOG_KEY, change)
    return out["r"]


# ── Helpers ──────────────────────────────────────────────────────────────────
def to_whatsapp_number(phone) -> str:
    """"5XX 12 34 56", "+995 5XX…", "00995…" → "9955XX123456" (the format wa.me wants)"""
    d = re.sub(r"\D", "", "" if phone is None else str(phone))
    if d.startswith("00"):
        d = d[2:]
    if len(d) == 9:
        d = "995" + d  # Georgian mobile without the country code
    if len(d) == 10 and d.startswith("0"):
        d = "995" + d[1:]
    return d if 10 <= len(d) <= 15 else ""
