"""
Pages we re-read with a vision model, kept apart from the Tesseract cache.

Tesseract ranks near the bottom of every benchmark for mathematical notation, and it shows:
a maths exercise page comes back as "® Wf ww Wo Gi Qf". A vision model reads the same page
cleanly. Those re-reads cost time and API calls, so they are stored here rather than inside
the OCR cache: the OCR cache is keyed by a fingerprint of the OCR settings and is thrown away
whenever those change, and hours of vision work should not go with it.

Anything stored here wins over the OCR text for that page.
"""

import json
from pathlib import Path
from typing import Dict, Optional

_backend_dir = Path(__file__).resolve().parent.parent
_OVERLAY_DIR = _backend_dir / "data" / "vision_pages"


# What it does: Gives the overlay file for one book.
# Parameters: pdf_path (Path) - the book, used for its name only.
# Returns: Path.
def overlay_path_for(pdf_path: Path) -> Path:
    return _OVERLAY_DIR / f"{Path(pdf_path).stem}.json"


# What it does: Reads every vision-read page of a book.
# Parameters: pdf_path (Path).
# Returns: Dict[str, str] - 1-based page number as a string, to page text. Empty when none.
def load_overlay(pdf_path: Path) -> Dict[str, str]:
    path = overlay_path_for(pdf_path)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text())
    except Exception:
        return {}
    pages = payload.get("pages")
    return pages if isinstance(pages, dict) else {}


# What it does: Stores one re-read page, keeping everything already stored for that book.
# Parameters: pdf_path (Path), page_number (int), text (str), prompt_kind (str) - which
#             instructions produced it, recorded so a later pass can tell them apart.
# Returns: None.
def save_page(pdf_path: Path, page_number: int, text: str, *, prompt_kind: str = "maths") -> None:
    path = overlay_path_for(pdf_path)
    payload = {"source_file": Path(pdf_path).name, "pages": {}, "prompt_kind": {}}
    if path.exists():
        try:
            payload = json.loads(path.read_text())
        except Exception:
            pass
    payload.setdefault("pages", {})[str(page_number)] = text
    payload.setdefault("prompt_kind", {})[str(page_number)] = prompt_kind
    payload["source_file"] = Path(pdf_path).name
    _OVERLAY_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1))


# What it does: Lays the vision re-reads over a book's OCR text.
# Parameters: pdf_path (Path), pages (Dict[str, str]) - the OCR text, page number to text.
# Returns: Dict[str, str] - the same mapping with re-read pages substituted in.
def apply_overlay(pdf_path: Path, pages: Dict[str, str]) -> Dict[str, str]:
    overlay = load_overlay(pdf_path)
    if not overlay:
        return pages
    merged = dict(pages)
    for number, text in overlay.items():
        if (text or "").strip():
            merged[number] = text
    return merged


# What it does: Says which pages of a book have already been re-read, so a run can resume.
# Parameters: pdf_path (Path).
# Returns: set[int].
def pages_done(pdf_path: Path) -> set:
    return {int(n) for n, text in load_overlay(pdf_path).items() if (text or "").strip()}


# What it does: Reads one page's vision text, when there is one.
# Parameters: pdf_path (Path), page_number (int).
# Returns: Optional[str].
def page_text(pdf_path: Path, page_number: int) -> Optional[str]:
    return load_overlay(pdf_path).get(str(page_number)) or None
