"""Puts a contract into the app's own database, for the assistant's Lawyer. A person starts it; nothing goes to the repository.

  uv run --with pypdf python -m app.tools.contract_import "C:/…/rent.docx" --title "იჯარის ხელშეკრულება"
  uv run python -m app.tools.contract_import --list
  uv run python -m app.tools.contract_import --remove --title "იჯარის ხელშეკრულება"

.docx, .txt, and .pdf with real text in it (pypdf is needed only for .pdf). It prints the title and how many clauses were found, never the text.
"""

import argparse
import asyncio
import re
import sys
import zipfile
from html import unescape
from pathlib import Path

from app.services import contracts


def text_of(path: Path) -> str:
    kind = path.suffix.lower()
    if kind == ".docx":
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        xml = re.sub(r"<w:tab\b[^>]*/>", " ", re.sub(r"</w:p>|<w:br\b[^>]*/>", "\n", xml))
        return unescape(re.sub(r"<[^>]+>", "", xml))
    if kind == ".pdf":
        from pypdf import PdfReader

        return "\n".join(p.extract_text() or "" for p in PdfReader(path).pages)
    if kind == ".txt":
        return path.read_text(encoding="utf-8-sig")
    raise ValueError("only .docx, .pdf or .txt")


async def main(a) -> None:
    from app.core.config import get_settings
    from app.core.env import make_env

    env = make_env(get_settings())
    try:
        if a.remove:
            print("removed" if await contracts.remove_contract(env, a.title) else "there is no such contract")
        elif a.file:
            c = await contracts.save_contract(env, a.title, text_of(Path(a.file)))
            print(f"saved: {c['title']}, {len(c['clauses'])} clauses")
        for c in (await contracts.load_contracts(env)).values():
            print(f"- {c['title']}: {len(c['clauses'])} clauses")
    finally:
        await env.http.aclose()
        await env.db.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("file", nargs="?")
    p.add_argument("--title", default="")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--list", action="store_true")
    asyncio.run(main(p.parse_args()))
