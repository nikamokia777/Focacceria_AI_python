"""Linking rs.ge waybill lines to Syrve storage items (port of stockrs.js; used by MyStorage).

A storage item is linked to PriceCheck products (one item can have several, e.g. two suppliers): set on the page
(stock:cfg items[id].prods), else the matches agreed with the owner (DEFAULT_PRODS). A waybill line belongs to a product
when its rs.ge code is one of the product's codes AND the seller is the product's supplier; a product without a code
matches the rs.ge name exactly.

Units: rs.ge კგ / გრ / ტ / ლ lines are converted directly. A line in pieces uses the product's typed „ზომა (ნეტო)“,
else a factor learned from Syrve earlier (stock:rsfactor), else pieces → pieces 1 : 1. Otherwise it can't be counted.
"""

import re

from app.core.js import js_str, to_num
from app.services.names import name_key, same_key, similar_key

FACTOR_KEY = "stock:rsfactor"

# The matches agreed with the owner on 14 Nov 2026: Syrve product id → PriceCheck product ids.
DEFAULT_PRODS = {
    "dc9335ab-abe7-4f2c-b207-6b17774ef49d": [1],       # ფისტა *
    "49202d03-a524-4a50-9167-607cd163f582": [2],       # ნუში *
    "d8f3c3e5-7b83-4899-bcbf-1e95ca7e4f1d": [15],      # თხილი *
    "359c618e-afc2-bd64-019d-49b1adc6e034": [3],       # ზეითუნის ზეთი ექსტრა*
    "558ff6da-8f49-4327-86b0-d83b110ae3f5": [35],      # ზეითუნის ზეთი*
    "a87e6643-aaa8-434f-90a6-d18f1c1101d7": [4],       # ბალზამიკო*
    "8f944f29-436f-469e-a8bc-0f3cc6fc50a2": [6],       # არტიშოკი *
    "2aa6fe6b-20e7-42df-9a8f-f7eef5256d46": [5, 34],   # მზეზე გამომშრალი პომიდორი *
    "359c618e-afc2-bd64-019c-d4f8eba1f36d": [7],       # პროშუტო გრან სასო (კრუდო) *
    "359c618e-afc2-bd64-019c-d4f8eba1f357": [8],       # პროშუტო კოტო *
    "da003390-4251-42d2-bbf7-abef8d4f5067": [9],       # მორტადელა *
    "359c618e-afc2-bd64-019d-140dee30979f": [10, 31],  # სალიამი სალსიჩა *(PICCANTE)
    "359c618e-afc2-bd64-019c-d4f8eba1f57a": [11, 32],  # სალიამი მილანო *(SALAME MILANO/NAPOLI)
    "9694941b-b705-43da-9691-8312d41bd210": [14],      # მასკარპონე *
    "b3bf866f-e9ad-4202-8192-1cd5b8ae583a": [16],      # ლურჯი ობიანი *
    "3b9c813f-3b7b-4799-b803-317109ace17c": [37, 13],  # პარმეზანი *
    "33c087ab-4526-4f92-94ec-ad58045c15a2": [24],      # სტრაჩატელა *
    "b54f763c-a17f-442f-9751-f479b1d9f5c0": [25],      # მოცარელას ბურთები *
    "ad880bf4-0cbb-44bf-9f65-87021464b723": [21],      # ნაღები 35% *
    "61aebfd2-9d75-4bda-b955-2883c3e203f0": [22, 42],  # კარაქი *
    "359c618e-afc2-bd64-019c-d4f8eba1f595": [20],      # რძე ჩვ *
    "359c618e-afc2-bd64-019c-d4f8eba1f37e": [46],      # რძე ყავის *
    "117b89c9-d748-412f-8dad-753d67dc0aa4": [45],      # ყავა მარცვალი*
    "359c618e-afc2-bd64-019c-d4f8eba1f96d": [18],      # რომი კაპიტან მორგანი ლ *
    "a51f5c42-1a90-4054-86e6-6e465d38450b": [26],      # შავი ზეთისხილი *
    "601fc121-e219-4f53-a3c5-885af74371e9": [23, 38],  # ნუტელა*
    "d4cb95a9-f303-4846-a0d2-f4698a967bf7": [27],      # კენკრა კგ *
    "3df10752-3b18-4611-950e-a7a3586b507a": [28],      # სემოლა*
    "c232d3f1-4cb7-451b-a1e9-d5550498f023": [30],      # ფქვილი კაპუტო*
    "1d18db6e-5903-4780-987a-0137cc4fe8c4": [39],      # ფქვილი მადლი*
    "1cfe2ed9-c981-48b5-a1ce-2b6841f2a58f": [33],      # პომიდორი *
    "99e49d16-6ac9-4eed-9a6f-a1485edcb878": [43],      # სავოიარდი* (ტირამისუს ჩხირები)
    "d05d0b3b-5ce1-4c62-98d2-522e7c2e99c3": [47],      # მარილი*
    "b5038b6a-9ac6-47a6-890f-3f4f433891c5": [41],      # მინის ქილა
    "d6f82fb3-914a-4c0a-a267-0b8b311db605": [12],      # ტრუფელი*
    "32298550-1cad-4dcb-840e-e8f917a8dbc1": [49],      # "22" საცხობი ქაღალდი ფურცლებად 40x60
}


def _num(v) -> float:
    return to_num(js_str("" if v is None else v).replace(",", ".", 1)) or 0


# ── units ────────────────────────────────────────────────────────────────────
def fam_of(unit) -> str:
    """Syrve unit name → family"""
    u = re.sub(r"\.$", "", js_str(unit or "").strip().lower())
    if u in ("кг", "kg", "კგ"):
        return "kg"
    if u in ("л", "l", "ლ", "lt"):
        return "l"
    if u in ("шт", "pcs", "pc", "ც", "ცალი"):
        return "pc"
    return ""


# rs.ge UNIT_ID → [family, factor to that family's base unit, label]
RS_UNITS = {"1": ["pc", 1, "ცალი"], "2": ["kg", 1, "კგ"], "3": ["kg", 0.001, "გრ"], "4": ["l", 1, "ლ"], "5": ["kg", 1000, "ტ"]}
NET_FAM = {"კგ": "kg", "ლ": "l", "ც": "pc"}


def rs_unit_label(uid) -> str:
    u = RS_UNITS.get(js_str(uid))
    return u[2] if u else ""


def convert(line: dict, product: dict | None, fam: str, factors: dict) -> dict:
    """One line's quantity in the Syrve item's unit: { amt, how } (how: unit | size | learned | pc; amt None when it can't)."""
    u = RS_UNITS.get(js_str(line.get("unitId")))
    if u and u[0] != "pc" and u[0] == fam:
        return {"amt": line["qty"] * u[1], "how": "unit"}
    if u and u[0] != "pc":
        return {"amt": None, "how": None}  # kg on rs.ge, pieces in Syrve: can't tell
    if product and _num(product.get("netSize")) > 0 and NET_FAM.get(product.get("netUnit")) == fam:
        return {"amt": line["qty"] * _num(product.get("netSize")), "how": "size"}
    f = factors.get(js_str(product.get("id"))) if product else None
    if f and f.get("fam") == fam and (to_num(f.get("f")) or 0) > 0:
        return {"amt": line["qty"] * f["f"], "how": "learned"}
    if u and fam == "pc":
        return {"amt": line["qty"], "how": "pc"}
    return {"amt": None, "how": None}


# ── matching a waybill line to a product ─────────────────────────────────────
def norm_code(c) -> str:
    return re.sub(r"\s+", "", js_str(c or "").lower())


def codes_of(code) -> list:
    """"180 და 204" → ["180და204", "180", "204"]; "CARDOLC cr001" stays one code (+ its parts)"""
    s = js_str(code or "").strip()
    if not s:
        return []
    out = {norm_code(s): True}
    for part in re.split(r"\s+და\s+|[,;/]|\s+", s):
        if len(norm_code(part)) >= 2:
            out[norm_code(part)] = True
    return list(out)


def norm_text(s) -> str:
    return re.sub(r"[\W_]+", " ", js_str(s or "").lower()).strip()


def _no_space(s) -> str:
    return norm_text(s).replace(" ", "")


def _tins_in(s) -> list:
    return re.findall(r"\d{9,11}", js_str(s or ""), re.ASCII)


def _name_only(s) -> str:
    return re.sub(r"\d{9,11}", " ", re.sub(r"\(.*?\)", " ", js_str(s or "")), flags=re.ASCII)


def same_seller(supplier, seller_tin, seller_name) -> bool:
    """Is the waybill's seller this product's supplier? (an empty supplier accepts any seller)"""
    if not js_str(supplier or "").strip():
        return True
    if seller_tin and js_str(seller_tin) in _tins_in(supplier):
        return True
    a, b = name_key(_name_only(supplier)), name_key(seller_name)
    if not a.n or not b.n:
        return False
    if same_key(a, b) or similar_key(a, b):
        return True
    if _no_space(a.n) and _no_space(a.n) == _no_space(b.n):
        return True  # "ბლექსი" / "ბლექ სი"
    for x in a.wn:  # the same word with a different ending: "ლაქტალისი" / "ლაქტალის"
        for y in b.wn:
            short, long_ = (x, y) if len(x) <= len(y) else (y, x)
            if len(short) >= 5 and long_.startswith(short):
                return True
    return False


def matcher(linked: list):
    """Which product (of the linked ones) a line belongs to: a code match beats a name match."""
    by_code: dict = {}
    by_name: dict = {}
    for x in linked:
        p = x["p"]
        codes = codes_of(p.get("code"))
        if codes:
            for c in codes:
                by_code.setdefault(c, []).append(x)
        else:
            for n in (p.get("name"), p.get("nameRs")):
                k = norm_text(n)
                if len(k) < 3:
                    continue
                by_name.setdefault(k, []).append(x)

    def match(line: dict, tin, seller):
        def pick(lst):
            return next((x for x in lst or [] if same_seller(x["p"].get("supplier"), tin, seller)), None)

        return pick(by_code.get(norm_code(line.get("code")))) or pick(by_name.get(norm_text(line.get("name")))) or None

    return match


def prods_of(item_id: str, c) -> list:
    """The linked products of a storage item: set on the page (cfg.prods), else the agreed default."""
    if isinstance(c, dict) and isinstance(c.get("prods"), list):
        return c["prods"]
    return DEFAULT_PRODS.get(item_id) or []
