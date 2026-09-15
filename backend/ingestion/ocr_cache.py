"""
Persistent OCR page-text cache for scanned textbook PDFs.

Every page of these textbooks is a scanned image, so ingestion is OCR-bound (~5s/page,
20+ minutes for one book). Caching page text on disk means chunking, unit detection, and
re-embedding can be re-run in seconds instead of re-OCRing the whole book each time.
"""

import hashlib
import io
import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

import fitz
import pytesseract
from PIL import Image

from backend.ingestion.ocr_loader import ensure_tesseract_installed
from backend.ingestion.vision_pages import apply_overlay

_backend_dir = Path(__file__).resolve().parent.parent
_CACHE_DIR = _backend_dir / "data" / "ocr_cache"

# psm 4 (single column) with a 3.5x render beats psm 6 at 2.5x on these scans: it drops the
# decorative margin noise that produced garbage tokens, and it is faster.
DEFAULT_RENDER_SCALE = 3.5
DEFAULT_PSM = 4
DEFAULT_LANG = "eng"

# Pages shorter than this after OCR carry no usable content (blank or image-only plates).
MIN_PAGE_CHARS = 30


# What it does: Reads OCR settings from the environment with tuned defaults.
# Parameters: None (reads OCR_LANG, OCR_PSM, OCR_SCALE from backend/.env).
# Returns: Dict[str, object] - render scale, page segmentation mode, and language string.
def get_ocr_config() -> Dict[str, object]:
    return {
        "lang": os.getenv("OCR_LANG", DEFAULT_LANG).strip() or DEFAULT_LANG,
        "psm": int(os.getenv("OCR_PSM", str(DEFAULT_PSM))),
        "scale": float(os.getenv("OCR_SCALE", str(DEFAULT_RENDER_SCALE))),
    }


# What it does: Builds a stable fingerprint of file identity plus OCR settings.
# Parameters: pdf_path (Path), config (Dict[str, object]).
# Returns: str - short hash used to invalidate the cache when either changes.
def _fingerprint(pdf_path: Path, config: Dict[str, object]) -> str:
    stat = pdf_path.stat()
    raw = f"{pdf_path.name}:{stat.st_size}:{config['lang']}:{config['psm']}:{config['scale']}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


# What it does: Resolves the on-disk cache file path for one PDF.
# Parameters: pdf_path (Path).
# Returns: Path - JSON cache file location.
def cache_path_for(pdf_path: Path) -> Path:
    return _CACHE_DIR / f"{pdf_path.stem}.ocr.json"


# What it does: OCRs a single rendered PDF page (native text layer wins when present).
# Parameters: page (fitz.Page), config (Dict[str, object]).
# Returns: str - extracted page text.
def ocr_page(page, config: Dict[str, object]) -> str:
    native = (page.get_text("text") or "").strip()
    if len(native) >= 200:
        return native

    ensure_tesseract_installed()
    scale = float(config["scale"])
    tess_config = f"--oem 3 --psm {int(config['psm'])} -l {config['lang']}"
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
    image = Image.open(io.BytesIO(pix.tobytes("png")))
    return (pytesseract.image_to_string(image, config=tess_config) or "").strip()


# What it does: Loads the cached page texts for a PDF when the fingerprint still matches.
# Parameters: pdf_path (Path), config (Dict[str, object]).
# Returns: Optional[Dict[str, str]] - page-number-keyed text, or None when no valid cache.
def load_cache(pdf_path: Path, config: Optional[Dict[str, object]] = None) -> Optional[Dict[str, str]]:
    config = config or get_ocr_config()
    path = cache_path_for(pdf_path)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text())
    except Exception:
        return None
    if payload.get("fingerprint") != _fingerprint(pdf_path, config):
        return None
    pages = payload.get("pages")
    return pages if isinstance(pages, dict) else None


# What it does: OCRs every page of a PDF once and stores the text on disk for reuse.
# Parameters: pdf_path (Path), force (bool) - re-OCR even when a valid cache exists;
#             max_pages (Optional[int]) - cap for test runs; verbose (bool) - per-page progress.
# Returns: Dict[str, str] - mapping of 1-based page number (as string) to page text.
def build_cache(
    pdf_path: Path,
    *,
    force: bool = False,
    max_pages: Optional[int] = None,
    verbose: bool = True,
) -> Dict[str, str]:
    config = get_ocr_config()
    if not force:
        cached = load_cache(pdf_path, config)
        if cached and (max_pages is None or len(cached) >= max_pages):
            if verbose:
                print(f"[OCR cache] hit: {pdf_path.name} ({len(cached)} pages)", flush=True)
            return cached

    doc = fitz.open(str(pdf_path))
    total = len(doc)
    limit = min(total, max_pages) if max_pages else total
    pages: Dict[str, str] = {}
    started = time.time()

    try:
        for index in range(limit):
            text = ocr_page(doc[index], config)
            pages[str(index + 1)] = text
            if verbose and (index + 1) % 10 == 0:
                elapsed = time.time() - started
                rate = elapsed / (index + 1)
                remaining = (limit - index - 1) * rate
                print(
                    f"[OCR cache] {pdf_path.name}: {index + 1}/{limit} pages "
                    f"({elapsed / 60:.1f}m elapsed, ~{remaining / 60:.1f}m left)",
                    flush=True,
                )
    finally:
        doc.close()

    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path_for(pdf_path).write_text(
        json.dumps(
            {
                "source_file": pdf_path.name,
                "fingerprint": _fingerprint(pdf_path, config),
                "config": config,
                "total_pages": total,
                "pages": pages,
            },
            ensure_ascii=False,
        )
    )
    if verbose:
        usable = sum(1 for t in pages.values() if len(t) >= MIN_PAGE_CHARS)
        print(
            f"[OCR cache] wrote {len(pages)} pages ({usable} usable) for {pdf_path.name} "
            f"in {(time.time() - started) / 60:.1f} minutes",
            flush=True,
        )
    return pages


# What it does: Returns cached page texts, building the cache when it is missing.
# Parameters: pdf_path (Path), max_pages (Optional[int]), verbose (bool).
# Returns: List[tuple[int, str]] - (page_number, text) pairs in page order, blanks removed.
def get_page_texts(
    pdf_path: Path,
    *,
    max_pages: Optional[int] = None,
    verbose: bool = True,
) -> List[tuple]:
    pages = build_cache(pdf_path, max_pages=max_pages, verbose=verbose)
    # Pages we re-read with a vision model replace the Tesseract text for those pages.
    pages = apply_overlay(pdf_path, pages)
    ordered = sorted(((int(k), v) for k, v in pages.items()), key=lambda item: item[0])
    if max_pages:
        ordered = ordered[:max_pages]
    return [(num, text) for num, text in ordered if len((text or "").strip()) >= MIN_PAGE_CHARS]


# What it does: Reads one extra field stored in a book's cache, such as its contents titles.
# Parameters: pdf_path (Path), key (str).
# Returns: Any - the stored value, or None when absent.
def load_cache_field(pdf_path: Path, key: str):
    path = cache_path_for(pdf_path)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text()).get(key)
    except Exception:
        return None


# What it does: CLI entry point to pre-build OCR caches for every PDF in the textbooks folder.
# Parameters: None (accepts --force on the command line).
# Returns: None.
def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Pre-build OCR text caches for textbook PDFs.")
    parser.add_argument("--force", action="store_true", help="Re-OCR even if a cache exists.")
    parser.add_argument("--pdf", default=None, help="Single PDF filename to process.")
    args = parser.parse_args()

    books_dir = _backend_dir / "data" / "textbooks"
    pdfs = [books_dir / args.pdf] if args.pdf else sorted(books_dir.glob("*.pdf"))
    for pdf in pdfs:
        build_cache(pdf, force=args.force, verbose=True)


if __name__ == "__main__":
    main()
