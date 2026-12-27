"""Dishes: price, cost, margin, and what a dish is made of. The same numbers as the Dashboard's Menu tab (services/menu.py)."""

import time
from datetime import date, timedelta
from typing import Literal

from pydantic import Field

from app.ai.tools import ROWS, Args, NotFound, Result, Tool, closest, gel, money, percent
from app.core.clock import today
from app.core.env import Env
from app.core.js import rnd
from app.services import menu

DAY = r"^20\d\d-\d\d-\d\d$"
DAYS = 30
FILL_SECONDS = 12  # reading missing cost prices from Syrve, 30 at a time
HOW = ("margin % = (menu price without 18% VAT − cost) ÷ menu price without VAT. margin in GEL = the same difference for one portion. food cost % = cost ÷ menu price with VAT. "
       "Cost is Syrve's cost price of the recipe. Menu prices are the restaurant's own: the delivery apps' commission is not in them.")


async def full_menu(env: Env, frm: str, to: str) -> dict:
    """The menu with its cost prices. What Syrve hasn't told yet is read now, as the page does with repeated requests."""
    until, m = time.monotonic() + FILL_SECONDS, await menu.build_menu(env, frm, to)
    while m["pricesPending"] and not m["costError"] and time.monotonic() < until:
        before = m["pricesPending"]
        m = await menu.build_menu(env, frm, to)
        if m["pricesPending"] >= before:
            break
    return m


def _warnings(m: dict) -> list[str]:
    w = []
    if m["costError"]:
        w.append("Syrve did not give some cost prices, so a few dishes may be missing or older prices are used.")
    if m["recipesError"]:
        w.append("Recipes could not be read from Syrve.")
    return w


def _dish(d: dict) -> dict:
    net = d["priceNoVat"]
    margin = None if net is None or d["cost"] is None else gel(net - d["cost"])
    return {"dish": d["name"], "group": d["group"], "price": d["price"], "price_without_vat": net, "cost": d["cost"], "margin_percent": d["margin"], "margin_gel": margin,
            "food_cost_percent": d["foodCostPct"], "sold": d["sold"], "sales_gel": gel(d["revenue"])}


def _average(rows: list[dict]) -> dict:
    n = len(rows)
    return {"dishes": n, "average_price": gel(sum(r["price"] for r in rows) / n), "average_cost": gel(sum(r["cost"] for r in rows) / n),
            "average_margin_percent": rnd(sum(r["margin_percent"] for r in rows) / n, 1), "average_margin_gel": gel(sum(r["margin_gel"] for r in rows) / n)} if n else {"dishes": 0}


class MarginArgs(Args):
    group: str = Field("", max_length=100, description="a menu group in any spelling, e.g. სენდვიჩები; empty = the whole menu")
    sort: Literal["lowest_margin_percent", "highest_margin_percent", "lowest_margin_gel", "highest_margin_gel", "most_sold", "least_sold", "highest_food_cost"] = "lowest_margin_percent"
    limit: int = Field(10, ge=1, le=ROWS)
    explain_first: bool = Field(False, description="also take the first dish of the list apart into ingredients: use it when the question asks why")
    include_unsold: bool = Field(False, description="also dishes that were not sold in the period")
    from_day: str | None = Field(None, pattern=DAY, description="for the sold numbers; empty = the last 30 days")
    to_day: str | None = Field(None, pattern=DAY)


SORTS = {"lowest_margin_percent": lambda r: r["margin_percent"], "highest_margin_percent": lambda r: -r["margin_percent"], "lowest_margin_gel": lambda r: r["margin_gel"],
         "highest_margin_gel": lambda r: -r["margin_gel"], "most_sold": lambda r: -r["sold"], "least_sold": lambda r: r["sold"], "highest_food_cost": lambda r: -r["food_cost_percent"]}


def _period(env: Env, frm: str | None, to: str | None) -> tuple[str, str]:
    to = to or today(env)
    frm = frm or (date.fromisoformat(to) - timedelta(days=DAYS - 1)).isoformat()
    if frm > to:
        raise NotFound("from_day is after to_day")
    return frm, to


async def menu_margins(env: Env, a: MarginArgs, user) -> Result:
    frm, to = _period(env, a.from_day, a.to_day)
    m = await full_menu(env, frm, to)
    warn = _warnings(m)
    dishes = m["dishes"]
    groups = sorted({d["group"] for d in dishes if d["group"]})
    found: list[str] = []
    if a.group:
        found = closest(a.group, groups)
        inside = {d["id"] for d in dishes if d["group"] in found}
        if not inside:  # not a group: maybe the word stands in the dishes' names
            hits = set(closest(a.group, [d["name"] for d in dishes]))
            inside = {d["id"] for d in dishes if d["name"] in hits}
        if not inside:
            raise NotFound(f"no menu group or dish like „{a.group}“. The groups are: " + ", ".join(groups))
        dishes = [d for d in dishes if d["id"] in inside]
    unsold = [d for d in dishes if not d["sold"] > 0]
    if not a.include_unsold:
        dishes = [d for d in dishes if d["sold"] > 0]
    rows = [_dish(d) for d in dishes if d["price"] and d["cost"]]
    unknown = [d["name"] for d in dishes if not (d["price"] and d["cost"])]
    if not rows:
        raise NotFound(f"no dish here has both a price and a cost price{'' if a.include_unsold else ' and was sold in these days'}. The groups are: " + ", ".join(groups))
    rows.sort(key=SORTS[a.sort])
    if unknown:
        warn.append(f"{len(unknown)} dishes have no price or no cost price in Syrve and are not ranked: {', '.join(unknown[:8])}")
    if unsold and not a.include_unsold:
        warn.append(f"{len(unsold)} dishes were not sold in these days and are left out.")
    data = {"groups_used": found or ("dishes with this word in the name" if a.group else "the whole menu"), "sorted_by": a.sort, "dishes": rows[: a.limit], "truncated": len(rows) > a.limit,
            "all_of_them": _average(rows), "how": HOW}
    if not a.group:
        data["other_groups"] = groups[:40]
    if a.explain_first:
        first = next(d for d in dishes if d["name"] == rows[0]["dish"])
        data["first_dish_taken_apart"], more, _ = await _apart(env, m, first, frm, to)
        warn += [w for w in more if w not in warn]
    return Result(data, (frm, to), "", warn, [(r["dish"], r["dish"], f"{r['margin_percent']}% · {money(r['margin_gel'])}") for r in rows[: a.limit]])


def _amount(x: dict) -> str:
    """0.12 კგ → 120 გ: said the way a kitchen says it, so nobody has to convert."""
    small = {"კგ": "გ", "kg": "g", "кг": "г", "ლ": "მლ", "l": "ml", "л": "мл"}.get(x["unit"].strip(" .").lower())
    return f"{rnd(x['qty'] * 1000, 1)} {small}" if small and x["qty"] < 1 else f"{rnd(x['qty'], 3)} {x['unit']}"


class DishArgs(Args):
    dish: str = Field(min_length=1, max_length=120, description="the dish's name in any spelling")


async def dish_cost(env: Env, a: DishArgs, user) -> Result:
    frm, to = _period(env, None, None)
    m = await full_menu(env, frm, to)
    hits = [d for d in m["dishes"] if d["name"] in closest(a.dish, [d["name"] for d in m["dishes"]])]
    if not hits:
        raise NotFound(f"no dish like „{a.dish}“ on the menu")
    exact = [d for d in hits if d["name"].strip().lower() == a.dish.strip().lower()]
    sold = [d for d in hits if d["sold"] > 0]
    one = exact or (sold if len(sold) == 1 else hits)
    if len(one) > 1:
        raise NotFound("several dishes fit, ask about one of them: " + ", ".join(d["name"] for d in one[:15]))
    data, warn, facts = await _apart(env, m, one[0], frm, to)
    return Result(data, (frm, to), "", warn, facts)


async def _apart(env: Env, m: dict, one: dict, frm: str, to: str) -> tuple[dict, list[str], list]:
    """The dish's parts and ingredients with their cost, next to the other dishes of its group."""
    base = await menu.load_base(env, False)
    d = await menu.build_dish(env, one["id"], frm, to)
    row, warn = _dish(d), _warnings(m)
    whole = d["cost"]
    if d["costPartial"] or whole is None:
        warn.append("The cost price of at least one ingredient is unknown, so the full cost is unknown too.")
    parts = sorted(({"name": c["name"], "amount": _amount(c), "cost": gel(c["cost"]) if c["cost"] is not None else None, "percent_of_cost": percent(c["cost"] or 0, whole), "made_here": c["semi"]}
                    for c in d["tree"]["children"]), key=lambda x: -(x["cost"] or 0))
    # the other dishes of its group: is this one dear to make, or cheap to sell? And which ingredient is above the usual?
    mates = [x for x in m["dishes"] if x["group"] == d["group"] and x["id"] != d["id"] and x["price"] and x["cost"] and x["sold"] > 0]
    costs = await menu.syrve_costs(env, base, lambda _s: [], 0)
    usual: dict = {}
    for x in mates:
        for i in menu.flatten(menu.recipe_tree(base, costs, x["id"], 1)):
            usual.setdefault(i["id"], []).append(i["cost"])
    raw = [{"name": i["name"], "amount": _amount(i), "price_of_one_unit": i["unitCost"], "unit": i["unit"], "cost": gel(i["cost"]) if not i["missing"] else None, "percent_of_cost": percent(i["cost"], whole),
            "average_cost_in_other_dishes_of_the_group": gel(sum(usual[i["id"]]) / len(usual[i["id"]])) if i["id"] in usual else None, "dishes_of_the_group_with_it": len(usual.get(i["id"], []))} for i in d["flat"]]
    data = {**row, "parts_as_in_the_recipe": parts[:12], "ingredients_most_expensive_first": raw[:12], "ingredients_count": len(raw), "how": HOW}
    if not parts:
        warn.append("Syrve has no recipe for it, only one cost price.")
    if mates and whole is not None:
        avg = _average([_dish(x) for x in mates])
        data["other_dishes_of_the_group"] = {**avg, "price_difference": gel(d["price"] - avg["average_price"]), "cost_difference": gel(whole - avg["average_cost"])}
    facts = [("ფასი", "Price", money(d["price"] or 0)), ("თვითღირებულება", "Cost", money(whole) if whole is not None else "?"), ("მარჟა", "Margin", f"{d['margin']}%"),
             *((i["name"], i["name"], money(i["cost"])) for i in raw[:8] if i["cost"])]
    return data, warn, facts


TOOLS = [
    Tool("menu_margins", "Dishes with price, cost, margin and portions sold, sorted: which earn the least or the most, in one menu group or the whole menu.", MarginArgs, menu_margins,
         "dashboard.menu", ("ვადარებ კერძების მარჟას…", "Comparing the dishes' margins…"), "manager"),
    Tool("dish_cost", "One dish: its ingredients with their cost, and how its price and cost differ from the other dishes of its group. Use it to explain WHY a margin is low or high.", DishArgs, dish_cost,
         "dashboard.menu", ("ვშლი კერძს ინგრედიენტებად…", "Taking the dish apart…"), "manager"),
]
