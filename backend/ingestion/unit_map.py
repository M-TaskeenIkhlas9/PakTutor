"""
Derive a reliable page -> unit map for a scanned textbook.

Punjab board books rarely print "UNIT 4" on the page. What they do print, on almost every
content page, is the section number ("4.2 NEWTON'S LAWS OF MOTION", "Table 4.1"), whose
leading digit is the unit, and a Student Learning Outcomes block on the first page of each
unit. This module combines those two signals:

  1. Unit openings come from the SLO pages (or explicit UNIT headings when a book has them).
  2. The unit number for each segment is the majority leading section number inside it.
  3. Numbering is forced to increase monotonically, so a stray "9.8 m/s" cannot relabel a unit.

The detector this replaced searched for loose patterns like "ch 3" anywhere on a page and
made the last match sticky, which labelled a 221-page book as units 1 and 4 only.
"""

import re
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Sequence, Tuple

# "4.2 NEWTON'S LAWS" at the start of a line: the strongest per-page unit signal.
_SECTION_HEADING_RE = re.compile(r"(?m)^\s*(\d{1,2})\.(\d{1,2})(?:\.\d{1,2})?\s+[A-Z][A-Za-z]")
# "Fig. 4.3", "Table 4.1", "Example 4.2": cross-references that also carry the unit number.
_LABEL_REF_RE = re.compile(
    r"(?:Fig(?:ure)?\.?|Table|Example|Activity)\s*(\d{1,2})\.(\d{1,2})", re.IGNORECASE
)
# Books that do print unit headings ("UNIT 4", "CHAPTER 2") get the strongest weight.
_UNIT_HEADING_RE = re.compile(r"\b(?:UNIT|Unit|CHAPTER|Chapter)\s*[-–—:.]?\s*(\d{1,2})\b")
# First page of a unit in the National Curriculum books.
_OPENER_RE = re.compile(r"student\s+learning\s+outcomes|\bSLO\s*:", re.IGNORECASE)

# Books print their unit titles inline: "Unit 5: Chemical Bonding", "UNIT 12 SOUND".
_UNIT_TITLE_RE = re.compile(
    r"\b(?:UNIT|Unit|CHAPTER|Chapter)\s*[-–—:.]?\s*(\d{1,2})\s*[:\-–—]?\s+"
    r"([A-Za-z][A-Za-z ,'&/-]{3,45})"
)

_ALL_CAPS_TITLE_RE = re.compile(
    r"\b[A-Z][A-Z’'\-]{2,}(?:\s+(?:[A-Z][A-Z’'\-]{1,}|OF|AND|THE|IN|II|I|III|IV))*\b"
)

MAX_UNITS = 30
_HEADING_WINDOW_CHARS = 600

_WEIGHT_SECTION = 3.0
_WEIGHT_LABEL = 2.0
_WEIGHT_UNIT_HEADING = 6.0


# What it does: Scores which unit a single page belongs to, from all available signals.
# Parameters: text (str) - OCR text of one page.
# Returns: Dict[int, float] - unit number to evidence weight.
def unit_evidence(text: str) -> Dict[int, float]:
    evidence: Dict[int, float] = defaultdict(float)
    if not text:
        return {}

    for match in _SECTION_HEADING_RE.finditer(text):
        unit = int(match.group(1))
        if 1 <= unit <= MAX_UNITS:
            evidence[unit] += _WEIGHT_SECTION

    for match in _LABEL_REF_RE.finditer(text):
        unit = int(match.group(1))
        if 1 <= unit <= MAX_UNITS:
            evidence[unit] += _WEIGHT_LABEL

    for match in _UNIT_HEADING_RE.finditer(text):
        unit = int(match.group(1))
        if 1 <= unit <= MAX_UNITS:
            weight = _WEIGHT_UNIT_HEADING
            if match.start() < _HEADING_WINDOW_CHARS:
                weight += 2.0
            evidence[unit] += weight

    return dict(evidence)


# What it does: True when a page looks like the first page of a unit.
# Parameters: text (str).
# Returns: bool.
def is_unit_opener(text: str) -> bool:
    return bool(_OPENER_RE.search(text or ""))


# What it does: Extracts the dominant ALL-CAPS heading from a page (the unit title).
# Parameters: text (str).
# Returns: Optional[str] - normalized title, or None.
def page_header_title(text: str) -> Optional[str]:
    if not text:
        return None
    candidates: List[str] = []
    for line in (text[:_HEADING_WINDOW_CHARS] or "").splitlines():
        stripped = line.strip()
        if len(stripped) < 6:
            continue
        for match in _ALL_CAPS_TITLE_RE.finditer(stripped):
            phrase = match.group(0).strip()
            if len(phrase) >= 6 and not phrase.replace(" ", "").isdigit():
                candidates.append(phrase)
    if not candidates:
        return None
    return normalize_title(max(candidates, key=len))


# What it does: Normalizes a title for fuzzy comparison.
# Parameters: title (str).
# Returns: str - lowercase token string.
def normalize_title(title: str) -> str:
    tokens = re.findall(r"[A-Za-z]+", (title or "").lower())
    drop = {"unit", "chapter", "the", "of", "and", "in", "i", "ii", "iii", "iv"}
    return " ".join(t for t in tokens if t not in drop and len(t) > 2)


# What it does: Measures token overlap between two normalized titles.
# Parameters: left (str), right (str).
# Returns: float - Jaccard similarity in 0..1.
def title_similarity(left: str, right: str) -> float:
    a = set((left or "").split())
    b = set((right or "").split())
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# What it does: Finds the pages where a new unit begins.
# Parameters: pages (Sequence[Tuple[int, str]]) - (page_number, text) in page order.
# Returns: List[int] - opening page numbers, ascending.
def detect_unit_openers(pages: Sequence[Tuple[int, str]]) -> List[int]:
    openers = [page for page, text in pages if is_unit_opener(text)]
    # Consecutive pages both matching (a two-page opening spread) count once.
    collapsed: List[int] = []
    for page in openers:
        if collapsed and page - collapsed[-1] <= 2:
            continue
        collapsed.append(page)
    return collapsed


# What it does: Chooses one unit number for a range of pages by weighted majority.
# Parameters: pages (Sequence[Tuple[int, str]]), first (int), last (int), minimum (int).
# Returns: Optional[int] - unit number, or None when the segment has no evidence.
def _segment_unit(
    pages: Sequence[Tuple[int, str]],
    first: int,
    last: int,
    minimum: int,
) -> Optional[int]:
    totals: Counter = Counter()
    for page, text in pages:
        if page < first or page > last:
            continue
        for unit, weight in unit_evidence(text).items():
            if unit >= minimum:
                totals[unit] += weight
    if not totals:
        return None
    best = max(totals.items(), key=lambda item: (item[1], -item[0]))
    return best[0]


# What it does: Segments the book at its unit-opening pages and numbers each segment.
# Parameters: pages (Sequence[Tuple[int, str]]), openers (List[int]).
# Returns: Dict[int, int] - page number to unit.
def _opener_map(pages: Sequence[Tuple[int, str]], openers: List[int]) -> Dict[int, int]:
    page_numbers = [page for page, _ in pages]
    last_page = page_numbers[-1]

    segments: List[Tuple[int, int]] = []
    for index, start in enumerate(openers):
        end = openers[index + 1] - 1 if index + 1 < len(openers) else last_page
        segments.append((start, end))

    page_units: Dict[int, int] = {page: 0 for page in page_numbers}
    previous_unit = 0
    for position, (start, end) in enumerate(segments, start=1):
        detected = _segment_unit(pages, start, end, minimum=previous_unit + 1)
        unit = detected if detected is not None else max(position, previous_unit + 1)
        unit = max(unit, previous_unit + 1)
        for page in page_numbers:
            if start <= page <= end:
                page_units[page] = unit
        previous_unit = unit
    return page_units


# What it does: Measures how often a map agrees with each page's own strongest evidence.
# Parameters: pages (Sequence[Tuple[int, str]]), page_units (Dict[int, int]).
# Returns: Tuple[float, float] - (agreement rate, share of pages inside a unit).
def _score_map(pages: Sequence[Tuple[int, str]], page_units: Dict[int, int]) -> Tuple[float, float]:
    judged = agreed = 0
    for page, text in pages:
        evidence = unit_evidence(text)
        if not evidence:
            continue
        best = max(evidence.items(), key=lambda item: (item[1], -item[0]))[0]
        judged += 1
        if page_units.get(page) == best:
            agreed += 1
    agreement = (agreed / judged) if judged else 0.0
    covered = sum(1 for u in page_units.values() if u > 0)
    coverage = covered / len(page_units) if page_units else 0.0
    return agreement, coverage


# What it does: Assigns a unit number to every page of the book.
# Parameters: pages (Sequence[Tuple[int, str]]) - (page_number, text) in page order.
# Returns: Dict[int, int] - page number to unit (0 = front matter before the first unit).
def build_page_unit_map(pages: Sequence[Tuple[int, str]]) -> Dict[int, int]:
    """Two strategies, and the book decides which one is right.

    Some books open every unit with a Student Learning Outcomes page, which segments them
    cleanly. Others print that block rarely or not at all, and a single stray opener would
    otherwise swallow the whole book into one unit. So both maps are built and scored
    against each page's own section numbering, and the better agreement wins.
    """
    if not pages:
        return {}

    ordered_pages = sorted(pages, key=lambda item: item[0])
    openers = detect_unit_openers(ordered_pages)

    candidates: List[Tuple[str, Dict[int, int]]] = []
    if len(openers) >= 2:
        candidates.append(("openers", _opener_map(ordered_pages, openers)))
    exercises = _exercise_map(ordered_pages)
    if len({unit for unit in exercises.values() if unit > 0}) >= 3:
        candidates.append(("exercises", exercises))
    candidates.append(("sections", _fallback_monotonic_map(ordered_pages)))

    best_name, best_map, best_score = "", {}, (-1.0, -1.0)
    for name, candidate in candidates:
        score = _score_map(ordered_pages, candidate)
        if score > best_score:
            best_name, best_map, best_score = name, candidate, score

    print(
        f"[unit map] strategy={best_name} agreement={best_score[0]:.0%} coverage={best_score[1]:.0%}",
        flush=True,
    )
    return best_map


# "EXERCISE 8.1" printed above a set of questions. The most reliable unit marker a maths
# book has: it states the unit outright and cannot be confused with a section number or a
# figure reference. These headings are set as graphics and the scanner loses most of them,
# so this strategy only wins once the pages have been re-read by a vision model - which is
# exactly when it should win.
_EXERCISE_HEADING_RE = re.compile(r"(?i)\bexercise\s*[-\u2013]?\s*(\d{1,2})\.\d{1,2}\b")
# The list of every exercise at the back of the book. It names them all on one page and so
# says nothing about where any of them is.
_INDEX_PAGE_LABELS = 3


# What it does: Assigns units from the exercise headings printed through the book.
# Parameters: pages (Sequence[Tuple[int, str]]).
# Returns: Dict[int, int] - page number to unit, 0 before the first heading.
def _exercise_map(pages: Sequence[Tuple[int, str]]) -> Dict[int, int]:
    page_units: Dict[int, int] = {}
    current = 0
    for page, text in pages:
        found = _EXERCISE_HEADING_RE.findall(text or "")
        distinct = {int(u) for u in found if 1 <= int(u) <= MAX_UNITS}
        if len(distinct) >= _INDEX_PAGE_LABELS:
            # The back-of-book list: keep whatever unit was in force rather than jumping.
            page_units[page] = current
            continue
        if distinct:
            found_unit = max(distinct) if len(distinct) > 1 else next(iter(distinct))
            # An exercise number never goes backwards inside a book.
            if found_unit >= current:
                current = found_unit
        page_units[page] = current
    return page_units


# What it does: Assigns units by monotonic majority when a book has no opener pages.
# Parameters: pages (Sequence[Tuple[int, str]]).
# Returns: Dict[int, int] - page number to unit.
def _fallback_monotonic_map(pages: Sequence[Tuple[int, str]]) -> Dict[int, int]:
    page_units: Dict[int, int] = {}
    current = 0
    for page, text in pages:
        evidence = unit_evidence(text)
        if evidence:
            best = max(evidence.items(), key=lambda item: (item[1], -item[0]))[0]
            # Units never go backwards, and never jump by more than one at a time.
            if best > current:
                current = current + 1 if best > current + 1 else best
        page_units[page] = current
    return page_units


# Running headers that name a page's role rather than the unit it belongs to.
_TITLE_BLOCKLIST = {
    "exercise", "exercises", "page", "pages", "review questions", "review question",
    "introduction", "unit", "chapter", "contents", "content", "answer", "answers",
    "answer key", "activity", "example", "examples", "table", "figure", "note", "notes",
    "summary", "glossary", "index", "self assessment", "assessment", "key points",
    "learning outcomes", "student learning outcomes", "quick quiz", "test yourself",
    "multiple choice questions", "short questions", "long questions", "science",
    "miscellaneous exercise", "miscellaneous exercises", "national book foundation",
    "review exercise", "practice questions", "solved examples", "worked example",
}


# What it does: True when a title is OCR noise rather than words.
# Parameters: title (str).
# Returns: bool.
def _looks_like_gibberish(title: str) -> bool:
    text = (title or "").lower()
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return True
    vowels = sum(1 for c in letters if c in "aeiou")
    if vowels / len(letters) < 0.25:
        return True
    if re.search(r"(.)\1{2,}", text):
        return True
    words = [w for w in text.split() if len(w) > 2]
    if not words:
        return True
    # A real title has at least one substantial word; "Son Ars" is scanner noise.
    if max((len(w) for w in text.split()), default=0) < 4:
        return True
    # Real titles have words that mix vowels and consonants throughout.
    return all(len(set(w)) <= 2 for w in words)


# What it does: True when a candidate names a page type instead of a unit.
# Parameters: title (str).
# Returns: bool.
def _is_junk_title(title: str) -> bool:
    key = " ".join((title or "").lower().split())
    if len(key) < 5:
        return True
    if _looks_like_gibberish(key):
        return True
    if key in _TITLE_BLOCKLIST:
        return True
    return any(key.startswith(bad) and len(key) <= len(bad) + 3 for bad in _TITLE_BLOCKLIST)


# What it does: Cleans a raw title fragment into something printable in the app.
# Parameters: raw (str).
# Returns: str - trimmed title in title case, or "" when it is not usable.
def _clean_title(raw: str) -> str:
    text = " ".join((raw or "").split())
    text = re.sub(r"(?i)\b(student learning outcomes?|slos?|introduction|the students? will).*$", "", text)
    text = re.sub(r"[^A-Za-z ,'&/-]", " ", text)
    text = " ".join(text.split())
    words = [w for w in text.split(" ") if len(w) > 1 or w.lower() in ("a", "i")]
    text = " ".join(words[:6]).strip(" ,-&/")
    if len(text) < 4:
        return ""
    titled = text.title()
    # Title case turns "DYNAMICS II" into "Dynamics Ii"; roman numerals stay upper case.
    return re.sub(
        r"\b(I{1,3}|IV|VI{0,3}|IX|XI{0,2})\b",
        lambda m: m.group(1).upper(),
        titled,
        flags=re.IGNORECASE,
    )


# What it does: Names each unit, preferring the "Unit N: Title" line the book prints itself.
# Parameters: pages (Sequence[Tuple[int, str]]), page_units (Dict[int, int]).
# Returns: Dict[int, str] - unit number to display title.
def build_unit_titles(
    pages: Sequence[Tuple[int, str]],
    page_units: Dict[int, int],
    printed_titles: Optional[Dict[int, str]] = None,
) -> Dict[int, str]:
    # The book's own contents page beats anything inferred from running headers.
    printed = {int(k): str(v) for k, v in (printed_titles or {}).items() if v}

    explicit: Dict[int, Counter] = defaultdict(Counter)
    for _, text in pages:
        for match in _UNIT_TITLE_RE.finditer(text or ""):
            unit = int(match.group(1))
            title = _clean_title(match.group(2))
            if title:
                explicit[unit][title] += 1

    first_pages: Dict[int, int] = {}
    for page in sorted(page_units):
        unit = page_units[page]
        if unit > 0 and unit not in first_pages:
            first_pages[unit] = page

    by_page = dict(pages)
    titles: Dict[int, str] = {}
    for unit, start_page in first_pages.items():
        printed_list = [(t, n) for t, n in explicit.get(unit, Counter()).most_common() if not _is_junk_title(t)]
        if printed_list:
            titles[unit] = printed_list[0][0]
            continue
        # No printed "Unit N: ..." line, so use the header that repeats most across the unit.
        # Reading every page beats reading the first three: exercise pages say "Exercise",
        # while the unit's own name is the header that recurs.
        headers: Counter = Counter()
        for page, unit_of_page in page_units.items():
            if unit_of_page != unit:
                continue
            header = _clean_title(page_header_title(by_page.get(page, "")) or "")
            if header and not _is_junk_title(header):
                headers[header] += 1
        if headers:
            titles[unit] = headers.most_common(1)[0][0]
    return {u: t for u, t in titles.items() if t and not _is_junk_title(t)}


# What it does: Summarizes the derived map as contiguous page ranges for logging.
# Parameters: page_units (Dict[int, int]).
# Returns: List[Tuple[int, int, int]] - (unit, first_page, last_page).
def summarize_units(page_units: Dict[int, int]) -> List[Tuple[int, int, int]]:
    if not page_units:
        return []
    ranges: List[Tuple[int, int, int]] = []
    for page in sorted(page_units):
        unit = page_units[page]
        if ranges and ranges[-1][0] == unit and page == ranges[-1][2] + 1:
            unit_no, first, _ = ranges[-1]
            ranges[-1] = (unit_no, first, page)
        else:
            ranges.append((unit, page, page))
    return ranges
