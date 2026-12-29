"""The way of a question, as a LangGraph graph.

    recall ─ saved answer? ─────────────────────────────────► save
      └► find ─ the question names a place ─────────────────► save
           └► route (fast model: what is asked, which place) ─► save
                 ├► help (writes from the how-to texts) ──────► save
                 └► specialist (one, or up to three at once) ──► save

With an attached photo, PDF or Excel file (uploads.py) the question goes past the saved answers and the site's places straight to the router,
and the specialist gets what was read from it. Such an answer is never saved for the next one.

A question for a specialist that isn't built yet (agents.yaml) gets an honest "not yet" and a button to the right tab.
Every step tells the panel what it does through the stream writer. The state is kept between questions of one chat (checkpointer),
but only `history` is used again.
"""

import asyncio
import re
from pathlib import Path
from typing import Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.ai import cache, nav, specialist, usage
from app.ai.check import other_language
from app.ai.access import AGENTS, may_ask, may_decide
from app.ai.actions import TYPES
from app.ai.llm import Models, ModelsDown
from app.ai.rag import search
from app.core.env import Env

PROMPTS = Path(__file__).parent / "prompts"
# until it is built: the Labour Code is among the Accountant's laws
STANDS_IN: dict[str, str] = {}  # all specialists are built
# whose numbers a page shows: used when the router took a question about them for "how do I …"
OWNERS = {"dashboard.employees": "staff_tasks", "dashboard.tasks": "staff_tasks", "dashboard.ratings": "marketing", "dashboard.documents": "accountant", "dashboard.live": "sales", "dashboard": "finance", "main": "finance",
          "pricecheck.storage": "stock_kitchen", "pricecheck.semi": "stock_kitchen", "pricecheck.report": "stock_kitchen", "pricecheck.debts": "finance", "pricecheck.settings": "", "pricecheck": "purchasing"}
KEEP = 6  # messages of the talk that are remembered
CANDIDATES = 12
Agent = Literal["finance", "accountant", "lawyer", "purchasing", "stock_kitchen", "delivery", "staff_tasks", "sales", "marketing"]
PAGES = {"/": {"ka": "მთავარი", "en": "Main"}, "/dashboard/": {"ka": "დეშბორდი", "en": "Dashboard"}, "/pricecheck": {"ka": "PriceCheck", "en": "PriceCheck"}}

SAY = {
    "ka": {
        "hello": "მე ამ საიტზე გეხმარებით: ვიპოვი საჭირო გვერდს ან ღილაკს და აგიხსნით, როგორ კეთდება რამე. ვპასუხობ გაყიდვებზე, Wolt-ის, Glovo-სა და Bolt-ის ინვოისებზე, მომწოდებლებზე, ფასებზე, შეკვეთებზე, ნაშთებზე, ცვლებსა და დავალებებზე, ვწერ პასუხს შეფასებაზე და კამპანიის ტექსტს. დირექტორს ვპასუხობ მოგებაზე, ვალებზე, ხარჯებსა და ხელფასებზე, გადასახადებზე, ბუღალტერიასა და შრომის კანონზე მუხლებით, ასევე თქვენს ხელშეკრულებებზე. რა გჭირდებათ?",
        "two": "ორი ადგილი შეესაბამება. რომელი გჭირდებათ?",
        "ceo": "ეს ინფორმაცია მხოლოდ დირექტორისთვისაა.",
        "later": "ამ კითხვაზე თვითონ პასუხს ვერ გავცემ. აქ ნახავთ:",
        "closest": "ნაბიჯები გზამკვლევში არ წერია. ყველაზე ახლო ადგილია:",
        "not_written": "ამის შესახებ საიტის გზამკვლევში არაფერი წერია.",
        "later_do": "ამას თვითონ ვერ ვაკეთებ. აქ გააკეთებთ:",
        "later_none": "ამაზე პასუხს ვერ გეტყვით: ასეთი მონაცემი აპში არ არის.",
        "unknown": "ასეთი ადგილი საიტზე ვერ ვიპოვე. სცადეთ სხვა სიტყვებით.",
        "down": "ახლა კითხვას ბოლომდე ვერ ვამუშავებ. სიტყვების მიხედვით ყველაზე ახლოს ეს ადგილებია:",
        "budget": "დღევანდელი ლიმიტი ამოიწურა. სიტყვების მიხედვით ყველაზე ახლოს ეს ადგილებია:",
        "refused": "ამ კითხვაზე პასუხს ვერ გავცემ.",
        "part": "ეს ნაწილი აკლია, ახლა ვერ მოვამზადე: {}.",
        "ceo_part": "კითხვის დანარჩენი ნაწილი მხოლოდ დირექტორისთვისაა.",
    },
    "en": {
        "hello": "I help with this site: I find the right page or button and explain how things are done. I answer about sales, the invoices of Wolt, Glovo and Bolt, suppliers, prices, orders, stock, shifts and tasks, and I draft review replies and campaigns. For the CEO I also answer about profit, debts, expenses and salaries, about taxes, accounting and labour law with the articles of the law, and about your contracts. What do you need?",
        "two": "Two places fit. Which one do you need?",
        "ceo": "This information is only for the CEO.",
        "later": "I can't answer this myself. You can see it here:",
        "closest": "The guide has no steps for this. The closest place is:",
        "not_written": "The site's guide says nothing about this.",
        "later_do": "I can't do this myself. You can do it here:",
        "later_none": "I can't answer this: the app has no such data.",
        "unknown": "I couldn't find such a place on the site. Try other words.",
        "down": "I can't work out the question right now. By its words, these places are the closest:",
        "budget": "Today's limit is used up. By the question's words, these places are the closest:",
        "refused": "I can't answer this question.",
        "part": "This part is missing, I couldn't prepare it now: {}.",
        "ceo_part": "The rest of the question is only for the CEO.",
    },
}


class Refusal(Exception):
    pass


class Route(BaseModel):
    """What the router model fills in."""

    standalone_question: str
    language: Literal["ka", "en"]
    intent: Literal["data", "how_to", "navigate", "legal", "draft", "action", "small_talk"]
    agents: list[Agent] = Field(description="0 to 3 names")
    parts: list[str] = Field(description="with 2 or 3 agents: for each agent, in the same order, its own part of the question; else empty")
    nav_id: str | None
    nav_alt: str | None
    navigate_now: bool
    clarify: str | None


class State(TypedDict, total=False):
    # the question
    question: str
    lang: Literal["ka", "en"]
    role: str
    user_id: int
    tab: str
    today: str
    attached: str  # what was read from an attached file, with Python's checks: for the specialist
    attached_about: str  # the same in one line: for the router
    attached_agent: str  # who answers when the router chose nobody
    # kept from question to question
    history: list[dict]
    last: dict  # the question before this one and where its answer is saved: asked again at once, it needs no model
    # on the way
    standalone: str
    candidates: list[str]
    passages: list[dict]
    route: dict | None
    answer: dict | None  # {text, places, now, sources, complete}
    keep: bool  # may be saved as a finished answer
    fresh_while: dict  # … while this holds: cache.put's depends, stamp and seconds
    cached: bool


def fresh(**question) -> State:
    """A new question: everything on the way is emptied, the history stays."""
    return State(**{"attached": "", "attached_about": "", "attached_agent": "", **question}, standalone="", candidates=[], passages=[], route=None, answer=None, keep=False, fresh_while={}, cached=False)


def tell(event: str, **data) -> None:
    get_stream_writer()({"event": event, "data": data})


def _prompt(name: str) -> SystemMessage:
    """The part that never changes comes first and is marked, so the provider doesn't charge its full price every time."""
    return SystemMessage([{"type": "text", "text": (PROMPTS / name).read_text(encoding="utf-8"), "cache_control": {"type": "ephemeral"}}])


# ── answers without a model ──────────────────────────────────────────────────
def where(p: nav.Place, lang: str) -> str:
    """Dashboard → Debts → Expenses"""
    way = [PAGES[p.page][lang]]
    around = [x for x in nav.places().values() if x.id != p.id and (x.page, x.hash) == (p.page, p.hash)]
    if p.view != "settings":  # the settings window opens over any tab
        way += [getattr(x.title, lang) for x in around if x.kind == "tab"]
    if p.kind == "button":
        way += [getattr(x.title, lang) for x in around if x.kind == "view" and x.view == p.view]
    if p.kind != "page":
        way.append(getattr(p.title, lang))
    return " → ".join(way)


def show(places: list[nav.Place], lang: str, *, now: bool = False, intro: str = "") -> dict:
    if len(places) == 1:
        p = places[0]
        text = f"**{where(p, lang)}**\n{getattr(p.description, lang)}"
    else:
        text = "\n".join(f"- **{where(p, lang)}**" for p in places)
    return {"text": f"{intro}\n{text}".strip(), "places": [p.id for p in places], "now": now and len(places) == 1, "sources": []}


def say(what: str, lang: str) -> dict:
    return {"text": SAY[lang][what], "places": [], "now": False, "sources": []}


def owner(nav_id: str | None) -> str:
    return next((a for p, a in OWNERS.items() if nav_id and (nav_id == p or nav_id.startswith(p + "."))), "")


def can_tell(role: str, nav_id: str | None) -> str:
    """Who can answer this person about the numbers of a page; "" = nobody, then the page itself is the best answer."""
    a = owner(nav_id)
    return a if a in specialist.built() and may_ask(role, a) else ""


def specialists_for(r: Route, role: str) -> list[specialist.Agent]:
    """The specialists the router chose that are built and may answer this person."""
    if r.intent in ("navigate", "how_to", "small_talk"):
        return []
    names = [STANDS_IN.get(a, a) if a not in specialist.built() and r.intent in ("data", "legal") else a for a in r.agents]
    return [specialist.built()[a] for a in dict.fromkeys(names) if a in specialist.built() and may_ask(role, a)][:3]


def part_of(r: Route, agent: str, whole: str) -> str:
    """The question of one specialist. With several, each gets only its own part: from the whole question a quick model may pick the wrong half."""
    if len(r.agents) < 2 or len(r.parts) != len(r.agents):
        return whole
    mine = [p.strip()[:1000] for a, p in zip(r.agents, r.parts, strict=True) if agent in (a, STANDS_IN.get(a))]
    return "\n".join(mine) if mine and all(mine) else whole


def answer_for(r: Route, state: State) -> dict:
    """The router's choice → the answer. Its IDs count only when they were among the candidates this role may see."""
    lang, role = state["lang"], state["role"]
    chosen = [nav.allowed(i, role) for i in dict.fromkeys([r.nav_id, r.nav_alt]) if i in state["candidates"]]
    places = [p for p in chosen if p]
    if r.clarify and not places:
        return {"text": r.clarify.strip()[:300], "places": [], "now": False, "sources": []}
    if r.intent == "small_talk" and not places:
        return say("hello", lang)
    agents = [a for a in dict.fromkeys(r.agents) if a in AGENTS][:3]
    if agents and r.intent not in ("navigate", "how_to"):
        if not any(may_ask(role, a) for a in agents):
            return say("ceo", lang)
        later = SAY[lang]["later_do" if r.intent in ("action", "draft") else "later"]
        return show(places[:1], lang, intro=later) if places else say("later_none", lang)
    if not places:
        return say("unknown" if r.intent in ("navigate", "how_to") else "later_none", lang)
    if len(places) > 1:
        return show(places, lang, intro=SAY[lang]["two"])
    return show(places, lang, now=r.navigate_now)


# ── the steps ────────────────────────────────────────────────────────────────
def build(env: Env, models: Models, checkpointer=None):
    def key(state: State, question: str, talk: list | None = None) -> str:
        return cache.key(env, role=state["role"], lang=state["lang"], question=question, talk=talk, kind="fact" if nav.asks_fact(question) else "answer")  # „ვალები" opens the page, „ვალები?" is answered

    def same(state: State) -> str:
        return cache.digest(nav.normal(state["question"]), nav.asks_fact(state["question"]), state["lang"], state["role"], state["today"], cache.version())

    async def recall(state: State) -> dict:
        if state.get("attached"):
            return {}  # the same words about another photo are another question
        history = state.get("history") or []
        if state.get("last", {}).get("same") == same(state) and (saved := await cache.get(env, state["last"]["key"])):
            return {"answer": saved, "cached": True}
        saved = await cache.get(env, key(state, state["question"]))
        if saved and (saved["complete"] or not history):
            return {"answer": saved, "cached": True}
        saved = await cache.get(env, key(state, state["question"], history)) if history else None
        return {"answer": saved, "cached": True} if saved else {}

    async def find(state: State) -> dict:
        q, role, lang = state["question"], state["role"], state["lang"]
        if state.get("attached"):
            return {"candidates": [], "passages": []}  # the question is about the file, not about a place on the site
        p = nav.direct(q, role)
        if p and nav.asks_fact(q) and can_tell(role, p.id):
            p = None  # „ვალები?" wants the amount
        if p and nav.asks_file(q):
            p = None  # the assistant makes the file
        at_once = {"answer": {**show([p], lang, now=True), "complete": True}, "standalone": q, "keep": True} if p else {}
        if p and not nav.asks_how(q):
            return at_once
        tell("status", text_ka="ვეძებ საიტზე…", text_en="Looking through the site…")
        hits = await search.find(env, q, collection="app_guide", role=role, on=state["today"], user_id=state["user_id"])
        if p and not any(h.key.startswith("howto:") for h in hits[:3]):  # "how do I …" with no steps written for it: the place is the answer
            return at_once
        by_meaning = [h.metadata["nav_id"] for h in hits]
        by_letters = [p.id for p in nav.search(q, role, CANDIDATES)]
        ids: list[str] = []
        for i in range(max(len(by_meaning), len(by_letters))):  # one from each list in turn
            ids += by_meaning[i : i + 1] + by_letters[i : i + 1]
        guides = [h for h in hits if h.key.startswith("howto:") and h.metadata.get("language") == lang][:2]
        passages = [{"title_ka": h.metadata["title_ka"], "title_en": h.metadata["title_en"], "nav_id": h.metadata["nav_id"], "text": h.content}
                    for h in (await search.with_neighbours(env, guides) if guides else [])]
        return {"candidates": [i for i in dict.fromkeys(ids) if nav.allowed(i, role)][:CANDIDATES], "passages": passages}

    async def route(state: State) -> dict:
        lang = state["lang"]
        listed = "\n".join(f"- {p.id}: {p.title.ka} / {p.title.en}. {p.description.en}" for p in map(nav.places().get, state["candidates"]))
        talk = "\n".join(f"{m['role']}: {m['text']}" for m in state.get("history") or []) or "none"
        attached = f"Attached by the person: {state['attached_about']}\n" if state.get("attached") else ""
        ask = (f"Today: {state['today']}\nRole: {state['role']}\nOpen tab: {state['tab'] or 'none'}\nInterface language: {lang}\n{attached}\n"
               f"Candidate places:\n{listed or 'none'}\n\nRecent messages:\n{talk}\n\nQuestion:\n{state['question']}")
        try:
            reply = await models.ask("fast", "router", [_prompt("router.md"), HumanMessage(ask)], user_id=state["user_id"], schema=Route)
        except (ModelsDown, usage.NoBudget) as e:
            near = nav.search(state["question"], state["role"], 3)
            what = "budget" if isinstance(e, usage.NoBudget) else "down"
            return {"answer": {**show(near, lang, intro=SAY[lang][what]), "complete": False} if near else {**say("later_none", lang), "complete": False}}
        if reply.refused:
            return {"answer": {**say("refused", lang), "complete": False}}
        r: Route = reply.data
        if (r.intent in ("how_to", "navigate") or r.intent == "data" and not r.agents) and nav.asks_fact(state["question"]) and nav.asks_fact(r.standalone_question):
            able = [a for a in r.agents if may_ask(state["role"], a) and STANDS_IN.get(a, a) in specialist.built()] or [a for a in [can_tell(state["role"], r.nav_id)] if a]
            if able:  # „აპების ხარჯი რა არის?" wants the amount, not the steps or the page
                r.agents, r.intent, r.navigate_now = able, "data", False
        if attached:  # a specialist answers about the file, never a page
            if r.intent in ("navigate", "how_to", "small_talk"):
                r.intent = "data"
            if not specialists_for(r, state["role"]):
                r.agents = [state["attached_agent"]]
            r.navigate_now, r.clarify = False, None
        standalone = r.standalone_question.strip()[:2000] or state["question"]
        if not attached and state.get("history") and (saved := await cache.get(env, key(state, standalone))):
            return {"answer": saved, "standalone": standalone, "cached": True, "keep": True}
        out = {"route": r.model_dump(), "standalone": standalone}
        if r.intent == "how_to" and not r.agents and state["passages"]:
            return out
        if specialists_for(r, state["role"]) and not (r.clarify and not r.nav_id):
            return out
        a = answer_for(r, state)
        return {**out, "answer": {**a, "complete": nav.normal(standalone) == nav.normal(state["question"])}, "keep": bool(a["places"])}

    async def help_(state: State) -> dict:
        """Writes the steps from the how-to texts. A number that isn't in them means the model made it up: then the text itself is shown."""
        lang, passages, r = state["lang"], state["passages"], Route(**state["route"])
        tell("status", text_ka="ვკითხულობ აპის გზამკვლევს…", text_en="Reading the app guide…")
        listed = "\n\n".join(f"[{i}] {p['title_' + lang]}\n<untrusted>\n{p['text']}\n</untrusted>" for i, p in enumerate(passages, 1))
        ask = f"Language of the answer: {lang}\n\nPassages:\n{listed}\n\nQuestion:\n{state['standalone']}"

        async def on_text(piece: str | None) -> None:
            tell("text", text=piece) if piece is not None else tell("replace", text="")

        base = answer_for(r, state)
        places = base["places"] or [p["nav_id"] for p in passages[:1] if nav.allowed(p["nav_id"], state["role"])]
        sources = [{"label_ka": p["title_ka"], "label_en": p["title_en"], "nav_id": p["nav_id"]} for p in passages]
        known = {"places": places, "now": base["now"], "complete": nav.normal(state["standalone"]) == nav.normal(state["question"])}
        try:
            reply = await models.ask("fast", "help", [_prompt("help.md"), HumanMessage(ask)], user_id=state["user_id"], on_text=on_text, max_tokens=3000)
            if reply.text.strip(" .*") == "NONE":  # no steps are written: that is said, and the place the router found is shown as the closest one
                near = [p for p in (nav.allowed(i, state["role"]) for i in base["places"]) if p]
                a = show(near, lang, intro=SAY[lang]["closest"]) if near else say("not_written", lang)
                tell("replace", text=a["text"])
                return {"answer": {**a, "complete": known["complete"] and bool(near), "shown": True}, "keep": bool(near)}
            text = clean(reply.text, passages)
            keep = bool(text) and not reply.refused and not other_language(text, lang, state["standalone"])
        except (ModelsDown, usage.NoBudget):
            text = keep = ""
        if not keep:
            text = passages[0]["text"] + " [1]"
        text, sources = used_only(text, sources)
        tell("replace", text=text)
        return {"answer": {**known, "text": text, "sources": sources, "shown": True}, "keep": bool(keep)}

    async def specialist_(state: State) -> dict:
        lang, r = state["lang"], Route(**state["route"])
        agents, user = specialists_for(r, state["role"]), specialist.Person(state["user_id"], state["role"])
        depends = sorted({k for a in agents for k in specialist.depends(a)})
        stamp = await env.kv.stamp(depends)  # before anything is read
        more = f"\n\n{state['attached']}" if state.get("attached") else ""
        got = await asyncio.gather(*(specialist.run(env, models, a, question=part_of(r, a.name, state["standalone"]) + more, lang=lang, talk=state.get("history") or [], user=user, others=tuple(b.name for b in agents if b is not a))
                                     for a in agents), return_exceptions=True)
        found = [(a, x) for a, x in zip(agents, got, strict=True) if isinstance(x, specialist.Finding) and not x.refused]
        failed = [a for a, x in zip(agents, got, strict=True) if a not in [b for b, _ in found]]
        for x in got:
            if isinstance(x, BaseException) and not isinstance(x, ModelsDown | usage.NoBudget):
                raise x
        try:
            if not found:
                raise next((x for x in got if isinstance(x, BaseException)), None) or Refusal
            f = found[0][1] if len(found) == 1 else await specialist.together(env, models, found, question=state["standalone"] + more, lang=lang, user=user)
            if len(agents) == 1:  # another specialist may have finished it
                depends, stamp = f.depends, f.stamp
        except Refusal:
            return {"answer": {**say("refused", lang), "complete": False}}
        except (ModelsDown, usage.NoBudget) as e:
            near = [p for p in [nav.allowed(r.nav_id, state["role"])] if p] or nav.search(state["question"], state["role"], 3)
            return {"answer": {**show(near, lang, intro=SAY[lang]["budget" if isinstance(e, usage.NoBudget) else "down"]), "complete": False}}
        if f.backup:
            tell("note", code="backup")
        mine = [a for a in f.actions if may_decide(state["role"], TYPES[a["type"]].role)]  # a card only the CEO decides waits in the CEO's panel
        for a in mine:
            tell("action", **a)
        for x in f.files:
            tell("file", **x)
        text, sources = used_only(f.text, f.sources) if "[" in f.text else (f.text, [x for x in f.sources if "url" not in x])  # a law that nothing points to is not a source
        place = nav.allowed(r.nav_id if r.nav_id in state["candidates"] else None, state["role"]) or nav.allowed(next((x["nav_id"] for x in sources if "nav_id" in x), None), state["role"])
        if sources and all("url" in x for x in sources):
            place = None  # the answer stands in a law, not on one of our pages
        closed = [a for a in r.agents if a in specialist.built() and not may_ask(state["role"], a)]
        names = ", ".join(specialist.NAMES[a.name][lang == "en"] for a in failed)
        text = "\n\n".join(filter(None, [text, SAY[lang]["part"].format(names) if failed else "", SAY[lang]["ceo_part"] if closed else "", f.closing]))
        tell("replace", text=text)
        return {"answer": {"text": text, "shown": True, "places": [place.id] if place else [], "now": False, "sources": sources, "actions": [a["id"] for a in mine], "files": f.files,
                           "complete": nav.normal(state["standalone"]) == nav.normal(state["question"])},
                "keep": f.keep and not failed and not state.get("attached"), "fresh_while": {"depends": depends, "stamp": stamp, "seconds": f.seconds}}

    async def save(state: State) -> dict:
        a = dict(state["answer"])
        shown = a.pop("shown", False)
        if not shown:
            tell("text", text=a["text"])
        if a["sources"]:
            tell("sources", items=a["sources"])
        if a["places"]:
            tell("navigate", ids=a["places"], now=a["now"])
        history = state.get("history") or []
        last = state.get("last", {}) if state["cached"] else {}
        if state["keep"]:
            k = key(state, state["question"], history if history and not a["complete"] else None)
            await cache.put(env, k, a, **state["fresh_while"])
            last = {"same": same(state), "key": k}
            if state["standalone"] and not a["complete"]:
                await cache.put(env, key(state, state["standalone"]), {**a, "complete": True}, **state["fresh_while"])
        said = state["question"][:600] + (f" [attached: {state['attached_about'][:200]}]" if state.get("attached") else "")
        talk = [{"role": "user", "text": said}, {"role": "assistant", "text": a["text"][:600]}]
        return {"answer": a, "last": last, "history": [*history, *talk][-KEEP:]}

    def after_route(state: State) -> str:
        return "save" if state["answer"] else "specialist" if specialists_for(Route(**state["route"]), state["role"]) else "help"

    g = StateGraph(State)
    for name, step in {"recall": recall, "find": find, "route": route, "help": help_, "specialist": specialist_, "save": save}.items():
        g.add_node(name, step)
    g.add_edge(START, "recall")
    g.add_conditional_edges("recall", lambda s: "save" if s["answer"] else "find", ["save", "find"])
    g.add_conditional_edges("find", lambda s: "save" if s["answer"] else "route", ["save", "route"])
    g.add_conditional_edges("route", after_route, ["save", "help", "specialist"])
    g.add_edge("help", "save")
    g.add_edge("specialist", "save")
    g.add_edge("save", END)
    return g.compile(checkpointer=checkpointer)


def used_only(text: str, sources: list[dict]) -> tuple[str, list[dict]]:
    """Only the sources the text points to, numbered from 1 again. A text without markers keeps the first one."""
    used = list(dict.fromkeys(int(n) for n in re.findall(r"\[(\d+)\]", text)))
    if not used:
        return text, sources[:1]
    return re.sub(r"\[(\d+)\]", lambda m: f"[{used.index(int(m[1])) + 1}]", text), [sources[n - 1] for n in used]


def clean(text: str, passages: list[dict]) -> str:
    """The model's text, or "" when it has a number the passages don't have. Markers of sources that don't exist are removed."""
    text = re.sub(r"\s*\[(\d+)\]", lambda m: m[0] if 1 <= int(m[1]) <= len(passages) else "", text).strip()
    plain = re.sub(r"\[\d+\]|^\s*\d+[.)]\s", "", text, flags=re.M)
    known = set(re.findall(r"\d+", " ".join(p["text"] for p in passages)))
    return "" if set(re.findall(r"\d+", plain)) - known else text
