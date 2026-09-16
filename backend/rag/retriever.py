"""
Hybrid retrieval over the textbook index.

Design notes (this replaces a filter-first, dense-only retriever that returned nothing
whenever its metadata guess was wrong):

1. Hybrid search. Dense vectors find paraphrases, BM25 finds the exact textbook wording
   students type. The two rankings are fused with Reciprocal Rank Fusion.
2. A relaxation ladder. Filters are tried from most specific to least specific, so a
   wrong unit guess or a missing content-type tag degrades to a broader match instead of
   an empty answer.
3. Real scores. Every returned chunk carries its fused score and the filter that produced
   it, so the chain and the UI can tell an exact hit from a fallback.
4. Listing queries ("Unit 4 MCQs") are answered by page order, not similarity, because the
   student wants the whole block rather than the closest passage.
"""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import chromadb
from langchain_core.documents import Document

from backend.ingestion.chapter_ingest import is_valid_mcq_chunk, split_mcqs_individually
from backend.ingestion.embedder import (
    check_embedding_model_matches,
    chroma_collection_has_documents,
    get_chroma_db_path,
    get_chroma_vectorstore,
    get_collection_name,
)
from backend.rag import lexical
from backend.rag.lexical import correct_spelling
from backend.rag.roman_urdu import expand as expand_roman_urdu
from backend.rag.query_parser import parse_grade, parse_page, parse_query

# Reciprocal Rank Fusion constant. 60 is the value from the original RRF paper and keeps
# any single ranker from dominating the top of the fused list.
_RRF_K = 60
# How many candidates each ranker contributes before fusion.
_FETCH_MULTIPLIER = 6
_MIN_FETCH = 40

_MCQ_QUERY_MARKERS = (
    "mcq",
    "mcqs",
    "multiple choice",
    "objective type",
    "tick the correct",
    "choose the correct",
    # "Quiz" is what a student calls the same thing, in English and in Roman Urdu.
    "quiz",
    "quizz",
    "test bana",
    "quiz bana",
    "sawal bana",
)


# The back of a maths book is an answer key: bare numbers under an exercise heading. It
# matches a request for an exercise better than the exercise itself, and it is useless.
from backend.ingestion.question_shape import is_answer_key as _is_answer_key


# What it does: Fetches the chunks printed on one page of one book.
# Parameters: subject, grade - which book; page (int) - the printed page number;
#   top_k (int) - how many chunks to return at most.
# Returns: List[Dict] - that page's chunks in the order they appear on it.
def _page_lookup(subject: Optional[str], grade: Optional[int], page: int, top_k: int) -> List[Dict[str, Any]]:
    clauses: List[Dict[str, Any]] = [{"page_number": page}]
    if subject:
        clauses.append({"subject": subject})
    if grade:
        clauses.append({"grade": int(grade)})
    where = {"$and": clauses} if len(clauses) > 1 else clauses[0]

    try:
        collection = chromadb.PersistentClient(path=str(get_chroma_db_path())).get_collection(
            get_collection_name()
        )
        found = collection.get(where=where, include=["metadatas", "documents"])
    except Exception:
        return []

    records = [
        {
            "text": document,
            "metadata": metadata,
            "score": 1.0,
            "filter_used": f"page {page} of the book",
            "relaxed": False,
        }
        for metadata, document in zip(found.get("metadatas") or [], found.get("documents") or [])
        if document
    ]
    records.sort(key=lambda record: record["metadata"].get("chunk_index") or 0)
    return records[:top_k]


# What it does: Converts a document plus score into the serializable chunk record the API returns.
# Parameters: doc (Document), score (float), filter_used (str), relaxed (bool).
# Returns: Dict[str, Any] - chunk payload with text, metadata, score, and provenance.
def _format_retrieved_chunk(
    doc: Any,
    score: float,
    filter_used: str = "",
    relaxed: bool = False,
) -> Dict[str, Any]:
    return {
        "text": getattr(doc, "page_content", "") or "",
        "metadata": dict(getattr(doc, "metadata", {}) or {}),
        "score": round(float(score), 5),
        "filter_used": filter_used,
        "relaxed": relaxed,
    }


# What it does: Detects MCQ-style student questions (used when content_type is not parsed).
# Parameters: query (str).
# Returns: bool.
def is_mcq_question(query: str) -> bool:
    _, content_type = parse_query(query)
    if content_type in ("short_questions", "long_questions"):
        return False
    if content_type == "mcq":
        return True
    lowered = (query or "").lower()
    return any(marker in lowered for marker in _MCQ_QUERY_MARKERS)


# What it does: True when the student wants only the end-of-unit exercise block.
# Parameters: query (str).
# Returns: bool.
def _query_wants_exercise_block_only(query: str) -> bool:
    lowered = (query or "").lower()
    if any(w in lowered for w in ("all mcq", "all chapter", "every mcq", "complete mcq", "full chapter")):
        return False
    return "exercise" in lowered


# What it does: Builds a Chroma metadata filter from the supplied clauses.
# Parameters: subject (Optional[str]), chapter (Optional[int]), content_type (Optional[str]).
# Returns: Optional[Dict[str, Any]] - Chroma where-clause, or None for an unfiltered search.
def _build_filter(
    subject: Optional[str],
    chapter: Optional[int],
    content_type: Optional[str],
    grade: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    clauses: List[Dict[str, Any]] = []
    if subject:
        clauses.append({"subject": subject.lower()})
    if grade is not None:
        clauses.append({"grade": int(grade)})
    if chapter is not None:
        clauses.append({"chapter": int(chapter)})
    if content_type:
        clauses.append({"content_type": content_type})
    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


# What it does: Lists the filter combinations to try, most specific first.
# Parameters: subject, chapter, content_type - the parsed query constraints.
# Returns: List[Tuple[str, Optional[str], Optional[int], Optional[str]]] - (label, subject, chapter, type).
def build_filter_ladder(
    subject: Optional[str],
    chapter: Optional[int],
    content_type: Optional[str],
    grade: Optional[int] = None,
) -> List[Tuple[str, Optional[str], Optional[int], Optional[str], Optional[int]]]:
    """Rungs from most specific to least.

    Grade is held as long as possible: class 9 and class 10 reuse unit numbers, so
    answering a class 9 question from the class 10 book is worse than answering broadly.
    """
    label_grade = f"class {grade} " if grade is not None else ""
    rungs: List[Tuple[str, Optional[str], Optional[int], Optional[str], Optional[int]]] = []
    if chapter is not None and content_type:
        rungs.append((f"{label_grade}unit {chapter} + {content_type}", subject, chapter, content_type, grade))
    if chapter is not None:
        rungs.append((f"{label_grade}unit {chapter}", subject, chapter, None, grade))
    if content_type:
        rungs.append((f"{label_grade}{content_type} (any unit)", subject, None, content_type, grade))
    if subject:
        rungs.append((f"{label_grade}{subject} (any unit)", subject, None, None, grade))
    if grade is not None:
        # Only after every same-class option is exhausted do we cross into the other class.
        if content_type:
            rungs.append((f"{content_type}, any class", subject, None, content_type, None))
        rungs.append((f"{subject or 'all subjects'}, any class", subject, None, None, None))
    rungs.append(("whole library", None, None, None, None))

    seen = set()
    unique: List[Tuple[str, Optional[str], Optional[int], Optional[str], Optional[int]]] = []
    for rung in rungs:
        key = rung[1:]
        if key in seen:
            continue
        seen.add(key)
        unique.append(rung)
    return unique


# What it does: True when a chunk's metadata satisfies the given filter clauses.
# Parameters: metadata (Dict[str, Any]), subject, chapter, content_type.
# Returns: bool.
def _metadata_matches(
    metadata: Dict[str, Any],
    subject: Optional[str],
    chapter: Optional[int],
    content_type: Optional[str],
    grade: Optional[int] = None,
) -> bool:
    if subject and str(metadata.get("subject", "")).lower() != subject.lower():
        return False
    if grade is not None and int(metadata.get("grade") or -1) != int(grade):
        return False
    if chapter is not None and metadata.get("chapter") is not None:
        if int(metadata.get("chapter")) != int(chapter):
            return False
    if chapter is not None and metadata.get("chapter") is None:
        return False
    if content_type and metadata.get("content_type") != content_type:
        return False
    return True


# What it does: Runs the dense vector half of the hybrid search.
# Parameters: query (str), where (Optional[Dict]), fetch_k (int).
# Returns: List[Document] - ranked by vector similarity.
def _dense_candidates(query: str, where: Optional[Dict[str, Any]], fetch_k: int) -> List[Document]:
    try:
        store = get_chroma_vectorstore()
        scored = store.similarity_search_with_score(query=query, k=fetch_k, filter=where)
        return [doc for doc, _ in scored]
    except Exception:
        try:
            return get_chroma_vectorstore().similarity_search(query=query, k=fetch_k, filter=where)
        except Exception:
            return []


# What it does: Runs the BM25 keyword half of the hybrid search over the same filtered set.
# Parameters: query (str), subject, chapter, content_type, fetch_k (int).
# Returns: List[Document] - ranked by BM25 score.
def _lexical_candidates(
    query: str,
    subject: Optional[str],
    chapter: Optional[int],
    content_type: Optional[str],
    fetch_k: int,
    grade: Optional[int] = None,
) -> List[Document]:
    index = lexical.get_index()
    if index is None:
        return []
    positions = [
        pos
        for pos, meta in enumerate(index.metadatas)
        if _metadata_matches(meta, subject, chapter, content_type, grade)
    ]
    if not positions:
        return []
    ranked = index.search(query, candidate_positions=positions)[:fetch_k]
    return [
        Document(page_content=index.documents[pos], metadata=dict(index.metadatas[pos]))
        for pos, _ in ranked
    ]


# What it does: Identifies a chunk for de-duplication across the two rankers.
# Parameters: doc (Document).
# Returns: Tuple - stable identity key.
def _dedupe_key(doc: Document) -> Tuple:
    meta = doc.metadata or {}
    return (
        meta.get("source_file"),
        meta.get("page_number"),
        (doc.page_content or "")[:120],
    )


# What it does: Fuses dense and lexical rankings with Reciprocal Rank Fusion.
# Parameters: dense (List[Document]), sparse (List[Document]), top_k (int).
# Returns: List[Tuple[Document, float]] - fused ranking with scores.
def fuse_rankings(
    dense: Sequence[Document],
    sparse: Sequence[Document],
    top_k: int,
) -> List[Tuple[Document, float]]:
    scores: Dict[Tuple, float] = {}
    docs: Dict[Tuple, Document] = {}

    for ranking in (dense, sparse):
        for rank, doc in enumerate(ranking):
            key = _dedupe_key(doc)
            docs.setdefault(key, doc)
            scores[key] = scores.get(key, 0.0) + 1.0 / (_RRF_K + rank + 1)

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [(docs[key], score) for key, score in ordered[:top_k]]


# What it does: Loads every chunk of one unit (optionally one content type) in page order.
# Parameters: subject, chapter, content_type, limit (int).
# Returns: List[Document].
def _fetch_unit_chunks(
    subject: Optional[str],
    chapter: int,
    content_type: Optional[str],
    limit: int = 400,
    grade: Optional[int] = None,
) -> List[Document]:
    try:
        client = chromadb.PersistentClient(path=str(get_chroma_db_path()))
        coll = client.get_collection(name=get_collection_name())
        result = coll.get(
            where=_build_filter(subject, chapter, content_type, grade),
            include=["documents", "metadatas"],
            limit=limit,
        )
    except Exception:
        return []

    docs: List[Document] = []
    for text, meta in zip(result.get("documents") or [], result.get("metadatas") or []):
        if not text or len(text.strip()) < 20:
            continue
        docs.append(Document(page_content=text, metadata=dict(meta)))
    docs.sort(key=lambda d: int(d.metadata.get("page_number") or d.metadata.get("page_start") or 0))
    return docs


# What it does: Fetches every chunk belonging to one named exercise, in page order.
# Parameters: subject (Optional[str]), exercise (str) - the label as printed, "8.1";
#             grade (Optional[int]), limit (int).
# Returns: List[Document] - the exercise from its heading to its end, or empty.
#
# "Exercise 8.1" is an address, not a topic. Searching for it by meaning lands on whichever
# page of unit 8 reads most like the question, which is how asking for 8.1 returned 8.2 and
# 8.3. The label is stamped on each chunk at ingest and carried across the pages an exercise
# runs over, so it can simply be looked up.
def _fetch_exercise_chunks(
    subject: Optional[str],
    exercise: str,
    grade: Optional[int] = None,
    limit: int = 400,
) -> List[Document]:
    clauses: List[Dict[str, Any]] = [{"exercise": {"$eq": str(exercise)}}]
    if subject:
        clauses.append({"subject": {"$eq": subject.lower()}})
    if grade is not None:
        clauses.append({"grade": {"$eq": int(grade)}})
    where = clauses[0] if len(clauses) == 1 else {"$and": clauses}

    try:
        client = chromadb.PersistentClient(path=str(get_chroma_db_path()))
        coll = client.get_collection(name=get_collection_name())
        result = coll.get(where=where, include=["documents", "metadatas"], limit=limit)
    except Exception:
        return []

    docs: List[Document] = []
    for text, meta in zip(result.get("documents") or [], result.get("metadatas") or []):
        if not text or len(text.strip()) < 20:
            continue
        if meta.get("answer_key"):
            continue
        docs.append(Document(page_content=text, metadata=dict(meta)))
    # The label runs from its heading to the next one, so it also covers the teaching that
    # follows the last question. That text is worth having - it holds the method - but it
    # must not crowd out the questions when the list is trimmed to fit, so the questions
    # come first and the rest follows, each in printed order.
    def in_printed_order(doc: Document):
        return (
            int(doc.metadata.get("page_number") or doc.metadata.get("page_start") or 0),
            int(doc.metadata.get("chunk_index") or 0),
        )

    questions = [d for d in docs if d.metadata.get("content_type") in ("exercise", "mcq")]
    rest = [d for d in docs if d.metadata.get("content_type") not in ("exercise", "mcq")]
    questions.sort(key=in_printed_order)
    rest.sort(key=in_printed_order)
    return questions + rest


# What it does: Groups page numbers into contiguous blocks so one unit's exercise MCQs stay together.
# Parameters: pages (List[int]), max_gap (int).
# Returns: List[List[int]].
def _page_clusters(pages: List[int], max_gap: int = 2) -> List[List[int]]:
    ordered = sorted(set(pages))
    if not ordered:
        return []
    clusters: List[List[int]] = [[ordered[0]]]
    for page in ordered[1:]:
        if page - clusters[-1][-1] <= max_gap:
            clusters[-1].append(page)
        else:
            clusters.append([page])
    return clusters


# What it does: Answers "list the MCQs / short questions of unit N" by page order, not similarity.
# Parameters: subject, chapter, content_type, query, top_k.
# Returns: List[Document] - the requested block, empty when the unit has no such content.
def _listing_query(
    subject: Optional[str],
    chapter: int,
    content_type: str,
    query: str,
    top_k: int,
    grade: Optional[int] = None,
) -> List[Document]:
    docs = _fetch_unit_chunks(subject, chapter, content_type, grade=grade)

    if content_type == "numericals" and not docs:
        # Some books print their problems under an "exercise" heading instead.
        docs = [
            d
            for d in _fetch_unit_chunks(subject, chapter, "exercise", grade=grade)
            if not is_valid_mcq_chunk(d.page_content)
        ]

    if content_type == "short_questions" and not docs:
        docs = [
            d
            for d in _fetch_unit_chunks(subject, chapter, "exercise", grade=grade)
            if not is_valid_mcq_chunk(d.page_content)
        ]

    if not docs:
        return []

    if content_type == "mcq":
        docs = [d for d in docs if is_valid_mcq_chunk(d.page_content)]
        if _query_wants_exercise_block_only(query):
            pages = [int(d.metadata.get("page_number") or 0) for d in docs]
            clusters = _page_clusters(pages)
            if clusters:
                chosen = clusters[-1] if any(
                    w in query.lower() for w in ("review", "end of unit", "end of chapter")
                ) else clusters[0]
                window = set(range(min(chosen), max(chosen) + 2))
                docs = [d for d in docs if int(d.metadata.get("page_number") or 0) in window]
        docs = _expand_mcq_chunks(docs)

    return docs[:top_k]


# What it does: Splits multi-question MCQ chunks into one document per question at query time.
# Parameters: docs (List[Document]).
# Returns: List[Document].
def _expand_mcq_chunks(docs: Sequence[Document]) -> List[Document]:
    expanded: List[Document] = []
    for doc in docs:
        if (doc.metadata or {}).get("content_type") != "mcq":
            expanded.append(doc)
            continue
        parts = split_mcqs_individually(doc.page_content or "")
        if len(parts) >= 2:
            for part in parts:
                expanded.append(Document(page_content=part, metadata=dict(doc.metadata)))
        else:
            expanded.append(doc)
    return expanded


# Cache of the unit numbers each book actually uses, keyed by (subject, grade).
_UNIT_CACHE: Dict[Tuple[Optional[str], Optional[int]], List[int]] = {}


# What it does: Lists the unit numbers present for one subject and class.
# Parameters: subject (Optional[str]), grade (Optional[int]).
# Returns: List[int] - sorted unit numbers, empty when nothing matches.
def _available_units(subject: Optional[str], grade: Optional[int]) -> List[int]:
    key = (subject.lower() if subject else None, grade)
    if key in _UNIT_CACHE:
        return _UNIT_CACHE[key]
    try:
        client = chromadb.PersistentClient(path=str(get_chroma_db_path()))
        coll = client.get_collection(name=get_collection_name())
        result = coll.get(where=_build_filter(subject, None, None, grade), include=["metadatas"])
        units = sorted(
            {int(m["chapter"]) for m in (result.get("metadatas") or []) if m.get("chapter")}
        )
    except Exception:
        units = []
    _UNIT_CACHE[key] = units
    return units


# What it does: Lists the units of one book, for callers outside this module.
# Parameters: subject (Optional[str]), grade (Optional[int]).
# Returns: List[int] - unit numbers as printed in that book.
def available_units(subject: Optional[str], grade: Optional[int]) -> List[int]:
    return _available_units(subject, grade)


# What it does: Maps the unit number a student typed onto the numbering their book uses.
# Parameters: subject (Optional[str]), grade (Optional[int]), chapter (Optional[int]).
# Returns: Optional[int] - the unit number as printed in that book.
#
# The class 10 physics book continues from class 9 and numbers its units 10 to 21, so a
# student asking for "unit 3" means the third unit of their book, which is printed as 12.
def resolve_unit_number(
    subject: Optional[str],
    grade: Optional[int],
    chapter: Optional[int],
) -> Optional[int]:
    if chapter is None:
        return None
    units = _available_units(subject, grade)
    if not units or chapter in units:
        return chapter
    if 1 <= chapter <= len(units):
        resolved = units[chapter - 1]
        print(
            f"[PakTutor RAG] this book numbers its units {units[0]}-{units[-1]}; "
            f"reading unit {chapter} as unit {resolved}.",
            flush=True,
        )
        return resolved
    return chapter


# What it does: Retrieves the best textbook chunks for a question, relaxing filters rather than failing.
# Parameters: query (str), subject (Optional[str]), top_k (int), chapter (Optional[int]),
#             content_type (Optional[str]) - overrides for the parsed values.
# Returns: List[Dict[str, Any]] - chunk records with text, metadata, fused score, and provenance.
def retrieve_relevant_chunks(
    query: str,
    subject: Optional[str] = None,
    top_k: int = 8,
    chapter: Optional[int] = None,
    content_type: Optional[str] = None,
    grade: Optional[int] = None,
    exercise: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if not query or not query.strip():
        return []

    if not chroma_collection_has_documents():
        print(
            "[PakTutor RAG] WARNING: Chroma has no documents "
            "(run scripts/ingest_textbooks.py --force).",
            flush=True,
        )
        return []

    warning = check_embedding_model_matches()
    if warning:
        print(f"[PakTutor RAG] WARNING: {warning}", flush=True)

    text = query.strip()
    # Intent is read from what the student actually wrote; the search itself is given the
    # English sense of any Roman Urdu in it, because the embedding model has never seen
    # "smjhao" and would otherwise rank on whatever English words happen to be present.
    # Spelling is repaired before either search runs: the meaning model has never seen
    # "grvty" any more than the keyword index has.
    search_text = correct_spelling(expand_roman_urdu(text))

    # A named page is an exact request, not a topic. Meaning-based search cannot find
    # "page 74" because the page never says its own number in words.
    named_page = parse_page(text)
    if named_page is not None:
        exact = _page_lookup(subject, parse_grade(text) or grade, named_page, top_k)
        if exact:
            return exact

    parsed_chapter, parsed_type = parse_query(text)
    chapter = chapter if chapter is not None else parsed_chapter
    # A class named in the question overrides the class selected in the app.
    grade = parse_grade(text) or grade
    chapter = resolve_unit_number(subject, grade, chapter)
    if content_type is None:
        content_type = parsed_type
        if content_type is None and is_mcq_question(text):
            content_type = "mcq"

    # A request for an exercise means the questions, never the answer key at the back.
    def drop_answer_key(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if content_type != "exercise":
            return records
        # The back of the book names every exercise on one page, which is why it used to
        # win a search for any of them. It is now marked at ingest, so it can be dropped
        # on the label rather than by reading the text back.
        kept = [
            r
            for r in records
            if not (r.get("metadata") or {}).get("answer_key")
            and not _is_answer_key(r.get("text", ""))
        ]
        return kept or records

    # A named exercise is an address. Answer it from the exercise itself, in the order the
    # book prints it, rather than from whatever in the unit reads most like the question.
    if exercise:
        named = _fetch_exercise_chunks(subject, exercise, grade=grade)
        if named:
            label = f"exercise {exercise}"
            return [
                _format_retrieved_chunk(doc, 1.0 - idx * 0.001, label, relaxed=False)
                for idx, doc in enumerate(named[:top_k])
            ]

    # Listing intent: the student wants a whole block of questions from one unit.
    if chapter is not None and content_type in ("mcq", "short_questions", "long_questions", "numericals"):
        listed = _listing_query(subject, chapter, content_type, text, top_k, grade=grade)
        if listed:
            prefix = f"class {grade} " if grade is not None else ""
            label = f"{prefix}unit {chapter} {content_type} (page order)"
            return [
                _format_retrieved_chunk(doc, 1.0 - idx * 0.001, label, relaxed=False)
                for idx, doc in enumerate(listed)
            ]

    fetch_k = max(top_k * _FETCH_MULTIPLIER, _MIN_FETCH)
    ladder = build_filter_ladder(subject, chapter, content_type, grade)

    for rung_index, (label, rung_subject, rung_chapter, rung_type, rung_grade) in enumerate(ladder):
        where = _build_filter(rung_subject, rung_chapter, rung_type, rung_grade)
        dense = _dense_candidates(search_text, where, fetch_k)
        sparse = _lexical_candidates(search_text, rung_subject, rung_chapter, rung_type, fetch_k, rung_grade)
        fused = fuse_rankings(dense, sparse, top_k)
        if not fused:
            continue
        relaxed = rung_index > 0
        if relaxed:
            print(
                f"[PakTutor RAG] no hits for the exact filter; answered from '{label}'.",
                flush=True,
            )
        return drop_answer_key(
            [_format_retrieved_chunk(doc, score, label, relaxed=relaxed) for doc, score in fused]
        )

    return []


# What it does: Reads the unit number a student mentioned in their question.
# Parameters: query (str).
# Returns: Optional[int].
def extract_chapter_from_query(query: str) -> Optional[int]:
    chapter, _ = parse_query(query)
    return chapter


# What it does: Alias kept for callers that speak in units rather than chapters.
# Parameters: query (str).
# Returns: Optional[int].
def extract_unit_from_query(query: str) -> Optional[int]:
    return extract_chapter_from_query(query)
