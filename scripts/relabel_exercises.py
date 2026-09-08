"""
Find the exercise questions that lost their heading.

The maths book prints "EXERCISE 1.1" as a styled graphic, and the scanner did not read
it. Twelve headings survive in the whole book. Without one, ingestion had nothing to mark
those pages with, so a page of genuine exercise questions was filed as ordinary text —
and when a student asks for exercise 1.1 the worked examples win the search, because
those are labelled.

The questions themselves came through perfectly well. This finds them by their shape
rather than their heading — a run of numbered items that ask something — and corrects the
label in place. No re-scanning, no model, no re-ingest.

Run:  backend/.venv/bin/python scripts/relabel_exercises.py --dry-run
      backend/.venv/bin/python scripts/relabel_exercises.py
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import chromadb  # noqa: E402

from backend.ingestion.embedder import get_chroma_db_path, get_collection_name  # noqa: E402

from backend.ingestion.question_shape import label_for, looks_like_exercise  # noqa: E402


# What it does: Relabels the chunks that are exercises but were filed as something else.
# Parameters: none - reads --dry-run, --subject and --limit from the command line.
# Returns: int - process exit code.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="report without changing anything")
    parser.add_argument("--subject", default=None, help="one subject only")
    args = parser.parse_args()

    collection = chromadb.PersistentClient(path=str(get_chroma_db_path())).get_collection(
        get_collection_name()
    )
    where = {"subject": args.subject} if args.subject else None
    stored = collection.get(where=where, include=["metadatas", "documents"])

    changing: List[str] = []
    metadatas: List[Dict] = []
    found = Counter()
    kinds = Counter()

    for identifier, meta, document in zip(stored["ids"], stored["metadatas"], stored["documents"]):
        if meta.get("content_type") == "exercise":
            continue
        # MCQs and numericals are already recognised; leave them where they are.
        if meta.get("content_type") in ("mcq", "numericals", "short_questions", "long_questions"):
            continue
        if not looks_like_exercise(document):
            continue
        label = label_for(document)
        changing.append(identifier)
        metadatas.append({**meta, "content_type": label, "relabelled": True})
        found[(meta.get("source_file"), meta.get("unit"))] += 1
        kinds[label] += 1

    print(f"  {len(changing)} question blocks were filed as something else: {dict(kinds)}")
    for (book, unit), count in sorted(found.items(), key=lambda kv: (-kv[1]))[:14]:
        print(f"    {book} unit {unit}: {count}")

    if args.dry_run:
        print("\n  Nothing changed. Drop --dry-run to correct the labels.")
        return 0

    for start in range(0, len(changing), 200):
        collection.update(
            ids=changing[start : start + 200],
            metadatas=metadatas[start : start + 200],
        )
    print(f"\n  {len(changing)} labels corrected in the index.")
    print("  Re-run scripts/build_question_bank.py to pick these up as questions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
