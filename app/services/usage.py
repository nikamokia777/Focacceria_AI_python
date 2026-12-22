"""PriceCheck „რეპორტი“ → „საქონლის ხარჯი“: how much of each stock item was used in a period (port of usage.js).

Syrve's OLAP TRANSACTIONS report, transaction type SESSION_WRITEOFF (what sales take out of the store by recipe).
Its store side carries the products going out: Amount < 0, Sum.ResignedSum < 0. "Average per day" divides by days
with sales. One product in detail: its deliveries (processed incoming invoices) and the dishes it went into.
"""

import re
from functools import cmp_to_key

from app.core.env import Env
from app.core.js import js_str, locale_cmp, rnd, to_num
from app.integrations.syrve import with_syrve, xml_records
from app.services.menu import load_base
from app.services.syrve_reports import err_text, next_day


def _num(v) -> float:
    return to_num(js_str("" if v is None else v).replace(",", ".", 1)) or 0


def r2(x):
    return rnd(x, 2)


def r3(x):
    return rnd(x, 3)


def _filters(frm: str, to: str) -> dict:
    return {"DateTime.Typed": {"filterType": "DateRange", "periodType": "CUSTOM", "from": frm, "to": next_day(to), "includeLow": True, "includeHigh": False},
            "TransactionType": {"filterType": "IncludeValues", "values": ["SESSION_WRITEOFF"]}}


async def _stores(get) -> set:
    st = set()
    try:
        for s in xml_records(await get("/corporation/stores"), "corporateItemDto"):
            if s.get("name"):
                st.add(s["name"])
    except Exception:  # noqa: BLE001
        pass
    return st


def _store_side(stores: set):
    """The store side: a store's account, or (when the store list is unknown) the rows going out."""
    return lambda r: (r.get("Account.Name") in stores) if stores else _num(r.get("Amount")) < 0


async def _base_or_empty(env: Env) -> dict:
    try:
        return await load_base(env, False)
    except Exception:  # noqa: BLE001
        return {"products": {}}


async def fetch_usage(env: Env, frm: str, to: str) -> dict:
    filters = _filters(frm, to)

    async def work(get, post):
        async def olap(fields, aggregates):
            r = await post("/v2/reports/olap", {"reportType": "TRANSACTIONS", "buildSummary": False, "groupByRowFields": fields,
                                                "aggregateFields": aggregates, "filters": filters})
            return r.get("data") or []

        stores = await _stores(get)
        return {"stores": stores, "rows": await olap(["Account.Name", "Product.Id", "Product.Name"], ["Amount", "Sum.ResignedSum"]),
                "dayRows": await olap(["DateTime.Typed", "Account.Name"], ["Amount", "Sum.ResignedSum"])}

    got = await with_syrve(env, work)
    side = _store_side(got["stores"])
    base = await _base_or_empty(env)
    by: dict = {}
    for r in got["rows"]:
        if not side(r):
            continue
        pid = js_str(r.get("Product.Id") or r.get("Product.Name") or "").lower()
        if not pid:
            continue
        x = by.setdefault(pid, {"id": pid, "name": r.get("Product.Name") or pid, "qty": 0, "cost": 0})
        x["qty"] -= _num(r.get("Amount"))  # going out of the store is negative
        x["cost"] -= _num(r.get("Sum.ResignedSum"))
    items = []
    for x in by.values():
        if abs(x["qty"]) < 1e-9 and abs(x["cost"]) < 0.005:
            continue
        p = (base.get("products") or {}).get(x["id"]) or []

        def at(i, p=p):
            return p[i] if i < len(p) else None

        items.append({"id": x["id"], "name": at(0) or x["name"], "unit": at(2) or "", "group": at(3) or "", "type": at(1) or "",
                      "qty": r3(x["qty"]), "cost": r2(x["cost"])})

    def cmp(a, b):
        d = b["qty"] - a["qty"]
        return (-1 if d < 0 else 1) if d else locale_cmp(a["name"], b["name"])

    items.sort(key=cmp_to_key(cmp))
    days = {js_str(r.get("DateTime.Typed") or "")[:10] for r in got["dayRows"]
            if side(r) and (abs(_num(r.get("Amount"))) > 1e-9 or abs(_num(r.get("Sum.ResignedSum"))) > 0)} - {""}
    total = 0
    for i in items:
        total += i["cost"]
    return {"from": frm, "to": to, "days": len(days), "total": r2(total), "items": items}


async def fetch_detail_data(env: Env, frm: str, to: str) -> dict:
    """The whole period once: every product's dishes and deliveries (cached like the list)."""
    filters = _filters(frm, to)
    end = next_day(to)

    async def work(get, post):
        stores = await _stores(get)
        side = _store_side(stores)
        dishes: dict = {}  # productId → { dish name → [qty, cost] }
        dish_error = ""
        try:
            r = await post("/v2/reports/olap", {"reportType": "TRANSACTIONS", "buildSummary": False,
                                                "groupByRowFields": ["Account.Name", "Product.Id", "Contr-Product.Name"],
                                                "aggregateFields": ["Amount", "Sum.ResignedSum"], "filters": filters})
            for row in r.get("data") or []:
                if not side(row):
                    continue
                pid = js_str(row.get("Product.Id") or "").lower()
                if not pid:
                    continue
                dish = js_str(row.get("Contr-Product.Name") or "").strip() or "—"
                x = dishes.setdefault(pid, {}).setdefault(dish, [0, 0])
                x[0] -= _num(row.get("Amount"))  # kept unrounded: rounded once when shown
                x[1] -= _num(row.get("Sum.ResignedSum"))
        except Exception as e:  # noqa: BLE001
            dish_error = err_text(e)
        inv: list = []  # [number, day, productId, qty, price, sum, supplierId]
        inv_error = ""
        try:
            xml = await get("/documents/export/incomingInvoice", {"from": frm, "to": end})
            for m in re.finditer(r"<document>([\s\S]*?)</document>", xml):
                head = (xml_records("<h>" + re.sub(r"<items>[\s\S]*</items>", "", m.group(1), count=1) + "</h>", "h") or [{}])[0]
                if head.get("status") and head["status"] != "PROCESSED":
                    continue
                day = js_str(head.get("dateIncoming") or head.get("incomingDate") or "")[:10]
                if not day or day < frm or day > to:
                    continue
                for it in xml_records(m.group(1), "item"):
                    inv.append([js_str(head.get("documentNumber") or "").strip(), day, js_str(it.get("product") or "").lower(), r3(_num(it.get("amount"))),
                                r2(_num(it.get("price"))), r2(_num(it.get("sum"))), js_str(head.get("supplier") or "")])
        except Exception as e:  # noqa: BLE001
            inv_error = err_text(e)
        return {"dishes": dishes, "inv": inv, "dishError": dish_error, "invError": inv_error}

    return await with_syrve(env, work)


async def seller_names(env: Env) -> dict:
    """rs.ge waybill № (without leading zeros) → seller name, from the Debts tab's saved waybills."""
    out = {}
    try:
        saved = await env.kv.get("dash:rsge:waybills", "json") or {}
        for m in (saved.get("months") or {}).values():
            for w in m.get("w") or []:
                numb, tin = w[0], w[1]
                name = ((m.get("s") or {}).get(tin) or [None])[0]
                if numb and name:
                    out[re.sub(r"^0+", "", js_str(numb))] = name
    except Exception:  # noqa: BLE001
        pass
    return out


async def usage_item(env: Env, pid: str, data: dict, frm: str, to: str) -> dict:
    names = await seller_names(env)
    base = await _base_or_empty(env)
    p = (base.get("products") or {}).get(pid) or []
    restocks = [{"day": day, "num": n, "supplier": names.get(re.sub(r"^0+", "", n)) or "", "qty": qty, "price": price, "sum": s}
                for n, day, prod, qty, price, s, _sup in data["inv"] if prod == pid]
    restocks.sort(key=cmp_to_key(lambda a, b: locale_cmp(a["day"], b["day"]) or locale_cmp(a["num"], b["num"])))
    raw = [(name, v) for name, v in (data["dishes"].get(pid) or {}).items() if abs(v[0]) > 1e-9 or abs(v[1]) > 0.004]
    q_total = c_total = 0
    for _, v in raw:
        q_total += v[0]
        c_total += v[1]
    dishes = [{"name": name, "qty": r3(v[0]), "cost": r2(v[1])} for name, v in raw]

    def cmp(a, b):
        d = b["qty"] - a["qty"]
        return (-1 if d < 0 else 1) if d else locale_cmp(a["name"], b["name"])

    dishes.sort(key=cmp_to_key(cmp))
    errors = {k: v for k, v in (("dishes", data.get("dishError")), ("restocks", data.get("invError"))) if v}
    return {"id": pid, "name": (p[0] if p else "") or "", "unit": (p[2] if len(p) > 2 else "") or "", "from": frm, "to": to,
            "restocks": restocks, "dishes": dishes, "used": {"qty": r3(q_total), "cost": r2(c_total)}, "errors": errors}
