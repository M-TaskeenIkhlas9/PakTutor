"""
Re-read the maths books with a vision model.

Why only maths: every book is scanned the same way, but only maths breaks. Measured across
the shelf, 8-10% of maths exercise lines come back unreadable against 1-3% elsewhere, and
barely half the maths MCQs survive the parser against three quarters in the sciences. The
cause is not the books, it is the reader: PyMuPDF and Tesseract lose the layout of a formula,
and maths pages are 11-13% notation where the sciences are under 4%. A page of prose survives
that. A fraction does not.

So maths gets a different reading step. The pages go to a vision model with instructions to
write the notation as LaTeX, and the result is stored as an overlay that wins over the OCR
text. Nothing else about the pipeline changes.

The run is resumable: pages already stored are skipped, so it can be stopped and restarted.

    python scripts/reread_maths_pages.py                  # exercise and MCQ pages
    python scripts/reread_maths_pages.py --scope all      # every page of both books
    python scripts/reread_maths_pages.py --book mathematics_9.pdf --limit 5
"""

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.ingestion.ocr_cache import load_cache  # noqa: E402
from backend.ingestion.vision_ocr import MATHS_PROMPT, transcribe_page  # noqa: E402
from backend.ingestion.vision_pages import pages_done, save_page  # noqa: E402

TEXTBOOKS = Path(__file__).resolve().parent.parent / "backend" / "data" / "textbooks"
MATHS_BOOKS = ("mathematics_9.pdf", "mathematics_10.pdf")

# How a page announces that questions follow. Kept loose because the OCR of these very pages
# is the thing we do not trust: "EXERCISE" survives more often than the questions under it.
_EXERCISE_HEADING = re.compile(
    r"(?i)\b(?:exercise|excercise|exercse|review\s+exercise|miscellaneous)\b"
)
_MCQ_MARKER = re.compile(r"(?i)(?:encircle|tick|choose|multiple\s+choice|\(\s*[abcd]\s*\))")


# What it does: Finds the pages of a book that carry questions.
# Parameters: pdf_name (str), scope (str) - "exercises" or "all".
# Returns: List[int] - page numbers in order.
def pages_to_read(pdf_name: str, scope: str) -> list:
    pages = load_cache(TEXTBOOKS / pdf_name) or {}
    numbers = sorted(int(n) for n in pages)
    if scope == "all":
        return numbers

    wanted = set()
    for number in numbers:
        text = pages[str(number)] or ""
        if _EXERCISE_HEADING.search(text) or len(_MCQ_MARKER.findall(text)) >= 4:
            wanted.add(number)
            # An exercise rarely ends where it starts. Take the page after it too, unless
            # that page opens a fresh section of its own.
            if number + 1 in numbers:
                wanted.add(number + 1)
    return sorted(wanted)


# What it does: Re-reads one book and stores each page as it arrives.
# Parameters: pdf_name (str), scope (str), limit (Optional[int]), pause (float) - seconds
#             between pages, to stay inside the free tier's rate limit.
# Returns: Tuple[int, int] - pages read, pages that failed.
def reread_book(pdf_name: str, *, scope: str, limit=None, pause: float = 20.0):
    pdf_path = TEXTBOOKS / pdf_name
    if not pdf_path.exists():
        print(f"  {pdf_name}: not on the shelf, skipping")
        return 0, 0

    already = pages_done(pdf_path)
    targets = [p for p in pages_to_read(pdf_name, scope) if p not in already]
    if limit:
        targets = targets[:limit]

    print(f"\n{pdf_name}: {len(targets)} page(s) to read, {len(already)} already done")
    read = failed = 0
    started = time.time()

    for index, number in enumerate(targets, start=1):
        text = transcribe_page(pdf_path, number, attempts=5, prompt=MATHS_PROMPT)
        if text:
            save_page(pdf_path, number, text, prompt_kind="maths")
            read += 1
            mark = "ok"
        else:
            failed += 1
            mark = "FAILED"
        done_frac = index / max(len(targets), 1)
        left = (time.time() - started) / done_frac - (time.time() - started)
        print(
            f"  page {number:4d}  {mark:6s}  {index}/{len(targets)}  "
            f"~{left / 60:.0f}m left",
            flush=True,
        )
        if index < len(targets):
            time.sleep(pause)

    return read, failed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--book", action="append", help="a single book, repeatable")
    parser.add_argument("--scope", choices=("exercises", "all"), default="exercises")
    parser.add_argument("--limit", type=int, help="stop after this many pages per book")
    parser.add_argument("--pause", type=float, default=20.0, help="seconds between pages")
    args = parser.parse_args()

    books = args.book or list(MATHS_BOOKS)
    total_read = total_failed = 0
    for pdf_name in books:
        read, failed = reread_book(
            pdf_name, scope=args.scope, limit=args.limit, pause=args.pause
        )
        total_read += read
        total_failed += failed

    print(f"\nRead {total_read} page(s). {total_failed} failed.")
    if total_read:
        print("Re-ingest to put them in front of students:")
        print("  python scripts/ingest_textbooks.py")


if __name__ == "__main__":
    main()
