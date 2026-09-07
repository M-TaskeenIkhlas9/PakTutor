"""
Endpoints for papers assembled from real board and textbook questions.
"""

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.agents import attempt_store
from backend.rag import question_bank

router = APIRouter()

Subject = Literal["physics", "chemistry", "biology", "mathematics"]


class MarkRequest(BaseModel):
    subject: Subject
    grade: Literal[9, 10]
    answers: Dict[str, str] = Field(..., min_length=1)
    # The paper's seed says what order its options were shown in.
    seed: Optional[int] = Field(default=None, ge=0)
    # Given a session, the marked paper is kept so progress can be shown later.
    session_id: Optional[str] = Field(default=None, min_length=1, max_length=200)
    unit: Optional[int] = Field(default=None, ge=1, le=30)
    written_marks: int = Field(default=0, ge=0, le=200)


class PaperRequest(BaseModel):
    subject: Subject
    grade: Literal[9, 10]
    unit: Optional[int] = Field(default=None, ge=1, le=30)
    seed: Optional[int] = Field(default=None, ge=0)
    # Ids from the attempt just finished, so the next paper avoids repeating them.
    seen: List[str] = Field(default_factory=list, max_length=200)


# What it does: Reports how many real questions the bank holds, and where they came from.
# Parameters: none.
# Returns: Dict[str, Any] - totals by book, origin and outcome coverage.
@router.get("/summary")
def get_summary() -> Dict[str, Any]:
    return question_bank.summary()


# What it does: Lists the chapters a book can be tested on.
# Parameters: subject (Subject), grade (int) - the book to describe.
# Returns: Dict[str, Any] - the units with their question counts.
@router.get("/units")
def get_units(subject: Subject, grade: int = Query(..., ge=9, le=10)) -> Dict[str, Any]:
    units = question_bank.available_units(subject, grade)
    if not units:
        raise HTTPException(
            status_code=404,
            detail=f"No questions have been harvested for {subject} grade {grade} yet.",
        )
    return {"subject": subject, "grade": grade, "units": units}


# What it does: Builds a chapter test or a full paper out of real questions.
# Parameters: payload (PaperRequest) - the book, an optional chapter, and a seed to repeat it.
# Returns: Dict[str, Any] - the paper, its marks and the sources it drew on.
@router.post("/build")
def post_build(payload: PaperRequest) -> Dict[str, Any]:
    paper = question_bank.build_paper(
        subject=payload.subject,
        grade=payload.grade,
        unit=payload.unit,
        seed=payload.seed,
        seen=set(payload.seen),
    )
    # A paper being attempted must not carry its own answer key.
    for section in paper["sections"]:
        if section.get("questions"):
            section["questions"] = [
                question_bank.without_key(q, paper["seed"]) for q in section["questions"]
            ]
        for pair in section.get("pairs", []):
            pair["question"] = question_bank.without_key(pair["question"])
            if pair.get("alternative"):
                pair["alternative"] = question_bank.without_key(pair["alternative"])

    if paper["total_marks"] == 0:
        raise HTTPException(
            status_code=404,
            detail=(
                f"No questions are available for {payload.subject} grade {payload.grade}"
                + (f" chapter {payload.unit}." if payload.unit else ".")
            ),
        )
    return paper


# What it does: Marks the objective section of an attempt.
# Parameters: payload (MarkRequest) - the book and the option chosen for each question.
# Returns: Dict[str, Any] - the result for each question, the score, and anything left unmarked.
@router.post("/mark")
def post_mark(payload: MarkRequest) -> Dict[str, Any]:
    marked = question_bank.mark_answers(
        payload.subject, payload.grade, payload.answers, payload.seed
    )
    if not marked["results"]:
        raise HTTPException(status_code=404, detail="None of those questions are in the bank.")

    if payload.session_id:
        try:
            marked["attempt_id"] = attempt_store.save_attempt(
                session_id=payload.session_id,
                subject=payload.subject,
                grade=payload.grade,
                unit=payload.unit,
                marked=marked,
                seed=payload.seed,
                written_marks=payload.written_marks,
            )
        except Exception:
            # A paper that cannot be filed is still a paper that was marked.
            marked["attempt_id"] = None
    return marked


# What it does: Lists the papers this student has already sat.
# Parameters: session_id (str) - the student; subject, grade - narrow to one book.
# Returns: Dict[str, Any] - the attempts, newest first.
@router.get("/attempts")
def get_attempts(
    session_id: str = Query(..., min_length=1),
    subject: Optional[Subject] = None,
    grade: Optional[int] = Query(default=None, ge=9, le=10),
    limit: int = Query(default=30, ge=1, le=100),
) -> Dict[str, Any]:
    return {"attempts": attempt_store.list_attempts(session_id, subject, grade, limit)}


# What it does: Reports how a student is doing in one book, chapter by chapter.
# Parameters: session_id (str); subject (Subject); grade (int).
# Returns: Dict[str, Any] - overall marks, the trend, and each chapter weakest first.
@router.get("/progress")
def get_progress(
    session_id: str = Query(..., min_length=1),
    subject: Subject = Query(...),
    grade: int = Query(..., ge=9, le=10),
) -> Dict[str, Any]:
    return attempt_store.progress(session_id, subject, grade)
