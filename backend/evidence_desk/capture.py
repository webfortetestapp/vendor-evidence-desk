"""Capture vendor pages (HTML or PDF) into the corpus and track what changed.

Each capture is saved as corpus/<vendor-slug>_<doc_type>.md with front matter, one
sentence per line, exactly like the hand-written sample pages. When a page is captured
again:
  - the captured date is refreshed (the page was checked today), and
  - if any sentence changed, the previous version is archived under corpus/_history/
    and the added/removed sentences are appended to corpus/changes.jsonl.

Pages are registered in corpus/sources.json so `capture --all` can re-check them all.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

from .corpus import _parse_frontmatter, get_corpus_dir

USER_AGENT = "VendorEvidenceDesk/0.3 (+procurement research; captures public pricing/terms pages)"
MAX_BYTES = 10 * 1024 * 1024
DOC_TYPES = ("pricing", "terms", "security", "dpa", "sla", "contract", "other")

# Tags whose text is never page content.
NOISE_TAGS = ["script", "style", "noscript", "svg", "iframe", "form", "nav", "footer", "header", "aside", "button"]
BLOCK_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "td", "th", "dt", "dd", "blockquote", "figcaption"]
MIN_SENTENCE_WORDS = 3


class CaptureError(Exception):
    """The page could not be fetched or yielded no usable text; nothing was written."""


@dataclass
class CaptureResult:
    doc_id: str
    vendor: str
    doc_type: str
    source_url: str
    captured: str
    path: str
    sentences: int
    first_capture: bool
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.added or self.removed)


# ---------------------------------------------------------------- text extraction

def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])", text) if p.strip()]
    # Short fragments ("Billed annually.") qualify the sentence before them: attach rather than drop.
    out: list[str] = []
    for p in parts:
        if len(p.split()) < MIN_SENTENCE_WORDS and out:
            out[-1] = f"{out[-1]} {p}"
        else:
            out.append(p)
    return [p for p in out if len(p.split()) >= MIN_SENTENCE_WORDS]


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for s in items:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def extract_html(html: str) -> tuple[str, list[str]]:
    """Return (title, sentences) from an HTML page, ignoring navigation and scripts."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.get_text(" ", strip=True) if soup.title else "") or ""
    for tag in soup(NOISE_TAGS):
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    h1 = root.find("h1")
    if h1:
        title = h1.get_text(" ", strip=True)

    sentences: list[str] = []
    for el in root.find_all(BLOCK_TAGS):
        if el.find(BLOCK_TAGS):  # only leaf blocks, so nested lists aren't read twice
            continue
        if el.name.startswith("h"):
            continue
        sentences.extend(split_sentences(el.get_text(" ", strip=True)))
    return title, _dedupe(sentences)


def extract_pdf(data: bytes) -> tuple[str, list[str]]:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data))
    title = (reader.metadata.title if reader.metadata and reader.metadata.title else "") or ""
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    text = re.sub(r"-\n(?=[a-z])", "", text)  # re-join words hyphenated across lines
    return title, _dedupe(split_sentences(text))


# ---------------------------------------------------------------- fetching

def fetch(url: str, client=None) -> tuple[str, bytes]:
    """GET a public http(s) URL. Returns (content_type, body)."""
    import httpx

    if urlparse(url).scheme not in ("http", "https"):
        raise CaptureError(f"Only http(s) URLs can be captured: {url}")
    own = client is None
    client = client or httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT})
    try:
        resp = client.get(url)
    except httpx.HTTPError as e:
        raise CaptureError(f"Could not fetch {url}: {e}") from e
    finally:
        if own:
            client.close()
    if resp.status_code >= 400:
        raise CaptureError(f"{url} returned HTTP {resp.status_code}")
    if len(resp.content) > MAX_BYTES:
        raise CaptureError(f"{url} is larger than {MAX_BYTES // 1_048_576} MB")
    return resp.headers.get("content-type", "").lower(), resp.content


# ---------------------------------------------------------------- corpus files

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "vendor"


def render_markdown(vendor: str, doc_type: str, url: str, captured: str, title: str, sentences: list[str]) -> str:
    heading = title or f"{vendor} {doc_type}"
    lines = ["---", f"vendor: {vendor}", f"doc_type: {doc_type}", f"source_url: {url}",
             f"captured: {captured}", "---", f"# {heading}", "", *sentences, ""]
    return "\n".join(lines)


def _read_existing(path: Path) -> tuple[dict, list[str]]:
    meta, body = _parse_frontmatter(path.read_text(encoding="utf-8"))
    return meta, [l.strip() for l in body.splitlines() if l.strip() and not l.startswith("#")]


def capture(url: str, vendor: str, doc_type: str, *, corpus_dir: Path | None = None,
            client=None, today: date | None = None) -> CaptureResult:
    """Fetch one page into the corpus. Raises CaptureError without writing on failure."""
    if doc_type not in DOC_TYPES:
        raise CaptureError(f"doc_type must be one of {', '.join(DOC_TYPES)}")
    vendor = vendor.strip()
    if not vendor:
        raise CaptureError("vendor is required")

    corpus_dir = corpus_dir or get_corpus_dir()
    content_type, body = fetch(url, client)
    is_pdf = "pdf" in content_type or body[:5] == b"%PDF-"
    if is_pdf:
        title, sentences = extract_pdf(body)
    else:
        title, sentences = extract_html(body.decode("utf-8", errors="replace"))
    if not sentences:
        raise CaptureError(
            f"No readable text found at {url}. The page may need JavaScript or block automated "
            "access; save it manually as Markdown instead.")

    captured = (today or date.today()).isoformat()
    doc_id = f"{slugify(vendor)}_{doc_type}"
    path = corpus_dir / f"{doc_id}.md"
    added, removed, first = list(sentences), [], True
    if path.exists():
        first = False
        old_meta, old_sentences = _read_existing(path)
        old_set, new_set = set(old_sentences), set(sentences)
        added = [s for s in sentences if s not in old_set]
        removed = [s for s in old_sentences if s not in new_set]
        if added or removed:
            _archive(path, corpus_dir / "_history" / doc_id, old_meta.get("captured") or "unknown")

    corpus_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(vendor, doc_type, url, captured, title, sentences), encoding="utf-8")
    result = CaptureResult(doc_id=doc_id, vendor=vendor, doc_type=doc_type, source_url=url,
                           captured=captured, path=str(path), sentences=len(sentences),
                           first_capture=first, added=[] if first else added, removed=removed)
    if result.changed:
        _log_change(corpus_dir, result)
    register_source(corpus_dir, vendor, doc_type, url)
    return result


def _archive(path: Path, history: Path, captured: str) -> Path:
    """Copy the current page to history as <captured>.md (or <captured>-2.md, ... on the same day)."""
    history.mkdir(parents=True, exist_ok=True)
    target, n = history / f"{captured}.md", 1
    while target.exists():
        n += 1
        target = history / f"{captured}-{n}.md"
    target.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    return target


# ---------------------------------------------------------------- change log and source registry

def _log_change(corpus_dir: Path, r: CaptureResult) -> None:
    record = {"ts": datetime.now().isoformat(timespec="seconds"), "doc_id": r.doc_id, "vendor": r.vendor,
              "doc_type": r.doc_type, "source_url": r.source_url, "captured": r.captured,
              "added": r.added, "removed": r.removed}
    with (corpus_dir / "changes.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def read_changes(corpus_dir: Path | None = None, limit: int = 20) -> list[dict]:
    path = (corpus_dir or get_corpus_dir()) / "changes.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows[::-1][:limit]


def load_sources(corpus_dir: Path | None = None) -> list[dict]:
    path = (corpus_dir or get_corpus_dir()) / "sources.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def register_source(corpus_dir: Path, vendor: str, doc_type: str, url: str) -> None:
    sources = [s for s in load_sources(corpus_dir) if not (s["vendor"] == vendor and s["doc_type"] == doc_type)]
    sources.append({"vendor": vendor, "doc_type": doc_type, "url": url})
    sources.sort(key=lambda s: (s["vendor"].lower(), s["doc_type"]))
    (corpus_dir / "sources.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")


def capture_all(corpus_dir: Path | None = None, client=None) -> list[tuple[dict, CaptureResult | CaptureError]]:
    """Re-capture every registered source. One failure doesn't stop the rest."""
    corpus_dir = corpus_dir or get_corpus_dir()
    results: list[tuple[dict, CaptureResult | CaptureError]] = []
    for s in load_sources(corpus_dir):
        try:
            results.append((s, capture(s["url"], s["vendor"], s["doc_type"], corpus_dir=corpus_dir, client=client)))
        except CaptureError as e:
            results.append((s, e))
    return results


def result_dict(r: CaptureResult) -> dict:
    return {**asdict(r), "changed": r.changed}
