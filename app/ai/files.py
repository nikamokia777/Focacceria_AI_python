"""Files the assistant makes for a person: a table or a text, as Excel, Word or PDF.

What is kept is the content, not the file: the file is written when somebody downloads it, so one content gives every format.
Only the person who asked can download it. It goes together with its chat (runtime.py: deleted by the person, or after 90 days).
"""

import io
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete, select, update

from app.ai.db import File, new_id, now
from app.core.env import Env

EXT = {"excel": "xlsx", "word": "docx", "pdf": "pdf"}
TYPE = {"excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "word": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "pdf": "application/pdf"}
MOST_ROWS = 5000
PAGE_ROWS, PAGE_COLUMNS = 1000, 10  # more than this is no use on paper: only Excel
FONTS = Path(__file__).parent / "fonts"
BROWN, PAPER = "55301F", "F4EADB"


@dataclass
class Ready:
    name: str
    type: str
    data: bytes


# ── keeping ──────────────────────────────────────────────────────────────────
def formats(content: dict) -> list[str]:
    if "text" in content:
        return ["word", "pdf"]
    return ["excel", "word", "pdf"] if len(content["rows"]) <= PAGE_ROWS and len(content["columns"]) <= PAGE_COLUMNS else ["excel"]


async def save(env: Env, user, kind: str, content: dict) -> dict:
    """→ what the panel shows. It belongs to no chat until the answer is kept (chat.py)."""
    can = formats(content)
    f = File(id=new_id(), user_id=user.id, content=content, created_at=now())
    async with env.db.sessions() as s, s.begin():
        s.add(f)
    return {"id": f.id, "title": content["title"], "kind": kind if kind in can else can[0], "formats": can, "rows": len(content["rows"]) if "rows" in content else None}


async def keep(s, ids: list[str], user_id: int, thread_id: str) -> None:
    await s.execute(update(File).where(File.id.in_(ids), File.user_id == user_id).values(thread_id=thread_id))


async def forget(s, thread_ids: list[str]) -> None:
    await s.execute(delete(File).where(File.thread_id.in_(thread_ids)))


async def tidy(env: Env) -> None:
    """Files of answers that were never finished."""
    async with env.db.sessions() as s, s.begin():
        await s.execute(delete(File).where(File.thread_id.is_(None), File.created_at < now() - timedelta(days=1)))


async def content_of(env: Env, user, fid: str) -> dict | None:
    async with env.db.sessions() as s:
        return (await s.execute(select(File.content).where(File.id == fid, File.user_id == user.id))).scalar_one_or_none()


# ── writing ──────────────────────────────────────────────────────────────────
def make(content: dict, kind: str) -> Ready:
    content = _even(content)
    if kind not in formats(content):
        raise ValueError(kind)
    write = {"excel": _excel, "word": _word, "pdf": _pdf}[kind]
    return Ready(f"{_file_name(content['title'])}.{EXT[kind]}", TYPE[kind], write(content))


def _file_name(title: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s\x00-\x1f]+', " ", title).strip(" .")[:100] or "file"


def _clean(v) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(v))


def _day(v) -> date | None:
    if isinstance(v, str) and re.fullmatch(r"20\d\d-\d\d-\d\d", v):
        try:
            return date.fromisoformat(v)
        except ValueError:
            return None
    return None


def _shown(v) -> str:
    """A value on paper: 1 234.50, 25.12.2026"""
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:,.2f}".replace(",", " ")
    if isinstance(v, int):
        return f"{v:,}".replace(",", " ")
    d = _day(v)
    return d.strftime("%d.%m.%Y") if d else _clean(v)


def _numeric(content: dict) -> list[bool]:
    """Columns of numbers stand at the right."""
    return [any(isinstance(r[i], int | float) for r in content["rows"]) and not any(isinstance(r[i], str) for r in content["rows"]) for i in range(len(content["columns"]))]


def _even(content: dict) -> dict:
    """A column with one 7 291.55 shows 2 300.00 too."""
    if "text" in content:
        return content
    names = content["columns"]
    parts = {i for i in range(len(names)) if any(isinstance(r[i], float) for r in content["rows"])}
    return {**content, "rows": [[float(v) if i in parts and isinstance(v, int) else v for i, v in enumerate(r)] for r in content["rows"]],
            "totals": {c: float(v) if names.index(c) in parts else v for c, v in (content.get("totals") or {}).items()}}


def _last(content: dict) -> list | None:
    """The line with the totals. The word goes into the first column, unless that one has a total itself."""
    totals = content.get("totals") or {}
    if not totals:
        return None
    row = [totals.get(c) for c in content["columns"]]
    if row[0] is None:
        row[0] = content["total_word"]
    return row


def _excel(content: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\\/*?:\[\]]", " ", content["title"])[:31].strip(" '") or "1"
    last, right = _last(content), _numeric(content)
    for y, row in enumerate([content["columns"], *content["rows"], *([last] if last else [])], 1):
        for x, v in enumerate(row, 1):
            if v is None:
                continue
            c = ws.cell(y, x)
            if d := _day(v):
                c.value, c.number_format = datetime(d.year, d.month, d.day), "dd.mm.yyyy"
            elif isinstance(v, int | float):
                c.value, c.number_format = v, "#,##0.00" if isinstance(v, float) else "#,##0"
            else:
                c.value = _clean(v)
                c.data_type = "s"  # a name that begins with „=" is a text, never a formula
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color=PAPER), PatternFill("solid", fgColor=BROWN)
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="right" if right[c.column - 1] else "left")
    if last:
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
    for i, name in enumerate(content["columns"]):
        longest = max([len(name) * 0.7, *(len(_shown(r[i])) for r in content["rows"][:500])])
        ws.column_dimensions[get_column_letter(i + 1)].width = min(60, max(11, longest + 3))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(content['columns']))}{len(content['rows']) + 1}"
    notes = wb.create_sheet(content["notes_word"])
    notes.column_dimensions["A"].width = 110
    for line in [content["title"], *content["notes"]]:
        notes.append([None])
        c = notes.cell(notes.max_row, 1)
        c.value, c.data_type, c.alignment = _clean(line), "s", Alignment(wrap_text=True)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _bold(line: str) -> list[tuple[str, bool]]:
    return [(p.strip("*") if p.startswith("**") else p, p.startswith("**")) for p in re.split(r"(\*\*[^*\n]+\*\*)", _clean(line)) if p]


LIST = re.compile(r"^\s*(?:([-*•])|(\d+)[.)])\s+(.*)$")


def _word(content: dict) -> bytes:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    d = Document()
    page = d.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(2)
    for name in ("Normal", "Heading 1"):  # Georgian letters on every Windows; where the font is missing, the reader takes its own
        f = d.styles[name].font
        f.name = "Sylfaen"
        fonts = d.styles[name].element.get_or_add_rPr().get_or_add_rFonts()
        for a in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{a}"), None)
        for a in ("ascii", "hAnsi", "eastAsia", "cs"):
            fonts.set(qn(f"w:{a}"), "Sylfaen")
    d.styles["Normal"].font.size = Pt(11)
    d.styles["Heading 1"].font.size, d.styles["Heading 1"].font.color.rgb = Pt(16), RGBColor.from_string(BROWN)
    d.add_heading(_clean(content["title"]), 1)
    if "text" in content:
        for line in content["text"].split("\n"):
            if not line.strip():
                continue
            m = LIST.match(line)
            p = d.add_paragraph(style="List Bullet" if m and m[1] else None)  # numbers stay as they are written: Word would go on counting from the list before
            for part, strong in _bold(m[3] if m and m[1] else line.strip()):
                p.add_run(part).bold = strong
    else:
        if len(content["columns"]) > 6:
            page.orientation, page.page_width, page.page_height = WD_ORIENT.LANDSCAPE, page.page_height, page.page_width
        last, right = _last(content), _numeric(content)
        rows = [content["columns"], *content["rows"], *([last] if last else [])]
        t = d.add_table(rows=len(rows), cols=len(content["columns"]), style="Table Grid")
        cells = t._cells  # read once: asking the table for each cell takes minutes with a thousand rows
        for y, row in enumerate(rows):
            for x, v in enumerate(row):
                p = cells[y * len(row) + x].paragraphs[0]
                p.paragraph_format.space_after = Pt(2)
                r = p.add_run(_clean(v) if y == 0 else _shown(v))
                r.font.size, r.bold = Pt(10), y == 0 or bool(last) and y == len(rows) - 1
                if right[x]:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        again = OxmlElement("w:tblHeader")  # the names of the columns on every page
        t.rows[0]._tr.get_or_add_trPr().append(again)
        d.add_paragraph()
        for line in content["notes"]:
            r = d.add_paragraph().add_run(_clean(line))
            r.font.size = Pt(9)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


@lru_cache
def _letters() -> frozenset[int]:
    from fontTools.ttLib import TTFont

    with TTFont(FONTS / "DejaVuSans.ttf") as f:
        return frozenset(f.getBestCmap())


def _printable(s: str) -> str:
    """The font of the PDF has Georgian letters, but no lari sign and no emoji."""
    s = re.sub(r"\s*₾", " ლარი", s) if re.search(r"\d\s*₾", s) else s.replace("₾", "ლარი")
    return "".join(c for c in s if ord(c) in _letters() or c == "\n")


def _pdf(content: dict) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import TableBordersLayout
    from fpdf.fonts import FontFace

    class Page(FPDF):
        def footer(self):
            self.set_y(-14)
            self.set_font("d", size=8)
            self.cell(0, 8, f"{self.page_no()} / {{nb}}", align="R")

    wide = len(content.get("columns") or []) > 6
    p = Page(orientation="L" if wide else "P", format="A4")
    p.set_margin(18)
    p.set_auto_page_break(True, 18)
    p.add_font("d", "", FONTS / "DejaVuSans.ttf")
    p.add_font("d", "B", FONTS / "DejaVuSans-Bold.ttf")
    p.set_title(_printable(content["title"]))
    p.add_page()
    p.set_font("d", "B", 14)
    p.multi_cell(0, 8, _printable(_clean(content["title"])), align="L", new_x="LMARGIN", new_y="NEXT")
    p.ln(3)
    if "text" in content:
        for line in content["text"].split("\n"):
            if not line.strip():
                p.ln(2.5)
                continue
            m = LIST.match(line)
            p.set_left_margin(24 if m else 18)
            p.set_x(24 if m else 18)
            for part, strong in _bold(f"• {m[3]}" if m and m[1] else line.strip()):
                p.set_font("d", "B" if strong else "", 10.5)
                p.write(6, _printable(part))
            p.set_left_margin(18)
            p.ln(7)
    else:
        last, right = _last(content), _numeric(content)
        size = 9 if len(content["columns"]) <= 6 else 8
        p.set_font("d", size=size)
        rows = [[_shown(v) for v in r] for r in content["rows"]]
        share = [min(40, max(8, len(c) * 0.7, *(len(r[i]) for r in rows[:300]))) for i, c in enumerate(content["columns"])]
        with p.table(col_widths=tuple(share), text_align=tuple("RIGHT" if r else "LEFT" for r in right), line_height=size * 0.6, padding=1.2, borders_layout=TableBordersLayout.HORIZONTAL_LINES,
                     headings_style=FontFace(emphasis="BOLD", color=(0xF4, 0xEA, 0xDB), fill_color=(0x55, 0x30, 0x1F))) as t:
            t.row([_printable(_clean(c)) for c in content["columns"]])
            for r in rows:
                t.row([_printable(v) for v in r])
            if last:
                t.row([_printable(_shown(v)) for v in last], style=FontFace(emphasis="BOLD"))
        p.ln(5)
        p.set_font("d", size=8)
        for line in content["notes"]:
            p.multi_cell(0, 5, _printable(_clean(line)), align="L", new_x="LMARGIN", new_y="NEXT")
    return bytes(p.output())
