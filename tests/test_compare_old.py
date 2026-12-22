"""The new Python code against the OLD JavaScript code: same data in, same answer out.

Each test runs the old function through Node (js_compare/run.mjs) and the new one in Python, on identical data.
"""

import pytest

from app.integrations import rsge
from app.services import bank, debts, docs, menu, salaries, stockrs, waybills
from js_compare.harness import needs_node, run_js, same

pytestmark = needs_node

# ── made-up test data (no real names, accounts or codes) ─────────────────────
ENV = {"COMPANY_TIN": "400000001", "BOG_CLIENT_ID": "id", "BOG_CLIENT_SECRET": "secret", "TZ_OFFSET": "4"}
OUR_IBAN = "GE11BG0000000000000001"
STORE = {
    "dash:bank:settings": {"bogAccounts": [OUR_IBAN], "historyFrom": "2026-09-01"},
    "dash:bank:state2": {"cursors": {"bog:" + OUR_IBAN: "2026-10-20"}, "lastSyncAt": "2026-10-21T10:00:00.000Z", "errors": {}, "notes": {}},
    "dash:data:staff": {"employees": [{"id": "e1", "name": "თანამშრომელი", "pid": "01001000009", "iban": ""}]},
    "dash:rsge:waybills": {"v": 2, "returnType": "5", "error": "", "codes": {}, "months": {
        "2026-09": {"f": "2026-09-01",
                    "s": {"10010000001": ["ი/მ ფიზიკური პირი", 30, 0, 0, 1, 0, 0],
                          "405000002": ["Nikora Trade LLC", 0, 120.5, 0, 0, 2, 0],
                          "204000001": ["შპს ძმები", 100, 0, 15, 1, 0, 1]},
                    "w": [["0000000101", "10010000001", 30, "2026-09-03", 1], ["0000000102", "405000002", 70.5, "2026-09-04", 0],
                          ["0000000103", "405000002", 50, "2026-09-05", 0], ["0000000104", "204000001", 100, "2026-09-06", 1],
                          ["0000000105", "204000001", 15, "2026-09-07", -1]],
                    "r": {"2026-09-01": {"204000001": ["შპს ძმები", 10, 1]}}},
        "2026-10": {"f": "2026-10-01",
                    "s": {"400000003": ["შპს ალტა", 49.99, 0, 0, 1, 0, 0], "204000001": ["შპს ძმები", 0, 40, 0, 0, 1, 0],
                          "300000004": ["შპს მაღაზია", 12.34, 0, 0, 1, 0, 0]},
                    "w": [["0000000201", "400000003", 49.99, "2026-10-08", 1], ["0000000202", "204000001", 40, "2026-10-02", 0],
                          ["0000000203", "300000004", 12.34, "2026-10-10", 1]]}}},
    "dash:bank:rcp": {
        "t:204000001": ["შპს ძმები", "204000001", "GE22TB0000000000000002", "TBCBGE22", 0],
        "i:GE33BG0000000000000003": ["ნიკორა ტრეიდი", "", "GE33BG0000000000000003", "", 0],
        "t:400000001": ["ჩვენი კომპანია", "400000001", "GE44BG0000000000000004", "", 1],
        "i:GE55NB0000000000000005": ["სახაზინო", "", "GE55NB0000000000000005", "TRESGE22", 0],
        "t:01001000009": ["თანამშრომელი", "01001000009", "GE66BG0000000000000006", "", 0],
        "n:someone": ["Someone", "", "", "", 0],
        "t:300000009": ["შპს უცნობი", "300000009", "GE77BG0000000000000007", "", 0],
        "c:ALTA": ["ALTA", "", "", "", 0],
        "c:SHOP X": ["SHOP X", "", "", "", 0],
        "t:01001000010": ["გიორგი გიორგაძე", "01001000010", "GE88BG0000000000000008GEL", "", 0],
        "i:GE88BG0000000000000008": ["გიორგი გიორგაძე", "", "GE88BG0000000000000008", "", 0],
    },
    "dash:bank:v2:2026": [
        ["bog:1", "2026-10-05", 10000, "t:204000001", "ინვოისი 1"],
        ["bog:2", "2026-10-05", 150, "t:204000001", "საკომისიო"],
        ["tbc:3", "2026-10-06", 50, "i:GE33BG0000000000000003", "გადარიცხვის საკომისიო 0.5"],
        ["tbc:4", "2026-10-07", 7000, "i:GE33BG0000000000000003", "payment"],
        ["bog:5", "2026-10-08", 20000, "t:400000001", "own"],
        ["bog:6", "2026-10-09", 3000, "t:300000009", "საქვეანგარიშო შპს ძმები"],
        ["bog:7", "2026-10-10", 4999, "c:ALTA", "card", ["3094", "2026-10-09", "ალტა", "5732"], OUR_IBAN],
        ["bog:8", "2026-10-11", 1234, "c:SHOP X", "card", ["3094", "2026-10-11", "", "5411"], OUR_IBAN],
        ["bog:9", "2026-08-01", 999, "t:204000001", "before the start"],
        ["tbc:10", "2026-10-12", 8000, "t:300000009", "rent"],
        ["bog:11", "2026-10-13", 500, "i:GE55NB0000000000000005", "tax"],
        ["bog:12", "2026-10-14", 150000, "t:01001000009", "ხელფასი ოქტომბერი"],
        ["bog:13", "2026-10-15", 90000, "t:01001000010", "ხელფასი"],
        ["tbc:14", "2026-10-16", 91000, "i:GE88BG0000000000000008", "ხელფასი ნოემბერი"],
        ["bog:15", "2026-10-17", 200, "n:someone", "bank fee"],
    ],
    "dash:debts2:decisions": {"rcp": {}, "tx": {"tbc:10": {"to": "x", "at": "2026-10-12", "rk": "t:300000009", "comment": "ქირა"}},
                              "sup": {}, "manual": [{"id": "m1", "tin": "405000002", "amount": 50, "date": "2026-10-01", "comment": "ნაღდი"}]},
    "dash:exp:marks": {"ids": {"bog:13": 1}, "rks": {}},
}


async def seed(env):
    for k, v in STORE.items():
        await env.kv.put(k, v)


async def test_debts_same_as_old(make_env_with):
    old = run_js("debts.js", [("buildDebts", ["$env"])], STORE, ENV)[0]
    env = await make_env_with(**ENV)
    await seed(env)
    new = await debts.build_debts(env)
    assert same(new, old)
    # and the data really went through the interesting paths
    assert new["total"] > 0 and new["cards"]["auto"] == 1 and new["problems"]["purpose"] and new["noWaybill"]["other"]


async def test_debts_decisions_same_as_old(make_env_with):
    """A few of the CEO's decisions, then the whole Debts answer again."""
    steps = [{"kind": "assign", "rk": "c:SHOP X", "to": "s:300000004"},
             {"kind": "assign", "rk": "t:300000009", "to": "w:999999999", "id": "bog:6"},
             {"kind": "reject", "rk": "i:GE33BG0000000000000003", "tins": ["405000002"]},
             {"kind": "debt", "tin": "10010000001"},
             {"kind": "assign", "rk": "x", "to": "bad"}]
    old_store = dict(STORE)
    old_answers = []
    for s in steps:
        r = run_js("debts.js", [("saveDecision", ["$env", s])], old_store, ENV)
        old_answers.append(r[0])
    env = await make_env_with(**ENV)
    await seed(env)
    new_answers = [await debts.save_decision(env, s) for s in steps]
    assert same(new_answers, old_answers)
    # replay the decisions in the old code, then compare the full answer
    dec = await env.kv.get(debts.KEY, "json")
    old = run_js("debts.js", [("buildDebts", ["$env"])], {**STORE, debts.KEY: dec}, ENV)[0]
    assert same(await debts.build_debts(env), old)


async def test_salaries_same_as_old(make_env_with):
    old = run_js("salaries.js", [("buildSalaries", ["$env"])], STORE, ENV)[0]
    env = await make_env_with(**ENV)
    await seed(env)
    new = await salaries.build_salaries(env)
    assert same(new, old)
    assert len(new["people"]) >= 1


async def test_waybill_totals_same_as_old(make_env_with):
    old = run_js("waybills.js", [("waybillTotals", ["$env"])], STORE, ENV)[0]
    env = await make_env_with(**ENV)
    await seed(env)
    assert same(await waybills.waybill_totals(env), old)


def test_card_texts_same_as_old():
    texts = [
        ["გადახდა - თანხა: GEL499.00; ობიექტი: Alta, Tbilisi, 5 STREET; MCC:5732; თარიღი: 04/11/2026 19:21; ბარათის No: ****3094; …"],
        ["გადახდა - თანხა: GEL 499 საკომისიო: 0; MCC: 5732; ობიექტი: ალტა; თარიღი: 04/11/2026 19:21:13; ბარათის ნომერი: 55832*******3094", "x"],
        ["გადახდა - თანხა: GEL 584; MCC: 7622; მერჩანტის დასახელება: SOME LTD; ავტორიზაციის თარიღი: 08/11/2025 17:43:33; ბარათის ნომერი: 55832*******3094"],
        ["no card here"], [None, "", "ბარათის No: ****1234"],
    ]
    old = run_js("bank.js", [("parseCard", [t]) for t in texts])
    assert same([bank.parse_card(t) for t in texts], old)


def test_rsge_xml_same_as_old():
    xml = ('<?xml version="1.0"?><soap:Envelope xmlns:soap="x"><soap:Body><get_waybillsResponse xmlns="http://tempuri.org/">'
           '<get_waybillsResult>&lt;WAYBILL_LIST&gt;&lt;WAYBILL&gt;&lt;ID&gt;1&lt;/ID&gt;&lt;FULL_AMOUNT&gt;12.5&lt;/FULL_AMOUNT&gt;'
           '&lt;SELLER_NAME&gt;შპს &amp;quot;ძმები&amp;quot;&lt;/SELLER_NAME&gt;&lt;/WAYBILL&gt;&lt;/WAYBILL_LIST&gt;</get_waybillsResult>'
           '</get_waybillsResponse><x a="1"/><![CDATA[raw <text>]]></soap:Body></soap:Envelope>')

    def tree(n):
        return None if n is None else {"tag": n.tag, "children": [tree(c) for c in n.children], "text": n.text}

    old = run_js("rsge.js", [("parseXml", [xml]), ("normalizeWaybillNumber", ["ელ-0988938607"]),
                             ("normalizeWaybillNumber", ["EL 0988938607/1"]), ("xmlEscape", ['a<b>&"\''])])
    inner = rsge.parse_xml(rsge.find_deep(rsge.parse_xml(xml), "get_waybillsResult").text)
    old_inner = run_js("rsge.js", [("parseXml", [rsge.find_deep(rsge.parse_xml(xml), "get_waybillsResult").text])])[0]
    assert same([tree(rsge.parse_xml(xml)), rsge.normalize_waybill_number("ელ-0988938607"), rsge.normalize_waybill_number("EL 0988938607/1"),
                 rsge.xml_escape('a<b>&"\'')], old)
    assert same(tree(inner), old_inner)


def test_menu_math_same_as_old():
    lines = [["wolt", "2026-10-01", 1, "d1", 2, 30, 30], ["wolt", "2026-10-10", 2, "d1", 1, 15, 12],
             ["glovo", "2026-10-11", 3, "d1", 1, 16, 16], ["bolt", "2026-09-01", 4, "d2", 3, 27, 27]]
    old = run_js("menu.js", [("deliveryPrices", [lines, "2026-10-01", "2026-10-11"]), ("deliveryPrices", [lines, "2026-09-01", "2026-09-30"])])
    assert same([menu.delivery_prices(lines, "2026-10-01", "2026-10-11"), menu.delivery_prices(lines, "2026-09-01", "2026-09-30")], old)


def test_documents_helpers_same_as_old():
    html = ('<html><head><title>x</title></head><body><p>Hello&nbsp;<b>there</b></p><a href="https://x.test/a.xlsx">Download XLSX</a>'
            '<a href=\'https://x.test/b\'>საფასურის დოკუმენტი</a><a href="http://no">pdf</a><a href="https://x.test/c">CSV file</a></body></html>')
    calls = [("classify", ["Wolt <info@wolt.com>", "Your Wolt payout report 1"]), ("classify", ["info@wolt.com", "Fwd: payout report"]),
             ("classify", ["Bolt <info@bolt.eu>", "ყოველკვირეული ანგარიში Bolt Food-სგან"]), ("classify", ["x@y.z", "payout report"]),
             ("findPeriod", ["Report 01/10/2026 - 07.10.2026"]), ("findPeriod", ["none"]),
             ("htmlToText", [html]), ("downloadLinks", [html]), ("decodeEntities", ["&#x10D0;&#4304;&amp;&bogus;"]),
             ("encodeWords", ["GLOVO GEORGIA - Invoicing Report ქართული სათაური რომელიც გრძელია"]), ("encodeWords", ["short"])]
    old = run_js("docs.js", [(fn, args) for fn, args in calls])
    new = [docs.classify(*calls[0][1]), docs.classify(*calls[1][1]), docs.classify(*calls[2][1]), docs.classify(*calls[3][1]),
           docs.find_period(calls[4][1][0]), docs.find_period(calls[5][1][0]), docs.html_to_text(html), docs.download_links(html),
           docs.decode_entities(calls[8][1][0]), docs.encode_words(calls[9][1][0]), docs.encode_words("short")]
    for i, (a, b) in enumerate(zip(new, old, strict=True)):
        assert same(a, b), (calls[i][0], a, b)


def test_storage_matching_same_as_old():
    pairs = [("შპს ლაქტალისი (204000001)", "204000001", "x"), ("ბლექსი", "", "შპს ბლექ სი"), ("ლაქტალისი", "", "ლაქტალის"),
             ("", "1", "any"), ("Nikora", "", "შპს ნიკორა")]
    old = run_js("stockrs.js", [("sameSeller", list(p)) for p in pairs] + [("codesOf", ["180 და 204"]), ("codesOf", ["CARDOLC cr001"]),
                                                                            ("famOf", ["Кг."]), ("rsUnitLabel", ["3"])])
    new = [stockrs.same_seller(*p) for p in pairs] + [stockrs.codes_of("180 და 204"), stockrs.codes_of("CARDOLC cr001"),
                                                       stockrs.fam_of("Кг."), stockrs.rs_unit_label("3")]
    assert same(new, old)


@pytest.mark.parametrize("months", [("2026-09-15", "2026-12-21"), ("2025-12-31", "2026-02-01")])
def test_months_and_pieces(months):
    """The month list and the 3-day pieces (pure date math, checked by hand against the old rules)."""
    lst = waybills.months_between(*months)
    assert lst[0]["from"] == months[0] and lst[-1]["ym"] == months[1][:7]
    for m in lst:
        pieces = waybills.pieces_of(m, "2099-01-01")
        assert pieces[0][0] == m["from"] and pieces[-1][1] == m["to"]
