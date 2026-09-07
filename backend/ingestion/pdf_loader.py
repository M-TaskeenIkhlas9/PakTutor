"""
Load Pakistani FSc/Matric textbook material (PDF, .txt, .md), attach metadata, and split into chunks for RAG.
"""

import re
from pathlib import Path
from typing import List, Optional, Tuple

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

from backend.ingestion.chapter_ingest import ingest_pdf_chapter_aware
from backend.ingestion.preprocessor import clean_text


# Maps known textbook filenames (or stems) to API subject slugs used elsewhere in PakTutor.
_FILENAME_SUBJECT_MAP = {
    "physics_fsc1": "physics",
    "chemistry_fsc1": "chemistry",
    "biology_fsc1": "biology",
    "math_fsc1": "mathematics",
}

def resolve_textbooks_dir(textbooks_dir: Optional[Path] = None) -> Path:
    """
    Resolves the absolute path to the folder that holds textbook PDFs (default: backend/data/textbooks).
    Takes an optional Path to override the default directory.
    Returns a resolved Path pointing at the textbooks folder.
    """
    if textbooks_dir is not None:
        return Path(textbooks_dir).resolve()
    backend_root = Path(__file__).resolve().parent.parent
    return (backend_root / "data" / "textbooks").resolve()


def infer_subject_from_filename(file_path: Path) -> str:
    """
    Infers the subject slug (physics, chemistry, biology, mathematics) from a textbook filename.
    Takes a Path to the file (any extension).
    Returns the subject string; falls back to the stem lowercased if no known mapping matches.
    """
    stem = file_path.stem.lower()
    for prefix, subject in _FILENAME_SUBJECT_MAP.items():
        if stem == prefix or stem.startswith(prefix):
            return subject
    name = stem
    if "physics" in name:
        return "physics"
    if "chem" in name:
        return "chemistry"
    if "bio" in name:
        return "biology"
    if "math" in name:
        return "mathematics"
    return stem.replace(" ", "_")


def infer_grade_from_filename(file_path: Path) -> Optional[int]:
    """
    Reads the class/grade number from a textbook filename such as physics_10.pdf or biology_9.pdf.
    Takes a Path to the file.
    Returns the grade as an int (9 or 10 for SSC), or None when the filename carries no grade.

    Grade matters because both classes use the same unit numbering: "Unit 4" means turning
    effect of forces in grade 9 physics and something else entirely in grade 10.
    """
    stem = file_path.stem.lower()
    match = re.search(r"(?:^|[_\-\s])(?:grade|class|g)?[_\-\s]?(9|10|11|12)(?:$|[_\-\s])", stem)
    if match:
        return int(match.group(1))
    return None


def _build_text_splitter() -> RecursiveCharacterTextSplitter:
    """
    Builds the RecursiveCharacterTextSplitter used for all textbook chunks per project spec.
    Takes no parameters.
    Returns a configured RecursiveCharacterTextSplitter instance.
    """
    return RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=100,
        separators=["\n\n", "\n", ".", " "],
    )


def chunk_documents(documents: List[Document]) -> List[Document]:
    """
    Splits a list of Documents into smaller chunks while preserving metadata on each chunk.
    Takes a list of LangChain Document objects.
    Returns a new list of chunked Document objects.
    """
    splitter = _build_text_splitter()
    try:
        return splitter.split_documents(documents)
    except Exception as exc:
        raise RuntimeError(f"Failed to split documents: {exc}") from exc


# What it does: Splits page documents into chunks; MCQ pages stay as one chunk when possible.
# Parameters: pages (List[Document]) - one document per PDF page.
# Returns: List[Document] - chunked documents with metadata preserved.
def chunk_pdf_pages(pages: List[Document]) -> List[Document]:
    standard_splitter = _build_text_splitter()
    mcq_splitter = RecursiveCharacterTextSplitter(
        chunk_size=6000,
        chunk_overlap=0,
        separators=["\n\n", "\n"],
    )
    out: List[Document] = []
    for page_doc in pages:
        if page_doc.metadata.get("content_type") == "mcq":
            chunks = mcq_splitter.split_documents([page_doc])
        else:
            chunks = standard_splitter.split_documents([page_doc])
        for chunk in chunks:
            chunk.metadata.update(page_doc.metadata)
        out.extend(chunks)
    return out


def load_pdf_as_page_documents(
    pdf_path: Path,
    subject: str,
    *,
    max_pages: Optional[int] = None,
    verbose_ocr: bool = False,
) -> List[Document]:
    """
    Loads one PDF with chapter-aware chunking (no cross-chapter splits).
    Returns Document chunks with chapter, content_type, page_start/page_end metadata.
    """
    chunks, stats = ingest_pdf_chapter_aware(
        pdf_path,
        subject,
        grade=infer_grade_from_filename(pdf_path),
        max_pages=max_pages,
        verbose=verbose_ocr,
    )
    if not chunks:
        raise RuntimeError(
            f"No text extracted from {pdf_path.name} after OCR "
            f"(skipped {stats.get('skipped', 0)} empty pages). "
            "Install: sudo apt-get install tesseract-ocr tesseract-ocr-urd"
        )
    print(
        f"  {pdf_path.name}: {len(chunks)} chunks from {stats.get('pages_with_text', 0)} pages | "
        f"units detected={stats.get('units_detected', 0)} | "
        f"MCQ pages={stats.get('mcq_pages', 0)}, MCQ questions={stats.get('mcq_chunks', 0)}",
        flush=True,
    )
    return chunks


# What it does: Loads a UTF-8 text or markdown file, chunks it, and assigns synthetic page numbers per chunk.
# Parameters: file_path (Path), subject (str) - path and subject slug for metadata.
# Returns: List[Document] - chunked documents with subject, source_file, and page_number (chunk index).
def load_text_file_chunked(file_path: Path, subject: str) -> List[Document]:
    try:
        raw = file_path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        raise RuntimeError(f"Failed to read text file {file_path.name}: {exc}") from exc
    if not clean_text(raw).strip():
        raise RuntimeError(f"No usable text in {file_path.name} after cleaning.")
    base = Document(
        page_content=raw,
        metadata={
            "subject": subject,
            "source_file": file_path.name,
            "page_number": 1,
        },
    )
    chunks = chunk_documents([base])
    for idx, chunk in enumerate(chunks, start=1):
        chunk.metadata["subject"] = subject
        chunk.metadata["source_file"] = file_path.name
        chunk.metadata["page_number"] = idx
    return chunks


def load_and_chunk_textbooks(
    textbooks_dir: Optional[Path] = None,
    *,
    max_pdf_pages: Optional[int] = None,
    verbose_ocr: bool = False,
    pdf_only: bool = False,
) -> Tuple[List[Document], List[str]]:
    """
    Discovers PDF, .txt, and .md files under the textbooks directory, loads each, and returns chunked Documents.
    Files that fail validation (e.g. scanned PDFs) are skipped and reported in the warnings list instead of
    aborting the whole run, so searchable materials can still be ingested alongside bad scans.

    Takes an optional Path to the textbooks folder (defaults to backend/data/textbooks).
    Returns (combined chunks, list of human-readable warning strings for skipped/failed files).
    """
    root = resolve_textbooks_dir(textbooks_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Textbooks directory not found: {root}")

    paths = sorted(
        set(root.glob("*.pdf")) | set(root.glob("*.txt")) | set(root.glob("*.md")),
        key=lambda p: (p.suffix.lower(), p.name.lower()),
    )
    if not paths:
        return [], []

    all_chunks: List[Document] = []
    warnings: List[str] = []
    for path in paths:
        try:
            subject = infer_subject_from_filename(path)
            suffix = path.suffix.lower()
            if suffix == ".pdf":
                all_chunks.extend(
                    load_pdf_as_page_documents(
                        path, subject, max_pages=max_pdf_pages, verbose_ocr=verbose_ocr
                    )
                )
            elif suffix in (".txt", ".md"):
                if pdf_only:
                    continue
                all_chunks.extend(load_text_file_chunked(path, subject))
            else:
                continue
        except Exception as exc:
            warnings.append(f"{path.name}: {exc}")

    return all_chunks, warnings
