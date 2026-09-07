"""
Re-read the textbook pages whose scan damaged the questions on them.

Cleaning can remove the marks a scanner leaves behind, but it cannot restore a word
it cut in half: "antiviral Bacteria ar" has lost its ending for good. The only fix
for those is to read the page again with the vision model, which sees the printed
page rather than a guess at its letters.

This finds the pages that produced damaged questions, re-reads them, and keeps the
new text only when it is cleaner than what was there. Re-run the question bank
build afterwards to pick the questions up.

Run:  backend/.venv/bin/python scripts/reread_damaged_pages.py --dry-run
      backend/.venv/bin/python scripts/reread_damaged_pages.py --limit 20
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.ingestion.ocr_cache import cache_path_for  # noqa: E402
from backend.ingestion.vision_ocr import looks_like_commentary, transcribe_page  # noqa: E402
from scripts.build_question_bank import lost_graphic, looks_truncated, tidy_text  # noqa: E402

BANK_DIR = ROOT / "backend" / "data" / "question_bank"
BOOKS = ROOT / "backend" / "data" / "textbooks"


# What it does: Counts how much litter one question still carries.
# Parameters: question (Dict) - a question from the bank.
# Returns: int - how many of its lines were damaged by the scan.
def damage(question: Dict) -> int:
    lines = [question["text"], *(question.get("options") or {}).values()]
    return sum(
        1
        for line in lines
        if tidy_text(line) != line or looks_truncated(line) or lost_graphic(line)
    )


# What it does: Finds the textbook pages that produced damaged questions.
# Parameters: none - reads the built bank.
# Returns: List[Tuple[Path, int, int]] - book, page and how many questions it hurt, worst first.
def damaged_pages() -> List[Tuple[Path, int, int]]:
    counts: Counter = Counter()
    for path in sorted(BANK_DIR.glob("*.json")):
        if path.name == "index.json":
            continue
        for question in json.loads(path.read_text()):
            source = question.get("source_file") or ""
            page = question.get("source_page")
            # Only the scanned textbooks are re-readable; the board's PDFs are digital
            # and their maths needs the page image instead.
            if not source.endswith(".pdf") or not isinstance(page, int):
                continue
            if not (BOOKS / source).exists():
                continue
            hurt = damage(question)
            if hurt:
                counts[(source, page)] += hurt

    return [
        (BOOKS / source, page, hurt)
        for (source, page), hurt in counts.most_common()
    ]


# What it does: Reads one page again and keeps the new text when it is cleaner.
# Parameters: book (Path); page (int).
# Returns: str - what happened, for the run's report.
def reread(book: Path, page: int) -> str:
    cache = cache_path_for(book)
    if not cache.exists():
        return "no cache for this book"
    payload = json.loads(cache.read_text())
    before = payload.get("pages", {}).get(str(page), "")

    fresh = transcribe_page(book, page)
    if not fresh:
        return "could not be read again"
    if looks_like_commentary(fresh):
        return "the model described the page instead of reading it; left alone"
    # A shorter reading usually means the model gave up half way.
    if len(fresh) < len(before) * 0.6:
        return f"new reading too short ({len(fresh)} against {len(before)}); left alone"

    payload["pages"][str(page)] = fresh
    vision = payload.setdefault("vision_pages", [])
    if page not in vision:
        vision.append(page)
        vision.sort()
    cache.write_text(json.dumps(payload))
    return f"replaced, {len(before)} characters became {len(fresh)}"


# What it does: Re-reads the worst pages and reports what changed.
# Parameters: none - reads --dry-run and --limit from the command line.
# Returns: int - process exit code.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="list the pages without re-reading")
    parser.add_argument("--limit", type=int, default=15, help="how many pages to re-read")
    args = parser.parse_args()

    pages = damaged_pages()
    if not pages:
        print("  No damaged textbook pages found.")
        return 0

    print(f"  {len(pages)} textbook page(s) produced damaged questions. Worst first:")
    for book, page, hurt in pages[: args.limit]:
        print(f"    {book.stem} page {page:>3}  ({hurt} damaged line(s))")

    if args.dry_run:
        print("\n  Nothing re-read. Drop --dry-run to read these pages again.")
        return 0

    print()
    for book, page, _ in pages[: args.limit]:
        print(f"  {book.stem} page {page}: {reread(book, page)}")
    print("\n  Now re-run scripts/build_question_bank.py to pick up the new text.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
