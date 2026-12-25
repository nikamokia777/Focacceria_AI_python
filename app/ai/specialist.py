"""One runner for every specialist: the model asks for tools, Python runs them, the model writes the reply, Python checks its numbers.

At most 4 calls of a model and 8 of tools. When a number in the reply isn't in the results, the model corrects it once; if it is still wrong,
the results themselves are shown as a plain list. (With one specialist there is no separate output model: it writes the reply itself, by the
same rules in output.md. That is one call less, and the numbers are compared with the results, not with somebody's summary of them.)
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.config import get_stream_writer
from pydantic import BaseModel

from app.ai import tools
from app.ai.check import Known, wrong
from app.ai.llm import Models, provider
from app.core.clock import today
from app.core.env import Env

log = logging.getLogger("focacceria.ai")
HERE = Path(__file__).parent
MODEL_CALLS, TOOL_CALLS = 4, 8
LANGUAGES = {"ka": "Georgian", "en": "English"}
SAY = {"ka": {"plain": "აი, რა ჩანს მონაცემებში:", "nothing": "ამაზე პასუხი ახლა ვერ ვიპოვე: მონაცემები ვერ წავიკითხე. სცადეთ ცოტა ხანში ან ნახეთ თვითონ გვერდზე."},
       "en": {"plain": "Here is what the data shows:", "nothing": "I couldn't find the answer now: the data could not be read. Try again soon, or look at the page itself."}}


class Agent(BaseModel):
    name: str
    model: str
    first: str = ""
    effort: str = "low"
    tools: list[str]


@lru_cache
def built() -> dict[str, Agent]:
    rows = yaml.safe_load((HERE / "agents.yaml").read_text(encoding="utf-8"))
    have = tools.by_name()
    made = {n: Agent(name=n, **r) for n, r in rows.items()}
    for a in made.values():
        if missing := set(a.tools) - have.keys():
            raise ValueError(f"agents.yaml: {a.name} has tools that don't exist: {missing}")
    return made


@dataclass
class Person:
    id: int
    role: str


@dataclass
class Finding:
    text: str
    sources: list[dict] = field(default_factory=list)
    actions: list[dict] = field(default_factory=list)
    backup: bool = False
    keep: bool = False  # everything was read and checked: may be saved as a finished answer
    refused: bool = False
    depends: list[str] = field(default_factory=list)
    stamp: str = ""
    seconds: int = 60


def _system(agent: Agent) -> SystemMessage:
    text = "\n\n".join((HERE / "prompts" / f).read_text(encoding="utf-8").strip() for f in ("shared.md", f"{agent.name}.md", "output.md"))
    return SystemMessage([{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}])


def _tell(event: str, **data) -> None:
    get_stream_writer()({"event": event, "data": data})


class Talk:
    """What was said so far. A provider gets its own messages back unchanged (it checks them); the other one gets the same as plain text."""

    def __init__(self, system: SystemMessage, ask: str):
        self.start, self.steps = [system, HumanMessage(ask)], []

    def add(self, model: str, msg: AIMessage, results: list[ToolMessage]) -> None:
        self.steps.append((provider(model), msg, results))

    def say(self, text: str) -> None:
        self.steps.append(("", None, [HumanMessage(text)]))

    def for_model(self, model: str) -> list:
        out = list(self.start)
        for who, msg, more in self.steps:
            if not who:
                out += more
            elif who == provider(model):
                out += [msg, *more]
            elif more:
                out.append(HumanMessage("Results you asked for:\n" + "\n".join(str(m.content) for m in more)))
            else:
                out.append(HumanMessage(f"Your reply was:\n{msg.text}"))
        return out


async def run(env: Env, models: Models, agent: Agent, *, question: str, lang: str, talk: list[dict], user: Person) -> Finding:
    """Raises ModelsDown or NoBudget only when nothing was found yet."""
    mine = {n: t for n, t in tools.by_name().items() if n in agent.tools}
    schemas = [tools.schema(t) for t in mine.values()]
    said = "\n".join(f"{m['role']}: {m['text']}" for m in talk) or "none"
    t = Talk(_system(agent), f"Today: {today(env)}\nLanguage of the reply: {LANGUAGES[lang]}\n\nRecent messages:\n{said}\n\nQuestion:\n{question}")
    f = Finding("")
    f.depends = sorted({k for x in mine.values() for k in x.depends})
    f.stamp = await env.kv.stamp(f.depends)  # before anything is read
    seen: dict[str, dict] = {}  # every result once: the same call again gets the same answer
    facts: list[tuple[str, list]] = []
    past = True

    async def one(call: dict) -> ToolMessage:
        nonlocal past
        key = json.dumps([call["name"], call["args"]], sort_keys=True, ensure_ascii=False)
        tool = mine.get(call["name"])
        if key in seen:
            out = seen[key]
        elif not tool:
            out = {"ok": False, "reason": "there is no such tool"}
        elif len(seen) >= TOOL_CALLS:
            out = {"ok": False, "reason": "no more lookups for this question: answer with what you have and say what is missing"}
        else:
            seen[key] = {"ok": False, "reason": "asked twice at the same time: see the other result"}
            _tell("status", text_ka=tool.status[0], text_en=tool.status[1])
            out, r = await tools.call(env, tool, call["args"], user)
            seen[key] = out
            if r and r.action:
                f.actions.append(r.action)
            elif r:
                facts.append((out["source"]["nav_id"], r.facts))
                past = past and bool(r.period) and r.period[1] < today(env)
                if out["source"] not in f.sources:
                    f.sources.append(out["source"])
        n = f.sources.index(out["source"]) + 1 if out.get("source") in f.sources else None
        body = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
        return ToolMessage(f"{f'[{n}] ' if n else ''}<untrusted>{body}</untrusted>", tool_call_id=call["id"], name=call["name"])

    text, line, shown = "", "", False  # line: the piece of the reply that isn't checked yet

    async def on_text(piece: str | None) -> None:
        """The reply appears line by line, and a line only after its numbers were found in the results."""
        nonlocal line, shown
        if piece is None:
            line, shown = "", False
            _tell("replace", text="")
            return
        if not seen or line is None:
            return
        line += piece
        while line and "\n" in line:
            whole, line = line.split("\n", 1)
            if wrong(whole, known()):
                line = None  # the rest waits for the correction
            else:
                shown = shown or bool(whole.strip())
                _tell("text", text=tidy(whole, len(f.sources)) + "\n")

    def known() -> Known:
        return Known(*(json.dumps(x, ensure_ascii=False) for x in seen.values()), *seen, question, today(env))

    try:
        for i in range(MODEL_CALLS):
            scout = i == 0 and agent.first not in ("", agent.model)
            reply = await models.ask(agent.first if scout else agent.model, agent.name, t.for_model, user_id=user.id, effort=agent.effort, max_tokens=6000, tools=schemas,
                                     last=i == MODEL_CALLS - 1, on_text=on_text)
            if scout and (reply.refused or not reply.message.tool_calls):
                continue  # it found nothing to look up: the specialist's own model decides
            f.backup = f.backup or reply.backup
            if reply.refused:
                f.refused = True
                return f
            if not reply.message.tool_calls:
                text = reply.text
                break
            # results in the order of the calls, sources numbered in that order too
            if shown:  # words before a lookup are not the reply
                await on_text(None)
            line = ""
            t.add(reply.model, reply.message, await asyncio.gather(*(one(c) for c in reply.message.tool_calls)))
        text = tidy(text, len(f.sources))
        bad = wrong(text, known()) if text else []
        if bad:
            _tell("status", text_ka="ვამოწმებ რიცხვებს…", text_en="Checking the numbers…")
            t.add(reply.model, reply.message, [])
            t.say("These numbers are not in the results: " + ", ".join(bad) + ". Write the whole reply again. Copy numbers exactly as they stand in the results; do not round, count or calculate. "
                  "Leave out what you can't copy. Do not mention this correction.")
            reply = await models.ask(agent.model, agent.name, t.for_model, user_id=user.id, effort=agent.effort, max_tokens=6000, tools=schemas, last=True)
            text = "" if reply.refused else tidy(reply.text, len(f.sources))
            bad = wrong(text, known())
    except Exception as e:
        if not facts:
            raise
        log.warning("%s: the reply could not be written (%s), the results are shown as a list", agent.name, type(e).__name__)
        text, bad = "", []  # the numbers are there, only the writing failed: show them plainly
    good = bool(text) and not bad
    f.text = text if good else plain(facts, f.sources, lang)
    # not saved: something was missing, a card was made, or another model than usual answered
    f.keep = good and bool(seen) and not f.actions and not f.backup and all(x["ok"] for x in seen.values())
    f.seconds = 3600 if past else 60
    return f


def tidy(text: str, sources: int) -> str:
    """Only what the panel can show, and only markers of sources that exist."""
    text = re.sub(r"^#{1,6}\s+(.+)$", r"**\1**", text, flags=re.M)
    text = re.sub(r"\[(\d+(?:\s*,\s*\d+)+)\]", lambda m: "".join(f"[{n.strip()}]" for n in m[1].split(",")), text)
    return re.sub(r"\s*\[(\d+)\]", lambda m: m[0] if 1 <= int(m[1]) <= sources else "", text).strip()


def plain(facts: list, sources: list[dict], lang: str) -> str:
    """The results themselves, without a model's words."""
    rows: list[str] = []
    ids: list[Any] = [s["nav_id"] for s in sources]
    for nav_id, fs in facts:
        rows += [f"- {ka if lang == 'ka' else en}: **{v}** [{ids.index(nav_id) + 1}]" for ka, en, v in fs]
    rows = list(dict.fromkeys(rows))[:25]
    return SAY[lang]["plain"] + "\n" + "\n".join(rows) if rows else SAY[lang]["nothing"]
