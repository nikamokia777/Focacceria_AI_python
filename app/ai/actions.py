"""Things the assistant prepares and a person decides.

A model can only propose a type from TYPES with checked fields. It is written down as "pending"; the panel shows a card with the old and
the new values. Only the Approve button on that card, pressed by a person with the right role, runs it: then plain Python calls the
same service function the page uses. No model runs in between. The first decision counts. After 48 hours a card runs out.
Nothing here can send money, and nothing may be added that does.

Each specialist's types come with that specialist: `task_create`, Finance's `debt_decision` and `expense_mark`, the Accountant's
`docs_send` and `company_category`, Marketing's `marketing_limit` (all five CEO only), Purchasing's `order_lines` and `base_price_change` (the price: CEO only), Stock's
`stock_minimum`, Staff's `shift_change`. A text for a supplier or a delivery app is not an action: it stands in the answer, and a person
sends it.
"""

import logging
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.ai.access import may_decide
from app.ai.cache import digest
from app.ai.db import Action, Audit, now, utc
from app.core.clock import today, tz_offset
from app.core.db import User
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
HOURS = 48


class ActionError(Exception):
    """code: not_found · forbidden · decided (somebody was first) · expired · unknown_type · too_many"""

    def __init__(self, code: str, action: dict | None = None):
        super().__init__(code)
        self.action = action


@dataclass
class Card:
    summary_ka: str
    summary_en: str
    rows: list[dict]  # {label_ka, label_en, before?, after}


@dataclass
class Type:
    fields: type[BaseModel]
    role: str  # the lowest role that may approve
    card: Callable[[Env, Any], Awaitable[Card]]
    run: Callable[[Env, Any, User], Awaitable[dict]]
    current: Callable[[Env, Any], Awaitable[dict | None]] | None = None  # the data it changes, to notice when somebody changed it meanwhile


# ── task_create ──────────────────────────────────────────────────────────────
class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    assignee: str = Field("", max_length=80)
    due: date | None = None
    check: bool = False  # shown on the Tasks tab with the mark "needs to check"


async def _task_card(env: Env, p: TaskCreate) -> Card:
    rows = [{"label_ka": "დავალება", "label_en": "Task", "after": p.title}]
    if p.assignee:
        rows.append({"label_ka": "პასუხისმგებელი", "label_en": "Assignee", "after": p.assignee})
    if p.due:
        rows.append({"label_ka": "ვადა", "label_en": "Due", "after": p.due.strftime("%d.%m.%Y")})
    return Card("შესამოწმებელი", "To check", rows) if p.check else Card("ახალი დავალება", "New task", rows)


async def _task_run(env: Env, p: TaskCreate, user: User) -> dict:
    from app.services.stock import add_task

    return {"task": await add_task(env, p.title, user.name, p.assignee, p.due.isoformat() if p.due else "", "check" if p.check else "")}


def _gel(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ") + " ₾"


def _day(iso: str) -> str:
    return ".".join(reversed(iso.split("-")))


# ── debt_decision: whose payment is it? ──────────────────────────────────────
class DebtDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    rk: str = Field(min_length=1, max_length=200)  # the payee …
    id: str = Field("", max_length=100)  # … or only this one payment
    tin: str = Field("", max_length=20)  # the supplier; empty = another expense
    supplier: str = Field("", max_length=200)
    payee: str = Field("", max_length=200)
    amount: float = 0
    payments: int = 1
    day: str = Field("", max_length=10)
    comment: str = Field("", max_length=300)


async def _debt_card(env: Env, p: DebtDecision) -> Card:
    rows = [{"label_ka": "მიმღები", "label_en": "Paid to", "after": p.payee or "?"},
            {"label_ka": "თანხა", "label_en": "Amount", "after": _gel(p.amount) + (f" · {p.payments}" if p.payments > 1 else "") + (f" · {_day(p.day)}" if p.day else "")},
            {"label_ka": "ჩაითვლება", "label_en": "Counted as", "before": "—", "after": p.supplier or "სხვა ხარჯი / Other expense"}]
    if not p.id:
        rows.append({"label_ka": "ეხება", "label_en": "Applies to", "after": "ამ მიმღების ყველა გადახდა / all payments to this payee"})
    if p.comment:
        rows.append({"label_ka": "კომენტარი", "label_en": "Comment", "after": p.comment})
    return Card("გადახდის მიბმა", "Match a payment", rows)


async def _debt_now(env: Env, p: DebtDecision) -> dict:
    from app.services.debts import load_decisions

    dec = await load_decisions(env)
    return {"payee": dec["rcp"].get(p.rk), "payment": dec["tx"].get(p.id) if p.id else None}


async def _debt_run(env: Env, p: DebtDecision, user: User) -> dict:
    from app.services.debts import save_decision

    r = await save_decision(env, {"kind": "assign", "rk": p.rk, "to": "s:" + p.tin if p.tin else "x", "comment": p.comment, **({"id": p.id} if p.id else {})})
    if r.get("error"):
        raise ValueError(r["error"])
    return {"done": True}


# ── expense_mark: does this payment count as an expense? ─────────────────────
class ExpenseMark(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=200)
    off: bool
    payee: str = Field("", max_length=200)
    amount: float = 0
    day: str = Field("", max_length=10)


async def _mark_card(env: Env, p: ExpenseMark) -> Card:
    yes, no = "ითვლება / counted", "არ ითვლება / not counted"
    return Card("ხარჯის მონიშვნა", "Mark an expense", [
        {"label_ka": "მიმღები", "label_en": "Paid to", "after": p.payee or "?"}, {"label_ka": "თანხა", "label_en": "Amount", "after": f"{_gel(p.amount)} · {_day(p.day)}"},
        {"label_ka": "ხარჯებში", "label_en": "In expenses", "before": yes if p.off else no, "after": no if p.off else yes}])


async def _mark_now(env: Env, p: ExpenseMark) -> dict:
    from app.services.expenses import load_marks

    return {"off": bool((await load_marks(env))["ids"].get(p.id))}


async def _mark_run(env: Env, p: ExpenseMark, user: User) -> dict:
    from app.services.expenses import save_mark

    await save_mark(env, {"id": p.id, "off": p.off})
    return {"done": True}


# ── docs_send: app invoices to the accountant ────────────────────────────────
class DocsSend(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1, max_length=20)  # never an address: the recipients are the ones of the Documents tab


async def _docs_card(env: Env, p: DocsSend) -> Card:
    from app.services import docs

    idx, st = await docs.load_index(env), await docs.load_send(env)
    by = {d["id"]: d for d in idx["items"]}
    rows = [{"label_ka": "მიმღები", "label_en": "Send to", "after": ", ".join(st["to"])}]
    rows += [{"label_ka": by[i]["src"].capitalize(), "label_en": by[i]["src"].capitalize(), "after": f"{_day(by[i]['day'])} · {by[i]['subject'][:100]} · {len(by[i]['files'])} ფაილი / files"} for i in p.ids]
    return Card(f"დოკუმენტების გაგზავნა: {len(p.ids)}", f"Send documents: {len(p.ids)}", rows)


async def _docs_now(env: Env, p: DocsSend) -> dict:
    """Another recipient, or a document that was sent meanwhile, means the card no longer says the truth."""
    from app.services import docs

    st, sent = await docs.load_send(env), await docs.load_sent(env)
    return {"to": st["to"], "sent": [i for i in p.ids if (sent.get(i) or {}).get("to")]}


async def _docs_run(env: Env, p: DocsSend, user: User) -> dict:
    from app.services import docs

    await docs.queue_docs(env, p.ids)
    failed = 0
    for i in p.ids:  # one email each, as the page does; what was sent is remembered, so nothing goes twice
        r = await docs.send_one(env, i)
        if r.get("error") not in (None, "already_sent"):
            failed += 1
    if failed:
        raise ValueError(f"{failed} of {len(p.ids)} were not sent")
    return {"sent": len(p.ids)}


# ── company_category: the size category of the accounting law ────────────────
class CompanyCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Literal["I", "II", "III", "IV"]


async def _category_card(env: Env, p: CompanyCategory) -> Card:
    from app.services.company import load_company

    return Card("კომპანიის კატეგორია", "The company's category", [{"label_ka": "ანგარიშგების კატეგორია", "label_en": "Reporting category", "before": (await load_company(env))["category"] or "—", "after": p.category}])


async def _category_now(env: Env, p: CompanyCategory) -> dict:
    from app.services.company import load_company

    return {"category": (await load_company(env))["category"]}


async def _category_run(env: Env, p: CompanyCategory, user: User) -> dict:
    from app.services.company import save_category

    await save_category(env, p.category)
    return {"done": True}


# ── marketing_limit: up to what sum the manager decides about a campaign ─────
class MarketingLimit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: float = Field(ge=0, le=100_000)


async def _limit_now(env: Env, p: MarketingLimit) -> dict:
    from app.services.company import load_company

    return {"limit": (await load_company(env))["marketing_limit"]}


async def _limit_card(env: Env, p: MarketingLimit) -> Card:
    old = (await _limit_now(env, p))["limit"]
    return Card("მარკეტინგის ლიმიტი", "Marketing limit", [{"label_ka": "მენეჯერის ლიმიტი ერთ კამპანიაზე", "label_en": "Manager's limit for one campaign", "before": "—" if old is None else _gel(old), "after": _gel(p.limit)}])


async def _limit_run(env: Env, p: MarketingLimit, user: User) -> dict:
    from app.services.company import save_marketing_limit

    await save_marketing_limit(env, p.limit)
    return {"done": True}


# ── order_lines: products in the shopping list ───────────────────────────────
class OrderLine(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product_id: int
    name: str = Field(min_length=1, max_length=200)
    supplier: str = Field("", max_length=120)
    quantity: float = Field(gt=0, le=100_000)
    unit: str = Field("", max_length=20)
    comment: str = Field("", max_length=200)


class OrderLines(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lines: list[OrderLine] = Field(min_length=1, max_length=30)


def _qty(q, unit: str) -> str:
    return f"{q or 0:g} {unit}".strip()


async def _order_now(env: Env, p: OrderLines) -> dict:
    """The products as they are named now, and their lines in the order: [quantity, unit, comment, sent or not]."""
    from app.services.store import load_base_prices, load_order

    ids = {x.product_id for x in p.lines}
    return {"products": {str(x["id"]): x["name"] for x in await load_base_prices(env) if x["id"] in ids},
            "order": {str(x["productId"]): [x.get("qty"), x.get("unit") or "", x.get("comment") or "", x.get("status") or "new"] for x in (await load_order(env))["items"] if x.get("productId") in ids}}


async def _order_card(env: Env, p: OrderLines) -> Card:
    have = (await _order_now(env, p))["order"]
    rows = []
    for x in p.lines:
        label = x.name + (f" · {x.supplier}" if x.supplier else "")
        old = have.get(str(x.product_id))
        rows.append({"label_ka": label, "label_en": label, **({"before": _qty(old[0], old[1])} if old else {}), "after": _qty(x.quantity, x.unit) + (f" · {x.comment}" if x.comment else "")})
    return Card("შეკვეთაში დამატება" if not have else "შეკვეთის შეცვლა", "Add to the order" if not have else "Change the order", rows)


async def _order_run(env: Env, p: OrderLines, user: User) -> dict:
    from app.services.store import apply_order_ops

    await apply_order_ops(env, [{"op": "set", "productId": x.product_id, "qty": x.quantity, "unit": x.unit, "by": user.name, **({"comment": x.comment} if x.comment else {})} for x in p.lines])
    return {"lines": len(p.lines)}


# ── base_price_change: one product's agreed price ────────────────────────────
class BasePrice(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    product_id: int
    name: str = Field(min_length=1, max_length=200)
    supplier: str = Field("", max_length=120)
    price: float = Field(gt=0, le=100_000)


async def _price_now(env: Env, p: BasePrice) -> dict:
    from app.services.store import load_base_prices

    x = next((x for x in await load_base_prices(env) if x["id"] == p.product_id), {})
    return {"name": x.get("name"), "price": x.get("basePrice")}


async def _price_card(env: Env, p: BasePrice) -> Card:
    return Card("შეთანხმებული ფასის შეცვლა", "Change an agreed price", [
        {"label_ka": "პროდუქტი", "label_en": "Product", "after": p.name}, *([{"label_ka": "მომწოდებელი", "label_en": "Supplier", "after": p.supplier}] if p.supplier else []),
        {"label_ka": "ფასი", "label_en": "Price", "before": _gel((await _price_now(env, p))["price"] or 0), "after": _gel(p.price)}])


async def _price_run(env: Env, p: BasePrice, user: User) -> dict:
    """Only this product, inside the lock. The list's version goes up, so a page opened before can't write the old price back."""
    from app.services.store import PRICES_KEY

    def change(saved):
        x = next((x for x in saved or [] if x.get("id") == p.product_id and x.get("name") == p.name), None)
        if not x:
            raise ValueError("the product is not in the list any more")
        x["basePrice"] = p.price
        return saved

    await env.kv.save_from_page(PRICES_KEY, change, by=user.name)
    return {"done": True}


# ── stock_minimum ────────────────────────────────────────────────────────────
class StockMinimum(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    item_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field("", max_length=20)
    minimum: float = Field(ge=0, le=1_000_000)


async def _minimum_now(env: Env, p: StockMinimum) -> dict:
    from app.services.stock import load_cfg

    return {"minimum": ((await load_cfg(env))["items"].get(p.item_id) or {}).get("min")}


async def _minimum_card(env: Env, p: StockMinimum) -> Card:
    old = (await _minimum_now(env, p))["minimum"]
    return Card("ნაშთის მინიმუმი", "Stock minimum", [{"label_ka": p.name, "label_en": p.name, "before": "—" if old is None else _qty(old, p.unit), "after": _qty(p.minimum, p.unit)}])


async def _minimum_run(env: Env, p: StockMinimum, user: User) -> dict:
    from app.services.stock import update_stock

    await update_stock(env, {"id": p.item_id, "min": p.minimum})
    return {"done": True}


# ── shift_change: one shift of one employee ──────────────────────────────────
STAFF_KEY = "dash:data:staff"
TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


class ShiftChange(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    op: Literal["add", "change", "remove"]
    emp: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=120)
    day: date
    shift_id: str = Field("", max_length=60)  # for change and remove
    old: list[str] = Field(default_factory=list, max_length=2)  # its hours when the card was made
    start: str = Field("", pattern=TIME + "|^$")
    end: str = Field("", pattern=TIME + "|^$")


async def _shift_now(env: Env, p: ShiftChange) -> dict:
    """The person and all their shifts of that day."""
    d = await env.kv.get(STAFF_KEY, "json") or {}
    e = next((e for e in d.get("employees") or [] if e.get("id") == p.emp), None)
    return {"name": e and e.get("name"), "shifts": sorted([s["id"], s.get("from") or "", s.get("to") or ""] for s in d.get("shifts") or [] if s.get("emp") == p.emp and s.get("day") == p.day.isoformat())}


async def _shift_card(env: Env, p: ShiftChange) -> Card:
    ka, en = {"add": ("ცვლის დამატება", "Add a shift"), "change": ("ცვლის შეცვლა", "Change a shift"), "remove": ("ცვლის წაშლა", "Remove a shift")}[p.op]
    before, after = "–".join(p.old) or "—", "—" if p.op == "remove" else f"{p.start}–{p.end}"
    return Card(ka, en, [{"label_ka": "თანამშრომელი", "label_en": "Employee", "after": p.name}, {"label_ka": "დღე", "label_en": "Day", "after": p.day.strftime("%d.%m.%Y")},
                         {"label_ka": "საათები", "label_en": "Hours", "before": before, "after": after}])


async def _shift_run(env: Env, p: ShiftChange, user: User) -> dict:
    """Only this shift, inside the lock. The version goes up, so a page opened before can't write the old list back."""
    from app.services.bank import bump_version

    def change(d):
        if not isinstance(d, dict) or not any(e.get("id") == p.emp for e in d.get("employees") or []):
            raise ValueError("the employee is not in the list any more")
        lst = d.setdefault("shifts", [])
        if p.op == "add":
            lst.append({"id": "sh" + secrets.token_hex(4), "emp": p.emp, "day": p.day.isoformat(), "from": p.start, "to": p.end, "ot": 0, "note": ""})
            return d
        s = next((s for s in lst if s.get("id") == p.shift_id and s.get("emp") == p.emp and [s.get("from"), s.get("to")] == p.old), None)
        if not s:
            raise ValueError("the shift is not there any more")
        if p.op == "remove":
            lst.remove(s)
        else:
            s["from"], s["to"] = p.start, p.end
        return d

    await env.kv.save_from_page(STAFF_KEY, change, by=user.name)
    await bump_version(env)  # as the Employees tab does
    return {"done": True}


TYPES: dict[str, Type] = {
    "task_create": Type(TaskCreate, "manager", _task_card, _task_run),
    "debt_decision": Type(DebtDecision, "ceo", _debt_card, _debt_run, _debt_now),
    "expense_mark": Type(ExpenseMark, "ceo", _mark_card, _mark_run, _mark_now),
    "docs_send": Type(DocsSend, "ceo", _docs_card, _docs_run, _docs_now),
    "company_category": Type(CompanyCategory, "ceo", _category_card, _category_run, _category_now),
    "marketing_limit": Type(MarketingLimit, "ceo", _limit_card, _limit_run, _limit_now),
    "order_lines": Type(OrderLines, "manager", _order_card, _order_run, _order_now),
    "base_price_change": Type(BasePrice, "ceo", _price_card, _price_run, _price_now),
    "stock_minimum": Type(StockMinimum, "manager", _minimum_card, _minimum_run, _minimum_now),
    "shift_change": Type(ShiftChange, "manager", _shift_card, _shift_run, _shift_now),
}


# ── the life of an action ────────────────────────────────────────────────────
def _note(s, action_id: str, event: str, user_id: int | None = None, **detail) -> None:
    s.add(Audit(action_id=action_id, event=event, user_id=user_id, detail=detail))


async def public(env: Env, a: Action) -> dict:
    def local(at, how="%d.%m, %H:%M"):
        return (utc(at) + timedelta(hours=tz_offset(env))).strftime(how)

    decided = ""
    if a.decided_at:
        async with env.db.sessions() as s:
            who = await s.get(User, a.decided_by) if a.decided_by else None
        decided = ", ".join(filter(None, [who.name if who else "", local(a.decided_at)]))
    return {"id": a.id, "type": a.type, "status": a.status, "summary_ka": a.summary_ka, "summary_en": a.summary_en, "rows": a.rows, "expires": local(a.expires_at),
            "decided": decided, "reason": (a.result or {}).get("reason", "")}


async def propose(env: Env, user: User, kind: str, payload: dict) -> dict:
    """Writes down a proposal. The same proposal by the same person on the same day is one card, not two, while it waits for a decision."""
    t = TYPES.get(kind)
    if not t:
        raise ActionError("unknown_type")
    p = t.fields.model_validate(payload)
    clean = p.model_dump(mode="json")
    card, before = await t.card(env, p), await t.current(env, p) if t.current else None
    for again in range(50):  # after a decision the same wish on the same day gets a new card
        idem = digest("action", kind, clean, user.id, today(env), *([again] if again else []))
        a = Action(type=kind, payload=clean, summary_ka=card.summary_ka, summary_en=card.summary_en, rows=card.rows, before=before, required_role=t.role,
                   status="pending", created_by=user.id, created_at=now(), expires_at=now() + timedelta(hours=HOURS), idempotency_key=idem)
        try:
            async with env.db.sessions() as s, s.begin():
                s.add(a)
                await s.flush()
                _note(s, a.id, "proposed", user.id, type=kind, payload=clean, before=before)
            return await public(env, a)
        except IntegrityError:
            async with env.db.sessions() as s:
                a = (await s.execute(select(Action).where(Action.idempotency_key == idem))).scalar_one()
            if a.status == "pending" and utc(a.expires_at) > now() and a.before == before:
                return await public(env, a)
    raise ActionError("too_many")


async def pending(env: Env, user: User) -> list[dict]:
    async with env.db.sessions() as s:
        rows = (await s.execute(select(Action).where(Action.status == "pending", Action.expires_at > now()).order_by(Action.created_at))).scalars().all()
    return [await public(env, a) for a in rows if may_decide(user.role, a.required_role)]


async def by_ids(env: Env, user: User, ids: list[str]) -> list[dict]:
    if not ids:
        return []
    async with env.db.sessions() as s:
        rows = (await s.execute(select(Action).where(Action.id.in_(ids)))).scalars().all()
    return [await public(env, a) for a in rows if may_decide(user.role, a.required_role)]


async def _move(env: Env, aid: str, frm: str, to: str, event: str, user_id: int | None = None, detail: dict | None = None, **values) -> bool:
    """One step, only when the action is still in `frm`. The database lets exactly one of two simultaneous tries through."""
    async with env.db.sessions() as s, s.begin():
        done = await s.execute(update(Action).where(Action.id == aid, Action.status == frm).values(status=to, **values))
        if done.rowcount:
            _note(s, aid, event, user_id, **(detail or {}))
    return bool(done.rowcount)


async def _load(env: Env, aid: str) -> Action | None:
    async with env.db.sessions() as s:
        return await s.get(Action, aid)


async def decide(env: Env, user: User, aid: str, yes: bool) -> dict:
    """A person pressed Approve or Reject. → the action as it is now; raises ActionError."""
    a = await _load(env, aid)
    if not a:
        raise ActionError("not_found")
    if not may_decide(user.role, a.required_role):
        raise ActionError("forbidden")
    if a.status == "pending" and utc(a.expires_at) <= now():
        await _move(env, aid, "pending", "expired", "expired")
        raise ActionError("expired", await public(env, await _load(env, aid)))
    first = await _move(env, aid, "pending", "approved" if yes else "rejected", "approved" if yes else "rejected", user.id, decided_by=user.id, decided_at=now())
    if not first:
        raise ActionError("decided", await public(env, await _load(env, aid)))
    if yes:
        await _run(env, user, a)
    return await public(env, await _load(env, aid))


async def _run(env: Env, user: User, a: Action) -> None:
    t = TYPES[a.type]
    p = t.fields.model_validate(a.payload)
    try:
        current = await t.current(env, p) if t.current else None
        if current != a.before:
            await _move(env, a.id, "approved", "failed", "changed", user.id, {"before": a.before, "now": current}, result={"reason": "changed", "now": current})
            return
        result = await t.run(env, p, user)
    except Exception as e:  # noqa: BLE001 — the person must see that it didn't work
        log.exception("action %s (%s) failed", a.id, a.type)
        await _move(env, a.id, "approved", "failed", "failed", user.id, {"error": type(e).__name__}, result={"reason": "error"})
        return
    await _move(env, a.id, "approved", "done", "done", user.id, result, result=result)


async def expire(env: Env) -> None:
    async with env.db.sessions() as s:
        ids = list((await s.execute(select(Action.id).where(Action.status == "pending", Action.expires_at <= now()))).scalars())
        # approved, but the app was stopped in the middle: nobody knows if it was done, so a person has to look
        stuck = list((await s.execute(select(Action.id).where(Action.status == "approved", Action.decided_at < now() - timedelta(minutes=10)))).scalars())
    for i in ids:
        await _move(env, i, "pending", "expired", "expired")
    for i in stuck:
        await _move(env, i, "approved", "failed", "failed", detail={"error": "stopped in the middle"}, result={"reason": "unknown"})
