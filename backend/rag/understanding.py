"""
Work out what a student is actually asking for.

The old parser was a list of literal keywords - "mcq", "short question", "numaricals". It
only understood phrasings someone had thought to write down in advance, which is not how a
struggling student types. Measured against twelve realistic phrasings it understood one:

    give me solution of exercise 1.1 question 2   understood
    q2 ka answer                                  missed
    how do i do number 3 part iii                 missed
    sawal no 2                                    missed
    i don't understand negative exponents         missed
    aur agla wala?                                missed

A miss is not a blank screen - the search still runs on her words - but the routing is lost,
so the app no longer knows which unit, which kind of content, or which question she meant,
and it guesses.

So the reading happens in two stages. The patterns run first because they are free, instant
and accurate when they fire. When they come up short, one small model call reads the question
instead, in whatever language and spelling it was typed. Then the thread fills in whatever is
still blank, because "aur agla wala?" only means anything next to the question before it.
"""

import json
import re
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional

from backend.rag.query_parser import parse_grade, parse_page, parse_query

# What a question can be asking us to do. The old parser only had "which kind of content",
# which cannot tell "solve question 2 for me" from "give me questions like question 2".
INTENTS = ("solve", "explain", "practice", "list", "check", "simpler")

CONTENT_TYPES = ("exercise", "mcq", "numericals", "short_questions", "long_questions", "theory")

# Cheap and fast; this call only has to read one sentence. The budget is wider than the
# reply needs because these models think before they answer, and a tight cap gets spent on
# the thinking, leaving nothing to parse.
_PARSE_MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
_PARSE_TOKENS = 900

_INSTRUCTIONS = """You read one line typed by a Pakistani student in grade 9 or 10 and work out what they want.
They write in English, Roman Urdu, Urdu script, or a mix, and they misspell things.

Reply with JSON only, no other text, with these keys. Use null for anything the student did
not say. Never guess a number they did not give.

  "unit": the unit or chapter number, as an integer.
  "exercise": the exercise label as printed, such as "1.1" or "2.3". A string.
  "question": the question number inside that exercise, as an integer.
  "part": the sub-part label, lowercase, such as "ii" or "b". A string.
  "page": a page number they named, as an integer.
  "grade": 9 or 10, only if they said which class.
  "content_type": one of "exercise", "mcq", "numericals", "short_questions",
      "long_questions", "theory". What kind of material they are pointing at.
  "intent": one of "solve", "explain", "practice", "list", "check", "simpler".
      "solve" - work this problem out for me.
      "explain" - teach me this idea, or tell me why.
      "practice" - give me questions to try.
      "list" - show me what is there.
      "check" - is my answer right.
      "simpler" - I did not understand your last explanation, say it again more simply.
  "topic": a short English phrase naming the subject matter, for searching. Translate Roman
      Urdu and Urdu into English here. Null if they named no topic.
  "language": "english", "roman_urdu" or "urdu" - what they typed in.
  "follow_up": true if the line only makes sense next to the previous question, such as
      "and the next one?", "why did you do that", "ab iska matlab".

Examples.
"sawal no 2" -> {"unit":null,"exercise":null,"question":2,"part":null,"page":null,"grade":null,"content_type":null,"intent":"solve","topic":null,"language":"roman_urdu","follow_up":true}
"how do i do number 3 part iii" -> {"unit":null,"exercise":null,"question":3,"part":"iii","page":null,"grade":null,"content_type":null,"intent":"solve","topic":null,"language":"english","follow_up":true}
"i don't understand negative exponents" -> {"unit":null,"exercise":null,"question":null,"part":null,"page":null,"grade":null,"content_type":"theory","intent":"explain","topic":"negative exponents","language":"english","follow_up":false}
"exercise 1.1 ke mcqs do" -> {"unit":1,"exercise":"1.1","question":null,"part":null,"page":null,"grade":null,"content_type":"mcq","intent":"list","topic":null,"language":"roman_urdu","follow_up":false}
"aur is jaisa ek aur" -> {"unit":null,"exercise":null,"question":null,"part":null,"page":null,"grade":null,"content_type":null,"intent":"practice","topic":null,"language":"roman_urdu","follow_up":true}
"""


@dataclass
class Intent:
    """Everything we managed to work out about one question."""

    unit: Optional[int] = None
    exercise: Optional[str] = None
    question: Optional[int] = None
    part: Optional[str] = None
    page: Optional[int] = None
    grade: Optional[int] = None
    content_type: Optional[str] = None
    intent: str = "explain"
    topic: Optional[str] = None
    language: str = "english"
    follow_up: bool = False
    # "and the next one?" means the question after the last one, not the last one again.
    wants_next: bool = False
    # Where to pick a part-finished exercise up from. A long exercise does not fit in one
    # reply, so the reply says where it stopped and this is how "next" knows what that meant.
    resume_from: Optional[int] = None
    # True when the student said outright what she wanted - "practise", "next", "is my
    # answer right" - rather than the intent being inferred from what else was in the line.
    # A model reading the same words is guessing where this is not.
    intent_was_stated: bool = False
    # How we got here, for the debug log and for deciding how much to trust it.
    read_by: str = "patterns"
    missing: List[str] = field(default_factory=list)

    # What it does: True when the student pointed at one specific question.
    # Parameters: None.
    # Returns: bool.
    def names_a_question(self) -> bool:
        return self.question is not None or self.exercise is not None

    # What it does: A one-line summary for the debug log.
    # Parameters: None.
    # Returns: str.
    def describe(self) -> str:
        bits = [f"{k}={v}" for k, v in (
            ("unit", self.unit), ("ex", self.exercise), ("q", self.question),
            ("part", self.part), ("page", self.page), ("type", self.content_type),
            ("resume", self.resume_from),
            ("intent", self.intent), ("lang", self.language),
        ) if v is not None]
        return f"{' '.join(bits)} via {self.read_by}"


# "exercise 1.1", "ex 2.3", "mashq 1.1".
_EXERCISE = re.compile(r"(?i)\b(?:exercise|excercise|exercse|ex\.?|mashq)\s*[-–]?\s*(\d{1,2}\.\d{1,2})\b")
# A bare "1.1" only counts when the student is clearly talking about exercises.
_BARE_EXERCISE = re.compile(r"\b(\d{1,2}\.\d{1,2})\b")
_QUESTION_NO = re.compile(
    r"(?i)\b(?:question|questoin|ques|q|sawal|sawaal)\s*(?:number|no\.?|nmbr|#)?\s*(\d{1,2})\b"
)
# "number 3", "no. 5" on their own. Weaker evidence, so it only applies when the line has
# not already named an exercise like 1.1, whose digits would otherwise be read as a question.
_BARE_NUMBER = re.compile(r"(?i)\b(?:number|num|no\.?|#)\s*(\d{1,2})\b")
# A line carrying real notation is a problem to work, whatever words surround it.
_NOTATION = re.compile(r"[\^√∛±×÷]|\d\s*/\s*\d|\b\d+\s*\^|\\frac|\$")
_PART_LABEL = re.compile(r"(?i)\bpart\s*\(?([ivx]{1,4}|[a-h])\)?\b|\(\s*([ivx]{1,4})\s*\)")

# Words that say what the student wants done, in all three languages they write in.
_WANTS = (
    # First, because "I still don't understand, explain it again" contains the markers for
    # explain as well, and the second time of asking is a different request from the first.
    ("simpler", ("still don't", "still dont", "still not", "didn't understand", "dont get it",
                 "don't get it", "not clear", "confusing", "simpler", "simplest", "easier",
                 "go slower", "one more time", "samajh nahi", "samaj nahi", "samjh nahi",
                 "phir se", "dobara", "asan", "aasan", "asaan")),
    ("practice", ("practice", "more like this", "one more", "aur do", "jaisa aur", "aur sawal",
                  "give me questions", "aur ek", "mashq karao", "aur practice")),
    ("check", ("is my answer", "am i right", "mera jawab", "sahi hai", "check karo", "correct hai")),
    ("solve", ("solve", "solution", "hal karo", "hal batao", "kaise karein", "kaise kare",
               "how do i do", "work out", "step by step", "steps batao", "karke dikhao")),
    ("list", ("list all", "show me all", "sab dikhao", "saray dikhao", "give me all",
              "kitne hain", "how many are there")),
    ("explain", ("explain", "samjha", "samajh", "what is", "why", "kyun", "kyu", "matlab",
                 "define", "describe", "kya hai", "kya hota")),
)


# What it does: Reads everything the patterns can see, without calling a model.
# Parameters: question (str).
# Returns: Intent.
def read_with_patterns(question: str) -> Intent:
    text = question or ""
    lowered = text.lower()

    chapter, content_type = parse_query(text)
    found = Intent(
        unit=chapter,
        grade=parse_grade(text),
        page=parse_page(text),
        content_type=content_type,
        read_by="patterns",
    )

    match = _EXERCISE.search(text)
    if match:
        found.exercise = match.group(1)
    elif content_type == "exercise":
        bare = _BARE_EXERCISE.search(text)
        if bare:
            found.exercise = bare.group(1)
    if found.exercise and found.unit is None:
        found.unit = int(found.exercise.split(".")[0])

    match = _QUESTION_NO.search(text)
    if match:
        found.question = int(match.group(1))
    else:
        match = _BARE_NUMBER.search(text)
        if match:
            found.question = int(match.group(1))
    match = _PART_LABEL.search(text)
    if match:
        found.part = (match.group(1) or match.group(2) or "").lower() or None

    if _NEXT.search(text):
        # "next" is not a request for something new, whatever else is in the line.
        found.follow_up = True
        found.wants_next = True
        found.intent = "solve"
        found.intent_was_stated = True
    for name, markers in _WANTS:
        if found.intent_was_stated:
            break
        if any(marker in lowered for marker in markers):
            found.intent = name
            found.intent_was_stated = True
            break
    if found.intent_was_stated:
        pass
    else:
        # Pointing at one question means solve it; pointing at an exercise or a kind of
        # content without singling one out means show me what is in there.
        if found.question is not None or _NOTATION.search(text):
            found.intent = "solve"
        elif found.exercise or found.content_type in ("mcq", "short_questions", "long_questions"):
            found.intent = "list"
        else:
            found.intent = "explain"

    # An expression typed out is a problem to work, never a topic to read about, whatever
    # Urdu question word happened to sit next to it.
    if _NOTATION.search(text) and found.content_type == "theory":
        found.content_type = None

    from backend.rag.roman_urdu import looks_roman_urdu

    if re.search(r"[؀-ۿ]", text):
        found.language = "urdu"
    elif looks_roman_urdu(text):
        found.language = "roman_urdu"

    found.missing = [
        name for name, value in (
            ("unit", found.unit), ("content_type", found.content_type), ("topic", None),
        ) if value is None
    ]
    return found


# Words that describe the asking rather than the subject, so finding one of these tells the
# search nothing about what to look for.
_JUST_ASKING = frozenset({
    "explain", "describe", "question", "questions", "answer", "answers", "textbook",
    "chapter", "understand", "example", "examples", "summarise", "summarize", "simpler",
    "practise", "practice", "solution", "solutions", "exercise", "problem", "problems",
})


# What it does: True when the question carries an English word the search can work with.
# Parameters: question (str).
# Returns: bool.
def _has_a_searchable_word(question: str) -> bool:
    words = re.findall(r"[a-z]{6,}", (question or "").lower())
    return any(word not in _JUST_ASKING for word in words)


# What it does: True when the patterns found too little to route the question.
# Parameters: found (Intent), question (str).
# Returns: bool.
#
# This gate decides whether a question costs an extra model call, so it has to stay shut
# most of the time. The call earns its keep in exactly two situations: when we have nothing
# to search on at all, and when the question is in Urdu, where pulling an English topic out
# of it is worth far more than anything the patterns can do - the embedding model has never
# seen Roman Urdu but knows "photosynthesis" perfectly well.
def needs_a_closer_read(found: Intent, question: str) -> bool:
    # Anything naming a page, an exercise or a question number is addressed well enough.
    if found.page is not None or found.names_a_question():
        return False
    # A unit plus a kind of content is already a complete instruction, in any language.
    if found.unit is not None and found.content_type is not None:
        return False
    if found.language in ("roman_urdu", "urdu"):
        return True
    # An English question that names its own subject needs no help: the search reads it
    # directly, and a unit number it never gave us is not ours to invent.
    return not _has_a_searchable_word(question)


# What it does: Asks a small model to read the question when the patterns came up short.
# Parameters: question (str).
# Returns: Optional[Dict[str, Any]] - the parsed JSON, or None when the call failed.
def read_with_model(question: str) -> Optional[Dict[str, Any]]:
    from langchain_core.messages import HumanMessage, SystemMessage

    from backend.rag.llm import invoke_chat

    try:
        reply = invoke_chat(
            [SystemMessage(content=_INSTRUCTIONS), HumanMessage(content=(question or "").strip())],
            temperature=0,
            max_tokens=_PARSE_TOKENS,
            models=list(_PARSE_MODELS),
        )
    except Exception:
        # Understanding is a help, not a gate. A failure here leaves the patterns in charge.
        return None

    match = re.search(r"\{[\s\S]*\}", reply or "")
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


# What it does: Folds a model's reading into what the patterns already found.
# Parameters: found (Intent) - the pattern reading, which wins where the two disagree;
#             parsed (Dict[str, Any]) - the model's JSON.
# Returns: Intent.
def merge(found: Intent, parsed: Dict[str, Any]) -> Intent:
    def whole(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        return number if number > 0 else None

    def words(value):
        text = str(value or "").strip()
        return text or None

    merged = replace(found, read_by="patterns+model")
    # The patterns are exact where they fire, so they are only filled in, never overruled.
    merged.unit = found.unit if found.unit is not None else whole(parsed.get("unit"))
    merged.exercise = found.exercise or words(parsed.get("exercise"))
    merged.question = found.question if found.question is not None else whole(parsed.get("question"))
    merged.part = found.part or (words(parsed.get("part")) or "").lower() or None
    merged.page = found.page if found.page is not None else whole(parsed.get("page"))

    grade = whole(parsed.get("grade"))
    merged.grade = found.grade if found.grade is not None else (grade if grade in (9, 10) else None)

    kind = words(parsed.get("content_type"))
    if found.content_type is None and kind in CONTENT_TYPES:
        merged.content_type = kind

    wanted = words(parsed.get("intent"))
    # Only where the student did not say outright. Asked to read "next", the model answers
    # "practice" - a fair guess with no thread in front of it, and wrong: she was told to
    # say "next" to carry on, and got a fresh question instead of the rest of her exercise.
    if wanted in INTENTS and not found.intent_was_stated:
        merged.intent = wanted

    merged.topic = found.topic or words(parsed.get("topic"))
    language = words(parsed.get("language"))
    if found.language == "english" and language in ("english", "roman_urdu", "urdu"):
        merged.language = language
    merged.follow_up = bool(parsed.get("follow_up")) or found.follow_up

    if merged.exercise and merged.unit is None:
        try:
            merged.unit = int(str(merged.exercise).split(".")[0])
        except ValueError:
            pass
    return merged


# What it does: Fills the blanks from the conversation, so a follow-up keeps its place.
# Parameters: found (Intent), history (List[Dict[str, Any]]) - recent turns.
# Returns: Intent.
def carry_from_thread(found: Intent, history: Optional[List[Dict[str, Any]]]) -> Intent:
    if not history:
        return found

    # The thread is fetched before the current question is saved, so every user message
    # here is an earlier one. Walk them newest first: the nearest question is the one
    # "and the next one?" is asking about.
    # Where the last answer stopped. This is stated in the reply, not in anything the
    # student typed, so it is the one thing worth reading out of the assistant's own words.
    if found.follow_up or found.wants_next:
        for message in reversed(history):
            if (message.get("role") or "") != "assistant":
                continue
            said = str(message.get("content") or "")
            stopped = _SOLVED_UP_TO.search(said)
            unfinished = _RAN_OUT_BEFORE.search(said)
            if stopped:
                found.resume_from = int(stopped.group(1)) + 1
                found.intent = "solve"
            elif unfinished:
                # It never finished that one, so it is still the question to do.
                found.resume_from = int(unfinished.group(1))
                found.intent = "solve"
            break

    earlier = [m for m in history if (m.get("role") or "") == "user"]
    for message in reversed(earlier):
        previous = read_with_patterns(str(message.get("content") or ""))
        if found.exercise is None:
            found.exercise = previous.exercise
        if found.unit is None:
            found.unit = previous.unit
        if found.content_type is None:
            found.content_type = previous.content_type
        if found.grade is None:
            found.grade = previous.grade
        # "and the next one?" means the next question of the same exercise.
        if found.question is None and found.follow_up and previous.question is not None:
            found.question = previous.question + 1 if found.wants_next else previous.question
        if found.exercise is not None and found.unit is not None and found.content_type is not None:
            break
    return found


# The lines an unfinished exercise ends on, written by finish_cleanly. The first says how
# far it got; the second says it did not finish the one it was on, so that one comes again.
_SOLVED_UP_TO = re.compile(r"(?i)solved up to question\s*(\d{1,2})")
_RAN_OUT_BEFORE = re.compile(r"(?i)ran out of room before question\s*(\d{1,2})")

_NEXT = re.compile(
    r"(?i)\b(?:next|agla|aglay|agle|another|aur ek|aur aik|following|carry on|continue|"
    r"aage|baqi|baaki)\b"
)


# What it does: Reads a student's question as well as we can, in the cheapest way that works.
# Parameters: question (str); history (List[Dict[str, Any]]) - recent turns; use_model (bool)
#             - allow the model call when the patterns come up short.
# Returns: Intent.
def understand(
    question: str,
    history: Optional[List[Dict[str, Any]]] = None,
    *,
    use_model: bool = True,
) -> Intent:
    found = read_with_patterns(question)
    if use_model and needs_a_closer_read(found, question):
        parsed = read_with_model(question)
        if parsed:
            found = merge(found, parsed)
    return carry_from_thread(found, history)
