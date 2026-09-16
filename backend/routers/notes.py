"""
The notebook: a student's own notes, and the mistakes she is working through.
"""

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.agents import notebook

router = APIRouter()

Subject = Literal["physics", "chemistry", "biology", "mathematics"]


class NoteIn(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=200)
    kind: Literal["note", "mistake"] = "note"
    subject: Optional[Subject] = None
    grade: Optional[int] = Field(default=None, ge=9, le=10)
    unit: Optional[int] = Field(default=None, ge=1, le=30)
    title: Optional[str] = Field(default=None, max_length=200)
    # Her own words. A mistake can be saved before she has written its takeaway, because
    # the useful moment to save it is while she is still looking at what she got wrong.
    body: str = Field(default="", max_length=8000)
    question: Optional[str] = Field(default=None, max_length=4000)
    wrong_turn: Optional[str] = Field(default=None, max_length=4000)
    fix: Optional[str] = Field(default=None, max_length=8000)
    source: Optional[str] = Field(default=None, max_length=60)
    source_ref: Optional[str] = Field(default=None, max_length=200)


class NoteEdit(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=200)
    title: Optional[str] = Field(default=None, max_length=200)
    body: Optional[str] = Field(default=None, max_length=8000)
    unit: Optional[int] = Field(default=None, ge=1, le=30)
    pinned: Optional[bool] = None
    wrong_turn: Optional[str] = Field(default=None, max_length=4000)
    fix: Optional[str] = Field(default=None, max_length=8000)


class ReviewIn(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=200)
    # Whether she got it right this time. Getting it wrong brings it back sooner.
    recalled: bool = True


# What it does: Saves a note, or a mistake she wants to come back to.
# Parameters: payload (NoteIn).
# Returns: Dict[str, Any] - the note as saved.
@router.post("")
def post_note(payload: NoteIn) -> Dict[str, Any]:
    if not payload.body.strip() and not (payload.question or "").strip():
        raise HTTPException(
            status_code=400,
            detail="A note needs something in it — either your own words or the question.",
        )
    return notebook.add_note(
        payload.session_id,
        kind=payload.kind,
        subject=payload.subject,
        grade=payload.grade,
        unit=payload.unit,
        title=payload.title,
        body=payload.body,
        question=payload.question,
        wrong_turn=payload.wrong_turn,
        fix=payload.fix,
        source=payload.source,
        source_ref=payload.source_ref,
    )


# What it does: Lists what is in her notebook.
# Parameters: session_id; subject, grade, unit, kind - narrow it; search (str); limit (int).
# Returns: Dict[str, Any] - the notes and a count of what is in the book.
@router.get("")
def get_notes(
    session_id: str = Query(..., min_length=1),
    subject: Optional[Subject] = None,
    grade: Optional[int] = Query(default=None, ge=9, le=10),
    unit: Optional[int] = Query(default=None, ge=1, le=30),
    kind: Optional[Literal["note", "mistake"]] = None,
    search: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=200, ge=1, le=500),
) -> Dict[str, Any]:
    notes: List[Dict[str, Any]] = notebook.list_notes(
        session_id,
        subject=subject,
        grade=grade,
        unit=unit,
        kind=kind,
        search=search,
        limit=limit,
    )
    return {
        "notes": notes,
        "summary": notebook.summary(session_id, subject=subject, grade=grade),
    }


# What it does: The notes it is time to be asked about again.
# Parameters: session_id; subject, grade - narrow to one book; limit (int).
# Returns: Dict[str, Any] - the notes due, longest overdue first.
#
# This is the half that makes a notebook worth keeping. Notes nobody is tested on are
# forgotten inside a week; it is the asking, not the writing, that builds the memory.
@router.get("/review")
def get_review(
    session_id: str = Query(..., min_length=1),
    subject: Optional[Subject] = None,
    grade: Optional[int] = Query(default=None, ge=9, le=10),
    limit: int = Query(default=20, ge=1, le=50),
) -> Dict[str, Any]:
    return {
        "due": notebook.due_for_review(session_id, subject=subject, grade=grade, limit=limit)
    }


# What it does: Changes a note she already wrote.
# Parameters: note_id (int); payload (NoteEdit).
# Returns: Dict[str, Any] - the note as saved.
@router.patch("/{note_id}")
def patch_note(note_id: int, payload: NoteEdit) -> Dict[str, Any]:
    note = notebook.update_note(
        note_id,
        payload.session_id,
        payload.model_dump(exclude={"session_id"}, exclude_none=True),
    )
    if note is None:
        raise HTTPException(status_code=404, detail="That note is not in your notebook.")
    return note


# What it does: Records that she has been asked about a note again.
# Parameters: note_id (int); payload (ReviewIn).
# Returns: Dict[str, Any] - the note, with its next date set.
@router.post("/{note_id}/reviewed")
def post_reviewed(note_id: int, payload: ReviewIn) -> Dict[str, Any]:
    note = notebook.mark_reviewed(note_id, payload.session_id, payload.recalled)
    if note is None:
        raise HTTPException(status_code=404, detail="That note is not in your notebook.")
    return note


# What it does: Removes a note from the book.
# Parameters: note_id (int); session_id (str).
# Returns: Dict[str, bool].
@router.delete("/{note_id}")
def delete_note(note_id: int, session_id: str = Query(..., min_length=1)) -> Dict[str, bool]:
    if not notebook.delete_note(note_id, session_id):
        raise HTTPException(status_code=404, detail="That note is not in your notebook.")
    return {"deleted": True}
