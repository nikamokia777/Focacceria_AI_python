"""The restaurant's contracts, for the assistant's Lawyer. They live only in this app's own database: never in the code or its repository, which other people may read.

A contract is put in by hand (app/tools/contract_import.py). It is kept by its clauses, so that a question sends a model the clauses it is about.
"""

import hashlib
import re
import time

from app.core.env import Env

KEY = "ai:contracts"
CLAUSE = re.compile(r"^\s*(?:(?:მუხლი|თავი|article|clause|section)\s*(?:№\s*)?(\d{1,3}(?:\.\d{1,3})*)\.?|(\d{1,3}(?:\.\d{1,3})+)\.?|(\d{1,3})[.)])(?=\s|$)[\s.:–-]*", re.I)


def clauses(text: str) -> list[dict]:
    """[{n: "5.2", text}]. What stands before the first number has n = ""."""
    out: list[dict] = []
    for line in text.replace("\r", "").split("\n"):
        line = re.sub(r"[ \t\u00a0]+", " ", line).strip()
        if not line:
            continue
        m = CLAUSE.match(line)
        if m or not out:
            out.append({"n": next((g for g in m.groups() if g), "") if m else "", "text": ""})
            line = line[m.end():] if m else line
        out[-1]["text"] = f"{out[-1]['text']}\n{line}".strip()
    return out


def _id(title: str) -> str:
    return hashlib.sha256(title.strip().encode()).hexdigest()[:12]


async def load_contracts(env: Env) -> dict[str, dict]:
    v = await env.kv.get(KEY, "json")
    return v if isinstance(v, dict) else {}


async def save_contract(env: Env, title: str, text: str) -> dict:
    """The same title again = a newer text of the same contract."""
    parts, title = clauses(text), title.strip()
    if not title or sum(len(p["text"]) for p in parts) < 100:
        raise ValueError("no title, or no readable text (a scanned picture has none)")
    one = {"title": title, "added": int(time.time() * 1000), "clauses": parts}
    await env.kv.update(KEY, lambda v: {**(v if isinstance(v, dict) else {}), _id(title): one})
    return one


async def remove_contract(env: Env, title: str) -> bool:
    gone = _id(title)
    there = gone in await load_contracts(env)
    await env.kv.update(KEY, lambda v: {k: x for k, x in (v if isinstance(v, dict) else {}).items() if k != gone})
    return there
