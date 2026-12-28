"""What Marketing needs in numbers: ratings, what an offer costs, and who decides about a budget. All texts it writes are drafts; nothing is sent or posted."""

import math

from pydantic import Field

from app.ai.tools import Args, NotFound, Result, Tool, closest, gel, money
from app.ai.tools.menu import _period, _warnings, full_menu
from app.core.clock import today
from app.core.env import Env
from app.core.js import rnd, to_num
from app.services.company import KEY as COMPANY
from app.services.company import load_company

APPS = {"wolt": "Wolt", "glovo": "Glovo", "bolt": "Bolt", "google": "Google"}


class NoArgs(Args):
    pass


async def ratings(env: Env, a: NoArgs, user) -> Result:
    d = await env.kv.get("dash:data:ratings", "json")
    by: dict[str, list] = {}
    for e in sorted((d or {}).get("entries") or [], key=lambda e: e.get("date") or ""):
        if e.get("date") and to_num(e.get("rating")):
            by.setdefault(e.get("platform") or "?", []).append(e)
    if not by:
        raise NotFound("no rating is written in the Ratings tab yet")
    rows = []
    for app, es in by.items():
        now, before = es[-1], es[-2] if len(es) > 1 else None
        row = {"app": APPS.get(app, app), "rating": to_num(now["rating"]), "on": now["date"], "reviews": to_num(now.get("reviews") or 0) or None}
        if before:
            row |= {"before": to_num(before["rating"]), "before_on": before["date"], "change": rnd(to_num(now["rating"]) - to_num(before["rating"]), 2)}
        rows.append(row)
    return Result({"ratings": rows}, warnings=["Ratings are typed by hand in the Ratings tab. The texts of reviews are not in the app: the person has to paste a review.", "The apps use different scales, so do not compare one app with another."],
                  facts=[(r["app"], r["app"], str(r["rating"])) for r in rows])


class OfferArgs(Args):
    dish: str = Field(min_length=1, max_length=120)
    discount_percent: float | None = Field(None, gt=0, lt=100)
    new_price: float | None = Field(None, gt=0, le=10_000)
    buy: int | None = Field(None, ge=1, le=20, description="with free: buy 2 get 1 free is buy=2, free=1")
    free: int | None = Field(None, ge=1, le=20)


async def offer_cost(env: Env, a: OfferArgs, user) -> Result:
    if sum([a.discount_percent is not None, a.new_price is not None, a.buy is not None and a.free is not None]) != 1:
        raise NotFound("give exactly one offer: discount_percent, new_price, or buy together with free")
    frm, to = _period(env, None, None)
    m = await full_menu(env, frm, to)
    names = [d["name"] for d in m["dishes"]]
    hits = [d for d in m["dishes"] if d["name"] in ([a.dish] if a.dish in names else closest(a.dish, names))]
    if len(hits) != 1:
        raise NotFound(("several dishes fit, ask about one of them: " + ", ".join(d["name"] for d in hits[:15])) if hits else f"no dish like „{a.dish}“ on the menu")
    d = hits[0]
    if not d["price"] or not d["cost"]:
        raise NotFound("this dish has no price or no cost price in Syrve, so the cost of an offer is unknown")
    price = d["price"] * (1 - a.discount_percent / 100) if a.discount_percent else a.new_price or d["price"] * a.buy / (a.buy + a.free)
    net = price * d["priceNoVat"] / d["price"]
    was, now = d["priceNoVat"] - d["cost"], net - d["cost"]
    data = {"dish": d["name"], "price": d["price"], "price_in_the_offer": gel(price), "cost": d["cost"], "margin_gel_now": gel(was), "margin_gel_in_the_offer": gel(now), "margin_percent_in_the_offer": rnd(now / net * 100, 1),
            "given_up_on_each_portion": gel(was - now), "sold_in_the_last_30_days": d["sold"]}
    if now <= 0:
        data["every_portion_loses"] = True
    elif d["sold"] > 0:
        need = math.ceil(d["sold"] * was / now - 1e-9)
        data |= {"portions_needed_in_30_days_to_earn_the_same": need, "that_is_more_by": need - d["sold"]}
    w = [*_warnings(m), "Margin = price without VAT − cost. At the restaurant's own price: what Wolt, Glovo and Bolt keep is not taken off, so through them the offer costs more.",
         "How many more guests an offer brings is not known. The app can only say how many portions are needed."]
    return Result(data, (frm, to), "", w, [("ფასი აქციაში", "Price in the offer", money(price)), ("მარჟა აქციაში", "Margin in the offer", money(now)), ("მარჟა ახლა", "Margin now", money(was))])


class BudgetArgs(Args):
    amount: float = Field(gt=0, le=1_000_000, description="the campaign's budget in GEL")


async def campaign_budget(env: Env, a: BudgetArgs, user) -> Result:
    limit = (await load_company(env)).get("marketing_limit")
    over = limit is None or a.amount > limit
    return Result({"amount": gel(a.amount), "limit_without_the_ceo": limit, "needs_the_ceo": over, "why": "no limit is set yet, so the CEO decides about every budget" if limit is None else "above the limit" if over else "within the limit"},
                  (today(env), today(env)), facts=[("ლიმიტი", "Limit", money(limit) if limit is not None else "—")])


TOOLS = [
    Tool("ratings", "The restaurant's ratings on Wolt, Glovo, Bolt and Google: newest, the one before, the change.", NoArgs, ratings, "dashboard.ratings",
         ("ვნახულობ რეიტინგებს…", "Reading the ratings…"), "manager", ("dash:data:ratings",)),
    Tool("offer_cost", "What an offer on one dish costs: a discount, a new price, or 'buy 2 get 1 free'. Margin before and after, and how many portions are needed to earn the same.", OfferArgs, offer_cost,
         "dashboard.menu", ("ვითვლი აქციის ფასს…", "Working out what the offer costs…"), "manager"),
    Tool("campaign_budget", "Whether a marketing budget needs the CEO's decision. Use it whenever a sum for advertising or a campaign is named.", BudgetArgs, campaign_budget, "dashboard.ratings",
         ("ვამოწმებ ბიუჯეტის ლიმიტს…", "Checking the budget limit…"), "manager", (COMPANY,)),
]
