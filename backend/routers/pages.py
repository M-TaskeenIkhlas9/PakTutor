"""
Serve the actual page image behind an answer.

The textbooks are scans, so every diagram, ray path, circuit and graph a student needs is
already in the PDF as a picture. Rendering the cited page and showing it under the answer
gives real textbook visuals with no image generation and no cost.
"""

import hashlib
import io
import re
from pathlib import Path

import fitz
from PIL import Image
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

router = APIRouter()

_BOOKS_DIR = Path(__file__).resolve().parent.parent / "data" / "textbooks"
_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "page_images"
# Students are on mobile data, so pages ship as JPEG sized to the screen that asked for it.
# A 900px-wide page is readable on a phone and lands around 120 KB; full width is for zoom.
_DEFAULT_WIDTH = 900
_MAX_WIDTH = 1600
_JPEG_QUALITY = 72
_SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+\.pdf$")


# What it does: Resolves a requested book name to a file inside the textbooks folder.
# Parameters: source_file (str) - file name as stored in chunk metadata.
# Returns: Path - the PDF path.
def _resolve_book(source_file: str) -> Path:
    if not _SAFE_NAME.match(source_file or ""):
        raise HTTPException(status_code=400, detail="Invalid book name.")
    path = (_BOOKS_DIR / source_file).resolve()
    # Never serve anything outside the textbooks folder, whatever the client sends.
    if not str(path).startswith(str(_BOOKS_DIR.resolve())) or not path.is_file():
        raise HTTPException(status_code=404, detail=f"Book not found: {source_file}")
    return path


# What it does: Renders one page to a compressed JPEG once and reuses the file afterwards.
# Parameters: source_file (str), page (int), width (int) - target pixel width.
# Returns: Path - the cached JPEG.
def render_page_image(source_file: str, page: int, width: int = _DEFAULT_WIDTH) -> Path:
    book = _resolve_book(source_file)
    width = max(320, min(int(width), _MAX_WIDTH))
    key = hashlib.sha256(f"{book.name}:{page}:{width}:{_JPEG_QUALITY}".encode()).hexdigest()[:16]
    out = _CACHE_DIR / f"{book.stem}-p{page}-w{width}-{key}.jpg"
    if out.exists():
        return out

    try:
        doc = fitz.open(str(book))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not open {source_file}: {exc}") from exc

    try:
        if not 1 <= page <= len(doc):
            raise HTTPException(status_code=404, detail=f"Page {page} is outside {source_file}.")
        page_obj = doc[page - 1]
        scale = width / max(page_obj.rect.width, 1)
        pixmap = page_obj.get_pixmap(matrix=fitz.Matrix(scale, scale))
        image = Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("RGB")
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        image.save(out, format="JPEG", quality=_JPEG_QUALITY, optimize=True, progressive=True)
    finally:
        doc.close()
    return out


# What it does: Returns the rendered image of one textbook page.
# Parameters: source_file (str), page (int).
# Returns: FileResponse - PNG of that page, cached on disk and in the browser.
@router.get("")
def get_page_image(
    source_file: str = Query(..., description="Book file name, e.g. physics_9.pdf"),
    page: int = Query(..., ge=1, le=2000),
    width: int = Query(default=_DEFAULT_WIDTH, ge=320, le=_MAX_WIDTH),
) -> FileResponse:
    path = render_page_image(source_file, page, width)
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=604800"},
    )
