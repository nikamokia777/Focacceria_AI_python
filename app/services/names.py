"""Comparing company / person names from rs.ge, the banks and Syrve (port of names.js).

"შპს ნიკორა", "NIKORA LLC" and "ნიკორა ტრეიდი" should be recognised as the same supplier.
"""

import re
from dataclasses import dataclass

LEGAL = {"შპს", "სს", "იმ", "ltd", "llc", "jsc", "inc", "co", "company", "კომპანია"}
KA = dict(zip(
    "აბგდევზთიკლმნოპჟრსტუფქღყშჩცძწჭხჯჰ",
    ["a", "b", "g", "d", "e", "v", "z", "t", "i", "k", "l", "m", "n", "o", "p", "zh", "r", "s", "t", "u", "p", "k",
     "gh", "k", "sh", "ch", "ts", "dz", "ts", "ch", "kh", "j", "h"],
    strict=True,
))


def _norm(name) -> str:
    s = str(name or "").lower().replace(".", "")  # "შ.პ.ს." → "შპს"
    s = re.sub(r"[\W_]+", " ", s)  # everything but letters and digits → space
    return " ".join(w for w in s.split(" ") if len(w) > 1 and w not in LEGAL)


def _latin(s: str) -> str:
    s = re.sub(r"[ა-ჰ]", lambda m: KA.get(m.group(0), m.group(0)), s)
    s = s.replace("kh", "k").replace("ts", "c")
    s = re.sub(r"[wq]", "k", s)
    return s.replace("x", "ks")


@dataclass
class NameKey:
    n: str
    l: str  # noqa: E741 — same field names as the old code
    wn: set
    wl: set


def name_key(name) -> NameKey:
    n = _norm(name)
    lat = _latin(n)
    words = lambda w: {x for x in w.split(" ") if len(x) > 1}  # noqa: E731
    return NameKey(n, lat, words(n), words(lat))


def same_key(a: NameKey, b: NameKey) -> bool:
    """The same name after removing legal forms (Georgian or Latin spelling)."""
    return bool(a.n) and bool(b.n) and (a.n == b.n or a.l == b.l)


def _overlap(x: str, y: str, xs: set, ys: set) -> bool:
    if not x or not y:
        return False
    if x == y:
        return True
    if len(x) >= 3 and len(y) >= 3 and (y in x or x in y):
        return True
    if not xs or not ys:
        return False
    both = sum(1 for w in xs if w in ys)
    return both / min(len(xs), len(ys)) >= 0.6


def similar_key(a: NameKey, b: NameKey) -> bool:
    return _overlap(a.n, b.n, a.wn, b.wn) or _overlap(a.l, b.l, a.wl, b.wl)


def similar(a, b) -> bool:
    return similar_key(name_key(a), name_key(b))
