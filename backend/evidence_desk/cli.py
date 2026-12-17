"""Vendor Evidence Desk CLI.

Usage:
    python -m evidence_desk "Which vendor offers Australian data residency, and at what cost?"
    python -m evidence_desk --retrieve-only "uptime SLA with service credits"
"""

from __future__ import annotations

import argparse

from .answer import NoEvidenceError, answer
from .corpus import load_chunks
from .retrieval import BM25


def render(result: dict) -> str:
    out = [result["answer"], ""]
    if result["citations"]:
        out.append("Sources")
        for c in result["citations"]:
            out.append(f"  [{c['id']}] {c['doc']}: \"{c['quote']}\"")
    if result["unverified"]:
        out.append("")
        out.append("UNVERIFIED (no source found, check before sending):")
        out.extend(f"  - {u}" for u in result["unverified"])
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question")
    ap.add_argument("--retrieve-only", action="store_true", help="show retrieved evidence, no LLM call")
    ap.add_argument("-k", type=int, default=8)
    args = ap.parse_args(argv)

    if args.retrieve_only:
        for chunk, score in BM25(load_chunks()).search(args.question, k=args.k):
            print(f"{score:5.2f}  {chunk.chunk_id:28s} {chunk.text}")
        return 0
    try:
        print(render(answer(args.question, k=args.k)))
    except NoEvidenceError as e:
        print(e)
    return 0
