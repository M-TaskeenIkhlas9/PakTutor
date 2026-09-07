"""
Run once to load textbook files (PDF, .txt, .md) into ChromaDB with subject metadata.
Supports OCR for scanned PDFs and chapter-aware chunking (no cross-chapter splits).
Use TEST_MODE before full 221-page ingestion.
"""

from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

from langchain_core.documents import Document

from backend.ingestion.embedder import (
    add_documents_to_chroma_batched,
    chroma_collection_has_documents,
    get_chroma_db_path,
    get_collection_name,
    reset_chroma_collection,
)
from backend.ingestion.ocr_loader import ensure_tesseract_installed
from backend.ingestion.pdf_loader import load_and_chunk_textbooks
from backend.ingestion.preprocessor import preprocess_documents
from backend.rag import lexical

# --- Test mode: run on first N pages only, print OCR previews, use separate Chroma collection ---
TEST_MODE = False
TEST_PAGES = 5
TEST_COLLECTION_NAME = "paktutor_test"


# What it does: Groups chunked documents by their subject metadata.
# Parameters: documents (List[Document]) - cleaned document chunks from the loader pipeline.
# Returns: Dict[str, List[Document]] - mapping of subject name to document chunks.
def group_documents_by_subject(documents: List[Document]) -> Dict[str, List[Document]]:
    grouped: Dict[str, List[Document]] = defaultdict(list)
    for doc in documents:
        subject = str(doc.metadata.get("subject", "unknown")).lower()
        grouped[subject].append(doc)
    return dict(grouped)


# What it does: Resolves Chroma collection name for this run (test vs production).
# Parameters: test_mode (bool) - whether TEST_MODE is active.
# Returns: str - collection name.
def _active_collection_name(test_mode: bool) -> str:
    if test_mode:
        return TEST_COLLECTION_NAME
    return get_collection_name()


# What it does: Ingests textbook PDFs/text into ChromaDB; supports test mode and --force rebuild.
# Parameters: textbooks_dir (Optional[Path]), force (bool), test_mode (Optional[bool]), test_pages (Optional[int]).
# Returns: int - total number of chunks embedded in this run.
def ingest_textbooks(
    textbooks_dir: Optional[Path] = None,
    force: bool = False,
    test_mode: Optional[bool] = None,
    test_pages: Optional[int] = None,
) -> int:
    use_test = TEST_MODE if test_mode is None else test_mode
    pages_cap = TEST_PAGES if test_pages is None else test_pages
    collection = _active_collection_name(use_test)

    try:
        if force or use_test:
            reset_chroma_collection(collection_name=collection)
        elif chroma_collection_has_documents(collection_name=collection):
            print(f"Collection '{collection}' already has documents. Skipping re-embedding.")
            print("Use --force to rebuild, or set TEST_MODE = False for production ingest.")
            return 0
    except Exception as exc:
        raise RuntimeError(f"Failed while checking existing Chroma collection: {exc}") from exc

    td = (textbooks_dir or (Path(__file__).resolve().parent.parent / "backend" / "data" / "textbooks")).resolve()
    print(f"[PakTutor ingest] reading textbooks from: {td}")
    if use_test:
        print(
            f"[PakTutor ingest] *** TEST MODE *** first {pages_cap} page(s) per PDF | "
            f"collection={collection!r} (production collection untouched)",
            flush=True,
        )
    print(
        f"[PakTutor ingest] Chroma persist path: {get_chroma_db_path()} | collection: {collection}",
        flush=True,
    )

    pdf_count = len(list(td.glob("*.pdf")))
    if pdf_count:
        ensure_tesseract_installed()

    try:
        chunks, load_warnings = load_and_chunk_textbooks(
            textbooks_dir=textbooks_dir,
            max_pdf_pages=pages_cap if use_test else None,
            verbose_ocr=use_test,
            pdf_only=True,
        )
        for line in load_warnings:
            print(f"Skipped: {line}")
        cleaned_chunks = preprocess_documents(chunks)
    except Exception as exc:
        raise RuntimeError(f"Failed while loading/preprocessing textbooks: {exc}") from exc

    print(f"\n[PakTutor ingest] chunks created after preprocessing: {len(cleaned_chunks)}", flush=True)
    type_counts: Dict[str, int] = defaultdict(int)
    # Units restart at 1 in every book, so summarize per book rather than in one merged list.
    per_book: Dict[str, Dict[str, object]] = {}
    for doc in cleaned_chunks:
        meta = doc.metadata
        book = str(meta.get("source_file", "unknown"))
        entry = per_book.setdefault(book, {"chunks": 0, "grade": meta.get("grade"), "units": set(), "mcq": 0})
        entry["chunks"] += 1
        if meta.get("chapter") is not None:
            entry["units"].add(int(meta["chapter"]))
        ctype = str(meta.get("content_type", "unknown"))
        if ctype == "mcq":
            entry["mcq"] += 1
        type_counts[ctype] += 1

    print("[PakTutor ingest] per book:", flush=True)
    for book, entry in sorted(per_book.items()):
        units = sorted(u for u in entry["units"] if u > 0)
        span = f"1-{max(units)}" if units else "none"
        print(
            f"    {book:<20} class {entry['grade'] or '?':<3} "
            f"{entry['chunks']:>5} chunks | units {span} ({len(units)}) | {entry['mcq']} MCQ",
            flush=True,
        )
    print(f"[PakTutor ingest] content types: {dict(type_counts)}", flush=True)

    if not cleaned_chunks:
        detail = (
            "No textbook chunks passed preprocessing. "
            "Check OCR output above — pages should show hundreds of characters, not only watermarks."
        )
        if load_warnings:
            detail += f"\n\nLoader messages:\n" + "\n".join(load_warnings)
        raise RuntimeError(detail)

    grouped = group_documents_by_subject(cleaned_chunks)
    print(
        f"\nEmbedding {len(cleaned_chunks):,} chunks into ChromaDB collection '{collection}'...",
        flush=True,
    )
    try:
        add_documents_to_chroma_batched(
            cleaned_chunks,
            batch_size=100,
            collection_name=collection,
        )
    except Exception as exc:
        raise RuntimeError(f"Failed embedding textbooks into Chroma: {exc}") from exc

    # The keyword index mirrors the vector store; drop the cached copy after a rebuild.
    lexical.invalidate_index()

    print(
        f"\n✅ SUCCESS: {len(cleaned_chunks)} chunk(s) stored in '{collection}' at {get_chroma_db_path()}",
        flush=True,
    )
    if use_test:
        print(
            "\nIf OCR previews look correct, set TEST_MODE = False at the top of this script "
            "and run again with --force for full ingestion (~15–30+ minutes).",
            flush=True,
        )
    total = len(cleaned_chunks)
    for subject, subject_docs in sorted(grouped.items(), key=lambda x: x[0]):
        count = len(subject_docs)
        if count:
            print(f"Indexed {subject.capitalize()}: {count:,} chunks")
    print(f"Total chunks embedded: {total:,}")
    return total


# What it does: Executes the one-time textbook ingestion script from the command line.
# Parameters: None (supports --force; honors TEST_MODE / TEST_PAGES at top of file).
# Returns: None.
def main() -> None:
    import argparse
    import sys

    try:
        parser = argparse.ArgumentParser(description="Embed textbook PDFs into ChromaDB (OCR for scans).")
        parser.add_argument(
            "--force",
            action="store_true",
            help="Delete the target Chroma collection and re-embed.",
        )
        args = parser.parse_args()

        backend_root = Path(__file__).resolve().parent.parent / "backend"
        textbooks_dir = backend_root / "data" / "textbooks"
        ingest_textbooks(textbooks_dir=textbooks_dir, force=args.force or TEST_MODE)
    except Exception as exc:
        print(f"Ingestion failed: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
