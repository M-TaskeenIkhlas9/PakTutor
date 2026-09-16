"""
Marking the written half of a paper.

A board paper is 60 marks and only about 12 of them are multiple choice. Until now the other
48 were handed back unmarked with a note asking the student to judge herself, which is the
one thing a student who is weak at a subject cannot do: not knowing whether an answer is
right is the same condition as not knowing the answer.

So the written answers are marked the way a board examiner marks them, point by point with
partial credit, against the passages of her own textbook rather than from memory. What she
gets back is the mark, what earned it, and the one thing that lost the rest.
"""

import json
import re
from typing import Any, Dict, List, Optional

# Marking is the one place where being wrong is worse than being slow, so this runs on the
# most capable model available and falls back only if it has to.
_MARKING_MODELS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]

# The tier allows 8000 tokens for a request, reply included. Four short answers with their
# passages fit; more does not, and a marking request that is refused marks nothing.
_ANSWERS_PER_BATCH = 4
_CONTEXT_CHARS_PER_QUESTION = 900
_REPLY_TOKENS = 2200

_INSTRUCTIONS = """You are marking a Pakistani Federal Board (FBISE) paper for grade 9 or 10, \
the way a board examiner marks: point by point, with partial credit.

How marks are awarded:
- Break the expected answer into the points the mark scheme would carry. A 4 mark question \
carries about 4 points; an 8 mark question about 6 to 8.
- Give a mark for each point the student has made, in whatever words she used. Mark the \
physics, not the phrasing. Spelling, grammar and Roman Urdu never cost a mark.
- A correct answer reached by a different valid method gets full marks.
- A right answer with no working, where the question asked for working, loses the working marks only.
- Numerical answers: the method carries most of the marks. A slip in arithmetic late in a \
correct method loses one mark, not all of them.
- Wrong units or a missing unit costs one mark, once.
- An empty answer scores zero. Never award marks for what is not written.

Be accurate rather than kind. A mark she did not earn teaches her that a wrong answer is \
right, which costs her in the exam that counts.

Reply with JSON only. An array, one object per question, in the order given:
[{"id": "<the id given>", "awarded": <number>, "right": ["what she got, briefly"], \
"missing": ["the point that lost the mark"], "model_answer": "the answer that would score \
full marks, in two or three sentences", "note": "one sentence to the student, plain and \
direct"}]

"awarded" must be between 0 and the marks stated, in whole or half marks.
"missing" is empty when she scored full marks.
Write "note" to the student as "you", plainly, saying what cost the mark.

Write it in the same script she used, which is not the same as the same language:
- She wrote in English -> reply in English.
- She wrote Urdu in Latin letters ("cube root 5 hota hai") -> reply the same way, in Latin letters. Do not answer Roman Urdu in Urdu script; she is reading this in a hurry between questions and switching her alphabet does not help her.
- She wrote in Urdu script -> reply in Urdu script.
- Her answer is blank or too short to tell -> reply in English.
Mathematics stays in symbols whichever it is."""


# What it does: Trims a passage to what a marker needs of it.
# Parameters: text (str), limit (int).
# Returns: str.
def _shorten(text: str, limit: int) -> str:
    body = " ".join((text or "").split())
    return body if len(body) <= limit else body[:limit].rsplit(" ", 1)[0] + " …"


# What it does: Finds the textbook passages that say what a correct answer contains.
# Parameters: question (str) - the question as printed; subject (str); grade (int).
# Returns: str - the passages, or an empty string when none were found.
#
# Marking from memory is how a tutor invents a mark scheme. The book the student studied
# from is the only authority on what her answer was supposed to contain.
def passages_for(question: str, subject: str, grade: int) -> str:
    try:
        from backend.rag.retriever import retrieve_relevant_chunks

        chunks = retrieve_relevant_chunks(
            query=question, subject=subject, top_k=2, grade=grade
        )
    except Exception:
        return ""
    return "\n".join(
        _shorten(chunk.get("text", ""), _CONTEXT_CHARS_PER_QUESTION) for chunk in chunks[:2]
    )


# What it does: Writes the marking request for one batch of answers.
# Parameters: batch (List[Dict]) - questions with the student's answers; subject, grade.
# Returns: str.
def _request_for(batch: List[Dict[str, Any]], subject: str, grade: int) -> str:
    parts = [f"Subject: {subject}, grade {grade}.\n"]
    for item in batch:
        question = str(item.get("question") or "")
        passages = passages_for(question, subject, grade)
        answer = str(item.get("answer") or "").strip()
        parts.append(
            f"\n--- id: {item.get('id')} | worth {item.get('marks')} marks ---\n"
            f"QUESTION: {question}\n"
            + (f"FROM HER TEXTBOOK:\n{passages}\n" if passages else "")
            + f"HER ANSWER:\n{answer if answer else '(left blank)'}\n"
        )
    parts.append(
        f"\nMark all {len(batch)} of these. Reply with the JSON array and nothing else."
    )
    return "".join(parts)


# What it does: Reads the marker's reply, keeping only marks that make sense.
# Parameters: reply (str) - the model's JSON; batch (List[Dict]) - what was asked.
# Returns: List[Dict[str, Any]] - one result per question, in the order asked.
def _read_marks(reply: str, batch: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    match = re.search(r"\[[\s\S]*\]", reply or "")
    if not match:
        return []
    try:
        parsed = json.loads(match.group(0))
    except Exception:
        return []
    if not isinstance(parsed, list):
        return []

    by_id = {str(row.get("id")): row for row in parsed if isinstance(row, dict)}
    results: List[Dict[str, Any]] = []
    for item in batch:
        row = by_id.get(str(item.get("id")))
        if row is None:
            continue
        out_of = float(item.get("marks") or 0)
        try:
            awarded = float(row.get("awarded"))
        except (TypeError, ValueError):
            continue
        # A mark outside the range is a mistake in the reply, not a mark.
        awarded = max(0.0, min(out_of, awarded))
        if not str(item.get("answer") or "").strip():
            awarded = 0.0
        results.append(
            {
                "id": item.get("id"),
                "awarded": round(awarded * 2) / 2,
                "out_of": out_of,
                "right": [str(x) for x in (row.get("right") or [])][:6],
                "missing": [str(x) for x in (row.get("missing") or [])][:6],
                "model_answer": str(row.get("model_answer") or ""),
                "note": str(row.get("note") or ""),
                "marked": True,
            }
        )
    return results


# What it does: Marks a paper's written answers, in batches that fit one request.
# Parameters: items (List[Dict]) - {id, question, marks, answer} for each written question;
#             subject (str), grade (int).
# Returns: Dict[str, Any] - the per-question results and the totals.
def mark_written(items: List[Dict[str, Any]], subject: str, grade: int) -> Dict[str, Any]:
    from langchain_core.messages import HumanMessage, SystemMessage

    from backend.rag.llm import invoke_chat

    answered = [item for item in items if item.get("id")]
    results: List[Dict[str, Any]] = []
    could_not_mark: List[str] = []

    for start in range(0, len(answered), _ANSWERS_PER_BATCH):
        batch = answered[start : start + _ANSWERS_PER_BATCH]
        try:
            reply = invoke_chat(
                [
                    SystemMessage(content=_INSTRUCTIONS),
                    HumanMessage(content=_request_for(batch, subject, grade)),
                ],
                temperature=0,
                max_tokens=_REPLY_TOKENS,
                models=list(_MARKING_MODELS),
            )
            marked = _read_marks(reply, batch)
        except Exception as exc:
            print(f"[PakTutor marking] batch failed: {exc}", flush=True)
            marked = []

        got = {str(row["id"]) for row in marked}
        results.extend(marked)
        for item in batch:
            if str(item.get("id")) not in got:
                could_not_mark.append(str(item.get("id")))
                results.append(
                    {
                        "id": item.get("id"),
                        "awarded": None,
                        "out_of": float(item.get("marks") or 0),
                        "marked": False,
                        # Saying so is the honest option; a guessed mark is worse than none.
                        "note": "This answer could not be marked just now. Try again shortly.",
                    }
                )

    awarded = sum(r["awarded"] for r in results if r.get("marked"))
    out_of = sum(r["out_of"] for r in results if r.get("marked"))
    return {
        "results": results,
        "written_awarded": round(awarded, 1),
        "written_out_of": round(out_of, 1),
        "unmarked": could_not_mark,
    }
