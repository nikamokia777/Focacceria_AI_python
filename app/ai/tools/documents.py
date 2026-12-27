"""The accountant's papers: app invoices from Gmail and waybills from rs.ge, as the app has saved them. Nothing is read from Gmail or rs.ge here."""

import hashlib
from collections import defaultdict
from typing import Literal

from pydantic import Field

from app.ai.tools import ROWS, Args, NotFound, Result, Tool, closest, gel
from app.ai.tools.finance import MONTH
from app.core.clock import today
from app.core.env import Env
from app.services import docs, waybills

APPS = {"wolt": "Wolt", "glovo": "Glovo", "bolt": "Bolt"}
STATE = {"sent": "sent", "wait": "not sent yet, waits in the list of the Documents tab", "": "not chosen for sending"}


def doc_ref(mid: str) -> str:
    return "d" + hashlib.sha256(mid.encode()).hexdigest()[:8]


class DocsArgs(Args):
    app: Literal["wolt", "glovo", "bolt"] | None = None
    month: str | None = Field(None, pattern=MONTH, description="YYYY-MM the document came in; empty = the last 60 days")
    only_unsent: bool = False


async def documents_list(env: Env, a: DocsArgs, user) -> Result:
    from datetime import date, timedelta

    frm, to = (a.month + "-01", a.month + "-31") if a.month else ((date.fromisoformat(today(env)) - timedelta(days=60)).isoformat(), today(env))
    r = await docs.doc_list(env, {"src": a.app or ""})
    rows = [d for d in r["items"] if frm <= d["day"] <= to and not (a.only_unsent and d["out"] == "sent")]
    count: dict[str, int] = defaultdict(int)
    for d in rows:
        count[STATE[d["out"]]] += 1
    out = {"covers": a.month or "the last 60 days", "documents": len(rows), "by_state": dict(count), "list": [{"ref": doc_ref(d["id"]), "app": APPS[d["src"]], "came_on": d["day"], "subject": d.get("subject", "")[:120],
                                                                     "files": len(d["files"]), "state": STATE[d["out"]], **({"last_try_failed": True} if d["sendErr"] else {})} for d in rows[:ROWS]],
           "truncated": len(rows) > ROWS, "recipients_set": len(r["send"]["to"])}
    w = []
    if not r["connected"] or r["broken"]:
        w.append("Gmail is not connected, so newer documents may be missing.")
    elif not r["send"]["canSend"]:
        w.append("Gmail has no permission to send: sending has to be allowed in the Documents tab first.")
    return Result(out, period=(frm, min(to, today(env))), as_of=(r["sync"]["runAt"] or "")[:16].replace("T", " "), warnings=w,
                  facts=[("დოკუმენტები", "Documents", str(len(rows))), *[({"sent": "გაგზავნილი", STATE["wait"]: "დამტკიცებას ელოდება"}.get(k, "გასაგზავნად არ არის მონიშნული"), k, str(n)) for k, n in count.items()]])


class WaybillArgs(Args):
    month: str | None = Field(None, pattern=MONTH, description="YYYY-MM; empty = this month")
    supplier: str = Field("", max_length=100)


async def waybills_month(env: Env, a: WaybillArgs, user) -> Result:
    d = await waybills.load_waybills(env)
    ym = a.month or today(env)[:7]
    m = d["months"].get(ym)
    if not m or not m.get("s"):
        have = sorted(d["months"])
        raise NotFound(f"no waybills are saved for {ym}" + (f"; there are {have[0]} to {have[-1]}" if have else ""))
    names = {tin: v[0] for tin, v in m["s"].items()}
    tins = set(names)
    if a.supplier:
        near = closest(a.supplier, list(names.values()))
        if not near:
            raise NotFound("no such supplier in this month: " + ", ".join(sorted(names.values())[:30]))
        tins = {t for t, n in names.items() if n in near}
    total = {k: [0, 0] for k in ("confirmed", "not_confirmed", "rejected")}
    by = []
    for tin in tins:
        n, *v = m["s"][tin]
        for i, k in enumerate(total):
            total[k][0] += v[3 + i]
            total[k][1] += v[i]
        by.append({"supplier": n, "confirmed": gel(v[0]), "not_confirmed": gel(v[1]), "rejected": gel(v[2]), "waybills": sum(v[3:6])})
    by.sort(key=lambda x: -x["confirmed"] - x["not_confirmed"])
    back = sum(x[1] for p in (m.get("r") or {}).values() for t, x in p.items() if t in tins)
    open_ = [{"supplier": names[w[1]], "waybill": w[0], "date": w[3], "amount": gel(w[2])} for w in m.get("w") or [] if w[1] in tins and w[4] == 0]
    out = {k: {"waybills": n, "amount": gel(x)} for k, (n, x) in total.items()} | {"returned_to_suppliers": gel(back), "suppliers": by[:ROWS], "not_confirmed_list": open_[:ROWS],
                                                                                 "truncated": len(by) > ROWS or len(open_) > ROWS}
    w = ["Amounts are the waybills' full amounts. The app does not know which part of them is VAT."]
    if d["error"]:
        w.append("The last reading from rs.ge failed, so the newest waybills may be missing.")
    return Result(out, period=(m.get("f") or ym + "-01", min(ym + "-31", today(env))), warnings=w,
                  facts=[(ka, en, f"{total[k][0]} · {gel(total[k][1])} ₾") for k, ka, en in (("confirmed", "დადასტურებული ზედნადებები", "Confirmed waybills"),
                         ("not_confirmed", "დაუდასტურებელი", "Not confirmed"), ("rejected", "უარყოფილი", "Rejected"))])


TOOLS = [
    Tool("documents_list", "Reports and invoices of Wolt, Glovo and Bolt that came by email: which are saved, sent to the accountant, or waiting.", DocsArgs, documents_list, "dashboard.documents",
         ("ვნახულობ დოკუმენტებს…", "Looking at the documents…"), depends=(docs.INDEX_KEY, docs.SEND_KEY, docs.SENT_KEY)),
    Tool("waybills_month", "Suppliers' waybills of one month from rs.ge: confirmed, not confirmed and rejected, amounts by supplier, and the list of the ones not confirmed.", WaybillArgs, waybills_month,
         "dashboard.debts", ("ვნახულობ ზედნადებებს…", "Looking at the waybills…"), "manager", (waybills.KEY,)),
]
