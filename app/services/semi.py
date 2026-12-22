"""PriceCheck „ნახევარფაბრიკატები“: Syrve's semi-finished goods with their recipes (port of semi.js).

Losses: cold = 1 − net ÷ gross, heat = 1 − output ÷ net. Weights in kg: a kg product as is, litres and pieces ×
unitWeight (Syrve's "weight of one unit"); when Syrve sends its own kg figure for a line (amountIn1 / amountOut1),
that is used instead. A line's cost = Syrve's cost price of one unit × gross amount; a semi-finished ingredient is
priced from its own recipe, exactly like the Menu. The page asks again while `pending` > 0.
"""

import asyncio
import json

from app.core.env import Env
from app.core.js import js_str, locale_key, rnd, to_num
from app.integrations.syrve import with_syrve
from app.services.menu import load_base, syrve_costs, unit_cost
from app.services.syrve_reports import cached, err_text, local_date

BASE_TTL = 3600
COST_BUDGET = 30  # ingredientEntry reports per request


def _num(v) -> float:
    return 0 if v is None or v == "" else (to_num(v) or 0)


def _has(v) -> bool:
    return v is not None and v != ""


def r4(x):
    return rnd(x, 4)


def r2(x):
    return rnd(x, 2)


async def _fetch_semi_base(env: Env) -> dict:
    day = local_date(env)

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
        products, product_fields = {}, []  # id → [name, sku, type, unit, group, unitWeight]
        for p in json.loads(await get("/v2/entities/products/list", {"includeDeleted": "false"})):
            pid = js_str(p.get("id") or "").lower()
            if not pid or p.get("deleted") is True or p.get("type") == "MODIFIER":
                continue
            if not product_fields and p.get("type") == "PREPARED":
                product_fields = list(p)
            sku = p.get("num") if p.get("num") is not None else p.get("code")
            products[pid] = [p.get("name") or p.get("num") or pid, js_str("" if sku is None else sku), p.get("type") or "",
                             units.get(js_str(p.get("mainUnit") or "").lower()) or "", groups.get(js_str(p.get("parent") or "").lower()) or "",
                             _num(p.get("unitWeight")) if _has(p.get("unitWeight")) else None]
        charts, chart_fields, item_fields, recipes_error = {}, [], [], ""
        try:
            body = json.loads(await get("/v2/assemblyCharts/getAll", {"dateFrom": day, "dateTo": day, "includeDeletedProducts": "false",
                                                                     "includePreparedCharts": "false"}))
            lst = body if isinstance(body, list) else (body.get("assemblyCharts") or [])
            for c in sorted(lst, key=lambda c: js_str(c.get("dateFrom") or "")):
                cid = js_str(c.get("assembledProductId") or "").lower()
                if not cid:
                    continue
                if not chart_fields:
                    chart_fields = list(c)
                if not item_fields and c.get("items"):
                    item_fields = list(c["items"][0])
                items = []
                for i in c.get("items") or []:
                    g = next((i[k] for k in ("amountIn", "amountMiddle", "amountOut") if i.get(k) is not None), None)
                    gross = _num(g)
                    net = _num(i.get("amountMiddle")) if _has(i.get("amountMiddle")) else gross
                    outp = _num(i.get("amountOut")) if _has(i.get("amountOut")) else net
                    pid = js_str(i.get("productId") or "").lower()
                    if pid and gross > 0:
                        items.append([pid, gross, net, outp, _num(i.get("amountIn1")) if _has(i.get("amountIn1")) else None,
                                      _num(i.get("amountOut1")) if _has(i.get("amountOut1")) else None])
                ws = next((c[k] for k in ("writeoffStrategy", "writeOffStrategy", "productWriteoffStrategy") if c.get(k) is not None), "")
                charts[cid] = {"out": _num(c.get("assembledAmount")) or 1, "from": js_str(c.get("dateFrom") or "")[:10], "writeoff": js_str(ws), "items": items}
        except Exception as e:  # noqa: BLE001
            recipes_error = err_text(e)
        return {"products": products, "charts": charts, "recipesError": recipes_error,
                "fields": {"product": product_fields, "chart": chart_fields, "item": item_fields}}

    return await with_syrve(env, work)


def kg_of(p, amount: float) -> float:
    """A product's amount in kg: kg as is; litres / pieces × the weight of one unit."""
    unit = js_str((p[3] if p else "") or "").lower().removesuffix(".")
    if unit in ("кг", "kg", "კგ"):
        return amount
    if unit in ("г", "g", "გ", "გრ"):
        return amount / 1000
    w = p[5] if p and len(p) > 5 else None
    if w is not None:
        return amount * w
    return amount if unit in ("л", "l", "ლ") else 0  # a litre without a weight counts as 1 kg; a piece as 0


async def load_semi_base(env: Env, fresh: bool = False) -> dict:
    """Products (with type and unit weight) and recipe cards valid today, cached for an hour (also used by MyStorage)."""
    return await cached(env, "semi-base1", BASE_TTL, fresh, lambda: _fetch_semi_base(env))


async def build_semi(env: Env, fresh: bool = False, budget: int = COST_BUDGET) -> dict:
    semi_base, menu_base = await asyncio.gather(load_semi_base(env, fresh), load_base(env, fresh))
    P, C = semi_base["products"], semi_base["charts"]  # noqa: N806
    semi_ids = [i for i in P if P[i][2] == "PREPARED"]
    need: dict = {}
    for i in semi_ids:
        for line in (C.get(i) or {}).get("items") or []:
            need[line[0]] = True
    raw = [i for i in need if not (C.get(i) or {}).get("items")]  # a semi-finished ingredient is priced from its recipe
    costs = await syrve_costs(env, menu_base, lambda _s: raw, budget)
    pending = sum(1 for i in raw if i not in costs.store["unit"])
    items = []
    for i in semi_ids:
        p, chart = P[i], C.get(i)
        base = {"id": i, "name": p[0], "sku": p[1], "unit": p[3], "group": p[4], "out": chart["out"] if chart else None,
                "from": (chart or {}).get("from") or "", "writeoff": (chart or {}).get("writeoff") or ""}
        if not chart or not chart["items"]:
            items.append({**base, "lines": [], "noRecipe": True})
            continue
        missing = False
        exact = {"grossKg": 0, "netKg": 0, "outKg": 0, "cost": 0}  # added up unrounded, rounded once
        lines = []
        for n, (pid, gross, net, outp, gross_kg1, out_kg1) in enumerate(chart["items"], 1):
            q = P.get(pid) or ["?", "", "", "", "", None]
            c = unit_cost(menu_base, costs, pid)
            unit_c = None if c["cost"] is None or c["partial"] else c["cost"]
            if unit_c is None:
                missing = True
            gross_kg = gross_kg1 if (gross_kg1 or 0) > 0 else kg_of(q, gross)
            net_kg = kg_of(q, net)
            out_kg = out_kg1 if (out_kg1 or 0) > 0 else kg_of(q, outp)
            cost = None if unit_c is None else unit_c * gross
            exact["grossKg"] += gross_kg
            exact["netKg"] += net_kg
            exact["outKg"] += out_kg
            exact["cost"] += cost or 0
            lines.append({"n": n, "id": pid, "sku": q[1], "name": q[0], "unit": q[3], "semi": q[2] == "PREPARED" and bool((C.get(pid) or {}).get("items")),
                          "gross": r4(gross), "grossKg": r4(gross_kg), "coldPct": r2((1 - net / gross) * 100) if gross else 0, "netKg": r4(net_kg),
                          "heatPct": r2((1 - outp / net) * 100) if net else 0, "outKg": r4(out_kg),
                          "unitCost": None if unit_c is None else r2(unit_c), "cost": None if cost is None else r2(cost),
                          "perKg": r2(cost / gross_kg) if cost is not None and gross_kg else None})
        cost = None if missing else exact["cost"]
        out_kg = exact["outKg"]
        items.append({**base, "lines": lines, "grossKg": r4(exact["grossKg"]), "netKg": r4(exact["netKg"]), "outKg": r4(out_kg),
                      "cost": None if cost is None else r2(cost), "perUnit": None if cost is None else r2(cost / chart["out"]),
                      "perKg": r2(cost / out_kg) if cost is not None and out_kg else None})
    items.sort(key=lambda x: locale_key(x["name"]))
    errors = {k: v for k, v in (("recipes", semi_base.get("recipesError")), ("costs", costs.error)) if v}
    return {"items": items, "pending": pending, "errors": errors, "fields": semi_base.get("fields")}
