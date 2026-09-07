"""
Work out the correct option for the bank's multiple choice questions.

The board publishes its model papers without an answer key, and the textbooks
mostly print their exercises without one either. Everything else in the bank is
copied from those sources; the key is the one part that has to be worked out, so
it is recorded separately with its confidence and where it came from, and a
question is never presented as board-verified when it is not.

Two passes:
  * the first answers in batches, with no retrieval, which is cheap;
  * --verify re-answers the doubtful ones against the textbook and flags any
    question where the two passes disagree.

Progress is written after every batch, so a run stopped by the daily token limit
can simply be started again.

Run:  backend/.venv/bin/python scripts/key_question_bank.py [--verify] [--limit N]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402

from backend.rag.llm import DailyLimitReached, invoke_chat  # noqa: E402

BANK_DIR = Path(__file__).resolve().parent.parent / "backend" / "data" / "question_bank"

BATCH_SIZE = 6
LOW_CONFIDENCE = 0.8

SYSTEM_PROMPT = """You mark multiple choice questions from Pakistani Federal Board
matriculation papers, for grade 9 and 10 physics, chemistry, biology and mathematics.

For each question, give the letter of the correct option, and how sure you are.

Rules:
- Answer from the syllabus as taught in Pakistan.
- If a question is unreadable, or no option is correct, set "answer" to null.
- Be honest in "confidence": use a low value when you are guessing, and never
  round up a guess. A wrong key teaches a student the wrong fact.

Return only a JSON array, one object per question, no other text:
[{"id": "...", "answer": "A", "confidence": 0.0, "reason": "at most twelve words"}]"""

VERIFY_PROMPT = """You are checking answer keys against the student's own textbook.

Use only the textbook extract given with each question. If the extract settles the
answer, give it and say so. If the extract does not cover the question, keep your
own answer but set "confidence" no higher than 0.6.

Return only a JSON array, one object per question:
[{"id": "...", "answer": "A", "confidence": 0.0, "reason": "at most twelve words"}]"""


# What it does: Lists the bank files, one per subject and grade.
# Parameters: none.
# Returns: List[Path] - the bank files in a stable order.
def bank_files() -> List[Path]:
    return sorted(path for path in BANK_DIR.glob("*.json") if path.name != "index.json")


# What it does: Reads the first JSON array out of a model reply.
# Parameters: text (str) - the raw reply.
# Returns: List[Dict] - the parsed records, empty when the reply was not usable.
def parse_records(text: str) -> List[Dict[str, Any]]:
    body = (text or "").strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[-1]
        if body.rstrip().endswith("```"):
            body = body.rstrip()[:-3]
    start, end = body.find("["), body.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        parsed = json.loads(body[start : end + 1])
    except json.JSONDecodeError:
        return []
    return [record for record in parsed if isinstance(record, dict)]


# What it does: Writes one question out in the compact form the model reads.
# Parameters: question (Dict) - a bank question; extract (str) - optional textbook context.
# Returns: str - the question as a prompt fragment.
def render(question: Dict[str, Any], extract: str = "") -> str:
    options = "\n".join(f"  {letter}. {text}" for letter, text in sorted(question["options"].items()))
    lines = [
        f'id: {question["id"]}',
        f'subject: {question["subject"]} grade {question["grade"]}'
        + (f', chapter {question["unit"]}' if question.get("unit") else ""),
        f'question: {question["text"]}',
        options,
    ]
    if extract:
        lines.append(f"textbook extract:\n  {extract}")
    return "\n".join(lines)


# What it does: Asks the model to key one batch of questions.
# Parameters: batch (List[Dict]) - questions; system (str) - which pass's instructions;
#   extracts (Dict) - textbook context by question id, for the verify pass.
# Returns: Dict[str, Dict] - the model's answer for each question id it returned.
def key_batch(
    batch: List[Dict[str, Any]],
    system: str,
    extracts: Optional[Dict[str, str]] = None,
) -> Dict[str, Dict[str, Any]]:
    extracts = extracts or {}
    body = "\n\n".join(render(question, extracts.get(question["id"], "")) for question in batch)
    reply = invoke_chat(
        [SystemMessage(content=system), HumanMessage(content=body)],
        temperature=0.0,
        max_tokens=1200,
    )
    keyed: Dict[str, Dict[str, Any]] = {}
    for record in parse_records(reply):
        identifier = str(record.get("id", ""))
        letter = str(record.get("answer") or "").strip().upper()[:1]
        if identifier and letter in ("A", "B", "C", "D"):
            try:
                confidence = float(record.get("confidence", 0.0))
            except (TypeError, ValueError):
                confidence = 0.0
            keyed[identifier] = {
                "answer": letter,
                "confidence": max(0.0, min(1.0, confidence)),
                "reason": str(record.get("reason") or "").strip()[:200],
            }
    return keyed


# What it does: Pulls a short textbook passage to check a question against.
# Parameters: question (Dict) - the question to ground.
# Returns: str - the passage, or an empty string when nothing was found.
def textbook_extract(question: Dict[str, Any]) -> str:
    from backend.ingestion.embedder import get_chroma_vectorstore

    try:
        matches = get_chroma_vectorstore().similarity_search(
            question["text"],
            k=2,
            filter={"$and": [{"subject": question["subject"]}, {"grade": int(question["grade"])}]},
        )
    except Exception:
        return ""
    return " ".join(" ".join(match.page_content.split())[:400] for match in matches)[:800]


# What it does: Keys every unanswered MCQ in one book, saving after each batch.
# Parameters: path (Path) - a bank file; verify (bool) - run the grounded pass; budget - questions left.
# Returns: int - how many questions were keyed, or -1 when the daily limit stopped it.
def key_book(path: Path, verify: bool, budget: int) -> int:
    questions = json.loads(path.read_text())
    by_id = {question["id"]: question for question in questions}

    if verify:
        pending = [
            question
            for question in questions
            if question.get("kind") == "mcq"
            and question.get("answer")
            and question.get("answer_confidence", 0) < LOW_CONFIDENCE
            and not question.get("answer_checked")
        ]
        system = VERIFY_PROMPT
    else:
        pending = [
            question
            for question in questions
            if question.get("kind") == "mcq" and question.get("options") and not question.get("answer")
        ]
        system = SYSTEM_PROMPT

    if not pending:
        return 0

    done = 0
    for start in range(0, min(len(pending), budget), BATCH_SIZE):
        batch = pending[start : start + BATCH_SIZE]
        extracts = {question["id"]: textbook_extract(question) for question in batch} if verify else {}
        try:
            keyed = key_batch(batch, system, extracts)
            if not keyed and len(batch) > 2:
                # A reply cut off mid-array parses as nothing; a shorter ask fits.
                keyed = key_batch(batch[: len(batch) // 2], system, extracts)
        except DailyLimitReached:
            path.write_text(json.dumps(questions, indent=1, ensure_ascii=False))
            return -1
        except Exception as exc:
            print(f"    batch failed: {exc}")
            continue

        for identifier, result in keyed.items():
            question = by_id.get(identifier)
            if question is None:
                continue
            if verify:
                # A pass that changes its mind is a sign the question needs a person.
                disagrees = question.get("answer") != result["answer"]
                question["answer_checked"] = True
                question["needs_review"] = disagrees or result["confidence"] < 0.6
                question["answer"] = result["answer"]
                question["answer_confidence"] = round(result["confidence"], 2)
                question["answer_source"] = "checked against the textbook"
            else:
                question["answer"] = result["answer"]
                question["answer_confidence"] = round(result["confidence"], 2)
                question["answer_source"] = "worked out, not from the board"
                question["needs_review"] = result["confidence"] < LOW_CONFIDENCE
            question["answer_reason"] = result["reason"]
            done += 1

        path.write_text(json.dumps(questions, indent=1, ensure_ascii=False))
        print(f"    {path.stem}: {done} keyed so far")
    return done


# What it does: Keys the whole bank, book by book, and reports the coverage reached.
# Parameters: none - reads --verify and --limit from the command line.
# Returns: int - process exit code.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="re-check doubtful keys against the textbook")
    parser.add_argument("--limit", type=int, default=10_000, help="stop after this many questions")
    args = parser.parse_args()

    budget = args.limit
    stopped = False
    for path in bank_files():
        if budget <= 0:
            break
        print(f"  {path.name}")
        keyed = key_book(path, args.verify, budget)
        if keyed < 0:
            print("\n  The daily free token allowance is spent. Progress is saved;")
            print("  run this again when the allowance resets.")
            stopped = True
            break
        budget -= keyed

    total = keyed_total = review = 0
    for path in bank_files():
        for question in json.loads(path.read_text()):
            if question.get("kind") != "mcq":
                continue
            total += 1
            if question.get("answer"):
                keyed_total += 1
            if question.get("needs_review"):
                review += 1

    print(f"\n  {keyed_total} of {total} multiple choice questions have a key")
    print(f"  {review} are marked for a person to check")
    return 1 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
