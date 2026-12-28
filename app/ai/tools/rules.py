"""Laws and accounting rules: only texts a person saved from the official site, only versions in force on the asked day.

Every passage is its own source, so an answer can point to the exact article. No rate, limit or deadline is written in this code or in a prompt.
"""

import re
from typing import Literal

from pydantic import Field

from app.ai.rag import law, search
from app.ai.tools import Args, NotFound, Result, Tool
from app.ai.tools.finance import DAY
from app.core.clock import today
from app.core.env import Env

COLLECTIONS = ("law", "accounting")
BOOKS = {"tax_code": 1043717, "labour_code": 1155567, "pension_law": 4280127, "accounting_law": 3311504,
         # these work as soon as a person saves the file (knowledge/inbox/README.md)
         "entrepreneurs_law": 5230186, "food_safety_code": 1659434, "food_hygiene_rules": 1007830, "food_information_allergens": 3328780, "food_traceability": 3047408,
         "consumer_law": 5420598, "personal_data_law": 5827307, "advertising_law": 31840}
MOST, MOST_TOKENS, MORE = 5, 3000, 8
UP = str.maketrans("0123456789", search.RAISED)


class RuleArgs(Args):
    query: str = Field(min_length=2, max_length=300, description="what the rule is about, in Georgian and in the words a law would use")
    document: Literal[tuple(BOOKS)] | None = Field(None, description="only this document; empty = all of them")
    article: str | None = Field(None, pattern=rf"^\d{{1,3}}(?:[{search.RAISED}]{{1,2}}|\^\d{{1,2}})?$", description="to read one article: its number, like 168 or 133²; document is needed with it")
    on_date: str | None = Field(None, pattern=DAY, description="YYYY-MM-DD, only when the question is about an earlier date")


def missing() -> list[str]:
    have = {x.id for x in law.laws()}
    return [k for k, i in BOOKS.items() if i not in have]


def _day(iso: str) -> str:
    return ".".join(reversed(iso.split("-")))


async def search_rules(env: Env, a: RuleArgs, user) -> Result:
    if a.document and a.document in missing():
        raise NotFound(f"the text of {a.document} is not saved in the app yet. Do not answer from memory: say that this law is not in the app and where it can be read (matsne.gov.ge)")
    day, on = today(env), a.on_date or today(env)
    books = [x for x in law.laws() if not a.document or x.id == BOOKS[a.document]]
    # no saved version is that old: today's text is shown, and an article that was changed since then is pointed out
    use = on if books and all(any(y.id == x.id and y.valid_from <= on for y in books) for x in books) else day
    keys, others = [x.key for x in books], []
    number = re.sub(r"\^(\d+)", lambda m: m[1].translate(UP), a.article) if a.article else None
    if number and not a.document:
        raise NotFound("say which document the article is in")
    if number:
        found = await search.article(env, number, keys=keys, role=user.role, on=use)
        if not found:
            raise NotFound(f"article {number} is not in this document, or it was removed from it; search by words")
        if sum(h.tokens for h in found) > MOST_TOKENS or len(found) > MOST:  # a long one: the pieces closest to the question
            near = await search.find(env, a.query, collection=COLLECTIONS, role=user.role, on=use, user_id=user.id, keys=keys, n=100, article=number)
            found = await search.with_neighbours(env, near or found, MOST, MOST_TOKENS)
    else:
        found = await search.find(env, a.query, collection=COLLECTIONS, role=user.role, on=use, user_id=user.id, keys=keys)
        given = await search.with_neighbours(env, found, MOST, MOST_TOKENS)
        others = list(dict.fromkeys((h.key, h.article, h.heading_path.split(" › ")[-1]) for h in found if (h.key, h.article) not in {(g.key, g.article) for g in given}))[:MORE]
        found = given
    if not found:
        raise NotFound("no passage about this in the saved documents: " + ", ".join(x.title_en for x in books) + ". Do not answer from memory; say that it was not found.")
    passages, sources, facts, warnings = [], [], [], []
    for h in found:
        x = law.by_key(h.key)
        p = {"document": x.title_ka, "article": h.article, "title": h.heading_path.split(" › ")[-1], "paragraphs": h.metadata.get("paragraphs", ""), "part_of_article": h.metadata.get("part", ""), "version_of": x.valid_from, "text": h.content}
        if changed := x.changed.get(h.article):
            p["article_changed_on"] = changed
            if changed > on:
                warnings.append(f"Article {h.article} was changed on {changed}. This is the text after the change; what it said on {on} is not known here.")
        passages.append({k: v for k, v in p.items() if v})
        sources.append({"label_ka": f"{x.title_ka}, მუხლი {h.article}, {_day(x.valid_from)}-ის ვერსია", "label_en": f"{x.title_en}, Article {h.article}, version of {_day(x.valid_from)}",
                        "url": x.url, "article": h.article, "checked": x.checked})
        title = h.heading_path.split(" › ")[-1]
        facts.append((f"{x.title_ka}, {title}", f"{x.title_en}, {title}", ""))
        for note in law.later(h.content, on):
            warnings.append(f"Article {h.article}: the text just before „{note}“ (or inside its square brackets) comes into force only on that date. Before it, that text is not the rule.")
    names = {v: k for k, v in BOOKS.items()}
    also = [{"document": names[law.by_key(k).id], "article": n, "title": t} for k, n, t in others]
    return Result({"in_force_on": on, "passages": passages, **({"also_near": also} if also else {})}, period=(on, on) if on != day else None, warnings=list(dict.fromkeys(warnings)), facts=facts, passages=sources)


TOOLS = [
    Tool("search_rules", "Searches the official texts: " + ", ".join(dict.fromkeys(x.title_en for x in law.laws())) + ". Gives the articles in force. "
         "Not saved yet: " + ", ".join(missing()) + ". Not here at all: orders of the Finance Minister (forms, waybill and cash register rules), guides of the Revenue Service, accounting standards.",
         RuleArgs, search_rules, "dashboard.documents", ("ვეძებ კანონში…", "Looking in the law…")),
]
