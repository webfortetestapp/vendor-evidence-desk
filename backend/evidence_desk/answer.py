"""Generate a cited answer with Claude and flag anything unsourced."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from .corpus import PACKAGE_ROOT, Chunk
from .retrieval import BM25

TRACE_FILE = Path(os.environ.get("EVIDENCE_TRACE_FILE", PACKAGE_ROOT / "traces.jsonl"))
MODEL = os.environ.get("EVIDENCE_MODEL", "claude-opus-5-5")

SYSTEM_PROMPT = """You are a procurement research assistant for a small operations team.
Answer only from the vendor documents provided. Each document is a dated capture of a
vendor's own pricing or terms page.

Rules:
- Every factual claim (price, limit, term, SLA, residency) must be supported by a document.
- If the documents do not answer part of the question, say plainly which part is not
  covered and which vendor page would need to be checked. Do not fill gaps from memory.
- When comparing vendors, compare like for like (same billing period, same plan tier) and
  call out any mismatch.
- Keep the answer short: a direct answer first, then the supporting detail."""

# Uncited text matching this reads like a factual claim and must be checked by a human.
CLAIM_PATTERN = re.compile(r"\d|percent|USD|\$")


class NoEvidenceError(Exception):
    """Retrieval found nothing to answer from."""


def build_documents(hits: list[tuple[Chunk, float]]) -> tuple[list[dict], list[dict]]:
    """Group retrieved chunks by source page so citations point at a real page.

    Returns (documents for the API, metadata per document in the same order).
    """
    grouped: dict[str, list[Chunk]] = {}
    for chunk, _ in hits:
        grouped.setdefault(chunk.doc_id, []).append(chunk)
    docs, meta = [], []
    for doc_id, chunks in grouped.items():
        c0 = chunks[0]
        docs.append({
            "type": "document",
            "source": {"type": "text", "media_type": "text/plain",
                       "data": "\n".join(c.text for c in chunks)},
            "title": f"{c0.vendor} {c0.doc_type} (captured {c0.captured})",
            "context": f"Source: {c0.source_url}",
            "citations": {"enabled": True},
        })
        meta.append({"doc_id": doc_id, "vendor": c0.vendor, "doc_type": c0.doc_type,
                     "source_url": c0.source_url, "captured": c0.captured})
    return docs, meta


def parse_response(content, doc_meta: list[dict]) -> dict:
    """Turn Claude's content blocks into segments, numbered citations and unverified claims."""
    segments, citations, unverified = [], [], []
    for block in content:
        if block.type != "text":
            continue
        refs = []
        for c in block.citations or []:
            meta = doc_meta[c.document_index] if 0 <= c.document_index < len(doc_meta) else {}
            citations.append({"id": len(citations) + 1, "doc": c.document_title,
                              "quote": c.cited_text.strip(), **meta})
            refs.append(len(citations))
        is_unverified = not refs and bool(CLAIM_PATTERN.search(block.text))
        if is_unverified:
            unverified.append(block.text.strip())
        segments.append({"text": block.text, "citations": refs, "unverified": is_unverified})

    text = "".join(
        s["text"] + (f"[{','.join(map(str, s['citations']))}]" if s["citations"] else "")
        for s in segments
    ).strip()
    return {"answer": text, "segments": segments, "citations": citations, "unverified": unverified}


def answer(question: str, k: int = 8, index: BM25 | None = None, client=None) -> dict:
    """Answer a question from the corpus. Raises NoEvidenceError if nothing is retrieved."""
    t0 = time.time()
    if index is None:
        from .corpus import load_chunks
        index = BM25(load_chunks())
    hits = index.search(question, k=k)
    if not hits:
        raise NoEvidenceError(
            "No captured vendor page covers this. Capture the relevant pricing or terms page first.")

    docs, doc_meta = build_documents(hits)
    if client is None:
        import anthropic  # imported lazily so retrieval-only paths work without the SDK
        client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        system=SYSTEM_PROMPT,
        output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": [*docs, {"type": "text", "text": question}]}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Request was declined; nothing to report.")

    result = parse_response(response.content, doc_meta)
    result["retrieved"] = [h[0].chunk_id for h in hits]
    result["usage"] = {"input_tokens": response.usage.input_tokens,
                       "output_tokens": response.usage.output_tokens,
                       "latency_s": round(time.time() - t0, 2), "model": response.model}
    _trace(question, result)
    return result


def _trace(question: str, result: dict) -> None:
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "question": question,
        "retrieved": result["retrieved"],
        "n_citations": len(result["citations"]),
        "n_unverified": len(result["unverified"]),
        **result["usage"],
    }
    with TRACE_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
