"""
Evaluate student quiz answers and produce score + weak area feedback.
"""

from typing import Any, Dict, List


# What it does: Compares quiz answers and returns detailed evaluation feedback and weak areas.
# Parameters: questions (List[Dict[str, Any]]), user_answers (Dict[str, str]), topic (str) - quiz inputs.
# Returns: Dict[str, Any] - score, counts, feedback list, and weak_areas list.
def evaluate_quiz_answers(
    questions: List[Dict[str, Any]],
    user_answers: Dict[str, str],
    topic: str,
) -> Dict[str, Any]:
    try:
        total = len(questions)
        if total == 0:
            return {
                "score": 0.0,
                "correct_count": 0,
                "total": 0,
                "feedback": [],
                "weak_areas": [topic] if topic else [],
            }

        correct_count = 0
        feedback: List[Dict[str, Any]] = []
        weak_areas: List[str] = []

        for question in questions:
            qid = str(question.get("id", ""))
            question_text = question.get("question", "")
            correct_option = str(question.get("correct", "")).upper()
            explanation = str(question.get("explanation", "")).strip()
            selected_option = str(user_answers.get(qid, "")).upper().strip()

            is_correct = selected_option == correct_option
            if is_correct:
                correct_count += 1
            else:
                if topic and topic not in weak_areas:
                    weak_areas.append(topic)

            feedback.append(
                {
                    "id": question.get("id"),
                    "question": question_text,
                    "selected": selected_option or None,
                    "correct": correct_option,
                    "is_correct": is_correct,
                    "explanation": explanation
                    if explanation
                    else "Review this concept from your textbook for better understanding.",
                }
            )

        score = round((correct_count / total) * 100, 2)
        return {
            "score": score,
            "correct_count": correct_count,
            "total": total,
            "feedback": feedback,
            "weak_areas": weak_areas,
        }
    except Exception as exc:
        raise RuntimeError(f"Failed to evaluate quiz answers: {exc}") from exc
