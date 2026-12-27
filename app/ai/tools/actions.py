"""Tools that prepare a decision. They write a card (app/ai/actions.py) and nothing else: only a person's Approve runs it."""

from typing import Literal

from pydantic import Field

from app.ai import actions
from app.ai.tools import Args, NotFound, Result, Tool, closest
from app.ai.tools.documents import doc_ref
from app.ai.tools.finance import DAY, load_debts, ref, to_check
from app.core.env import Env
from app.services import docs, expenses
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
]
