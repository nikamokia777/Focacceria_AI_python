"""Before a person sees an answer about money: is every number in it really in the results? Python compares, no model.

Only the way of writing may differ: 1,250.00 = 1 250 = 1250; 26.11.2026 = 26 ნოემბერი = 2026-11-26. A rounded or a counted number is not accepted.
"""

import re

MONTHS = ["იანვ|jan", "თებერვ|feb", "მარტ|mar(?:ch)?", "აპრილ|apr", "მაის|may", "ივნის|jun", "ივლის|jul", "აგვისტ|aug", "სექტემბ|sep", "ოქტომბ|oct", "ნოემბ|nov", "დეკემბ|dec"]
MONTH = "(?P<m>" + "|".join(MONTHS) + r")[^\W\d_]*\.?"
SPACE = r"[ \u00a0\u202f\u2009]"
NUMBER = re.compile(rf"\d{{1,3}}(?:{SPACE}\d{{3}})+(?:[.,]\d+)?(?!\d)|\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?(?!\d)|\d{{1,3}}(?:\.\d{{3}})+,\d+(?!\d)|\d+(?:[.,]\d+)?")
ONE = re.compile(r"(?<![\d.,])1(?=\s*(?:კგ|გრ|ლიტრ|ლ\b|პორცი|ცალ|kg|l\b|portion|piece))")  # "for 1 kg" is not a finding


def _values(s: str) -> set[float]:
    """What a written number may mean: "1,250" is 1250 or 1.25. But "0.1" is never 1: only groups of three digits are thousands."""
    s = re.sub(SPACE, "", s)
    out, ways = set(), [s, s.replace(",", ".")]
    if re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?", s):
        ways.append(s.replace(",", ""))
    if re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?", s):
        ways.append(s.replace(".", "").replace(",", "."))
    for t in ways:
        try:
            out.add(float(t))
        except ValueError:
            pass
    return out


def _month(word: str) -> int:
    return next(i for i, p in enumerate(MONTHS, 1) if re.fullmatch(p, word, re.I))


class Known:
    def __init__(self, *texts: str):
        text = "\n".join(texts)
        self.days = {(int(y), int(m), int(d)) for y, m, d in re.findall(r"\b(20\d\d)-(\d\d)-(\d\d)\b", text)}
        self.days |= {(int(y), int(m), int(d)) for d, m, y in re.findall(r"(?<![\d.])(\d{1,2})\.(\d{1,2})\.(20\d\d)(?!\d)", text)}  # 31.12.2026 of a contract
        self.days |= {(int(m["y"]), _month(m["m"]), int(m["d"])) for m in re.finditer(rf"(?P<y>20\d\d)\s*(?:წლის|წ\.)\s*(?P<d>\d{{1,2}})\s+{MONTH}", text, re.I)}
        self.months = {(int(y), int(m)) for y, m in re.findall(r"\b(20\d\d)-(\d\d)\b", text)}
        # "1 ოქტომბრისა" of a law: a day of every year
        self.yearly = {(_month(m["m"]), int(m["d"])) for m in re.finditer(rf"\b(?P<d>\d{{1,2}})\s+{MONTH}", text, re.I)}
        self.numbers = {v for n in NUMBER.findall(re.sub(r"\b20\d\d-\d\d(-\d\d)?\b", " ", text)) for v in _plain(n)}
        self.years = {y for y, _ in self.months}

    def day(self, m: int, d: int, y: int | None = None) -> bool:
        return any(m == b and d == c and y in (None, a) for a, b, c in self.days) or y is None and (m, d) in self.yearly

    def month(self, m: int, y: int | None = None) -> bool:
        return any(m == b and y in (None, a) for a, b in self.months)


def _plain(n: str) -> set[float]:
    """In our own results numbers are written one way only: 1250.5."""
    n = re.sub(SPACE, "", n)
    try:
        return {float(n)}
    except ValueError:
        return _values(n)


def wrong(text: str, known: Known) -> list[str]:
    """The numbers and dates of the text that are not in the results, as they are written there."""
    bad: list[str] = []
    text = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", text)  # source markers
    text = re.sub(r"^\s*\d{1,2}[.)]\s", " ", text, flags=re.M)  # 1. 2. 3. of a list
    text = ONE.sub(" ", text)

    def take(pattern: str, ok) -> None:
        nonlocal text

        def one(m):
            if not ok(m):
                bad.append(m[0].strip())
            return " ; "

        text = re.sub(pattern, one, text, flags=re.I)

    take(r"\b(20\d\d)-(\d\d)-(\d\d)\b", lambda m: known.day(int(m[2]), int(m[3]), int(m[1])))
    take(r"\b(20\d\d)-(\d\d)\b", lambda m: known.month(int(m[2]), int(m[1])))
    # 1–25.12.2026: both days of that month
    take(r"(?<![\d.])(\d{1,2})\s*[–—-]\s*(\d{1,2})\.(\d{1,2})\.(20\d\d)\b", lambda m: all(known.day(int(m[3]), int(d), int(m[4])) for d in (m[1], m[2])))
    take(r"\b(\d{1,2})\.(\d{1,2})\.(20\d\d)\b", lambda m: known.day(int(m[2]), int(m[1]), int(m[3])))
    # 1–25 დეკემბერი, 25 დეკემბერს, December 25, 2026 წლის დეკემბერი
    take(rf"\b(?P<a>\d{{1,2}})(?:-?(?:დან|ლი|იდან))?\s*[–—-]\s*(?P<b>\d{{1,2}})\s+{MONTH}", lambda m: all(known.day(_month(m["m"]), int(m[x])) for x in "ab"))
    take(rf"(?P<y>20\d\d)\s*(?:წლის|წ\.)?\s*(?P<d>\d{{1,2}})\s+{MONTH}", lambda m: known.day(_month(m["m"]), int(m["d"]), int(m["y"])))
    take(rf"\b(?P<d>\d{{1,2}})\s+{MONTH}(?:,?\s+(?P<y>20\d\d))?", lambda m: known.day(_month(m["m"]), int(m["d"]), int(m["y"]) if m["y"] else None))
    take(rf"\b{MONTH}\s+(?P<d>\d{{1,2}})(?!\d|[.,]\d|{SPACE}\d{{3}}|\s*[%₾])(?:,?\s+(?P<y>20\d\d))?", lambda m: known.day(_month(m["m"]), int(m["d"]), int(m["y"]) if m["y"] else None))
    take(rf"(?P<y>20\d\d)\s*(?:წლის|წ\.)?\s*{MONTH}", lambda m: known.month(_month(m["m"]), int(m["y"])))
    take(rf"\b{MONTH}\s+(?P<y>20\d\d)", lambda m: known.month(_month(m["m"]), int(m["y"])))
    for m in NUMBER.finditer(text):
        values = _values(m[0])
        if not values & known.numbers and not values & {float(y) for y in known.years}:
            bad.append(m[0])
    # "05.12": a day without its year is found above as the number 5.12
    return [b for b in dict.fromkeys(bad) if not (re.fullmatch(r"\d{1,2}\.\d{2}", b) and known.day(int(b[-2:]), int(b.split(".")[0])))]


# ── the language ─────────────────────────────────────────────────────────────
ENGLISH = re.compile(r"\b(?:the|is|are|was|and|of|for|with|this|that|not|you|to|in|it|than)\b", re.I)


def other_language(text: str, lang: str, question: str = "") -> list[str]:
    """The lines written in another language than the reply's: a quick model now and then slips into Russian or English. Names of products and companies are no reason."""
    if re.search(r"ინგლისურ|რუსულ|ქართულ|\b(?:english|russian|georgian)\b", question, re.I):
        return []  # a text in another language may be what was asked for
    if lang == "ka" and (len(ENGLISH.findall(question)) >= 3 or len(re.findall("[\u0400-\u04ff]", question)) >= 15):
        return []  # a pasted review or letter is answered in its own language
    out = []
    for line in text.splitlines():
        ka, ru, en = (len(re.findall(f"[{r}]", line)) for r in ("\u10d0-\u10ff", "\u0400-\u04ff", "A-Za-z"))
        if ru >= 15 and ru > ka + en or lang == "ka" and en > ka and len(ENGLISH.findall(line)) >= 3 or lang == "en" and ka >= 60 and en < ka / 10:
            out.append(line.strip())
    return out


# ── articles and rates of a law ──────────────────────────────────────────────
RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹"
NAMED = re.compile(rf"მუხლ\w*\s*(?:№\s*)?(\d+(?:[{RAISED}]+|\^\d+)?)|(\d+(?:[{RAISED}]+|\^\d+)?)\s*(?:-?ე)?\s+მუხლ|\bart(?:icle|\.)\s*(\d+(?:[{RAISED}]+|\^\d+)?)", re.I)


def _article(s: str) -> str:
    return re.sub(r"\^(\d+)", lambda m: m[1].translate(str.maketrans("0123456789", RAISED)), s)


def uncited(text: str, passages: dict[int, dict], other: Known) -> list[str]:
    """What a line says about a law without the right source beside it.

    passages: source number → {article, text}. other: numbers known from elsewhere (the restaurant's data, the question, today).
    In every line the named articles, and the numbers that come only from a law, must stand in a passage whose marker is in that line.
    """
    bad: list[str] = []
    for line in text.splitlines():
        cited = [passages[n] for n in map(int, re.findall(r"\[(\d+)\]", line)) if n in passages]
        texts = "\n".join(f"{p['article']}\n{p['text']}" for p in cited)
        own = {p["article"] for p in cited} | {_article(next(g for g in m.groups() if g)) for m in NAMED.finditer(texts)}
        for m in NAMED.finditer(line):
            if _article(next(g for g in m.groups() if g)) not in own:
                bad.append(m[0].strip())
        rest = NAMED.sub(" ", line)
        far = set(wrong(rest, other))
        if far:
            bad += [x for x in wrong(rest, Known(texts)) if x in far]
    return list(dict.fromkeys(bad))


def mark(text: str, passages: dict[int, dict], other: Known) -> str:
    """Puts the marker on a line that has none (like the one that introduces a list), when a passage cited elsewhere in the text holds all it says. `uncited` then finds nothing there."""
    cited = [n for n in dict.fromkeys(map(int, re.findall(r"\[(\d+)\]", text))) if n in passages]
    out = []
    for line in text.split("\n"):
        if not re.search(r"\[\d+\]", line) and uncited(line, passages, other):
            if n := next((n for n in cited if not uncited(f"{line} [{n}]", passages, other)), None):
                line = re.sub(r"\s*([.:;]?)\s*$", rf" [{n}]\1", line, count=1)
        out.append(line)
    return "\n".join(out)
