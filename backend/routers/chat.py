"""
Chat endpoint for RAG-based textbook Q&A.
"""

from typing import Any, Dict, List, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.agents.conversation_store import (
    add_message,
    create_conversation,
    get_recent_messages,
    owns_conversation,
)
from backend.agents.topic_tracker import track_question
from backend.rag.chain import ask_question

router = APIRouter()


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    subject: Literal["physics", "chemistry", "biology", "mathematics"]
    session_id: str = Field(..., min_length=1)
    # Class 9 and class 10 reuse unit numbers, so the app tells the API which book to search.
    grade: Literal[9, 10] | None = None
    # Omit to start a new saved session; send one to continue it.
    conversation_id: int | None = None


class SourceItem(BaseModel):
    """One textbook location behind an answer.

    The frontend renders unit, page range, and content type, so the API must send them:
    the previous version returned only page and subject, leaving the Sources panel bare.
    """

    page: int | None = None
    page_end: int | None = None
    grade: int | None = None
    subject: str | None = None
    source_file: str | None = None
    chapter: int | None = None
    unit: int | None = None
    content_type: str | None = None
    cited: bool | None = None
    score: float | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceItem]
    session_id: str
    conversation_id: int | None = None


# Words that say which kind of trouble it is, read off the failure rather than guessed.
_OUT_OF_ALLOWANCE = ("allowance", "tokens per day", "tpd", "quota")
_CANNOT_REACH = ("connection", "timed out", "timeout", "temporarily unavailable", "502", "503")


# What it does: Turns a failure into something a student can act on.
# Parameters: exc (Exception) - whatever went wrong.
# Returns: str - one or two sentences, in the app's voice.
def _trouble_message(exc: Exception) -> str:
    text = str(exc).lower()
    if any(marker in text for marker in _OUT_OF_ALLOWANCE):
        return (
            "The free daily allowance for answering questions is used up. It refills "
            "through the day, so try again in a little while — your progress is saved."
        )
    if any(marker in text for marker in _CANNOT_REACH):
        return "I could not reach the tutor just now. Ask again in a moment."
    return "Something went wrong answering that. Ask again, or word it differently."


# What it does: Handles POST /api/chat to answer a student question with textbook-grounded context.
# Parameters: payload (ChatRequest) - question, subject, and session id sent by frontend.
# Returns: ChatResponse - answer text, sources with page and subject only, and session id.
@router.post("", response_model=ChatResponse)
def post_chat(payload: ChatRequest) -> ChatResponse:
    try:
        # The thread so far, so the tutor can resolve "that", "again" and "the last one".
        history: List[Dict[str, Any]] = []
        if payload.conversation_id is not None and owns_conversation(
            payload.conversation_id, payload.session_id
        ):
            history = get_recent_messages(payload.conversation_id, limit=6)

        result: Dict[str, Any] = ask_question(
            question=payload.question,
            subject=payload.subject,
            session_id=payload.session_id,
            grade=payload.grade,
            history=history,
        )
        track_question(session_id=payload.session_id, subject=payload.subject)

        sources_raw = result.get("sources") or []
        sources = [
            SourceItem(
                page=s.get("page"),
                page_end=s.get("page_end"),
                grade=s.get("grade"),
                subject=s.get("subject"),
                source_file=s.get("source_file"),
                chapter=s.get("chapter"),
                unit=s.get("unit"),
                content_type=s.get("content_type"),
                score=s.get("score"),
                cited=s.get("cited"),
            )
            for s in sources_raw
            if isinstance(s, dict)
        ]

        # Save the exchange so the student can reopen this session later.
        conversation_id = payload.conversation_id
        if conversation_id is not None and not owns_conversation(conversation_id, payload.session_id):
            conversation_id = None
        if conversation_id is None:
            conversation_id = create_conversation(
                session_id=payload.session_id,
                subject=payload.subject,
                grade=payload.grade,
                title=payload.question,
            )
        add_message(conversation_id, "user", payload.question)
        add_message(
            conversation_id,
            "assistant",
            str(result.get("answer", "")),
            [s for s in sources_raw if isinstance(s, dict)],
        )
        return ChatResponse(
            answer=str(result.get("answer", "")),
            sources=sources,
            session_id=str(result.get("session_id", payload.session_id)),
            conversation_id=conversation_id,
        )
    except HTTPException:
        raise
    except Exception as exc:
        # What went wrong is for the log; what to do about it is for the student. She was
        # being shown "Set GROQ_CHAT_MODEL in backend/.env to a live model id" when the
        # network dropped, which tells her nothing she can act on and looks like she broke
        # something.
        print(f"[PakTutor chat] {type(exc).__name__}: {exc}", flush=True)
        raise HTTPException(status_code=503, detail=_trouble_message(exc)) from exc
