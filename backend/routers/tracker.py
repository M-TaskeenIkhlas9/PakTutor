"""
Weak-topic tracker endpoint for per-session quiz analytics.
"""

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.agents.topic_tracker import get_weak_topics

router = APIRouter()


class WeakTopicItem(BaseModel):
    topic: str
    average_score: float


class WeakTopicsResponse(BaseModel):
    session_id: str = Field(..., min_length=1)
    weak_topics: List[WeakTopicItem]


# What it does: Returns topics where the student average quiz score is below 60% for a session.
# Parameters: session_id (str) - query string identifying the student session.
# Returns: WeakTopicsResponse - session id and list of weak topic records.
@router.get("/weak-topics", response_model=WeakTopicsResponse)
def get_weak_topics_endpoint(
    session_id: str = Query(..., min_length=1, description="Client session UUID"),
) -> WeakTopicsResponse:
    try:
        raw: List[Dict[str, Any]] = get_weak_topics(session_id)
        items = [WeakTopicItem(**row) for row in raw]
        return WeakTopicsResponse(session_id=session_id, weak_topics=items)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to load weak topics: {exc}",
        ) from exc
