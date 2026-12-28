"""Tools that prepare a decision. They write a card (app/ai/actions.py) and nothing else: only a person's Approve runs it."""

from typing import Literal

from pydantic import Field

from app.ai import actions
from app.ai.tools import Args, NotFound, Result, Tool, closest
from app.ai.tools.documents import doc_ref
from app.ai.tools import staff
from app.ai.tools.finance import DAY, load_debts, ref, to_check
from app.ai.tools.purchasing import pick
from app.ai.tools.stock import one_item
from app.core.clock import today
from app.core.env import Env
from app.services import docs, expenses, stock, store
from app.services.company import load_company


class MatchArgs(Args):
    ref: str = Field(pattern=r"^p[0-9a-f]{8}$", description="the payment's ref from payments_to_check")
    decision: Literal["supplier", "other_expense"]
    supplier: str = Field("", max_length=100, description="needed for decision = supplier")
    comment: str = Field("", max_length=300)


async def propose_debt_match(env: Env, a: MatchArgs, user) -> Result:
    d = await load_debts(env)
    p = next((x for x in to_check(d) if x["ref"] == a.ref), None)
    if not p:
        raise NotFound("this payment is not waiting for a decision any more; read payments_to_check again")
    tin = name = ""
    if a.decision == "supplier":
        tins = {s["name"]: s["tin"] for s in d["suppliers"]} | p["tins"]
        names = [a.supplier] if a.supplier in tins else closest(a.supplier, list(tins))
        if len(names) != 1:
            raise NotFound("say which supplier: " + ", ".join((names or p["may_be"])[:15]))
        name, tin = names[0], tins[names[0]]
    card = await actions.propose(env, user, "debt_decision", {**p["do"], "tin": tin, "supplier": name, "payee": p["payee"][:200], "amount": p["amount"], "payments": p["payments"],
                                                             "day": p["date"], "comment": a.comment})
    return Result({"prepared": True, "status": card["status"], "note": "A card was made. Nothing is changed until a person approves it."}, action=card)


class MarkArgs(Args):
    ref: str = Field(pattern=r"^p[0-9a-f]{8}$", description="the payment's ref from money_spent")
    date: str = Field(pattern=DAY, description="the payment's date")
    counts: bool = Field(description="false = do not count it as an expense, true = count it again")


async def propose_expense_mark(env: Env, a: MarkArgs, user) -> Result:
    rows = (await expenses.build_expenses(env, a.date, a.date))["rows"]
    x = next((x for x in rows if ref("exp", x["id"]) == a.ref), None)
    if not x:
        raise NotFound("no such payment on this day; read money_spent again")
    if x["off"] != a.counts:
        raise NotFound("it is so already")
    if x["offBy"] == "rk":
        raise NotFound("all payments to this payee are marked together; that is changed in the Expenses view")
    card = await actions.propose(env, user, "expense_mark", {"id": x["id"], "off": not a.counts, "payee": (x["toKa"] or x["to"] if x["kind"] == "card" else x["to"])[:200], "amount": x["amount"], "day": x["date"]})
    return Result({"prepared": True, "status": card["status"], "note": "A card was made. Nothing is changed until a person approves it."}, action=card)


class SendArgs(Args):
    refs: list[str] = Field(min_length=1, max_length=20, description="the documents' refs from documents_list")


async def propose_send_documents(env: Env, a: SendArgs, user) -> Result:
    idx, sent = await docs.load_index(env), await docs.load_sent(env)
    by = {doc_ref(d["id"]): d["id"] for d in idx["items"]}
    if any(r not in by for r in a.refs):
        raise NotFound("a ref is not in the documents; read documents_list again")
    ids = [by[r] for r in dict.fromkeys(a.refs)]
    if done := [i for i in ids if (sent.get(i) or {}).get("to")]:
        raise NotFound(f"{len(done)} of them were already sent; choose only documents that are not sent")
    auth = await env.kv.get(docs.AUTH_KEY, "json") or {}
    if not auth.get("canSend") or auth.get("broken"):
        raise NotFound("Gmail is not connected for sending; that is set in the Documents tab")
    card = await actions.propose(env, user, "docs_send", {"ids": ids})
    return Result({"prepared": True, "status": card["status"], "documents": len(ids), "note": "A card was made. Nothing is sent until a person approves it."}, action=card)


class CategoryArgs(Args):
    category: Literal["I", "II", "III", "IV"]


async def propose_company_category(env: Env, a: CategoryArgs, user) -> Result:
    if (await load_company(env))["category"] == a.category:
        raise NotFound("it is so already")
    card = await actions.propose(env, user, "company_category", {"category": a.category})
    return Result({"prepared": True, "status": card["status"], "note": "A card was made. Nothing is changed until a person approves it."}, action=card)


class LimitArgs(Args):
    limit: float = Field(ge=0, le=100_000, description="GEL for one campaign")


async def propose_marketing_limit(env: Env, a: LimitArgs, user) -> Result:
    if (await load_company(env))["marketing_limit"] == a.limit:
        raise NotFound("it is so already")
    card = await actions.propose(env, user, "marketing_limit", {"limit": a.limit})
    return Result({"prepared": True, "status": card["status"], "note": "A card was made. The limit changes only when the CEO approves it."}, action=card)


class OrderLine(Args):
    product: str = Field(min_length=1, max_length=120, description="the product's name as in agreed_prices, order_suggestion or the question")
    supplier: str = Field("", max_length=100, description="only when the same product has several suppliers")
    quantity: float = Field(gt=0, le=100_000)
    unit: Literal["კგ", "გრ", "ლ", "მლ", "ცალი", "შეკვრა", "ყუთი"] | None = Field(None, description="empty = packages, as the product is priced")
    comment: str = Field("", max_length=200)


class OrderArgs(Args):
    lines: list[OrderLine] = Field(min_length=1, max_length=30)


async def propose_order_lines(env: Env, a: OrderArgs, user) -> Result:
    products = await store.load_base_prices(env)
    lines = []
    for x in a.lines:
        p = pick(products, x.product, x.supplier)
        if any(y["product_id"] == p["id"] for y in lines):
            raise NotFound(f"„{p['name']}“ stands twice; put it in one line")
        lines.append({"product_id": p["id"], "name": p["name"], "supplier": p.get("supplier") or "", "quantity": x.quantity, "unit": x.unit or "", "comment": x.comment})
    card = await actions.propose(env, user, "order_lines", {"lines": lines})
    return Result({"prepared": True, "status": card["status"], "lines": len(lines), "note": "A card was made. The order changes only when a person approves it. Nothing is sent to a supplier: that is done in the Orders tab with WhatsApp."}, action=card)


class BasePriceArgs(Args):
    product: str = Field(min_length=1, max_length=120)
    supplier: str = Field("", max_length=100, description="only when the same product has several suppliers")
    new_price: float = Field(gt=0, le=100_000)


async def propose_base_price(env: Env, a: BasePriceArgs, user) -> Result:
    p = pick(await store.load_base_prices(env), a.product, a.supplier)
    if p["basePrice"] == round(a.new_price, 2):
        raise NotFound("it is so already")
    card = await actions.propose(env, user, "base_price_change", {"product_id": p["id"], "name": p["name"], "supplier": p.get("supplier") or "", "price": round(a.new_price, 2)})
    who = "" if user.role == "ceo" else " Only the CEO can approve it, and it stands in the CEO's assistant now, not in this person's."
    return Result({"prepared": True, "status": card["status"], "product": p["name"], "note": "A card was made. The price changes only when the CEO approves it." + who}, action=card)


class MinimumArgs(Args):
    item: str = Field(min_length=1, max_length=120, description="the stock item's name")
    minimum: float = Field(ge=0, le=1_000_000, description="in the item's own unit")


async def propose_stock_minimum(env: Env, a: MinimumArgs, user) -> Result:
    it = one_item((await stock.build_stock(env))["items"], a.item)
    if it["min"] == a.minimum:
        raise NotFound("it is so already")
    card = await actions.propose(env, user, "stock_minimum", {"item_id": it["id"], "name": it["name"], "unit": it["unit"], "minimum": a.minimum})
    return Result({"prepared": True, "status": card["status"], "item": it["name"], "unit": it["unit"], "note": "A card was made. The minimum changes only when a person approves it."}, action=card)


class CheckArgs(Args):
    title: str = Field(min_length=3, max_length=200, description="what has to be checked, short, in the person's language")


async def propose_check_task(env: Env, a: CheckArgs, user) -> Result:
    card = await actions.propose(env, user, "task_create", {"title": a.title, "check": True})
    return Result({"prepared": True, "status": card["status"], "note": "A card was made. The task appears in the Tasks tab only when a person approves it."}, action=card)


class TaskArgs(Args):
    title: str = Field(min_length=3, max_length=200, description="what has to be done, short and clear, in the person's language")
    responsible: str = Field(min_length=1, max_length=80, description="who does it, as the person said. Never guess: ask when it was not said")
    due: str = Field(pattern=DAY, description="until when, YYYY-MM-DD. Never guess: ask when it was not said")


async def propose_task(env: Env, a: TaskArgs, user) -> Result:
    if a.due < today(env):
        raise NotFound("this day has passed already; ask for another date")
    names = [e["name"] for e in (await staff.load_staff(env))["employees"] if e.get("name") and e.get("active") is not False]
    near = [a.responsible] if a.responsible in names else closest(a.responsible, names)
    if len(near) > 1:
        raise NotFound("several employees fit, ask who is meant: " + ", ".join(near[:10]))
    who = near[0] if near else a.responsible  # a person outside the Employees tab is fine too: the Tasks tab takes any name
    if any(not t.get("done") and (t.get("title") or "").strip().lower() == a.title.lower() for t in (await staff.load_tasks(env))["overall"]):
        raise NotFound("an open task with this title is in the Tasks tab already")
    card = await actions.propose(env, user, "task_create", {"title": a.title, "assignee": who, "due": a.due})
    return Result({"prepared": True, "status": card["status"], "responsible": who, "due": a.due, **({} if near else {"note_about_person": "this name is not in the Employees tab"}),
                   "note": "A card was made. The task appears in the Tasks tab only when a person approves it."}, action=card)


class ShiftArgs(Args):
    person: str = Field(min_length=1, max_length=80)
    day: str = Field(pattern=DAY)
    what: Literal["add", "change", "remove"]
    start: str = Field("", pattern=actions.TIME + "|^$", description="HH:MM, needed for add; for change empty = as it is")
    end: str = Field("", pattern=actions.TIME + "|^$", description="HH:MM; earlier than start = the next day")
    which: str = Field("", pattern=actions.TIME + "|^$", description="only when the person has several shifts that day: the start HH:MM of the one that is meant")


async def propose_shift(env: Env, a: ShiftArgs, user) -> Result:
    d = await staff.load_staff(env)
    e = staff.person(d["employees"], a.person)
    have = sorted((s for s in d["shifts"] if s.get("emp") == e["id"] and s.get("day") == a.day), key=lambda s: s.get("from") or "")
    stand = ", ".join(f"{s['from']}–{s['to']}" for s in have) or "none"
    p = {"op": a.what, "emp": e["id"], "name": e["name"], "day": a.day, "start": a.start, "end": a.end}
    if a.what != "add":
        mine = [s for s in have if not a.which or s.get("from") == a.which]
        if len(mine) != 1:
            raise NotFound(f"{e['name']} has these shifts on {a.day}: {stand}. " + ("Ask which one is meant." if mine else "There is nothing to change."))
        s = mine[0]
        p |= {"shift_id": s["id"], "old": [s["from"], s["to"]], "start": "", "end": ""}
        if a.what == "change":
            p |= {"start": a.start or s["from"], "end": a.end or s["to"]}
            if [p["start"], p["end"]] == p["old"]:
                raise NotFound("it is so already")
    elif e.get("active") is False:
        raise NotFound(f"{e['name']} is switched off in the Employees tab; that has to be changed there first")
    if a.what != "remove":
        if not p["start"] or not p["end"] or p["start"] == p["end"]:
            raise NotFound("ask from when to when the shift is")

        def span(s):
            at = staff.minutes(s["from"])
            return at, at + staff.hours(s) * 60

        x, y = span({"from": p["start"], "to": p["end"]})
        if any(lo < y and x < hi for lo, hi in (span(s) for s in have if s["id"] != p.get("shift_id") and staff.hours(s))):
            raise NotFound(f"{e['name']} is already on shift in these hours of {a.day}: {stand}")
    card = await actions.propose(env, user, "shift_change", p)
    return Result({"prepared": True, "status": card["status"], "employee": e["name"], "day": a.day, "shifts_that_day_now": stand, "note": "A card was made. The shift changes only when a person approves it."}, action=card)


STATUS = ("ვამზადებ გადაწყვეტილების ბარათს…", "Preparing a card to approve…")
TOOLS = [
    Tool("propose_debt_match", "Prepares a card that matches one payment from payments_to_check to a supplier, or marks it as another expense. A person approves it.", MatchArgs, propose_debt_match,
         "dashboard.debts.problems", STATUS),
    Tool("propose_expense_mark", "Prepares a card that stops counting one payment from money_spent as an expense, or counts it again. A person approves it.", MarkArgs, propose_expense_mark,
         "dashboard.debts.exp", STATUS),
    Tool("propose_send_documents", "Prepares a card that sends chosen app invoices to the accountant's address set in the Documents tab. A person approves it.", SendArgs, propose_send_documents,
         "dashboard.documents.out", STATUS),
    Tool("propose_company_category", "Prepares a card that saves the company's size category (I to IV), only when the person says which one it is. A person approves it.", CategoryArgs,
         propose_company_category, "dashboard.documents", STATUS),
    Tool("propose_marketing_limit", "Prepares a card that sets up to what sum the manager may decide about a campaign without the CEO. Only the CEO can ask for it.", LimitArgs, propose_marketing_limit,
         "dashboard.ratings", STATUS),
    Tool("propose_order_lines", "Prepares a card that puts products into the shopping list, or changes their quantity there. A person approves it.", OrderArgs, propose_order_lines, "pricecheck.orders", STATUS, "manager"),
    Tool("propose_base_price", "Prepares a card that changes one product's agreed price. Only the CEO approves it.", BasePriceArgs, propose_base_price, "pricecheck.products", STATUS, "manager"),
    Tool("propose_stock_minimum", "Prepares a card that sets the minimum of one stock item. A person approves it.", MinimumArgs, propose_stock_minimum, "pricecheck.storage", STATUS, "manager"),
    Tool("propose_check_task", "Prepares a card for a task to check something, for example to count an item again. A person approves it.", CheckArgs, propose_check_task, "dashboard.tasks", STATUS, "manager"),
    Tool("propose_task", "Prepares a card for a new task with a responsible person and a due date. A person approves it.", TaskArgs, propose_task, "dashboard.tasks", STATUS, "manager"),
    Tool("propose_shift", "Prepares a card that adds, changes or removes one employee's shift on one day. A person approves it.", ShiftArgs, propose_shift, "dashboard.employees", STATUS, "manager"),
]
