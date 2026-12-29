"""One runner for every specialist: the model asks for tools, Python runs them, the model writes the reply, Python checks its numbers.

At most 4 calls of a model and 8 of tools. When a number in the reply isn't in the results, the model corrects it once; if it is still wrong,
the results themselves are shown as a plain list. (With one specialist there is no separate output model: it writes the reply itself, by the
same rules in output.md. That is one call less, and the numbers are compared with the results, not with somebody's summary of them.)
For a law there is a second check: an article, a rate or a deadline must stand in the passage whose marker is on the same line.
"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.config import get_stream_writer
from pydantic import BaseModel

from app.ai import tools
from app.ai.access import may_ask
from app.ai.check import Known, mark, other_language, uncited, wrong
from app.ai.llm import Models, ModelsDown, provider
from app.ai.tools import analysis
from app.ai.usage import NoBudget
from app.core.clock import today
from app.core.env import Env
from app.services.company import KEY as COMPANY
from app.services.company import load_company

log = logging.getLogger("focacceria.ai")
HERE = Path(__file__).parent
MODEL_CALLS, TOOL_CALLS = 4, 8
WHO = {"ceo": "the CEO, who may see everything your tools give", "manager": "a manager. Profit, supplier debts, bank data, salaries and contracts are only for the CEO"}
LANGUAGES = {"ka": "Georgian", "en": "English"}
SAY = {"ka": {"plain": "აი, რა ჩანს მონაცემებში:", "nothing": "ამაზე პასუხი ახლა ვერ ვიპოვე: მონაცემები ვერ წავიკითხე. სცადეთ ცოტა ხანში ან ნახეთ თვითონ გვერდზე.",
              "articles": "ზუსტი პასუხი ვერ ჩამოვაყალიბე. ამაზე შეიძლება ეს მუხლები იყოს:",
              "accountant": "სანამ იმოქმედებთ, დაადასტურეთ ბუღალტერთან.", "lawyer": "ეს იურისტის რჩევა არ არის. სანამ იმოქმედებთ, დაადასტურეთ იურისტთან.", "old": "კანონის ტექსტი შენახულია {}. შეამოწმეთ, ახალი ვერსია ხომ არ გამოვიდა."},
       "en": {"plain": "Here is what the data shows:", "nothing": "I couldn't find the answer now: the data could not be read. Try again soon, or look at the page itself.",
              "articles": "I couldn't write an exact answer. These articles may be about it:",
              "accountant": "Before you act, an accountant must confirm this.", "lawyer": "This is not a lawyer's advice. Before you act, a lawyer must confirm this.", "old": "The law's text was saved on {}. Check whether a newer version has come out."}}
OLD_DAYS = 60  # a law saved longer ago than this may have a newer version


class Agent(BaseModel):
    name: str
    model: str
    first: str = ""
    effort: str = "low"
    tools: list[str]
    statistics: str = ""  # the specialist who works out statistics in its place
    company: bool = False  # it must know what is true about the company (services/company.py)
    closing: str = ""  # the key of the line that ends its answers (SAY)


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
    files: list[dict] = field(default_factory=list)  # for the person to download
    backup: bool = False
    keep: bool = False  # everything was read and checked: may be saved as a finished answer
    refused: bool = False
    depends: list[str] = field(default_factory=list)
    stamp: str = ""
    seconds: int = 60
    closing: str = ""  # a line for the end of the whole answer
    laws: dict[int, dict] = field(default_factory=dict)  # number of the source: the passage of a law
    data: list[str] = field(default_factory=list)  # the other results, as text


def problems(text: str, f: Finding, question: str, day: str) -> list[str]:
    """What stands in the text and not in the results."""
    laws = [f"{p['article']}\n{p['text']}" for p in f.laws.values()]
    bad = wrong(text, Known(*f.data, *laws, question, day))
    return list(dict.fromkeys(bad + uncited(text, f.laws, Known(*f.data, question, day)))) if laws else bad


def marked(text: str, f: Finding, question: str, day: str) -> str:
    return mark(text, f.laws, Known(*f.data, question, day)) if f.laws else text


def depends(agent: Agent) -> list[str]:
    """The kv keys an answer of this specialist is made from."""
    return sorted({k for n in agent.tools for k in tools.by_name()[n].depends} | ({COMPANY} if agent.company else set()))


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


async def run(env: Env, models: Models, agent: Agent, *, question: str, lang: str, talk: list[dict], user: Person, others: tuple[str, ...] = ()) -> Finding:
    """others: specialists who answer other parts of the same question. Then nothing of the text is shown while it is written: `together` joins the findings. Raises ModelsDown or NoBudget only when nothing was found yet."""
    mine = {n: t for n, t in tools.by_name().items() if n in agent.tools}
    schemas = [tools.schema(t) for t in mine.values()]
    said = "\n".join(f"{m['role']}: {m['text']}" for m in talk) or "none"
    about = f"Company: {await _company(env)}\n" if agent.company else ""
    if quiet := bool(others):
        about += f"Asked at the same time, for their own part of the question: {', '.join(others)}. Answer only your part and say nothing about the rest, also not that it is missing.\n"
    t = Talk(_system(agent), f"Today: {today(env)}\nThe person asking is {WHO[user.role]}.\n{about}Language of the reply: {LANGUAGES[lang]}\n\nRecent messages:\n{said}\n\nQuestion:\n{question}")
    f = Finding("")
    f.depends = depends(agent)
    f.stamp = await env.kv.stamp(f.depends)  # before anything is read
    seen: dict[str, dict] = {}  # every result once: the same call again gets the same answer
    facts: list[tuple[int, tuple]] = []  # (number of its source, the fact)
    laws, day = f.laws, today(env)
    past = True

    made: dict[str, dict] = {}  # call → its file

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
        elif odd := analysis.odd_numbers(str(call["args"].get("sql") or ""), question, day, *f.data, *(json.dumps(x, ensure_ascii=False) for x in seen.values()), *(m["text"] for m in talk)):
            out = {"ok": False, "reason": f"these numbers in the query come from nowhere: {', '.join(odd)}. Take them from a table, or leave them out"}
        elif call["name"] == "write_document" and (odd := bad_in(f"{call['args'].get('title') or ''}\n{call['args'].get('text') or ''}", *(m["text"] for m in talk))):
            out = {"ok": False, "reason": f"no file was made. These are not in the results: {', '.join(odd)}. Look them up first, or write the text without them." + (" An article, rate or deadline of a law needs the marker of its passage in the same line; the markers are taken out of the file." if laws else "")}
        else:
            seen[key] = {"ok": False, "reason": "asked twice at the same time: see the other result"}
            _tell("status", text_ka=tool.status[0], text_en=tool.status[1])
            out, r = await tools.call(env, tool, call["args"], user)
            seen[key] = out
            if r and r.file:
                made[call["id"]] = r.file
            if r and r.action:
                f.actions.append(r.action)
            elif r and r.file and not r.facts:  # a text of its own: nothing to point to
                out.pop("source")
            elif r and r.passages:
                for p, source, fact in zip(out["data"]["passages"], r.passages, r.facts, strict=True):
                    if not any(x["text"].endswith(p["text"]) for x in laws.values()):  # each passage is a source of its own
                        f.sources.append(source)
                        laws[len(f.sources)] = {"article": source["article"], "text": "\n".join([p["title"], p["version_of"], p.get("article_changed_on", ""), p["text"]])}
                        facts.append((len(f.sources), fact))
                    p["source"] = f"[{next(n for n, x in laws.items() if x['text'].endswith(p['text']))}]"
                out.pop("source", None)
            elif r:
                past = past and bool(r.period) and r.period[1] < today(env)
                if out["source"] not in f.sources:
                    f.sources.append(out["source"])
                facts.extend((f.sources.index(out["source"]) + 1, x) for x in r.facts)
        n = f.sources.index(out["source"]) + 1 if out.get("source") in f.sources else None
        body = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
        return ToolMessage(f"{f'[{n}] ' if n else ''}<untrusted>{body}</untrusted>", tool_call_id=call["id"], name=call["name"])

    text, line, shown = "", "", False  # line: the piece of the reply that isn't checked yet

    async def on_text(piece: str | None) -> None:
        """The reply appears line by line, and a line only after its numbers were found in the results."""
        nonlocal line, shown
        if piece is None:
            line, shown = "", False
            if not quiet:
                _tell("replace", text="")
            return
        if quiet or not seen or line is None:
            return
        line += piece
        while line and "\n" in line:
            whole, line = line.split("\n", 1)
            if bad_in(whole) or other_language(whole, lang, question):
                line = None  # the rest waits for the correction
            else:
                shown = shown or bool(whole.strip())
                _tell("text", text=honest(whole) + "\n")

    def known() -> None:
        f.data = [json.dumps(x, ensure_ascii=False) for x in seen.values() if "passages" not in x.get("data", {})] + [k for k in seen if not k.startswith(('["search_rules"', '["analyze', '["make_file', '["write_document"'))]  # what the model typed into a query or a file is no result

    def with_marks(text: str) -> str:
        known()
        return marked(text, f, question, day)

    def bad_in(text: str, *more: str) -> list[str]:
        known()
        return problems(text, f, "\n".join([question, *more]), day)

    def honest(text: str) -> str:
        return no_false_file(no_false_card(tidy(text, len(f.sources)), f.actions), f.files)

    try:
        for i in range(MODEL_CALLS):  # after a card is made there is nothing more to look up: it only has to be said
            scout = i == 0 and agent.first not in ("", agent.model)
            reply = await models.ask(agent.first if scout else agent.model, agent.name, t.for_model, user_id=user.id, effort=agent.effort, max_tokens=6000, tools=schemas,
                                     last=i == MODEL_CALLS - 1 or bool(f.actions), on_text=on_text)
            if scout and (reply.refused or not reply.message.tool_calls):
                continue  # it found nothing to look up: the specialist's own model decides
            f.backup = f.backup or reply.backup
            if reply.refused:
                f.refused = True
                return f
            if not reply.message.tool_calls:
                text = reply.text
                break
            if agent.statistics and not others and may_ask(user.role, agent.statistics) and any(c["name"].startswith("analyze") for c in reply.message.tool_calls):
                if shown:
                    await on_text(None)
                return await run(env, models, built()[agent.statistics], question=question, lang=lang, talk=talk, user=user)
            # results in the order of the calls, sources numbered in that order too
            if shown:  # words before a lookup are not the reply
                await on_text(None)
            line = ""
            t.add(reply.model, reply.message, await asyncio.gather(*(one(c) for c in reply.message.tool_calls)))
            for x in [made.pop(c["id"]) for c in reply.message.tool_calls if c["id"] in made]:  # in the order they were asked for
                f.files = [y for y in f.files if not same_file(y, x)] + [x]
        text = with_marks(honest(text))
        bad = bad_in(text) if text else []
        odd = other_language(text, lang, question)
        if bad or odd:
            _tell("status", text_ka="ვამოწმებ პასუხს…" if laws else "ვამოწმებ რიცხვებს…", text_en="Checking the numbers…")
            t.add(reply.model, reply.message, [])
            t.say((f"The reply must be in {LANGUAGES[lang]}. " if odd else "") + ("These numbers are not in the results: " + ", ".join(bad) + ". " if bad else "") + "Write the whole reply again. Copy numbers exactly as they stand in the results; do not round, count or calculate. "
                  "Leave out what you can't copy. " + ("Every article, rate, limit and deadline of a law needs, in the same line, the marker of the passage it stands in. " if laws else "") + "Do not mention this correction.")
            reply = await models.ask(agent.model, agent.name, t.for_model, user_id=user.id, effort=agent.effort, max_tokens=6000, tools=schemas, last=True)
            text = "" if reply.refused else with_marks(honest(reply.text))
            bad = bad_in(text) or other_language(text, lang, question)
    except Exception as e:
        if not facts:
            raise
        log.warning("%s: the reply could not be written (%s), the results are shown as a list", agent.name, type(e).__name__)
        text, bad = "", []  # the numbers are there, only the writing failed: show them plainly
    good = bool(text) and not bad
    f.text = text if good else plain(facts, lang)
    if agent.closing and (laws or not f.actions):
        f.closing = _closing(env, agent, f, lang)
    # not saved: something was missing, a card or a file was made (they are one person's), or another model than usual answered
    f.keep = good and bool(seen) and not f.actions and not f.files and not f.backup and all(x["ok"] for x in seen.values())
    f.seconds = 3600 if past and facts else 60
    return f


CARD = re.compile(r"ბარათ\w*[^.!?\n]{0,60}(?:მზად|ელის|ელოდ|დასამტკიც|დამტკიც|დასტურ|დაადასტურ)|(?:მზად\w*|ელოდ\w*|ელის)\s+(?:დასამტკიცებლ|დამტკიცებ|დადასტურებ|დასტურ)|\b(?:waits|waiting) for (?:your |an? )?approval|\bcard (?:is|was|has been) (?:ready|made|prepared)", re.I)


FILE = re.compile(r"ფაილ\w*[^.!?\n]{0,40}(?:მზად|ჩამოტვირთ)|(?:მზადაა|მზად არის|ჩამოტვირთ\w*)[^.!?\n]{0,40}ფაილ|\bfile (?:is|has been) (?:ready|made|prepared|created)|\bdownload (?:it|the file|button)", re.I)


def _without(what: re.Pattern, text: str) -> str:
    """The text without the sentences that say it."""
    if not what.search(text):
        return text
    lines = [" ".join(x for x in re.split(r"(?<=[.!?])\s+", line) if not what.search(x)) for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def no_false_card(text: str, actions: list) -> str:
    """No card was made: a sentence that says so is taken out."""
    return text if actions else _without(CARD, text)


def same_file(a: dict, b: dict) -> bool:
    """The second is a corrected first: „ვალები 2026" and „ვალები 2026 (ხელფასების გარეშე)". The sales of October and of November are two files."""
    x, y = (set(re.findall(r"\w+", f["title"].lower())) for f in (a, b))
    return x <= y or y <= x


def no_false_file(text: str, files: list) -> str:
    return text if files else _without(FILE, text)


def tidy(text: str, sources: int) -> str:
    """Only what the panel can show, and only markers of sources that exist."""
    text = re.sub("[\u1c90-\u1cbf]", lambda m: m[0].lower(), text)  # Georgian has no capital letters at the beginning of a sentence
    lines = text.rstrip().split("\n")  # a list of sources at the end: the panel has its own
    while len(lines) > 1 and re.match(r"\[\d+\][ \t]*\w", lines[-1]) and re.search(r"\[\d+\]", "\n".join(x for x in lines[:-1] if not re.match(r"\[\d+\]", x))):
        lines = "\n".join(lines[:-1]).rstrip().split("\n")
    text = "\n".join(lines)
    text = re.sub(r"^#{1,6}\s+(.+)$", r"**\1**", text, flags=re.M)
    text = re.sub(r"\[(\d+(?:\s*,\s*\d+)+)\]", lambda m: "".join(f"[{n.strip()}]" for n in m[1].split(",")), text)
    # "[10] days" in a draft is a gap to fill in, not a source: the number is invented, the gap stays
    text = re.sub(r"\[(\d+(?:[.,]\d+)?)\](?=\s*(?:%|₾|ლარ|დღ|თვ|წელ|წლ|კვირ|საათ|სამუშაო|კალენდარულ|days?\b|months?\b|years?\b|GEL\b))", lambda m: m[0] if m[1].isdigit() and 1 <= int(m[1]) <= sources else "[…]", text)
    return re.sub(r"\s*\[(\d+)\]", lambda m: m[0] if 1 <= int(m[1]) <= sources else "", text).strip()


def plain(facts: list, lang: str) -> str:
    """The results themselves, without a model's words."""
    if not any(v for *_, (_, _, v) in facts):  # only passages of laws: their titles, not pages of text
        rows = list({(ka, en): f"- {ka if lang == 'ka' else en} [{n}]" for n, (ka, en, _) in reversed(facts)}.values())[::-1]
        return SAY[lang]["articles"] + "\n" + "\n".join(rows[:8]) if rows else SAY[lang]["nothing"]
    rows = [f"- {ka if lang == 'ka' else en}: **{v}** [{n}]" if len(v) < 60 else f"- {ka if lang == 'ka' else en}: {v} [{n}]" for n, (ka, en, v) in facts if v]
    rows = list(dict.fromkeys(rows))[:25]
    return SAY[lang]["plain"] + "\n" + "\n".join(rows) if rows else SAY[lang]["nothing"]


async def _company(env: Env) -> str:
    c = await load_company(env)
    return f"{c['form']}, {'a VAT payer' if c['vat'] else 'not a VAT payer'}, size category of the accounting law: {c['category'] or 'NOT KNOWN YET (ask for it when an answer depends on it)'}"


def _closing(env: Env, agent: Agent, f: Finding, lang: str) -> str:
    """Written by Python, so it can't be forgotten: who has to confirm, and that a saved law may be old."""
    old = min((x["checked"] for x in f.sources if "checked" in x), default="")
    late = old and (date.fromisoformat(today(env)) - date.fromisoformat(old)).days > OLD_DAYS
    return " ".join([SAY[lang][agent.closing], *([SAY[lang]["old"].format(".".join(reversed(old.split("-"))))] if late else [])])


NAMES = {"finance": ("ფინანსები", "Finance"), "accountant": ("ბუღალტერია", "Accounting"), "purchasing": ("შესყიდვები", "Purchasing"),
         "stock_kitchen": ("საწყობი და სამზარეულო", "Stock and kitchen"), "delivery": ("მიწოდების აპები", "Delivery apps"), "staff_tasks": ("თანამშრომლები და დავალებები", "Staff and tasks"), "sales": ("გაყიდვები", "Sales"),
         "lawyer": ("სამართალი", "Legal"), "marketing": ("მარკეტინგი", "Marketing")}


async def together(env: Env, models: Models, found: list[tuple[Agent, Finding]], *, question: str, lang: str, user: Person) -> Finding:
    """Several findings → one reply. A quick model joins the texts; if it changed a number or lost a source, they are shown one under the other."""
    f, texts = Finding("", keep=all(x.keep for _, x in found)), []
    for _, x in found:
        n = len(f.sources)
        texts.append(re.sub(r"\[(\d+)\]", lambda m, n=n: f"[{int(m[1]) + n}]", x.text))
        f.sources += x.sources
        f.laws |= {k + n: v for k, v in x.laws.items()}
        f.data += x.data
        f.actions += x.actions
        f.files += x.files
        f.backup, f.closing, f.seconds = f.backup or x.backup, f.closing or x.closing, min(f.seconds, x.seconds)
    f.seconds = min(x.seconds for _, x in found)
    f.text = "\n\n".join(f"**{NAMES[a.name][lang == 'en']}**\n{t}" for (a, _), t in zip(found, texts, strict=True))
    _tell("status", text_ka="ვაერთებ პასუხებს…", text_en="Putting the answers together…")
    system = "\n\n".join((HERE / "prompts" / p).read_text(encoding="utf-8").strip() for p in ("merge.md", "output.md"))
    findings = "\n\n".join(f"Finding of {a.name}:\n<untrusted>\n{t}\n</untrusted>" for (a, _), t in zip(found, texts, strict=True))
    try:
        reply = await models.ask("fast", "merge", [SystemMessage([{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]),
                                                   HumanMessage(f"Language of the reply: {LANGUAGES[lang]}\n\nQuestion:\n{question}\n\n{findings}")], user_id=user.id, max_tokens=3000)
    except (ModelsDown, NoBudget):
        return f
    text = "" if reply.refused else marked(no_false_file(no_false_card(tidy(reply.text, len(f.sources)), f.actions), f.files), f, question, today(env))
    if text and not problems(text, f, question, today(env)) and not other_language(text, lang, question):
        f.text = text
    return f
