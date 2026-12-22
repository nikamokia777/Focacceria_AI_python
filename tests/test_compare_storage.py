"""PriceCheck Storage and MyStorage: the new Python code against the OLD JavaScript code, on the same made-up data."""

import pytest

from app.services import mystorage, orders
from js_compare.harness import needs_node, run_js, same

pytestmark = needs_node

ENV = {"TZ_OFFSET": "4"}

# ── shopping lists and product names ─────────────────────────────────────────
ORDER_TEXTS = [
    "რუკოლა 2კგ\nჩერი პომიდორი 3 კგ\n- მოცარელა 125გ 4 ცალი",
    "შეკვეთა:\n2კგ რუკოლა\n3 ჩერი პომიდორი",
    "კვერცხი x30; რძე - 2 ლ",
    "გამარჯობა როგორ ხარ",
    "რუკოლა 0კგ",
    "1. ფქვილი 25,5 kg\n2) შაქარი 3 ყუთი\n• ზეთი 2 ბოთ.",
    "ბულგ წიწ 2 კგ\nხახვი 1.5 ტონა",
]
PRODUCTS = [{"id": 1, "name": "რუკოლა", "nameRs": "რუკოლა ახალი"}, {"id": 2, "name": "ჩერი პომიდორი", "nameRs": ""},
            {"id": 3, "name": "ბულგარული წიწაკა", "nameRs": "წიწაკა ბულგარული"}, {"id": 4, "name": "მოცარელა", "nameRs": "Mozzarella 125g"},
            {"id": 5, "name": "ფქ", "nameRs": ""}]
NAMES = ["რუკოლა", "ჩერი", "ბულგ წიწ", "mozzarella 125g", "პომიდორი ჩერი", "ფქ", "ფ", "მოცარ"]


def test_order_messages_same_as_old():
    calls = [("parseOrderMessage", [t]) for t in ORDER_TEXTS] + [("matchProduct", [PRODUCTS, n]) for n in NAMES] \
        + [("normName", ["  Ჩერი-პომიდორი (ახალი)/კგ "]), ("normalizeUnit", ["კგ."]), ("normalizeUnit", ["ტონა"]), ("normalizeUnit", [""])]
    old = run_js("orders.js", calls)
    new = [orders.parse_order_message(t) for t in ORDER_TEXTS] + [orders.match_product(PRODUCTS, n) for n in NAMES] \
        + [orders.norm_name("  Ჩერი-პომიდორი (ახალი)/კგ "), orders.normalize_unit("კგ."), orders.normalize_unit("ტონა"), orders.normalize_unit("")]
    for i, (a, b) in enumerate(zip(new, old, strict=True)):
        assert same(a, b), (calls[i], a, b)


# ── Telegram „მივიღეთ:“ / „მოვამზადეთ:“ messages ─────────────────────────────
MY_TEXTS = ["მივიღეთ:\nპომიდორი 3 კგ 15 ლარი\nხახვი 2კგ 4₾\n- ნიორი 500 გრ 6", "მოვამზადეთ: პესტო 2 კგ\nსოუსი 1.5",
            "ვიყიდეთ ზეთი 2 ლ 18 gel", "გამარჯობა", "cooked\nპესტო 300გ", "მივიღეთ\n10% ცხიმიანი რძე 2 ლ 7 ლარი\n5"]
ITEMS = [{"id": "a1", "name": "ფქვილი", "unit": "კგ"}, {"id": "a2", "name": "პომიდორი", "unit": "კგ"},
         {"id": "a3", "name": "ზეითუნის ზეთი", "unit": "ლ"}, {"id": "s1", "name": "პესტო ნ/ფ", "unit": "კგ", "semi": True},
         {"id": "s2", "name": "პომიდორის სოუსი*", "unit": "კგ", "semi": True}, {"id": "a4", "name": "ნიორი", "unit": "ც"}]


def test_my_messages_same_as_old():
    calls = [("myKind", [t]) for t in MY_TEXTS] + [("parseMyMessage", [t]) for t in MY_TEXTS] + [("parseMyMessage", ["ფქვილი 2 კგ", "buy"])]
    old = run_js("mystorage.js", calls)
    new = [mystorage.my_kind(t) for t in MY_TEXTS] + [mystorage.parse_my_message(t) for t in MY_TEXTS] + [mystorage.parse_my_message("ფქვილი 2 კგ", "buy")]
    for i, (a, b) in enumerate(zip(new, old, strict=True)):
        assert same(a, b), (calls[i], a, b)
    # the names → storage items, and the amounts in the item's unit
    lines = [ln for m in new[len(MY_TEXTS):] if m for ln in m["lines"]]
    aliases = {orders.norm_name("ხახვი"): "a1"}
    calls = [("resolveName", [ln["name"], k, ITEMS, aliases]) for ln in lines for k in ("buy", "cook")] \
        + [("toItemQty", [ln, it]) for ln in lines for it in ITEMS[:4]]
    old = run_js("mystorage.js", calls)
    new = [mystorage.resolve_name(ln["name"], k, ITEMS, aliases) for ln in lines for k in ("buy", "cook")] \
        + [mystorage.to_item_qty(ln, it) for ln in lines for it in ITEMS[:4]]
    for i, (a, b) in enumerate(zip(new, old, strict=True)):
        assert same(a, b), (calls[i][0], calls[i][1][:2], a, b)


# ── MyStorage math ───────────────────────────────────────────────────────────
BASE = {"products": {"d1": ["პიცა", "", "DISH"], "s1": ["პესტო", "", "PREPARED"], "s2": ["სოუსი", "", "PREPARED"],
                     "s3": ["ცომი", "", "PREPARED"], "a1": ["ფქვილი", "", "GOODS"], "a2": ["პომიდორი", "", "GOODS"], "a3": ["ზეთი", "", "GOODS"]},
        "charts": {"d1": {"out": 1, "items": [["s1", 0.05], ["a1", 0.2], ["s2", 0.1], ["s3", 0.3]]},
                   "s1": {"out": 2, "items": [["a2", 1.5], ["a3", 0.6]]},
                   "s2": {"out": 1, "items": [["a2", 0.5]], "writeoff": "DIRECT"},
                   "s3": {"out": 1, "items": [["a1", 0.7], ["a3", 0.05]]}}}
DISH_DAYS = {"2026-10-05": {"d1": 10}, "2026-10-07": {"d1": 4, "zz": 1}}
STATE = {"t0": "2026-10-01", "base": {"a1": 10, "s1": 1}, "edits": {"a2": [["2026-10-05T10:00", 2, 0, 2, "x"]], "s3": [["2026-09-20T10:00", 1, None, 1, ""]]}}


def test_my_math_same_as_old():
    calls = [("semiFix", [BASE, DISH_DAYS, {"s1": "2026-10-01", "s2": "2026-10-06"}]), ("semiFix", [BASE, DISH_DAYS, {}])]
    old = run_js("mystorage.js", calls)
    new = [mystorage.semi_fix(BASE, DISH_DAYS, {"s1": "2026-10-01", "s2": "2026-10-06"}), mystorage.semi_fix(BASE, DISH_DAYS, {})]
    assert same(new, old)
    x = {"buys": [["2026-10-03T09:00", 3], ["2026-09-30T09:00", 1]], "cooks": [["2026-10-06T12:00", 2]], "uses": [["2026-10-06T12:00", 0.6]],
         "fix": {"2026-10-05": 0.25, "2026-09-29": 9}}
    lines = [{"at": "2026-10-02T08:00", "amt": 5, "n": "0000000101"}, {"at": "2026-10-04T08:00", "amt": None, "n": "0000000102"},
             {"at": "2026-09-30T08:00", "amt": 7, "n": "0000000100"}]
    out_days = {"2026-10-03": [1.2, 0.3], "2026-09-30": [5, 5], "2026-10-08": [2, 0]}
    calls = [("itemAt", ["a2", STATE, lines, out_days, "9999-12-31", x]), ("itemAt", ["a2", STATE, lines, out_days, "2026-10-06", x]),
             ("itemAt", ["a1", STATE, [], None]), ("itemAt", ["zz", STATE, [], {}]), ("itemAt", ["s3", STATE, [], {}, "9999-12-31", None])]
    old = run_js("mystorage.js", calls)
    new = [mystorage.item_at("a2", STATE, lines, out_days, "9999-12-31", x), mystorage.item_at("a2", STATE, lines, out_days, "2026-10-06", x),
           mystorage.item_at("a1", STATE, [], None), mystorage.item_at("zz", STATE, [], {}), mystorage.item_at("s3", STATE, [], {}, "9999-12-31", None)]
    for i, (a, b) in enumerate(zip(new, old, strict=True)):
        assert same(a, b), (i, a, b)
    take = {"rows": [["a1", "ფქვილი", "კგ", 8, 8.2, 7.9], ["a2", "პომიდორი", "კგ", 3, 3.0002, None], ["a3", "ზეთი", "ლ", 1, 2, 1]],
            "done": {"s:a1": "2026-10-02T10:00"}}
    assert same(mystorage.take_lines(take), run_js("mystorage.js", [("takeLines", [take])])[0])


def test_cook_uses_same_as_old():
    """cookUses needs a Set: the old function is called through a tiny wrapper module."""
    from pathlib import Path

    from js_compare.harness import OLD_SRC
    wrapper = OLD_SRC / "_test_cookuses.mjs"
    wrapper.write_text('import { cookUses } from "./mystorage.js";\n'
                       "export const cu = (base, id, qty, tracked) => cookUses(base, id, qty, new Set(tracked));\n", encoding="utf-8")
    try:
        cases = [("d1", 3, ["s1"]), ("d1", 3, []), ("s1", 2, []), ("a1", 2, [])]
        old = run_js(Path(wrapper).name, [("cu", [BASE, *c]) for c in cases])
        new = [mystorage.cook_uses(BASE, i, q, set(t)) for i, q, t in cases]
        assert same(new, old)
    finally:
        wrapper.unlink()


# ── whole answers, from the stored data (no Syrve: its error text is part of the answer) ──
LOG = [
    {"kind": "waybill", "token": "w1", "status": "approved", "number": "0000000101", "seller": "შპს ძმები", "sellerTin": "204000001",
     "decidedAt": "2026-10-02T06:00:00.000Z", "rows": [{"n": "ფქვილი უმაღლესი", "c": "", "u": "კგ", "q": "25", "p": "1.7"},
                                                       {"n": "უცნობი რამე", "c": "X9", "u": "ცალი", "q": 3, "p": 2}]},
    {"kind": "waybill", "token": "w2", "status": "pending", "number": "0000000102", "seller": "შპს ძმები", "sellerTin": "204000001", "rows": []},
    {"kind": "waybill", "token": "w3", "status": "approved", "number": "0000000099", "seller": "შპს სხვა", "sellerTin": "400000003",
     "decidedAt": "2026-09-20T06:00:00.000Z", "rows": [{"n": "ძველი", "c": "", "u": "კგ", "q": 1, "p": 1}]},
    {"kind": "order", "token": "o1", "status": "approved"},
]
STORE = {
    "waybill_log": LOG,
    "my:state": STATE,
    "my:wb": {"items": {"w9": {"n": "0000000050", "seller": "შპს ძველი", "tin": "", "at": "2026-10-03T11:00", "lines": [["პომიდორი", "", "2", 4, 12]]}}},
    "my:takes": [{"id": "t2", "at": "2026-10-08T09:00", "day": "2026-10-07", "mode": "close", "b": "2026-10-08", "file": "", "first": False,
                  "rows": [["a1", "ფქვილი", "კგ", 8, 8.2, 7.9]], "miss": ["უცნობი"], "done": {"s:a1": "2026-10-08T09:10"}},
                 {"id": "t1", "at": "2026-10-01T08:00", "day": "2026-10-01", "mode": "open", "b": "2026-10-01", "file": "x.xlsx", "first": True,
                  "hasFile": True, "rows": [["a1", "ფქვილი", "კგ", 10, 9.5, None]], "miss": [], "done": {}}],
    "my:tg": {"buys": [{"id": "b1", "at": "2026-10-03T09:00", "by": "x", "name": "პომიდორი", "rawQty": 3, "rawUnit": "კგ", "item": "a2", "qty": 3, "total": 15},
                       {"id": "b2", "at": "2026-10-04T09:00", "by": "x", "name": "რაღაც", "rawQty": 1, "rawUnit": "", "item": None, "qty": None, "total": 5},
                       {"id": "b3", "at": "2026-09-25T09:00", "by": "x", "name": "პომიდორი", "rawQty": 2, "rawUnit": "კგ", "item": "a2", "qty": 2, "total": 8}],
              "cooks": [{"id": "c1", "at": "2026-10-06T12:00", "by": "x", "name": "პესტო", "rawQty": 2, "rawUnit": "კგ", "item": "s1", "qty": 2, "shelf": 3,
                         "uses": [["a2", 1.5], ["a3", 0.6]]},
                        {"id": "c2", "at": "2026-10-07T12:00", "by": "x", "name": "პესტო", "rawQty": 1, "rawUnit": "კგ", "item": "s1", "qty": 1, "shelf": None,
                         "uses": [["a2", 0.75]]}]},
    "my:shelf": {"s1": 4},
    "my:alias": {"რაღაც": "a1"},
}
CTX = {"items": ITEMS, "cfg": {"items": {"a1": {"prods": [11]}, "a2": {"prods": []}}},
       "products": [{"id": 11, "name": "ფქვილი", "nameRs": "ფქვილი უმაღლესი", "supplier": "შპს ძმები (204000001)", "code": ""},
                    {"id": 12, "name": "პომიდორი", "nameRs": "", "supplier": "", "code": ""}]}


async def _seeded(make_env_with):
    env = await make_env_with(**ENV)
    for k, v in STORE.items():
        await env.kv.put(k, v)
    return env


async def test_my_pages_same_as_old(make_env_with):
    calls = [("myOverview", ["$env", CTX]), ("myItem", ["$env", "a2", "2026-09-01", "2026-10-10", CTX]),
             ("myItem", ["$env", "a1", "2026-10-02", "2026-10-03", CTX]), ("myTg", ["$env", "2026-10-01", "2026-10-10", CTX])]
    old = run_js("mystorage.js", calls, STORE, ENV)
    env = await _seeded(make_env_with)
    new = [await mystorage.my_overview(env, CTX), await mystorage.my_item(env, "a2", "2026-09-01", "2026-10-10", CTX),
           await mystorage.my_item(env, "a1", "2026-10-02", "2026-10-03", CTX), await mystorage.my_tg(env, "2026-10-01", "2026-10-10", CTX)]
    for i, (a, b) in enumerate(zip(new, old, strict=True)):
        assert same(a, b), (calls[i][0], a, b)
    assert new[0]["unmatched"] and new[1]["moves"] and new[3]["cooks"]
    # the approved waybills were copied (w9 was already kept), the pending one was not
    assert sorted((await env.kv.get(mystorage.WB_KEY, "json"))["items"]) == ["w1", "w3", "w9"]


@pytest.mark.parametrize("body", [
    {"action": "confirm", "take": "t2", "side": "m", "ids": ["a1", "zz"]},
    {"action": "delete", "take": "t2"},
    {"action": "delete", "take": "t1"},
    {"action": "file", "take": "t2", "name": "ნაშთი.xlsx", "data": "UEsDBA=="},
    {"action": "file", "take": "t2", "data": "not base64!"},
    {"action": "nope", "take": "t2"},
    {"action": "confirm", "take": "zz"},
])
async def test_take_actions_same_as_old(make_env_with, body):
    """Stocktake buttons: the stored result (or the error) matches the old code."""
    from js_compare.harness import OLD_SRC
    wrapper = OLD_SRC / "_test_take.mjs"
    wrapper.write_text('import { takeAction, loadTakes } from "./mystorage.js";\n'
                       "export async function go(env, body) {\n"
                       "  try { await takeAction(env, body, async () => 5); } catch (e) { return { error: e.message }; }\n"
                       '  return { takes: await loadTakes(env), state: await env.STORE.get("my:state", "json") };\n}\n', encoding="utf-8")
    try:
        old = run_js(wrapper.name, [("go", ["$env", body])], STORE, ENV)[0]
    finally:
        wrapper.unlink()
    env = await _seeded(make_env_with)

    async def five(_pid):
        return 5

    try:
        await mystorage.take_action(env, body, five)
        new = {"takes": await mystorage.load_takes(env), "state": await env.kv.get(mystorage.STATE_KEY, "json")}
    except mystorage.MyError as e:
        new = {"error": str(e)}
    # the time a line is confirmed is "now": compare everything else
    for d in (old, new):
        for t in d.get("takes") or []:
            t["done"] = {k: ("now" if v != "2026-10-08T09:10" else v) for k, v in t["done"].items()}
    assert same(new, old)
