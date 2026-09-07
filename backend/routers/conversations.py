"""
Endpoints for a student's saved study sessions.
"""

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.agents.conversation_store import (
    delete_conversation,
    get_conversation,
    list_conversations,
    owns_conversation,
)

router = APIRouter()


class ConversationSummary(BaseModel):
    id: int
    subject: Optional[str] = None
    grade: Optional[int] = None
    title: Optional[str] = None
    message_count: int = 0
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ConversationMessage(BaseModel):
    role: str
    content: str
    sources: List[Dict[str, Any]] = []
    created_at: Optional[str] = None


class ConversationDetail(ConversationSummary):
    messages: List[ConversationMessage] = []


# What it does: Lists this student's saved study sessions, newest first.
# Parameters: session_id (str), subject (Optional[str]), grade (Optional[int]), limit (int).
# Returns: List[ConversationSummary].
@router.get("", response_model=List[ConversationSummary])
def get_conversations(
    session_id: str = Query(..., min_length=1),
    subject: Optional[Literal["physics", "chemistry", "biology", "mathematics"]] = None,
    grade: Optional[int] = Query(default=None, ge=9, le=10),
    limit: int = Query(default=50, ge=1, le=200),
) -> List[ConversationSummary]:
    try:
        rows = list_conversations(session_id, limit=limit, subject=subject, grade=grade)
        return [ConversationSummary(**row) for row in rows]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to list conversations: {exc}") from exc


# What it does: Reopens one saved session with all of its messages.
# Parameters: conversation_id (int), session_id (str).
# Returns: ConversationDetail.
@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_one(conversation_id: int, session_id: str = Query(..., min_length=1)) -> ConversationDetail:
    if not owns_conversation(conversation_id, session_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    data = get_conversation(conversation_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    data.pop("session_id", None)
    data["message_count"] = len(data.get("messages", []))
    return ConversationDetail(**data)


# What it does: Deletes one saved session.
# Parameters: conversation_id (int), session_id (str).
# Returns: Dict[str, bool].
@router.delete("/{conversation_id}")
def remove(conversation_id: int, session_id: str = Query(..., min_length=1)) -> Dict[str, bool]:
    if not owns_conversation(conversation_id, session_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    delete_conversation(conversation_id)
    return {"deleted": True}
