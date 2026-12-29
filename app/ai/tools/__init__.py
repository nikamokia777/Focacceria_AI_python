"""What the specialists can look up. A tool reads through the same services as the pages, does every calculation in Python and gives a small,
ready result; a model only chooses the tool and explains what came back.

Every result has the same form:
  {"ok": true, "data": {…}, "source": {label_ka, label_en, nav_id}, "as_of": "…", "period": {from, to, days}, "warnings": [...]}
  {"ok": false, "reason": "…"}      a source that doesn't answer is never shown as zero

No tool sends, syncs or changes anything. The ones that prepare a decision (app/ai/tools/actions.py) only make a card for a person,
and the ones that make a file (app/ai/tools/exports.py) only keep its content for the person who asked.
What each tool sends to Google and Anthropic is listed in docs/ai-data-sent.md: change both together.
"""

from datetime import date
import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from app.ai import nav
from app.ai.access import may_use
from app.core.clock import shifted_now
from app.core.env import Env
from app.core.js import rnd
from app.services.names import name_key, same_key

log = logging.getLogger("focacceria.ai")
SECONDS = 20
ROWS = 30


class NotFound(Exception):
    """The question can't be answered from this source: the text tells the model why, and may give it names to choose from."""


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


@dataclass
class Result:
    data: dict
    period: tuple[str, str] | None = None
    as_of: str = ""  # when the numbers were read, local time; empty = now
    warnings: list[str] = field(default_factory=list)
    facts: list[tuple[str, str, str]] = field(default_factory=list)  # (Georgian name, English name, value): shown when no model text can be trusted
    action: dict | None = None  # a card for a person
    file: dict | None = None  # a file for the person to download
    nav_id: str = ""  # another place than the tool's own
    numbers: set[str] = field(default_factory=set)  # waybill numbers in the data: as long as a phone's, but no secret
    passages: list[dict] = field(default_factory=list)  # the sources of data["passages"], one for each, in the same order


@dataclass
class Tool:
    name: str
    description: str  # for the model
    args: type[Args]
    run: Callable[[Env, Any, Any], Awaitable[Result]]  # (env, args, user)
    nav_id: str  # the place on the site with the same numbers
    status: tuple[str, str]  # what the panel says meanwhile
    role: str = "ceo"  # the lowest role that may use it
    depends: tuple[str, ...] = ()  # kv keys: a saved answer is dropped when one of them changes


def gel(x) -> float | int:
    return rnd(x or 0, 2)


def percent(part, whole) -> float | int | None:
    return rnd(part / whole * 100, 1) if whole else None


def money(x) -> str:
    """12 345.50 ₾, for texts written without a model."""
    s = f"{abs(x):,.2f}".replace(",", " ").removesuffix(".00")
    return f"{'−' if x < 0 else ''}{s} ₾"


def local_time(env: Env, at_ms: float | None = None) -> str:
    from datetime import UTC, datetime

    from app.core.clock import tz_offset

    at = datetime.fromtimestamp(at_ms / 1000, UTC) + timedelta(hours=tz_offset(env)) if at_ms else shifted_now(env)
    return at.strftime("%Y-%m-%d %H:%M")


# ── texts that come from outside ─────────────────────────────────────────────
PRIVATE = re.compile(r"\bGE\d{2}[A-Z]{2}\d{10,16}\w*|(?<!\d)(?:\+?995[\s-]?)?\d(?:[\s-]?\d){8,}(?!\d)", re.I)


def safe(v, most: int = 300, fine: frozenset | set = frozenset()):
    """The value without account numbers, personal numbers and phones, and without anything that looks like our own marks."""
    if isinstance(v, str):
        if v in fine:
            return v
        return PRIVATE.sub("…", re.sub(r"</?\s*untrusted[^>]*>", "", v, flags=re.I))[:most]
    if isinstance(v, dict):
        return {k: x if k == "waybill" else safe(x, 6000 if k == "text" else most, fine) for k, x in v.items()}  # a waybill's number is as long as a phone's, but it is no secret
    if isinstance(v, list | tuple):
        return [safe(x, most, fine) for x in v]
    return v


def _alike(q: str, w: str) -> bool:
    """The same word with another ending: „ნიკორას" – „ნიკორა"."""
    same = 0
    for a, b in zip(q, w, strict=False):
        if a != b:
            break
        same += 1
    short, long = sorted((len(q), len(w)))
    return same >= 3 and (same == short and short >= 4 or same / long >= 0.7)


def _bones(w: str) -> str:
    """The word without vowels, v and double letters (burrata = ბურატა): „პომიდვრის" and „პომიდორი" lose a vowel in some forms, the rest stays."""
    return re.sub("[aeiouv]", "", re.sub(r"(.)\1", r"\1", w))


def _same_bones(q: str, w: str) -> bool:
    short, long = sorted((_bones(q), _bones(w)), key=len)
    return len(short) >= 3 and long.startswith(short) and len(long) - len(short) <= 2 and q[:2] == w[:2]


def closest(query: str, names: list[str]) -> list[str]:
    """The names a person may mean, in Georgian or Latin letters and in any case; [] when nothing is near."""
    k = name_key(query)
    exact = [n for n in names if same_key(k, name_key(n))]
    if exact or not k.wl:
        return exact
    words = {n: name_key(n).wl for n in names}
    for alike in (_alike, _same_bones):  # the second only when the first finds nothing
        scored = [(sum(any(alike(q, w) for w in words[n]) for q in k.wl) / len(k.wl), n) for n in names]
        best = max((s for s, _ in scored), default=0)
        if best >= 0.5:
            return [n for s, n in scored if s == best]
    return []


# ── running one ──────────────────────────────────────────────────────────────
def _bad_args(e: ValidationError) -> str:
    return "wrong arguments: " + "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())[:400]


async def call(env: Env, tool: Tool, raw: dict, user) -> tuple[dict, Result | None]:
    """→ (what the model sees, the whole result). Never raises for a source that failed."""
    if not may_use(user.role, tool.role):
        return {"ok": False, "reason": "access denied: this is only for the CEO"}, None
    try:
        args = tool.args.model_validate({k: v for k, v in raw.items() if v not in ("", None)})  # a quick model writes "" for "not given"
    except ValidationError as e:
        return {"ok": False, "reason": _bad_args(e)}, None
    # after the limit the work goes on: what it reads from Syrve is saved, so the next question is quick
    work = asyncio.create_task(tool.run(env, args, user))
    env.background.add(work)
    work.add_done_callback(env.background.discard)
    done, _ = await asyncio.wait({work}, timeout=SECONDS)
    if not done:
        work.add_done_callback(lambda t: t.cancelled() or t.exception())
        log.warning("tool %s took longer than %d s", tool.name, SECONDS)
        return {"ok": False, "reason": "the source is slow and still being read; the same question can be asked again in a minute"}, None
    try:
        r = work.result()
    except NotFound as e:
        return {"ok": False, "reason": safe(str(e))[:2000]}, None
    except Exception as e:  # noqa: BLE001 — the text of an error may hold an address with a key: only its type is written down
        log.warning("tool %s failed: %s", tool.name, type(e).__name__)
        place = nav.places()[tool.nav_id].title.en
        return {"ok": False, "reason": f"the source of „{place}“ did not answer ({type(e).__name__}). The numbers are unknown, not zero."}, None
    p = nav.places()[r.nav_id or tool.nav_id]
    out = {"ok": True, "data": safe(r.data, fine=r.numbers), "source": {"label_ka": p.title.ka, "label_en": p.title.en, "nav_id": p.id}, "as_of": r.as_of or local_time(env),
           "period": _period(r.period), "warnings": [safe(w) for w in r.warnings]}
    return out, r


def by_name() -> dict[str, Tool]:
    from app.ai.tools import actions, analysis, delivery, documents, exports, finance, legal, marketing, menu, purchasing, rules, sales, staff, stock

    return {t.name: t for m in (analysis, finance, menu, documents, rules, purchasing, stock, delivery, sales, staff, legal, marketing, exports, actions) for t in m.TOOLS}


def _period(p: tuple[str, str] | None) -> dict | None:
    if not p:
        return None
    try:
        return {"from": p[0], "to": p[1], "days": (date.fromisoformat(p[1]) - date.fromisoformat(p[0])).days + 1}
    except ValueError:  # whole months
        return {"from": p[0], "to": p[1]}


def _plain_schema(v, defs: dict):
    """Without what models don't need, and with nested forms written out in place."""
    if isinstance(v, list):
        return [_plain_schema(x, defs) for x in v]
    if not isinstance(v, dict):
        return v
    if "$ref" in v:
        v = {**defs[v["$ref"].rsplit("/", 1)[1]], **{k: x for k, x in v.items() if k != "$ref"}}
    if "anyOf" in v:  # "text or nothing" → an optional text
        v = {**next(o for o in v["anyOf"] if o.get("type") != "null"), **{k: x for k, x in v.items() if k != "anyOf"}}
    out = {k: _plain_schema(x, defs) for k, x in v.items() if k not in ("title", "default", "pattern", "additionalProperties", "properties")}
    return out | ({"properties": {k: _plain_schema(x, defs) for k, x in v["properties"].items()}} if "properties" in v else {})


def schema(t: Tool) -> dict:
    """The tool as a model sees it."""
    p = t.args.model_json_schema()
    form = _plain_schema(p, p.get("$defs", {}))
    return {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": {"type": "object", "properties": form.get("properties", {}), "required": form.get("required", [])}}}
