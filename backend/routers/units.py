"""
Unit listing endpoint: the contents page of the student's own book.

Students navigate by unit ("Unit 4 MCQs"), not by topic, so the app needs the same list
their textbook prints, with the page range and whether that unit has objective questions.
"""

import re
from typing import Any, Dict, List, Literal, Optional

import chromadb
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.ingestion.embedder import get_chroma_db_path, get_collection_name

router = APIRouter()


class UnitItem(BaseModel):
    unit: int
    title: Optional[str] = None
    page_start: Optional[int] = None
    page_end: Optional[int] = None
    mcq_count: int = 0
    passages: int = 0


class UnitsResponse(BaseModel):
    subject: str
    grade: int
    source_file: Optional[str] = None
    units: List[UnitItem]


# What it does: Reads every chunk's metadata for one subject and class.
# Parameters: subject (str), grade (Optional[int]).
# Returns: List[Dict[str, Any]] - metadata records.
def _load_metadata(subject: str, grade: Optional[int]) -> List[Dict[str, Any]]:
    clauses: List[Dict[str, Any]] = [{"subject": subject.lower()}]
    if grade is not None:
        clauses.append({"grade": int(grade)})
    where = clauses[0] if len(clauses) == 1 else {"$and": clauses}
    try:
        client = chromadb.PersistentClient(path=str(get_chroma_db_path()))
        coll = client.get_collection(name=get_collection_name())
        result = coll.get(where=where, include=["metadatas"])
    except Exception as exc:
        raise RuntimeError(f"Failed to read units from the index: {exc}") from exc
    return [m or {} for m in (result.get("metadatas") or [])]


# What it does: Builds the unit list for one subject and class, in book order.
# Parameters: subject (str), grade (Optional[int]).
# Returns: UnitsResponse - units with titles, page ranges, and question counts.

# A contents page scanned at an angle splits words: "Separation Tec Hniques" is one
# word broken in two. A join is only accepted when it makes a word the system knows,
# so a real two-word title is never glued together.


# What it does: Repairs a unit title whose words the scan broke apart.
# Parameters: title (str) - the title as stored.
# Returns: str - the title with split words rejoined where the join is a real word.
# The publisher's name is printed in the footer of every page, and a unit heading read off
# the top of one often carries it along.
_FOOTER = re.compile(
    r"(?i)\s*(?:national\s+book\s+foundation|federal\s+board|unit[-\s]*\d+).*$"
)


# What it does: Says whether a scanned heading is worth showing as a unit title.
# Parameters: title (str) - the heading as read off the page.
# Returns: bool - False for scanner debris such as "Abcdef".
#
# A wrong title is worse than none: the sidebar falls back to "Unit 5", which tells her
# nothing but does not tell her anything false either.
def plausible_title(title: str) -> bool:
    from backend.ingestion.paper_parser import known_words

    tokens = [t for t in re.findall(r"[A-Za-z]+", title or "") if len(t) > 1]
    if not tokens:
        return False
    words = known_words()
    if not words:
        return len(tokens) >= 2
    real = sum(1 for token in tokens if token.lower() in words)
    # One word has to be a real one; several have to be mostly real.
    return real >= 1 if len(tokens) == 1 else real >= max(1, len(tokens) // 2)


def tidy_title(title: str) -> str:
    from backend.ingestion.paper_parser import known_words

    words = known_words()
    tokens = (title or "").split()
    if not words or len(tokens) < 2:
        return title

    out: list = []
    index = 0
    while index < len(tokens):
        current = tokens[index]
        following = tokens[index + 1] if index + 1 < len(tokens) else None
        if following and current.isalpha() and following.isalpha():
            joined = current + following
            both_real = current.lower() in words and following.lower() in words
            # Two real words standing together are a title, not a break.
            if not both_real and joined.lower() in words:
                out.append(joined.capitalize() if current[:1].isupper() else joined)
                index += 2
                continue
        out.append(current)
        index += 1
    return " ".join(out)


@router.get("", response_model=UnitsResponse)
def get_units(
    subject: Literal["physics", "chemistry", "biology", "mathematics"],
    grade: int = Query(..., ge=9, le=10, description="9 for SSC-I, 10 for SSC-II"),
) -> UnitsResponse:
    """The class is required: both classes number their units from 1, so merging the two
    books would produce a contents list that matches neither."""
    try:
        metadatas = _load_metadata(subject, grade)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    buckets: Dict[int, Dict[str, Any]] = {}
    source_file: Optional[str] = None
    for meta in metadatas:
        unit = meta.get("chapter")
        if unit is None or int(unit) <= 0:
            continue
        unit = int(unit)
        source_file = source_file or meta.get("source_file")
        entry = buckets.setdefault(
            unit,
            {"title": None, "pages": [], "mcq": 0, "passages": 0},
        )
        entry["passages"] += 1
        if meta.get("unit_title") and not entry["title"]:
            cleaned = _FOOTER.sub("", tidy_title(str(meta["unit_title"]))).strip(" -\u2013")
            if plausible_title(cleaned):
                entry["title"] = cleaned
        page = meta.get("page_number") or meta.get("page_start")
        if page:
            entry["pages"].append(int(page))
        if meta.get("content_type") == "mcq":
            entry["mcq"] += 1

    units = [
        UnitItem(
            unit=unit,
            title=entry["title"],
            page_start=min(entry["pages"]) if entry["pages"] else None,
            page_end=max(entry["pages"]) if entry["pages"] else None,
            mcq_count=entry["mcq"],
            passages=entry["passages"],
        )
        for unit, entry in sorted(buckets.items())
    ]

    return UnitsResponse(
        subject=subject,
        grade=grade,
        source_file=source_file,
        units=units,
    )
