"""
Generate textbook-grounded MCQ quizzes using Groq.
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from backend.rag.llm import DailyLimitReached, build_chat_client, invoke_chat

from backend.rag import question_bank
from backend.rag.generator import format_context
from backend.rag.retriever import retrieve_relevant_chunks

_backend_dir = Path(__file__).resolve().parent.parent
load_dotenv(_backend_dir / ".env")

QUIZ_SYSTEM_PROMPT = """You are a quiz generator for Pakistani FSc/Matric students.
Generate exactly 5 multiple choice questions on the given topic.
Each question must have 4 options (A, B, C, D) with exactly one correct answer.
Base questions ONLY on Pakistani textbook content.
Return ONLY valid JSON in this exact format:
{
  "topic": "topic name",
  "questions": [
    {
      "id": 1,
      "question": "question text",
      "options": {"A": "...", "B": "...", "C": "...", "D": "..."},
      "correct": "A",
      "explanation": "why this answer is correct"
    }
  ]
}"""


# What it does: Builds a Groq chat client configured for quiz generation.
# Parameters: None (model list and fallbacks come from backend.rag.llm).
# Returns: ChatGroq - initialized LLM client instance for the primary model.
def build_quiz_llm_client():
    from backend.rag.llm import get_chat_model_candidates

    return build_chat_client(get_chat_model_candidates()[0], temperature=0.1, max_tokens=4096)


# What it does: Validates the generated quiz JSON structure and required fields.
# Parameters: quiz_data (Dict[str, Any]) - parsed JSON object returned by model.
# Returns: Dict[str, Any] - validated normalized quiz object.
def validate_quiz_structure(quiz_data: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(quiz_data, dict):
        raise ValueError("Quiz output must be a JSON object.")

    topic = quiz_data.get("topic")
    questions = quiz_data.get("questions")
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Quiz must include a non-empty 'topic' string.")
    if not isinstance(questions, list) or len(questions) != 5:
        raise ValueError("Quiz must contain exactly 5 questions.")

    for idx, item in enumerate(questions, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Question {idx} must be an object.")

        raw_id = item.get("id")
        if isinstance(raw_id, bool):
            raise ValueError(f"Question {idx}: id must be an integer.")
        if isinstance(raw_id, int):
            qid = raw_id
        elif isinstance(raw_id, float) and abs(raw_id - int(raw_id)) < 1e-9:
            qid = int(raw_id)
        elif isinstance(raw_id, str) and raw_id.strip().lstrip("-").isdigit():
            qid = int(raw_id.strip())
        else:
            raise ValueError(f"Question {idx}: id must be an integer, got {raw_id!r}.")
        item["id"] = qid

        if not isinstance(item.get("question"), str) or not item["question"].strip():
            raise ValueError(f"Question {idx} must have non-empty 'question' text.")

        options = item.get("options")
        if not isinstance(options, dict):
            raise ValueError(f"Question {idx} must include 'options' object.")
        normalized_opts: Dict[str, str] = {}
        for key, val in options.items():
            if not isinstance(key, str):
                continue
            letter = key.strip().upper()[:1]
            if letter in ("A", "B", "C", "D") and isinstance(val, str) and val.strip():
                normalized_opts[letter] = val.strip()
        item["options"] = normalized_opts
        for key in ["A", "B", "C", "D"]:
            if key not in normalized_opts:
                raise ValueError(f"Question {idx} must include non-empty option '{key}'.")

        raw_correct = item.get("correct")
        letter = str(raw_correct or "").strip().upper()[:1]
        if letter not in ("A", "B", "C", "D"):
            raise ValueError(f"Question {idx} must include valid 'correct' option (A/B/C/D).")
        item["correct"] = letter

        if not isinstance(item.get("explanation"), str) or not item["explanation"].strip():
            raise ValueError(f"Question {idx} must include non-empty 'explanation'.")
    return quiz_data


# What it does: Strips markdown fences and isolates the first JSON object from raw LLM text.
# Parameters: text (str) - raw model output that may include prose or ```json blocks.
# Returns: str - substring suitable for json.loads containing a single JSON object.
def extract_json_payload(text: str) -> str:
    try:
        cleaned = (text or "").strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            return cleaned[start : end + 1]
        return cleaned
    except Exception as exc:
        raise RuntimeError(f"Failed to extract JSON payload: {exc}") from exc



# What it does: Builds a quiz from questions the board or the textbook actually printed.
# Parameters: topic (str), subject (str), grade (int) - what the student asked for.
# Returns: Optional[Dict] - a quiz of real questions, or None when the bank cannot fill one.
def quiz_from_bank(topic: str, subject: str, grade: Optional[int]) -> Optional[Dict[str, Any]]:
    if grade is None:
        return None

    matches = question_bank.match_topic(subject, grade, topic, count=5)
    if len(matches) < 5:
        return None

    questions: List[Dict[str, Any]] = []
    for index, item in enumerate(matches, start=1):
        reason = item.get("answer_reason") or ""
        where = item.get("source") or "the textbook"
        page = item.get("source_page")
        reference = f"{where}, page {page}" if page else str(where)
        questions.append(
            {
                "id": index,
                "question": item["text"],
                "options": dict(item["options"]),
                "correct": item["answer"],
                # The board prints no answer key, so the reasoning is named as ours.
                "explanation": f"{reason} (Question from {reference}.)".strip(),
                "origin": item.get("origin"),
                "reference": reference,
                "unit": item.get("unit"),
                "slo_code": item.get("slo_code"),
            }
        )
    return {
        "topic": topic,
        "questions": questions,
        "source": "real questions from the board's model papers and the textbook",
        "generated": False,
    }


# What it does: Generates a 5-question MCQ quiz for a topic/subject/difficulty and validates JSON output.
# Parameters: topic (str), subject (str), difficulty (str) - user quiz preferences.
# Returns: Dict[str, Any] - structured quiz object with topic and question list.
def generate_quiz(
    topic: str,
    subject: str,
    difficulty: str = "medium",
    grade: Optional[int] = None,
) -> Dict[str, Any]:
    if not topic or not topic.strip():
        raise ValueError("Topic is required.")
    if not subject or not subject.strip():
        raise ValueError("Subject is required.")
    if difficulty not in ["easy", "medium", "hard"]:
        raise ValueError("Difficulty must be one of: easy, medium, hard.")

    # Real questions come first: they are the wording students will meet in the
    # examination, they cost nothing to serve, and they still work when the day's
    # free allowance is spent.
    from_bank = quiz_from_bank(topic, subject, grade)
    if from_bank is not None:
        return validate_quiz_structure(from_bank)

    retrieval_query = f"{topic} {subject} class textbook lesson definitions examples"
    grounding_chunks = retrieve_relevant_chunks(
        query=retrieval_query,
        subject=subject,
        top_k=10,
        grade=grade,
    )
    textbook_block = format_context(grounding_chunks)

    prompt = (
        f"Subject: {subject}\n"
        f"Topic: {topic}\n"
        f"Difficulty: {difficulty}\n\n"
        "Use ONLY the following retrieved textbook excerpts for factual content. "
        "If a fact is not in the excerpts, do not invent it—choose a simpler question that the text supports.\n\n"
        f"{textbook_block}\n\n"
        "Generate exactly 5 MCQs and return only valid JSON."
    )

    try:
        raw_text = invoke_chat(
            [
                SystemMessage(content=QUIZ_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ],
            temperature=0.1,
            max_tokens=4096,
        )
        payload = extract_json_payload(raw_text)
        quiz_json = json.loads(payload)
        return validate_quiz_structure(quiz_json)
    except DailyLimitReached:
        raise
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Quiz model did not return valid JSON: {exc}") from exc
    except Exception as exc:
        raise RuntimeError(f"Failed to generate quiz: {exc}") from exc
