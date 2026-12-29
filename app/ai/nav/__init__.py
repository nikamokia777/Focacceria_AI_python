"""The app guide: every place of the site (registry.yaml) and how a question finds one without a model.

direct()   the question names a place ("სად არის ვალები", "open Debts") → that place, at once
search()   the closest places by their letters: works without a model, a key or the vector database
"""

import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

FILE = Path(__file__).with_name("registry.yaml")
Role = Literal["ceo", "manager"]


class Text(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ka: str
    en: str


class Place(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    page: Literal["/", "/dashboard/", "/pricecheck"]
    hash: str = ""
    view: str = ""
    target: str = ""
    kind: Literal["page", "tab", "view", "button"]
    effect: Literal["none", "opens_form", "changes_data", "sends", "deletes"] = "none"
    roles: list[Role] = ["ceo", "manager"]
    title: Text
    description: Text
    questions: list[str]

    @field_validator("questions")
    @classmethod
    def enough(cls, v: list[str]) -> list[str]:
        if not 3 <= len(v) <= 6:
            raise ValueError("3 to 6 example questions")
        return v

    def public(self) -> dict:
        return {"id": self.id, "page": self.page, "hash": self.hash, "view": self.view, "target": self.target, "title": self.title.model_dump()}


@lru_cache
def places() -> dict[str, Place]:
    rows = yaml.safe_load(FILE.read_text(encoding="utf-8"))
    for r in rows:
        if r.get("target") is True:  # "yes": the mark on the page has the same name
            r["target"] = r["id"]
    made = [Place(**r) for r in rows]
    out = {p.id: p for p in made}
    if len(out) != len(made):
        raise ValueError("registry.yaml: the same id twice")
    return out


def for_role(role: str) -> list[Place]:
    return [p for p in places().values() if role in p.roles]


def allowed(nav_id: str | None, role: str) -> Place | None:
    p = places().get(nav_id or "")
    return p if p and role in p.roles else None


# ── words ────────────────────────────────────────────────────────────────────
FILLER = set("""სად სადაა სადაც არის არიან ვნახო ვნახავ ვიპოვო ვიპოვი ჩანს გახსენი გამიხსენი გახსენით გახსნა გავხსნა მაჩვენე მანახე მაჩვენეთ გადამიყვანე
გადადი გადავიდე შევიდე მინდა მჭირდება როგორ შემიძლია შეიძლება გთხოვ გთხოვთ ჩანართი ჩანართში გვერდი გვერდზე ეს და
where is are the a an open show me go to take find see can could i you how do does please page tab want need get my our section""".split())


def normal(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


ENGLISH = set("where what when who why which how is are the a an do does can could i we you my our show me open go find much many please".split())


def language(question: str, page: str) -> str:
    """The language to answer in: the question's own. When it doesn't show ("Wolt?"), the page's."""
    if re.search(r"[\u10d0-\u10ff]", question):
        return "ka"
    return "en" if ENGLISH & set(normal(question).split()) else page


def _core(text: str) -> str:
    return " ".join(w for w in normal(text).split() if w not in FILLER)


def asks_how(question: str) -> bool:
    return bool({"როგორ", "how"} & set(re.sub(r"\bhow (?:much|many|long|often)\b", "", normal(question)).split()))


PLACE = re.compile(r"\b(?:სად\w*|ვნახ\w*|საიდან|გახს\w*|გავხს\w*|გამიხს\w*|გადავიდ\w*|გადადი|გადამიყვანე|შევიდე|ვიპოვ\w*|ჩანართ\w*|გვერდ\w*|ღილაკ\w*|ტაბ\w*|where\w*|open|go to|find|page|tab|button)\b")
VALUE = re.compile(r"\b(?:რა|რას|რამდენ\w*|რომელ\w*|რატომ|ვინ|ვის|აბა|მაჩვენე\w*|მანახე\w*|მითხარი\w*|show me|tell me|what\w*|which|why|who|how (?:much|many))\b")


# to do something in the app, or what a word means: that is for the guide
TO_DO = re.compile(r"დამატ|დავამატ|ჩაწერ|ჩავწერ|შეცვლ|შევცვ|ატვირთ|ავტვირთ|გადმოწერ|გადმოვწერ|ჩამოტვირთ|ჩამოვტვირთ|ბეჭდ|გაგზავნ|გავგზავნ|წაშლ|წავშალ|მონიშვნ|მოვნიშნ|ნიშნავ|განსხვავ|"
                   r"\b(?:add|change|upload|download|print|send|delete|create|mean|means|difference)\b")


def asks_place(question: str) -> bool:
    return bool(PLACE.search(normal(question)))


def asks_fact(question: str) -> bool:
    """„ვალები?", „აპების ხარჯი რა არის": an answer is wanted, not the page's address."""
    return not asks_place(question) and not asks_how(question) and not TO_DO.search(normal(question)) and ("?" in question or bool(VALUE.search(normal(question))))


A_FILE = re.compile(r"\b(?:excel|xlsx?|word|docx?|pdf|ექსელ\w*|ვორდ\w*|პდფ\w*|ფაილ\w*|file|download|export|ჩამომ?ი?ტვირთ\w*|ჩამოვტვირთ\w*|ჩამომატვირთ\w*|გადმომიწერ\w*)")


WHERE = re.compile(r"\b(?:სად\w*|საიდან|where)\b")


def asks_file(question: str) -> bool:
    """„ვალები Excel-ში": the file is wanted, not the way to the page's own button."""
    return bool(A_FILE.search(normal(question))) and not WHERE.search(normal(question)) and not asks_how(question)


def _grams(text: str) -> Counter:
    return Counter(g for w in text.split() for g in (f" {w} "[i : i + 3] for i in range(len(w))))


@lru_cache
def _index() -> tuple[list[tuple[str, str, dict, float]], dict[str, float]]:
    """(place, kind of text, weighted letters, length) for every title, question and description, and how rare each three letters are."""
    texts = []
    for p in places().values():
        texts += [(p.id, "title", p.title.ka), (p.id, "title", p.title.en), (p.id, "description", p.description.ka), (p.id, "description", p.description.en)]
        texts += [(p.id, "question", x) for x in p.questions]
    grams = [(i, kind, _grams(_core(t) or normal(t))) for i, kind, t in texts]
    seen = Counter(g for _, _, c in grams for g in c)
    rare = {g: math.log(1 + len(grams) / n) for g, n in seen.items()}
    out = []
    for i, kind, c in grams:
        w = {g: (1 + math.log(n)) * rare[g] for g, n in c.items()}
        out.append((i, kind, w, math.sqrt(sum(x * x for x in w.values())) or 1.0))
    return out, rare


def scores(question: str, role: str) -> list[tuple[Place, float]]:
    """Places from the closest to the farthest, 0 … 1."""
    index, rare = _index()
    q = {g: (1 + math.log(n)) * rare.get(g, 0) for g, n in _grams(_core(question) or normal(question)).items()}
    size = math.sqrt(sum(x * x for x in q.values()))
    if not size:
        return []
    best: dict[str, float] = {}
    for i, kind, w, length in index:
        s = sum(x * w[g] for g, x in q.items() if g in w)
        if s:
            # a description is long: it is measured only by how much of the question it covers
            s = 0.75 * s / (size * length) + 0.25 * s / (size * size) if kind == "description" else s / (size * length)
            best[i] = max(best.get(i, 0), min(s, 1.0))
    found = [(p, best[p.id]) for p in for_role(role) if p.id in best]
    return sorted(found, key=lambda x: -x[1])


def search(question: str, role: str, n: int = 12) -> list[Place]:
    return [p for p, _ in scores(question, role)[:n]]


SURE, CLEAR = 0.93, 0.12


def direct(question: str, role: str) -> Place | None:
    """The place the question names, when there is no doubt: the same words as a title or an example question, and no close second."""
    core = _core(question)
    if not core:
        return None
    same = {p.id: p for p in for_role(role) if core in (_core(p.title.ka), _core(p.title.en))}
    if len(same) == 1:
        return next(iter(same.values()))
    if same:
        return None
    top = scores(question, role)[:2]
    if top and top[0][1] >= SURE and (len(top) == 1 or top[0][1] - top[1][1] >= CLEAR):
        return top[0][0]
    return None
