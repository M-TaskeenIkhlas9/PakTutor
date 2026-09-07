"""
Read each book's contents page with the vision model and keep its unit titles.

Unit titles are otherwise guessed from running headers, which works for most books but leaves
mathematics 10 with one readable title out of nine, because its contents page and headers scan
badly. The book prints the list we want on one page; reading that page properly is cheaper and
more accurate than guessing.

Run:  PYTHONPATH=. backend/.venv/bin/python scripts/read_contents_pages.py
"""

import argparse
import json
import re
from pathlib import Path
from typing import Dict, Optional

from backend.ingestion.ocr_cache import cache_path_for
from backend.ingestion.vision_ocr import transcribe_page

_BOOKS = Path(__file__).resolve().parent.parent / "backend" / "data" / "textbooks"
# "1. Quadratic Equations 12", "Unit 3 Dynamics ..... 61"
_ENTRY = re.compile(
    r"^\s*(?:unit\s*)?(\d{1,2})[\.\)]?\s+([A-Za-z][A-Za-z ,'&/\-]{4,60}?)\s*(?:[.\s]{2,}\d{1,3})?\s*$",
    re.IGNORECASE | re.MULTILINE,
)


# What it does: Finds the page that prints the book's contents.
# Parameters: pages (Dict[str, str]), search_limit (int).
# Returns: Optional[int] - page number, or None.
def find_contents_page(pages: Dict[str, str], search_limit: int = 14) -> Optional[int]:
    best, best_score = None, 0
    for key in sorted(pages, key=int)[:search_limit]:
        text = (pages[key] or "").lower()
        score = text.count("contents") * 3 + len(re.findall(r"\b\d{1,2}\s+[a-z]", text))
        if "table of contents" in text:
            score += 10
        if score > best_score:
            best, best_score = int(key), score
    return best if best_score >= 6 else None


# What it does: Reads unit numbers and titles out of a contents transcription.
# Parameters: text (str).
# Returns: Dict[int, str].
def parse_contents(text: str) -> Dict[int, str]:
    titles: Dict[int, str] = {}
    for match in _ENTRY.finditer(text or ""):
        unit = int(match.group(1))
        title = " ".join(match.group(2).split()).strip(" .-")
        skip = ("answers", "preface", "contents", "index", "glossary", "acknowledge")
        if 1 <= unit <= 30 and len(title) >= 5 and title.lower() not in skip:
            titles.setdefault(unit, title.title())
    return titles


# What it does: Reads one book's contents page and stores the titles in its OCR cache.
# Parameters: pdf (Path), force (bool).
# Returns: int - how many titles were stored.
def read_book(pdf: Path, force: bool) -> int:
    cache_file = cache_path_for(pdf)
    if not cache_file.exists():
        print(f"  {pdf.name}: no OCR cache yet")
        return 0

    payload = json.loads(cache_file.read_text())
    if payload.get("contents_titles") and not force:
        print(f"  {pdf.name}: already has {len(payload['contents_titles'])} titles")
        return 0

    page = find_contents_page(payload.get("pages", {}))
    if page is None:
        print(f"  {pdf.name}: no contents page found")
        return 0

    text = transcribe_page(pdf, page)
    if not text:
        print(f"  {pdf.name}: contents page could not be read")
        return 0

    titles = parse_contents(text)
    if not titles:
        print(f"  {pdf.name}: contents page read but no unit lines matched")
        return 0

    payload["contents_titles"] = {str(k): v for k, v in sorted(titles.items())}
    payload["contents_page"] = page
    cache_file.write_text(json.dumps(payload, ensure_ascii=False))
    print(f"  {pdf.name}: page {page} → {len(titles)} titles: {list(titles.items())[:3]}")
    return len(titles)


# What it does: Command line entry point across every textbook.
# Parameters: None.
# Returns: None.
def main() -> None:
    parser = argparse.ArgumentParser(description="Read contents pages for unit titles.")
    parser.add_argument("--book", default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    books = [_BOOKS / args.book] if args.book else sorted(_BOOKS.glob("*.pdf"))
    total = sum(read_book(pdf, args.force) for pdf in books)
    print(f"\nStored {total} unit titles. Re-run ingestion to use them.")


if __name__ == "__main__":
    main()
