"""
Check that the app understands how a student actually types.

The old keyword parser understood 1 of these 12 lines. Anything that drops below the
expectations recorded here has made the app harder to talk to, which is the failure that
matters most for a student who is already struggling.

    python scripts/check_understanding.py            # patterns only, no API calls
    python scripts/check_understanding.py --model    # allow the model to read the hard ones
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.rag.understanding import understand  # noqa: E402

# Each case: what a student types, then only the fields that must come out right. A field
# left out is not checked, because there is often more than one fair reading.
CASES = [
    ("give me solution of exercise 1.1 question 2", {"unit": 1, "exercise": "1.1", "question": 2, "intent": "solve"}),
    ("q2 ka answer", {"question": 2, "language": "roman_urdu"}),
    ("sawal no 2", {"question": 2}),
    ("how do i do number 3 part iii", {"question": 3, "part": "iii", "intent": "solve"}),
    ("exercise 1.1 ke mcqs do", {"unit": 1, "exercise": "1.1", "content_type": "mcq", "intent": "list"}),
    # "I didn't understand this" is a second attempt, not a first question.
    ("mujhe ye samajh nahi aya", {"language": "roman_urdu", "intent": "simpler"}),
    ("i still dont get it", {"intent": "simpler"}),
    ("dobara asan tarike se batao", {"intent": "simpler", "language": "roman_urdu"}),
    ("yeh kaise hota hai", {"language": "roman_urdu"}),
    ("i don't understand negative exponents", {"intent": "explain"}),
    ("16^1/2 x 16^1/4 kaise solve karein", {"intent": "solve"}),
    ("is ka step by step batao", {"intent": "solve", "language": "roman_urdu"}),
    ("unit 3 ke short questions", {"unit": 3, "content_type": "short_questions"}),
    ("page 21 par kya hai", {"page": 21}),
    ("newton ka teeno laws ko smjhao", {"language": "roman_urdu", "intent": "explain"}),
    ("give me one more like this to practise", {"intent": "practice"}),
    ("is my answer 3/4 correct", {"intent": "check"}),
    ("chapter 5 numericals solve karo", {"unit": 5, "content_type": "numericals"}),
    ("explain photosynthesis", {"intent": "explain", "language": "english"}),
    ("what are the parts of a cell", {"intent": "explain"}),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="allow the model to read the hard lines")
    args = parser.parse_args()

    passed = failed = 0
    for typed, expected in CASES:
        found = understand(typed, use_model=args.model)
        wrong = {
            field: (getattr(found, field), want)
            for field, want in expected.items()
            if getattr(found, field) != want
        }
        if wrong:
            failed += 1
            print(f"  MISREAD  {typed}")
            for field, (got, want) in wrong.items():
                print(f"             {field}: got {got!r}, expected {want!r}")
        else:
            passed += 1
            print(f"  ok       {typed}")

    total = passed + failed
    print(f"\n{passed} of {total} phrasings understood" + ("" if args.model else "  (patterns only)"))
    if failed:
        print("The keyword parser this replaced understood 1 of 12.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
