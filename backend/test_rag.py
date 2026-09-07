"""
Smoke test the retrieval pipeline after ingestion.

Run from the project root:
  PYTHONPATH=. backend/.venv/bin/python backend/test_rag.py
"""

from backend.ingestion.embedder import (
    check_embedding_model_matches,
    chroma_collection_has_documents,
    get_index_summary,
)
from backend.rag.query_parser import parse_query
from backend.rag.retriever import retrieve_relevant_chunks

_QUERIES = (
    ("Unit 1 MCQ answers", "physics", 9),
    ("Unit 4 exercise MCQs", "physics", 9),
    ("What is terminal velocity?", "physics", 9),
    ("class 10 physics unit 1 MCQs", "physics", 10),
    ("Explain Ohm's law", "physics", 10),
    ("What is a covalent bond?", "chemistry", 9),
    ("Explain photosynthesis", "biology", 9),
    ("How do you solve a quadratic equation?", "mathematics", 10),
    ("نیوٹن کا دوسرا قانون کیا ہے؟", "physics", 9),
)


# What it does: Prints what is indexed and how a set of representative queries retrieve.
# Parameters: None.
# Returns: None.
def main() -> None:
    print("Chroma has documents:", chroma_collection_has_documents())
    summary = get_index_summary()
    print(
        f"Index: {summary['chunks']} chunks | {summary['pages']} pages | "
        f"books {len(summary['source_files'])} | units {summary['units']} | types {summary['content_types']}"
    )
    print(f"Embedding model: {summary['embedding_model']}")
    warning = check_embedding_model_matches()
    if warning:
        print(f"WARNING: {warning}")

    for query, subject, grade in _QUERIES:
        chapter, content_type = parse_query(query)
        chunks = retrieve_relevant_chunks(query=query, subject=subject, top_k=5, grade=grade)
        print(f"\n--- {query!r} [class {grade}] (parsed unit={chapter}, type={content_type}) ---")
        if not chunks:
            print("  no chunks returned")
            continue
        print(f"  filter used: {chunks[0]['filter_used']} | relaxed: {chunks[0]['relaxed']}")
        for chunk in chunks[:3]:
            meta = chunk["metadata"]
            preview = " ".join((chunk["text"] or "").split())[:80]
            print(
                f"  score={chunk['score']:.4f} g{meta.get('grade')} unit={meta.get('chapter')} "
                f"p{meta.get('page_number')} {meta.get('content_type')} :: {preview}"
            )


if __name__ == "__main__":
    main()
