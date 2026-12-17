"""Evaluate the Vendor Evidence Desk.

Offline (default): retrieval recall@k against the golden set. Free, runs in CI.
--live: also runs full answers through Claude and checks facts, citation count
and that gap questions are answered as gaps rather than guessed.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evidence_desk import BM25, answer, load_chunks  # noqa: E402

GOLDEN = Path(__file__).with_name("golden.jsonl")
GAP_MARKERS = ("not covered", "does not", "doesn't", "no information", "not mention", "not stated", "not include")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--min-recall", type=float, default=0.9, help="exit non-zero below this mean recall")
    args = ap.parse_args()

    cases = [json.loads(l) for l in GOLDEN.read_text().splitlines() if l.strip()]
    index = BM25(load_chunks())
    recalls, passed = [], 0
    for case in cases:
        got = {c.doc_id for c, _ in index.search(case["question"], k=args.k)}
        exp = set(case["expected_docs"])
        recall = len(exp & got) / len(exp) if exp else 1.0
        recalls.append(recall)
        line = f"{case['id']:12s} recall@{args.k}={recall:.2f}"

        if args.live:
            res = answer(case["question"], k=args.k, index=index)
            text = res["answer"].lower()
            if case.get("expect_gap"):
                ok = any(m in text for m in GAP_MARKERS)
            else:
                ok = all(s.lower() in text for s in case["must_contain"]) and len(res["citations"]) > 0
            ok = ok and not res["unverified"]
            passed += ok
            line += f"  answer={'PASS' if ok else 'FAIL'}  cites={len(res['citations'])}  unverified={len(res['unverified'])}"
        print(line)

    mean_recall = sum(recalls) / len(recalls)
    print(f"\nmean recall@{args.k}: {mean_recall:.2f}")
    if args.live:
        print(f"answer pass rate: {passed}/{len(cases)}")
    if mean_recall < args.min_recall or (args.live and passed < len(cases)):
        sys.exit(1)


if __name__ == "__main__":
    main()
