"""
Quiz generation and evaluation endpoints.
"""

from typing import Any, Dict, List, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.agents.evaluator_agent import evaluate_quiz_answers
from backend.agents.quiz_agent import generate_quiz
from backend.rag.llm import DailyLimitReached
from backend.agents.topic_tracker import (
    increment_quizzes_evaluated,
    increment_quizzes_generated,
    update_tracker,
)

router = APIRouter()


class QuizGenerateRequest(BaseModel):
    topic: str = Field(..., min_length=1)
    subject: Literal["physics", "chemistry", "biology", "mathematics"]
    difficulty: Literal["easy", "medium", "hard"]
    grade: Literal[9, 10] | None = None


class QuizEvaluateRequest(BaseModel):
    questions: List[Dict[str, Any]] = Field(..., min_length=1)
    user_answers: Dict[str, str]
    session_id: str = Field(..., min_length=1)
    topic: str = Field(..., min_length=1)


# What it does: Creates a new 5-question MCQ set for the requested topic and subject.
# Parameters: payload (QuizGenerateRequest) - topic, subject, and difficulty from the client.
# Returns: Dict[str, Any] - validated quiz JSON including questions and topic label.
@router.post("/generate")
def post_quiz_generate(payload: QuizGenerateRequest) -> Dict[str, Any]:
    try:
        quiz = generate_quiz(
            topic=payload.topic,
            subject=payload.subject,
            difficulty=payload.difficulty,
            grade=payload.grade,
        )
        increment_quizzes_generated()
        return quiz
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DailyLimitReached as exc:
        raise HTTPException(
            status_code=429,
            detail=(
                "Today's free question limit has run out. Quizzes come back when the allowance "
                "resets, later today or tomorrow."
            ),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate quiz: {exc}",
        ) from exc


# What it does: Scores submitted answers, updates weak-topic tracking, and returns feedback.
# Parameters: payload (QuizEvaluateRequest) - questions, answers, session, and topic metadata.
# Returns: Dict[str, Any] - score breakdown, per-question feedback, and weak_areas list.
@router.post("/evaluate")
def post_quiz_evaluate(payload: QuizEvaluateRequest) -> Dict[str, Any]:
    if len(payload.questions) != 5:
        raise HTTPException(
            status_code=400,
            detail="Evaluation requires exactly 5 questions from the generated quiz.",
        )
    try:
        result = evaluate_quiz_answers(
            questions=payload.questions,
            user_answers=payload.user_answers,
            topic=payload.topic,
        )
        update_tracker(
            session_id=payload.session_id,
            topic=payload.topic,
            score=float(result.get("score", 0.0)),
        )
        increment_quizzes_evaluated()
        return result
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to evaluate quiz: {exc}",
        ) from exc
