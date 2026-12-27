"""An official document saved from matsne.gov.ge (PDF, or the page itself as HTML) → a text file in knowledge/law/ that the assistant reads.

    uv run --with pypdf python -m app.tools.law_import knowledge/inbox/matsne-1043717-249.pdf --collection law --short "საგადასახადო კოდექსი" --short-en "Tax Code"

The file's name says which document it is: matsne-<document>-<version number>. The site refuses programs, so a person saves the file.
What the text file keeps: every word of the law. What it leaves out: page footers and the notes "changed by law № …" (only their newest
date is kept for every article). Raised numbers stay raised (133² is another article than 1332): losing them would cite the wrong law.
Read the summary this prints before committing the file.
"""

import argparse
import html
import logging
import re
import sys
from datetime import date
from pathlib import Path

import yaml

OUT = Path(__file__).parents[2] / "knowledge" / "law"
UP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
MONTHS = "იანვ თებერვ მარტ აპრილ მაის ივნის ივლის აგვისტ სექტემბ ოქტომბ ნოემბ დეკემბ".split()
CHANGE = re.compile(r"(?:საქართველოს|აჭარის)?\s*(?:ფინანსთა მინისტრის\s*)?(20\d\d|19\d\d)\s*წლის\s*(\d{1,2})\s*([ა-ჰ]+)\s*(?:ს\s*)?(?:საქართველოს\s*)?(?:ორგანული\s+)?(?:კანონი|ბრძანება)\s*№?\s*[\w/().–-]+\s*[-–—−]?\s*ვებგვერდი,?\s*[\d.]+\s*წ?\.?")
ARTICLE = re.compile(r"^მუხლი\s*(\d+[⁰¹²³⁴-⁹]*)\s*\.?\s*(.*)$")
PART = re.compile(r"^(კარი|თავი|წიგნი|ნაწილი)\s+([IVXLC]+[⁰¹²³⁴-⁹]*)\.?\s*(.*)$")
STARTS = re.compile(r"^(?:\d{1,3}[⁰¹²³⁴-⁹]*\.(?!\d)|[ა-ჰ][⁰¹²³⁴-⁹]*(?:\.[ა-ჰ][⁰¹²³⁴-⁹]*)*\)|შენიშვნა)")
END = re.compile(r"^(?:საქართველოს\s+პრეზიდენტი|\d+\.\s*\d\d/\d\d/20\d\d - )")  # the signature, and the page's list of versions
FOOTER = re.compile(r"https?://www\.matsne\.gov\.ge\s*\d*")


def pdf_lines(path: Path) -> list[str]:
    """Lines of the pages; an empty line where the page leaves a gap between two paragraphs."""
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    out, bold = [], 0
    for page in PdfReader(path).pages:
        lines: list[list] = []  # [height on the page, text, its font]
        around = 0.0  # the size of the letters before

        def visit(text, cm, tm, font, size, lines=lines):
            nonlocal around
            t, y, size = text.replace("\n", ""), tm[5] * cm[3] + cm[5], abs(size * (tm[3] or 1) * (cm[3] or 1))
            if not t.strip():
                if lines and t:
                    lines[-1][1] += " "
                return
            higher = y - lines[-1][0] if lines else 99
            same = abs(higher) < 5
            if -1 < higher < 9 and re.fullmatch(r"\d{1,2}", t.strip()) and (size < around - 0.9 or higher > 2):  # a small raised number
                lines[-1][1] = lines[-1][1].rstrip(" ") + t.strip().translate(UP) + " " * t.endswith(" ")
                return
            around = size
            if same:
                lines[-1][1] += t
            else:
                lines.append([y, t, id(font)])

        page.extract_text(visitor_text=visit)
        for i, (y, t, font) in enumerate(lines):
            if ARTICLE.match(t.strip()):
                bold = font
            if i and (lines[i - 1][0] - y > 20 or (lines[i - 1][2] == bold) != (font == bold)):  # a heading ends where its bold font ends
                out.append("")
            out.append(t)
    return out


def html_lines(path: Path) -> list[str]:
    t = path.read_text(encoding="utf-8")
    start = t.find('id="maindoc"')
    t = re.sub(r"<(script|style)[\s\S]*?</\1>", "", t[t.rfind("<", 0, start) :] if start > 0 else t)
    t = re.sub(r"<sup[^>]*>\s*(\d{1,2})\s*</sup>", lambda m: m[1].translate(UP), t)
    t = re.sub(r"\s*\n\s*", " ", t)
    t = re.sub(r"<(?:/p|/div|br\s*/?|/tr|/h\d|/li)>", "\n", t)
    return [x for line in html.unescape(re.sub(r"<[^>]+>", "", t)).split("\n") for x in (line, "")]


def _changed(m: re.Match) -> str:
    month = next((i for i, x in enumerate(MONTHS, 1) if m[3].startswith(x)), 0)
    return f"{m[1]}-{month:02d}-{int(m[2]):02d}" if month else ""


def paragraphs(lines: list[str]) -> list[str]:
    """Lines as they were cut on the page → whole paragraphs."""
    out: list[str] = []
    fresh = True
    for raw in lines:
        if not raw.strip():
            fresh = True
        line = re.sub(r"\s+", " ", FOOTER.sub("", raw).replace("\u00ad", "")).strip()
        if not line:
            continue
        if END.match(line):
            break
        begins = fresh or bool(ARTICLE.match(line) or PART.match(line) or STARTS.match(line) or re.match(r"^საქართველოს (?:20|19)\d\d წლის .*(?:კანონი|ბრძანება)", line))
        if begins:
            out.append(line)
        else:
            out[-1] += " " + line
        fresh = False
    return out


def structure(lines: list[str]) -> tuple[list[str], dict]:
    """→ (the file's lines, what was found)"""
    body: list[str] = []
    articles: list[str] = []
    latest, dates = "", {}
    for p in paragraphs(lines):
        for m in CHANGE.finditer(p):
            d = _changed(m)
            latest = max(latest, d)
            if articles:
                dates[articles[-1]] = max(dates.get(articles[-1], ""), d)
        p = re.sub(r"\s+", " ", CHANGE.sub(" ", p)).strip(" ;") if CHANGE.search(p) else p
        if not p:
            continue
        if m := PART.match(p):
            body.append(f"{'#' if m[1] in ('კარი', 'წიგნი') else '##'} {m[1]} {m[2]}. {m[3].lstrip('. ')}".rstrip(". "))
        elif m := ARTICLE.match(p):
            if m[1] in articles:  # a line of the text that only begins with "მუხლი 5"
                body.append(p)
                continue
            articles.append(m[1])
            body.append(f"### მუხლი {m[1]}. {m[2]}".rstrip(". "))
        else:
            body.append(p)
    return body, {"articles": articles, "latest": latest, "dates": dates}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser()
    a.add_argument("file", type=Path)
    a.add_argument("--collection", required=True, choices=["law", "accounting"])
    a.add_argument("--short", required=True)
    a.add_argument("--short-en", required=True)
    a.add_argument("--id")
    a.add_argument("--version")
    a.add_argument("--date", help="the version's date, when it can't be read from the changes")
    a = a.parse_args()
    m = re.search(r"(\d{4,})-(\d+)", a.file.stem)
    doc, version = a.id or m[1], a.version or m[2]
    body, found = structure(pdf_lines(a.file) if a.file.suffix == ".pdf" else html_lines(a.file))
    head = {"id": int(doc), "version": int(version), "valid_from": a.date or found["latest"], "checked": date.today().isoformat(), "collection": a.collection, "title_ka": a.short, "title_en": a.short_en,
            "url": f"https://matsne.gov.ge/ka/document/view/{doc}?publication={version}", "changed": found["dates"]}
    OUT.mkdir(exist_ok=True)
    target = OUT / f"{doc}-{version}.md"
    target.write_text("---\n" + yaml.safe_dump(head, allow_unicode=True, sort_keys=False, width=200) + "---\n" + "\n".join(body) + "\n", encoding="utf-8", newline="\n")
    print(f"{target.name}: {len(found['articles'])} articles, version of {head['valid_from']}, {target.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
