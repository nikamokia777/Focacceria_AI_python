"""Buying: agreed prices, prices on waybills, the shopping list, the bazaar, and what to order. The same data as PriceCheck's tabs.

Nothing here goes to Telegram and nothing is written, except what the pages keep too: the saved copy of a Syrve or rs.ge answer.
"""

import math
import re
from collections import defaultdict
from datetime import date
from typing import Literal

from pydantic import Field

from app.ai.tools import ROWS, Args, NotFound, Result, Tool, closest, gel, money, percent
from app.core.clock import today
from app.core.env import Env
from app.core.js import rnd, to_num
from app.services import mystorage, stock, store, waybills
from app.services.stockrs import NET_FAM, fam_of, prods_of
from app.services.syrve_reports import add_days
from app.services.telegram import compare_goods, find_base

DAY = r"^20\d\d-\d\d-\d\d$"
DAYS = 30
WEEKS = 8  # the expected use is the average of the same weekday over so many weeks
LABEL = {"kg": "კგ", "l": "ლ", "pc": "ცალი"}
STATE = {"approved": "approved: accepted with this price", "rejected": "rejected, still open in the Mistakes tab", "resolved": "rejected and then settled with the supplier"}
STOCK_KEYS = (stock.CFG_KEY, store.PRICES_KEY, mystorage.STATE_KEY, mystorage.TG_KEY, store.LOG_KEY)


def period(env: Env, frm: str | None, to: str | None, days: int = DAYS) -> tuple[str, str]:
    to = min(to or today(env), today(env))
    frm = frm or add_days(to, -(days - 1))
    if frm > to:
        raise NotFound("from_day is after to_day, or it is in the future")
    return frm, to


# ── products and their packages ──────────────────────────────────────────────
def size_of(p: dict) -> tuple[str, float] | None:
    """What one priced package holds: ("kg", 2.5). From the typed net size, else from a size like "1 კგ"; None when neither says it."""
    if (p.get("netSize") or 0) > 0 and p.get("netUnit") in NET_FAM:
        return NET_FAM[p["netUnit"]], p["netSize"]
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)?\s*([^\W\d_]+\.?)\s*", p.get("unit") or "")
    u = mystorage.unit_of(m[2].rstrip(".")) if m else None
    return (u["fam"], (to_num((m[1] or "1").replace(",", ".")) or 1) * u["f"]) if u and u["fam"] else None


def in_family(qty: float, unit: str, p: dict, fam: str) -> float | None:
    """An ordered amount ("3 კგ", or 3 packages) in kg, litres or pieces; None when that can't be told."""
    u, size = mystorage.unit_of(unit), size_of(p)
    if u and u["fam"] == fam:
        return qty * u["f"]
    if (not u or u["fam"] == "pc") and size and size[0] == fam:
        return qty * size[1]
    return qty if not u and fam == "pc" else None


def pick(products: list[dict], name: str, supplier: str = "") -> dict:
    """The one product a person means. Raises NotFound with the names to choose from."""
    hits = [p for p in products if p["name"].strip().lower() == name.strip().lower()]
    if not hits:
        near = set(closest(name, [n for p in products for n in (p["name"], p.get("nameRs") or "") if n]))
        hits = [p for p in products if p["name"] in near or p.get("nameRs") in near]
    if supplier:
        near = set(closest(supplier, [p["supplier"] for p in products if p.get("supplier")]))
        hits = [p for p in hits if p.get("supplier") in near]
    if not hits:
        raise NotFound(f"no product like „{name}“{f' from „{supplier}“' if supplier else ''} in the Products and Bazaar lists")
    if len(hits) > 1:
        raise NotFound("several products fit, ask which one is meant: " + "; ".join(f"{p['name']} ({p.get('supplier') or 'no supplier'})" for p in hits[:15]))
    return hits[0]


class PriceArgs(Args):
    product: str = Field("", max_length=120, description="a product or a kind of product in any spelling, e.g. მოცარელა; empty = all")
    supplier: str = Field("", max_length=100)
    kind: Literal["all", "distributor", "bazaar"] = "all"
    limit: int = Field(15, ge=1, le=ROWS)


async def agreed_prices(env: Env, a: PriceArgs, user) -> Result:
    products = await store.load_base_prices(env)
    rows = [p for p in products if a.kind in ("all", p.get("type"))]
    if a.supplier:
        near = set(closest(a.supplier, sorted({p["supplier"] for p in rows if p.get("supplier")})))
        if not near:
            raise NotFound("no such supplier in the list. The suppliers are: " + ", ".join(sorted({p["supplier"] for p in rows if p.get("supplier")})[:60]))
        rows = [p for p in rows if p.get("supplier") in near]
    if a.product:
        near = set(closest(a.product, [n for p in rows for n in (p["name"], p.get("nameRs") or "", p.get("category") or "") if n]))
        rows = [p for p in rows if near & {p["name"], p.get("nameRs"), p.get("category")}]
        if not rows:
            raise NotFound(f"no product like „{a.product}“ here. The products are: " + ", ".join(sorted({p["name"] for p in products if a.kind in ("all", p.get("type"))})[:70]))

    def one(p):
        size = size_of(p)
        per = rnd(p["basePrice"] / size[1], 2) if size and p["basePrice"] else None
        return {"product": p["name"], "supplier": p.get("supplier") or None, "bought_at": "the bazaar" if p.get("type") == "bazaar" else "a distributor", "agreed_price": p["basePrice"] or None,
                "package": p.get("unit") or None, "price_of_one": {"unit": LABEL[size[0]], "gel": per} if per else None,
                **({"is_a_second_choice": True} if p.get("isAlt") else {}), **({"other_supplier": p["altSupplier"]} if p.get("altSupplier") else {}), **({"comment": p["comment"][:120]} if p.get("comment") else {})}

    out = sorted((one(p) for p in rows), key=lambda r: (r["price_of_one"] is None, r["price_of_one"]["gel"] if r["price_of_one"] else 0, r["product"]) if a.product else (r["supplier"] or "", r["product"]))
    w = []
    if a.product and len(out) > 1:
        w.append("Compare suppliers only by price_of_one with the same unit. Where it is null, the package's size isn't written in the Products tab and the price can't be compared.")
    if no := sum(1 for r in out if not r["agreed_price"]):
        w.append(f"{no} of them have no agreed price in the app.")
    return Result({"products": len(out), "list": out[: a.limit], "truncated": len(out) > a.limit}, warnings=w,
                  facts=[(f"{r['product']} · {r['supplier'] or '—'}",) * 2 + (money(r["agreed_price"]) if r["agreed_price"] else "?",) for r in out[: a.limit]])


# ── prices on waybills, compared with the agreed ones ────────────────────────
def _day(r: dict) -> str:
    return (r.get("date") or r.get("createdAt") or "")[:10]


async def _checked(env: Env, supplier: str = "") -> list[dict]:
    """Waybills checked through the bot, newest first, each number once: a corrected one takes the place of the rejected one."""
    seen, out = set(), []
    for r in await store.load_log(env):
        n = mystorage.waybill_number(r.get("number"))
        if r.get("kind") != "waybill" or r.get("status") not in STATE or n and n in seen:
            continue
        seen.add(n)
        out.append(r)
    if supplier:
        names = sorted({r["seller"] for r in out if r.get("seller")})
        near = set(closest(supplier, names))
        if not near:
            raise NotFound("no checked waybill from such a supplier. There are waybills from: " + ", ".join(names[:40]))
        out = [r for r in out if r.get("seller") in near]
    return out


class WrongArgs(Args):
    supplier: str = Field("", max_length=100)
    product: str = Field("", max_length=120)
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 30 days")
    to_day: str | None = Field(None, pattern=DAY)
    only_open: bool = Field(False, description="only waybills that were rejected and are not settled yet")


async def wrong_prices(env: Env, a: WrongArgs, user) -> Result:
    frm, to = period(env, a.from_day, a.to_day)
    recs = [r for r in await _checked(env, a.supplier) if frm <= _day(r) <= to and (not a.only_open or r["status"] == "rejected")]
    rows, no_price = [], set()
    for r in recs:
        for x in r.get("rows") or []:
            if x.get("s") in ("unknown", "noprice"):
                no_price.add(x.get("n") or "?")
            if x.get("s") not in ("high", "low") or not x.get("b"):
                continue
            d = x["p"] - x["b"]
            rows.append({"product": x.get("n") or "?", "supplier": r.get("seller") or "?", "waybill": r.get("number"), "date": _day(r), "agreed_price": rnd(x["b"], 2), "charged_price": rnd(x["p"], 2),
                         "quantity": rnd(x.get("q") or 0, 3), "unit": x.get("u") or "", "difference_for_one": rnd(d, 2), "difference_percent": percent(d, x["b"]), "difference_gel": gel(d * (x.get("q") or 0)),
                         "waybill_state": STATE[r["status"]], **({"comment": r["comment"][:200]} if r.get("comment") else {}), "_s": r["status"]})
    if a.product:
        near = set(closest(a.product, sorted({r["product"] for r in rows})))
        rows = [r for r in rows if r["product"] in near]
    rows.sort(key=lambda r: -abs(r["difference_gel"]))
    by: dict[str, float] = defaultdict(float)
    for r in rows:
        by[r["supplier"]] += max(0, r["difference_gel"])
    higher = [r for r in rows if r["difference_gel"] > 0]
    out = {"waybills_checked": len(recs), "wrong_prices": len(rows),
           "charged_more_gel": {"on_approved_waybills": gel(sum(r["difference_gel"] for r in higher if r["_s"] == "approved")),
                                "on_rejected_waybills_not_settled": gel(sum(r["difference_gel"] for r in higher if r["_s"] == "rejected")),
                                "on_settled_waybills": gel(sum(r["difference_gel"] for r in higher if r["_s"] == "resolved"))},
           "charged_less_gel": gel(-sum(r["difference_gel"] for r in rows if r["difference_gel"] < 0)),
           "charged_more_by_supplier": [{"supplier": s, "gel": gel(v)} for s, v in sorted(by.items(), key=lambda x: -x[1]) if v][:ROWS],
           "list": [{k: v for k, v in r.items() if k != "_s"} for r in rows[:ROWS]], "truncated": len(rows) > ROWS}
    w = ["Only waybills that were checked through the Telegram bot are compared. The agreed price is the one on the day of the check."]
    if no_price:
        w.append(f"{len(no_price)} products on these waybills have no agreed price in the app, so they couldn't be checked: {', '.join(sorted(no_price)[:8])}")
    return Result(out, (frm, to), warnings=w, facts=[(f"{r['product']} · {r['supplier']}",) * 2 + (f"{money(r['agreed_price'])} → {money(r['charged_price'])} ({money(r['difference_gel'])})",) for r in rows[:12]]
                  or [("შემოწმებული ზედნადებები", "Checked waybills", str(len(recs)))])


class TrendArgs(Args):
    product: str = Field("", max_length=120, description="empty = every product bought in the period, the biggest change first")
    supplier: str = Field("", max_length=100)
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 90 days")
    to_day: str | None = Field(None, pattern=DAY)


async def price_changes(env: Env, a: TrendArgs, user) -> Result:
    """The prices really paid, one after another: approved waybills and bazaar purchases."""
    frm, to = period(env, a.from_day, a.to_day, 90)
    products, memo = await store.load_base_prices(env), {}
    paid: dict[tuple, list] = defaultdict(list)
    for r in await _checked(env, a.supplier):
        if r["status"] != "approved" or not frm <= _day(r) <= to:
            continue
        for x in r.get("rows") or []:
            k = (x.get("c"), x.get("n"))
            if k not in memo:
                memo[k] = find_base(products, {"code": x.get("c"), "name": x.get("n")})
            p = memo[k]
            if x.get("p"):
                paid[(p["name"] if p else x.get("n") or "?", r.get("seller") or "?", x.get("u") or "")].append({"date": _day(r), "price": rnd(x["p"], 2), "quantity": rnd(x.get("q") or 0, 3), "waybill": r.get("number")})
    if not a.supplier:
        for b in await _buys(env, frm, to):
            if b["unit_price"]:
                paid[(b["item"], "the bazaar", b["unit"])].append({"date": b["date"], "price": b["unit_price"], "quantity": b["quantity"]})
    if a.product:
        names = sorted({k[0] for k in paid})
        near = set(closest(a.product, names))
        paid = {k: v for k, v in paid.items() if k[0] in near}
        if names and not paid:
            raise NotFound(f"nothing like „{a.product}“ was bought in these days. Bought were: " + ", ".join(names[:60]))
    if not paid:
        raise NotFound("nothing was bought in these days through checked waybills or the bazaar messages")
    rows = []
    for (name, seller, unit), lst in paid.items():
        lst.sort(key=lambda x: x["date"])
        first, last = lst[0], lst[-1]
        rows.append({"product": name, "from": seller, "unit": unit, "times_bought": len(lst), "first_price": first["price"], "first_date": first["date"], "last_price": last["price"], "last_date": last["date"],
                     "change_gel": rnd(last["price"] - first["price"], 2), "change_percent": percent(last["price"] - first["price"], first["price"]), "lowest": min(x["price"] for x in lst), "highest": max(x["price"] for x in lst),
                     **({"purchases": lst[-12:]} if a.product and len(paid) <= 4 else {})})
    rows.sort(key=lambda r: -abs(r["change_percent"] or 0))
    moved = [r for r in rows if r["change_gel"]]
    return Result({"products": len(rows), "became_dearer": sum(r["change_gel"] > 0 for r in rows), "became_cheaper": sum(r["change_gel"] < 0 for r in rows), "same_price": len(rows) - len(moved),
                   "list": rows[: ROWS // 2], "truncated": len(rows) > ROWS // 2}, (frm, to), warnings=["Prices are from waybills approved through the Telegram bot and from bazaar messages; other purchases are not here."],
                  facts=[(f"{r['product']} · {'ბაზარი' if r['from'] == 'the bazaar' else r['from']}", f"{r['product']} · {r['from']}", f"{money(r['first_price'])} → {money(r['last_price'])}") for r in rows[:12]])


class GoodsArgs(Args):
    waybill: str = Field(min_length=4, max_length=30, description="the waybill's number")


async def waybill_goods(env: Env, a: GoodsArgs, user) -> Result:
    n = mystorage.waybill_number(a.waybill)
    r = next((r for r in await _checked(env) if mystorage.waybill_number(r.get("number")) == n), None)
    if r:
        rows = [{"product": x.get("n"), "quantity": rnd(x.get("q") or 0, 3), "unit": x.get("u") or "", "price": rnd(x.get("p") or 0, 2), "agreed_price": rnd(x["b"], 2) if x.get("b") else None,
                 "sum": gel((x.get("p") or 0) * (x.get("q") or 0))} for x in r.get("rows") or []]
        out = {"waybill": r.get("number"), "supplier": r.get("seller"), "date": _day(r), "total": to_num(r.get("total")), "state": STATE[r["status"]], **({"comment": r["comment"][:200]} if r.get("comment") else {})}
    else:
        g = await waybills.waybill_goods(env, a.waybill, None)  # read from rs.ge once, as the Debts tab does
        if not g:
            raise NotFound("rs.ge has no waybill with this number")
        rows = [{"product": x["name"], "quantity": rnd(x["quantity"] or 0, 3), "unit": x["unit"], "price": rnd(x["price"] or 0, 2), "agreed_price": x["basePrice"], "sum": x["sum"]}
                for x in compare_goods([{"name": n_, "quantity": q, "unit": u, "price": p, "sum": s} for n_, q, u, p, s in g["lines"]], await store.load_base_prices(env))]
        out = {"waybill": a.waybill, "total": gel(g["amount"]), "state": "not checked through the bot"}
    return Result({**out, "products": len(rows), "list": rows[:ROWS], "truncated": len(rows) > ROWS}, facts=[(x["product"], x["product"], f"{x['quantity']} {x['unit']} × {money(x['price'])}") for x in rows[:15]])


# ── the shopping list ────────────────────────────────────────────────────────
class NoArgs(Args):
    pass


async def current_order(env: Env, a: NoArgs, user) -> Result:
    order, products = await store.load_order(env), {p["id"]: p for p in await store.load_base_prices(env)}
    rows = []
    for it in order["items"]:
        p = products.get(it.get("productId")) or {}
        rows.append({"product": p.get("name") or "a deleted product", "supplier": p.get("supplier") or None, "quantity": it.get("qty"), "unit": it.get("unit") or "", "state": "sent to the supplier" if it.get("status") == "sent" else "not sent yet",
                     "added_on": (it.get("addedAt") or "")[:10], **({"sent_on": it["sentAt"][:10]} if it.get("sentAt") else {}), "price": p.get("basePrice") or None, "sum": gel((p.get("basePrice") or 0) * (it.get("qty") or 0)),
                     **({"comment": it["comment"]} if it.get("comment") else {})})
    rows.sort(key=lambda r: (r["supplier"] or "", r["product"]))
    by: dict[str, list] = defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["supplier"] or "no supplier"][0] += 1
        by[r["supplier"] or "no supplier"][1] += r["sum"]
    out = {"products": len(rows), "not_sent": sum(r["state"] == "not sent yet" for r in rows), "sum_by_agreed_prices": gel(sum(r["sum"] for r in rows)),
           "by_supplier": [{"supplier": s, "products": n, "sum": gel(v)} for s, (n, v) in by.items()][:ROWS], "list": rows[:ROWS], "truncated": len(rows) > ROWS}
    w = [f"{n} products have no agreed price and are not in the sum."] if (n := sum(not r["price"] for r in rows)) else []
    return Result(out, warnings=w, facts=[(r["product"], r["product"], f"{r['quantity']} {r['unit']}".strip()) for r in rows[:25]] or [("შეკვეთაში პროდუქტი", "Products in the order", "0")])


# ── the bazaar ───────────────────────────────────────────────────────────────
async def _buys(env: Env, frm: str, to: str) -> list[dict]:
    """Bazaar purchases written in Telegram. Without the names of the people who wrote them."""
    tg, syrve = await mystorage.load_tg(env), await _items_or_none(env)
    names = {i: (n, u) for i, n, u, *_ in syrve}
    out = []
    for b in tg["buys"]:
        if frm <= b["at"][:10] <= to:
            name, unit = names.get(b.get("item")) or (b.get("name") or "?", b.get("rawUnit") or "")
            q = b["qty"] if b.get("qty") is not None else b.get("rawQty")
            out.append({"item": name, "date": b["at"][:10], "quantity": q, "unit": unit, "paid": b.get("total"), "unit_price": rnd(b["total"] / q, 2) if q and b.get("total") else None})
    return sorted(out, key=lambda b: b["date"], reverse=True)


async def _items_or_none(env: Env) -> list:
    try:
        return (await stock.syrve_stock(env))["products"]
    except Exception:  # noqa: BLE001 — then the names stand as they were written in Telegram
        return []


class BuyArgs(Args):
    product: str = Field("", max_length=120)
    from_day: str | None = Field(None, pattern=DAY, description="empty = the last 30 days")
    to_day: str | None = Field(None, pattern=DAY)


async def bazaar_purchases(env: Env, a: BuyArgs, user) -> Result:
    frm, to = period(env, a.from_day, a.to_day)
    n = (date.fromisoformat(to) - date.fromisoformat(frm)).days + 1
    both = await _buys(env, add_days(frm, -n), to)
    if a.product:
        near = set(closest(a.product, sorted({b["item"] for b in both})))
        both = [b for b in both if b["item"] in near]
    now, before = [b for b in both if b["date"] >= frm], [b for b in both if b["date"] < frm]

    def average(rows, item):
        rows = [b for b in rows if b["item"] == item and b["unit_price"]]
        q = sum(b["quantity"] for b in rows)
        return rnd(sum(b["paid"] for b in rows) / q, 2) if q else None

    by = []
    for item in dict.fromkeys(b["item"] for b in now):
        mine = [b for b in now if b["item"] == item]
        x, y = average(now, item), average(before, item)
        by.append({"product": item, "unit": mine[0]["unit"], "times": len(mine), "quantity": rnd(sum(b["quantity"] or 0 for b in mine), 3), "paid": gel(sum(b["paid"] or 0 for b in mine)), "average_price": x,
                   "average_price_in_the_days_before": y, "change_percent": percent(x - y, y) if x and y else None})
    by.sort(key=lambda r: -r["paid"])
    w = [f"{k} purchases were written without a price."] if (k := sum(b["paid"] is None for b in now)) else []
    return Result({"purchases": len(now), "paid_together": gel(sum(b["paid"] or 0 for b in now)), "paid_in_the_days_before": gel(sum(b["paid"] or 0 for b in before)), "days_before": f"{add_days(frm, -n)} to {add_days(frm, -1)}",
                   "by_product": by[:ROWS], "last_purchases": now[:10], "truncated": len(by) > ROWS}, (frm, to), warnings=["Only purchases written in the Telegram group with „მივიღეთ:“ are here.", *w],
                  facts=[("ბაზარში დახარჯული", "Spent at the bazaar", money(sum(b["paid"] or 0 for b in now))), *[(r["product"], r["product"], money(r["paid"])) for r in by[:12]]])


# ── what to order ────────────────────────────────────────────────────────────
def expected_use(days: dict, day: str, ahead: int, weeks: int) -> float:
    """The average of the same weekday over the last weeks, added up for the coming days (today is not counted: it isn't over)."""
    total = 0
    for k in range(ahead):
        back = [add_days(day, k % 7 - 7 * w) for w in range(1, weeks + 1)]
        total += sum((days.get(d) or [0, 0])[0] for d in back) / weeks
    return total


class SuggestArgs(Args):
    product: str = Field("", max_length=120, description="a product or stock item; empty = everything that has to be ordered")
    supplier: str = Field("", max_length=100)
    days: int = Field(7, ge=1, le=21, description="for how many days the goods must last")


async def order_suggestion(env: Env, a: SuggestArgs, user) -> Result:
    day = today(env)
    data = await stock.build_stock(env)  # reads only: the alarms are posted by the page and the timer
    out = await mystorage.range_out(env, add_days(day, -7 * WEEKS), add_days(day, -1))
    order, products, cfg = await store.load_order(env), {p["id"]: p for p in await store.load_base_prices(env)}, await stock.load_cfg(env)
    used_days = [d for days in out["by"].values() for d in days]
    if not used_days:
        raise NotFound("Syrve has no use of goods in the last weeks, so the expected use is unknown")
    weeks = min(WEEKS, math.ceil((date.fromisoformat(day) - date.fromisoformat(min(used_days))).days / 7))
    rows, unlinked, below_zero, unclear = [], [], [], []
    for it in data["items"]:
        use = expected_use(out["by"].get(it["id"]) or {}, day, a.days, weeks)
        if use <= 0 and it["min"] is None:
            continue
        ids = dict.fromkeys([to_num(x) for x in prods_of(it["id"], cfg["items"].get(it["id"]))] + ([it["link"]["id"]] if it["link"] else []))
        mine = [products[i] for i in ids if i in products]
        fam, ordered = fam_of(it["unit"]), 0
        for x in order["items"]:
            if x.get("productId") in ids and x.get("productId") in products:
                q = in_family(x.get("qty") or 0, x.get("unit") or "", products[x["productId"]], fam)
                ordered += q or 0
                if q is None:
                    unclear.append(products[x["productId"]]["name"])
        have = it["live"] or 0
        need = rnd(max(0, use + (it["min"] or 0) - max(0, have) - ordered), 3)
        p = next((x for x in mine if not x.get("isAlt")), mine[0] if mine else None)
        size = size_of(p) if p else None
        packs = math.ceil(need / size[1] - 1e-9) if size and size[0] == fam and need else None
        rows.append({"item": it["name"], "unit": it["unit"], "in_stock": have, "counted_by": "MyStorage" if it["myParts"] else "Syrve", "minimum": it["min"], "expected_use": rnd(use, 3), "already_ordered": rnd(ordered, 3), "to_order": need,
                     "lasts_days": rnd(max(0, have) / (use / a.days), 1) if use > 0 else None, "product": p["name"] if p else None, "supplier": (p.get("supplier") or None) if p else None,
                     **({"packages": packs, "package": f"{size[1]:g} {LABEL[size[0]]}", "cost_by_agreed_price": gel(packs * p["basePrice"]) if p["basePrice"] else None} if packs else {})})
        if need and not p:
            unlinked.append(it["name"])
        if have < 0:
            below_zero.append(it["name"])
    if a.product:
        near = set(closest(a.product, [n for r in rows for n in (r["item"], r["product"] or "") if n]))
        rows = [r for r in rows if near & {r["item"], r["product"]}]
    if a.supplier:
        near = set(closest(a.supplier, sorted({r["supplier"] for r in rows if r["supplier"]})))
        rows = [r for r in rows if r["supplier"] in near]
    if (a.product or a.supplier) and not rows:
        raise NotFound("no stock item like this is used or has a minimum")
    if not a.product:
        rows = [r for r in rows if r["to_order"]]
    rows.sort(key=lambda r: (r["to_order"] == 0, r["lasts_days"] if r["lasts_days"] is not None else 999))
    names = {r["item"] for r in rows[:ROWS]}
    w = [f"The expected use is an estimate: the average of the same weekday over the last {weeks} weeks in Syrve. to_order = expected use + minimum − in stock − already ordered."]
    if bad := [n for n in below_zero if n in names]:
        w.append("The count is below zero, so it is wrong and was taken as 0; count these first: " + ", ".join(bad[:8]))
    if bad := [n for n in unlinked if n in names]:
        w.append("Not linked to a product with a supplier in the Storage tab: " + ", ".join(bad[:8]))
    if unclear:
        w.append("The ordered amount couldn't be converted and is not counted: " + ", ".join(dict.fromkeys(unclear)))
    if (data["my"] or {}).get("error"):
        w.append("MyStorage could not be fully counted now.")
    cost = [r["cost_by_agreed_price"] for r in rows if r.get("cost_by_agreed_price")]
    return Result({"for_days": a.days, "items_to_order": sum(r["to_order"] > 0 for r in rows), "cost_of_the_ones_with_a_known_price_and_package": gel(sum(cost)) if cost else None, "list": rows[:ROWS], "truncated": len(rows) > ROWS},
                  (day, add_days(day, a.days - 1)), warnings=w, facts=[(r["item"], r["item"], f"{r['to_order']} {r['unit']}") for r in rows[:20]] or [("შესაკვეთი", "To order", "0")])


ORDER = (store.ORDER_KEY, store.PRICES_KEY)
TOOLS = [
    Tool("agreed_prices", "Agreed prices of products from the Products and Bazaar lists: supplier, price, package, price of 1 kg / litre / piece. Use it to compare suppliers or to see what a supplier sells us.", PriceArgs, agreed_prices,
         "pricecheck.products", ("ვნახულობ შეთანხმებულ ფასებს…", "Looking at the agreed prices…"), "manager", (store.PRICES_KEY,)),
    Tool("wrong_prices", "Prices on checked waybills that differ from the agreed ones: product, supplier, both prices, quantity, difference in GEL, waybill number and state, with totals by supplier.", WrongArgs, wrong_prices,
         "pricecheck.mistakes", ("ვადარებ ზედნადებების ფასებს…", "Comparing the prices on waybills…"), "manager", (store.LOG_KEY,)),
    Tool("price_changes", "How the prices really paid changed over time, by product: first and last price, change, lowest and highest; with a product also its purchases.", TrendArgs, price_changes,
         "pricecheck.history", ("ვნახულობ ფასების ცვლილებას…", "Looking at how prices changed…"), "manager", (store.LOG_KEY, store.PRICES_KEY, mystorage.TG_KEY)),
    Tool("waybill_goods", "What stands on one waybill: products, quantities, prices and the agreed prices. Needs the waybill's number.", GoodsArgs, waybill_goods,
         "pricecheck.history", ("ვხსნი ზედნადებს…", "Opening the waybill…"), "manager", (store.LOG_KEY, store.PRICES_KEY)),
    Tool("current_order", "The shopping list now: products, quantities, suppliers, what was sent and what wasn't, the sum by agreed prices.", NoArgs, current_order,
         "pricecheck.orders", ("ვნახულობ შეკვეთას…", "Looking at the order…"), "manager", ORDER),
    Tool("bazaar_purchases", "What was bought at the bazaar in a period, by product: quantity, money, average price, and the same for the days before.", BuyArgs, bazaar_purchases,
         "pricecheck.storage.buys", ("ვნახულობ ბაზრის შესყიდვებს…", "Looking at the bazaar purchases…"), "manager", (mystorage.TG_KEY,)),
    Tool("order_suggestion", "What has to be ordered and how much, for a number of days: in stock, minimum, expected use, already ordered, amount to order, package, supplier.", SuggestArgs, order_suggestion,
         "pricecheck.orders", ("ვითვლი, რა არის შესაკვეთი…", "Working out what to order…"), "manager", (*STOCK_KEYS, store.ORDER_KEY)),
]
