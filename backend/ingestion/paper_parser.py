"""
Turn a Federal Board model question paper into structured questions.

The board's PDFs are laid out as tables: a grid of MCQs for Section A, a table of
paired alternatives for Sections B and C, and an alignment table tying every
question to its Student Learning Outcome, cognitive level and marks. This module
reads those tables so the test system can serve real board questions instead of
invented ones.

Layouts differ between subjects and years, so nothing here assumes a fixed column
count: option columns are found from the header letters, and a question that fails
to parse is dropped rather than guessed at.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import fitz

# SLO codes read as P-09-B-53: subject, grade, domain, outcome number. The board's
# own typesetting sometimes breaks them across a line, so spaces are tolerated.
SLO_CODE = re.compile(r"\b([A-Z])\s*-\s*(\d{2})\s*-\s*([A-Z])\s*-\s*(\d{1,3})\b")

# Answer bubbles and roll-number digits survive text extraction as symbols.
BUBBLE_CHARS = "⃝○◯⓪①②③④⑤⑥⑦⑧⑨"

# Maths in these papers is typeset in the Symbol font, which lands in the private
# use area when extracted. Anything not listed here (Wingdings bubbles, the pieces
# large delimiters are built from) carries no meaning as text and is dropped.
SYMBOL_GLYPHS = {
    0xF020: " ", 0xF028: "(", 0xF029: ")", 0xF02B: "+", 0xF02D: "−",
    0xF02F: "/", 0xF03C: "<", 0xF03D: "=", 0xF03E: ">", 0xF05B: "[", 0xF05D: "]",
    0xF061: "α", 0xF062: "β", 0xF064: "δ", 0xF065: "ε",
    0xF066: "φ", 0xF067: "γ", 0xF068: "η", 0xF06B: "κ",
    0xF06C: "λ", 0xF06D: "μ", 0xF06E: "ν", 0xF070: "π",
    0xF071: "θ", 0xF072: "ρ", 0xF073: "σ", 0xF074: "τ",
    0xF075: "υ", 0xF077: "ω", 0xF078: "ξ", 0xF07A: "ζ",
    0xF044: "Δ", 0xF046: "Φ", 0xF047: "Γ", 0xF04C: "Λ",
    0xF050: "Π", 0xF051: "Θ", 0xF053: "Σ", 0xF057: "Ω",
    0xF0A5: "∞", 0xF0AC: "←", 0xF0AD: "↑", 0xF0AE: "→",
    0xF0AF: "↓", 0xF0B0: "°", 0xF0B1: "±", 0xF0B3: "≥",
    0xF0B4: "×", 0xF0B5: "∝", 0xF0B6: "∂", 0xF0B7: "·",
    0xF0B8: "÷", 0xF0B9: "≠", 0xF0BA: "≡", 0xF0BB: "≈",
    0xF0CE: "∈", 0xF0D6: "√", 0xF0F2: "∫",
}

ROMAN_VALUES = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}

COGNITIVE_NAMES = {"K": "knowledge", "U": "understanding", "A": "application"}

MARKS_CELL = re.compile(r"^[\s\d+xX×*./]+$")

OPTION_LETTERS = ("A", "B", "C", "D")


# What it does: Normalizes a fragment of extracted PDF text into a single clean line.
# Parameters: text (str) - raw text from the PDF.
# Returns: str - collapsed whitespace with answer bubbles and stray marks removed.
def clean(text: str) -> str:
    if not text:
        return ""
    text = "".join(
        SYMBOL_GLYPHS.get(ord(ch), "" if 0xE000 <= ord(ch) <= 0xF8FF else ch)
        for ch in text
    )
    text = unicodedata.normalize("NFKC", text)
    text = "".join(ch for ch in text if ch not in BUBBLE_CHARS)
    text = text.replace("​", "").replace("\xad", "")
    return " ".join(text.split()).strip()


# What it does: Rewrites an SLO code that the PDF broke across a line into one token.
# Parameters: text (str) - a fragment that may contain a spaced-out code.
# Returns: str - the code with its spacing removed, e.g. "M-09-B- 19" to "M-09-B-19".
def tidy_slo_code(text: str) -> str:
    return re.sub(r"\s*-\s*", "-", text).strip()


# What it does: Reads a roman numeral label such as "iv" as its ordinary number.
# Parameters: label (str) - a lowercase roman numeral.
# Returns: Optional[int] - the value, or None when the label is not a numeral.
def roman_to_int(label: str) -> Optional[int]:
    label = label.strip().lower()
    if not label or any(ch not in ROMAN_VALUES for ch in label):
        return None
    total = 0
    for index, char in enumerate(label):
        value = ROMAN_VALUES[char]
        following = [ROMAN_VALUES[c] for c in label[index + 1 :]]
        total += -value if following and value < max(following) else value
    return total


# What it does: Reads a marks label such as "03", "2+1" or "1×4" as a whole number.
# Parameters: label (str) - the marks cell exactly as printed on the paper.
# Returns: int - total marks, or 0 when the label carries no number.
def parse_marks(label: str) -> int:
    label = clean(label).replace("×", "x").replace("*", "x").replace(" ", "")
    if not label:
        return 0
    total = 0.0
    for part in label.split("+"):
        factors = [p for p in re.split(r"[xX]", part) if p.strip()]
        value = 1.0
        found = False
        for factor in factors:
            numbers = re.findall(r"\d+(?:\.\d+)?", factor)
            if not numbers:
                continue
            value *= float(numbers[0])
            found = True
        if found:
            total += value
    return int(round(total))


# Word lists shipped with the system, used only to confirm a repair, never to guess one.
_WORD_LIST_PATHS = ("/usr/share/dict/words", "/usr/share/dict/american-english")
_WORDS: Optional[set] = None


# What it does: Loads a word list once, so a proposed repair can be checked against it.
# Parameters: none.
# Returns: set - lowercase words, empty when the system ships no list.
def known_words() -> set:
    global _WORDS
    if _WORDS is None:
        _WORDS = set()
        for candidate in _WORD_LIST_PATHS:
            path = Path(candidate)
            if path.exists():
                try:
                    _WORDS = {line.strip().lower() for line in path.read_text(errors="ignore").splitlines()}
                except OSError:
                    _WORDS = set()
                break
    return _WORDS


# What it does: Rejoins a word the PDF broke across two lines inside a narrow column.
# Parameters: lines (List[Tuple[str, float]]) - each line's text and right edge.
# Returns: str - the lines joined, mid-word breaks closed up.
def join_lines(lines: List[Tuple[str, float]]) -> str:
    if not lines:
        return ""
    # These papers set options in columns too narrow for a long word, and Word breaks
    # the word with no hyphen: "Thermodyna" / "mics". A break is only closed up when
    # the line was full to the column edge and the join makes a real word.
    widest = max(right for _, right in lines)
    words = known_words()

    out = lines[0][0]
    for index in range(1, len(lines)):
        previous_right = lines[index - 1][1]
        current = lines[index][0]
        tail = out.rstrip()
        head = current.lstrip()
        joined = f"{tail.split()[-1] if tail.split() else ''}{head.split()[0] if head.split() else ''}"
        if (
            words
            and tail[-1:].islower()
            and head[:1].islower()
            and previous_right >= widest - 3
            and joined.lower() in words
        ):
            out = f"{tail}{head}"
        else:
            out = f"{out} {current}"
    return out


# What it does: Pulls the text of one table cell using its position on the page.
# Parameters: page (fitz.Page) - the page being read; box - the cell rectangle.
# Returns: str - cleaned cell text.
def cell_text(page: "fitz.Page", box: Optional[Sequence[float]]) -> str:
    if box is None:
        return ""
    rect = fitz.Rect(box)
    lines: List[Tuple[str, float]] = []
    for block in page.get_text("dict", clip=rect).get("blocks", []):
        for line in block.get("lines", []):
            text = "".join(span["text"] for span in line.get("spans", []))
            if text.strip():
                lines.append((text, line["bbox"][2]))
    return clean(join_lines(lines))


# What it does: Extracts a table as rows of clean strings, keeping the printed order.
# Parameters: page (fitz.Page) - the page; table - a table found by PyMuPDF.
# Returns: List[List[str]] - one list of cell strings per row.
def table_rows(page: "fitz.Page", table) -> List[List[str]]:
    # Reading each cell by its rectangle avoids the letter-splitting ("W hen")
    # that the built-in extractor introduces on these documents.
    return [[cell_text(page, box) for box in row.cells] for row in table.rows]


# What it does: Extracts table rows together with the rectangle each one occupies.
# Parameters: page (fitz.Page) - the page; table - a table found by PyMuPDF.
# Returns: List[Tuple] - (cells, rectangle) for every row, in printed order.
def table_rows_boxed(page: "fitz.Page", table) -> List[Tuple[List[str], Tuple[float, float, float, float]]]:
    return [
        ([cell_text(page, box) for box in row.cells], tuple(row.bbox))
        for row in table.rows
    ]


# What it does: Collects the words on a page once, with their positions.
# Parameters: page (fitz.Page) - the page to read.
# Returns: List[Tuple] - each word as (x0, y0, x1, y1, text).
def page_words(page: "fitz.Page") -> List[Tuple[float, float, float, float, str]]:
    return [(w[0], w[1], w[2], w[3], w[4]) for w in page.get_text("words")]


# What it does: Joins the words whose centres fall inside a rectangle.
# Parameters: words (List[Tuple]) - the page's words; band - the x/y limits to read.
# Returns: str - the cleaned text found in that area.
def words_in(words, band: Tuple[float, float, float, float]) -> str:
    x0, y0, x1, y1 = band
    picked = [
        w for w in words
        if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1
    ]
    picked.sort(key=lambda w: (round(w[1], 1), w[0]))
    return clean(" ".join(w[4] for w in picked))


# ---------------------------------------------------------------------------
# Section A: the multiple choice grid
# ---------------------------------------------------------------------------


# What it does: Finds the header row of an MCQ grid and the span of each column.
# Parameters: page (fitz.Page) - the page; table - a candidate table.
# Returns: Optional[Dict] - header row index and the x spans of every column.
def mcq_columns(page: "fitz.Page", table) -> Optional[Dict[str, Any]]:
    for row_index, row in enumerate(table.rows[:3]):
        letters: Dict[str, Any] = {}
        boxes = [box for box in row.cells if box is not None]
        for box in boxes:
            text = cell_text(page, box).strip().strip("().").upper()
            if text in OPTION_LETTERS and text not in letters:
                letters[text] = box
        if len(letters) < 4:
            continue

        ordered = [letters[letter] for letter in OPTION_LETTERS]
        # The stem sits in the column immediately left of option A. Naming it that
        # way rather than by a "Question" heading also works on the continuation
        # pages, where the grid repeats the option letters but no heading.
        left_of_a = [box for box in boxes if box[0] < ordered[0][0]]
        question_box = max(left_of_a, key=lambda box: box[0]) if left_of_a else None
        # Options that wrap can spill past their own cell, so each column runs up
        # to where the next one begins rather than stopping at its printed border.
        starts = [box[0] for box in ordered]
        bubble_left = bubble_boundary(page, table, starts[-1])
        spans = {}
        for index, letter in enumerate(OPTION_LETTERS):
            right = starts[index + 1] if index + 1 < len(starts) else bubble_left
            spans[letter] = (starts[index], right)

        question_start = question_box[0] if question_box is not None else table.bbox[0]
        return {
            "header_row": row_index,
            "table_left": table.bbox[0],
            "question_span": (question_start, starts[0]),
            "label_span": (table.bbox[0], question_start),
            "option_spans": spans,
        }
    return None


# What it does: Finds where the answer-bubble column starts, so options stop before it.
# Parameters: page (fitz.Page) - the page; table - the MCQ table; last_start (float) - option D's left edge.
# Returns: float - the x position to treat as the right edge of the last option.
def bubble_boundary(page: "fitz.Page", table, last_start: float) -> float:
    x0, y0, x1, y1 = table.bbox
    candidates = [
        w[0]
        for w in page.get_text("words")
        if y0 <= (w[1] + w[3]) / 2 <= y1
        and w[0] > last_start
        and any(ch in BUBBLE_CHARS for ch in w[4])
    ]
    return min(candidates) if candidates else x1


# What it does: Reads a Section A grid into multiple choice questions.
# Parameters: page (fitz.Page) - the page; table - the MCQ table; layout - column
#   spans to reuse when the grid runs on to a page that repeats no header.
# Returns: List[Dict] - one record per question, with its four options.
def read_mcqs(page: "fitz.Page", table, layout: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    layout = layout or mcq_columns(page, table)
    if layout is None:
        return []

    questions: List[Dict[str, Any]] = []

    for row_index, row in enumerate(table.rows):
        if row_index <= layout["header_row"]:
            continue
        top, bottom = row.bbox[1], row.bbox[3]
        label = cell_text(page, (layout["label_span"][0], top, layout["label_span"][1], bottom))
        stem = cell_text(page, (layout["question_span"][0], top, layout["question_span"][1], bottom))
        options = {
            letter: cell_text(page, (span[0], top, span[1], bottom))
            for letter, span in layout["option_spans"].items()
        }

        number = read_mcq_number(label)
        if number is None:
            # A wrapped question continues on the next grid row under a blank label.
            if questions and (stem or any(options.values())):
                previous = questions[-1]
                previous["text"] = f"{previous['text']} {stem}".strip()
                for letter, value in options.items():
                    if value:
                        previous["options"][letter] = f"{previous['options'][letter]} {value}".strip()
            continue

        if not stem or sum(1 for value in options.values() if value) < 4:
            continue

        questions.append(
            {
                "section": "A",
                "kind": "mcq",
                "number": number,
                "part": str(number),
                "text": stem,
                "options": options,
                "marks": 1,
                "marks_label": "1",
                "bbox": [round(value, 1) for value in row.bbox],
            }
        )
    return questions


# What it does: Reads an MCQ row label, whether printed as "3." or "(iii)".
# Parameters: label (str) - the label cell for that row.
# Returns: Optional[int] - the question's position in the section.
def read_mcq_number(label: str) -> Optional[int]:
    text = clean(label).strip("().").strip().rstrip(".")
    if not text:
        return None
    if text.isdigit():
        return int(text)
    return roman_to_int(text)



# What it does: Drops MCQs that are really stray grid fragments or repeated numbers.
# Parameters: questions (List[Dict]) - every question parsed from one paper.
# Returns: List[Dict] - the questions with unusable MCQs removed, order preserved.
def keep_sound_mcqs(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    best: Dict[int, Dict[str, Any]] = {}
    for question in questions:
        if question["kind"] != "mcq":
            continue
        options = [value for value in question["options"].values() if value]
        # Small diagrams and inequality boxes are detected as tables too; a real
        # question has a sentence for a stem and four options that differ.
        if len(question["text"]) < 12 or len(set(options)) < 3:
            continue
        current = best.get(question["number"])
        if current is None or len(question["text"]) > len(current["text"]):
            best[question["number"]] = question

    kept = set(id(question) for question in best.values())
    return [q for q in questions if q["kind"] != "mcq" or id(q) in kept]



# What it does: Judges whether a question's text survived extraction intact.
# Parameters: question (Dict) - a parsed question.
# Returns: str - "ok", or "low" when the wording is too broken up to trust.
def text_confidence(question: Dict[str, Any]) -> str:
    body = question["text"] + " " + " ".join(question.get("options", {}).values())
    letters = sum(1 for ch in body if ch.isalpha())
    visible = sum(1 for ch in body if not ch.isspace())
    if not visible:
        return "low"
    # Equations are typeset glyph by glyph, so a stem that is mostly symbols and
    # loose digits has almost certainly lost its layout and needs the page image.
    if letters / visible < 0.55:
        return "low"
    # A run of loose single characters is the other sign of a collapsed equation.
    if re.search(r"(?:(?:^|\s)[^\s\W_]{1}(?=\s)){3,}", question["text"]):
        return "low"
    return "ok"


# ---------------------------------------------------------------------------
# Sections B and C: paired alternatives
# ---------------------------------------------------------------------------


# What it does: Finds the column that holds the "OR" between two alternatives.
# Parameters: cells (Sequence[str]) - one row of the table.
# Returns: Optional[int] - the index of that column, or None when the row has no choice.
def or_index(cells: Sequence[str]) -> Optional[int]:
    for index, cell in enumerate(cells):
        # Some papers set it as "O R" across two glyph runs.
        if cell.replace(" ", "").upper() == "OR":
            return index
    return None


# What it does: Splits one side of a choice row into its label, question and marks.
# Parameters: cells (Sequence[str]) - the cells on that side of the OR column.
# Returns: Tuple[str, str, str] - label, question text and marks label.
def split_side(cells: Sequence[str]) -> Tuple[str, str, str]:
    parts = list(cells)
    label = ""
    if parts and re.match(r"^\(?\s*(?:[ivxlc]+|\d{1,2}|Q\.?\s*\d+)\s*\)?[.)]?$", parts[0], re.IGNORECASE):
        label = parts.pop(0)

    marks = ""
    for index in range(len(parts) - 1, -1, -1):
        candidate = parts[index]
        if candidate and MARKS_CELL.match(candidate) and re.search(r"\d", candidate):
            marks = candidate
            parts.pop(index)
            break

    return label, " ".join(part for part in parts if part).strip(), marks


# What it does: Reads a question label such as "(iv)" or "Q.3" into section and part.
# Parameters: label (str) - the label printed in the first column.
# Returns: Tuple[Optional[str], str] - section letter when known, and the part key.
def read_label(label: str) -> Tuple[Optional[str], str]:
    text = clean(label).strip("().").strip().rstrip(".")
    if not text:
        return None, ""
    q_match = re.match(r"^Q\.?\s*(\d+)$", text, re.IGNORECASE)
    if q_match:
        number = int(q_match.group(1))
        return section_for_question(number), f"Q{number}"
    if roman_to_int(text) is not None:
        return "B", text.lower()
    if text.isdigit():
        return "A", text
    return None, text.lower()


# What it does: Maps a top-level question number to its section of the paper.
# Parameters: number (int) - the printed question number.
# Returns: str - "A" for Q1, "B" for Q2, "C" for anything later.
def section_for_question(number: int) -> str:
    if number <= 1:
        return "A"
    if number == 2:
        return "B"
    return "C"


# What it does: Reads the Section B and C tables into short and extended questions.
# Parameters: rows - (cells, rectangle) pairs from one table; carried (str) - the last label seen.
# Returns: Tuple[List[Dict], str] - question records and the label to carry forward.
def read_choice_rows(rows, carried: str = "") -> Tuple[List[Dict[str, Any]], str]:
    questions: List[Dict[str, Any]] = []
    last_label = carried

    for cells, box in rows:
        divider = or_index(cells)
        if divider is None:
            continue
        if SLO_CODE.search(" ".join(cell for cell in cells if cell)):
            continue
        left_label, left_text, left_marks = split_side(cells[:divider])
        _, right_text, right_marks = split_side(cells[divider + 1 :])
        if not left_text and not right_text:
            continue

        label = left_label or last_label
        section, part = read_label(label)
        if section is None or section == "A":
            continue
        last_label = label

        kind = "short" if section == "B" else "long"
        default_marks = 3 if section == "B" else 6
        for choice, text, marks_label in (
            ("first", left_text, left_marks),
            ("second", right_text, right_marks),
        ):
            if not text:
                continue
            questions.append(
                {
                    "section": section,
                    "kind": kind,
                    "number": part,
                    "part": part,
                    "choice": choice,
                    "text": text,
                    "marks": parse_marks(marks_label) or default_marks,
                    "marks_label": marks_label or "",
                    "bbox": [round(value, 1) for value in box],
                }
            )
    return questions, last_label


# ---------------------------------------------------------------------------
# The alignment table: outcomes, cognitive levels and domains
# ---------------------------------------------------------------------------


# What it does: Splits an alignment cell holding two alternatives on its OR divider.
# Parameters: text (str) - the SLO cell as printed.
# Returns: List[str] - one entry per alternative, in printed order.
def split_alternatives(text: str) -> List[str]:
    return [part.strip() for part in re.split(r"\s+O\s?R\s+", text, flags=re.IGNORECASE) if part.strip()]


# What it does: Reads one SLO reference into its code and description.
# Parameters: text (str) - a fragment such as "[SLO: P-09-B-78] Describe how ...".
# Returns: Tuple[Optional[str], str] - the outcome code and the outcome text.
def read_slo(text: str) -> Tuple[Optional[str], str]:
    match = SLO_CODE.search(text)
    if not match:
        return None, clean(text)
    tail = re.sub(r"^\s*[\]\):.,-]+\s*", "", text[match.end() :])
    return tidy_slo_code(match.group(0)), clean(tail)


# What it does: Reads the domain label out of an alignment row.
# Parameters: text (str) - the row's joined text.
# Returns: Optional[str] - the content domain, when the row names one.
def read_domain(text: str) -> Optional[str]:
    match = re.search(r"Domain\s+([A-Z])(?:\s*\(([^)]{1,60})\))?", text)
    if not match:
        return None
    label = f"Domain {match.group(1)}"
    return f"{label} ({match.group(2).strip()})" if match.group(2) else label


# What it does: Finds which question an alignment row describes.
# Parameters: cells (Sequence[str]) - the row; joined (str) - its text.
# Returns: Tuple[Optional[str], str] - the section and part the row belongs to.
def alignment_reference(cells: Sequence[str], joined: str) -> Tuple[Optional[str], str]:
    # Most papers print an explicit reference such as "A: Q1(3)" or "Q2(vii)".
    explicit = re.search(r"\b(?:([ABC])\s*[:.]\s*)?Q\.?\s*(\d+)\s*\(\s*([ivxlc\d]{1,6})\s*\)", joined, re.IGNORECASE)
    if explicit:
        number = int(explicit.group(2))
        section = (explicit.group(1) or "").upper() or section_for_question(number)
        inner = explicit.group(3).lower()
        return section, inner if section != "A" else str(read_mcq_number(inner) or inner)

    bare = re.search(r"\b(?:([ABC])\s*[:.]\s*)?Q\.?\s*(\d+)\b", joined)
    if bare and (bare.group(1) or int(bare.group(2)) >= 3):
        number = int(bare.group(2))
        section = (bare.group(1) or "").upper() or section_for_question(number)
        return section, f"Q{number}"

    return read_label(cells[0] if cells else "")


# What it does: Builds the question-to-outcome map from a paper's alignment tables.
# Parameters: pages (List[fitz.Page]) - the alignment pages.
# Returns: Dict[Tuple[str, str], Dict] - outcome data keyed by section and part.
def read_alignment(pages: List["fitz.Page"]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    mapping: Dict[Tuple[str, str], Dict[str, Any]] = {}
    mcq_order = 0

    for page in pages:
        for table in page.find_tables().tables:
            for cells in table_rows(page, table):
                joined = " ".join(cell for cell in cells if cell)
                if not SLO_CODE.search(joined):
                    continue
                # The framework's syllabus tables list outcomes with no paper reference.
                if re.search(r"Form of Assessment|Number of Periods", joined, re.IGNORECASE):
                    continue

                section, part = alignment_reference(cells, joined)
                if section is None:
                    continue

                # Where Section A rows are numbered as roman parts, the nth row is the nth MCQ.
                if section == "A":
                    if part.isdigit():
                        mcq_order = max(mcq_order, int(part))
                    else:
                        mcq_order += 1
                        part = str(mcq_order)

                divider = or_index(cells)
                if divider is not None:
                    alternatives = [
                        " ".join(cell for cell in cells[:divider] if cell),
                        " ".join(cell for cell in cells[divider + 1 :] if cell),
                    ]
                else:
                    alternatives = split_alternatives(joined)

                level = re.search(r"(?:^|\s)([KUA])(?:\s|$)", " ".join(cells[-3:]))
                entry = mapping.setdefault(
                    (section, part),
                    {
                        "cognitive_level": level.group(1) if level else None,
                        "domain": read_domain(joined),
                        "choices": [],
                    },
                )
                if entry["cognitive_level"] is None and level:
                    entry["cognitive_level"] = level.group(1)
                for alternative in alternatives:
                    code, description = read_slo(alternative)
                    if code:
                        entry["choices"].append({"slo_code": code, "slo_text": description})
    return mapping


# What it does: Attaches outcome code, cognitive level and domain to each question.
# Parameters: questions (List[Dict]) - parsed questions; alignment - the outcome map.
# Returns: None - the questions are updated in place.
def apply_alignment(questions: List[Dict[str, Any]], alignment: Dict[Tuple[str, str], Dict[str, Any]]) -> None:
    for question in questions:
        entry = alignment.get((question["section"], str(question["part"]).lower()))
        if not entry:
            continue
        level = entry.get("cognitive_level")
        question["cognitive_level"] = level
        question["cognitive_label"] = COGNITIVE_NAMES.get(level or "")
        question["domain"] = entry.get("domain")

        choices = entry.get("choices") or []
        if not choices:
            continue
        index = 0 if question.get("choice") in (None, "first") else 1
        chosen = choices[index] if index < len(choices) else choices[0]
        question["slo_code"] = chosen.get("slo_code")
        question["slo_text"] = chosen.get("slo_text")


# ---------------------------------------------------------------------------
# Reading a whole paper
# ---------------------------------------------------------------------------


# What it does: Locates the pages carrying the model paper and its SLO alignment.
# Parameters: doc (fitz.Document) - an opened board PDF.
# Returns: Dict[str, List[int]] - page indices for the "paper" and "alignment" roles.
def locate_pages(doc: "fitz.Document") -> Dict[str, List[int]]:
    paper_start: Optional[int] = None
    for index in range(len(doc)):
        text = " ".join(doc[index].get_text("text").split())
        if re.search(r"Section\s*[-–—]\s*A", text, re.IGNORECASE) and "Marks" in text:
            paper_start = index
            break

    paper: List[int] = []
    alignment: List[int] = []
    if paper_start is None:
        return {"paper": paper, "alignment": alignment}

    for index in range(paper_start, len(doc)):
        text = " ".join(doc[index].get_text("text").split())
        starts_alignment = bool(
            re.search(r"Alignment of Questions", text, re.IGNORECASE)
            or re.search(r"SLOs? of (?:the )?Model Paper", text, re.IGNORECASE)
        )
        if starts_alignment:
            alignment.append(index)
        elif alignment:
            # The paper always precedes its alignment table, so nothing after the
            # alignment begins can be a question page.
            if "Table of Specification" in text:
                break
            alignment.append(index)
        else:
            paper.append(index)
    return {"paper": paper, "alignment": alignment}


# What it does: Parses one board PDF into a paper record with its questions.
# Parameters: path (Path) - the PDF; subject, grade, year - what the manifest says it is.
# Returns: Dict[str, Any] - the paper, with a "questions" list that may be empty.
def parse_paper(path: Path, subject: str, grade: int, year: str) -> Dict[str, Any]:
    doc = fitz.open(path)
    try:
        roles = locate_pages(doc)
        questions: List[Dict[str, Any]] = []
        carried = ""

        mcq_layout: Optional[Dict[str, Any]] = None

        for index in roles["paper"]:
            page = doc[index]
            page_text = " ".join(page.get_text("text").split())
            past_section_a = bool(re.search(r"SECTION\s*[-–—]\s*[BC]", page_text, re.IGNORECASE))

            for table in page.find_tables().tables:
                layout = mcq_columns(page, table)
                if layout is not None:
                    mcq_layout = layout
                found = read_mcqs(page, table, layout)
                if found:
                    for record in found:
                        record["source_page"] = index + 1
                    questions.extend(found)
                    continue

                rows = table_rows_boxed(page, table)
                if not rows:
                    continue

                # The MCQ grid often runs on to the next page without repeating its
                # header, so the columns found on the first page are reused.
                if (
                    layout is None
                    and mcq_layout is not None
                    and not past_section_a
                    and all(or_index(cells) is None for cells, _ in rows)
                ):
                    carried_mcqs = read_mcqs(page, table, {**mcq_layout, "header_row": -1})
                    if carried_mcqs:
                        for record in carried_mcqs:
                            record["source_page"] = index + 1
                        questions.extend(carried_mcqs)
                        continue

                found, carried = read_choice_rows(rows, carried)
                for record in found:
                    record["source_page"] = index + 1
                questions.extend(found)

        questions = keep_sound_mcqs(questions)
        for question in questions:
            question["text_confidence"] = text_confidence(question)
        apply_alignment(questions, read_alignment([doc[i] for i in roles["alignment"]]))

        paper_id = f"{subject}_{grade}_{year}_{path.stem.rsplit('_', 1)[-1]}"
        taken: Dict[str, int] = {}
        for order, question in enumerate(questions, start=1):
            suffix = f"-{question['choice']}" if question.get("choice") else ""
            identifier = f"{paper_id}-{question['section']}{question['part']}{suffix}"
            repeat = taken.get(identifier, 0)
            taken[identifier] = repeat + 1
            question.update(
                {
                    "id": identifier if not repeat else f"{identifier}-{repeat + 1}",
                    "paper_id": paper_id,
                    "subject": subject,
                    "grade": grade,
                    "year": year,
                    "origin": "model_paper",
                    "source": f"FBISE model question paper {year}",
                    "source_file": path.name,
                    "order": order,
                }
            )

        return {
            "paper_id": paper_id,
            "subject": subject,
            "grade": grade,
            "year": year,
            "source_file": path.name,
            "paper_pages": [index + 1 for index in roles["paper"]],
            "alignment_pages": [index + 1 for index in roles["alignment"]],
            "questions": questions,
        }
    finally:
        doc.close()
