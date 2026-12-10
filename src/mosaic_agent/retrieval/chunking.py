"""Heading-aware chunking.

Policy documents are short and well structured, so chunks follow markdown
sections first and only fall back to a sliding token window for long sections.
Each chunk carries its heading path, which is prepended to the text that gets
embedded (it noticeably helps retrieval for questions that name a section) and
is used to build human-readable citations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..config import DATA_DIR

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    section: str
    text: str

    @property
    def embed_text(self) -> str:
        return f"{self.title} > {self.section}\n{self.text}"

    @property
    def citation(self) -> str:
        return f"{self.doc_id}#{_slug(self.section)}"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _table_row(line: str, header: list[str] | None) -> str | None:
    """Flatten a markdown table row into a sentence so it chunks and cites cleanly."""
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if header is None or all(set(c) <= set("-: ") for c in cells):
        return None if header is None else ""
    pairs = [f"{h}: {c}" for h, c in zip(header, cells, strict=False) if c]
    return "; ".join(pairs).rstrip(".") + "."


def _windows(words: list[str], size: int, overlap: int) -> list[list[str]]:
    if len(words) <= size:
        return [words]
    step = max(1, size - overlap)
    return [words[i : i + size] for i in range(0, max(1, len(words) - overlap), step)]


def chunk_markdown(doc_id: str, markdown: str, max_words: int = 180, overlap: int = 30) -> list[Chunk]:
    title = doc_id
    sections: list[tuple[str, list[str]]] = []
    current = "Overview"
    buf: list[str] = []
    header: list[str] | None = None
    for line in markdown.splitlines():
        m = _HEADING.match(line)
        if m:
            if len(m.group(1)) == 1:
                title = m.group(2).strip()
                continue
            if buf:
                sections.append((current, buf))
            current, buf = m.group(2).strip(), []
        elif line.strip().startswith("|"):
            row = _table_row(line, header)
            if row is None and header is None:
                header = [c.strip() for c in line.strip().strip("|").split("|")]
            elif row:
                buf.append(row)
        elif line.strip():
            header = None
            buf.append(line.strip())
    if buf:
        sections.append((current, buf))

    chunks: list[Chunk] = []
    for section, lines in sections:
        words = " ".join(lines).split()
        for i, win in enumerate(_windows(words, max_words, overlap)):
            chunks.append(
                Chunk(
                    chunk_id=f"{doc_id}:{_slug(section)}:{i}",
                    doc_id=doc_id,
                    title=title,
                    section=section,
                    text=" ".join(win),
                )
            )
    return chunks


def load_corpus(directory: Path | None = None) -> list[Chunk]:
    directory = directory or DATA_DIR / "docs"
    chunks: list[Chunk] = []
    for path in sorted(directory.glob("*.md")):
        chunks.extend(chunk_markdown(path.stem, path.read_text(encoding="utf-8")))
    return chunks
