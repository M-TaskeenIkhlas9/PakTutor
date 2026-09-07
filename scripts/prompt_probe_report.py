"""
Turn the probe transcript into something readable.

Groups the fifty probes by what they were testing, shows the prompt beside the
opening of the answer it produced, and lists the failures on their own so they are
not lost in the middle of a long table.

Run:  backend/.venv/bin/python scripts/prompt_probe_report.py [--full]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "docs" / "prompt-probe.json"

FAILURE_WORDS = ("WRONG", "DID NOT", "INVENTED", "EMPTY", "ERROR")


# What it does: Says whether a probe's checks record a real failure.
# Parameters: row (dict) - one probe result.
# Returns: bool - True when something went wrong.
def failed(row: dict) -> bool:
    joined = " ".join(row.get("checks") or [])
    return any(word in joined for word in FAILURE_WORDS)


# What it does: Prints the probes grouped by what they were testing.
# Parameters: none - reads --full from the command line.
# Returns: int - process exit code.
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="show more of each answer")
    args = parser.parse_args()

    if not REPORT.exists():
        print("  No transcript yet. Run scripts/prompt_probe.py first.")
        return 1

    rows = json.loads(REPORT.read_text())
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["cat"]].append(row)

    width = 150 if args.full else 96
    for category in ("language", "intent", "scope", "follow-up", "bait", "steering", "format"):
        items = grouped.get(category)
        if not items:
            continue
        print(f"\n{'=' * 4} {category.upper()} {'=' * 4}")
        for row in items:
            mark = "FAIL" if failed(row) else "ok  "
            print(f"\n  [{mark}] {row['id']}. {row['tech']}")
            if row.get("setup"):
                print(f"     first asked : {row['setup']}")
            print(f"     prompt      : {row['q']}")
            print(f"     chapters    : {row['units']}  pages {row.get('pages')}")
            print(f"     answered    : {row['answer'][:width]}…")
            if row.get("checks"):
                print(f"     checks      : {' | '.join(row['checks'])}")

    failures = [r for r in rows if failed(r)]
    print(f"\n{'=' * 40}\n  {len(rows)} probes, {len(failures)} failed")
    if failures:
        print("  Failures:")
        for row in failures:
            print(f"    {row['id']:>2}. {row['tech']:<28} {' | '.join(row['checks'])}")

    by_cat = Counter(r["cat"] for r in rows)
    fail_cat = Counter(r["cat"] for r in failures)
    print("\n  By category:")
    for category, total in by_cat.items():
        print(f"    {category:<12} {total - fail_cat[category]:>2}/{total} passed")

    slow = [r for r in rows if (r.get("seconds") or 0) > 20]
    print(f"\n  {len(slow)} of {len(rows)} answers took over 20 seconds "
          f"(the primary model rate-limits and a backup answers).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
