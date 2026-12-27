"""A made-up restaurant for tests and for trying the specialists with real models: no real name, account or amount.
fill() writes it into an EMPTY database, in the form the services keep it, as if Syrve and the banks had just been read."""

from datetime import UTC, date, datetime, timedelta

from app.core.clock import today
from app.core.env import Env
from app.core.js import ms
from app.services import menu

DAY = datetime(2026, 12, 25, 12, tzinfo=UTC)
OUR = "GE11BG0000000000000001"
# ingredient: unit, price of one unit
GOODS = {"flour": ("ფქვილი", "კგ", 2.4), "burrata": ("ბურატა", "ცალი", 7.8), "prosciutto": ("პროშუტო", "კგ", 78), "truffle": ("ტრიუფელის პასტა", "კგ", 165), "tomato": ("პომიდორი", "კგ", 6),
         "mozzarella": ("მოცარელა", "კგ", 24), "chicken": ("ქათმის ფილე", "კგ", 17.5), "salami": ("სალიამი", "კგ", 42), "oil": ("ზეითუნის ზეთი", "ლ", 32), "rocket": ("რუკოლა", "კგ", 38),
         "tuna": ("თინუსი", "კგ", 46), "water": ("წყალი 0.5", "ცალი", 0.9), "coffee": ("ყავა", "კგ", 60)}
# dish: name, group, price, sold in 30 days, recipe (amounts of goods; "dough" is made here)
DISHES = {"d1": ("ტრიუფელის სენდვიჩი", "სენდვიჩები", 24, 61, {"dough": 0.14, "truffle": 0.03, "burrata": 1, "rocket": 0.02}),
          "d2": ("პროშუტოს სენდვიჩი", "სენდვიჩები", 26, 140, {"dough": 0.14, "prosciutto": 0.06, "mozzarella": 0.06, "rocket": 0.015}),
          "d3": ("ქათმის სენდვიჩი", "სენდვიჩები", 19, 212, {"dough": 0.14, "chicken": 0.12, "tomato": 0.05, "mozzarella": 0.04}),
          "d4": ("სალიამის სენდვიჩი", "სენდვიჩები", 21, 98, {"dough": 0.14, "salami": 0.07, "mozzarella": 0.05, "tomato": 0.04}),
          "d5": ("თინუსის სენდვიჩი", "სენდვიჩები", 22, 0, {"dough": 0.14, "tuna": 0.16, "tomato": 0.04}),
          "d6": ("ფოკაჩა მარგარიტა", "ფოკაჩები", 18, 180, {"dough": 0.22, "tomato": 0.08, "mozzarella": 0.09, "oil": 0.01}),
          "d7": ("ფოკაჩა როზმარინით", "ფოკაჩები", 9, 240, {"dough": 0.22, "oil": 0.015}),
          "d8": ("სალათი ბურატათი", "სალათები", 27, 44, {"burrata": 1, "tomato": 0.15, "rocket": 0.04, "oil": 0.015}),
          "d9": ("წყალი", "სასმელები", 3, 310, {"water": 1}), "d10": ("ესპრესო", "სასმელები", 6, 520, {"coffee": 0.009})}
DOUGH = {"flour": 0.62, "oil": 0.03}


def _unit(pid: str) -> float:
    return GOODS[pid][2] if pid in GOODS else sum(GOODS[k][2] * q for k, q in DOUGH.items())


def settings() -> dict:
    """For this restaurant it is always 25 December 2026, about noon: the numbers, and so the right answers, never change."""
    return {"BOG_CLIENT_ID": "sample", "BOG_CLIENT_SECRET": "sample", "TZ_OFFSET": str((DAY - datetime.now(UTC)).total_seconds() / 3600)}


async def fill(env: Env) -> None:
    day = date.fromisoformat(today(env))

    def ago(n):
        return (day - timedelta(days=n)).isoformat()

    async def put(key, value, live=False):
        await env.kv.put(key, {**value, "_at": ms()} if live else value)

    # ── the menu
    products = {k: [n, "GOODS", u, "პროდუქტები", None] for k, (n, u, _) in GOODS.items()} | {"dough": ["ფოკაჩის ცომი", "PREPARED", "კგ", "ნახევარფაბრიკატი", None]}
    products |= {k: [n, "DISH", "პორცია", g, p] for k, (n, g, p, _, _) in DISHES.items()}
    charts = {k: {"out": 1, "items": [list(x) for x in r.items()]} for k, (*_, r) in DISHES.items()} | {"dough": {"out": 1, "items": [list(x) for x in DOUGH.items()]}}
    await put("dash:cache:menu-base3", {"products": products, "charts": charts, "department": "", "recipesError": ""}, True)
    frm, to = ago(29), day.isoformat()
    rows = [{"id": k, "name": n, "qty": s, "revenue": s * p, "menuSum": s * p} for k, (n, _, p, s, _) in DISHES.items() if s]
    await put(f"dash:cache:menu-sales2:{frm}:{to}", {"rows": rows, "days": 30}, True)
    await put(f"dash:cache:menu-delivery1:{to}", {"lines": [], "pays": []}, True)
    now = ms()
    await put(menu.COSTS_KEY, {"unit": {k: [round(_unit(k), 4), now] for k in [*GOODS, "dough"]}, "dish": {k: [round(sum(_unit(i) * q for i, q in r.items()), 4), now] for k, (*_, r) in DISHES.items()}})

    # ── twelve months; the last one is not finished
    def month(back):
        y, m = day.year, day.month - back
        return f"{y - (m < 1)}-{m + 12 * (m < 1):02d}"

    part = day.day / 31
    months = []
    for back in range(11, -1, -1):
        inc = round((41000 + 900 * ((back * 5) % 7) - (2600 if back == 1 else 0)) * (part if back == 0 else 1), 2)
        share = 0.352 if back == 1 else 0.31
        months.append({"month": month(back), "income": inc, "cash": round(inc * 0.3, 2), "card": round(inc * 0.55, 2), "credit": round(inc * 0.15, 2), "shifts": 0, "cost": round(inc * share, 2),
                       "writeoffs": {"spoiled": 310.4 if back == 1 else 122.15, "expired": 64.3, "marketing": 150}})
    daily = {"wolt": {ago(n): round(160 + n % 7 * 11.5, 2) for n in range(70)}, "glovo": {ago(n): round(90 + n % 5 * 7.25, 2) for n in range(70)}, "bolt": {}}
    await put("dash:cache:monthly4", {"months": months, "source": "olap2", "costError": "", "writeoffError": "", "apps": daily}, True)
    week = [1180, 1050, 1120, 1240, 1690, 1930, 1610]
    days = [{"day": ago(n), "sum": week[(day - timedelta(days=n)).weekday()], "net": week[(day - timedelta(days=n)).weekday()]} for n in range(56, 0, -1)]
    await put(f"dash:cache:assist-days1:{ago(56)}:{ago(1)}", {"byDay": days}, True)
    await put(f"dash:cache:live4:{to}:{to}", {"total": 640.5, "orders": 31}, True)
    first = date.fromisoformat(month(2) + "-01")
    docs, kept = [], {}
    for app, rate in (("wolt", 0.29), ("glovo", 0.32)):
        for k in range(8):
            a = first + timedelta(days=15 * k)
            b = a + timedelta(days=14)
            if b >= day:
                break
            net = round(sum(v for d, v in daily[app].items() if a.isoformat() <= d <= b.isoformat()), 2) or 1500.0
            fee, i = round(net * rate, 2), f"{app}{k}"
            docs.append({"id": i, "src": app, "day": b.isoformat(), "files": [{"fid": i, "name": i + ".pdf"}], "links": [], "text": "", "from": app,
                         "subject": {"wolt": "Wolt payout report", "glovo": "Glovo invoicing report"}[app] + f" {a:%d.%m} – {b:%d.%m.%Y}"})
            kept[i] = {"v": 1, "n": 1, "rec": {"src": app, "no": i, "from": a.isoformat(), "to": b.isoformat(), "due": "", "gross": net, "promo": 0, "net": net, "adds": 0, "cash": 0, "carry": 0,
                                              "lines": [{"k": "commission", "label": "", "amt": fee, "vat": round(fee * 0.1525, 2)}], "payout": round(net - fee, 2)}}
    from app.services.apps import DOCS_KEY, INV_KEY

    await put(DOCS_KEY, {"items": docs})
    await put(INV_KEY, {"items": kept})
    await put("docs:sent", {d["id"]: {"at": d["day"] + "T10:00:00.000Z", "to": ["accountant@sample.test"]} for d in docs[:3]})
    await put("docs:send", {"to": ["accountant@sample.test"], "auto": False, "since": day.isoformat()[:8] + "01", "added": []})
    await put("gmail:auth", {"refresh": "sample", "email": "restaurant@sample.test", "canSend": True})
    await put("dash:data:fixed", {"categories": [
        {"id": "c1", "key": "rent", "name": "", "dueDay": "5", "providers": [{"id": "p", "name": "", "amount": 5200, "paid": {month(0): True, month(1): True}}]},
        {"id": "c2", "key": "salaries", "name": "", "dueDay": "28", "providers": [{"id": "p", "name": "", "amount": 11400, "paid": {month(1): True}}]},
        {"id": "c3", "key": "utilities", "name": "", "dueDay": "20", "providers": [{"id": "p", "name": "", "amount": 1350, "paid": {}}]}]})
    await put("dash:data:variable", {"entries": [{"id": "v1", "date": month(0) + "-01", "type": "jars", "name": "ქილები", "amount": 180, "paid": True},
                                                 {"id": "v2", "date": month(1) + "-11", "type": "packaging", "name": "ყუთები", "amount": 640, "paid": False}]})
    await put("dash:data:staff", {"employees": []})

    # ── suppliers: waybills and payments
    start = ago(80)
    sellers = {"400000101": "შპს ნიკალა", "400000102": "შპს ლაქტარი", "400000103": "შპს გემო პლიუსი", "400000104": "შპს ბოსტანი"}
    waybills = [("0900000001", "400000101", 1240.5, 62), ("0900000002", "400000101", 980, 33), ("0900000003", "400000101", 1105.25, 9), ("0900000004", "400000102", 640, 41),
                ("0900000005", "400000102", 715.8, 12), ("0900000006", "400000103", 2300, 25), ("0900000007", "400000104", 310, 18)]
    by: dict = {}
    for num, tin, amount, n in waybills:
        m = by.setdefault(ago(n)[:7], {"f": max(ago(n)[:7] + "-01", start), "s": {}, "w": [], "r": {}})
        s = m["s"].setdefault(tin, [sellers[tin], 0, 0, 0, 0, 0, 0])
        s[1], s[4] = s[1] + amount, s[4] + 1
        m["w"].append([num, tin, amount, ago(n), 1])
    await put("dash:rsge:waybills", {"v": 2, "returnType": "", "error": "", "codes": {}, "months": by})
    await put("dash:bank:settings", {"bogAccounts": [OUR], "historyFrom": start})
    await put("dash:bank:state2", {"cursors": {"bog:" + OUR: to}, "lastSyncAt": to + "T07:10:00.000Z", "errors": {}, "notes": {}})
    await put("dash:bank:rcp", {"t:400000101": ["შპს ნიკალა", "400000101", "GE22TB0000000000000002", "TBCBGE22", 0], "t:400000102": ["შპს ლაქტარი", "400000102", "GE33TB0000000000000003", "TBCBGE22", 0],
                                "t:300000001": ["შპს ქალაქის ენერგია", "300000001", "GE44TB0000000000000004", "TBCBGE22", 0], "c:GEMO PLUS": ["GEMO PLUS", "", "", "", 0]})
    pay = [("bog:1", 50, 124050, "t:400000101", "ინვოისი"), ("bog:2", 20, 50000, "t:400000101", "ინვოისი"), ("bog:3", 15, 64000, "t:400000102", "ინვოისი"), ("bog:4", 11, 41230, "t:300000001", "დენი")]
    rows = [[i, ago(n), t, rk, p] for i, n, t, rk, p in pay] + [["bog:5", ago(24), 230000, "c:GEMO PLUS", "card", ["3094", ago(24), "", "5411"], OUR]]
    for y in {r[1][:4] for r in rows}:
        await put("dash:bank:v2:" + y, [r for r in rows if r[1][:4] == y])
