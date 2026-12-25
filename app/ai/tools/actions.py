"""Tools that prepare a decision. They write a card (app/ai/actions.py) and nothing else: only a person's Approve runs it."""

from typing import Literal

from pydantic import Field

from app.ai import actions
from app.ai.tools import Args, NotFound, Result, Tool, closest
from app.ai.tools.finance import DAY, load_debts, ref, to_check
from app.core.env import Env
from app.services import expenses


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


STATUS = ("ვამზადებ გადაწყვეტილების ბარათს…", "Preparing a card to approve…")
TOOLS = [
    Tool("propose_debt_match", "Prepares a card that matches one payment from payments_to_check to a supplier, or marks it as another expense. A person approves it.", MatchArgs, propose_debt_match,
         "dashboard.debts.problems", STATUS),
    Tool("propose_expense_mark", "Prepares a card that stops counting one payment from money_spent as an expense, or counts it again. A person approves it.", MarkArgs, propose_expense_mark,
         "dashboard.debts.exp", STATUS),
]
