"""Proofline CLI (evidence_desk).

Usage:
    python -m evidence_desk "Which vendor offers Australian data residency, and at what cost?"
    python -m evidence_desk --retrieve-only "uptime SLA with service credits"

    python -m evidence_desk capture https://vendor.com/pricing --vendor "Vendor" --type pricing
    python -m evidence_desk capture --all          # re-check every registered page
    python -m evidence_desk changes                # recent changes across captures

Every command takes --team (default: ops) to work on that team's pages.
"""

from __future__ import annotations

import argparse
import sys

from .answer import NoEvidenceError, answer
from .corpus import DEFAULT_TEAM, get_corpus_dir, load_chunks
from .retrieval import build_index, index_mode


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


def capture_main(argv: list[str]) -> int:
    from .capture import DOC_TYPES, CaptureError, capture, capture_all

    ap = argparse.ArgumentParser(prog="python -m evidence_desk capture",
                                 description="Capture a vendor page (HTML or PDF) into the corpus.")
    ap.add_argument("url", nargs="?")
    ap.add_argument("--vendor")
    ap.add_argument("--type", dest="doc_type", choices=DOC_TYPES)
    ap.add_argument("--all", action="store_true", help="re-capture every page in the team's sources.json")
    ap.add_argument("--team", default=DEFAULT_TEAM)
    args = ap.parse_args(argv)
    folder = get_corpus_dir(args.team)

    if args.all:
        results = capture_all(folder)
        if not results:
            print("No registered sources yet. Capture a page with a URL first.")
        failed = 0
        for src, r in results:
            if isinstance(r, CaptureError):
                failed += 1
                print(f"FAIL     {src['vendor']} {src['doc_type']}: {r}")
            else:
                print(_capture_line(r))
        return 1 if failed else 0

    if not (args.url and args.vendor and args.doc_type):
        ap.error("give a URL with --vendor and --type, or use --all")
    try:
        r = capture(args.url, args.vendor, args.doc_type, corpus_dir=folder)
    except CaptureError as e:
        print(f"Capture failed: {e}")
        return 1
    print(_capture_line(r))
    for s in r.added:
        print(f"  + {s}")
    for s in r.removed:
        print(f"  - {s}")
    return 0


def _capture_line(r) -> str:
    status = "NEW" if r.first_capture else ("CHANGED" if r.changed else "SAME")
    detail = f"{r.sentences} sentences" if r.first_capture else f"+{len(r.added)} -{len(r.removed)}"
    return f"{status:8s} {r.doc_id} ({detail}) -> {r.path}"


def changes_main(argv: list[str]) -> int:
    from .capture import read_changes

    ap = argparse.ArgumentParser(prog="python -m evidence_desk changes")
    ap.add_argument("-n", type=int, default=10)
    ap.add_argument("--team", default=DEFAULT_TEAM)
    args = ap.parse_args(argv)
    rows = read_changes(get_corpus_dir(args.team), limit=args.n)
    if not rows:
        print("No changes recorded yet.")
    for c in rows:
        print(f"{c['captured']}  {c['vendor']} {c['doc_type']}  (+{len(c['added'])} -{len(c['removed'])})")
        for s in c["added"]:
            print(f"    + {s}")
        for s in c["removed"]:
            print(f"    - {s}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "capture":
        return capture_main(argv[1:])
    if argv and argv[0] == "changes":
        return changes_main(argv[1:])

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question")
    ap.add_argument("--retrieve-only", action="store_true", help="show retrieved evidence, no LLM call")
    ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--team", default=DEFAULT_TEAM)
    args = ap.parse_args(argv)
    index = build_index(load_chunks(get_corpus_dir(args.team)))

    if args.retrieve_only:
        print(f"retrieval: {index_mode(index)}")
        for chunk, score in index.search(args.question, k=args.k):
            print(f"{score:6.3f}  {chunk.chunk_id:28s} {chunk.text}")
        return 0
    try:
        print(render(answer(args.question, k=args.k, index=index)))
    except NoEvidenceError as e:
        print(e)
    return 0
