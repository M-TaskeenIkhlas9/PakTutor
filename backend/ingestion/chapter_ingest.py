"""
Unit-aware ingestion for scanned textbooks.

Page text comes from the OCR cache (so re-chunking costs seconds, not half an hour) and
unit numbers come from backend.ingestion.unit_map, which enforces monotonic unit starts
instead of the old sticky regex that mislabelled most of the book.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend.ingestion.ocr_cache import get_page_texts, load_cache_field
from backend.ingestion.preprocessor import clean_text
from backend.ingestion.question_shape import label_for, looks_like_exercise
from backend.ingestion.unit_map import (
    build_page_unit_map,
    build_unit_titles,
    page_header_title,
    summarize_units,
)

_CHAPTER_PATTERNS = (
    re.compile(r"\bchapter\s+(\d+)\b", re.IGNORECASE),
    re.compile(r"\bch\.?\s*(\d+)\b", re.IGNORECASE),
    re.compile(r"\bCHAPTER\s+(\d+)\b"),
    re.compile(r"\bunit\s+(\d+)\b", re.IGNORECASE),
    re.compile(r"\bUNIT\s+(\d+)\b"),
)

# Option markers differ by book: physics and biology print "A." at the start of a line,
# chemistry and mathematics print "(a)" inline. Both must count as options.
_MCQ_OPTION_LINE = re.compile(r"(?:^|\n)\s*\(?[A-Da-d][\.\)]\s", re.MULTILINE)
_MCQ_INLINE_OPTION = re.compile(r"\(\s*[A-Da-d]\s*\)\s*\S|(?<![A-Za-z0-9])[A-Da-d][\.\)]\s*\S")
# Questions are numbered "1." in some books and "(i)", "(ii)" in others.
# Digit numbering only counts at the start of a line, so decimals like "9.8 m/s" are not
# mistaken for a new question. Roman numerals in brackets are unambiguous and split inline,
# which is how the chemistry and mathematics books run their questions together.
_QUESTION_SPLIT = re.compile(
    r"(?=(?:\n|^)\s*\d{1,2}[\.\)]\s+)"
    r"|(?=\(\s*(?:i{1,3}|iv|vi{0,3}|ix|xi{0,3}|xiv|xv|x)\s*\))",
    re.MULTILINE | re.IGNORECASE,
)
# Phrases that introduce an objective section. "Encircle the correct answer" is the wording
# in the chemistry and mathematics books; the physics book says "multiple choice questions".
_MCQ_MARKERS = (
    "multiple choice questions",
    "multiple choice question",
    "encircle the correct",
    "choose the correct",
    "choose the best",
    "tick the correct",
    "select the correct",
    "objective type",
)
# Every unit ends with a numericals section: "NUMERICAL RESPONSE QUESTIONS" in these books,
# "Numerical Problems" in others. Students ask for these by name and they were previously
# indistinguishable from theory.
_NUMERICAL_MARKERS = (
    "numerical response question",
    "numerical response questions",
    "numerical problems",
    "numerical problem",
    "numericals",
)
# Numbered items on a numericals page, which OCR often runs together on one line.
_NUMERICAL_SPLIT = re.compile(r"(?=(?:^|\s)\d{1,2}[\.\)]\s+[A-Z])", re.MULTILINE)

_SHORT_QUESTION_MARKERS = (
    "short questions",
    "short question",
    "short answer questions",
    "short answer question",
    "short response question",
)


# What it does: Detects chapter or unit number from page text.
# Parameters: text (str).
# Returns: Optional[int].
def detect_chapter_number(text: str) -> Optional[int]:
    if not text:
        return None
    for pattern in _CHAPTER_PATTERNS:
        match = pattern.search(text)
        if match:
            return int(match.group(1))
    return None


# What it does: Classifies page/chunk content type.
# Parameters: text (str).
# Returns: str.
def detect_content_type(text: str) -> str:
    text_lower = (text or "").lower()
    options = _count_mcq_options(text or "")
    has_marker = any(marker in text_lower for marker in _MCQ_MARKERS)
    if has_marker and options >= 3:
        return "mcq"
    if "multiple choice questions" in text_lower:
        return "mcq"
    if any(m in text_lower for m in _NUMERICAL_MARKERS):
        return "numericals"
    if any(m in text_lower for m in _SHORT_QUESTION_MARKERS):
        return "short_questions"
    if "long question" in text_lower:
        return "long_questions"
    if "exercise" in text_lower or "review questions" in text_lower:
        return "exercise"
    # The heading is often a graphic the scanner cannot read, so a block of questions is
    # recognised by its shape when it carries no heading at all.
    if looks_like_exercise(text or ""):
        return label_for(text or "")
    return "theory"


# What it does: Counts A–D option markers (line-start or inline, e.g. "A. x B. y").
# Parameters: text (str).
# Returns: int.
def _count_mcq_options(text: str) -> int:
    line_opts = len(_MCQ_OPTION_LINE.findall(text or ""))
    inline_opts = len(_MCQ_INLINE_OPTION.findall(text or ""))
    return max(line_opts, inline_opts)


# What it does: True when chunk has real A–D options (filters OCR header-only noise).
# Parameters: text (str).
# Returns: bool.
def is_valid_mcq_chunk(text: str) -> bool:
    if not text or len(text) < 45:
        return False
    if _count_mcq_options(text) < 2:
        return False
    numbered = bool(re.search(r"\d+[\.\)]\s+", text)) or bool(
        re.search(r"\(\s*[ivxIVX]{1,4}\s*\)", text)
    )
    if any(marker in text.lower() for marker in _MCQ_MARKERS):
        return _count_mcq_options(text) >= 2
    return numbered or len(text) >= 80


# Matches a single option marker: "(a)" or "a." or "A)".
_OPTION_TOKEN_RE = re.compile(r"\(\s*([A-Da-d])\s*\)|(?:(?<=\s)|^)([A-Da-d])[\.\)](?=\s)")


# What it does: Splits an objective page into one chunk per question using its option groups.
# Parameters: text (str) - page text whose question numbers OCR did not preserve.
# Returns: List[str] - one chunk per question, each ending after its last option.
#
# Chemistry and mathematics pages often lose their "(i)", "(ii)" numbering in the scan, but
# every question still ends with an (a)-(d) option set, which is a reliable boundary.
def split_mcqs_by_option_groups(text: str) -> List[str]:
    tokens = []
    for match in _OPTION_TOKEN_RE.finditer(text):
        letter = (match.group(1) or match.group(2) or "").lower()
        if letter:
            tokens.append((match.start(), match.end(), letter))
    if len(tokens) < 4:
        return []

    groups: List[List[tuple]] = []
    for token in tokens:
        letter = token[2]
        if not groups or letter == "a" or letter <= groups[-1][-1][2]:
            groups.append([token])
        else:
            groups[-1].append(token)

    chunks: List[str] = []
    cursor = 0
    for group in groups:
        if len(group) < 2:
            continue
        end = group[-1][1]
        # Carry the tail of the option text (its wording) up to the next question's start.
        chunk = text[cursor:end].strip()
        cursor = end
        if len(chunk) >= 45:
            chunks.append(chunk)
    # Whatever follows the final option set belongs to that last question.
    if chunks and cursor < len(text):
        tail = text[cursor:].strip()
        if tail and len(tail) < 400:
            chunks[-1] = f"{chunks[-1]} {tail}".strip()
    return chunks


# What it does: Splits one page's MCQ text into one chunk per numbered question.
# Parameters: text (str) - single page OCR text.
# Returns: List[str].
def split_mcqs_individually(text: str) -> List[str]:
    text = clean_text(text)
    if not text:
        return []

    lowered = text.lower()
    starts = [lowered.find(marker) for marker in _MCQ_MARKERS if lowered.find(marker) >= 0]
    if starts:
        text = text[min(starts):]

    parts = [p.strip() for p in _QUESTION_SPLIT.split(text) if p.strip()]
    chunks: List[str] = []
    for part in parts:
        numbered = re.search(r"\d+[\.\)]\s+", part) or re.search(r"\(\s*[ivxIVX]{1,4}\s*\)", part)
        if _count_mcq_options(part) >= 2 and numbered:
            chunks.append(part)
    if len(chunks) >= 2:
        return chunks

    # Numbering was lost in the scan: fall back to splitting on option groups.
    grouped = [c for c in split_mcqs_by_option_groups(text) if _count_mcq_options(c) >= 2]
    if len(grouped) >= 2:
        return grouped

    if is_valid_mcq_chunk(text):
        return [text]
    return []


# What it does: Splits a numericals page into one chunk per numbered problem.
# Parameters: text (str) - page text of a numericals section.
# Returns: List[str] - one problem per chunk, header kept with the first.
def split_numericals_individually(text: str) -> List[str]:
    text = clean_text(text)
    if not text:
        return []
    lowered = text.lower()
    starts = [lowered.find(m) for m in _NUMERICAL_MARKERS if lowered.find(m) >= 0]
    if starts:
        text = text[min(starts):]
    parts = [p.strip() for p in _NUMERICAL_SPLIT.split(text) if p.strip()]
    problems = [p for p in parts if len(p) >= 25 and re.match(r"^\d{1,2}[\.\)]", p)]
    if len(problems) >= 2:
        return problems
    return [text] if len(text) >= 40 else []


# What it does: Splits short-answer / exercise question text into one chunk per numbered question.
# Parameters: text (str).
# Returns: List[str].
def split_short_questions_individually(text: str) -> List[str]:
    text = clean_text(text)
    if not text:
        return []
    lowered = text.lower()
    for marker in _SHORT_QUESTION_MARKERS:
        idx = lowered.find(marker)
        if idx >= 0:
            text = text[idx:]
            break
    parts = [p.strip() for p in _QUESTION_SPLIT.split(text) if p.strip()]
    out = [p for p in parts if len(p) >= 25 and re.search(r"\d+\.\s+", p)]
    return out if out else ([text] if len(text) >= 40 else [])


# "EXERCISE 8.1" as the book prints it above a set of questions. Until the maths pages were
# re-read by a vision model these headings were mostly lost - they are set as styled
# graphics, and the scanner found 3 of 13 in the class 9 book - which is why asking for
# exercise 8.1 could only ever land on whatever page of unit 8 happened to look similar.
# Every exercise in these books is numbered with a single digit after the dot - 8.1 to 8.6,
# never 8.25. A scan that reads "Exercise 4.25" has bled a page number or a figure label into
# the heading, and a wrong label carried across the rest of a unit is worse than none, so a
# following digit rejects the match outright.
EXERCISE_LABEL = re.compile(r"(?i)\bexercise\s*[-\u2013]?\s*(\d{1,2}\.\d)(?!\d)")

# The list at the back of the book naming every exercise at once. It is the one place these
# headings always survived the scan, so it used to win every search for one.
_INDEX_PAGE_LABELS = 3

# A page of the answers printed at the back opens with an exercise heading and then gives
# nothing but results: "Exercise 8.4  1. 4x + 5y = 40, 5 dozen  2. (i) Rs.12150". It looks
# like the start of an exercise and is the opposite of one, and because the scanner read
# these headings when it could not read the real ones, they used to be the only exercises
# the app could find.
_ANNOUNCES_EXERCISE = re.compile(r"(?i)^\s*(?:miscellaneous\s+)?exercise\s*[\d.]+")
# A real multiple-choice page carries four options per question; an answer page carries the
# letters alone if anything.
_ENOUGH_OPTIONS_FOR_A_REAL_PAGE = 8


# What it does: True when a page is part of the answers printed at the back of the book.
# Parameters: text (str) - the page.
# Returns: bool.
def is_answer_page(text: str) -> bool:
    body = " ".join((text or "").split())
    if not _ANNOUNCES_EXERCISE.match(body):
        return False
    # A real exercise page announces itself too, so what separates them is whether anything
    # on it asks. Questions ask, or offer options; answers do neither.
    if looks_like_exercise(text):
        return False
    return _count_mcq_options(text) < _ENOUGH_OPTIONS_FOR_A_REAL_PAGE


# What it does: Reads the exercise headings printed on one page.
# Parameters: text (str) - the page.
# Returns: Tuple[List[str], bool] - the labels in the order printed, and whether this page
#          is the back-of-book list rather than an exercise itself.
def exercise_labels_on(text: str):
    labels = []
    for label in EXERCISE_LABEL.findall(text or ""):
        if label not in labels:
            labels.append(label)
    return labels, len(labels) >= _INDEX_PAGE_LABELS


# What it does: Builds metadata for a chunk from one PDF page.
# Parameters: chapter, page_num, subject, source_file, content_type, total_pages.
# Returns: Dict.
def _page_metadata(
    chapter: int,
    page_num: int,
    subject: str,
    source_file: str,
    content_type: str,
    total_pages: int,
    grade: Optional[int] = None,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {
        "subject": subject.lower(),
        "chapter": chapter,
        "chapter_str": f"chapter_{chapter}",
        "unit": chapter,
        "content_type": content_type,
        "source_file": source_file,
        "page_number": page_num,
        "page_start": page_num,
        "page_end": page_num,
        "total_pages": total_pages,
    }
    if grade is not None:
        meta["grade"] = int(grade)
    return meta


# Headings that start a new kind of exercise on the same page. A unit's exercise pages stack
# MCQs, short questions and numericals one after another, and classifying the page as a whole
# threw away everything after the first heading.
_SECTION_MARKERS = (
    ("mcq", _MCQ_MARKERS),
    (
        "short_questions",
        _SHORT_QUESTION_MARKERS
        + (
            "short answer",
            "short response",
            "give short answer",
            "give brief answer",
            "answer the following question",
            "answer briefly",
        ),
    ),
    (
        "long_questions",
        (
            "long questions",
            "long question",
            "long answer questions",
            "long response questions",
            "descriptive questions",
            "detailed questions",
            "give detailed answer",
            "answer in detail",
        ),
    ),
    (
        "numericals",
        _NUMERICAL_MARKERS + ("solve the following", "solve the questions", "solve these"),
    ),
)


# What it does: Cuts one page into its exercise sections, each with its own content type.
# Parameters: text (str) - cleaned page text.
# Returns: List[Tuple[str, str]] - (content type, section text) in reading order.
def split_page_sections(text: str) -> List[Tuple[str, str]]:
    lowered = (text or "").lower()
    hits: List[Tuple[int, str]] = []
    for content_type, markers in _SECTION_MARKERS:
        for marker in markers:
            start = 0
            while True:
                index = lowered.find(marker, start)
                if index < 0:
                    break
                hits.append((index, content_type))
                start = index + len(marker)

    if not hits:
        return [(detect_content_type(text), text)]

    hits.sort()
    # Two headings of the same kind close together are one section, not two.
    merged: List[Tuple[int, str]] = []
    for position, content_type in hits:
        if merged and merged[-1][1] == content_type:
            continue
        if merged and position - merged[-1][0] < 60:
            continue
        merged.append((position, content_type))

    sections: List[Tuple[str, str]] = []
    if merged[0][0] > 200:
        sections.append(("theory", text[: merged[0][0]]))
    for index, (position, content_type) in enumerate(merged):
        end = merged[index + 1][0] if index + 1 < len(merged) else len(text)
        body = text[position:end]
        if len(body.strip()) >= 60:
            sections.append((content_type, body))
    return sections


# What it does: Indexes one page into theory chunks or per-question MCQ chunks (never merges pages).
# Parameters: text, chapter, page_num, subject, source_file, total_pages, splitter, all_documents.
# Returns: None.
def ingest_single_page(
    text: str,
    chapter: int,
    page_num: int,
    subject: str,
    source_file: str,
    total_pages: int,
    splitter: RecursiveCharacterTextSplitter,
    all_documents: List[Document],
    *,
    force_mcq: bool = False,
    grade: Optional[int] = None,
) -> None:
    text = clean_text(text)
    if len(text) < 20:
        return

    # A page may hold several kinds of exercise, so index each section on its own terms.
    sections = [("mcq", text)] if force_mcq else split_page_sections(text)
    if len(sections) > 1:
        for section_type, section_text in sections:
            _ingest_section(
                section_text, section_type, chapter, page_num, subject, source_file,
                total_pages, splitter, all_documents, grade,
            )
        return

    content_type = sections[0][0] if sections else detect_content_type(text)
    _ingest_section(
        text, content_type, chapter, page_num, subject, source_file,
        total_pages, splitter, all_documents, grade,
    )


# What it does: Indexes one section of a page using the splitter its kind needs.
# Parameters: text, content_type, chapter, page_num, subject, source_file, total_pages,
#   splitter, all_documents, grade.
# Returns: None.
def _ingest_section(
    text: str,
    content_type: str,
    chapter: int,
    page_num: int,
    subject: str,
    source_file: str,
    total_pages: int,
    splitter: RecursiveCharacterTextSplitter,
    all_documents: List[Document],
    grade: Optional[int] = None,
) -> None:
    text = clean_text(text)
    if len(text) < 40:
        return

    if content_type == "numericals":
        for num_chunk in split_numericals_individually(text):
            if len(num_chunk.strip()) < 25:
                continue
            meta = _page_metadata(
                chapter, page_num, subject, source_file, "numericals", total_pages, grade
            )
            all_documents.append(Document(page_content=num_chunk, metadata=meta))
        return

    if content_type == "short_questions":
        for sq_chunk in split_short_questions_individually(text):
            if len(sq_chunk.strip()) < 25:
                continue
            meta = _page_metadata(
                chapter, page_num, subject, source_file, "short_questions", total_pages, grade
            )
            all_documents.append(Document(page_content=sq_chunk, metadata=meta))
        return

    if content_type == "mcq":
        for mcq_chunk in split_mcqs_individually(text):
            if not is_valid_mcq_chunk(mcq_chunk):
                continue
            meta = _page_metadata(chapter, page_num, subject, source_file, "mcq", total_pages, grade)
            meta["mcq_block_page"] = page_num
            all_documents.append(Document(page_content=mcq_chunk, metadata=meta))
        return

    for chunk_text in splitter.split_text(text):
        chunk_text = clean_text(chunk_text)
        if len(chunk_text) < 40:
            continue
        all_documents.append(
            Document(
                page_content=chunk_text,
                metadata=_page_metadata(
                    chapter,
                    page_num,
                    subject,
                    source_file,
                    detect_content_type(chunk_text),
                    total_pages,
                    grade,
                ),
            )
        )


# What it does: Ingests one PDF into unit-tagged chunks using cached OCR text.
# Parameters: pdf_path (Path), subject (str), max_pages (Optional[int]), verbose (bool).
# Returns: Tuple[List[Document], Dict[str, Any]] - chunks and ingestion statistics.
def ingest_pdf_chapter_aware(
    pdf_path: Path,
    subject: str,
    *,
    grade: Optional[int] = None,
    max_pages: Optional[int] = None,
    verbose: bool = False,
) -> Tuple[List[Document], Dict[str, Any]]:
    pages = get_page_texts(pdf_path, max_pages=max_pages, verbose=True)
    stats: Dict[str, Any] = {
        "pages_with_text": len(pages),
        "skipped": 0,
        "mcq_chunks": 0,
        "mcq_pages": 0,
        "units_detected": 0,
        "unit_ranges": [],
    }
    if not pages:
        return [], stats

    page_units = build_page_unit_map(pages)
    unit_titles = build_unit_titles(
        pages, page_units, load_cache_field(pdf_path, "contents_titles")
    )
    ranges = summarize_units(page_units)
    detected_units = sorted({unit for unit in page_units.values() if unit > 0})
    stats["units_detected"] = len(detected_units)
    stats["unit_ranges"] = ranges

    if verbose or True:
        readable = ", ".join(
            f"U{unit}:p{first}-{last}" for unit, first, last in ranges if unit > 0
        )
        print(
            f"[ingest] {pdf_path.name}: grade={grade or '?'} | units detected = {detected_units or 'none'}\n"
            f"[ingest] page ranges: {readable or 'none'}",
            flush=True,
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=700,
        chunk_overlap=120,
        separators=["\n\n", "\n", ". ", " "],
    )

    all_documents: List[Document] = []
    total_pages = max(page_units) if page_units else len(pages)
    source_file = pdf_path.name
    previous_was_mcq = False
    # An exercise runs over several pages and only the first carries the heading, so the
    # label in force is carried forward until another heading replaces it.
    exercise_in_force: Optional[str] = None
    unit_of_exercise: Optional[int] = None
    in_the_answers = False

    for page_number, raw_text in pages:
        text = clean_text(raw_text)
        if len(text) < 20:
            stats["skipped"] += 1
            continue

        unit = page_units.get(page_number, 0)

        labels, many_labels = exercise_labels_on(text)
        # Once the answers begin they run to the end of the book, and their middle pages
        # carry no heading of their own to recognise them by.
        if is_answer_page(text):
            in_the_answers = True
        elif labels and looks_like_exercise(text):
            in_the_answers = False
        is_index_page = many_labels or in_the_answers
        if is_index_page:
            # The answers at the back name every exercise on one page. It is not any of them.
            exercise_in_force = None
            unit_of_exercise = None
        elif labels:
            exercise_in_force = labels[-1]
            try:
                unit_of_exercise = int(exercise_in_force.split(".")[0])
            except ValueError:
                unit_of_exercise = None
        elif unit_of_exercise is not None and unit not in (0, unit_of_exercise):
            # A new unit began without a heading; the old exercise does not reach into it.
            exercise_in_force = None
            unit_of_exercise = None

        # "EXERCISE 8.1" says which unit this is more reliably than any heuristic reading of
        # the page. Where the two disagree the printed heading wins.
        if unit_of_exercise is not None:
            unit = unit_of_exercise

        before = len(all_documents)

        # An MCQ block often runs onto the next page without repeating its heading.
        force_mcq = False
        if previous_was_mcq and detect_content_type(text) != "mcq":
            if len(_MCQ_OPTION_LINE.findall(text)) >= 2 or "multiple choice" in text.lower():
                force_mcq = True

        ingest_single_page(
            text,
            unit,
            page_number,
            subject,
            source_file,
            total_pages,
            splitter,
            all_documents,
            force_mcq=force_mcq,
            grade=grade,
        )

        added = all_documents[before:]
        # Every chunk of a unit carries that unit's title, not the page's own header, so the
        # app can list "4. Turning Effect of Forces" the way the book's contents page does.
        title = unit_titles.get(unit)
        for doc in added:
            if title:
                doc.metadata["unit_title"] = title
            if exercise_in_force:
                doc.metadata["exercise"] = exercise_in_force
            if is_index_page:
                doc.metadata["answer_key"] = True
            doc.metadata["chunk_index"] = len(all_documents) - len(added) + added.index(doc)

        page_is_mcq = any(d.metadata.get("content_type") == "mcq" for d in added)
        if page_is_mcq:
            stats["mcq_pages"] += 1
            stats["mcq_chunks"] += sum(1 for d in added if d.metadata.get("content_type") == "mcq")
        previous_was_mcq = page_is_mcq

        if verbose:
            print(
                f"Page {page_number}/{total_pages}: Unit {unit} | "
                f"{detect_content_type(text)} | +{len(added)} chunks",
                flush=True,
            )

    return all_documents, stats
