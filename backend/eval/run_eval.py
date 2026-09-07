"""
Measure retrieval quality against the gold set.

Reports three numbers that matter for a tutoring RAG system:
  - recall@k       : did the passage that answers the question come back at all?
  - unit accuracy  : for "Unit N MCQs" style requests, was the right unit returned?
  - empty rate     : how often the student gets nothing, which is the failure they notice.

Run:  PYTHONPATH=. backend/.venv/bin/python -m backend.eval.run_eval
"""

import argparse
import json
import time
from typing import Any, Dict, List

from backend.eval.build_goldset import load_goldset
from backend.rag.retriever import retrieve_relevant_chunks


# What it does: Checks whether the expected page appears among the retrieved chunks.
# Parameters: case (Dict[str, Any]), chunks (List[Dict[str, Any]]).
# Returns: bool.
def concept_hit(case: Dict[str, Any], chunks: List[Dict[str, Any]]) -> bool:
    expected_page = case.get("expected_page")
    if expected_page is None:
        return bool(chunks)
    expected_source = case.get("expected_source")
    # With eight books indexed, the right page number in the wrong book is not a hit.
    pages = {
        chunk.get("metadata", {}).get("page_number")
        for chunk in chunks
        if expected_source is None
        or chunk.get("metadata", {}).get("source_file") == expected_source
    }
    # Neighbouring pages count: textbook passages continue across a page break.
    return any(
        page is not None and abs(int(page) - int(expected_page)) <= 1 for page in pages
    )


# What it does: Checks whether a unit-listing request returned that unit's content.
# Parameters: case (Dict[str, Any]), chunks (List[Dict[str, Any]]).
# Returns: bool.
def listing_hit(case: Dict[str, Any], chunks: List[Dict[str, Any]]) -> bool:
    if not chunks:
        return False
    expected_unit = case.get("expected_unit")
    expected_type = case.get("expected_content_type")
    for chunk in chunks:
        meta = chunk.get("metadata", {})
        unit_ok = expected_unit is None or meta.get("chapter") == expected_unit
        type_ok = expected_type is None or meta.get("content_type") == expected_type
        if unit_ok and type_ok:
            return True
    return False


# What it does: Runs every gold case through retrieval and aggregates the scores.
# Parameters: top_k (int), verbose (bool).
# Returns: Dict[str, Any] - summary metrics plus per-case rows.
def evaluate(top_k: int = 8, verbose: bool = True) -> Dict[str, Any]:
    cases = load_goldset()
    if not cases:
        raise SystemExit("Gold set is empty. Run backend.eval.build_goldset first.")

    rows: List[Dict[str, Any]] = []
    latencies: List[float] = []

    for case in cases:
        started = time.time()
        chunks = retrieve_relevant_chunks(
            query=case["question"],
            subject=case.get("subject", "physics"),
            top_k=top_k,
            grade=case.get("grade"),
        )
        latencies.append(time.time() - started)
        kind = case.get("kind", "concept")
        hit = listing_hit(case, chunks) if kind == "listing" else concept_hit(case, chunks)
        expected_source = case.get("expected_source")
        returned_sources = {c.get("metadata", {}).get("source_file") for c in chunks}
        rows.append(
            {
                "question": case["question"],
                "kind": kind,
                "wrong_book": bool(
                    expected_source and returned_sources and expected_source not in returned_sources
                ),
                "hit": hit,
                "returned": len(chunks),
                "relaxed": bool(chunks and chunks[0].get("relaxed")),
                "filter_used": chunks[0].get("filter_used") if chunks else "",
            }
        )
        if verbose:
            mark = "HIT " if hit else "MISS"
            print(
                f"  [{mark}] ({kind}, n={len(chunks)}) {case['question'][:64]}",
                flush=True,
            )

    concept_rows = [r for r in rows if r["kind"] == "concept"]
    listing_rows = [r for r in rows if r["kind"] == "listing"]
    urdu_rows = [r for r in rows if r["kind"] == "concept_urdu"]
    wrong_book = sum(
        1
        for r in rows
        if r.get("wrong_book")
    )
    summary = {
        "cases": len(rows),
        "recall_at_k": round(sum(r["hit"] for r in concept_rows) / len(concept_rows), 3)
        if concept_rows
        else None,
        "unit_listing_accuracy": round(sum(r["hit"] for r in listing_rows) / len(listing_rows), 3)
        if listing_rows
        else None,
        "recall_at_k_urdu": round(sum(r["hit"] for r in urdu_rows) / len(urdu_rows), 3)
        if urdu_rows
        else None,
        "empty_rate": round(sum(1 for r in rows if r["returned"] == 0) / len(rows), 3),
        "relaxed_rate": round(sum(1 for r in rows if r["relaxed"]) / len(rows), 3),
        "wrong_book_rate": round(wrong_book / len(rows), 3),
        "avg_latency_ms": round(1000 * sum(latencies) / len(latencies)),
        "top_k": top_k,
    }
    return {"summary": summary, "rows": rows}


# What it does: CLI entry point printing the metric summary.
# Parameters: None (accepts --top-k and --json).
# Returns: None.
def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate retrieval against the gold set.")
    parser.add_argument("--top-k", type=int, default=8)
    parser.add_argument("--json", action="store_true", help="Print machine-readable output.")
    args = parser.parse_args()

    result = evaluate(top_k=args.top_k, verbose=not args.json)
    if args.json:
        print(json.dumps(result, indent=2))
        return

    print("\n=== Retrieval quality ===")
    for key, value in result["summary"].items():
        print(f"  {key:>22}: {value}")


if __name__ == "__main__":
    main()
