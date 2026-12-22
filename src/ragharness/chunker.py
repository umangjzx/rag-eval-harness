"""Markdown to chunks. Each chunk remembers its document and heading path so retrieval can use both."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

MAX_CHARS = 900
MIN_CHARS = 15  # short sections often hold a single fact ("19 tests"); dropping them lost answers

_FENCE = re.compile(r"^```")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_TAG = re.compile(r"</?[A-Za-z][^>]*>")


@dataclass(frozen=True)
class Chunk:
    id: str
    doc: str
    heading: str
    text: str

    @property
    def context(self) -> str:
        """What gets indexed: the document name and heading as well as the body."""
        return f"{self.doc.removesuffix('.md').replace('-', ' ').replace('_', ' ')} {self.heading} {self.text}"


def _clean_line(line: str) -> str:
    line = _IMAGE.sub("", line)
    line = _LINK.sub(r"\1", line)
    return _TAG.sub("", line).rstrip()


def _blocks(markdown: str):
    """Yield (heading_path, paragraph) pairs, skipping mermaid diagrams and image-only lines."""
    path: list[str] = []
    para: list[str] = []
    in_fence = skip_fence = False

    def flush():
        nonlocal para
        text = "\n".join(para).strip()
        para = []
        return text

    for raw in markdown.splitlines():
        if _FENCE.match(raw.strip()):
            if not in_fence:
                in_fence, skip_fence = True, raw.strip().lower().startswith("```mermaid")
            else:
                in_fence = skip_fence = False
            if not skip_fence:
                para.append(raw.rstrip())
            continue
        if in_fence:
            if not skip_fence:
                para.append(raw.rstrip())
            continue
        m = _HEADING.match(raw)
        if m:
            text = flush()
            if text:
                yield " > ".join(path), text
            level = len(m.group(1))
            path = path[: level - 1] + [_clean_line(m.group(2))]
            continue
        line = _clean_line(raw)
        if not line.strip():
            text = flush()
            if text:
                yield " > ".join(path), text
        else:
            para.append(line)
    text = flush()
    if text:
        yield " > ".join(path), text


def _split_long(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    parts, cur = [], ""
    for line in text.split("\n"):
        while len(line) > MAX_CHARS:  # a single huge line: cut at a space
            cut = line.rfind(" ", 0, MAX_CHARS) or MAX_CHARS
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:cut])
            line = line[cut:].lstrip()
        if len(cur) + len(line) + 1 > MAX_CHARS and cur:
            parts.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts


def chunk_markdown(doc: str, markdown: str) -> list[Chunk]:
    """Pack consecutive paragraphs of one section up to MAX_CHARS. Sections never merge."""
    chunks: list[Chunk] = []
    cur_heading, cur = None, ""

    def emit(heading: str, text: str):
        text = text.strip()
        if len(text) >= MIN_CHARS:
            chunks.append(Chunk(f"{doc}#{len(chunks)}", doc, heading, text))

    for heading, para in _blocks(markdown):
        for piece in _split_long(para):
            if heading != cur_heading or len(cur) + len(piece) + 2 > MAX_CHARS:
                if cur_heading is not None:
                    emit(cur_heading, cur)
                cur_heading, cur = heading, piece
            else:
                cur = f"{cur}\n\n{piece}"
    if cur_heading is not None:
        emit(cur_heading, cur)
    return chunks


def load_corpus(directory: str | Path) -> list[Chunk]:
    out: list[Chunk] = []
    for p in sorted(Path(directory).glob("*.md")):
        out.extend(chunk_markdown(p.name, p.read_text(encoding="utf-8")))
    return out
