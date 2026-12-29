"""app/services/profit.py against the page's own JavaScript (web/dashboard), on the same made-up months: equal to the tetri."""

import json
import random
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.services import profit
from js_compare.harness import NODE, needs_node

ROOT = Path(__file__).resolve().parents[1]


def page(cases: list) -> list:
    p = subprocess.run([NODE, str(ROOT / "tests/js_compare/profit.mjs"), str(ROOT / "web/dashboard")], input=json.dumps(cases, ensure_ascii=False),
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout)


def ours(c: dict) -> dict:
    m = next(x for x in c["monthly"]["months"] if x["month"] == c["month"])
    a = profit.apps_month(c["inv"], c["monthly"].get("apps"), c["month"]) if c["monthly"].get("apps") else None
    f = profit.fixed_totals(profit.fixed_lines(c["fixed"], profit.salary_links(c["staff"], c["people"]), c["month"], c["now"]))
    return {"fixed": f, "variable": profit.variable_totals(c["variable"], c["month"]), "apps": a, "profit": profit.month_profit(m, f["total"], c["variable"], a, c["today"])}


def made_up(r: random.Random) -> dict:
    """One restaurant with everything that has its own rule: old and new fixed lines, linked and typed people, invoices over a month's end …"""
    months = [f"2026-{m:02d}" for m in range(5, 13)]

    def gel(top):
        return round(r.uniform(0, top), 2)

    def day(ym=None):
        return f"{ym or r.choice(months)}-{r.randint(1, 28):02d}"

    names = ["ნინო მაისურაძე", "Giorgi Beridze", "ანა", "ლევან კ.", ""]
    emps = [{"id": f"e{i}", "name": r.choice(names[:4]), "pid": f"0100000000{i}" if r.random() < 0.7 else "", "iban": f"GE1{i}BG000000000000000{i}" + r.choice(["", "GEL"]),
             "from": r.choice(["", "", day()]), "line": r.choice(["c1", "c1", "c2", ""]), **({"active": r.random() < 0.7} if r.random() < 0.8 else {})} for i in range(r.randint(0, 5))]
    people = [{"name": "x", "pid": f"0100000000{i}" if r.random() < 0.6 else "", "ibans": [f"GE1{i}BG000000000000000{i}"], "first": "", "last": "",
               "tx": [[f"t{i}{k}", day(), gel(2000), "BOG", "ხელფასი"] for k in range(r.randint(1, 9))]} for i in range(r.randint(0, 6))]

    def payee():
        return {"id": "p", "name": r.choice(names), "amount": r.choice([gel(3000), str(gel(900)), "", 0]), "pid": r.choice(["", "01000000001"]), "iban": "",
                "paid": {m: True for m in months if r.random() < 0.5}}

    fixed = {"categories": [{"id": f"c{i}", "key": "x", "amount": gel(1500), "paid": {r.choice(months): True},
                             **({"providers": [payee() for _ in range(r.randint(0, 4))]} if r.random() < 0.7 else {})} for i in range(r.randint(1, 6))]}
    variable = {"entries": [{"date": day(), "type": r.choice(["goods", "other", "repair"]), "amount": r.choice([gel(400), str(gel(50)), None]), "paid": r.random() < 0.5} for _ in range(r.randint(0, 25))]}
    start = date(2026, r.randint(5, 8), r.randint(1, 28))
    daily = {a: {(start + timedelta(days=d)).isoformat(): gel(600) for d in range(200) if r.random() < 0.8 and start + timedelta(days=d) <= date(2026, 12, 25)} for a in ("wolt", "glovo", "bolt")}
    inv = []
    for a, length in (("wolt", 15), ("glovo", 15), ("bolt", 7)):
        at = date(2026, r.randint(5, 9), r.randint(1, 20))
        for k in range(r.randint(0, 14)):
            to = at + timedelta(days=length - 1)
            own = round(sum(v for d, v in daily[a].items() if at.isoformat() <= d <= to.isoformat()), 2)
            net = round(own + r.choice([0, 0, -12.4, 30]), 2)
            i = {"id": f"{a}{k}", "src": a, "from": at.isoformat(), "to": to.isoformat(), "gross": round(net * 1.1, 2), "promo": gel(50), "net": net, "adds": r.choice([0, 0, 12.4, gel(20)]),
                 "cash": gel(30), "carry": 0, "payout": round(net * 0.7, 2),
                 "lines": [{"k": k2, "label": r.choice(["", "x"]), "amt": round(net * r.uniform(0, 0.2), 2), "vat": gel(20)} for k2 in r.sample(["takeaway", "commission", "ads", "refund", "share"], 3)]}
            if a == "bolt" and r.random() < 0.7:
                i["days"] = {(at + timedelta(days=d)).isoformat(): gel(300) for d in range(7) if r.random() < 0.8}
            if r.random() < 0.08:
                i["corr"] = True
            inv.append(i)
            at = to + timedelta(days=1 if r.random() < 0.85 else 9)
    with_cost, with_wo = r.random() < 0.85, r.random() < 0.85
    rows = [{"month": m, "income": gel(60000), "cash": 0, "card": 0, "credit": 0, "shifts": 0, "cost": gel(20000) if with_cost else None,
             "writeoffs": {"spoiled": gel(300), "expired": gel(100), "marketing": gel(200)} if with_wo else None} for m in months]
    now = r.choice(months[-3:])
    return {"now": now, "today": f"{now}-{r.randint(1, 30):02d}", "month": r.choice(months[-4:] if r.random() < 0.5 else months), "monthly": {"months": rows, **({"apps": daily} if r.random() < 0.95 else {})},
            "fixed": fixed, "variable": variable, "staff": {"employees": emps}, "people": people, "inv": inv}


def differences(a, b, at="") -> list:
    if isinstance(a, dict):
        return [x for k in a.keys() | b.keys() for x in differences(a.get(k), b.get(k), f"{at}.{k}")] if isinstance(b, dict) else [(at, a, b)]
    if isinstance(a, list):
        return [x for i, (p, q) in enumerate(zip(a, b, strict=True)) for x in differences(p, q, f"{at}[{i}]")] if isinstance(b, list) and len(a) == len(b) else [(at, a, b)]
    return [] if a == b else [(at, a, b)]


@needs_node
@pytest.mark.parametrize("seed", range(4))
def test_equals_the_page(seed):
    r = random.Random(seed)
    cases = [made_up(r) for _ in range(150)]
    for c, js in zip(cases, page(cases), strict=True):
        assert differences(json.loads(json.dumps(ours(c))), js) == []
    if seed == 0:  # the made-up data must reach the special rules, or this test would prove little
        got = [ours(c) for c in cases]
        assert any(g["fixed"]["est"] for g in got) and any(g["profit"]["woFailed"] for g in got) and any(not g["profit"]["fromSyrve"] for g in got)
        assert any(g["apps"] is None for g in got) and any(g["apps"] and g["apps"]["total"]["outside"] for g in got) and any(g["apps"] and g["apps"]["total"]["est"] for g in got)
        assert any(g["profit"]["expected"] is not None for g in got) and any(g["profit"]["expected"] is None for g in got)  # running and finished months


def test_running_month_counts_fixed_costs_by_day():
    """Task 0.8, by hand: on day 10 of 31 a rent of 3,100 counts 1,000; the end of the month keeps the pace so far and the whole rent."""
    m = {"month": "2026-12", "income": 10000, "cost": 3000, "writeoffs": {}}
    var = {"entries": [{"date": "2026-12-05", "type": "repair", "amount": 200}]}
    p = profit.month_profit(m, 3100, var, None, "2026-12-10")
    assert (p["day"], p["days"], p["fixedMonth"]) == (10, 31, 3100) and p["fixed"] == pytest.approx(1000)
    assert p["profit"] == pytest.approx(10000 - 3000 - 1000 - 200)  # 5,800 so far, not 3,700
    assert p["expected"] == pytest.approx((10000 - 3000) * 31 / 10 - 200 - 3100)  # 18,400: the repair is not repeated, the rent is whole
    done = profit.month_profit(m, 3100, var, None, "2027-01-03")  # the same month when it is over
    assert done["fixed"] == 3100 and done["profit"] == 3700 and done["expected"] is None and done["day"] is None


def test_vat_is_inside_the_price():
    """A dish of 30 ₾: the guest pays 30, of it 4.58 is VAT. It stands beside the profit and doesn't change it."""
    p = profit.month_profit({"month": "2026-11", "income": 30, "cost": 10, "writeoffs": {}}, 5, {})
    assert p["profit"] == 15 and round(p["vat"], 2) == 4.58 and round(p["afterVat"], 2) == 10.42
