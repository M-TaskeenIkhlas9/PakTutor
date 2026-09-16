"""
Recognise a block of questions by its shape rather than its heading.

Textbooks print "EXERCISE 1.1" as a styled graphic, and a scanner often loses it — in
the class 9 mathematics book only twelve headings out of the whole book survived. Without
the heading there was nothing to mark the page with, so pages of genuine exercise
questions were filed as ordinary text, and when a student asked for exercise 1.1 the
worked examples won the search because those were labelled.

The questions themselves scan perfectly well. This finds them by what they do: a run of
numbered items that ask something, rather than explain something.
"""

from __future__ import annotations

import re

# A numbered item at the start of a line, the way an exercise is set.
NUMBERED = re.compile(r"(?:(?<=\s)|^)(\d{1,2})[.)]\s+(?=[A-Z(])")

# An item that opens with the instruction: "Simplify each of the following."
ASKS = re.compile(
    r"^(write|find|simplify|solve|calculate|evaluate|prove|show|verify|determine|express"
    r"|use|convert|factorise|factorize|draw|state|define|identify|complete|list|explain"
    r"|describe|compare|differentiate|name|give|compute|check|arrange)\b",
    re.IGNORECASE,
)

# A word problem sets the scene first and asks at the end — "Momina walks 3.5 km/h … How
# far did she walk." Most of a mathematics exercise is written that way, and the scanner
# often loses the question mark, so the question has to be found by its words.
ASKS_LATE = re.compile(
    r"\b(how (?:far|many|much|long|old|fast)|what (?:is|are|will|would)|find the|calculate the"
    r"|work out|determine the|how do you|which of|prove that|show that|verify that)\b",
    re.IGNORECASE,
)

# A page of worked examples is a lesson, however many numbers it carries.
WORKED = re.compile(r"\bexample\s*\d|\bsolution\s*[:.]", re.IGNORECASE)

# A page opening with an exercise heading. This used to be taken as proof of the answer key
# at the back, because the headings above the real exercises are printed as graphics and the
# scanner lost nearly all of them - so a heading that survived was almost always one of the
# plain-text ones in the answers. Re-reading the maths pages with a vision model recovered
# the real headings and took that assumption with it: every genuine exercise page now opens
# with one too. What separates them is whether anything on the page asks, not whether it
# announces.
ANSWER_KEY = re.compile(r"^\s*(?:miscellaneous\s+)?exercise\s*\d", re.IGNORECASE)

# Lettered options mean multiple choice rather than written work.
OPTIONS = re.compile(r"\(?[a-d]\)\s*\S", re.IGNORECASE)


# What it does: Says whether a passage is a block of questions set for the student.
# Parameters: text (str) - the passage.
# Returns: bool - True when it asks rather than explains.
def looks_like_exercise(text: str) -> bool:
    body = " ".join((text or "").split())
    if len(body) < 80:
        return False

    marks = list(NUMBERED.finditer(body))
    if len(marks) < 2:
        return False

    asking = 0
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        item = body[mark.end() : end].strip()
        if len(item) > 15 and (ASKS.match(item) or ASKS_LATE.search(item) or item.rstrip().endswith("?")):
            asking += 1

    # An exercise asks; a worked example explains. A page doing both is a lesson.
    return asking >= 2 and asking > len(WORKED.findall(body))


# What it does: Names which kind of question block this is.
# Parameters: text (str) - the passage.
# Returns: str - "mcq" when it offers lettered options, otherwise "exercise".
def label_for(text: str) -> str:
    body = " ".join((text or "").split())
    return "mcq" if len(OPTIONS.findall(body)) >= 6 else "exercise"


# What it does: Says whether the answer key at the back of a book is what this passage is.
# Parameters: text (str) - the passage.
# Returns: bool - True for a page of bare answers.
def is_answer_key(text: str) -> bool:
    body = (text or "").strip()
    if not ANSWER_KEY.match(body):
        return False
    letters = sum(1 for ch in body if ch.isalpha())
    digits = sum(1 for ch in body if ch.isdigit())
    return digits > letters * 0.5
