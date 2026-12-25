"""Splitting texts into pieces small enough to find and to give to a model.

Ordinary texts: by headings, 400 to 700 tokens, with about 80 tokens repeated between neighbours. (Laws, by article, come in phase 2.)
"""

import re
from dataclasses import dataclass, field

TARGET, MOST, OVERLAP = 400, 700, 80


@dataclass
class Chunk:
    content: str
    heading_path: str = ""
    article: str | None = None
    metadata: dict = field(default_factory=dict)  # cut: the text goes on in the next / previous chunk


def tokens(text: str) -> int:
    """About how many tokens. Georgian letters take more room than Latin ones."""
    georgian = len(re.findall(r"[\u10a0-\u10ff]", text))
    return max(1, round(georgian / 2 + (len(text) - georgian) / 4))


def _sections(text: str) -> list[tuple[str, str]]:
    path: list[str] = []
    out: list[tuple[str, list[str]]] = [("", [])]
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.+)$", line)
        if m:
            path = [*path[: len(m[1]) - 1], m[2].strip()]
            out.append((" › ".join(path), []))
        else:
            out[-1][1].append(line)
    return [(h, "\n".join(lines).strip()) for h, lines in out if "\n".join(lines).strip()]


def _pieces(text: str) -> list[str]:
    """Paragraphs and lines; a single one that is too long is cut at the ends of its sentences, then between words."""
    out = []
    for line in filter(None, (x.strip() for x in text.split("\n"))):
        if tokens(line) <= MOST:
            out.append(line)
            continue
        part = ""
        for bit in re.split(r"(?<=[.!?;])\s+", line):
            for w in [bit] if tokens(bit) <= TARGET else bit.split(" "):
                if part and tokens(part + " " + w) > TARGET:
                    out.append(part)
                    part = ""
                part = f"{part} {w}".strip()
        if part:
            out.append(part)
    return out


def split_text(text: str) -> list[Chunk]:
    chunks = []
    for heading, body in _sections(text):
        if tokens(body) <= MOST:
            chunks.append(Chunk(body, heading))
            continue
        parts: list[list[str]] = [[]]
        for piece in _pieces(body):
            cur = parts[-1]
            if cur and tokens("\n".join([*cur, piece])) > MOST or tokens("\n".join(cur)) >= TARGET:
                tail: list[str] = []
                for x in reversed(cur):  # the last lines again, so nothing is lost at the cut
                    if tokens("\n".join([x, *tail])) > OVERLAP:
                        break
                    tail.insert(0, x)
                parts.append(tail)
            parts[-1].append(piece)
        for i, p in enumerate(parts):
            chunks.append(Chunk("\n".join(p), heading, metadata={"cut_before": i > 0, "cut_after": i < len(parts) - 1}))
    return chunks
