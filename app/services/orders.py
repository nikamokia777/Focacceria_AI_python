"""Reading shopping lists employees write in Telegram, and finding a product by an approximate name (port of orders.js).

  რუკოლა 2კგ
  ჩერი პომიდორი 3 კგ
  - მოცარელა 125გ 4 ცალი

One product per line, amount at the end (or at the start: "2კგ რუკოლა").
"""

import re

from app.core.js import js_str, to_num

LETTER = r"[^\W\d_]"  # one letter of any alphabet (JavaScript's \p{L})

UNIT_ALIASES = [
    (re.compile(r"(კგ|კ\.გ|კილო|კილოგრამი|kg|kgs|kilo)", re.I), "კგ"),
    (re.compile(r"(გრ|გ|გრამი|g|gr)", re.I), "გრ"),
    (re.compile(r"(ლ|ლიტრი|l|lt|ltr)", re.I), "ლ"),
    (re.compile(r"(მლ|ml)", re.I), "მლ"),
    (re.compile(r"(ც|ცალი|ცალ|pcs|pc|ც\.)", re.I), "ცალი"),
    (re.compile(r"(შეკვრა|შეკ|შეკვ)", re.I), "შეკვრა"),
    (re.compile(r"(ყუთი|ყუთ|box)", re.I), "ყუთი"),
    (re.compile(r"(ბოთლი|ბოთ)", re.I), "ბოთლი"),
    (re.compile(r"(ქილა)", re.I), "ქილა"),
    (re.compile(r"(პაკეტი|პაკ)", re.I), "პაკეტი"),
]


def normalize_unit(raw) -> str | None:
    """A known unit's standard name, "" for no unit, None for an unknown word."""
    u = re.sub(r"\.$", "", js_str("" if raw is None else raw).strip())
    if not u:
        return ""
    for rx, unit in UNIT_ALIASES:
        if rx.fullmatch(u):
            return unit
    return None


def has_letter(s) -> bool:
    return re.search(LETTER, s) is not None


def _to_number(s) -> float | None:
    return to_num(js_str(s).replace(",", ".", 1))


def parse_line(raw: str) -> dict | None:
    line = re.sub(r"^\s*(?:[-•*·–—]+|\d+[.)])\s*", "", raw).strip()
    if not line:
        return None
    # name … amount [unit]     e.g. "ჩერი პომიდორი 1.5 კგ", "რუკოლა - 2კგ", "კვერცხი x30"
    m = re.match(rf"^(.*?{LETTER}.*?)[\s:\-–—=x×]*(\d+(?:[.,]\d+)?)\s*((?:{LETTER}|\.){{0,12}})$", line)
    if m:
        unit = normalize_unit(m.group(3))
        return {"raw": raw, "name": m.group(1).strip(), "qty": _to_number(m.group(2)), "unit": m.group(3) if unit is None else unit,
                "knownUnit": unit is not None}
    # amount [unit] name       e.g. "2კგ რუკოლა", "3 ჩერი პომიდორი"
    m = re.match(rf"^(\d+(?:[.,]\d+)?)\s*(.*{LETTER}.*)$", line)
    if m:
        first, *rest = m.group(2).strip().split()
        unit = normalize_unit(first)
        if unit and rest:
            return {"raw": raw, "name": " ".join(rest), "qty": _to_number(m.group(1)), "unit": unit, "knownUnit": True}
        return {"raw": raw, "name": m.group(2).strip(), "qty": _to_number(m.group(1)), "unit": "", "knownUnit": True}
    return None


def parse_order_message(text) -> list | None:
    """The parsed lines, or None when the message doesn't look like a shopping list."""
    lines = [x.strip() for x in re.split(r"\n|;", js_str("" if text is None else text)) if x.strip()]
    if not lines or len(lines) > 60:
        return None
    out = []
    for ln in lines:
        if re.search(r"[:：]$", ln) and not re.search(r"\d", ln):  # a heading such as "შეკვეთა:" is fine
            continue
        p = parse_line(ln)
        if not p or not has_letter(p["name"]) or not ((p["qty"] or 0) > 0):
            return None
        out.append(p)
    return out or None


# ── finding the product by (approximate) name ────────────────────────────────
def norm_name(s) -> str:
    t = re.sub(r"[.,'\"`()\[\]\-–—_/\\]+", " ", js_str("" if s is None else s).lower())
    return re.sub(r"\s+", " ", t).strip()


def _score(query: str, cand: str) -> int:
    if not query or not cand:
        return 0
    if query == cand:
        return 100
    if cand.startswith(query) or query.startswith(cand):
        return 85 if min(len(query), len(cand)) >= 3 else 0
    qw, cw = query.split(" "), cand.split(" ")
    if len(qw) > 1 and all(any(c.startswith(w) for c in cw) for w in qw):  # "ბულგ წიწ" → "ბულგარული წიწაკა"
        return 78
    if min(len(query), len(cand)) >= 4 and (query in cand or cand in query):
        return 70
    return 0


def match_product(products: list, name) -> dict | None:
    q = norm_name(name)
    if len(q) < 2:
        return None
    best, best_score, best_gap = None, 0, float("inf")
    for p in products:
        for cand in (p.get("name"), p.get("nameRs")):
            c = norm_name(cand)
            s = _score(q, c)
            gap = abs(len(c) - len(q))
            if s > best_score or (s == best_score and s > 0 and gap < best_gap):
                best, best_score, best_gap = p, s, gap
    return best if best_score >= 70 else None
