"""Syrve reports for the Dashboard (port of dashboard.js): Income now, one payment type, write-off acts,
the last 12 months and the staff's shifts. Answers are cached in the storage so a refresh doesn't log in to
Syrve (and take a license) every time.
"""

import json
import re
from datetime import UTC, date, datetime, timedelta
from functools import cmp_to_key

from app.core.clock import shifted_now, today
from app.core.env import Env
from app.core.js import js_str, ms, num, round2, to_num
from app.integrations.syrve import with_syrve, xml_records


# ── helpers ──────────────────────────────────────────────────────────────────
async def cached(env: Env, name: str, ttl: int, fresh: bool, fn):
    key = "dash:cache:" + name
    if not fresh:
        hit = await env.kv.get(key, "json")
        if isinstance(hit, dict) and hit.get("_at") and ms() - hit["_at"] < ttl * 1000:
            return hit
    value = await fn()
    value["_at"] = ms()
    await env.kv.put(key, value, ttl=max(60, ttl * 4))
    return value


def local_date(env: Env) -> str:
    return today(env)


def ddmmyyyy(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def add_days(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def next_day(day: str) -> str:
    return add_days(day, 1)


def is_b2b(name: str) -> bool:
    return bool(re.search(r"b2b", name, re.I))


def is_marketing(name: str) -> bool:
    return bool(re.search(r"მარკეტ|market|маркет", name, re.I))


def err_text(e: Exception, limit: int | None = 200) -> str:
    s = str(e) or e.__class__.__name__
    return s[:limit] if limit else s


def income_totals(result: dict) -> None:
    """total = real sales; income = sales + marketing at menu price + the three write-off reasons at cost."""
    result["marketing"] = round2(sum(p["sum"] for p in result["byPayType"] if p.get("kind") == "marketing"))
    result["writeoff"] = round2(sum(p["sum"] for p in result["byPayType"] if p.get("kind") == "writeoff"))
    result["income"] = round2(result["total"] + result["marketing"] + result["writeoff"])


def _range(frm: str, end: str) -> dict:
    return {"filterType": "DateRange", "periodType": "CUSTOM", "from": frm, "to": end, "includeLow": True, "includeHigh": False}


# ── write-off acts (ჩამოწერის აქტი) ──────────────────────────────────────────
WRITEOFF_KINDS = [
    {"kind": "spoiled", "label": "გაფუჭებული პროდუქცია", "re": re.compile(r"გაფუჭებ")},
    {"kind": "expired", "label": "ვადაგასული პროდუქცია", "re": re.compile(r"ვადაგასულ")},
    {"kind": "marketing", "label": "ჩამოწერა მარკეტინგი", "re": re.compile(r"^\s*მარკეტინგ")},
]


def _kind_of_name(name) -> str | None:
    return next((k["kind"] for k in WRITEOFF_KINDS if k["re"].search(js_str(name))), None)


async def writeoff_acts(get, post, frm: str, to: str) -> dict:
    kind_of = {}
    for a in json.loads(await get("/v2/entities/list", {"rootType": "Account"})):
        if a.get("deleted"):
            continue
        k = _kind_of_name(a.get("name") or "")
        if k:
            kind_of[js_str(a.get("id")).lower()] = k
    end = add_days(to, 1)
    body = json.loads(await get("/v2/documents/writeoff", {"dateFrom": frm, "dateTo": end}))
    docs = []
    for d in body if isinstance(body, list) else (body.get("response") or []):
        if d.get("status") and d["status"] != "PROCESSED":
            continue
        kind = kind_of.get(js_str(d.get("accountId") or "").lower())
        at = js_str(d.get("dateIncoming") or "")[:16]
        if not kind or at[:10] < frm or at[:10] > to:
            continue
        docs.append({
            "id": d.get("id"), "num": js_str(d.get("documentNumber") or ""), "at": at, "kind": kind,
            "store": js_str(d.get("storeId") or "").lower(), "comment": js_str(d.get("comment") or ""),
            "items": [{"p": js_str(i.get("productId") or "").lower(), "amount": num(i.get("amount")), "cost": num(i.get("cost"))}
                      for i in d.get("items") or []],
        })
    # Syrve's own totals per reason decide whether an item's cost is per unit or the line's total
    syrve = None
    try:
        r = await post("/v2/reports/olap", {
            "reportType": "TRANSACTIONS", "buildSummary": False, "groupByRowFields": ["Account.Name", "TransactionType"],
            "aggregateFields": ["Sum.ResignedSum"], "filters": {"DateTime.Typed": _range(frm, end)},
        })
        syrve = {}
        for row in r.get("data") or []:
            if row.get("TransactionType") != "WRITEOFF":
                continue
            k = _kind_of_name(row.get("Account.Name") or "")
            if k:
                syrve[k] = round2(syrve.get(k, 0) + num(row.get("Sum.ResignedSum")))
    except Exception:  # noqa: BLE001
        syrve = None
    items = [i for d in docs for i in d["items"]]
    as_total = sum(i["cost"] for i in items)
    as_unit = sum(i["cost"] * i["amount"] for i in items)
    target = sum(syrve.values()) if syrve is not None else None
    per_unit = target is not None and abs(as_unit - target) < abs(as_total - target)
    for d in docs:
        for i in d["items"]:
            i["sum"] = round2(i["cost"] * i["amount"] if per_unit else i["cost"])
        d["sum"] = round2(sum(i["sum"] for i in d["items"]))
    return {"docs": docs, "check": {"syrve": syrve, "acts": round2(as_unit if per_unit else as_total), "perUnit": per_unit}}


# ── LIVE: sales for a day or a range of days ─────────────────────────────────
async def syrve_live(env: Env, frm: str, to: str) -> dict:
    end = next_day(to)  # Syrve's "to" is exclusive

    async def work(get, post):
        result = {"date": frm, "from": frm, "to": to, "total": 0, "orders": 0, "byPayType": [], "byHour": [], "byDay": [], "source": "olap"}
        # 0) OLAP v2 without deleted orders. Orders are counted per day, so an order paid two ways counts once.
        try:
            filters = {"OpenDate.Typed": _range(frm, end), "OrderDeleted": {"filterType": "IncludeValues", "values": ["NOT_DELETED"]}}

            async def olap(fields, aggregates, f=None):
                r = await post("/v2/reports/olap", {"reportType": "SALES", "buildSummary": False, "groupByRowFields": fields,
                                                    "aggregateFields": aggregates, "filters": f or filters})
                return r.get("data") or []

            ORD = "UniqOrderId.OrdersCount"
            marketing_orders = 0
            marketing = []
            for r in await olap(["PayTypes"], ["DishDiscountSumInt", "DishSumInt", ORD]):
                name = r.get("PayTypes") or "—"
                if is_marketing(name):
                    result["byPayType"].append({"name": name, "sum": num(r.get("DishSumInt")), "kind": "marketing"})
                    marketing_orders += num(r.get(ORD))
                    marketing.append(name)
                    continue
                result["byPayType"].append({"name": name, "sum": num(r.get("DishDiscountSumInt"))})
                result["total"] += num(r.get("DishDiscountSumInt"))
            wo_day: dict = {}
            try:
                wo = await writeoff_acts(get, post, frm, to)
                for k in WRITEOFF_KINDS:
                    acts = [d for d in wo["docs"] if d["kind"] == k["kind"]]
                    result["byPayType"].append({"name": k["label"], "kind": "writeoff", "wo": k["kind"],
                                                "sum": round2(sum(d["sum"] for d in acts)), "acts": len(acts)})
                for d in wo["docs"]:
                    wo_day[d["at"][:10]] = wo_day.get(d["at"][:10], 0) + d["sum"]
                result["writeoffCheck"] = wo["check"]
            except Exception as e:  # noqa: BLE001
                result["writeoffError"] = err_text(e)
            m_filters = {**filters, "PayTypes": {"filterType": "IncludeValues", "values": marketing}} if marketing else None

            async def marketing_by(field):
                out = {}
                if not m_filters:
                    return out
                for r in await olap([field], ["DishDiscountSumInt", "DishSumInt", ORD], m_filters):
                    out[_key(r.get(field))] = {"sum": num(r.get("DishDiscountSumInt")), "menu": num(r.get("DishSumInt")), "orders": num(r.get(ORD))}
                return out

            days = await olap(["OpenDate.Typed"], ["DishDiscountSumInt", ORD])
            result["orders"] = max(0, sum(num(r.get(ORD)) for r in days) - marketing_orders)
            if frm != to:
                m_days = None
                try:
                    m_days = await marketing_by("OpenDate.Typed")
                except Exception as e:  # noqa: BLE001
                    result["avgError"] = err_text(e)
                by_day = []
                for r in days:
                    key = _key(r.get("OpenDate.Typed"))
                    m = (m_days.get(key) or {"sum": 0, "menu": 0, "orders": 0}) if m_days is not None else None
                    day = {"day": key[:10], "sum": num(r.get("DishDiscountSumInt"))}
                    if m:
                        day["net"] = max(0, day["sum"] - m["sum"])
                        day["orders"] = max(0, num(r.get(ORD)) - m["orders"])
                    day["income"] = round2((day["net"] + m["menu"] if m else day["sum"]) + wo_day.get(day["day"], 0))
                    if day["day"]:
                        by_day.append(day)
                for d, s in wo_day.items():  # a day with write-offs but no sales
                    if not any(x["day"] == d for x in by_day):
                        by_day.append({"day": d, "sum": 0, "net": 0, "orders": 0, "income": round2(s)})
                by_day.sort(key=lambda x: x["day"])
                result["byDay"] = by_day
                result["salesDays"] = sum(1 for r in by_day if r["sum"] > 0)
            try:
                with_orders = True
                try:
                    rows = await olap(["HourOpen"], ["DishDiscountSumInt", ORD])
                except Exception as e:  # noqa: BLE001
                    with_orders = False
                    result["avgError"] = err_text(e)
                    rows = await olap(["HourOpen"], ["DishDiscountSumInt"])
                m_hours = None
                if with_orders:
                    try:
                        m_hours = await marketing_by("HourOpen")
                    except Exception as e:  # noqa: BLE001
                        result["avgError"] = err_text(e)
                hours = []
                for r in rows:
                    hour = to_num(r["HourOpen"]) if "HourOpen" in r else None  # Number(undefined) is NaN
                    h = {"hour": hour, "sum": num(r.get("DishDiscountSumInt"))}
                    m = (m_hours.get(_key(r.get("HourOpen"))) or {"sum": 0, "menu": 0, "orders": 0}) if m_hours is not None else None
                    if m:
                        h["net"] = max(0, h["sum"] - m["sum"])
                        h["orders"] = max(0, num(r.get(ORD)) - m["orders"])
                    h["income"] = round2(h["net"] + m["menu"] if m else h["sum"])
                    if hour is not None:
                        hours.append(h)
                hours.sort(key=lambda x: x["hour"])
                result["byHour"] = hours
            except Exception:  # noqa: BLE001
                pass
            if not any(p.get("kind") == "marketing" for p in result["byPayType"]):
                result["byPayType"].append({"name": "მარკეტინგი", "sum": 0, "kind": "marketing"})
            income_totals(result)
            result["source"] = "olap2"
            return result
        except Exception as e:  # noqa: BLE001
            result.update({"total": 0, "orders": 0, "byPayType": [], "byHour": [], "byDay": [], "olap2Error": err_text(e)})

        # 1) Older Syrve versions: OLAP v1 sales by payment type
        try:
            xml = await get("/reports/olap", {"report": "SALES", "from": ddmmyyyy(frm), "to": ddmmyyyy(end),
                                              "groupRow": "PayTypes", "agr": ["DishDiscountSumInt", "DishSumInt", "UniqOrderId.OrdersCount"]})
            for r in xml_records(xml, "r"):
                name = r.get("PayTypes") or "—"
                if is_marketing(name):
                    result["byPayType"].append({"name": name, "sum": num(r.get("DishSumInt")), "kind": "marketing"})
                    continue
                s = num(r.get("DishDiscountSumInt"))
                result["byPayType"].append({"name": name, "sum": s})
                result["total"] += s
                result["orders"] += num(r.get("UniqOrderId.OrdersCount"))
            if not any(p.get("kind") == "marketing" for p in result["byPayType"]):
                result["byPayType"].append({"name": "მარკეტინგი", "sum": 0, "kind": "marketing"})
            income_totals(result)
            try:
                if frm == to:
                    xh = await get("/reports/olap", {"report": "SALES", "from": ddmmyyyy(frm), "to": ddmmyyyy(end), "groupRow": "HourOpen", "agr": "DishDiscountSumInt"})
                    hrs = [{"hour": to_num(r["HourOpen"]) if "HourOpen" in r else None, "sum": num(r.get("DishDiscountSumInt"))} for r in xml_records(xh, "r")]
                    result["byHour"] = sorted([h for h in hrs if h["hour"] is not None], key=lambda x: x["hour"])
                else:
                    xd = await get("/reports/olap", {"report": "SALES", "from": ddmmyyyy(frm), "to": ddmmyyyy(end), "groupRow": "OpenDate.Typed", "agr": "DishDiscountSumInt"})
                    dys = [{"day": js_str(r.get("OpenDate.Typed") or "")[:10], "sum": num(r.get("DishDiscountSumInt"))} for r in xml_records(xd, "r")]
                    result["byDay"] = sorted([d for d in dys if d["day"]], key=lambda x: x["day"])
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            # Fallback: the cash shifts of those days
            result["source"] = "cashshifts"
            result["olapError"] = err_text(e, None)
            data = json.loads(await get("/v2/cashshifts/list", {"openDateFrom": frm, "openDateTo": to, "status": "ANY"}))
            cash = card = credit = 0
            for s in data:
                result["total"] += num(s.get("payOrders"))
                cash += num(s.get("salesCash"))
                card += num(s.get("salesCard"))
                credit += num(s.get("salesCredit"))
            result["byPayType"] = [x for x in ({"name": "Cash", "sum": cash}, {"name": "Card", "sum": card}, {"name": "Credit", "sum": credit}) if x["sum"]]
        return result

    return await with_syrve(env, work)


def _key(v) -> str:
    """String(v ?? "") as JavaScript writes numbers (10, not 10.0)."""
    return js_str(v)


# ── one payment type in detail ───────────────────────────────────────────────
async def syrve_pay_type(env: Env, frm: str, to: str, name: str) -> dict:
    filters = {
        "OpenDate.Typed": _range(frm, next_day(to)),
        "PayTypes": {"filterType": "IncludeValues", "values": [name]},
        "OrderDeleted": {"filterType": "IncludeValues", "values": ["NOT_DELETED"]},
    }
    KEY = ["OpenDate.Typed", "OrderNum"]

    def key_of(r):
        return f"{js_str(r.get('OpenDate.Typed') or '')[:10]}#{js_str(r.get('OrderNum'))}"

    async def work(get, post):
        SUM = "DishSumInt" if is_marketing(name) else "DishDiscountSumInt"

        async def olap(fields, aggregates=None):
            r = await post("/v2/reports/olap", {"reportType": "SALES", "buildSummary": False, "groupByRowFields": fields,
                                                "aggregateFields": aggregates or [SUM], "filters": filters})
            return r.get("data") or []

        orders: dict = {}
        for r in await olap(KEY):
            orders[key_of(r)] = {"day": js_str(r.get("OpenDate.Typed") or "")[:10], "num": js_str(r.get("OrderNum")), "time": "",
                                 "customer": "", "cashier": "", "sum": num(r.get(SUM)), "items": []}

        async def extra(field, apply):
            try:
                for r in await olap([*KEY, field]):
                    o = orders.get(key_of(r))
                    if o and r.get(field) is not None and r.get(field) != "":
                        apply(o, r[field])
            except Exception:  # noqa: BLE001
                pass

        await extra("CloseTime", lambda o, v: o.update(time=js_str(v)[11:16]))
        await extra("Cashier", lambda o, v: o.update(cashier=js_str(v)))
        await extra("CreditUser", lambda o, v: o.update(customer=js_str(v)))
        await extra("Delivery.CustomerName", lambda o, v: o.update(customer=o["customer"] or js_str(v)))
        items_error = ""
        if not is_b2b(name):  # B2B shows only orders and their waybills
            try:
                for r in await olap([*KEY, "DishName"], ["DishAmountInt", SUM]):
                    o = orders.get(key_of(r))
                    if o:
                        o["items"].append({"name": r.get("DishName") or "—", "qty": num(r.get("DishAmountInt")), "sum": num(r.get(SUM))})
            except Exception as e:  # noqa: BLE001
                items_error = err_text(e)
        return {"orders": list(orders.values()), "itemsError": items_error}

    out = await with_syrve(env, work)

    def cmp(a, b):
        ka, kb = a["day"] + a["time"], b["day"] + b["time"]
        if kb != ka:
            return -1 if kb < ka else 1
        na, nb = to_num(a["num"]), to_num(b["num"])
        if na is None or nb is None:
            return 0
        return (nb > na) - (nb < na)

    orders = sorted(out["orders"], key=cmp_to_key(cmp))
    result = {"name": name, "from": frm, "to": to, "b2b": is_b2b(name), "total": round2(sum(o["sum"] for o in orders)),
              "orders": orders, "itemsError": out["itemsError"], "waybills": None, "waybillError": ""}

    # B2B only: look for the waybill we issued to that buyer on rs.ge
    if is_b2b(name) and any(o["customer"] for o in orders):
        s = env.settings
        if not (s.RSGE_SERVICE_USER and s.RSGE_SERVICE_PASSWORD):
            result["waybillError"] = "rs.ge is not configured"
        else:
            from app.integrations.rsge import list_outgoing_waybills
            from app.services.names import similar

            try:
                lst = [w for w in await list_outgoing_waybills(env, add_days(frm, -1), min(add_days(to, 2), local_date(env)))
                       if w.get("status") not in ("-1", "-2")]  # deleted / cancelled
                used: set = set()
                result["waybills"] = len(lst)
                for o in sorted((x for x in orders if x["customer"]), key=lambda x: -x["sum"]):
                    def day_ms(d):
                        try:
                            return datetime.fromisoformat(d[:10]).replace(tzinfo=UTC).timestamp() * 1000
                        except ValueError:
                            return float("nan")

                    near = [w for w in lst if w["id"] not in used and similar(w.get("buyerName"), o["customer"])
                            and abs(day_ms(js_str(w.get("createDate") or w.get("beginDate"))) - day_ms(o["day"])) <= 2 * 86400000]
                    near.sort(key=lambda w: abs(num(w.get("fullAmount")) - o["sum"]))  # the closest amount wins
                    w = near[0] if near else None
                    if w:
                        used.add(w["id"])
                        o["waybill"] = {"number": w.get("number"), "amount": w.get("fullAmount"), "status": w.get("status"),
                                        "buyer": w.get("buyerName"), "date": js_str(w.get("createDate") or "")[:10]}
                    else:
                        o["waybill"] = None
            except Exception as e:  # noqa: BLE001
                result["waybillError"] = err_text(e)
    return result


# ── one write-off reason's acts in detail ────────────────────────────────────
async def syrve_writeoffs(env: Env, frm: str, to: str, kind: str) -> dict:
    k = next(w for w in WRITEOFF_KINDS if w["kind"] == kind)

    async def work(get, post):
        wo = await writeoff_acts(get, post, frm, to)
        st = {}
        try:
            for s in xml_records(await get("/corporation/stores"), "corporateItemDto"):
                st[js_str(s.get("id") or "").lower()] = s.get("name") or s.get("code") or ""
        except Exception:  # noqa: BLE001
            pass
        return wo, st

    wo, stores = await with_syrve(env, work)
    products = {}
    try:
        from app.services.menu import load_base

        products = (await load_base(env, False)).get("products") or {}
    except Exception:  # noqa: BLE001
        products = {}
    acts = []
    for d in sorted((d for d in wo["docs"] if d["kind"] == kind), key=lambda d: d["at"], reverse=True):
        acts.append({
            "num": d["num"], "at": d["at"], "store": stores.get(d["store"]) or "", "comment": d["comment"], "sum": d["sum"],
            "items": [{"name": _at(products.get(i["p"]), 0) or "?", "unit": _at(products.get(i["p"]), 2) or "",
                       "amount": _round3(i["amount"]), "sum": i["sum"]} for i in d["items"]],
        })
    return {"kind": kind, "name": k["label"], "total": round2(sum(d["sum"] for d in acts)), "acts": acts, "check": wo["check"]}


def _at(lst, i):
    """(list || [])[i]"""
    return lst[i] if isinstance(lst, list) and len(lst) > i else None


def _round3(x: float):
    from app.core.js import clean_number, js_round

    return clean_number(js_round(x * 1000) / 1000)


# ── MONTHLY: the last 12 months ──────────────────────────────────────────────
async def syrve_monthly(env: Env) -> dict:
    now = shifted_now(env)
    y, m0 = now.year, now.month - 11
    while m0 < 1:
        m0 += 12
        y -= 1
    start = date(y, m0, 1)
    frm = start.isoformat()
    to = local_date(env)

    def blank():
        months = {}
        yy, mm = start.year, start.month
        for _ in range(12):
            key = f"{yy:04d}-{mm:02d}"
            months[key] = {"month": key, "income": 0, "cash": 0, "card": 0, "credit": 0, "shifts": 0, "cost": None, "writeoffs": None}
            mm += 1
            if mm > 12:
                mm, yy = 1, yy + 1
        return months

    async def work(get, post):
        months = blank()
        try:
            filters = {"OpenDate.Typed": _range(frm, next_day(to)), "OrderDeleted": {"filterType": "IncludeValues", "values": ["NOT_DELETED"]}}

            async def olap(fields, aggregates):
                r = await post("/v2/reports/olap", {"reportType": "SALES", "buildSummary": False, "groupByRowFields": fields,
                                                    "aggregateFields": aggregates, "filters": filters})
                return r.get("data") or []

            from app.services.apps import app_of

            apps: dict = {"wolt": {}, "glovo": {}, "bolt": {}}
            for r in await olap(["OpenDate.Typed", "PayTypes"], ["DishDiscountSumInt"]):
                mo = months.get(js_str(r.get("OpenDate.Typed") or "")[:7])
                pay = js_str(r.get("PayTypes") or "")
                if not mo or is_marketing(pay):
                    continue
                s = num(r.get("DishDiscountSumInt"))
                mo["income"] += s
                app, day = app_of(pay), js_str(r.get("OpenDate.Typed"))[:10]
                if app:
                    apps[app][day] = round2(apps[app].get(day, 0) + s)
                if re.search(r"cash|нал|ნაღდ", pay, re.I):
                    mo["cash"] += s
                elif re.search(r"card|карт|ბარათ|visa|master", pay, re.I):
                    mo["card"] += s
                else:
                    mo["credit"] += s
            cost_error = ""
            try:
                rows = await olap(["OpenDate.Typed"], ["ProductCostBase.ProductCost"])
                for mo in months.values():
                    mo["cost"] = 0
                for r in rows:
                    mo = months.get(js_str(r.get("OpenDate.Typed") or "")[:7])
                    if mo:
                        mo["cost"] += num(r.get("ProductCostBase.ProductCost"))
            except Exception as e:  # noqa: BLE001
                cost_error = err_text(e)
            writeoff_error = ""
            try:
                docs = (await writeoff_acts(get, post, frm, to))["docs"]
                for mo in months.values():
                    mo["writeoffs"] = {k["kind"]: 0 for k in WRITEOFF_KINDS}
                for d in docs:
                    w = (months.get(d["at"][:7]) or {}).get("writeoffs")
                    if w is not None:
                        w[d["kind"]] = round2(w[d["kind"]] + d["sum"])
            except Exception as e:  # noqa: BLE001
                writeoff_error = err_text(e)
            return {"months": list(months.values()), "source": "olap2", "costError": cost_error, "writeoffError": writeoff_error, "apps": apps}
        except Exception as e:  # noqa: BLE001
            months = blank()
            shifts = json.loads(await get("/v2/cashshifts/list", {"openDateFrom": frm, "openDateTo": to, "status": "ANY"}))
            for s in shifts:
                mo = months.get(js_str(s.get("openDate") or "")[:7])
                if not mo:
                    continue
                mo["income"] += num(s.get("payOrders"))
                mo["cash"] += num(s.get("salesCash"))
                mo["card"] += num(s.get("salesCard"))
                mo["credit"] += num(s.get("salesCredit"))
                mo["shifts"] += 1
            return {"months": list(months.values()), "source": "cashshifts", "olap2Error": err_text(e), "costError": "Syrve cost price is not available"}

    return await with_syrve(env, work)


# ── EMPLOYEES: schedule + attendance for a month ─────────────────────────────
async def syrve_employees(env: Env, month: str) -> dict:
    y, m = (int(x) for x in month.split("-"))
    last = (date(y + (m // 12), m % 12 + 1, 1) - timedelta(days=1)).day
    frm, to = f"{month}-01", f"{month}-{last:02d}"

    async def work(get, post):
        people = {}
        for e in xml_records(await get("/employees"), "employee"):
            if not e.get("id"):
                continue
            name = e.get("name") or " ".join(x for x in (e.get("firstName"), e.get("lastName")) if x) or e.get("code") or e["id"]
            people[e["id"].lower()] = {"name": name, "role": e.get("mainRoleCode") or "", "deleted": e.get("deleted") == "true"}
        q = {"from": frm, "to": to, "withPaymentDetails": "false", "revisionFrom": "-1"}
        shifts = [{"employeeId": (s.get("employeeId") or "").lower(), "from": s.get("dateFrom") or "", "to": s.get("dateTo") or "",
                   "type": s.get("scheduleTypeCode") or "", "department": s.get("departmentName") or ""}
                  for s in xml_records(await get("/employees/schedule/", q), "schedule")]
        attendance = []
        try:
            attendance = [{"employeeId": (a.get("employeeId") or "").lower(), "from": a.get("dateFrom") or "", "to": a.get("dateTo") or ""}
                          for a in xml_records(await get("/employees/attendance/", q), "attendance")]
        except Exception:  # noqa: BLE001
            pass

        def name_of(i):
            return people[i]["name"] if i in people else "—"

        return {"month": month, "today": local_date(env),
                "shifts": [{**s, "name": name_of(s["employeeId"])} for s in shifts],
                "attendance": [{**a, "name": name_of(a["employeeId"])} for a in attendance]}

    return await with_syrve(env, work)
