"""The warehouse and the kitchen: both stock counts, one item's way, stocktakes, use, semi-finished goods and what expires. The same numbers as PriceCheck's Storage, Report and Semi-finished tabs.

Only read: Telegram alarms are sent by the page and the timer, never from here.
"""

from collections import defaultdict
from datetime import date
from typing import Literal

from pydantic import Field

from app.ai.tools import ROWS, Args, NotFound, Result, Tool, closest, gel, money, percent
from app.ai.tools.purchasing import DAY, STOCK_KEYS, expected_use, period
from app.core.clock import today
from app.core.env import Env
from app.core.js import rnd
from app.services import menu, mystorage, stock
from app.services.semi import build_semi
from app.services.syrve_reports import cached
from app.services.usage import fetch_detail_data, fetch_usage, usage_item

SMALL = 0.0005
COUNTS = "Syrve = what Syrve's documents give. MyStorage = our own count: the first stocktake + approved waybills + bazaar + cooked − sold by recipe − write-offs ± hand edits."
MOVES = {"start": "stock_at_the_first_stocktake", "in": "waybills", "buy": "bazaar", "cook": "cooked", "used": "used_for_cooking", "sale": "sold_by_recipe", "wo": "written_off", "edit": "hand_edits"}
MOVES_KA = {"stock_at_the_first_stocktake": "პირველი ინვენტარიზაცია", "waybills": "ზედნადებებით", "bazaar": "ბაზრიდან", "cooked": "მომზადებული", "used_for_cooking": "მომზადებაში დახარჯული", "sold_by_recipe": "გაყიდვებით",
            "written_off": "ჩამოწერილი", "hand_edits": "ხელით ცვლილება"}


def amount(x, unit: str) -> str:
    return "?" if x is None else f"{x:g} {unit}".strip()


def one_item(items: list[dict], name: str) -> dict:
    hits = [i for i in items if i["name"].strip().lower() == name.strip().lower()]
    if not hits:
        near = set(closest(name, [i["name"] for i in items]))
        hits = [i for i in items if i["name"] in near]
    if not hits:
        raise NotFound(f"no stock item like „{name}“. The items are: " + ", ".join(i["name"] for i in items[:80]))
    if len(hits) > 1:
        raise NotFound("several stock items fit, ask which one is meant: " + ", ".join(i["name"] for i in hits[:20]))
    return hits[0]


# ── both counts ──────────────────────────────────────────────────────────────
class LevelArgs(Args):
    search: str = Field("", max_length=120, description="an item or a group in any spelling; empty = the whole warehouse")
    only: Literal["all", "at_or_below_minimum", "zero_or_less", "counts_differ", "without_minimum"] = "all"
    limit: int = Field(15, ge=1, le=ROWS)


async def stock_levels(env: Env, a: LevelArgs, user) -> Result:
    d = await stock.build_stock(env)
    items = d["items"]
    if a.search:
        near = set(closest(a.search, [i["name"] for i in items])) or set(closest(a.search, sorted({i["group"] for i in items if i["group"]})))
        items = [i for i in items if i["name"] in near or i["group"] in near]
        if not items:
            raise NotFound(f"no stock item or group like „{a.search}“")

    def one(i):
        ours = i["myParts"] is not None
        return {"item": i["name"], "unit": i["unit"], "syrve": i["syrveAll"], "mystorage": i["my"] if ours else None, "difference": rnd(i["my"] - i["syrveAll"], 3) if ours else None, "minimum": i["min"],
                "at_or_below_minimum": i["min"] is not None and i["live"] <= i["min"], **({"expires": i["myParts"]["exp"]} if ours and i["myParts"]["exp"] else {}), "_live": i["live"]}

    rows = [one(i) for i in items]
    counts = {"at_or_below_minimum": sum(r["at_or_below_minimum"] for r in rows), "zero_or_less": sum(r["_live"] <= 0 for r in rows if r["minimum"] is not None or r["_live"]),
              "counts_differ": sum(abs(r["difference"] or 0) > SMALL for r in rows), "without_minimum": sum(r["minimum"] is None for r in rows)}
    keep = {"all": lambda r: a.search or r["_live"] or r["minimum"] is not None, "at_or_below_minimum": lambda r: r["at_or_below_minimum"], "zero_or_less": lambda r: r["_live"] <= 0 and (r["_live"] or r["minimum"] is not None),
            "counts_differ": lambda r: abs(r["difference"] or 0) > SMALL, "without_minimum": lambda r: r["minimum"] is None and r["_live"]}[a.only]
    rows = [r for r in rows if keep(r)]
    rows.sort(key=(lambda r: -abs(r["difference"] or 0)) if a.only == "counts_differ" else lambda r: (not r["at_or_below_minimum"], r["_live"] - (r["minimum"] or 0)))
    w = [COUNTS + " Alarms and minimums use MyStorage when it counts the item, else Syrve."]
    if not (d["my"] or {}).get("t0"):
        w.append("MyStorage has no first stocktake yet, so only Syrve's count exists.")
    elif d["my"].get("error"):
        w.append("Syrve did not answer completely, so MyStorage may be too high now: do not judge differences.")
    return Result({"items": len(rows), **({"counts_of_groups_that_overlap": counts} if a.only == "all" else {}), "list": [{k: v for k, v in r.items() if k != "_live"} for r in rows[: a.limit]], "truncated": len(rows) > a.limit}, as_of=d["asOf"].replace("T", " ")[:16], warnings=w,
                  facts=[(r["item"], r["item"], f"Syrve {amount(r['syrve'], r['unit'])}" + (f", MyStorage {amount(r['mystorage'], r['unit'])}" if r["mystorage"] is not None else "") + (f", min. {r['minimum']:g}" if r["minimum"] is not None else ""))
                         for r in rows[: a.limit]] or [("ასეთი პროდუქტი", "Such items", "0")])


class ItemArgs(Args):
    item: str = Field(min_length=1, max_length=120)
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 30 days")
    to_day: str | None = Field(None, pattern=DAY)


async def stock_item(env: Env, a: ItemArgs, user) -> Result:
    """What came in and what went out of one item in MyStorage."""
    frm, to = period(env, a.from_day, a.to_day)
    d = await stock.build_stock(env)
    it = one_item(d["items"], a.item)
    m = await mystorage.my_item(env, it["id"], frm, to, await stock.my_ctx(env))
    now = {"item": it["name"], "unit": it["unit"], "syrve_now": it["syrveAll"], "mystorage_now": it["my"] if it["myParts"] else None, "difference_now": rnd(it["my"] - it["syrveAll"], 3) if it["myParts"] else None, "minimum": it["min"]}
    if not m["t0"]:
        return Result(now, warnings=["MyStorage has no first stocktake yet, so the item's way can't be shown."], facts=[(it["name"], it["name"], f"Syrve {amount(it['syrveAll'], it['unit'])}")])
    by: dict[str, float] = defaultdict(float)
    for x in m["moves"]:
        by[MOVES[x["kind"]]] += x["qty"] or 0
    # sales are one line a day: only their total is told; the rest is listed
    listed = [{"date": x["at"][:10], "what": MOVES[x["kind"]], "quantity": x["qty"], "after": x["after"], **({"waybill": x["n"], "supplier": x["seller"]} if x["kind"] == "in" else {}), **({"note": x["note"]} if x.get("note") else {})}
              for x in m["moves"] if x["kind"] != "sale"][-15:]
    out = {**now, "at_the_beginning": m["moves"][0]["before"] if m["moves"] else None, "changes": {k: rnd(v, 3) for k, v in by.items()}, "at_the_end": m["moves"][-1]["after"] if m["moves"] else None, "last_movements_without_sales": listed}
    w = [COUNTS]
    if uncounted := sum(x["qty"] is None for x in m["moves"]):
        w.append(f"{uncounted} waybill lines couldn't be converted into {it['unit']} and are not counted.")
    return Result(out, (m["from"], m["to"]), warnings=w, facts=[("MyStorage", "MyStorage", amount(now["mystorage_now"], it["unit"])), ("Syrve", "Syrve", amount(it["syrveAll"], it["unit"])), *[(MOVES_KA[k], k.replace("_", " "), amount(rnd(v, 3), it["unit"])) for k, v in by.items()]])


# ── stocktakes ───────────────────────────────────────────────────────────────
class TakeArgs(Args):
    day: str | None = Field(None, pattern=DAY, description="the stocktake's day; empty = the newest")
    against: Literal["syrve", "mystorage"] = "mystorage"
    search: str = Field("", max_length=120)


async def stocktake_differences(env: Env, a: TakeArgs, user) -> Result:
    d = await mystorage.my_overview(env, await stock.my_ctx(env))
    if not d["takes"]:
        raise NotFound("no stocktake was uploaded yet")
    t = next((t for t in d["takes"] if t["day"] == a.day), None) if a.day else d["takes"][0]
    if not t:
        raise NotFound("no stocktake on this day. There are: " + ", ".join(t["day"] for t in d["takes"]))
    against = "syrve" if t["first"] else a.against  # before the first one there was no MyStorage
    lines = [x for x in t["lines"] if x["side"] == against[0]]
    if a.search:
        near = set(closest(a.search, [x["name"] for x in lines]))
        lines = [x for x in lines if x["name"] in near]
    base = await menu.load_base(env, False)
    costs = await menu.syrve_costs(env, base, lambda _s: [x["id"] for x in lines], 30)
    rows, unknown = [], 0
    for x in lines:
        c = menu.unit_cost(base, costs, x["id"])
        value = None if c["cost"] is None or c["partial"] else gel(x["diff"] * c["cost"])
        unknown += value is None
        rows.append({"item": x["name"], "unit": x["unit"], "counted": x["counted"], "expected": x["other"], "difference": x["diff"], "difference_gel": value, "confirmed": bool(x["done"])})
    rows.sort(key=lambda r: -abs(r["difference_gel"] or 0))
    less, more = [r for r in rows if r["difference"] < 0], [r for r in rows if r["difference"] > 0]
    out = {"stocktake_day": t["day"], "counted": "before opening" if t["mode"] == "open" else "after closing", "items_counted": t["count"], "items_that_differ": len(rows), "compared_with": "Syrve" if against == "syrve" else "MyStorage",
           "less_than_expected": {"items": len(less), "gel": gel(-sum(r["difference_gel"] or 0 for r in less))}, "more_than_expected": {"items": len(more), "gel": gel(sum(r["difference_gel"] or 0 for r in more))},
           "list": rows[:ROWS], "truncated": len(rows) > ROWS, "all_stocktakes": [x["day"] for x in d["takes"]]}
    w = ["Expected = what deliveries, recipes and write-offs leave. A difference can be waste, theft, a wrong recipe or a counting error: the data doesn't say which."]
    if unknown:
        w.append(f"{unknown} items have no cost price in Syrve and are not in the GEL totals.")
    return Result(out, (t["day"], t["day"]), warnings=w, facts=[(r["item"], r["item"], amount(r["difference"], r["unit"]) + (f" ({money(r['difference_gel'])})" if r["difference_gel"] is not None else "")) for r in rows[:15]] or [("სხვაობა", "Differences", "0")])


# ── use ──────────────────────────────────────────────────────────────────────
class UseArgs(Args):
    item: str = Field("", max_length=120, description="one item: also which dishes took it and its deliveries; empty = all items")
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 30 days")
    to_day: str | None = Field(None, pattern=DAY)
    sort: Literal["cost", "quantity"] = "cost"


async def goods_used(env: Env, a: UseArgs, user) -> Result:
    frm, to = period(env, a.from_day, a.to_day)
    ttl = 60 if to >= today(env) else 3600
    d = await cached(env, f"usage2:{frm}:{to}", ttl, False, lambda: fetch_usage(env, frm, to))
    how = "Use = what Syrve took out for the sold dishes by their recipes. It is the expected use, not a count, and write-offs are not in it."

    def one(i):
        return {"item": i["name"], "unit": i["unit"], "used": i["qty"], "cost": i["cost"], "average_a_day": rnd(i["qty"] / d["days"], 3) if d["days"] else None}

    if not a.item:
        rows = [one(i) for i in sorted(d["items"], key=lambda i: -i["cost" if a.sort == "cost" else "qty"])]
        return Result({"days_with_sales": d["days"], "cost_of_everything_used": d["total"], "items": len(rows), "list": rows[: ROWS // 2], "truncated": len(rows) > ROWS // 2}, (frm, to), warnings=[how],
                      facts=[("სულ დახარჯული საქონელი", "Goods used", money(d["total"])), *[(r["item"], r["item"], f"{amount(r['used'], r['unit'])} · {money(r['cost'])}") for r in rows[:12]]])
    it = one_item(d["items"], a.item)
    more = await usage_item(env, it["id"], await cached(env, f"usagedet2:{frm}:{to}", ttl, False, lambda: fetch_detail_data(env, frm, to)), frm, to)
    dishes = more["dishes"]
    out = {**one(it), "days_with_sales": d["days"], "dishes_that_took_it": [{"dish": x["name"], "quantity": x["qty"], "cost": x["cost"]} for x in dishes[:15]], "dishes": len(dishes),
           "deliveries": [{"date": x["day"], "waybill": x["num"], "supplier": x["supplier"], "quantity": x["qty"], "price": x["price"], "sum": x["sum"]} for x in more["restocks"][-10:]], "delivered_together": rnd(sum(x["qty"] for x in more["restocks"]), 3)}
    w = [how, *([f"Syrve did not give the {' and '.join(more['errors'])}."] if more["errors"] else [])]
    return Result(out, (frm, to), warnings=w, facts=[(it["name"], it["name"], f"{amount(it['qty'], it['unit'])} · {money(it['cost'])}"), *[(x["name"], x["name"], amount(x["qty"], it["unit"])) for x in dishes[:10]]])


# ── semi-finished goods ──────────────────────────────────────────────────────
class SemiArgs(Args):
    name: str = Field("", max_length=120, description="a sauce, a dough …; empty = all of them, the most expensive first")


async def semi_finished(env: Env, a: SemiArgs, user) -> Result:
    d = await build_semi(env)
    w = [f"Syrve did not give the {' and '.join(d['errors'])}, so some costs may be missing or old."] if d["errors"] else []

    def one(i):
        return {"name": i["name"], "unit": i["unit"], "cost_of_one": i.get("perUnit"), "cost_of_1_kg": i.get("perKg")}

    if not a.name:
        rows = sorted((one(i) for i in d["items"]), key=lambda r: -(r["cost_of_1_kg"] or 0))
        bare = [i["name"] for i in d["items"] if i.get("noRecipe")]
        return Result({"semi_finished_goods": len(rows), "without_a_recipe": bare[:20], "list": rows[:ROWS], "truncated": len(rows) > ROWS}, warnings=w, facts=[(r["name"], r["name"], money(r["cost_of_one"]) if r["cost_of_one"] is not None else "?") for r in rows[:20]])
    i = one_item(d["items"], a.name)
    if i.get("noRecipe"):
        raise NotFound(f"„{i['name']}“ has no recipe in Syrve")
    lines = sorted(({"ingredient": x["name"], "unit": x["unit"], "gross": x["gross"], "cost": x["cost"], "share_of_cost_percent": percent(x["cost"], i["cost"]) if x["cost"] is not None and i["cost"] else None, "cold_loss_percent": x["coldPct"], "heat_loss_percent": x["heatPct"], "made_here": x["semi"]} for x in i["lines"]), key=lambda x: -(x["cost"] or 0))
    out = {**one(i), "recipe_makes": f"{i['out']:g} {i['unit']}", "recipe_cost": i["cost"], "weight_before_kg": i["grossKg"], "weight_after_kg": i["outKg"], "ingredients_most_expensive_first": lines[:20]}
    if i.get("perUnit") and i.get("perKg") and abs(i["perKg"] - i["perUnit"]) > 0.05 * i["perUnit"] and i["unit"] == "კგ":
        w.append("The two costs differ because the recipe's ingredients do not weigh as much as the recipe says it makes: cost_of_one = recipe cost / what the recipe makes in Syrve, which is what dishes are charged; cost_of_1_kg = recipe cost / the weight of the ingredients after losses.")
    if i["cost"] is None:
        w.append("The cost price of at least one ingredient is unknown, so the full cost is unknown too.")
    return Result(out, warnings=w, facts=[(i["name"], i["name"], money(i["perUnit"]) if i["perUnit"] is not None else "?"), *[(x["ingredient"], x["ingredient"], money(x["cost"])) for x in lines[:10] if x["cost"] is not None]])


class CookArgs(Args):
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 14 days")
    to_day: str | None = Field(None, pattern=DAY)
    days: int = Field(3, ge=1, le=14, description="for how many coming days to compare the stock with the expected use")


async def kitchen_plan(env: Env, a: CookArgs, user) -> Result:
    """What was cooked, what expires first, and whether the cooked goods will be enough."""
    frm, to = period(env, a.from_day, a.to_day, 14)
    day, d = today(env), await stock.build_stock(env)
    tg = await mystorage.my_tg(env, frm, to, await stock.my_ctx(env))
    cooked = [i for i in d["items"] if (i["myParts"] or {}).get("semi")]
    left = sorted(({"item": i["name"], "unit": i["unit"], "in_stock": i["my"], "expires": i["myParts"]["exp"], "days_left": (date.fromisoformat(i["myParts"]["exp"]) - date.fromisoformat(day)).days} for i in cooked if i["myParts"]["exp"]), key=lambda r: r["expires"])
    batches = [{"item": c["itemName"] or c["name"], "date": c["at"][:10], "quantity": c.get("qty"), "unit": c["unit"], "cost": c["cost"], "expires": c["exp"]} for c in tg["cooks"]]
    use, weeks = await semi_use(env, [i["id"] for i in cooked], day)
    enough = []
    for i in cooked:
        u = use[i["id"]](a.days)
        enough.append({"item": i["name"], "unit": i["unit"], "in_stock": i["my"], "expected_use": rnd(u, 3), "missing": rnd(max(0, u - max(0, i["my"] or 0)), 3)})
    enough.sort(key=lambda r: -r["missing"])
    w = ["Only goods written in Telegram with „მოვამზადეთ:“ or counted in MyStorage are here. An expiry date needs a shelf life, which is typed in the Storage tab.",
         f"expected_use is an estimate for {a.days} days: the average of the same weekday over the last {weeks} weeks, by the recipes of the sold dishes."]
    if none := [i["name"] for i in cooked if not i["myParts"]["exp"] and (i["my"] or 0) > 0]:
        w.append("In stock, but without an expiry date: " + ", ".join(none[:10]))
    return Result({"expires_first": left[:15], "expected_use_for_days": a.days, "enough_or_not": enough[:20], "batches_cooked": len(batches), "cost_of_batches": gel(sum(b["cost"] or 0 for b in batches)), "batches": batches[:15], "truncated": len(batches) > 15},
                  (frm, to), warnings=w, facts=[(f"{r['item']}: ვადა", f"{r['item']}: expires", ".".join(reversed(r["expires"].split("-")))) for r in left[:10]] or [("მოახლოებული ვადა", "Expiry dates known", "0")])


async def semi_use(env: Env, ids: list[str], day: str):
    """Syrve writes off the raw goods; what a sold dish takes of a semi-finished good is worked out from the recipes. → {id: days → amount}, weeks known"""
    weeks = 8
    out = await mystorage.range_out(env, mystorage.add_days(day, -7 * weeks), mystorage.add_days(day, -1))
    base = await menu.load_base(env, False)
    per: dict[str, dict[str, float]] = {i: {} for i in ids}  # of one portion

    def takes(pid: str, q: float, want: str, depth: int = 0) -> float:
        c = base["charts"].get(pid)
        if not c or depth > 6:
            return 0
        return sum(q * x[1] / (c["out"] or 1) if x[0] == want else takes(x[0], q * x[1] / (c["out"] or 1), want, depth + 1) for x in c["items"])

    for sold in out["dish"].values():
        for pid in sold:
            for i in ids:
                if pid not in per[i]:
                    per[i][pid] = takes(pid, 1, i)
    days = {i: {d: [sum(n * per[i][p] for p, n in sold.items()), 0] for d, sold in out["dish"].items()} for i in ids}
    first = min(out["dish"], default=day)
    known = max(1, min(weeks, -(-(date.fromisoformat(day) - date.fromisoformat(first)).days // 7)))
    return {i: (lambda n, i=i: expected_use(days[i], day, n, known)) for i in ids}, known


USE = ("ვნახულობ საქონლის ხარჯს…", "Looking at the goods used…")
TOOLS = [
    Tool("stock_levels", "How much is in stock now: Syrve's count and MyStorage's side by side, the difference, the minimum. Can show only what is at the minimum, at zero, or where the two counts differ.", LevelArgs, stock_levels,
         "pricecheck.storage", ("ვნახულობ ნაშთებს…", "Looking at the stock…"), "manager", STOCK_KEYS),
    Tool("stock_item", "One item in MyStorage: what came in (waybills, bazaar, cooked) and went out (sold, written off, hand edits) in a period. Use it to explain why a stock is as it is.", ItemArgs, stock_item,
         "pricecheck.storage.my", ("ვნახულობ პროდუქტის მოძრაობას…", "Looking at the item's movements…"), "manager", STOCK_KEYS),
    Tool("stocktake_differences", "What the newest (or another) stocktake found: counted against expected, the difference in units and GEL.", TakeArgs, stocktake_differences,
         "pricecheck.storage.history", ("ვნახულობ ინვენტარიზაციას…", "Looking at the stocktake…"), "manager", (mystorage.TAKES_KEY, *STOCK_KEYS)),
    Tool("goods_used", "Goods used by the sold dishes in a period, by recipe: quantity, cost, average a day; for one item also the dishes that took it and its deliveries.", UseArgs, goods_used, "pricecheck.report", USE, "manager"),
    Tool("semi_finished", "Semi-finished goods made here (dough, sauces): the recipe, losses, cost of one unit and of 1 kg.", SemiArgs, semi_finished, "pricecheck.semi",
         ("ვნახულობ ნახევარფაბრიკატებს…", "Looking at the semi-finished goods…"), "manager"),
    Tool("kitchen_plan", "What was cooked, what expires first, and whether the cooked goods are enough for the coming days.", CookArgs, kitchen_plan, "pricecheck.storage.cooks",
         ("ვნახულობ მომზადებულს და ვადებს…", "Looking at what was cooked and expiry dates…"), "manager", (*STOCK_KEYS, mystorage.SHELF_KEY)),
]
