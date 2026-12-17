"""Evaluate the Vendor Evidence Desk.

Offline (default): free, runs in CI.
  - retrieval recall@k against the golden set
  - questions marked expect_no_retrieval must retrieve nothing (answered as "not covered"
    without calling Claude)
--live: also runs full answers through Claude and checks facts, citations, that nothing
is left unverified, and that gap questions are answered as gaps rather than guessed.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evidence_desk import NoEvidenceError, answer  # noqa: E402
from evidence_desk.retrieval import build_index, index_mode  # noqa: E402

GOLDEN = Path(__file__).with_name("golden.jsonl")
GAP_MARKERS = ("not covered", "does not", "doesn't", "no information", "not mention", "not stated",
               "not include", "not specified")


def live_check(case: dict, index, k: int) -> tuple[bool, str]:
    try:
        res = answer(case["question"], k=k, index=index)
    except NoEvidenceError:
        return bool(case.get("expect_gap")), "no-evidence"
    text = res["answer"].lower()
    if case.get("expect_gap"):
        ok = any(m in text for m in GAP_MARKERS)
    else:
        ok = all(s.lower() in text for s in case["must_contain"]) and len(res["citations"]) > 0
    ok = ok and not res["unverified"]
    return ok, f"cites={len(res['citations'])}  unverified={len(res['unverified'])}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--min-recall", type=float, default=0.9, help="exit non-zero below this mean recall")
    args = ap.parse_args()

    cases = [json.loads(l) for l in GOLDEN.read_text().splitlines() if l.strip()]
    index = build_index()
    print(f"retrieval: {index_mode(index)}\n")
    recalls, gap_failures, passed = [], [], 0
    for case in cases:
        hits = index.search(case["question"], k=args.k)
        got = {c.doc_id for c, _ in hits}
        exp = set(case["expected_docs"])
        recall = len(exp & got) / len(exp) if exp else 1.0
        recalls.append(recall)
        line = f"{case['id']:12s} recall@{args.k}={recall:.2f}"

        if case.get("expect_no_retrieval"):
            ok = not hits
            line += f"  no-retrieval={'PASS' if ok else 'FAIL'}"
            if not ok:
                gap_failures.append(case["id"])

        if args.live:
            ok, detail = live_check(case, index, args.k)
            passed += ok
            line += f"  answer={'PASS' if ok else 'FAIL'}  {detail}"
        print(line)

    mean_recall = sum(recalls) / len(recalls)
    print(f"\nmean recall@{args.k}: {mean_recall:.2f}")
    if gap_failures:
        print(f"gap questions that retrieved evidence: {', '.join(gap_failures)}")
    if args.live:
        print(f"answer pass rate: {passed}/{len(cases)}")
    if mean_recall < args.min_recall or gap_failures or (args.live and passed < len(cases)):
        sys.exit(1)


if __name__ == "__main__":
    main()
