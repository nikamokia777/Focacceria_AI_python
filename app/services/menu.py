"""The Dashboard's MENU tab (port of menu.js): what we sell, how much, at what price, what it costs to make
(Syrve recipes, fully broken down) and the margin. Everything is read from Syrve, nothing is written there.

  products   /v2/entities/products/list   name, type, unit, group, menu price
  recipes    /v2/assemblyCharts/getAll    recipe cards valid today
  costs      /reports/ingredientEntry     Syrve's own cost prices (one report per product, kept for 3 hours)
  sales      /v2/reports/olap (SALES)     quantity and revenue per dish

Food cost % = cost ÷ menu price with VAT. Margin is on the price without VAT: (price / 1.18 − cost) / (price / 1.18).
"""

import asyncio
import json
import re
from datetime import date, timedelta
from functools import cmp_to_key

from app.core.env import Env
from app.core.js import js_round, js_str, locale_cmp, locale_key, ms, num, parse_int, rnd, to_num
from app.integrations.syrve import with_syrve, xml_records
from app.services.syrve_reports import cached, ddmmyyyy, err_text, local_date, next_day

VAT = 0.18
MAX_DEPTH = 8
BASE_TTL = 3600
SELLABLE = {"DISH"}
RECIPES_PATH = "/v2/assemblyCharts/getAll"
COSTS_KEY = "menu:syrve-costs2"
COST_TTL = 3 * 3600
PAGE_BUDGET = 30  # ingredientEntry reports per page request (as before, so a page answers quickly)
CRON_BUDGET = 40


# ── Syrve: products, recipes (cached for an hour) ────────────────────────────
async def fetch_base(env: Env) -> dict:
    today = local_date(env)

    async def work(get, post):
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
        # products: id → [name, type, unit, group, menu price]
        products = {}
        for p in json.loads(await get("/v2/entities/products/list", {"includeDeleted": "false"})):
            pid = js_str(p.get("id") or "").lower()
            if not pid or p.get("deleted") is True or p.get("type") == "MODIFIER":
                continue
            products[pid] = [p.get("name") or p.get("num") or pid, p.get("type") or "", units.get(js_str(p.get("mainUnit") or "").lower()) or "",
                             groups.get(js_str(p.get("parent") or "").lower()) or "",
                             num(p["defaultSalePrice"]) if p.get("defaultSalePrice") is not None else None]
        # recipes valid today: product → { out: amount the recipe makes, items: [[ingredient, gross amount]] }
        charts = {}
        recipes_error = ""
        try:
            body = json.loads(await get(RECIPES_PATH, {"dateFrom": today, "dateTo": today, "includeDeletedProducts": "false", "includePreparedCharts": "false"}))
            lst = body if isinstance(body, list) else (body.get("assemblyCharts") or [])
            for c in sorted(lst, key=lambda c: js_str(c.get("dateFrom") or "")):
                cid = js_str(c.get("assembledProductId") or "").lower()
                if not cid:
                    continue
                items = []
                for i in c.get("items") or []:
                    q = i.get("amountIn")
                    if q is None:
                        q = i.get("amountMiddle")
                    if q is None:
                        q = i.get("amountOut")
                    pid, qn = js_str(i.get("productId") or "").lower(), num(q)
                    if pid and qn > 0:
                        items.append([pid, qn])
                charts[cid] = {"out": num(c.get("assembledAmount")) or 1, "items": items}  # the latest valid card wins
        except Exception as e:  # noqa: BLE001
            recipes_error = err_text(e)
        department = env.settings.SYRVE_DEPARTMENT_ID or ""
        if not department:
            try:
                d = next((d for d in xml_records(await get("/corporation/departments"), "corporateItemDto") if d.get("type") == "DEPARTMENT"), {})
                department = d.get("id") or ""
            except Exception:  # noqa: BLE001
                pass
        return {"products": products, "charts": charts, "department": department, "recipesError": recipes_error}

    return await with_syrve(env, work)


# ── Syrve: sales per dish for a date range ───────────────────────────────────
def sales_filters(frm: str, to: str, extra: dict | None = None) -> dict:
    return {
        "OpenDate.Typed": {"filterType": "DateRange", "periodType": "CUSTOM", "from": frm, "to": next_day(to), "includeLow": True, "includeHigh": False},
        "OrderDeleted": {"filterType": "IncludeValues", "values": ["NOT_DELETED"]},
        **(extra or {}),
    }


async def olap(post, fields, aggregates, filters) -> list:
    r = await post("/v2/reports/olap", {"reportType": "SALES", "buildSummary": False, "groupByRowFields": fields, "aggregateFields": aggregates, "filters": filters})
    return r.get("data") or []


async def fetch_sales(env: Env, frm: str, to: str) -> dict:
    async def work(get, post):
        agg = ["DishAmountInt", "DishDiscountSumInt", "DishSumInt"]
        by_id = True
        try:
            rows = await olap(post, ["DishId", "DishName"], agg, sales_filters(frm, to))
        except Exception:  # noqa: BLE001 — older Syrve: by name
            rows = await olap(post, ["DishName"], agg, sales_filters(frm, to))
            by_id = False
        days = 1 if frm == to else None
        if days is None:
            try:
                days = sum(1 for r in await olap(post, ["OpenDate.Typed"], ["DishAmountInt"], sales_filters(frm, to)) if num(r.get("DishAmountInt")) > 0)
            except Exception:  # noqa: BLE001
                pass
        return {"rows": [{"id": js_str(r.get("DishId") or "").lower() if by_id else "", "name": r.get("DishName") or "",
                          "qty": num(r.get("DishAmountInt")), "revenue": num(r.get("DishDiscountSumInt")), "menuSum": num(r.get("DishSumInt"))}
                         for r in rows], "days": days}

    return await with_syrve(env, work)


# ── Syrve's cost prices (ingredientEntry), kept in the storage ───────────────
def recipe_of(base: dict, pid: str, path: set):
    chart = base["charts"].get(pid)
    return chart if chart and chart["items"] and pid not in path and len(path) < MAX_DEPTH else None


def entry_rows(xml: str) -> list:
    """ingredientEntry rows; the dish is only in the nested <sourceProduct>."""
    def field(s, tag):
        m = re.search(rf"<{tag}>([^<]*)</{tag}>", s)
        return m.group(1).strip() if m else ""

    out = []
    for m in re.finditer(r"<item(?:\s[^>]*)?>([\s\S]*?)</item>", xml):
        s = m.group(1)
        d = re.search(r"<sourceProduct>\s*<id>([^<]*)</id>", s)
        out.append({"level": field(s, "treeLevel"), "unitCost": field(s, "sourceProductCostNorm"), "dishCost": field(s, "dishCostNorm"),
                    "dish": (d.group(1) if d else "").strip().lower()})
    return out


class Costs:
    def __init__(self, store: dict, error: str = ""):
        self.store = store
        self.error = error

    def unit(self, pid):
        x = self.store["unit"].get(pid)
        return x[0] if x else None

    def dish(self, pid):
        x = self.store["dish"].get(pid)
        return x[0] if x else None


def _costs_store(v) -> dict:
    v = v if isinstance(v, dict) else {}
    return {"unit": v.get("unit") if isinstance(v.get("unit"), dict) else {}, "dish": v.get("dish") if isinstance(v.get("dish"), dict) else {}}


async def syrve_costs(env: Env, base: dict, pick, budget: int, force_ids=()) -> Costs:
    """Reads Syrve's cost prices in batches inside one Syrve login. pick(store) says which products to read next;
    products read within COST_TTL are skipped unless in force_ids. At most `budget` reports per call."""
    store = _costs_store(await env.kv.get(COSTS_KEY, "json"))
    force = set(force_ids)
    done: set = set()
    changed = {"unit": {}, "dish": {}}
    error = ""
    read = 0

    def stale(pid):
        x = store["unit"].get(pid)
        return pid not in done and (pid in force or not x or ms() - x[1] > COST_TTL * 1000)

    def nxt():
        return [x for x in pick(store) if x and stale(x)][: min(5 if read else 1, budget - read)]

    if budget > 0 and nxt():
        try:
            async def work(get, post):
                nonlocal read
                day = ddmmyyyy(local_date(env))
                batch = nxt()
                while batch:
                    read += len(batch)

                    async def one(pid):
                        done.add(pid)
                        q = {"date": day, "product": pid, "includeSubtree": "true"}
                        if base.get("department"):
                            q = {"date": day, "product": pid, "department": base["department"], "includeSubtree": "true"}
                        rows = entry_rows(await get("/reports/ingredientEntry", q))
                        own = next((r for r in rows if r["level"] == "1" and r["unitCost"] != ""), None) or next((r for r in rows if r["unitCost"] != ""), None)
                        now = ms()
                        store["unit"][pid] = changed["unit"][pid] = [num(own["unitCost"]) if own else None, now]
                        for r in rows:  # deeper rows can say 0 for the same dish
                            if r["dish"] and r["level"] == "1" and num(r["dishCost"]) > 0:
                                store["dish"][r["dish"]] = changed["dish"][r["dish"]] = [num(r["dishCost"]), now]

                    await asyncio.gather(*(one(pid) for pid in batch))
                    batch = nxt()

            await with_syrve(env, work)
        except Exception as e:  # noqa: BLE001
            error = err_text(e)

        def merge(cur):  # add what was read to the latest saved prices (the timer may have saved meanwhile)
            cur = _costs_store(cur)
            cur["unit"].update(changed["unit"])
            cur["dish"].update(changed["dish"])
            return cur

        await env.kv.update(COSTS_KEY, merge)
    return Costs(store, error)


def unit_cost(base: dict, costs, pid: str, path: set | None = None) -> dict:
    """Cost of one unit: Syrve's cost price, or (0 / none for a semi-finished product) its recipe priced."""
    path = path if path is not None else set()
    u = costs.unit(pid)
    chart = None if u else recipe_of(base, pid, path)
    if not chart:
        return {"cost": u, "partial": False}
    path.add(pid)
    cost, partial = 0, False
    for child, q in chart["items"]:
        c = unit_cost(base, costs, child, path)
        if c["cost"] is None or c["partial"]:
            partial = True
        else:
            cost += (q / chart["out"]) * c["cost"]
    path.discard(pid)
    return {"cost": cost, "partial": partial}


def dish_cost(base: dict, costs: Costs, pid: str) -> dict:
    own = costs.dish(pid)
    if own is not None:
        return {"cost": own, "partial": False}
    return unit_cost(base, costs, pid)


def recipe_tree(base: dict, costs: Costs, pid: str, qty: float, depth: int = 0, path: set | None = None) -> dict:
    path = path if path is not None else set()
    p = base["products"].get(pid) or ["?", "", "", "", None]
    node = {"id": pid, "name": p[0], "unit": p[2], "qty": rnd(qty, 4), "semi": False, "unitCost": None, "cost": None, "missing": False, "children": []}
    chart = recipe_of(base, pid, path)
    if chart:
        node["semi"] = depth > 0
        path.add(pid)
        node["children"] = [recipe_tree(base, costs, child, (q / chart["out"]) * qty, depth + 1, path) for child, q in chart["items"]]
        path.discard(pid)
    if depth == 0:
        own = costs.dish(pid)
        node["cost"] = own * qty if own is not None else sum((c["cost"] or 0) for c in node["children"])
        node["missing"] = own is None and any(c["missing"] for c in node["children"])
    else:
        c = unit_cost(base, costs, pid, set(path))
        if c["cost"] is None or c["partial"]:
            node["missing"] = True
        else:
            node["unitCost"] = rnd(c["cost"], 2)
            node["cost"] = rnd(c["cost"] * qty, 4)
    return node


def tree_ids(base: dict, pid: str, path: set | None = None, out: dict | None = None) -> dict:
    """Every product of a recipe tree, in order (a dict keeps the order like a JavaScript Set)."""
    path = path if path is not None else set()
    out = out if out is not None else {}
    chart = recipe_of(base, pid, path)
    if not chart:
        return out
    path.add(pid)
    for child, _ in chart["items"]:
        out[child] = True
        tree_ids(base, child, path, out)
    path.discard(pid)
    return out


def flatten(tree: dict) -> list:
    """Everything reduced to raw ingredients and summed, most expensive first."""
    by: dict = {}

    def walk(n):
        if n["semi"]:
            for c in n["children"]:
                walk(c)
            return
        x = by.get(n["id"]) or {"id": n["id"], "name": n["name"], "unit": n["unit"], "qty": 0, "cost": 0, "missing": False}
        x["qty"] += n["qty"]
        x["cost"] += n["cost"] or 0
        x["missing"] = x["missing"] or n["missing"]
        by[n["id"]] = x

    for c in tree["children"]:
        walk(c)
    out = [{**x, "qty": rnd(x["qty"], 4), "cost": rnd(x["cost"], 4), "unitCost": rnd(x["cost"] / x["qty"], 2) if x["qty"] and not x["missing"] else None}
           for x in by.values()]
    out.sort(key=lambda x: -x["cost"])
    return out


def economics(price, cost) -> dict:
    if not price:
        return {"price": None, "priceNoVat": None, "margin": None, "foodCostPct": None}
    no_vat = price / (1 + VAT)
    return {"price": rnd(price), "priceNoVat": rnd(no_vat),
            "margin": None if cost is None else rnd(((no_vat - cost) / no_vat) * 100, 1),
            "foodCostPct": None if cost is None else rnd((cost / price) * 100, 2)}


# ── delivery prices: Wolt / Glovo / Bolt ─────────────────────────────────────
DELIVERY_APPS = [("wolt", re.compile(r"wolt", re.I)), ("glovo", re.compile(r"glovo", re.I)), ("bolt", re.compile(r"bolt", re.I))]
DELIVERY_DAYS = 90


def shift_day(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


async def fetch_delivery_lines(env: Env, frm: str, to: str) -> dict:
    async def work(get, post):
        f = sales_filters(frm, to)
        names = {}
        for r in await olap(post, ["PayTypes"], ["DishAmountInt"], f):
            p = js_str(r.get("PayTypes") or "")
            app = next((a for a, rx in DELIVERY_APPS if rx.search(p)), None)
            if app:
                names[p] = app
        if not names:
            return {"lines": [], "pays": []}
        rows = await olap(post, ["PayTypes", "OpenDate.Typed", "OrderNum", "DishId"], ["DishAmountInt", "DishSumInt", "DishDiscountSumInt"],
                          {**f, "PayTypes": {"filterType": "IncludeValues", "values": list(names)}})
        lines = []
        for r in rows:
            q, pid, app = num(r.get("DishAmountInt")), js_str(r.get("DishId") or "").lower(), names.get(r.get("PayTypes"))
            if q > 0 and pid and app:  # [app, day, order number, dish id, amount, sum before discounts, sum paid]
                lines.append([app, js_str(r.get("OpenDate.Typed") or "")[:10], num(r.get("OrderNum")), pid, q, num(r.get("DishSumInt")), num(r.get("DishDiscountSumInt"))])
        return {"lines": lines, "pays": list(names)}

    return await with_syrve(env, work)


def delivery_prices(lines: list, frm: str, to: str) -> dict:
    discounts = any(ln[5] - ln[6] > 0.005 for ln in lines)
    by: dict = {}
    for ln in lines:
        if ln[1] <= to:
            by.setdefault(ln[3], {}).setdefault(ln[0], []).append(ln)
    by_id = {}
    for pid, apps in by.items():
        alls = [ln for ls in apps.values() for ln in ls]
        latest = max((ln[1] for ln in alls), default="")
        lim = shift_day(latest, -14)
        price = max(ln[5] / ln[4] for ln in alls if ln[1] >= lim)
        d = {}
        for app, ls in apps.items():
            ls.sort(key=lambda ln: (ln[1], ln[2]))
            last = ls[-1]
            now = last[6] / last[4]
            d[app] = {"price": rnd(price), "now": rnd(now), "last": last[1],
                      "promo": js_round((1 - now / price) * 100) if last[1] >= lim and price > 0 and now < price * 0.995 else 0,
                      "qty": rnd(sum(ln[4] for ln in ls if ln[1] >= frm), 3)}
        by_id[pid] = d
    return {"byId": by_id, "discounts": discounts}


async def load_delivery(env: Env, frm: str, to: str, fresh: bool) -> dict:
    today = local_date(env)
    start = shift_day(to, -(DELIVERY_DAYS - 1))
    data = await cached(env, f"menu-delivery1:{to}", 1800 if to >= today else 6 * 3600, fresh, lambda: fetch_delivery_lines(env, start, to))
    return {**delivery_prices(data["lines"], frm, to), "pays": data["pays"]}


# ── the MENU list ────────────────────────────────────────────────────────────
async def load_base(env: Env, fresh: bool) -> dict:
    return await cached(env, "menu-base3", BASE_TTL, fresh, lambda: fetch_base(env))


async def load_sales(env: Env, frm: str, to: str, fresh: bool) -> dict:
    return await cached(env, f"menu-sales2:{frm}:{to}", 120 if to >= local_date(env) else 3600, fresh, lambda: fetch_sales(env, frm, to))


def list_cost_ids(base: dict, dish_ids: list, store: dict) -> list:
    now = ms()

    def old(x):
        return not x or now - x[1] > COST_TTL * 1000

    uncovered = [i for i in dish_ids if base["charts"].get(i) and old(store["dish"].get(i))]
    freq: dict = {}
    deep: dict = {}
    for d in uncovered:
        for child, _ in base["charts"][d]["items"]:
            if old(store["unit"].get(child)):
                freq[child] = freq.get(child, 0) + 1
        for i in tree_ids(base, d):
            if old(store["unit"].get(i)):
                deep[i] = True
    direct = [i for i, _ in sorted(freq.items(), key=lambda kv: -kv[1])]
    return direct + [i for i in deep if i not in freq]


async def menu_costs(env: Env, base: dict, dish_ids: list, budget: int) -> Costs:
    goods = [i for i in dish_ids if not base["charts"].get(i)]  # sold as they are: their own cost price
    return await syrve_costs(env, base, lambda store: [*list_cost_ids(base, dish_ids, store), *goods], budget)


async def build_menu(env: Env, frm: str, to: str, fresh: bool = False, budget: int = PAGE_BUDGET) -> dict:
    base, sales = await asyncio.gather(load_base(env, fresh), load_sales(env, frm, to, fresh))
    name_to_id: dict = {}
    for pid, p in base["products"].items():
        k = js_str(p[0]).strip().lower()
        if k not in name_to_id or p[1] in SELLABLE:
            name_to_id[k] = pid
    sold: dict = {}
    for r in sales["rows"]:
        pid = (r["id"] if r["id"] and r["id"] in base["products"] else name_to_id.get(js_str(r["name"]).strip().lower())) or "name:" + js_str(r["name"])
        x = sold.get(pid) or {"name": r["name"], "qty": 0, "revenue": 0, "menuSum": 0}
        x["qty"] += r["qty"]
        x["revenue"] += r["revenue"]
        x["menuSum"] += r["menuSum"]
        sold[pid] = x
    ids = {pid: True for pid, p in base["products"].items() if p[1] in SELLABLE}
    for pid in sold:
        ids[pid] = True
    known = [i for i in ids if i in base["products"]]
    costs = await menu_costs(env, base, known, budget)
    dishes = []
    for pid in ids:
        p = base["products"].get(pid) or [sold[pid]["name"], "", "", "", None]
        s = sold.get(pid) or {"qty": 0, "revenue": 0, "menuSum": 0}
        c = dish_cost(base, costs, pid) if pid in base["products"] else {"cost": None, "partial": False}
        price = p[4] or (s["menuSum"] / s["qty"] if s["qty"] > 0 else None)
        dishes.append({
            "id": pid, "name": p[0], "group": p[3], "unit": p[2], "type": p[1],
            "sold": rnd(s["qty"], 3), "revenue": rnd(s["revenue"]),
            "cost": None if c["cost"] is None or c["partial"] else rnd(c["cost"]), "costPartial": c["partial"], "hasRecipe": bool(base["charts"].get(pid)),
            **economics(price, None if c["partial"] else c["cost"]),
        })
    delivery, delivery_error = {"byId": {}, "discounts": None, "pays": []}, ""
    try:
        delivery = await load_delivery(env, frm, to, fresh)
    except Exception as e:  # noqa: BLE001 — the column stays empty, the rest of the list stays
        delivery_error = err_text(e)
    for d in dishes:
        d["delivery"] = delivery["byId"].get(d["id"])

    def cmp(a, b):
        if b["sold"] != a["sold"]:
            return -1 if b["sold"] < a["sold"] else 1
        if b["revenue"] != a["revenue"]:
            return -1 if b["revenue"] < a["revenue"] else 1
        return locale_cmp(a["name"], b["name"])

    dishes.sort(key=cmp_to_key(cmp))
    rank = 0
    for d in dishes:
        if d["sold"] > 0:
            rank += 1
            d["rank"] = rank
        else:
            d["rank"] = None
    return {
        "from": frm, "to": to, "dishes": dishes, "salesDays": sales.get("days"),
        "totals": {"sold": rnd(sum(d["sold"] for d in dishes), 3), "revenue": rnd(sum(d["revenue"] for d in dishes))},
        "recipesError": base.get("recipesError"), "costError": costs.error, "pricesPending": sum(1 for d in dishes if d["costPartial"]), "vat": VAT,
        "deliveryError": delivery_error, "deliveryPays": delivery["pays"], "deliveryDiscounts": delivery["discounts"],
    }


# ── one dish: recipe tree + flat list + when it sold ─────────────────────────
async def build_dish(env: Env, pid: str, frm: str, to: str, fresh: bool = False) -> dict:
    menu = await build_menu(env, frm, to, False, 0)
    dish = next((d for d in menu["dishes"] if d["id"] == pid), None)
    if not dish:
        return {"error": "not_found"}
    base = await load_base(env, False)
    ids = list(tree_ids(base, pid))
    costs = await syrve_costs(env, base, lambda _s: ids, 45, ids if fresh else [])
    tree = recipe_tree(base, costs, pid, 1)
    c = dish_cost(base, costs, pid)
    good = None if c["cost"] is None or c["partial"] else c["cost"]
    dish.update({"cost": None if good is None else rnd(good), "costPartial": c["partial"], **economics(dish["price"], good)})

    async def fetch():
        async def work(get, post):
            flt = {"DishName": {"filterType": "IncludeValues", "values": [dish["name"]]}}
            field = "HourOpen" if frm == to else "OpenDate.Typed"
            rows = await olap(post, [field], ["DishAmountInt", "DishDiscountSumInt"], sales_filters(frm, to, flt))
            if frm == to:
                hrs = [{"hour": to_num(r["HourOpen"]) if "HourOpen" in r else None, "qty": num(r.get("DishAmountInt")), "revenue": num(r.get("DishDiscountSumInt"))} for r in rows]
                return {"byHour": sorted([h for h in hrs if h["hour"] is not None], key=lambda h: h["hour"]), "byDay": []}
            dys = [{"day": js_str(r.get("OpenDate.Typed") or "")[:10], "qty": num(r.get("DishAmountInt")), "revenue": num(r.get("DishDiscountSumInt"))} for r in rows]
            return {"byHour": [], "byDay": sorted([d for d in dys if d["day"]], key=lambda d: d["day"])}

        try:
            return await with_syrve(env, work)
        except Exception as e:  # noqa: BLE001
            return {"byHour": [], "byDay": [], "error": err_text(e)}

    sales = await cached(env, f"menu-dish:{frm}:{to}:{pid}", 120 if to >= local_date(env) else 3600, fresh, fetch)
    return {**dish, "tree": tree, "flat": flatten(tree), "sales": sales, "recipesError": base.get("recipesError"), "costError": costs.error,
            "pricesPending": sum(1 for x in ids if costs.unit(x) is None and not costs.store["unit"].get(x))}


# ── recipe cards (Word download) ─────────────────────────────────────────────
async def dish_recipes(env: Env, ids: list) -> dict:
    base = await load_base(env, False)
    recipes = []
    for pid in ids:
        p = base["products"].get(pid)
        if not p:
            recipes.append({"id": pid, "error": "not_found"})
            continue
        chart = recipe_of(base, pid, set())
        lines = []
        if chart:
            for c, q in chart["items"]:
                cp = base["products"].get(c) or ["?", "", ""]
                lines.append({"id": c, "name": cp[0], "unit": cp[2], "qty": rnd(q / chart["out"], 4), "semi": bool(recipe_of(base, c, {pid}))})
        recipes.append({"id": pid, "name": p[0], "lines": lines})
    return {"recipes": recipes, "recipesError": base.get("recipesError") or ""}


# ── test mode: ingredients to add to a recipe (read only) ────────────────────
INGREDIENT_TYPES = {"GOODS", "PREPARED"}


class _KnownCosts:
    def __init__(self, store):
        self.store = store

    def unit(self, pid):
        x = self.store["unit"].get(pid)
        return x[0] if x else None

    def dish(self, pid):
        return None


async def search_products(env: Env, q: str) -> dict:
    needle = js_str(q).strip().lower()
    if len(needle) < 2:
        return {"products": []}
    base = await load_base(env, False)
    known = _KnownCosts(_costs_store(await env.kv.get(COSTS_KEY, "json")))
    found = [(pid, p) for pid, p in base["products"].items() if p[1] in INGREDIENT_TYPES and needle in js_str(p[0]).lower()]
    found.sort(key=lambda x: locale_key(x[1][0]))
    out = []
    for pid, p in found[:20]:
        c = unit_cost(base, known, pid)
        out.append({"id": pid, "name": p[0], "type": p[1], "unit": p[2], "cost": None if c["cost"] is None or c["partial"] else rnd(c["cost"], 4)})
    return {"products": out}


async def product_price(env: Env, pid: str) -> dict:
    base = await load_base(env, False)
    p = base["products"].get(pid)
    if not p:
        return {"error": "not_found"}
    ids = [pid, *tree_ids(base, pid)]
    costs = await syrve_costs(env, base, lambda _s: ids, 20)
    c = unit_cost(base, costs, pid)
    return {"id": pid, "name": p[0], "unit": p[2], "cost": None if c["cost"] is None or c["partial"] else rnd(c["cost"], 4), "costError": costs.error}


# ── month by month (the MENU tab's diagram) ──────────────────────────────────
async def build_menu_monthly(env: Env, months: int, fresh: bool = False) -> dict:
    today = local_date(env)
    y, m = (int(x) for x in today.split("-")[:2])
    lst = []
    for i in range(months):
        k = y * 12 + (m - 1) - months + i + 1
        lst.append(f"{k // 12:04d}-{k % 12 + 1:02d}")

    async def fetch():
        async def work(get, post):
            rows = await olap(post, ["YearOpen", "Mounth", "DishId", "DishName"], ["DishAmountInt", "DishDiscountSumInt", "ProductCostBase.ProductCost"],
                              sales_filters(lst[0] + "-01", today))
            out = []
            for r in rows:
                mn = parse_int(r.get("Mounth"))
                out.append({"month": f"{js_str(r.get('YearOpen'))}-{('NaN' if mn is None else str(mn)).zfill(2)}",
                            "id": js_str(r.get("DishId") or "").lower(), "name": r.get("DishName") or "",
                            "qty": num(r.get("DishAmountInt")), "revenue": num(r.get("DishDiscountSumInt")), "cost": num(r.get("ProductCostBase.ProductCost"))})
            return {"rows": out}

        return await with_syrve(env, work)

    base, sales = await asyncio.gather(load_base(env, False), cached(env, f"menu-monthly:{lst[0]}:{today}", 600, fresh, fetch))
    rows = []
    for r in sales["rows"]:
        if r["month"] not in lst:
            continue
        p = base["products"].get(r["id"])
        rows.append({**r, "name": p[0] if p else r["name"], "group": p[3] if p else ""})
    return {"months": lst, "rows": rows, "vat": VAT}


async def scheduled_menu_costs(env: Env) -> None:
    """Timer (every 15 minutes): read missing or old Syrve cost prices in the background."""
    base = await load_base(env, False)
    dish_ids = [pid for pid, p in base["products"].items() if p[1] in SELLABLE]
    costs = await menu_costs(env, base, dish_ids, CRON_BUDGET)
    if costs.error:  # Syrve did not answer: the job counts as failed, so the CEO is told (task 0.10); the text stays in the log
        raise RuntimeError(f"Syrve cost prices: {costs.error}")
