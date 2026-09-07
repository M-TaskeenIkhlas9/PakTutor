"""
Build a retrieval gold set from the ingested textbook.

Retrieval quality is not something to eyeball. This samples real chunks spread across the
book, asks the LLM to write the student-style question each chunk answers, and stores the
question with the page it came from. run_eval.py then measures how often retrieval brings
that page back.
"""

import json
import random
from pathlib import Path
from typing import Any, Dict, List

import chromadb
from langchain_core.messages import HumanMessage, SystemMessage

from backend.ingestion.embedder import get_chroma_db_path, get_collection_name
from backend.rag.llm import invoke_chat

_EVAL_DIR = Path(__file__).resolve().parent
GOLDSET_PATH = _EVAL_DIR / "goldset.json"

_SYSTEM = (
    "You write exam-style study questions for Pakistani grade 9 students. "
    "Given one textbook passage, write ONE natural question a student would type into a "
    "tutoring app that this passage answers. Use the passage's own subject terms so the "
    "question is answerable. Do not mention page or unit numbers. Reply with the question only."
)


# What it does: Pulls candidate passages spread across units and content types.
# Parameters: sample_size (int), seed (int), min_chars (int).
# Returns: List[Dict[str, Any]] - sampled chunks with text and metadata.
def sample_chunks(sample_size: int = 25, seed: int = 7, min_chars: int = 300) -> List[Dict[str, Any]]:
    client = chromadb.PersistentClient(path=str(get_chroma_db_path()))
    coll = client.get_collection(name=get_collection_name())
    result = coll.get(include=["documents", "metadatas"])

    rows = [
        {"text": text, "metadata": dict(meta or {})}
        for text, meta in zip(result.get("documents") or [], result.get("metadatas") or [])
        if text and len(text) >= min_chars and (meta or {}).get("content_type") == "theory"
    ]
    if not rows:
        return []

    # Round-robin across books first, then across units inside each book, so a 24-case
    # sample covers all eight books instead of exhausting the first one alphabetically.
    by_book: Dict[str, Dict[Any, List[Dict[str, Any]]]] = {}
    for row in rows:
        meta = row["metadata"]
        book = str(meta.get("source_file", "unknown"))
        by_book.setdefault(book, {}).setdefault(meta.get("chapter"), []).append(row)

    rng = random.Random(seed)
    picked: List[Dict[str, Any]] = []
    books = sorted(by_book)
    unit_cursor = {book: 0 for book in books}
    while len(picked) < sample_size and any(
        any(bucket for bucket in by_book[book].values()) for book in books
    ):
        for book in books:
            units = [u for u in sorted(by_book[book], key=lambda x: (x is None, x)) if by_book[book][u]]
            if not units:
                continue
            unit = units[unit_cursor[book] % len(units)]
            unit_cursor[book] += 1
            bucket = by_book[book][unit]
            picked.append(bucket.pop(rng.randrange(len(bucket))))
            if len(picked) >= sample_size:
                break
    return picked


# What it does: Asks the LLM for the question each sampled passage answers.
# Parameters: chunks (List[Dict[str, Any]]).
# Returns: List[Dict[str, Any]] - gold cases with question and expected page/unit.
def build_cases(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cases: List[Dict[str, Any]] = []
    for index, chunk in enumerate(chunks, start=1):
        passage = chunk["text"][:1200]
        try:
            question = invoke_chat(
                [
                    SystemMessage(content=_SYSTEM),
                    HumanMessage(content=f"Passage:\n{passage}"),
                ],
                temperature=0.2,
                max_tokens=200,
            )
        except Exception as exc:
            print(f"  case {index}: skipped ({exc})", flush=True)
            continue
        question = question.strip().strip('"').split("\n")[-1].strip()
        if len(question) < 10:
            continue
        meta = chunk["metadata"]
        cases.append(
            {
                "question": question,
                "subject": meta.get("subject", "physics"),
                "grade": meta.get("grade"),
                "expected_page": meta.get("page_number"),
                "expected_unit": meta.get("chapter"),
                "expected_source": meta.get("source_file"),
                "kind": "concept",
            }
        )
        print(
            f"  case {index}: {meta.get('source_file')} p{meta.get('page_number')} "
            f"u{meta.get('chapter')} :: {question[:60]}",
            flush=True,
        )
    return cases


# What it does: Writes the gold set to disk, keeping any hand-written structural cases.
# Parameters: cases (List[Dict[str, Any]]).
# Returns: Path - the file written.
def save_goldset(cases: List[Dict[str, Any]]) -> Path:
    structural = [c for c in load_goldset() if c.get("kind") != "concept"]
    GOLDSET_PATH.write_text(json.dumps(structural + cases, indent=2, ensure_ascii=False))
    return GOLDSET_PATH


# What it does: Loads the stored gold set if it exists.
# Parameters: None.
# Returns: List[Dict[str, Any]].
def load_goldset() -> List[Dict[str, Any]]:
    if not GOLDSET_PATH.exists():
        return []
    try:
        return json.loads(GOLDSET_PATH.read_text())
    except Exception:
        return []


# What it does: CLI entry point that regenerates the concept questions.
# Parameters: None (accepts --size).
# Returns: None.
def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Generate a retrieval gold set from the index.")
    parser.add_argument("--size", type=int, default=20)
    args = parser.parse_args()

    chunks = sample_chunks(sample_size=args.size)
    if not chunks:
        raise SystemExit("No theory chunks found. Run ingestion first.")
    print(f"Sampled {len(chunks)} passages. Generating questions...", flush=True)
    cases = build_cases(chunks)
    path = save_goldset(cases)
    print(f"\nWrote {len(cases)} concept cases to {path}")


if __name__ == "__main__":
    main()
