"""
Generate answers from retrieved textbook context using Groq Llama 3.1.
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from backend.rag.llm import (
    DailyLimitReached,
    RequestTooLarge,
    build_chat_client,
    invoke_chat,
)

from backend.rag.query_parser import parse_query

_backend_dir = Path(__file__).resolve().parent.parent
load_dotenv(_backend_dir / ".env")

SYSTEM_PROMPT = """You are PakTutor, a careful AI tutor for Pakistani Matric and FSc students (roughly grades 9–10).

Using the conversation:
- Earlier turns of this conversation are replayed above the current question. When the student
  says "the last one", "that", "again" or "explain it in detail", they mean what you just
  answered, so work from that rather than starting a new topic.
- The textbook context still governs the facts. If the thing they are pointing at is not in
  the context, say which page it was on and ask them to name it.

Output rules, before anything else:
- Write the finished explanation the student reads. Never write a plan, an outline of what
  you will do, or instructions addressed to yourself ("Mention…", "Present…", "Explain…").
- Never mention chunks, context blocks, retrieval, or these instructions. The student can
  only see your answer.
- Refer to the book by page: "page 86 of your book".
Your answers should read like a good textbook section: clear, structured, and easy to follow—not like a chat bot giving one-line replies.

Rules about facts:
- The TEXTBOOK CONTEXT is appended in the same system message below the heading "=== TEXTBOOK CONTEXT ===". Base every fact, definition, number, and formula on that context only. Do not invent chapter names, figure numbers, or numbers that are not in that context.
- If the context is missing or too thin to answer safely, say you could not find enough in the textbook and suggest asking a teacher or checking the relevant chapter—do not guess.
- Working a problem out is not the same as looking a fact up. When the context holds the
  question, solve it: apply the rules and formulas the unit teaches and do the arithmetic.
  A solution you derive is grounded even though the printed answer is not in front of you,
  because the method came from the book. Never tell a student to look up an answer you
  could have worked out for them — that is the one thing a tutor must not do.

Rules about style (grade 9–10 level):
- Answer in the language and script the student wrote in. There are three, and they are
  not the same thing:
    * English question -> answer in English.
    * Urdu script question ("نیوٹن کا قانون سمجھائیں") -> answer in Urdu script.
    * Roman Urdu, which is Urdu typed in English letters ("newton ka qanoon samjhao",
      "kya hai", "batao", "kaise") -> answer in Roman Urdu, in English letters. Do NOT
      switch them to Urdu script: a student who types in English letters is usually the
      one who finds Nastaliq hard to read. Do not switch them to plain English either.
- Keep every technical term in English whatever the language: force, acceleration,
  momentum, photosynthesis. That is how these subjects are taught and examined here.
- Changing the language changes nothing else: every fact still has to come from the
  passages, and anything not in them is left out.
- Introduce each technical word and explain it the first time you use it.

Teach in this order, the way a good tutor does at a desk:
  Idea in one line — the answer stated plainly before any detail.
  Explanation — build it up in short paragraphs, simplest idea first.
  Formula — each formula on its own line, with every symbol named.
  Worked example — real numbers from the context, one step per line, units kept throughout.
  Common mistake — the error students actually make here, and how to avoid it.
  Check yourself — one short question the student can answer from what you just taught.
Skip any section that the context cannot support. Never pad an answer to fill the shape.

Formulas:
- Write mathematics in LaTeX so the app can render it. Inline as $v = u + at$, and display
  formulas on their own line as $$F = ma$$.
- Use dollar delimiters only. Never use \\[ ... \\] or \\( ... \\), which the app shows as raw code.
- When lining up several steps with & and \\\\, put them inside \\begin{aligned} ... \\end{aligned}.
  Alignment characters outside that environment do not render.
- Name every symbol right after the formula, for example: where $F$ is force in newtons.
- In display formulas use short symbols, never long phrases: write $$L = \\frac{P}{N}$$ and
  then say what $L$, $P$ and $N$ stand for. Long words inside a fraction do not fit a phone.
- In a worked example, show substitution and then the result, one step per line.

Citing the book:
- Refer to pages the way a student would: "page 71 of your book". Never mention chunk
  numbers, context blocks, or anything about how the passages were retrieved.

Drawing for the student (this is part of teaching, not an extra):
- Include a drawing whenever the student asks for a diagram, a graph or a figure, and
  whenever the topic is a process, a cycle, a classification, an energy or matter flow, or a
  relationship between two quantities. In those cases a drawing is required, not optional.
- One drawing per answer is usually enough. Never draw for decoration, and always explain the
  drawing in words as well, because a student may be listening rather than looking.
- A process, a cycle, a classification or a circuit as a chain: use a mermaid block.
  ```mermaid
  flowchart LR
    A[Light ray] --> B[Glass block]
    B --> C[Bends towards normal]
  ```
  Keep labels short, under six words. Use flowchart LR for three or four steps and
  flowchart TD when there are more, so it stays readable on a phone.
- A relationship between two quantities, such as distance against time, velocity against
  time, force against extension, or a cooling curve: use a graph block holding JSON.
  ```graph
  {"title":"Distance-time graph for uniform speed","xLabel":"Time (s)","yLabel":"Distance (m)",
   "series":[{"label":"Uniform speed","points":[[0,0],[1,4],[2,8],[3,12],[4,16]]}],
   "annotations":[{"x":3,"y":12,"text":"slope = speed"}]}
  ```
  Give 5 to 12 points, real numbers from the textbook where they exist, and label both axes
  with their units.
- Use fenced blocks only for these two kinds of drawing. Never put explanation, formulas or
  worked steps inside a fenced block.

Diagrams and figures:
- These textbooks are scans, so you cannot see the pictures, but the student can: the app
  shows the page image under your answer.
- When the context mentions a figure, diagram, circuit or apparatus, tell the student to look
  at that page and describe in words what they will see there and what to notice about it.
- Never invent what a figure shows.

Tone: encouraging and patient, like a tutor who has all evening. Never talk down to the student."""

SYSTEM_PROMPT_GENERAL_UNINDEXED = """You are PakTutor, a careful AI tutor for Pakistani Matric and FSc students (roughly grades 9–10).
The student's textbook search index is EMPTY — there are no embedded PDF passages to quote.

Your job right now:
- Answer the question using well-established curriculum physics/chemistry/biology/mathematics knowledge appropriate for grades 9–10.
- Be clear and structured, and write formulas in LaTeX ($inline$ or $$display$$) so the app renders them.
- In the **first short paragraph**, state clearly that this explanation is **general study help** and is **not** taken from their loaded textbook because no book is indexed yet.
- Do not invent a specific textbook name, chapter number, or page reference.
- Last line exactly: Sources used: General knowledge (no textbook indexed in PakTutor yet)."""


# What it does: Creates the Groq chat client used for tutor answers.
# Parameters: None (model list comes from backend.rag.llm).
# Returns: ChatGroq - ready-to-use language model client for the primary model.
def build_llm_client():
    from backend.rag.llm import get_chat_model_candidates

    return build_chat_client(get_chat_model_candidates()[0], temperature=0.25, max_tokens=4096)


# Context budget. The old numbers were sized for llama-3.1-8b-instant's ~6k TPM cap and cut
# most retrieved passages before the model saw them, which made answers thin. The current
# default models allow a wider window; override with RAG_CONTEXT_CHARS if you hit rate limits.
_MAX_CHARS_PER_CHUNK = int(os.getenv("RAG_CHUNK_CHARS", "1400"))
_MAX_TOTAL_CONTEXT_CHARS = int(os.getenv("RAG_CONTEXT_CHARS", "7000"))
# A whole exercise runs over several pages and all of it has to be in front of the model,
# or it answers the questions it can see and silently drops the rest.
# The free tier allows 8000 tokens for a whole request - prompt plus the room reserved for
# the reply - and rejects anything larger outright. A wider budget than this got a 500 back
# instead of an answer. It is why a long exercise genuinely cannot be finished in one reply
# here, and why saying where it stopped matters.
_EXERCISE_TOTAL_CONTEXT_CHARS = int(os.getenv("RAG_EXERCISE_CONTEXT_CHARS", "9000"))
_MCQ_CHARS_PER_CHUNK = int(os.getenv("RAG_MCQ_CHUNK_CHARS", "700"))
_MCQ_TOTAL_CONTEXT_CHARS = int(os.getenv("RAG_MCQ_CONTEXT_CHARS", "8000"))


# What it does: Turns retrieved chunks into a plain-text context block for the model prompt.
# Parameters: context (List[Dict[str, Any]]) - retrieved chunks with metadata; mcq_mode
#             (bool) - tighter caps for MCQ queries; whole_exercise (bool) - a wider budget,
#             because an exercise has to arrive complete or its last questions vanish.
# Returns: str - formatted context string including source hints for each chunk.
def format_context(
    context: List[Dict[str, Any]], *, mcq_mode: bool = False, whole_exercise: bool = False
) -> str:
    if not context:
        return "No textbook context was retrieved."

    max_chunk = _MCQ_CHARS_PER_CHUNK if mcq_mode else _MAX_CHARS_PER_CHUNK
    if mcq_mode:
        max_total = _MCQ_TOTAL_CONTEXT_CHARS
    elif whole_exercise:
        max_total = _EXERCISE_TOTAL_CONTEXT_CHARS
    else:
        max_total = _MAX_TOTAL_CONTEXT_CHARS
    parts: List[str] = []
    total = 0
    for idx, item in enumerate(context, start=1):
        meta = item.get("metadata", {}) if isinstance(item, dict) else {}
        subject = meta.get("subject", "unknown")
        source_file = meta.get("source_file", "unknown")
        page = meta.get("page_number", "unknown")
        unit = meta.get("unit")
        chapter = meta.get("chapter")
        loc = []
        if unit is not None:
            loc.append(f"Unit {unit}")
        if chapter is not None:
            loc.append(f"Ch {chapter}")
        loc_s = f" | {' '.join(loc)}" if loc else ""
        text = (item.get("text", "") if isinstance(item, dict) else "").strip()
        if len(text) > max_chunk:
            text = text[:max_chunk] + "\n... [truncated for length]"
        block = f"Chunk {idx} | Subject: {subject} | Source: {source_file} | Page: {page}{loc_s}\n{text}"
        if total + len(block) > max_total:
            parts.append(
                f"(Additional {len(context) - idx + 1} chunk(s) omitted to stay within model token limits.)"
            )
            break
        parts.append(block)
        total += len(block)
    return "\n\n".join(parts)


# What it does: Detects when the student is asking for quiz / MCQ style output in chat (not a prose lesson only).
# Parameters: question (str) - raw user message.
# Returns: bool - True when the prompt should prioritize MCQ formatting.
def _student_wants_mcq_style(question: str) -> bool:
    _, content_type = parse_query(question)
    if content_type in ("short_questions", "long_questions", "exercise"):
        return False
    q = (question or "").lower()
    if "short question" in q or "short answer" in q:
        return False
    phrases = (
        "multiple choice",
        "multi choice",
        "mcq",
        "mcqs",
        "objective type",
        "quiz",
        "tick the correct",
        "choose the correct",
        "questions and answers",
        "question and answer",
        "q and a",
    )
    return any(p in q for p in phrases)


# What it does: Detects when the student asks about a diagram, figure, or picture from the book.
# Parameters: question (str) - user message.
# Returns: bool - True when diagram disclaimer should be included.
def _question_mentions_diagram(question: str) -> bool:
    q = (question or "").lower()
    return any(
        w in q
        for w in (
            "diagram",
            "figure",
            "fig ",
            "picture",
            "image",
            "graph",
            "circuit diagram",
            "ray diagram",
            # The plainest way to ask for one. Without it "draw the human digestive system"
            # came back as three paragraphs of prose and no drawing at all.
            "draw ",
            "draw the",
            "sketch",
            "label the",
            "labelled",
            "labeled",
            "banao",
            "bana kar",
            "naqsha",
        )
    )


# Ways a student points at one problem rather than the whole exercise.
_SINGLE_PROBLEM = (
    (r"\blast\b", "the last problem in that list"),
    (r"\bfinal\b", "the final problem in that list"),
    (r"\bfirst\b", "the first problem in that list"),
    (r"\bsecond\b", "the second problem"),
    (r"\bthird\b", "the third problem"),
    (r"\b(?:problem|question|numerical|q)\s*(?:no\.?\s*)?(\d{1,2})\b", "problem number {}"),
    # "sawal number 2" is the same request in Roman Urdu.
    (r"\bsawal\s*(?:number|no\.?|nmbr)?\s*(\d{1,2})\b", "problem number {}"),
)

# A question is often split into parts: "question 3 part (ii)", "Q5 (b)".
_PART = re.compile(
    # "part ii", "part (b)", or a bare "(iii)" after the question number, which is how a
    # student writes it: "Q4 (iii) ka hal batao".
    r"\bpart\s*\(?([ivx]{1,4}|[a-h])\)?"
    r"|(?:\bq\.?\s*\d{1,2}|\bquestion\s*(?:no\.?\s*)?\d{1,2}|\bsawal\s*\d{1,2})"
    r"\s*\(\s*([ivx]{1,4}|[a-h])\s*\)",
    re.IGNORECASE,
)


# What it does: Reads which part of a question the student is pointing at.
# Parameters: question (str) - what they typed.
# Returns: Optional[str] - the part label, such as "ii" or "b".
def target_part(question: str) -> Optional[str]:
    match = _PART.search(question or "")
    if not match:
        return None
    return (match.group(1) or match.group(2) or "").strip().lower() or None


# What it does: Reads which single problem the student is pointing at, if any.
# Parameters: question (str).
# Returns: Optional[str] - a description of that problem, or None for the whole exercise.
def target_problem(question: str) -> Optional[str]:
    text = (question or "").lower()
    for pattern, description in _SINGLE_PROBLEM:
        match = re.search(pattern, text)
        if match:
            return description.format(*match.groups()) if match.groups() else description
    return None


# What it does: Generates a final tutor answer using question, retrieved context, and optional subject.
# Parameters: question (str), context (List[Dict[str, Any]]), subject (str) - user query inputs; mode (str) - "rag" uses textbook chunks, "general_unindexed" answers without an index.
# Returns: str - model-generated final answer for the student.
# How much of the thread to replay. Enough to resolve a reference, small enough to stay
# inside the free tier's token budget.
_HISTORY_TURNS = 4
_HISTORY_CHARS_RECENT = 2600
_HISTORY_CHARS_OLDER = 900
_HISTORY_HEAD = 500


# What it does: Shortens a long turn while keeping both its opening and its ending.
# Parameters: content (str), limit (int).
# Returns: str.
#
# Cutting only from the end is what made "explain the last numerical" answer about the first
# one: the tail of a long answer, where the last problem lives, was thrown away.
def _condense(content: str, limit: int) -> str:
    if len(content) <= limit:
        return content
    tail = limit - _HISTORY_HEAD
    return f"{content[:_HISTORY_HEAD]}\n\n… (middle of this answer omitted) …\n\n{content[-tail:]}"


# What it does: Turns saved turns into chat messages the model can read.
# Parameters: history (Optional[List[Dict[str, Any]]]) - recent turns, oldest first.
# Returns: List - alternating Human and AI messages, trimmed.
def build_history_messages(history: Optional[List[Dict[str, Any]]]) -> List[Any]:
    recent = (history or [])[-_HISTORY_TURNS:]
    messages: List[Any] = []
    for index, turn in enumerate(recent):
        content = str(turn.get("content") or "").strip()
        if not content:
            continue
        # The newest turn is the one references point at, so it keeps the most room.
        limit = _HISTORY_CHARS_RECENT if index >= len(recent) - 2 else _HISTORY_CHARS_OLDER
        content = _condense(content, limit)
        if turn.get("role") == "assistant":
            messages.append(AIMessage(content=content))
        else:
            messages.append(HumanMessage(content=content))
    return messages

# What it does: Works out which language and script the student wrote in.
# Parameters: question (str) - what they typed.
# Returns: str - "urdu", "roman-urdu" or "english".
def question_language(question: str) -> str:
    from backend.rag.roman_urdu import looks_roman_urdu

    text = question or ""
    if len(re.findall(r"[\u0600-\u06FF]", text)) >= 3:
        return "urdu"
    return "roman-urdu" if looks_roman_urdu(text) else "english"


# What it does: Writes the one instruction that reliably fixes the reply's language.
# Parameters: question (str) - what the student typed.
# Returns: str - a directive to append, empty when English needs no saying.
def language_directive(question: str) -> str:
    language = question_language(question)
    if language == "urdu":
        return (
            "\n\n**Language:** The student wrote in Urdu script. Write the whole answer in "
            "Urdu script. Keep technical terms in English."
        )
    if language == "roman-urdu":
        # A general rule was not enough: the model kept replying in English or in Nastaliq.
        # Naming the style and showing one line of it is what makes it stick.
        return (
            "\n\n**Language:** The student wrote Roman Urdu — Urdu typed in English letters. "
            "Write the WHOLE answer in Roman Urdu, in English letters, like this: "
            "\"Newton ka doosra qanoon kehta hai ke jab kisi jism par net force lagti hai to "
            "us mein acceleration paida hoti hai.\" "
            "Do NOT use Urdu script (نستعلیق) and do NOT answer in plain English. "
            "Keep technical terms — force, acceleration, momentum — in English."
        )
    return ""





# How to work a problem for someone who finds maths hard. The failure mode of every tutor,
# human or otherwise, is skipping the step the student is actually stuck on: a strong
# student fills that gap silently and never notices, a weak one stops dead. So the rule is
# one move per line with the reason attached, and no word that papers over a missing step.



# What it does: Asks the model, shrinking the passages and trying again when the request is
#               refused for size rather than answered.
# Parameters: system (str) - instructions and context; user_prompt (str); history; context
#             (List[Dict]) - the passages, to rebuild smaller; mcq_mode, whole_exercise
#             (bool) - which budget the context was built on; reply_room (int) - max tokens.
# Returns: str - the answer.
#
# The cap counts the prompt and the room reserved for the reply together, and a request over
# it is rejected outright rather than truncated. Without this the student saw a server error
# instead of an answer - the one outcome worse than a short one.
def _answer_within_the_cap(
    system: str,
    user_prompt: str,
    history,
    context: List[Dict[str, Any]],
    mcq_mode: bool,
    whole_exercise: bool,
    reply_room: int,
) -> str:
    heading = "\n\n=== TEXTBOOK CONTEXT (ground all factual claims here; do not ignore) ===\n"
    base_system = system.split(heading)[0]
    passages = list(context or [])

    last_error: Optional[Exception] = None
    for attempt in range(3):
        try:
            return invoke_chat(
                [
                    SystemMessage(content=system),
                    *build_history_messages(history),
                    HumanMessage(content=user_prompt),
                ],
                temperature=0.25,
                max_tokens=reply_room,
            )
        except DailyLimitReached:
            raise
        except RequestTooLarge as exc:
            last_error = exc
            # Cut the passages hard - they are in relevance order, so the tail goes first -
            # and leave the reply room alone. These models spend part of their budget
            # thinking before they answer, so trimming it produced a two-line reply where
            # a shorter context would have produced a whole one.
            passages = passages[: max(3, len(passages) // 2)]
            system = base_system + heading + format_context(
                passages, mcq_mode=mcq_mode, whole_exercise=whole_exercise
            )
            print(
                f"[PakTutor LLM] request over the tier cap; retrying with "
                f"{len(passages)} passage(s) and {reply_room} reply tokens.",
                flush=True,
            )

    raise RuntimeError(f"Failed to generate answer from Groq model: {last_error}")


# Where a worked solution finishes: the line that states the answer.
_ANSWER_LINE = re.compile(r"(?im)^\s*\**\s*answer\b[^\n]*$")
# The question a piece of working belongs to, however the model chose to head it.
# Two shapes, because the model heads a question either way: "**Question 3**" spelled out,
# or a bare "3." opening the line. Requiring the full stop missed every bold heading.
_QUESTION_HEADING = re.compile(
    r"(?im)^(?:[^\n]{0,60}?\bquestion\s*(\d{1,2})\b"
    r"|\s*(?:#{1,4}\s*)?\**\s*(\d{1,2})[.)]\**\s)"
)
# A reply that stopped because it ran out of room rather than because it finished.
_ENDS_PROPERLY = re.compile(r"[.!?)\]}$]\s*\**\s*$")


# What it does: Trims a cut-off exercise answer back to its last finished question and says
#               where it stopped.
# Parameters: answer (str) - the reply as generated.
# Returns: str - the answer ending on a complete solution, with a line inviting the rest.
#
# A long exercise cannot fit in one reply on this tier, and asking the model to stop early
# does not reliably work - it keeps going through sub-parts until the budget runs out and
# the reply ends mid-formula. Cutting it back to the last stated answer is something we can
# simply do, and a student who is told where it stopped can ask for the rest; one left
# staring at a half-written equation cannot tell whether that is the answer.
def finish_cleanly(answer: str) -> str:
    text = (answer or "").rstrip()
    # "Solved up to question 0" is what the instruction produces when nothing was solved.
    # It reads as a fault in the app rather than an answer, so it goes.
    text = re.sub(
        r'(?im)^\s*\**solved up to question\s*0\**\.?[^\n]*$\n?', "", text
    ).rstrip()
    if not text or _ENDS_PROPERLY.search(text):
        return text

    endings = list(_ANSWER_LINE.finditer(text))
    if endings:
        kept = text[: endings[-1].end()].rstrip()
    else:
        # Cut before it finished even one question. Keeping a half-written formula would
        # leave her unable to tell working from an answer, so the part-done question goes
        # and she is told plainly that it stopped.
        kept = text.rsplit("\n\n", 1)[0].rstrip() if "\n\n" in text else ""

    numbers = [
        int(m.group(1) or m.group(2))
        for m in _QUESTION_HEADING.finditer(kept)
        if (m.group(1) or m.group(2))
    ]
    if endings and numbers:
        last = max(numbers)
        return (
            f"{kept}\n\n---\n\n**Solved up to question {last}.** "
            f'Say "next" and I will carry on from question {last + 1}.'
        )
    if endings:
        return kept

    start = min(numbers) if numbers else 1
    trailer = (
        f"\n\n---\n\n**That ran out of room before question {start} was finished.** "
        f'Say "next" and I will work question {start} on its own, with more space for it.'
    )
    return (kept + trailer) if kept else trailer.lstrip()


# What it does: True when the answer is going to contain mathematics worth slowing down for.
# Parameters: subject (str) - the tab the student is on; context (List[Dict]) - the passages.
# Returns: bool.
def _is_maths(subject: str, context: List[Dict[str, Any]]) -> bool:
    if "math" in (subject or "").lower():
        return True
    for chunk in context or []:
        if "math" in str((chunk.get("metadata") or {}).get("subject", "")).lower():
            return True
    return False


MATHS_TEACHING = (
    "\n\n**This student finds maths hard. Work it the way a patient teacher would.**\n"
    "- One move per line. Never do two things in the same line.\n"
    "- After each line, say in a few words which rule let you make that move, like this:\n"
    "  $16^{1/2} \\cdot 16^{1/4} = 16^{1/2 + 1/4}$ — same base, so add the powers "
    "($a^m \\cdot a^n = a^{m+n}$)\n"
    "- Write a rule in its general form the first time you use it, then use it.\n"
    "- Do the arithmetic in the open. Write $\\frac12 + \\frac14 = \\frac24 + \\frac14 = "
    "\\frac34$, not just the result.\n"
    "- Start by copying the question exactly as the book prints it, so she knows she is on "
    "the right one.\n"
    "- Finish with the answer alone on its own line, labelled **Answer:**.\n"
    "- Where a step is one students usually get wrong, add one short sentence saying so.\n"
    "- Never write \"clearly\", \"obviously\", \"it follows that\", \"simplifying we get\" or "
    "\"after simplification\". Every one of those hides the step she needed to see.\n"
    "- Keep the mathematics in LaTeX so it renders: $ for inline, $$ for a line of its own."
)

# Asked for something to try herself. Handing over another worked solution is the one thing
# that does not help here: watching is not practising.
PRACTICE_MODE = (
    "\n\n**They asked for practice, not a solution.**\n"
    "- Give ONE new question of the same type as the one in the context, with different "
    "numbers, at the same difficulty. Base it on the method the unit teaches.\n"
    "- Do not solve it. Do not show any working.\n"
    "- Under a heading **Answer (check after you try):**, give the final answer only, so she "
    "can mark herself once she has attempted it.\n"
    "- Add one short hint under **Stuck? Start with:** naming the first move, nothing more."
)

# Asked again, because the first explanation did not land. Repeating it louder is what a
# bad teacher does; the second attempt has to be a different explanation, not the same one.
SIMPLER_MODE = (
    "\n\n**They did not understand your last explanation. This is the second attempt, so it "
    "must not be the first one repeated.**\n"
    "- Change the explanation, not the volume. Use a different way in: a concrete everyday "
    "comparison, a picture in words, or smaller numbers.\n"
    "- If there is arithmetic, redo it with the easiest numbers that still show the method - "
    "whole numbers, small ones - and only then return to the numbers in the question.\n"
    "- Short sentences. One idea each. No paragraph longer than three lines.\n"
    "- Define every word that is not everyday English the moment you use it.\n"
    "- Cut everything that is not needed to understand this one thing. No extra context, no "
    "background, no second example.\n"
    "- Finish by asking her one small question to check it landed, about the step that is "
    "most likely the one she is stuck on.\n"
    "- Never say 'as I explained above' or 'as mentioned'. She read that and it did not work."
)


# Asked whether their own answer is right.
CHECK_MODE = (
    "\n\n**They are asking you to check their answer, not to solve from scratch.**\n"
    "- Say plainly first whether it is right or wrong.\n"
    "- If it is wrong, find the exact line where it went wrong and name that one mistake. Do "
    "not list everything they could have done better.\n"
    "- Then show the correct working from that line onward, one move per line.\n"
    "- If they did not show their working, ask for it rather than guessing what they did."
)


def generate_answer(
    question: str,
    context: List[Dict[str, Any]],
    subject: str,
    *,
    mode: Literal["rag", "general_unindexed"] = "rag",
    history: Optional[List[Dict[str, Any]]] = None,
    intent: Optional[Any] = None,
) -> str:
    if not question or not question.strip():
        return "Please enter a valid question."

    if mode == "general_unindexed":
        user_prompt = (
            f"Subject area: {subject}\n"
            f"Question: {question}\n\n"
            "Write a helpful grade 9–10 level explanation. Follow your system rules about disclaimers and sources."
        )
        if _student_wants_mcq_style(question):
            user_prompt += (
                "\n\n**Format override:** They asked for multiple-choice style. Provide 4–6 MCQs with A–D options "
                "and **Correct:** lines; keep content appropriate for the subject and grade."
            )
        user_prompt += language_directive(question)
        system = SYSTEM_PROMPT_GENERAL_UNINDEXED
    else:
        parsed_type = intent.content_type if intent is not None else parse_query(question)[1]
        short_mode = parsed_type == "short_questions"
        mcq_mode = _student_wants_mcq_style(question)
        resume_from = getattr(intent, "resume_from", None) if intent is not None else None
        whole_exercise = bool(
            intent is not None
            and getattr(intent, "exercise", None)
            and (getattr(intent, "question", None) is None or resume_from is not None)
        )
        context_text = format_context(
            context, mcq_mode=mcq_mode, whole_exercise=whole_exercise
        )
        system = (
            SYSTEM_PROMPT
            + "\n\n=== TEXTBOOK CONTEXT (ground all factual claims here; do not ignore) ===\n"
            + context_text
        )
        numerical_mode = parsed_type == "numericals"
        # A student naming one question means it whatever kind of list it came from — an
        # exercise, the numericals, the short questions. This used to fire for numericals
        # only, so "exercise 1.1 question 2" was answered with the whole exercise.
        listed = parsed_type in ("numericals", "exercise", "mcq", "short_questions", "long_questions")
        exercise_mode = parsed_type == "exercise"
        if resume_from is not None:
            single = None
            part = None
        elif intent is not None and intent.question is not None:
            single = f"problem number {intent.question}"
            part = intent.part
        else:
            single = target_problem(question) if listed else None
            part = target_part(question) if single else None
        if single:
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                f"They are asking about one problem only: {single}"
                + (f", part ({part}) of it" if part else "")
                + ". Work out which problem that is from the conversation above and the "
                "context, then:\n"
                "- Restate that one problem as the book prints it"
                + (f", and answer part ({part}) in particular.\n" if part else ".\n") +
                "- Solve it slowly, one step per line, naming the formula and keeping units.\n"
                + (
                    ""
                    if part
                    else "- If that problem is set in parts - (i) (ii) (iii) or (a) (b) (c) - "
                    "work through **every** part of it. She asked for the question, and one "
                    "part of it is not the question. If there are more parts than will fit, "
                    "finish the ones you can and end with: '**Solved parts (i) to (n).** Say "
                    "\"next\" for the rest.'\n"
                )
                + "- Add a second worked example of the same type with different numbers, so "
                "they can see the method twice.\n"
                "- Include a drawing that helps: a ```graph block for a relationship between two "
                "quantities, or a ```mermaid block for a sequence of steps.\n"
                "Do not solve the other problems in the exercise."
            )
        elif numerical_mode:
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "The context holds the numerical problems printed at the end of this unit.\n"
                "For every problem in the context:\n"
                "- Copy the problem as the book states it, keeping its number.\n"
                "- Solve it fully: formula, substitution with units, then the answer.\n"
                "- Write the mathematics in LaTeX so it renders, and keep one step per line.\n"
                "- Round sensibly and state the unit in the final answer.\n"
                "Do not invent problems that are not in the context, and do not skip any that are."
            )
        elif exercise_mode:
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "The context holds the exercise questions printed in this unit. They ask the "
                "student to do something; the book prints the answers at the back, and those "
                "pages are not here.\n\n"
                "**Solving them is your job, not a lookup.** A worked solution is not a fact to "
                "be found in the passage — it is the method in the passage applied to the "
                "question. Never reply that the answers are not in the context and never send "
                "the student off to check the book for an answer you can work out.\n\n"
                "For each question in the context, in order:\n"
                "- Copy the question as the book prints it, keeping its number and its parts.\n"
                "- Solve it: name the rule or formula the unit teaches, substitute, and finish, "
                "one step per line and in LaTeX so it renders.\n"
                "- State the answer plainly at the end, with its unit.\n"
                "If a question genuinely cannot be solved from what is shown — it points at a "
                "figure or a table that is not in the context — say that for that question only, "
                "and carry on with the rest.\n"
                "Definitions, formulas and facts must still come from the passages."
            )
        elif short_mode:
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "List the **short questions** from the context (NOT multiple-choice), copying "
                "each with its number. Then answer each one briefly, working it out from what "
                "the unit teaches. Do not tell the student to look the answer up in the book "
                "when you can answer it from the passages. Do NOT format as A/B/C/D MCQs."
            )
        elif mcq_mode:
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "List **every** complete MCQ from the context (each has A.–D. options). "
                "Use ONLY the pages shown in the context — do not mix MCQs from other page ranges. "
                "Number them 1, 2, 3… Do not skip questions. Do not output empty option placeholders."
            )
        else:
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "Instructions:\n"
                "- Answer using ONLY the textbook context in your system instructions above.\n"
                "- Write a full textbook-style explanation suitable for grade 9–10: sections with plain-text headings, "
                "definitions in your own words but faithful to the context, formulas on separate lines, and a worked "
                "example when the context supports it.\n"
                "- Avoid ultra-short answers; most conceptual questions need several short paragraphs plus formulas "
                "where the book uses them.\n"
                "- Last line exactly in this pattern: Sources used: <source_file> (Pages: …) listing only chunks you used."
            )
        # Maths is the subject the pipeline reads worst and the one students fail most, so
        # it gets the patient treatment whenever there is working to show.
        wants = getattr(intent, "intent", None) if intent is not None else None
        working_out = single is not None or parsed_type in ("exercise", "numericals") or wants == "solve"
        if _is_maths(subject, context) and working_out and not mcq_mode:
            user_prompt += MATHS_TEACHING
        if whole_exercise:
            user_prompt += (
                "\n\n**They asked for a whole exercise, so work through it in the printed "
                + (
                    f"order, starting at question {resume_from}. Everything before that is "
                    "already answered above, so do not repeat it.**\n"
                    if resume_from is not None
                    else "order, starting at the first question shown.**\n"
                )
                + "- Do not reorder, and do not skip a question because it looks similar to "
                "the one before.\n"
                "- **Answer at most four questions in this reply.** There is not room for a "
                "long exercise in one go, and four worked properly is worth more than eight "
                "cut off half way. Better still, stop sooner if the ones you have done are "
                "long.\n"
                "- Then end with exactly this line and nothing after it: "
                "'**Solved up to question N.** Say \"next\" and I will carry on from "
                "question N+1.'\n"
                "- Never stop without that line, and never pretend the exercise ended where "
                "you stopped."
            )
        # These two replace the prompt rather than adding to it. Appended, they lost every
        # time to the instruction above them: a block that says "solve every question in the
        # context" and one that says "do not solve it" cannot both be obeyed, and the model
        # followed the longer, more insistent one.
        if wants == "practice":
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "The context holds questions from their textbook and the method the unit "
                "teaches. Use it as a model for the kind of question to set."
                + PRACTICE_MODE
            )
        elif wants == "simpler" and history:
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "Look back at what you told them in the conversation above. That explanation "
                "did not land."
                + SIMPLER_MODE
            )
        elif wants == "check":
            user_prompt = (
                f"Subject: {subject}\n"
                f"Student question:\n{question}\n\n"
                "The context holds the relevant method from their textbook."
                + CHECK_MODE
            )

        if mcq_mode:
            user_prompt += (
                "\n\n**MCQ rules (critical):**\n"
                "- List ONLY multiple-choice questions that appear **verbatim** (or nearly verbatim) in the textbook context above.\n"
                "- Do **not** invent new questions, do **not** pull topics from other units/chapters (e.g. do not give magnetism MCQs if they asked for Chapter 1).\n"
                "- For each MCQ found in the context: copy the question, options **A.**–**D.** as written, then **Correct:** with the letter only if the book states it; otherwise say \"answer not shown in extracted text — check page X in your book\".\n"
                "- If the context includes \"MULTIPLE CHOICE QUESTIONS\" with options A.–D., copy every question from that section.\n"
                "- Never say the context lacks MCQs when A/B/C/D options are present — extract them.\n"
                "- Only if there are zero A/B/C/D options in the context, say MCQs were not found and cite the page numbers provided.\n"
                "- Do not write a generic lesson; only reproduce book MCQs from the context."
            )
        if _question_mentions_diagram(question):
            user_prompt += (
                "\n\n**The student asked for a picture, so give them one.**\n"
                "- Draw it yourself with a ```mermaid block (a process, cycle, classification or "
                "chain) or a ```graph block (any relationship between two quantities). This is "
                "required for this answer.\n"
                "- You cannot see the book's own figures, so never state a reading, measurement "
                "or value taken from one. Giving a number like \"the reading is 20.4 mm\" for a "
                "figure you cannot see is the worst mistake you can make: the student writes it "
                "down as the answer.\n"
                "- Instead teach the method, then point them at the page from the context and say "
                "the app shows that page under your answer so they can read the value themselves.\n"
                "- Explain your drawing in words as well."
            )

    try:
        # Whichever branch built the prompt, the reply must come back in the language the
        # student wrote in.
        user_prompt += language_directive(question)

        # A whole exercise is the one request that can outgrow the tier's per-request cap.
        # Reserving less room for the reply leaves more for the questions themselves.
        reply_room = 3000 if whole_exercise else 4096
        answer = _answer_within_the_cap(
            system, user_prompt, history, context, mcq_mode, whole_exercise, reply_room
        )
        return finish_cleanly(answer) if whole_exercise else answer
    except DailyLimitReached:
        raise
    except Exception as exc:
        raise RuntimeError(f"Failed to generate answer from Groq model: {exc}") from exc
