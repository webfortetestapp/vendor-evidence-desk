"""Load captured vendor pages (Markdown + front matter) into sentence-level chunks."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
# On serverless hosts (Vercel) only /tmp is writable; logs, caches and captures go there.
ON_SERVERLESS = bool(os.environ.get("VERCEL"))
WRITABLE_DIR = Path(os.environ.get("EVIDENCE_WRITABLE_DIR") or ("/tmp/vendor-evidence-desk" if ON_SERVERLESS else PACKAGE_ROOT))

# Each team has its own folder of captured pages: corpus/<team>/*.md, with its own
# sources.json, changes.jsonl and _history/. The default team is what the CLI and evals use.
CORPUS_ROOT = Path(os.environ.get("EVIDENCE_CORPUS_ROOT", PACKAGE_ROOT / "corpus"))
DEFAULT_TEAM = os.environ.get("EVIDENCE_DEFAULT_TEAM", "ops")
# Optional override for the default team's folder (tests point this at a temp dir).
CORPUS_DIR: Path | None = Path(os.environ["EVIDENCE_CORPUS_DIR"]) if os.environ.get("EVIDENCE_CORPUS_DIR") else None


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


def get_corpus_root() -> Path:
    """Folder holding every team's pages. On serverless hosts the bundled pages are copied to
    /tmp on first use so captures can be written (they last as long as the instance)."""
    if not ON_SERVERLESS:
        return CORPUS_ROOT
    live = WRITABLE_DIR / "corpus"
    if not live.exists():
        tmp = WRITABLE_DIR / f"corpus-{os.getpid()}.tmp"
        shutil.copytree(CORPUS_ROOT, tmp, dirs_exist_ok=True)
        try:
            tmp.rename(live)
        except OSError:  # another worker won the race
            shutil.rmtree(tmp, ignore_errors=True)
    return live


def get_corpus_dir(team: str | None = None) -> Path:
    """A team's page folder. Read at call time so tests (and EVIDENCE_CORPUS_DIR) can redirect it."""
    team = team or DEFAULT_TEAM
    if team == DEFAULT_TEAM and CORPUS_DIR is not None:
        return CORPUS_DIR
    if not re.fullmatch(r"[a-z0-9-]+", team):
        raise ValueError(f"invalid team id: {team!r}")
    return get_corpus_root() / team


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
