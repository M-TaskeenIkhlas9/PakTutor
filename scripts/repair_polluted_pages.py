"""
Re-read the pages where the transcription model wrote about the page instead of it.

A handful of pages in the OCR cache begin "<think> The user wants me to transcribe
the text..." — the model's own reasoning, stored as though it were the textbook.
Those pages are useless to the tutor and to the question bank, so they are found and
read again, and only kept when the new reading is the page rather than commentary.

Run:  backend/.venv/bin/python scripts/repair_polluted_pages.py [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.ingestion.ocr_cache import cache_path_for  # noqa: E402
from backend.ingestion.vision_ocr import looks_like_commentary, transcribe_page  # noqa: E402

BOOKS = Path(__file__).resolve().parent.parent / "backend" / "data" / "textbooks"

# What the model writes when it narrates the task instead of transcribing the page.
COMMENTARY = re.compile(
    r"(<think>|</think>|the user wants me to|transcribe the (?:text|image)"
    r"|i need to (?:transcribe|extract)|looking at the image|let me (?:analyze|look))",
    re.IGNORECASE,
)


# What it does: Finds the cached pages that hold commentary instead of the page text.
# Parameters: none - it reads every cache file beside the textbooks.
# Returns: List[Tuple[Path, int]] - the book and page number of each affected page.
def polluted_pages() -> List[Tuple[Path, int]]:
    found: List[Tuple[Path, int]] = []
    for book in sorted(BOOKS.glob("*.pdf")):
        cache = cache_path_for(book)
        if not cache.exists():
            continue
        payload = json.loads(cache.read_text())
        for number, text in (payload.get("pages") or {}).items():
            head = " ".join((text or "").split())[:600]
            if COMMENTARY.search(head):
                found.append((book, int(number)))
    return found


# What it does: Reads one page again and writes it back when the reading is clean.
# Parameters: book (Path) - the textbook; number (int) - the page to re-read.
# Returns: str - what happened, for the run's report.
def repair(book: Path, number: int) -> str:
    fresh = transcribe_page(book, number)
    if not fresh:
        return "could not be read again"
    if COMMENTARY.search(fresh[:600]) or looks_like_commentary(fresh):
        return "read again, still commentary; left alone"

    cache = cache_path_for(book)
    payload = json.loads(cache.read_text())
    payload["pages"][str(number)] = fresh
    # Record that this page came from the vision model, as the cache already does.
    vision = payload.setdefault("vision_pages", [])
    if number not in vision:
        vision.append(number)
        vision.sort()
    cache.write_text(json.dumps(payload))
    return f"replaced with {len(fresh)} characters"


# What it does: Repairs every polluted page and reports what changed.
# Parameters: none - reads --dry-run from the command line.
# Returns: int - process exit code.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="list the pages without re-reading them")
    args = parser.parse_args()

    pages = polluted_pages()
    if not pages:
        print("  No polluted pages found.")
        return 0

    print(f"  {len(pages)} page(s) hold the model's commentary instead of the page:")
    for book, number in pages:
        print(f"    {book.stem} page {number}")
    if args.dry_run:
        return 0

    print()
    for book, number in pages:
        print(f"  {book.stem} page {number}: {repair(book, number)}")

    remaining = polluted_pages()
    print(f"\n  {len(pages) - len(remaining)} repaired, {len(remaining)} still to do.")
    print("  Re-run scripts/build_question_bank.py to pick up the repaired text.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
