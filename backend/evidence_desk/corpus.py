"""Load captured vendor pages (Markdown + front matter) into sentence-level chunks."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
# On serverless hosts (Vercel) only /tmp is writable; logs and caches go there.
WRITABLE_DIR = Path("/tmp/vendor-evidence-desk") if os.environ.get("VERCEL") else PACKAGE_ROOT
CORPUS_DIR = Path(os.environ.get("EVIDENCE_CORPUS_DIR", PACKAGE_ROOT / "corpus"))


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    vendor: str
    doc_type: str
    source_url: str
    captured: str
    text: str
    tokens: list[str] = field(default_factory=list, repr=False)


@dataclass
class Page:
    doc_id: str
    vendor: str
    doc_type: str
    title: str
    source_url: str
    captured: str
    sentences: list[str]


def normalize(token: str) -> str:
    """Very light stemming so 'plans'/'plan' and 'credits'/'credit' match."""
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    return [normalize(t) for t in re.findall(r"[a-z0-9]+", text.lower())]


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {}
    body = raw
    if raw.startswith("---"):
        _, fm, body = raw.split("---", 2)
        for line in fm.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return meta, body.strip()


def get_corpus_dir() -> Path:
    """Read at call time so tests (and EVIDENCE_CORPUS_DIR) can point elsewhere."""
    return CORPUS_DIR


def load_pages(corpus_dir: Path | None = None) -> list[Page]:
    pages: list[Page] = []
    for path in sorted((corpus_dir or get_corpus_dir()).glob("*.md")):
        meta, body = _parse_frontmatter(path.read_text(encoding="utf-8"))
        lines = [l.strip() for l in body.splitlines() if l.strip()]
        heading = next((l.lstrip("# ").strip() for l in lines if l.startswith("#")), path.stem)
        pages.append(Page(
            doc_id=path.stem,
            vendor=meta.get("vendor", path.stem),
            doc_type=meta.get("doc_type", "doc"),
            title=heading,
            source_url=meta.get("source_url", ""),
            captured=meta.get("captured", ""),
            sentences=[l for l in lines if not l.startswith("#")],
        ))
    return pages


def load_chunks(corpus_dir: Path | None = None) -> list[Chunk]:
    """One chunk per sentence-level line, keeping vendor metadata on each chunk."""
    chunks: list[Chunk] = []
    for page in load_pages(corpus_dir):
        for i, line in enumerate(page.sentences):
            chunks.append(Chunk(
                chunk_id=f"{page.doc_id}#{i}",
                doc_id=page.doc_id,
                vendor=page.vendor,
                doc_type=page.doc_type,
                source_url=page.source_url,
                captured=page.captured,
                text=line,
                tokens=tokenize(f"{page.vendor} {page.doc_type} {line}"),
            ))
    return chunks
