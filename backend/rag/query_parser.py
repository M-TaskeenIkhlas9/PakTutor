"""
Parse student questions for chapter/unit number and requested content type.
"""

import re
from typing import Optional, Tuple

_CHAPTER_PATTERNS = (
    re.compile(r"\bchapter\s+(\d+)\b", re.IGNORECASE),
    re.compile(r"\bunit\s+(\d+)\b", re.IGNORECASE),
    re.compile(r"\bch\.?\s*(\d+)\b", re.IGNORECASE),
    # Maths and science books number an exercise by chapter and section: "Exercise 1.1"
    # is the first exercise of chapter 1. Without this the chapter is never read at all.
    re.compile(r"\bexercise\s*[-–]?\s*(\d{1,2})\s*[.·]\s*\d{1,2}\b", re.IGNORECASE),
    re.compile(r"\bmashq\s*[-–]?\s*(\d{1,2})\s*[.·]\s*\d{1,2}\b", re.IGNORECASE),
    # Students write the chapter in Roman Urdu and in Urdu script too.
    re.compile(r"\bbab\s*[-\s]?(\d+)\b", re.IGNORECASE),
    re.compile(r"باب\s*(\d+)"),
    re.compile(r"سبق\s*(\d+)"),
)

# Most students here type Urdu in Latin letters. A question asked that way is the same
# question, and it should reach the same pages as its English wording.
_ROMAN_URDU_TEACH = (
    "samjhao", "smjhao", "samjha do", "samjhaao", "samjhayen", "samjhaen", "samjhaiye",
    "batao", "bta do", "bata do", "btao", "bataye", "batayen", "wazahat", "wazaahat",
    "kya hai", "kia hai", "kya hota", "kia hota", "kya hain", "kia hain",
    "kaise", "kese", "kaisay", "kyun", "kyu ", "kion",
    "tareef", "tashreeh", "mtlb", "matlab",
)
_URDU_TEACH = ("سمجھا", "بتائ", "بتاؤ", "وضاحت", "کیا ہے", "کیا ہوتا", "تعریف", "کیوں", "کیسے")

_ROMAN_URDU_KINDS = {
    "numericals": ("hal karo", "hal kro", "sawal hal", "numerical hal"),
    "mcq": ("mcqs", "درست جواب", "sahi jawab"),
    "short_questions": ("chhote sawal", "chote sawal", "mukhtasar"),
    "long_questions": ("lambe sawal", "tafseeli", "tafsili"),
    "exercise": ("mashq", "mashqain", "مشق"),
}


_GRADE_PATTERNS = (
    re.compile(r"\b(?:class|grade|std)\s*[-\s]?(9|10)\b", re.IGNORECASE),
    re.compile(r"\b(9|10)\s*(?:th|st|nd|rd)\s*(?:class|grade)\b", re.IGNORECASE),
    re.compile(r"\b(9th|10th)\b", re.IGNORECASE),
)
# Matric Part I is grade 9, Part II is grade 10.
_PART_TO_GRADE = ((r"\bpart\s*(?:1|i|one)\b", 9), (r"\bpart\s*(?:2|ii|two)\b", 10))


# "What is on page 74?" names the exact place in the book. Searching for it by meaning
# finds pages about page numbers, not the page itself.
_PAGE_PATTERNS = (
    re.compile(r"\bpage\s*(?:no\.?|number)?\s*[:#]?\s*(\d{1,4})\b", re.IGNORECASE),
    re.compile(r"\bsafha\s*(?:no\.?)?\s*(\d{1,4})\b", re.IGNORECASE),
    re.compile(r"\bp\.\s*(\d{1,4})\b", re.IGNORECASE),
    re.compile(r"صفحہ\s*(\d{1,4})"),
)


# What it does: Reads a page number a student names in their question.
# Parameters: question (str) - raw student message.
# Returns: Optional[int] - the page, or None when none is named.
def parse_page(question: str) -> Optional[int]:
    text = question or ""
    for pattern in _PAGE_PATTERNS:
        match = pattern.search(text)
        if match:
            page = int(match.group(1))
            # A four-figure page is a typo or a test; no school textbook runs that long.
            if 1 <= page <= 1200:
                return page
    return None


# What it does: Reads the class/grade a student names in their question.
# Parameters: question (str) - raw student message.
# Returns: Optional[int] - 9 or 10, or None when no class is mentioned.
def parse_grade(question: str) -> Optional[int]:
    text = (question or "").lower()
    for pattern in _GRADE_PATTERNS:
        match = pattern.search(text)
        if match:
            return int(match.group(1).replace("th", ""))
    for pattern, grade in _PART_TO_GRADE:
        if re.search(pattern, text):
            return grade
    return None


# What it does: Extracts chapter (or unit) number and content type from a natural-language question.
# Parameters: question (str) - raw student message.
# Returns: Tuple[Optional[int], Optional[str]] - (chapter_number, content_type slug or None).
def parse_query(question: str) -> Tuple[Optional[int], Optional[str]]:
    question_lower = (question or "").lower()
    chapter: Optional[int] = None
    for pattern in _CHAPTER_PATTERNS:
        match = pattern.search(question_lower)
        if match:
            chapter = int(match.group(1))
            break

    content_type: Optional[str] = None
    # "Numericals" is what students call the calculation problems at the end of a unit.
    wants_numericals = any(
        word in question_lower
        for word in (
            "numerical",
            "numericals",
            "numaricals",
            "numerical problem",
            "numerical response",
            "solve the problem",
            "solved problems",
        )
        + _ROMAN_URDU_KINDS["numericals"]
    )
    wants_mcq = any(
        word in question_lower
        for word in (
            "mcq", "mcqs", "multiple choice", "option", "objective", "tick the correct",
            "quiz", "quizz", "quiz bana", "test bana", "sawal bana",
        )
        + _ROMAN_URDU_KINDS["mcq"]
    )
    wants_short = (
        ("short" in question_lower and any(w in question_lower for w in ("question", "questoin", "questio")))
        or any(
            word in question_lower
            for word in ("short question", "short questions", "short q", "short answer", "questoins", "questoin")
            + _ROMAN_URDU_KINDS["short_questions"]
        )
    )
    wants_long = any(
        word in question_lower
        for word in ("long question", "long questions", "long q") + _ROMAN_URDU_KINDS["long_questions"]
    )
    wants_exercise = "exercise" in question_lower or any(
        word in question_lower for word in _ROMAN_URDU_KINDS["exercise"]
    )
    wants_answers = any(
        w in question_lower for w in ("answer", "answers of", "answer of", "jawab", "jawaab")
    )

    if wants_numericals:
        content_type = "numericals"
    elif wants_short:
        content_type = "short_questions"
    elif wants_long:
        content_type = "long_questions"
    elif wants_mcq:
        content_type = "mcq"
    elif wants_exercise and wants_answers and "short" not in question_lower and "long" not in question_lower:
        content_type = "mcq"
    elif wants_exercise:
        content_type = "exercise"
    elif any(word in question_lower for word in ("explain", "describe", "what is", "define")):
        content_type = "theory"
    elif any(word in question_lower for word in _ROMAN_URDU_TEACH):
        content_type = "theory"
    elif any(word in (question or "") for word in _URDU_TEACH):
        content_type = "theory"

    return chapter, content_type
