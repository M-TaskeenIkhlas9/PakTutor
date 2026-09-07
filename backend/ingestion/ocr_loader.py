"""
OCR-based text extraction for scanned textbook PDF pages (PyMuPDF + Tesseract).
"""

import io
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import shutil

import fitz
import pytesseract
from PIL import Image

from langchain_core.documents import Document

# Minimum native PDF text length before we fall back to OCR for a page.
_NATIVE_TEXT_MIN_CHARS = 50
# Skip pages with less than this after OCR/cleaning.
_MIN_PAGE_CHARS = 30
# Render scale (~180 DPI) for OCR quality.
_OCR_MATRIX = fitz.Matrix(2.5, 2.5)
_TESSERACT_CONFIG = r"--oem 3 --psm 6 -l eng+urd"

# Stricter than loose "a)" markers (OCR noise often false-positives MCQ pages).
_MCQ_OPTION_PATTERN = re.compile(
    r"(?:^|\n)\s*(?:\(?[A-Da-d][\.\)]\s|\d+[\.\)]\s.*\n\s*(?:\(?[A-Da-d][\.\)]))",
    re.MULTILINE,
)


# What it does: Locates the Tesseract binary and configures pytesseract to use it.
# Parameters: None.
# Returns: str - absolute path to the tesseract executable.
def _resolve_tesseract_binary() -> str:
    env_path = os.getenv("TESSERACT_CMD", "").strip()
    if env_path and Path(env_path).is_file():
        return env_path
    for candidate in (
        shutil.which("tesseract"),
        "/usr/bin/tesseract",
        "/usr/local/bin/tesseract",
        "/snap/bin/tesseract",
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError(
        "Tesseract OCR is not installed or not on PATH. Run:\n"
        "  sudo apt-get install -y tesseract-ocr tesseract-ocr-urd\n"
        "Or set TESSERACT_CMD=/full/path/to/tesseract in backend/.env\n"
        "Then re-run: PYTHONPATH=. backend/.venv/bin/python scripts/ingest_textbooks.py --force"
    )


# What it does: Verifies the Tesseract binary is available before OCR ingestion runs.
# Parameters: None.
# Returns: None (raises RuntimeError with install instructions if missing).
def ensure_tesseract_installed() -> None:
    binary = _resolve_tesseract_binary()
    pytesseract.pytesseract.tesseract_cmd = binary


# What it does: Renders a PDF page to an image and runs Tesseract OCR (English + Urdu).
# Parameters: page (fitz.Page) - PDF page object.
# Returns: str - extracted text stripped of leading/trailing whitespace.
def extract_text_from_page_ocr(page: Any) -> str:
    ensure_tesseract_installed()
    try:
        pix = page.get_pixmap(matrix=_OCR_MATRIX)
        img_bytes = pix.tobytes("png")
        img = Image.open(io.BytesIO(img_bytes))
        text = pytesseract.image_to_string(img, config=_TESSERACT_CONFIG)
        return (text or "").strip()
    except Exception as exc:
        raise RuntimeError(f"OCR failed on page {page.number + 1}: {exc}") from exc


# What it does: Heuristic check whether page text looks like multiple-choice questions.
# Parameters: text (str) - page or chunk text.
# Returns: bool - True when MCQ-style markers are present.
def is_mcq_text(text: str) -> bool:
    """True when page text looks like real MCQs (A/B/C/D options), not random OCR artifacts."""
    if not text or len(text) < 40:
        return False
    lowered = text.lower()
    if "multiple choice" in lowered or "objective type" in lowered:
        return True
    option_hits = len(re.findall(r"(?:^|\n)\s*\(?[A-Da-d][\.\)]\s", text, flags=re.MULTILINE))
    return option_hits >= 3


# What it does: Tries to read a chapter number only from clear chapter headings on this page (not sticky across pages).
# Parameters: text (str) - page text.
# Returns: Optional[int] - chapter number if found.
def infer_chapter_from_text(text: str) -> Optional[int]:
    if not text:
        return None
    patterns = (
        r"(?m)^\s*CHAPTER\s*(\d+)\b",
        r"(?m)^\s*Chapter\s*(\d+)\b",
        r"\bCHAPTER\s*(\d+)\s*[:\.\-]",
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


# What it does: Tries to read a unit number from unit headings (Pakistani textbooks use Unit 1, Unit 8, etc.).
# Parameters: text (str) - page text.
# Returns: Optional[int] - unit number if found.
def infer_unit_from_text(text: str) -> Optional[int]:
    if not text:
        return None
    patterns = (
        r"(?m)^\s*UNIT\s*(\d+)\b",
        r"(?m)^\s*Unit\s*(\d+)\b",
        r"\bUNIT\s*(\d+)\s*[:\.\-]",
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


# What it does: Builds metadata dict for one textbook chunk including optional MCQ/chapter/unit tags.
# Parameters: subject, source_file, page_number, total_pages, text, chapter (Optional[int]), unit (Optional[int]).
# Returns: Dict[str, Any] - Chroma-safe metadata.
def build_page_metadata(
    subject: str,
    source_file: str,
    page_number: int,
    total_pages: int,
    text: str,
    chapter: Optional[int] = None,
    unit: Optional[int] = None,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {
        "subject": subject,
        "source_file": source_file,
        "page_number": page_number,
        "total_pages": total_pages,
        "content_type": "mcq" if is_mcq_text(text) else "text",
    }
    if chapter is not None:
        meta["chapter"] = chapter
    if unit is not None:
        meta["unit"] = unit
    return meta


# What it does: Loads one PDF via native text or OCR, returning one Document per non-empty page.
# Parameters: pdf_path (Path), subject (str), max_pages (Optional[int]) - cap pages processed, verbose_ocr (bool) - print OCR preview per page.
# Returns: Tuple[List[Document], Dict[str, int]] - page documents and stats (ocr_pages, native_pages, skipped).
def load_pdf_pages_with_ocr(
    pdf_path: Path,
    subject: str,
    *,
    max_pages: Optional[int] = None,
    verbose_ocr: bool = False,
) -> Tuple[List[Document], Dict[str, int]]:
    stats = {"ocr_pages": 0, "native_pages": 0, "skipped": 0}
    pages_out: List[Document] = []
    source_file = pdf_path.name

    try:
        doc = fitz.open(str(pdf_path))
    except Exception as exc:
        raise RuntimeError(f"Failed to open PDF {pdf_path.name}: {exc}") from exc

    total_pages = len(doc)
    pages_to_process = min(total_pages, max_pages) if max_pages is not None else total_pages
    unit_hint: Optional[int] = None

    if verbose_ocr:
        cap = f"first {pages_to_process}" if max_pages else "all"
        print(f"\n--- OCR preview: {source_file} ({cap} of {total_pages} pages) ---", flush=True)

    try:
        for page_num in range(pages_to_process):
            page = doc[page_num]
            text = (page.get_text("text") or "").strip()
            method = "native"

            if len(text) < _NATIVE_TEXT_MIN_CHARS:
                text = extract_text_from_page_ocr(page)
                method = "ocr"
                stats["ocr_pages"] += 1
            else:
                stats["native_pages"] += 1

            if verbose_ocr:
                preview = text[:500].replace("\n", " ")
                print(
                    f"\nPage {page_num + 1}/{total_pages} [{method}] len={len(text)}:\n{preview}",
                    flush=True,
                )
                if len(text) > 500:
                    print("  ... (truncated)", flush=True)

            if len(text) < _MIN_PAGE_CHARS:
                stats["skipped"] += 1
                if verbose_ocr:
                    print(f"  -> skipped (too short: {len(text)} chars)", flush=True)
                continue

            detected_unit = infer_unit_from_text(text)
            if detected_unit is not None:
                unit_hint = detected_unit
            chapter_for_page = infer_chapter_from_text(text)

            pages_out.append(
                Document(
                    page_content=text,
                    metadata=build_page_metadata(
                        subject=subject,
                        source_file=source_file,
                        page_number=page_num + 1,
                        total_pages=total_pages,
                        text=text,
                        chapter=chapter_for_page,
                        unit=unit_hint,
                    ),
                )
            )
    finally:
        doc.close()

    return pages_out, stats
