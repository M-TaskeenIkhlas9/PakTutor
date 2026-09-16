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
from backend.ingestion.vision_ocr import (  # noqa: E402
    MATHS_PROMPT,
    DailyBudgetSpent,
    transcribe_page,
)
from backend.ingestion.vision_pages import pages_done, save_page  # noqa: E402

TEXTBOOKS = Path(__file__).resolve().parent.parent / "backend" / "data" / "textbooks"
# Class 10 first: its unit map scores 29% agreement against 97% for class 9, and the
# exercise headings this recovers are what fixes it.
MATHS_BOOKS = ("mathematics_10.pdf", "mathematics_9.pdf")

# How a page announces that questions follow. Kept loose because the OCR of these very pages
# is the thing we do not trust: "EXERCISE" survives more often than the questions under it.
_EXERCISE_HEADING = re.compile(
    r"(?i)\b(?:exercise|excercise|exercse|review\s+exercise|miscellaneous)\b"
)
_MCQ_MARKER = re.compile(r"(?i)(?:encircle|tick|choose|multiple\s+choice|\(\s*[abcd]\s*\))")
# A page that opens a set of questions is where the "EXERCISE 8.1" heading sits, and that
# heading is the thing a student's request has to match. The free tier allows roughly 66
# pages a day, so which pages go first decides what works tomorrow rather than next week.
_OPENS_QUESTIONS = re.compile(
    r"(?im)^\s*(?:1\s*[.)]\s+\S|exercise\b|review\s+exercise\b|miscellaneous\b)"
)
# The heading a student's request has to match, as the scanner managed to read it.
_HEADING_SURVIVED = re.compile(r"(?i)\bexercise\s*[-\u2013]?\s*\d{1,2}\.\d(?!\d)")


# What it does: Counts the lines a scan left unreadable.
# Parameters: text (str) - the page as the scanner read it.
# Returns: int.
def damaged_lines(text: str) -> int:
    count = 0
    for line in (text or "").splitlines():
        words = line.split()
        if not words:
            continue
        short = sum(1 for word in words if len(word) <= 2 and not word.isdigit())
        if len(words) >= 4 and short / len(words) > 0.5:
            count += 1
    return count


# What it does: Says whether a page is worth spending a call on.
# Parameters: text (str) - the page as the scanner read it.
# Returns: bool.
#
# An image costs the same whatever its size - measured at 1807 tokens for widths of 1200,
# 800 and 600 alike - so the only way to spend less is to send fewer pages. A page whose
# text is sound and whose heading survived has nothing left to recover, and skipping those
# takes the remaining work from two and a half days to about one.
def worth_a_call(text: str) -> bool:
    if damaged_lines(text) >= 2:
        return True
    return bool(_OPENS_QUESTIONS.search(text or "") and not _HEADING_SURVIVED.search(text or ""))


# What it does: Finds the pages of a book that carry questions.
# Parameters: pdf_name (str), scope (str) - "exercises" or "all"; only_if_needed (bool) -
#             leave out pages the scanner already read cleanly.
# Returns: List[int] - page numbers in order.
def pages_to_read(pdf_name: str, scope: str, only_if_needed: bool = True) -> list:
    pages = load_cache(TEXTBOOKS / pdf_name) or {}
    numbers = sorted(int(n) for n in pages)
    if scope == "all":
        return numbers

    wanted = set()
    opens = set()
    for number in numbers:
        text = pages[str(number)] or ""
        if _EXERCISE_HEADING.search(text) or len(_MCQ_MARKER.findall(text)) >= 4:
            wanted.add(number)
            if _OPENS_QUESTIONS.search(text):
                opens.add(number)
            # An exercise rarely ends where it starts. Take the page after it too, unless
            # that page opens a fresh section of its own.
            if number + 1 in numbers:
                wanted.add(number + 1)

    # Pages that start an exercise go first, because a recovered heading is a whole exercise
    # a student can ask for by name. But a heading with nothing readable under it is no use,
    # so each opening page brings the pages its questions run onto with it, and the exercises
    # are completed one at a time rather than all of them left half-read.
    if only_if_needed:
        wanted = {page for page in wanted if worth_a_call(pages.get(str(page), ""))}
        opens &= wanted

    ordered = []
    for opener in sorted(opens):
        for page in range(opener, opener + 3):
            if page in wanted and page not in ordered:
                ordered.append(page)
    ordered.extend(page for page in sorted(wanted) if page not in ordered)
    return ordered


# What it does: Re-reads one book and stores each page as it arrives.
# Parameters: pdf_name (str), scope (str), limit (Optional[int]), pause (float) - seconds
#             between pages, to stay inside the free tier's rate limit; patient (bool) -
#             wait out the daily allowance rather than stopping when it runs out.
# Returns: Tuple[int, int] - pages read, pages that failed.
def reread_book(
    pdf_name: str,
    *,
    scope: str,
    limit=None,
    pause: float = 20.0,
    patient: bool = False,
    only_if_needed: bool = True,
):
    pdf_path = TEXTBOOKS / pdf_name
    if not pdf_path.exists():
        print(f"  {pdf_name}: not on the shelf, skipping")
        return 0, 0

    already = pages_done(pdf_path)
    targets = [
        p for p in pages_to_read(pdf_name, scope, only_if_needed) if p not in already
    ]
    if limit:
        targets = targets[:limit]

    print(f"\n{pdf_name}: {len(targets)} page(s) to read, {len(already)} already done")
    read = failed = 0
    started = time.time()

    for index, number in enumerate(targets, start=1):
        try:
            text = transcribe_page(pdf_path, number, attempts=5, prompt=MATHS_PROMPT)
        except DailyBudgetSpent as spent:
            if not patient:
                print(
                    f"\n  The day's token allowance is spent after {read} page(s). "
                    "Everything read so far is saved; run this again later to carry on.",
                    flush=True,
                )
                raise
            # The allowance refills as it ages out, so an unattended run waits rather than
            # stopping: the pages left are worth more than the hours.
            wait = max(60.0, min(spent.wait_seconds or 1800.0, 3600.0))
            print(
                f"  allowance spent after {read} page(s); waiting {wait / 60:.0f}m for it "
                "to refill",
                flush=True,
            )
            time.sleep(wait)
            continue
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
    parser.add_argument(
        "--everything",
        action="store_true",
        help="read every exercise page, not only the ones the scanner made a mess of",
    )
    parser.add_argument(
        "--patient",
        action="store_true",
        help="wait for the daily allowance to refill instead of stopping",
    )
    args = parser.parse_args()

    books = args.book or list(MATHS_BOOKS)
    total_read = total_failed = 0
    for pdf_name in books:
        try:
            read, failed = reread_book(
                pdf_name,
                scope=args.scope,
                limit=args.limit,
                pause=args.pause,
                patient=args.patient,
                only_if_needed=not args.everything,
            )
        except DailyBudgetSpent:
            break
        total_read += read
        total_failed += failed

    print(f"\nRead {total_read} page(s). {total_failed} failed.")
    if total_read:
        print("Re-ingest to put them in front of students:")
        print("  python scripts/ingest_textbooks.py")


if __name__ == "__main__":
    main()
