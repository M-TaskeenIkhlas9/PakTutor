"""
Compose retrieval and generation into one RAG entrypoint for chat requests.
"""

import os
import re
from typing import Any, Dict, List, Optional

import time

from backend.agents.topic_tracker import record_response_time
from backend.ingestion.embedder import chroma_collection_has_documents
from backend.rag.generator import generate_answer
from backend.rag.llm import DailyLimitReached
from backend.rag.query_parser import parse_grade, parse_query
from backend.rag.understanding import understand
from backend.rag.retriever import (
    available_units,
    is_mcq_question,
    retrieve_relevant_chunks,
)

_SESSION_QA_LOGS: Dict[str, List[Dict[str, Any]]] = {}


# What it does: Reads common truthy environment flag values for optional tutor behavior.
# Parameters: name (str) - env var name, default (str) - value when unset.
# Returns: bool - True when env is set to 1/true/yes/on (case-insensitive).
def _env_truthy(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


# The answer ends with a line naming the pages it drew on. Those are the pages worth
# showing beside it; the rest were only candidates the search offered.
_CITED_PAGES = re.compile(r"Sources?\s+used\s*:.*?\(?\s*Pages?\s*:?\s*([\d,\s\-]+)", re.IGNORECASE | re.DOTALL)


# An answer that used no page still prints its closing line, leaving "Sources used:
# physics_9.pdf (Pages: )" under a refusal. An empty citation is worse than none.
_SOURCES_LINE = re.compile(r"\n*\s*\*{0,2}Sources?\s+used\s*:?\*{0,2}[^\n]*$", re.IGNORECASE)


# What it does: Removes a closing citation line that names no page.
# Parameters: answer (str) - the finished answer.
# Returns: str - the answer, without an empty citation.
def drop_empty_sources(answer: str) -> str:
    match = _SOURCES_LINE.search(answer or "")
    if not match:
        return answer
    # The filename carries a digit of its own ("physics_9.pdf"), so only the page part
    # decides whether anything was actually cited.
    inside = re.search(r"Pages?\s*:?\s*([^)]*)", match.group(0), re.IGNORECASE)
    if inside and re.search(r"\d", inside.group(1)):
        return answer
    return answer[: match.start()].rstrip()


# What it does: Reads the page numbers the answer says it used.
# Parameters: answer (str) - the finished answer.
# Returns: set - the page numbers cited, empty when the answer names none.
def cited_pages(answer: str) -> set:
    match = _CITED_PAGES.search(answer or "")
    if not match:
        return set()
    return {int(part) for part in re.findall(r"\d+", match.group(1))}


# What it does: Marks which sources the answer actually leaned on.
# Parameters: sources (List[Dict]) - every retrieved source; answer (str) - the answer.
# Returns: None - each source gains a "cited" flag, in place.
def mark_cited(sources: List[Dict[str, Any]], answer: str) -> None:
    pages = cited_pages(answer)
    for source in sources:
        source["cited"] = bool(pages) and source.get("page") in pages


# What it does: Extracts compact source references from retrieved chunks for API responses.
# Parameters: chunks (List[Dict[str, Any]]) - retrieved chunk records with metadata.
# Returns: List[Dict[str, Any]] - simplified sources containing page, subject, and source file.
def build_sources(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    seen = set()
    for chunk in chunks:
        metadata = chunk.get("metadata", {})
        source = {
            "score": chunk.get("score"),
            "grade": metadata.get("grade"),
            "page": metadata.get("page_start") or metadata.get("page_number"),
            "page_end": metadata.get("page_end"),
            "subject": metadata.get("subject"),
            "source_file": metadata.get("source_file"),
            "chapter": metadata.get("chapter") if metadata.get("chapter") is not None else metadata.get("unit"),
            "unit": metadata.get("unit") if metadata.get("unit") is not None else metadata.get("chapter"),
            "content_type": metadata.get("content_type"),
        }
        key = (
            source["page"],
            source.get("page_end"),
            source["subject"],
            source["source_file"],
            source.get("chapter"),
            source.get("content_type"),
        )
        if key not in seen:
            seen.add(key)
            sources.append(source)
    return sources


# What it does: Stores each Q/A interaction per session for later topic tracking.
# Parameters: session_id (str), question (str), answer (str), subject (str), sources (List[Dict[str, Any]]).
# Returns: None.
def log_question_answer(
    session_id: str,
    question: str,
    answer: str,
    subject: str,
    sources: List[Dict[str, Any]],
) -> None:
    try:
        if session_id not in _SESSION_QA_LOGS:
            _SESSION_QA_LOGS[session_id] = []
        _SESSION_QA_LOGS[session_id].append(
            {
                "question": question,
                "answer": answer,
                "subject": subject,
                "sources": sources,
            }
        )
    except Exception:
        # Logging must never block chat responses.
        return


# What it does: Runs the full RAG flow (retrieve then generate) and returns answer + source metadata.
# Parameters: question (str), subject (str), session_id (str) - user query payload.
# Returns: Dict[str, Any] - response payload containing answer, sources, and session_id.
# Words that point back at the conversation instead of naming a topic.
_REFERENTIAL = (
    "last", "previous", "above", "that one", "this one", "same", "again", "it", "its",
    "explain that", "the first", "the second", "the third", "more detail", "in detail",
    # The same thing asked in Urdu written with Latin letters, which is how most
    # students here type: "is topic mein sa quiz bana do", "isi ka aur batao".
    "is topic", "isi topic", "us topic", "usi topic", "topic mein", "topic me",
    "topic se", "topic sa", "is se", "isi se", "us se", "usi se", "is ka", "iska",
    "isko", "is ko", "us ka", "uska", "isi ka", "isi mein", "upar", "uper",
    "pehle wala", "pichla", "dobara", "phir se", "aur batao", "aur samjhao",
    # And in Urdu script.
    "اسی", "اس ٹاپک", "اوپر", "دوبارہ", "پھر سے",
)


# What it does: Reads the unit a thread has been working in, from what was last cited.
# Parameters: history (List[Dict[str, Any]]) - recent turns with their sources.
# Returns: Optional[int] - the unit number, or None when the thread has no clear unit.
def unit_in_progress(history: Optional[List[Dict[str, Any]]]) -> Optional[int]:
    for message in reversed(history or []):
        if message.get("role") != "assistant":
            continue
        chapters = [
            int(s["chapter"])
            for s in (message.get("sources") or [])
            if isinstance(s, dict) and s.get("chapter") is not None
        ]
        if chapters:
            # The unit most of that answer came from is the one the student is working in.
            return max(set(chapters), key=chapters.count)
    return None


# What it does: True when a question leans on the conversation rather than naming its topic.
# Parameters: question (str).
# Returns: bool.
# What it does: Finds the last thing the student actually asked.
# Parameters: history (List[Dict[str, Any]]) - the recent turns.
# Returns: str - that question, or an empty string when there is none.
def last_question(history: Optional[List[Dict[str, Any]]]) -> str:
    for message in reversed(history or []):
        if message.get("role") == "user" and (message.get("content") or "").strip():
            return str(message["content"]).strip()
    return ""


# What it does: Builds the wording the search should run on.
# Parameters: question (str) - what was just asked; history - the recent turns;
#             topic (str) - an English topic read out of the question, when there was one.
# Returns: str - the question, or the previous question joined to it.
def search_wording(
    question: str, history: Optional[List[Dict[str, Any]]], topic: Optional[str] = None
) -> str:
    # A topic read out of the question - "photosynthesis" out of "photosynthesis wala" -
    # is worth more to the search than anything the thread can offer, because the
    # embedding model has never seen Roman Urdu but knows the English word well.
    if topic and topic.lower() not in (question or "").lower():
        question = f"{question} {topic}".strip()
    # "Explain photosynthesis in detail" contains a referential phrase but names its own
    # topic, so joining the previous question to it would pull the search off course.
    if names_its_own_topic(question):
        return question
    if not (is_follow_up(question) or is_thin(question, history)):
        return question
    previous = last_question(history)
    # "Can you make a quiz from this topic?" names no topic at all. Searching on it alone
    # spreads across the whole book, which is how pages from seven unrelated chapters
    # ended up cited. The topic is in the question before it.
    return f"{previous} {question}".strip() if previous else question


# What kind of thing a student was after, said the way a student would say it.
_KIND_WORDS = {
    "numericals": "numerical problems",
    "short_questions": "short questions",
    "long_questions": "long questions",
    "mcq": "multiple choice questions",
    "exercise": "exercise questions",
    "theory": "an explanation",
}


# What it does: Answers a search that found nothing with the nearest thing we do have.
# Parameters: subject (str), grade (int), chapter (Optional[int]) - the unit asked for;
#             content_type (Optional[str]) - what kind of material they wanted.
# Returns: str - markdown to show instead of the answer.
#
# A dead end is where a struggling student stops. "No matching passages were found" tells
# her she did something wrong and offers nothing to do next, so she closes the app. Every
# reply from here has to hand her something to tap.
def nothing_found_message(
    *,
    subject: str,
    grade: Optional[int],
    chapter: Optional[int],
    content_type: Optional[str],
) -> str:
    wanted = _KIND_WORDS.get(content_type or "", "that")
    lines = []

    if chapter is not None:
        lines.append(f"**I could not find {wanted} for Unit {chapter} in your Class {grade} "
                     f"{subject} book.**")
    else:
        lines.append(f"**I could not find {wanted} in your Class {grade} {subject} book.**")

    try:
        units = available_units(subject, grade)
    except Exception:
        units = []

    if units:
        # Show the contents, so she picks a unit instead of guessing a phrasing.
        listed = ", ".join(str(unit) for unit in units[:24])
        if chapter is not None and chapter in units:
            lines.append(
                f"\nUnit {chapter} is in the book, so this is most likely a page that did not "
                "scan well. Try asking for the topic by name instead of the unit number — "
                "\"explain \" and whatever the unit is about."
            )
        else:
            lines.append(f"\nThis book has units {listed}. Tell me which one you mean.")

    lines.append(
        "\n**Or do any of these:**\n"
        "- Tap the camera button and photograph the question — I will read it off the page.\n"
        "- Type the question itself, in Urdu or English, instead of its number.\n"
        "- Open the contents list in the sidebar and tap a unit."
    )
    return "\n".join(lines)


# Words long enough to be a topic but which only describe the asking.
_INSTRUCTION_WORDS = {
    "explain", "describe", "simpler", "simplest", "detailed", "question", "questions",
    "textbook", "chapter", "properly", "briefly", "completely", "understand", "example",
    "examples", "summarise", "summarize", "answer", "answers", "samjhao", "samjhaen",
}


# What it does: Says whether a question carries a subject of its own.
# Parameters: question (str) - what was asked.
# Returns: bool - True when it names something specific enough to search on alone.
def names_its_own_topic(question: str) -> bool:
    words = re.findall(r"[^\W\d_]{8,}", (question or "").lower(), re.UNICODE)
    return any(word not in _INSTRUCTION_WORDS for word in words)


# What it does: Says whether a question is too short to stand on its own.
# Parameters: question (str) - what was just asked; history - the turns before it.
# Returns: bool - True when it can only mean something in the light of the last turn.
def is_thin(question: str, history: Optional[List[Dict[str, Any]]]) -> bool:
    if not history:
        return False
    # "aur?", "why?", "aur batao" carry no subject of their own. Searching on them alone
    # is how a question about the cell membrane comes back with four unrelated chapters.
    words = [w for w in re.findall(r"[^\W\d_]{3,}", question or "", re.UNICODE)]
    return len(words) <= 2


def is_follow_up(question: str) -> bool:
    text = f" {(question or '').lower()} "
    return any(f" {word} " in text or text.strip().startswith(word) for word in _REFERENTIAL)


def ask_question(
    question: str,
    subject: str,
    session_id: str,
    grade: Optional[int] = None,
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    if not question or not question.strip():
        return {"answer": "Please enter a valid question.", "sources": [], "session_id": session_id}

    started = time.time()
    try:
        if not chroma_collection_has_documents():
            if _env_truthy("ALLOW_LLM_WITHOUT_RAG", "0"):
                answer = generate_answer(
                    question=question,
                    context=[],
                    subject=subject,
                    mode="general_unindexed",
                )
                log_question_answer(
                    session_id=session_id,
                    question=question,
                    answer=answer,
                    subject=subject,
                    sources=[],
                )
                return {"answer": answer, "sources": [], "session_id": session_id}

            msg = (
                "**No textbook is loaded in the search index yet.**\n\n"
                "Until material is embedded into the vector database, the tutor cannot pull passages from your files.\n\n"
                "**Ways to fix it:**\n"
                "- Add **searchable PDFs** or **UTF-8 `.txt` / `.md` notes** under `backend/data/textbooks/` "
                "(put `physics` in the filename for physics, e.g. `physics_notes.txt`).\n"
                "- From the project root run:\n"
                "  `PYTHONPATH=. backend/.venv/bin/python scripts/ingest_textbooks.py --force`\n"
                "- Scanned image-only PDFs are skipped unless you OCR them first.\n\n"
                "**Optional:** set `ALLOW_LLM_WITHOUT_RAG=1` in `backend/.env` to allow general study answers "
                "(clearly labeled) when nothing is indexed yet."
            )
            log_question_answer(
                session_id=session_id,
                question=question,
                answer=msg,
                subject=subject,
                sources=[],
            )
            return {"answer": msg, "sources": [], "session_id": session_id}

        # Read the question properly: patterns first, then a small model call when they
        # come up short, then the thread for anything still blank. A keyword list only ever
        # understood the phrasings someone wrote down in advance.
        intent = understand(question, history)
        chapter, content_type = intent.unit, intent.content_type
        # A class named in the question wins over the class selected in the app.
        grade = intent.grade or grade

        # "Explain the last numerical" names no unit, so without the thread's unit the search
        # spreads across every chapter and answers about a different topic entirely.
        if chapter is None and (
            is_follow_up(question) or is_thin(question, history) or content_type is not None
        ):
            chapter = unit_in_progress(history)

        # A unit this book does not have: say so plainly instead of answering from whichever
        # units happen to match, which is what produced answers spanning seven chapters.
        if chapter is not None:
            units = available_units(subject, grade)
            if units and chapter not in units and chapter > len(units):
                msg = (
                    f"**Your Class {grade} {subject} book does not have a Unit {chapter}.**\n\n"
                    f"It has {len(units)} units, numbered {units[0]} to {units[-1]}. "
                    "Tell me which one you mean, or open the contents list in the sidebar and "
                    "tap the unit you want."
                )
                log_question_answer(session_id, question, msg, subject, [])
                return {"answer": msg, "sources": [], "session_id": session_id}
        from backend.rag.retriever import _query_wants_exercise_block_only

        if intent.exercise and intent.question is None:
            # A whole exercise runs over several pages, and six chunks held about two
            # questions - which is exactly what a student got when she asked for all of
            # them. The tier's per-request cap limits how far this can go; the generator
            # trims further if even this does not fit.
            top_k = 14
        elif content_type == "numericals":
            top_k = 15
        elif content_type == "short_questions":
            top_k = 15
        elif content_type == "mcq" or is_mcq_question(question):
            top_k = 8 if _query_wants_exercise_block_only(question) else 25
        else:
            top_k = 6
        if _env_truthy("PAKTUTOR_DEBUG_RAG", "0"):
            print(
                f"[PakTutor RAG] understood: {intent.describe()}",
                flush=True,
            )
        chunks = retrieve_relevant_chunks(
            query=search_wording(question, history, topic=intent.topic),
            subject=subject,
            top_k=top_k,
            chapter=chapter,
            content_type=content_type,
            grade=grade,
            exercise=intent.exercise,
        )
        if not chunks:
            print(
                "[PakTutor RAG] WARNING: retrieval returned 0 chunks. "
                "Check ingest, CHROMA_DB_PATH / COLLECTION_NAME in backend/.env, and subject metadata vs selected tab.",
                flush=True,
            )
            msg = nothing_found_message(
                subject=subject, grade=grade, chapter=chapter, content_type=content_type
            )
            log_question_answer(
                session_id=session_id,
                question=question,
                answer=msg,
                subject=subject,
                sources=[],
            )
            return {"answer": msg, "sources": [], "session_id": session_id}

        if _env_truthy("PAKTUTOR_DEBUG_RAG", "0"):
            print(f"[PakTutor RAG] retrieved n={len(chunks)} subject={subject!r}", flush=True)
            for i, ch in enumerate(chunks[:5]):
                meta = ch.get("metadata") or {}
                preview = ((ch.get("text") or "")[:120]).replace("\n", " ")
                print(
                    f"  [{i}] ch.{meta.get('chapter')} {meta.get('content_type')} "
                    f"p.{meta.get('page_start')}-{meta.get('page_end')} {preview!r}",
                    flush=True,
                )

        answer = generate_answer(
            question=question, context=chunks, subject=subject, history=history, intent=intent
        )
        sources = build_sources(chunks)
        relaxed = bool(chunks and chunks[0].get("relaxed"))
        if relaxed:
            used = chunks[0].get("filter_used") or "a broader search"
            answer += (
                f"\n\n_Note: no passage matched that exact unit or question type, "
                f"so this answer comes from {used}._"
            )
        log_question_answer(
            session_id=session_id,
            question=question,
            answer=answer,
            subject=subject,
            sources=sources,
        )
        record_response_time((time.time() - started) * 1000)
        answer = drop_empty_sources(answer)
        mark_cited(sources, answer)
        return {"answer": answer, "sources": sources, "session_id": session_id}
    except DailyLimitReached:
        # A quota reset is a wait, not a broken app, so say that in the student's words.
        msg = (
            "**Today's free question limit has run out.**\n\n"
            "This tutor runs on a free plan that allows a fixed number of questions each day, "
            "and today's allowance is finished. It resets automatically, so try again later "
            "or tomorrow morning.\n\n"
            "Your saved sessions and progress are safe, and the textbook pages in the sidebar "
            "still open."
        )
        log_question_answer(session_id, question, msg, subject, [])
        return {"answer": msg, "sources": [], "session_id": session_id}
    except Exception as exc:
        raise RuntimeError(f"Failed to run RAG chain: {exc}") from exc
