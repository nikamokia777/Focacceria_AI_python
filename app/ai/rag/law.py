"""The laws of knowledge/law/ (made by app/tools/law_import.py) → pieces for the search, always whole articles or whole paragraphs of one.

A file is one version of one document: <matsne number>-<version>.md. When a newer version is added, the older one counts until the day before
it: a question about an older date still finds the text of that time.
"""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

from app.ai.rag.chunk import MOST, TARGET, Chunk, _pieces, tokens

FOLDER = Path(__file__).parents[3] / "knowledge" / "law"
ROLES = ["ceo"]  # who may read them through the assistant: the same as access.CEO_ONLY_AGENTS
NUMBER = re.compile(r"^(\d{1,3}[⁰¹²³⁴-⁹]*)\.(?!\d)")
LETTER = re.compile(r"^[ა-ჰ][⁰¹²³⁴-⁹]*(?:\.[ა-ჰ][⁰¹²³⁴-⁹]*)*\)")
GONE = re.compile(r"^(?:\d{1,3}[⁰¹²³⁴-⁹]*\.|[ა-ჰ][⁰¹²³⁴-⁹]*\))?\s*\(?(?:ამოღებულია|ძალადაკარგულია)[^)]*\)?[.;]?$")
LATER = re.compile(r"ამოქმედდეს\s+(20\d\d)\s+წლის\s+(\d{1,2})\s+([ა-ჰ]+)")

MONTHS = "იანვ თებერვ მარტ აპრილ მაის ივნის ივლის აგვისტ სექტემბ ოქტომბ ნოემბ დეკემბ".split()


def later(text: str, on: str) -> list[str]:
    """The notes "(ამოქმედდეს 2027 წლის 1 იანვრიდან)" whose day has not come on the asked day: the text before them is not the rule yet."""
    out = []
    for m in LATER.finditer(text):
        month = next((i for i, x in enumerate(MONTHS, 1) if m[3].startswith(x)), 12)
        if f"{m[1]}-{month:02d}-{int(m[2]):02d}" > on:
            out.append(m[0])
    return out


@dataclass
class Law:
    id: int
    version: int
    valid_from: str
    checked: str  # when a person saved it from the official site
    collection: str
    title_ka: str
    title_en: str
    url: str
    changed: dict = field(default_factory=dict)  # article: the date of its newest change
    valid_to: str | None = None
    body: str = ""

    @property
    def key(self) -> str:
        return f"{self.id}-{self.version}"


@lru_cache
def laws() -> tuple[Law, ...]:
    out = []
    for f in sorted(FOLDER.glob("*.md")):
        _, head, body = f.read_text(encoding="utf-8").split("---\n", 2)
        out.append(Law(**yaml.safe_load(head), body=body))
    out.sort(key=lambda x: (x.id, x.version))
    for a, b in zip(out, out[1:], strict=False):
        if a.id == b.id:
            a.valid_to = (date.fromisoformat(b.valid_from) - timedelta(days=1)).isoformat()
    return tuple(out)


def by_key(key: str) -> Law:
    return next(x for x in laws() if x.key == key)


def _parts(lines: list[str]) -> list[tuple[str, list[str]]]:
    """An article's lines → its numbered paragraphs: [("1", [lines]), …]. Text before the first number stands under ""."""
    out: list[tuple[str, list[str]]] = []
    for line in lines:
        m = NUMBER.match(line)
        if m or not out:
            out.append((m[1] if m else "", []))
        out[-1][1].append(line)
    return out


def _cut(lines: list[str]) -> list[list[str]]:
    """One long paragraph → pieces between its points ა), ბ) …; each piece begins with the sentence that leads the list."""
    intro = lines[0] if len(lines) > 1 and lines[0].rstrip().endswith((":", "–", "−", "-")) and tokens(lines[0]) < 200 else ""
    rest = lines[1:] if intro else lines
    out: list[list[str]] = [[]]
    for line in (p for x in rest for p in _pieces(x)):
        if out[-1] and tokens("\n".join([intro, *out[-1], line])) > MOST:
            out.append([])
        out[-1].append(line)
    return [[intro, *x] if intro else x for x in out if x]


def article_chunks(number: str, path: str, lines: list[str]) -> list[Chunk]:
    lines = [x for x in lines if not GONE.match(x)]
    if not lines:
        return []
    groups: list[tuple[list[str], list[str], bool]] = []  # (numbers of the paragraphs, lines, whole paragraphs)
    if tokens("\n".join(lines)) <= MOST:
        groups = [([n for n, _ in _parts(lines) if n], lines, True)]
    else:
        for n, body in _parts(lines):
            if tokens("\n".join(body)) > MOST:
                groups += [([n] if n else [], x, False) for x in _cut(body)]
            elif groups and groups[-1][2] and tokens("\n".join([*groups[-1][1], *body])) <= MOST and tokens("\n".join(groups[-1][1])) < TARGET:
                groups[-1] = ([*groups[-1][0], *([n] if n else [])], [*groups[-1][1], *body], True)
            else:
                groups.append(([n] if n else [], body, True))
    out = []
    for i, (numbers, body, whole) in enumerate(groups):
        text = "\n".join(body)
        # cut: only when one paragraph goes on in the next piece; whole paragraphs can be read alone
        meta = {"cut_before": not whole and i > 0 and groups[i - 1][0] == numbers, "cut_after": not whole and i < len(groups) - 1 and groups[i + 1][0] == numbers}
        if len(groups) > 1:
            meta["part"] = f"{i + 1}/{len(groups)}"
        if numbers:
            meta["paragraphs"] = numbers[0] if len(numbers) == 1 else f"{numbers[0]}–{numbers[-1]}"
        if LATER.search(text):
            meta["later"] = True  # the site prints such texts before they are in force
        out.append(Chunk(text, path, number, meta))
    return out


def chunks(law: Law) -> list[Chunk]:
    out: list[Chunk] = []
    above: list[str] = ["", ""]
    article, title, lines = "", "", []

    def close():
        if article:
            out.extend(article_chunks(article, " › ".join([*filter(None, above), title]), lines))

    for line in law.body.splitlines():
        if line.startswith("### "):
            close()
            title, lines = line[4:], []
            article = re.match(r"მუხლი ([\d⁰¹²³⁴-⁹]+)", title)[1]
        elif line.startswith("#"):
            close()
            article = ""
            above = [line[2:], ""] if line.startswith("# ") else [above[0], line[3:]]
        elif line:
            lines.append(line)
    close()
    return out
