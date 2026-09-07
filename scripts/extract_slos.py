"""
Build the Student Learning Outcome catalogue from FBISE assessment frameworks.

The board examines outcomes, not chapters. Each framework lists every outcome with its code,
its wording, whether it is examined in the final paper or only taught, and its cognitive level.
That is exactly what a paper generator and a weakness report need, so it is pulled out once
into JSON rather than re-read from PDFs at runtime.

Run:  PYTHONPATH=. backend/.venv/bin/python scripts/extract_slos.py --pdf /tmp/fbise/phy9.pdf \
        --subject physics --grade 9
"""

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List

import fitz

_OUT = Path(__file__).resolve().parent.parent / "backend" / "data" / "slos"

# "[SLO: P-09-B-34] Describe and identify states of equilibrium"
_SLO = re.compile(r"\[?SLO:?\s*([A-Z]-\d{2}-[A-Z]-\d{1,3})\]?\s*(.*)", re.IGNORECASE)
_FORM = re.compile(r"(?i)\b(summative|formative)\b")
_PBA = re.compile(r"(?i)\bPBA\b|practical based assessment")
_LEVELS = ("Knowledge", "Understanding", "Application")


# What it does: Splits the framework text into one record per learning outcome.
# Parameters: text (str) - the whole framework text, subject (str), grade (int).
# Returns: List[Dict[str, Any]] - outcome records.
def parse_outcomes(text: str, subject: str, grade: int) -> List[Dict[str, Any]]:
    lines = [line.strip() for line in text.split("\n")]
    records: List[Dict[str, Any]] = []
    current: Dict[str, Any] = {}

    for line in lines:
        match = _SLO.search(line)
        if match:
            if current:
                records.append(current)
            current = {
                "code": match.group(1).upper(),
                "subject": subject,
                "grade": grade,
                "text": match.group(2).strip(),
                "form": None,
                "levels": [],
                "practical": False,
            }
            continue
        if not current:
            continue

        # The columns after the description carry the assessment form and cognitive level.
        form = _FORM.search(line)
        if form and current["form"] is None:
            current["form"] = form.group(1).lower()
        if _PBA.search(line):
            current["practical"] = True
        for level in _LEVELS:
            if level in line and level not in current["levels"]:
                current["levels"].append(level)
        # Continuation of the description, before the columns begin.
        if (
            current["form"] is None
            and not form
            and len(line) > 3
            and not any(level in line for level in _LEVELS)
            and "Question(s)" not in line
            and not line.lower().startswith("page ")
            and len(current["text"]) < 400
        ):
            current["text"] = f"{current['text']} {line}".strip()

    if current:
        records.append(current)

    # A code can repeat across the framework and the model paper; keep the fullest record.
    best: Dict[str, Dict[str, Any]] = {}
    for record in records:
        record["text"] = " ".join(record["text"].split())[:400]
        existing = best.get(record["code"])
        if existing is None or len(record["text"]) > len(existing["text"]):
            best[record["code"]] = record
    return [best[code] for code in sorted(best)]


# What it does: Reads one framework PDF and writes its outcome catalogue.
# Parameters: pdf (Path), subject (str), grade (int).
# Returns: int - how many outcomes were stored.
def extract(pdf: Path, subject: str, grade: int) -> int:
    document = fitz.open(str(pdf))
    text = "\n".join(document[i].get_text("text") for i in range(len(document)))
    document.close()

    records = parse_outcomes(text, subject, grade)
    if not records:
        print(f"  {pdf.name}: no outcomes found")
        return 0

    _OUT.mkdir(parents=True, exist_ok=True)
    out = _OUT / f"{subject}_{grade}.json"
    out.write_text(json.dumps(records, indent=2, ensure_ascii=False))

    summative = sum(1 for r in records if r["form"] == "summative")
    practical = sum(1 for r in records if r["practical"])
    levels = {level: sum(1 for r in records if level in r["levels"]) for level in _LEVELS}
    print(
        f"  {out.name}: {len(records)} outcomes | {summative} examined | {practical} practical | {levels}"
    )
    return len(records)


# What it does: Command line entry point.
# Parameters: None.
# Returns: None.
def main() -> None:
    parser = argparse.ArgumentParser(description="Extract SLOs from an assessment framework.")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--grade", type=int, required=True)
    args = parser.parse_args()
    extract(Path(args.pdf), args.subject.lower(), args.grade)


if __name__ == "__main__":
    main()
