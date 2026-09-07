"""
Re-read the pages students quote from, using a vision model instead of Tesseract.

Theory pages survive imperfect OCR because retrieval only needs the gist. Exercise pages do
not: a numerical with a mangled exponent, or an MCQ with a missing option, is worse than
useless. This pass rewrites those pages in the OCR cache, then ingestion picks them up.

Run from the project root:
  PYTHONPATH=. backend/.venv/bin/python scripts/enhance_exercise_pages.py
  PYTHONPATH=. backend/.venv/bin/python scripts/enhance_exercise_pages.py --types numericals
"""

import argparse
import json
import time
from pathlib import Path
from typing import Dict, List

from backend.ingestion.chapter_ingest import detect_content_type
from backend.ingestion.ocr_cache import cache_path_for
from backend.ingestion.vision_ocr import transcribe_page

_BOOKS = Path(__file__).resolve().parent.parent / "backend" / "data" / "textbooks"
DEFAULT_TYPES = ("numericals", "mcq", "short_questions")


# What it does: Finds the pages of one book whose content type is worth re-reading.
# Parameters: pages (Dict[str, str]), types (tuple).
# Returns: List[int] - page numbers, ascending.
def pages_to_enhance(pages: Dict[str, str], types: tuple) -> List[int]:
    wanted: List[int] = []
    for key in sorted(pages, key=int):
        text = pages[key] or ""
        if len(text) < 60:
            continue
        if detect_content_type(text) in types:
            wanted.append(int(key))
    return wanted


# What it does: Re-reads and rewrites the chosen pages of one book, saving as it goes.
# Parameters: pdf (Path), types (tuple), force (bool), limit (int).
# Returns: int - how many pages were replaced.
def enhance_book(pdf: Path, types: tuple, force: bool, limit: int) -> int:
    cache_file = cache_path_for(pdf)
    if not cache_file.exists():
        print(f"  {pdf.name}: no OCR cache, run the OCR step first")
        return 0

    payload = json.loads(cache_file.read_text())
    pages = payload.get("pages", {})
    done = set(payload.get("vision_pages", []))

    targets = pages_to_enhance(pages, types)
    if not force:
        targets = [p for p in targets if p not in done]
    if limit:
        targets = targets[:limit]

    print(f"  {pdf.name}: {len(targets)} page(s) to re-read", flush=True)
    replaced = 0
    for index, page in enumerate(targets, start=1):
        started = time.time()
        text = transcribe_page(pdf, page)
        if not text:
            print(f"    p{page}: failed, keeping the scanned text", flush=True)
            continue
        pages[str(page)] = text
        done.add(page)
        replaced += 1
        payload["pages"] = pages
        payload["vision_pages"] = sorted(done)
        cache_file.write_text(json.dumps(payload, ensure_ascii=False))
        print(f"    p{page}: {len(text)} chars in {time.time() - started:.1f}s ({index}/{len(targets)})", flush=True)
    return replaced


# What it does: Command line entry point across every textbook.
# Parameters: None.
# Returns: None.
def main() -> None:
    parser = argparse.ArgumentParser(description="Re-read exercise pages with a vision model.")
    parser.add_argument("--types", default=",".join(DEFAULT_TYPES),
                        help="Comma separated content types to re-read.")
    parser.add_argument("--book", default=None, help="Single PDF filename.")
    parser.add_argument("--force", action="store_true", help="Re-read pages already done.")
    parser.add_argument("--limit", type=int, default=0, help="Cap pages per book (0 = all).")
    args = parser.parse_args()

    types = tuple(t.strip() for t in args.types.split(",") if t.strip())
    books = [_BOOKS / args.book] if args.book else sorted(_BOOKS.glob("*.pdf"))

    total = 0
    for pdf in books:
        total += enhance_book(pdf, types, args.force, args.limit)
    print(f"\nRe-read {total} page(s). Now run: scripts/ingest_textbooks.py --force")


if __name__ == "__main__":
    main()
