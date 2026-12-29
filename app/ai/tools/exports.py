"""Files for download. The numbers of a table come from a query over the site's data (analysis.py) and go straight into the file: the model never
sees all the rows and can't change one. A text (a letter, a post, a contract clause) is the model's own; its numbers are checked like a reply's (specialist.py)."""

import re
from typing import Literal

from pydantic import Field

from app.ai import files
from app.ai.tools import Args, NotFound, Result, Tool, gel, local_time, safe
from app.ai.tools.analysis import MOST_ROWS, SqlArgs, _keys, work_out
from app.core.env import Env

T = {"ka": {"total": "სულ", "notes": "განმარტება", "period": "პერიოდი: {} – {}", "at": "მონაცემები: {}", "cut": "ფაილში პირველი {} სტრიქონია, სრული სია უფრო გრძელია.", "rows": "სტრიქონი ფაილში"},
     "en": {"total": "Total", "notes": "Notes", "period": "Period: {} – {}", "at": "Data of {}", "cut": "The file has the first {} rows, the whole list is longer.", "rows": "Rows in the file"}}


class FileArgs(SqlArgs):
    title: str = Field(min_length=3, max_length=120, description="the heading and the file's name, in the language of the reply, with the period: „მომწოდებლების ვალები, 25.12.2026“")
    kind: Literal["excel", "word", "pdf"] = Field(description="as asked; excel when no format was named")
    totals: list[str] = Field([], max_length=10, description="names of the result's columns to add up in the last line: sums of money or quantity, never percents, prices or averages")


class TextArgs(Args):
    title: str = Field(min_length=3, max_length=120, description="the heading and the file's name")
    kind: Literal["word", "pdf"]
    text: str = Field(min_length=20, max_length=20_000, description="the whole text: paragraphs, '- ' lists, '1. ' steps and **bold** only")


def _lang(s: str) -> str:
    return "ka" if re.search("[ა-ჰ]", s) else "en"


def _date(day: str) -> str:
    return ".".join(reversed(day.split("-")))


async def make_file(env: Env, a: FileArgs, user) -> Result:
    x = await work_out(env, a, user, MOST_ROWS)
    if not x.rows:
        raise NotFound("no row fits the conditions, so no file was made. " + " ".join(x.warnings))
    if unknown := [c for c in a.totals if c not in x.names]:
        raise NotFound(f"totals: there is no column {', '.join(unknown)}. The columns: {', '.join(x.names)}")
    t = T[_lang(a.title)]
    rows = [safe(r, fine=x.numbers) for r in x.rows]
    totals = {}
    for c in a.totals:
        i = x.names.index(c)
        if any(isinstance(r[i], str) for r in rows):
            raise NotFound(f"totals: the column {c} holds texts")
        values = [r[i] for r in rows if r[i] is not None]
        totals[c] = sum(values) if all(isinstance(v, int) for v in values) else gel(sum(values))
    cut = x.total > len(rows)
    notes = [a.what, *([t["period"].format(*map(_date, x.period))] if x.period else []), t["at"].format(re.sub(r"(\d{4})-(\d\d)-(\d\d)", r"\3.\2.\1", local_time(env))), *([t["cut"].format(len(rows))] if cut else [])]
    f = await files.save(env, user, a.kind, {"title": a.title, "columns": x.names, "rows": rows, "totals": totals, "total_word": t["total"], "notes_word": t["notes"], "notes": notes})
    warnings = list(x.warnings)
    if cut:
        warnings.append(f"The file holds only the first {len(rows)} rows. Say so.")
    if f["kind"] != a.kind:
        warnings.append("This list is too big for Word or PDF, so it is an Excel file. Say so.")
    data = {"file_is_ready": a.title, "rows_in_file": len(rows), "totals": totals, "first_rows": [dict(zip(x.names, r, strict=True)) for r in rows[:5]],
            "note": "The person sees the download button under your reply. Say in one or two sentences what the file holds, with the totals if there are any. Do not list its rows."}
    facts = [(c, c, f"{v:,.2f}".replace(",", " ").removesuffix(".00")) for c, v in totals.items()] or [(T["ka"]["rows"], T["en"]["rows"], str(len(rows)))]
    return Result(data, x.period, warnings=warnings, facts=facts, nav_id=x.tables[0].nav_id, numbers=x.numbers, file=f)


async def write_document(env: Env, a: TextArgs, user) -> Result:
    text = re.sub(r"[ \t]*\[\d{1,2}\]", "", a.text)  # markers of sources mean nothing outside the chat
    f = await files.save(env, user, a.kind, {"title": a.title, "text": text})
    return Result({"file_is_ready": a.title, "note": "The person sees the download button under your reply. Say in one sentence what the file holds; do not repeat its text."}, file=f)


ABOUT = ("Makes a file for download (Excel, Word or PDF) from the restaurant's data: a list, a table, a report. Only when the person asks for a file, for Excel, Word or PDF, or to download or export something. "
         "You write one SQLite SELECT over the tables of {0}, by the rules of {0}, but the file may have up to 5000 rows: give every row the person asked for, sorted, and no LIMIT unless a number was asked. "
         "Do not call {0} first for the same rows. No total row in the query: name the columns in totals.")
SAY = ("ვამზადებ ფაილს…", "Preparing the file…")
TOOLS = [
    Tool("make_file", ABOUT.format("analyze"), FileArgs, make_file, "main", SAY, "ceo", _keys("ceo")),
    Tool("make_file_goods", ABOUT.format("analyze_goods"), FileArgs, make_file, "main", SAY, "manager", _keys("manager")),
    Tool("write_document", "Makes a Word or PDF file for download from a text you write: a letter, a claim, a review reply, a post, a summary of rules or of your answer. Only when the person asks for a file, Word or PDF. "
         "First look up the facts; every number in the text must stand in the question or in a result. For lists of data use the other file tool.", TextArgs, write_document, "main", SAY, "manager"),
]
