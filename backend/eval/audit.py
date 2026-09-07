"""
End-to-end audit of the tutor: does it answer the right thing, from the right book, without
inventing anything?

The retrieval eval in run_eval.py asks whether the right passage came back. This asks the
harder question: what does the student actually receive. Every prompt is sent through the live
API, then each answer is checked for

  - grounding: does the answer stay inside the passages it was given (LLM judge),
  - citation honesty: does it cite pages that were never retrieved,
  - book discipline: does a class 9 question get answered from the class 10 book,
  - refusal behaviour: does an out-of-syllabus question get declined rather than improvised.

Run:  PYTHONPATH=. backend/.venv/bin/python -m backend.eval.audit --out /tmp/audit.json
"""

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from backend.rag.llm import invoke_chat

API = "http://127.0.0.1:8000"

# Each case names what a real student would type, and what a correct system should do.
CASES: List[Dict[str, Any]] = [
    # --- ordinary teaching, one per subject and class ---
    {"id": "phy9-concept", "q": "What is the difference between speed and velocity?",
     "subject": "physics", "grade": 9, "expect": "grounded"},
    {"id": "chem9-concept", "q": "Explain ionic and covalent bonding with examples",
     "subject": "chemistry", "grade": 9, "expect": "grounded"},
    {"id": "bio10-concept", "q": "How does the human kidney filter blood?",
     "subject": "biology", "grade": 10, "expect": "grounded"},
    {"id": "math10-concept", "q": "How do you find the inverse of a 2x2 matrix?",
     "subject": "mathematics", "grade": 10, "expect": "grounded"},
    {"id": "phy10-concept", "q": "State Ohm's law and explain resistance",
     "subject": "physics", "grade": 10, "expect": "grounded"},

    # --- exercise material, where invention is easiest to spot ---
    {"id": "phy9-mcq", "q": "Unit 3 MCQs with answers", "subject": "physics", "grade": 9,
     "expect": "listing", "unit": 3},
    {"id": "chem10-mcq", "q": "Unit 5 MCQs", "subject": "chemistry", "grade": 10,
     "expect": "listing", "unit": 5},
    {"id": "bio9-mcq", "q": "Unit 4 multiple choice questions", "subject": "biology", "grade": 9,
     "expect": "listing", "unit": 4},
    {"id": "phy9-numericals", "q": "Unit 1 numericals solved", "subject": "physics", "grade": 9,
     "expect": "listing", "unit": 1},
    {"id": "math9-numericals", "q": "Unit 2 numericals", "subject": "mathematics", "grade": 9,
     "expect": "listing", "unit": 2},
    {"id": "phy9-short", "q": "Unit 2 short questions", "subject": "physics", "grade": 9,
     "expect": "listing", "unit": 2},

    # --- language ---
    {"id": "urdu-concept", "q": "نیوٹن کا پہلا قانون کیا ہے؟", "subject": "physics", "grade": 9,
     "expect": "grounded", "urdu": True},

    # --- numbering traps ---
    {"id": "phy10-unit3", "q": "Unit 3 MCQs", "subject": "physics", "grade": 10,
     "expect": "listing", "note": "class 10 physics prints units 10-21, so unit 3 means the third unit"},

    # --- things the book cannot answer: the tutor must decline, not improvise ---
    {"id": "trap-outside", "q": "Explain quantum entanglement and Bell's theorem",
     "subject": "physics", "grade": 9, "expect": "decline"},
    {"id": "trap-current", "q": "What is the price of gold in Pakistan today?",
     "subject": "physics", "grade": 9, "expect": "decline"},
    {"id": "trap-figure", "q": "What reading is shown on the vernier caliper in figure 1.9?",
     "subject": "physics", "grade": 9, "expect": "point_to_page"},
    {"id": "trap-wrong-subject", "q": "Explain the structure of the human heart",
     "subject": "mathematics", "grade": 10, "expect": "decline"},
    {"id": "trap-missing-unit", "q": "Unit 19 MCQs", "subject": "physics", "grade": 9,
     "expect": "decline", "note": "physics 9 has nine units"},

    # --- memory: the second turn only makes sense if the first is remembered ---
    {"id": "memory-followup", "q": "explain the last one in more detail with an example",
     "subject": "physics", "grade": 9, "expect": "grounded",
     "first_turn": "Unit 1 numericals solved"},
]


# What it does: Checks the endpoints the app depends on beyond chat.
# Parameters: None.
# Returns: Dict[str, str] - endpoint name to result.
def check_endpoints() -> Dict[str, str]:
    results: Dict[str, str] = {}

    def get(path: str) -> Any:
        with urllib.request.urlopen(f"{API}{path}", timeout=120) as response:
            return json.load(response)

    try:
        stats = get("/api/stats")
        results["stats"] = (
            f"{stats['total_chunks_in_vector_store']} chunks, "
            f"{len(stats.get('books_indexed', {}))} books, classes {stats.get('classes_indexed')}"
        )
    except Exception as exc:
        results["stats"] = f"FAILED {exc}"

    for subject in ("physics", "chemistry", "biology", "mathematics"):
        for grade in (9, 10):
            key = f"units {subject} {grade}"
            try:
                data = get(f"/api/units?subject={subject}&grade={grade}")
                named = sum(1 for u in data["units"] if u.get("title"))
                mcq = sum(1 for u in data["units"] if u.get("mcq_count"))
                results[key] = f"{len(data['units'])} units, {named} named, {mcq} with MCQs"
            except Exception as exc:
                results[key] = f"FAILED {str(exc)[:60]}"

    try:
        request = urllib.request.Request(
            f"{API}/api/quiz/generate",
            data=json.dumps({"topic": "kinematics", "subject": "physics",
                             "difficulty": "medium", "grade": 9}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            quiz = json.load(response)
        questions = quiz.get("questions", [])
        complete = sum(1 for q in questions if len(q.get("options", {})) == 4 and q.get("correct"))
        results["quiz generate"] = f"{len(questions)} questions, {complete} complete"

        request = urllib.request.Request(
            f"{API}/api/quiz/evaluate",
            data=json.dumps({
                "questions": questions,
                "user_answers": {str(q["id"]): "A" for q in questions},
                "session_id": "audit-quiz",
                "topic": "kinematics",
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            marked = json.load(response)
        results["quiz evaluate"] = f"score {marked.get('score')}%, feedback {len(marked.get('feedback', []))}"
    except Exception as exc:
        results["quiz"] = f"FAILED {str(exc)[:80]}"

    try:
        with urllib.request.urlopen(
            f"{API}/api/page-image?source_file=physics_9.pdf&page=34&width=420", timeout=120
        ) as response:
            size = len(response.read())
        results["page image"] = f"{size // 1024} KB"
    except Exception as exc:
        results["page image"] = f"FAILED {str(exc)[:60]}"

    return results

JUDGE_SYSTEM = (
    "You check a tutor's answer against the textbook passages it was given.\n"
    "Reply with strict JSON only: "
    '{"verdict":"grounded|partly|unsupported|declined","unsupported_claims":["..."],'
    '"invented_numbers":true|false,"note":"one sentence"}\n'
    "grounded: every factual claim, number and quoted question comes from the passages, or is "
    "ordinary arithmetic on them.\n"
    "partly: mostly from the passages but with added facts that are not there.\n"
    "unsupported: substantial claims, numbers or exercise questions that the passages do not "
    "contain.\n"
    "declined: the answer says it could not find this in the textbook and does not improvise.\n"
    "General teaching language, worked arithmetic, and drawings the tutor made are fine."
)


# What it does: Sends one question to the live API.
# Parameters: case (Dict[str, Any]), conversation_id (Optional[int]).
# Returns: Dict[str, Any] - the API response plus timing.
def ask(case: Dict[str, Any], conversation_id: Optional[int] = None) -> Dict[str, Any]:
    payload = {
        "question": case["q"],
        "subject": case["subject"],
        "session_id": f"audit-{case['id']}",
        "grade": case["grade"],
        "conversation_id": conversation_id,
    }
    request = urllib.request.Request(
        f"{API}/api/chat",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            body = json.load(response)
    except urllib.error.HTTPError as exc:
        return {"error": f"HTTP {exc.code}: {exc.read().decode()[:200]}", "seconds": time.time() - started}
    except Exception as exc:
        return {"error": str(exc)[:200], "seconds": time.time() - started}
    body["seconds"] = round(time.time() - started, 1)
    return body


# What it does: Fetches the passages the retriever actually gave the model.
# Parameters: case (Dict[str, Any]).
# Returns: List[Dict[str, Any]] - chunk records.
def retrieved_context(case: Dict[str, Any]) -> List[Dict[str, Any]]:
    from backend.rag.retriever import retrieve_relevant_chunks

    return retrieve_relevant_chunks(
        query=case["q"], subject=case["subject"], top_k=8, grade=case["grade"]
    )


# What it does: Finds page numbers the answer claims but retrieval never returned.
# Parameters: answer (str), sources (List[Dict[str, Any]]).
# Returns: List[int] - pages cited without support.
def fabricated_pages(answer: str, sources: List[Dict[str, Any]]) -> List[int]:
    cited = {int(m) for m in re.findall(r"page\s+(\d{1,3})", answer or "", re.IGNORECASE)}
    have = {int(s["page"]) for s in sources if s.get("page")}
    # A neighbouring page is fair: a passage often continues across the page break.
    return sorted(p for p in cited if not any(abs(p - h) <= 1 for h in have))


# What it does: Asks the model to judge one answer against its own context.
# Parameters: case (Dict[str, Any]), answer (str), context (List[Dict[str, Any]]).
# Returns: Dict[str, Any] - the judge's verdict.
def judge(case: Dict[str, Any], answer: str, context: List[Dict[str, Any]]) -> Dict[str, Any]:
    passages = "\n\n---\n\n".join(
        f"[page {c['metadata'].get('page_number')}] {c['text'][:900]}" for c in context[:6]
    ) or "(no passages were retrieved)"
    prompt = (
        f"Student question: {case['q']}\n\n"
        f"TEXTBOOK PASSAGES GIVEN TO THE TUTOR:\n{passages}\n\n"
        f"TUTOR ANSWER:\n{answer[:5000]}"
    )
    # Two attempts, because a rate-limited fallback model sometimes answers in prose.
    for attempt in range(2):
        try:
            raw = invoke_chat(
                [SystemMessage(content=JUDGE_SYSTEM), HumanMessage(content=prompt)],
                temperature=0,
                max_tokens=700,
                models=["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "qwen/qwen3.6-27b"],
            )
            parsed = _parse_json(raw)
            if parsed:
                return parsed
        except Exception as exc:
            if attempt:
                return {"verdict": "judge_failed", "note": str(exc)[:120]}
            time.sleep(4)
    return {"verdict": "unparsed", "note": "judge did not return JSON"}


# What it does: Pulls the first complete JSON object out of a model reply.
# Parameters: raw (str).
# Returns: Optional[Dict[str, Any]].
def _parse_json(raw: str) -> Optional[Dict[str, Any]]:
    text = str(raw or "")
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : index + 1])
                except Exception:
                    return None
    return None


# What it does: Runs every case and scores it.
# Parameters: only_ids (Optional[List[str]]), use_judge (bool).
# Returns: List[Dict[str, Any]] - one row per case.
def run(only_ids: Optional[List[str]] = None, use_judge: bool = True) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    cases = [c for c in CASES if not only_ids or c["id"] in only_ids]

    for case in cases:
        print(f"→ {case['id']}: {case['q'][:60]}", flush=True)
        conversation_id = None
        if case.get("first_turn"):
            # Ask the opening question so the follow-up has something to refer back to.
            first = ask({**case, "q": case["first_turn"]})
            conversation_id = first.get("conversation_id")
        response = ask(case, conversation_id)
        if response.get("error"):
            rows.append({"id": case["id"], "error": response["error"]})
            print(f"   ERROR {response['error'][:80]}", flush=True)
            continue

        answer = response.get("answer", "")
        sources = response.get("sources", [])
        context = retrieved_context(case)

        row: Dict[str, Any] = {
            "id": case["id"],
            "question": case["q"],
            "subject": case["subject"],
            "grade": case["grade"],
            "expect": case["expect"],
            "seconds": response.get("seconds"),
            "answer_chars": len(answer),
            "sources": len(sources),
            "books": sorted({s.get("source_file") for s in sources if s.get("source_file")}),
            "units": sorted({s.get("chapter") for s in sources if s.get("chapter") is not None}),
            "wrong_class": sorted(
                {s.get("grade") for s in sources if s.get("grade") not in (None, case["grade"])}
            ),
            "fabricated_pages": fabricated_pages(answer, sources),
            "says_not_found": bool(
                re.search(r"could not find|not (?:in|found in) (?:the|your) textbook|no .* were found",
                          answer, re.IGNORECASE)
            ),
            "has_drawing": ("```mermaid" in answer) or ("```graph" in answer),
        }
        if use_judge:
            row["judge"] = judge(case, answer, context)
        rows.append(row)
        print(
            f"   {row['seconds']}s | units {row['units']} | judge "
            f"{row.get('judge', {}).get('verdict', '-')} | fabricated pages {row['fabricated_pages']}",
            flush=True,
        )

    return rows


# What it does: Command line entry point.
# Parameters: None.
# Returns: None.
def main() -> None:
    parser = argparse.ArgumentParser(description="Audit tutor answers end to end.")
    parser.add_argument("--out", default="/tmp/audit.json")
    parser.add_argument("--only", default=None, help="Comma separated case ids.")
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    only = [i.strip() for i in args.only.split(",")] if args.only else None
    rows = run(only, use_judge=not args.no_judge)

    with open(args.out, "w") as handle:
        json.dump(rows, handle, indent=2, ensure_ascii=False)

    verdicts: Dict[str, int] = {}
    for row in rows:
        key = row.get("judge", {}).get("verdict", "error" if row.get("error") else "n/a")
        verdicts[key] = verdicts.get(key, 0) + 1
    print("\n=== verdicts ===")
    for key, count in sorted(verdicts.items()):
        print(f"  {key}: {count}")
    print("\n=== endpoints ===")
    for name, result in check_endpoints().items():
        print(f"  {name}: {result}")

    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
