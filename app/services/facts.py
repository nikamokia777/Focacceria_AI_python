"""Sales, dishes and write-offs day by day, read from Syrve for the assistant's own calculations (app/ai/tools/analysis.py).

The same reports and filters as the pages use (deleted orders are left out, „მარკეტინგი" is not a sale), only not added up yet. Nothing is written to Syrve.
Rows are short lists, because a year of them is kept in the storage for a few minutes.
"""

from app.core.env import Env
from app.core.js import js_str, num, to_num
from app.integrations.syrve import with_syrve
from app.services import menu
from app.services.apps import app_of
from app.services.syrve_reports import cached, is_marketing, local_date, syrve_live, writeoff_acts

KEEP = 900  # seconds


def channel(pay: str) -> str:
    return app_of(pay) or "restaurant"


async def fetch_sales(env: Env, frm: str, to: str, hours: bool = True) -> dict:
    """[day, hour, payment type, channel, sum, orders]"""
    async def work(get, post):
        rows = await menu.olap(post, ["OpenDate.Typed", *(["HourOpen"] if hours else []), "PayTypes"], ["DishDiscountSumInt", "UniqOrderId.OrdersCount"], menu.sales_filters(frm, to))
        return {"rows": [[js_str(r.get("OpenDate.Typed") or "")[:10], to_num(r["HourOpen"]) if r.get("HourOpen") not in (None, "") else None, p, channel(p), num(r.get("DishDiscountSumInt")),
                          num(r.get("UniqOrderId.OrdersCount"))] for r in rows if not is_marketing(p := js_str(r.get("PayTypes") or "—"))]}

    return await with_syrve(env, work)


async def fetch_pays(env: Env, frm: str, to: str) -> dict:
    """The same without the hours: a year is about ten times shorter, so Syrve answers sooner."""
    return await fetch_sales(env, frm, to, hours=False)


async def fetch_days(env: Env, frm: str, to: str) -> dict:
    """[day, sales, orders]: each order once, as on the page „შემოსავალი ახლა"."""
    r = await syrve_live(env, frm, to)
    if r.get("source") == "cashshifts":
        raise RuntimeError("Syrve gave no sales by day")
    days = [[x["day"], x.get("net", x["sum"]), x.get("orders")] for x in r["byDay"]]
    return {"rows": days if frm != to else [[frm, r["total"], r["orders"]]]}


async def fetch_dishes(env: Env, frm: str, to: str) -> dict:
    """[day, dish id, name, channel, portions, sum paid]"""
    async def work(get, post):
        rows = await menu.olap(post, ["OpenDate.Typed", "DishId", "DishName", "PayTypes"], ["DishAmountInt", "DishDiscountSumInt"], menu.sales_filters(frm, to))
        by: dict = {}
        for r in rows:
            p = js_str(r.get("PayTypes") or "—")
            if is_marketing(p):
                continue
            x = by.setdefault((js_str(r.get("OpenDate.Typed") or "")[:10], js_str(r.get("DishId") or "").lower(), js_str(r.get("DishName") or "?"), channel(p)), [0, 0])
            x[0] += num(r.get("DishAmountInt"))
            x[1] += num(r.get("DishDiscountSumInt"))
        return {"rows": [[*k, *v] for k, v in by.items()]}

    return await with_syrve(env, work)


async def fetch_writeoffs(env: Env, frm: str, to: str) -> dict:
    """[day, kind, product id, amount, cost]"""
    async def work(get, post):
        docs = (await writeoff_acts(get, post, frm, to))["docs"]
        return {"rows": [[d["at"][:10], d["kind"], i["p"], i["amount"], i["sum"]] for d in docs for i in d["items"]]}

    return await with_syrve(env, work)


async def fetch_cancelled(env: Env, frm: str, to: str) -> dict:
    """[day, dish name, portions, menu price] of deleted orders: everything the other reports leave out."""
    async def work(get, post):
        left_out = {"OrderDeleted": {"filterType": "ExcludeValues", "values": ["NOT_DELETED"]}}
        rows = await menu.olap(post, ["OpenDate.Typed", "DishName"], ["DishAmountInt", "DishSumInt"], menu.sales_filters(frm, to, left_out))
        return {"rows": [[js_str(r.get("OpenDate.Typed") or "")[:10], js_str(r.get("DishName") or "?"), num(r.get("DishAmountInt")), num(r.get("DishSumInt"))] for r in rows]}

    return await with_syrve(env, work)


async def rows(env: Env, what: str, frm: str, to: str) -> list:
    """what: sales, pays, days, dishes, writeoffs or cancelled. Kept for a few minutes, so the next question about the same days is quick."""
    fetch = {"sales": fetch_sales, "pays": fetch_pays, "days": fetch_days, "dishes": fetch_dishes, "writeoffs": fetch_writeoffs, "cancelled": fetch_cancelled}[what]
    d = await cached(env, f"facts-{what}:{frm}:{to}", 120 if frm == to == local_date(env) else KEEP, False, lambda: fetch(env, frm, to))
    return d["rows"]
