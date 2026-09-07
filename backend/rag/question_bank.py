"""
Serve real examination questions from the harvested bank.

Every question here was printed by the Federal Board or by the National Book
Foundation textbooks; none was written by a model. This module loads the bank,
answers questions about what it holds, and assembles papers that follow the
board's own pattern: a compulsory objective section, then paired alternatives for
the short and extended response sections.
"""

from __future__ import annotations

import json
import random
import re
import threading
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

BANK_DIR = Path(__file__).resolve().parent.parent / "data" / "question_bank"

# The shape of a full SSC paper: twelve one-mark objective questions, ten short
# response questions of three marks, three extended response questions of six.
FULL_PAPER = {"mcq": 12, "short": 10, "long": 3}

# A single chapter cannot fill a whole paper, so a unit test is a scaled version.
UNIT_TEST = {"mcq": 8, "short": 5, "long": 1}

# Words too common to say anything about which chapter a student means.
STOP_WORDS = {
    "about", "chapter", "give", "help", "just", "make", "please", "question",
    "questions", "quiz", "test", "that", "their", "them", "there", "these",
    "this", "topic", "unit", "want", "what", "when", "which", "with", "your",
}

_CACHE: Dict[str, List[Dict[str, Any]]] = {}
_STAMPS: Dict[str, float] = {}
_LOCK = threading.Lock()


# What it does: Builds the key a subject and grade are stored under.
# Parameters: subject (str), grade (int) - the book being asked for.
# Returns: str - the bank filename stem.
def book_key(subject: str, grade: int) -> str:
    return f"{subject.strip().lower()}_{int(grade)}"


# What it does: Loads one book's questions, keeping them in memory after the first read.
# Parameters: subject (str), grade (int) - the book to load.
# Returns: List[Dict] - the questions, or an empty list when that book has no bank.
def load_bank(subject: str, grade: int) -> List[Dict[str, Any]]:
    key = book_key(subject, grade)
    path = BANK_DIR / f"{key}.json"
    stamp = path.stat().st_mtime if path.exists() else 0.0

    with _LOCK:
        cached = _CACHE.get(key)
        # Rebuilding the bank should take effect without restarting the server.
        fresh = _STAMPS.get(key) == stamp
    if cached is not None and fresh:
        return cached

    questions: List[Dict[str, Any]] = []
    if path.exists():
        try:
            questions = json.loads(path.read_text())
        except json.JSONDecodeError:
            questions = []

    with _LOCK:
        _CACHE[key] = questions
        _STAMPS[key] = stamp
    return questions


# What it does: Forgets the loaded banks so a rebuilt file is picked up.
# Parameters: none.
# Returns: None.
def reload_bank() -> None:
    with _LOCK:
        _CACHE.clear()
        _STAMPS.clear()


# What it does: Lists the books the bank covers and how much of each it holds.
# Parameters: none.
# Returns: List[Dict] - one entry per subject and grade, with its counts.
def available_books() -> List[Dict[str, Any]]:
    index = BANK_DIR / "index.json"
    if index.exists():
        try:
            return json.loads(index.read_text()).get("books", [])
        except json.JSONDecodeError:
            pass
    return []


# What it does: Lists the units a book has questions for.
# Parameters: subject (str), grade (int) - the book to describe.
# Returns: List[Dict] - unit number, title and question count, in unit order.
def available_units(subject: str, grade: int) -> List[Dict[str, Any]]:
    titles: Dict[int, str] = {}
    counts: Counter = Counter()
    for question in load_bank(subject, grade):
        unit = question.get("unit")
        if not isinstance(unit, int):
            continue
        counts[unit] += 1
        title = question.get("unit_title")
        if title and unit not in titles:
            titles[unit] = title
    return [
        {"unit": unit, "title": titles.get(unit), "questions": counts[unit]}
        for unit in sorted(counts)
    ]


# What it does: Picks the questions matching a filter.
# Parameters: subject, grade - the book; kind, unit, origin - optional narrowing.
# Returns: List[Dict] - every matching question.
def find(
    subject: str,
    grade: int,
    kind: Optional[str] = None,
    unit: Optional[int] = None,
    origin: Optional[str] = None,
) -> List[Dict[str, Any]]:
    questions = load_bank(subject, grade)
    return [
        question
        for question in questions
        if (kind is None or question.get("kind") == kind)
        and (unit is None or question.get("unit") == unit)
        and (origin is None or question.get("origin") == origin)
    ]


# What it does: Chooses questions of one kind, preferring board papers and spreading units.
# Parameters: pool (Sequence[Dict]) - candidates; count (int) - how many; rng - the chooser.
# Returns: List[Dict] - the selection, board questions first, at most `count` of them.
def choose(pool: Sequence[Dict[str, Any]], count: int, rng: random.Random) -> List[Dict[str, Any]]:
    if count <= 0 or not pool:
        return []

    board = [question for question in pool if question.get("origin") == "model_paper"]
    book = [question for question in pool if question.get("origin") != "model_paper"]

    # Board questions carry the examination's own wording, so they lead the paper. They
    # do not fill it: there are only a couple of hundred of them, and a student sitting
    # two papers should not meet the same twelve questions twice.
    share = count if not book else max(1, count // 2)
    picked = spread_by_unit(board, min(share, len(board)), rng)
    picked += spread_by_unit(book, count - len(picked), rng)

    if len(picked) < count:
        used = {question["id"] for question in picked}
        rest = [question for question in board + book if question["id"] not in used]
        picked += spread_by_unit(rest, count - len(picked), rng)
    return picked[:count]


# What it does: Samples questions so no single unit dominates the paper.
# Parameters: pool (Sequence[Dict]) - candidates; count (int) - how many; rng - the chooser.
# Returns: List[Dict] - the sample, in the order it was drawn.
def spread_by_unit(pool: Sequence[Dict[str, Any]], count: int, rng: random.Random) -> List[Dict[str, Any]]:
    if count <= 0 or not pool:
        return []
    by_unit: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for question in pool:
        by_unit[question.get("unit")].append(question)
    for group in by_unit.values():
        rng.shuffle(group)

    units = sorted(by_unit, key=lambda unit: (unit is None, unit))
    rng.shuffle(units)
    picked: List[Dict[str, Any]] = []
    while len(picked) < count and any(by_unit[unit] for unit in units):
        for unit in units:
            if len(picked) >= count:
                break
            if by_unit[unit]:
                picked.append(by_unit[unit].pop())
    return picked


# What it does: Finds the alternative the board printed opposite a question.
# Parameters: question (Dict) - a question from a model paper; bank - that book's questions.
# Returns: Optional[Dict] - the other half of the OR pair, when the paper had one.
def board_alternative(question: Dict[str, Any], bank: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    paper = question.get("paper_id")
    part = question.get("part")
    if not paper or part is None or not question.get("choice"):
        return None
    for candidate in bank:
        if (
            candidate.get("paper_id") == paper
            and candidate.get("part") == part
            and candidate.get("choice")
            and candidate.get("choice") != question.get("choice")
        ):
            return candidate
    return None


# What it does: Builds the "attempt either" pairs for one section.
# Parameters: subject, grade - the book; pool - candidates; count - how many pairs; rng - the chooser.
# Returns: List[Dict] - each pair as a question and its alternative.
def pick_pairs(
    subject: str,
    grade: int,
    pool: Sequence[Dict[str, Any]],
    count: int,
    rng: random.Random,
    seen: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    if count <= 0 or not pool:
        return []

    bank = load_bank(subject, grade)
    # Only the first of a printed choice leads a pair; the second is its alternative.
    board = [
        question
        for question in pool
        if question.get("origin") == "model_paper" and question.get("choice") in (None, "first")
    ]
    book = [question for question in pool if question.get("origin") != "model_paper"]

    # A question already sat can still serve as the alternative half of a choice, so
    # freshness is spent on the question leading each pair rather than demanded of both.
    seen = seen or set()
    unsat = lambda group: [q for q in group if q["id"] not in seen]

    wanted = count if not book else max(1, count // 2)
    leads = spread_by_unit(unsat(board), min(wanted, len(unsat(board))), rng)
    if len(leads) < wanted:
        chosen_ids = {question["id"] for question in leads}
        leads += spread_by_unit(
            [q for q in board if q["id"] in seen and q["id"] not in chosen_ids],
            wanted - len(leads),
            rng,
        )

    pairs: List[Dict[str, Any]] = []
    used = {question["id"] for question in leads}
    for question in leads:
        alternative = board_alternative(question, bank)
        if alternative is not None:
            used.add(alternative["id"])
        pairs.append({"question": question, "alternative": alternative})

    # The rest come from the textbook, paired across chapters so a student who knows
    # one topic cannot answer both halves of the same choice.
    available = [q for q in book if q["id"] not in used]
    spare = spread_by_unit(unsat(available), len(available), rng)
    spare += spread_by_unit([q for q in available if q["id"] in seen], len(available), rng)
    while len(pairs) < count and spare:
        first = spare.pop(0)
        alternative = next((q for q in spare if q.get("unit") != first.get("unit")), None)
        if alternative is None and spare:
            alternative = spare[0]
        if alternative is not None:
            spare.remove(alternative)
        pairs.append({"question": first, "alternative": alternative})

    if len(pairs) < count:
        remainder = spread_by_unit([q for q in board if q["id"] not in used], count - len(pairs), rng)
        for question in remainder:
            pairs.append({"question": question, "alternative": board_alternative(question, bank)})

    return pairs[:count]


# What it does: Offers the questions a student has not seen yet, when there are enough.
# Parameters: pool (Sequence[Dict]) - candidates; seen (Set[str]) - ids already sat;
#   needed (int) - how many the section wants.
# Returns: List[Dict] - the unseen questions, or the whole pool when they cannot fill it.
def fresh_first(pool: Sequence[Dict[str, Any]], seen: Set[str], needed: int) -> List[Dict[str, Any]]:
    if not seen:
        return list(pool)
    unseen = [question for question in pool if question["id"] not in seen]
    # Falling back to the whole pool is better than handing back a half-empty paper.
    return unseen if len(unseen) >= needed else list(pool)


# What it does: Assembles a paper of real questions in the board's own structure.
# Parameters: subject, grade - the book; unit - a single chapter, or None for the whole book;
#   seed - fixes the selection so the same paper can be rebuilt; seen - ids from the last
#   attempt, which the new paper avoids while it still has enough material.
# Returns: Dict - the paper with its sections, marks and the sources it drew on.
def build_paper(
    subject: str,
    grade: int,
    unit: Optional[int] = None,
    seed: Optional[int] = None,
    seen: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    if seed is None:
        seed = random.randrange(1_000_000)
    rng = random.Random(seed)
    shape = UNIT_TEST if unit is not None else FULL_PAPER
    seen = seen or set()

    sections: List[Dict[str, Any]] = []
    total_marks = 0
    used: List[Dict[str, Any]] = []

    objective = choose(
        fresh_first(find(subject, grade, "mcq", unit), seen, shape["mcq"]), shape["mcq"], rng
    )
    used.extend(objective)
    total_marks += sum(question.get("marks", 1) for question in objective)
    sections.append(
        {
            "section": "A",
            "title": "Objective",
            "instruction": "Choose the correct option for each question.",
            "questions": objective,
            "marks": sum(question.get("marks", 1) for question in objective),
        }
    )

    notes: List[str] = []
    for letter, kind, title, instruction in (
        ("B", "short", "Short response", "Attempt all parts. Each part offers a choice."),
        ("C", "long", "Extended response", "Attempt all questions. Each question offers a choice."),
    ):
        pool = find(subject, grade, kind, unit)
        if kind == "long":
            # A numerical is an extended response question in all but its label.
            pool = pool + find(subject, grade, "numerical", unit)
            # Board papers set six marks here, so those questions are preferred.
            weighty = [question for question in pool if question.get("marks", 0) >= 5]
            if len(weighty) >= shape[kind]:
                pool = weighty

        pairs = pick_pairs(subject, grade, pool, shape[kind], rng, seen)
        if len(pairs) < shape[kind]:
            notes.append(
                f"Section {letter} has {len(pairs)} of {shape[kind]} questions; "
                f"the bank holds no more {title.lower()} questions for this scope."
            )
        used.extend(
            [pair["question"] for pair in pairs]
            + [pair["alternative"] for pair in pairs if pair["alternative"]]
        )
        marks = sum(pair["question"].get("marks", 0) for pair in pairs)
        total_marks += marks
        sections.append(
            {
                "section": letter,
                "title": title,
                "instruction": instruction,
                "pairs": pairs,
                "marks": marks,
            }
        )

    repeated = sum(1 for question in used if question["id"] in seen)
    if seen and repeated > len(used) // 2:
        notes.append(
            "This chapter has few questions left, so most of this paper repeats the last one. "
            "Try a full paper, or another chapter."
            if unit is not None
            else "Most of this paper repeats the last one; the bank has little else for this book."
        )

    return {
        "subject": subject,
        "grade": grade,
        "unit": unit,
        "seed": seed,
        "repeated_from_last": repeated,
        "scope": "chapter" if unit is not None else "full paper",
        "total_marks": total_marks,
        "sections": sections,
        "notes": notes,
        "sources": sorted({str(question.get("source")) for question in used if question.get("source")}),
        "outcomes": sorted({str(q.get("slo_code")) for q in used if q.get("slo_code")}),
        "generated_questions": 0,
    }


# What it does: Summarises what the bank holds, for a dashboard or a health check.
# Parameters: none.
# Returns: Dict - totals by book, kind and origin.
def summary() -> Dict[str, Any]:
    books = available_books()
    return {
        "books": books,
        "total": sum(int(book.get("total", 0)) for book in books),
        "from_board_papers": sum(int(book.get("by_origin", {}).get("model_paper", 0)) for book in books),
        "from_textbooks": sum(int(book.get("by_origin", {}).get("textbook", 0)) for book in books),
        "with_outcome": sum(int(book.get("with_outcome", 0)) for book in books),
    }


# What it does: Finds the bank questions closest to a topic a student typed.
# Parameters: subject, grade - the book; topic (str) - what they asked for;
#   count (int) - how many to return; kind (str) - the question kind wanted.
# Returns: List[Dict] - the best matches, most relevant first, possibly fewer than asked.
def match_topic(
    subject: str,
    grade: int,
    topic: str,
    count: int = 5,
    kind: str = "mcq",
    keyed_only: bool = True,
) -> List[Dict[str, Any]]:
    words = {word for word in re.findall(r"[a-z]{4,}", topic.lower()) if word not in STOP_WORDS}
    if not words:
        return []

    scored: List[tuple] = []
    for question in find(subject, grade, kind):
        if keyed_only and not usable_key(question):
            continue
        haystack = f"{question.get('unit_title') or ''} {question['text']}".lower()
        hits = sum(1 for word in words if word in haystack)
        if not hits:
            continue
        # A question from the right chapter counts for more than a passing word match.
        title_hits = sum(1 for word in words if word in (question.get("unit_title") or "").lower())
        scored.append((hits + title_hits, question))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [question for _, question in scored[:count]]


# What it does: Says whether a question can be marked automatically.
# Parameters: question (Dict) - a bank question.
# Returns: bool - True when it has a key we trust and needs no picture to answer.
def usable_key(question: Dict[str, Any]) -> bool:
    return bool(
        question.get("answer")
        and not question.get("needs_review")
        and not question.get("references_figure")
        and question.get("text_confidence") != "low"
    )


# An option that points at another option ("both a and b", "all of the above") stops
# meaning what it says once the options move, so those questions are left in order.
POSITIONAL_OPTION = re.compile(
    r"\b(all|none|both)\b.*\b(above|these|them)\b|\b[abcd]\s+and\s+[abcd]\b|both\s+[abcd]\b",
    re.IGNORECASE,
)


# What it does: Says whether a question's options can safely be reordered.
# Parameters: options (Dict[str, str]) - the four options as printed.
# Returns: bool - False when an option refers to another one by its letter or position.
def can_shuffle(options: Dict[str, str]) -> bool:
    return len(options) == 4 and not any(POSITIONAL_OPTION.search(text) for text in options.values())


# What it does: Works out the order this paper shows one question's options in.
# Parameters: question_id (str) - the question; seed (int) - the paper's seed.
# Returns: List[str] - the original letter shown in each position, A to D.
def option_order(question_id: str, seed: int) -> List[str]:
    letters = list("ABCD")
    # Derived from the paper's seed, so the server can work out the same order when it
    # marks the answers without the browser having to send it back.
    random.Random(f"{seed}:{question_id}").shuffle(letters)
    return letters


# Fields that must never reach the browser while a paper is being attempted.
ANSWER_FIELDS = ("answer", "answer_reason", "answer_confidence", "answer_source", "answer_checked")


# What it does: Copies a question with its answer key removed, for sending to a student.
# Parameters: question (Dict) - a bank question.
# Returns: Dict - the same question, minus anything that gives the answer away.
def without_key(question: Dict[str, Any], seed: Optional[int] = None) -> Dict[str, Any]:
    shown = {key: value for key, value in question.items() if key not in ANSWER_FIELDS}
    # The paper still says whether this question can be marked automatically.
    shown["has_key"] = usable_key(question)

    options = question.get("options")
    # Keeping the correct answer in the same place teaches its position, not the physics,
    # which is why the board prints its own papers in several versions.
    if seed is not None and isinstance(options, dict) and can_shuffle(options):
        order = option_order(str(question["id"]), seed)
        shown["options"] = {shown_letter: options[original] for shown_letter, original in zip("ABCD", order)}
        shown["shuffled"] = True
    return shown


# What it does: Finds one question by its id.
# Parameters: subject, grade - the book; question_id (str) - the id from a built paper.
# Returns: Optional[Dict] - the question, or None when the bank has no such id.
def get_by_id(subject: str, grade: int, question_id: str) -> Optional[Dict[str, Any]]:
    for question in load_bank(subject, grade):
        if question.get("id") == question_id:
            return question
    return None


# What it does: Marks the objective answers a student submitted.
# Parameters: subject, grade - the book; answers (Dict) - chosen option letter by question id;
#   seed (int|None) - the paper's seed, which says what order its options were shown in.
# Returns: Dict - per-question results, the score, and what could not be marked.
def mark_answers(
    subject: str,
    grade: int,
    answers: Dict[str, str],
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    scored = correct = 0
    unmarked: List[str] = []

    for question_id, chosen in answers.items():
        question = get_by_id(subject, grade, question_id)
        if question is None:
            continue
        letter = str(chosen or "").strip().upper()[:1]

        if not usable_key(question):
            unmarked.append(question_id)
            results.append(
                {
                    "id": question_id,
                    "chosen": letter or None,
                    "marked": False,
                    # Being straight about this matters: a wrong key teaches a wrong fact.
                    "note": "This question has no checked answer yet, so it is not counted in the score.",
                }
            )
            continue

        # The student answered the shuffled paper, so their letter is translated back
        # to the one the bank stores before it is compared.
        original = letter
        shown_answer = question["answer"]
        if seed is not None and can_shuffle(question.get("options") or {}):
            order = option_order(question_id, seed)
            if letter in "ABCD":
                original = order["ABCD".index(letter)]
            shown_answer = "ABCD"[order.index(question["answer"])]

        scored += 1
        is_correct = original == question["answer"]
        correct += 1 if is_correct else 0
        results.append(
            {
                "id": question_id,
                "chosen": letter or None,
                "marked": True,
                "correct": is_correct,
                "answer": shown_answer,
                "explanation": question.get("answer_reason") or "",
                "answer_source": question.get("answer_source"),
                "unit": question.get("unit"),
                "unit_title": question.get("unit_title"),
                "slo_code": question.get("slo_code"),
            }
        )

    weak = sorted(
        {
            str(result.get("unit_title"))
            for result in results
            if result.get("marked") and not result.get("correct") and result.get("unit_title")
        }
    )
    return {
        "results": results,
        "scored": scored,
        "correct": correct,
        "percentage": round(100 * correct / scored, 1) if scored else 0.0,
        "unmarked": unmarked,
        "weak_chapters": weak,
    }
