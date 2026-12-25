"""Before a person sees an answer about money: is every number in it really in the results? Python compares, no model.

Only the way of writing may differ: 1,250.00 = 1 250 = 1250; 26.11.2026 = 26 ნოემბერი = 2026-11-26. A rounded or a counted number is not accepted.
"""

import re

MONTHS = ["იანვ|jan", "თებერვ|feb", "მარტ|mar(?:ch)?", "აპრილ|apr", "მაის|may", "ივნის|jun", "ივლის|jul", "აგვისტ|aug", "სექტემბ|sep", "ოქტომბ|oct", "ნოემბ|nov", "დეკემბ|dec"]
MONTH = "(?P<m>" + "|".join(MONTHS) + r")[^\W\d_]*\.?"
SPACE = r"[ \u00a0\u202f\u2009]"
NUMBER = re.compile(rf"\d{{1,3}}(?:{SPACE}\d{{3}})+(?:[.,]\d+)?(?!\d)|\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?(?!\d)|\d{{1,3}}(?:\.\d{{3}})+,\d+(?!\d)|\d+(?:[.,]\d+)?")
ONE = re.compile(r"\b1(?=\s*(?:კგ|გრ|ლიტრ|ლ\b|პორცი|ცალ|kg|l\b|portion|piece))")  # "for 1 kg" is not a finding


def _values(s: str) -> set[float]:
    """What a written number may mean: "1,250" is 1250 or 1.25."""
    s = re.sub(SPACE, "", s)
    out = set()
    for t in (s, s.replace(",", ""), s.replace(",", "."), s.replace(".", "").replace(",", ".")):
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
        self.months = {(int(y), int(m)) for y, m in re.findall(r"\b(20\d\d)-(\d\d)\b", text)}
        self.numbers = {v for n in NUMBER.findall(re.sub(r"\b20\d\d-\d\d(-\d\d)?\b", " ", text)) for v in _plain(n)}
        self.years = {y for y, _ in self.months}

    def day(self, m: int, d: int, y: int | None = None) -> bool:
        return any(m == b and d == c and y in (None, a) for a, b, c in self.days)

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
    take(r"\b(\d{1,2})\.(\d{1,2})\.(20\d\d)\b", lambda m: known.day(int(m[2]), int(m[1]), int(m[3])))
    # 1–25 დეკემბერი, 25 დეკემბერს, December 25, 2026 წლის დეკემბერი
    take(rf"\b(?P<a>\d{{1,2}})(?:-?(?:დან|ლი|იდან))?\s*[–—-]\s*(?P<b>\d{{1,2}})\s+{MONTH}", lambda m: all(known.day(_month(m["m"]), int(m[x])) for x in "ab"))
    take(rf"(?P<y>20\d\d)\s*(?:წლის|წ\.)?\s*(?P<d>\d{{1,2}})\s+{MONTH}", lambda m: known.day(_month(m["m"]), int(m["d"]), int(m["y"])))
    take(rf"\b(?P<d>\d{{1,2}})\s+{MONTH}(?:,?\s+(?P<y>20\d\d))?", lambda m: known.day(_month(m["m"]), int(m["d"]), int(m["y"]) if m["y"] else None))
    take(rf"\b{MONTH}\s+(?P<d>\d{{1,2}})(?!\d|[.,]\d|{SPACE}\d{{3}})(?:,?\s+(?P<y>20\d\d))?", lambda m: known.day(_month(m["m"]), int(m["d"]), int(m["y"]) if m["y"] else None))
    take(rf"(?P<y>20\d\d)\s*(?:წლის|წ\.)?\s*{MONTH}", lambda m: known.month(_month(m["m"]), int(m["y"])))
    take(rf"\b{MONTH}\s+(?P<y>20\d\d)", lambda m: known.month(_month(m["m"]), int(m["y"])))
    for m in NUMBER.finditer(text):
        values = _values(m[0])
        if not values & known.numbers and not values & {float(y) for y in known.years}:
            bad.append(m[0])
    # "05.12": a day without its year is found above as the number 5.12
    return [b for b in dict.fromkeys(bad) if not (re.fullmatch(r"\d{1,2}\.\d{2}", b) and known.day(int(b[-2:]), int(b.split(".")[0])))]
