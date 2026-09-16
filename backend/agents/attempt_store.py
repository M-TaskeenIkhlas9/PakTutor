"""
Papers a student has sat, kept so progress is visible over time.

Every attempt records the book, the chapter, the marks scored and which chapters
cost marks. That is what turns a one-off test into a record a student can look
back on, and what the progress view reads from. Attempts live in the same
backend/data/paktutor.db as chat history and topic tracking.
"""

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "paktutor.db"
_INIT_LOCK = threading.Lock()
_INITIALIZED = False


# What it does: Opens the shared database, creating the attempts table on first use.
# Parameters: None.
# Returns: sqlite3.Connection.
def _connect() -> sqlite3.Connection:
    global _INITIALIZED
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(_DB_PATH, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if not _INITIALIZED:
        with _INIT_LOCK:
            if not _INITIALIZED:
                conn.executescript(
                    """
                    PRAGMA journal_mode=WAL;
                    CREATE TABLE IF NOT EXISTS paper_attempts (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        subject TEXT NOT NULL,
                        grade INTEGER NOT NULL,
                        unit INTEGER,
                        scope TEXT NOT NULL,
                        seed INTEGER,
                        scored INTEGER NOT NULL,
                        correct INTEGER NOT NULL,
                        percentage REAL NOT NULL,
                        unmarked INTEGER NOT NULL DEFAULT 0,
                        written_marks INTEGER NOT NULL DEFAULT 0,
                        weak_chapters TEXT,
                        results TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE INDEX IF NOT EXISTS idx_attempt_session
                        ON paper_attempts(session_id, created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_attempt_book
                        ON paper_attempts(session_id, subject, grade, created_at DESC);
                    """
                )
                conn.commit()
                _INITIALIZED = True
    return conn


# What it does: Records one marked paper against a student's session.
# Parameters: session_id (str); subject (str); grade (int); unit (int|None);
#   marked (Dict) - the marking result; seed (int|None); written_marks (int).
# Returns: int - the new attempt's id.
# What it does: The score for the whole paper, objective and written together.
# Parameters: marked (Dict[str, Any]) - the marking as returned to the student.
# Returns: float - a percentage, 0 when nothing could be marked.
def _whole_paper_percentage(marked: Dict[str, Any]) -> float:
    out_of = int(marked.get("scored", 0)) + float(marked.get("written_out_of", 0) or 0)
    if not out_of:
        return 0.0
    got = float(marked.get("correct", 0)) + float(marked.get("written_awarded", 0) or 0)
    return round(100 * got / out_of, 1)


def save_attempt(
    session_id: str,
    subject: str,
    grade: int,
    unit: Optional[int],
    marked: Dict[str, Any],
    seed: Optional[int] = None,
    written_marks: int = 0,
) -> int:
    conn = _connect()
    try:
        cursor = conn.execute(
            """
            INSERT INTO paper_attempts
                (session_id, subject, grade, unit, scope, seed, scored, correct,
                 percentage, unmarked, written_marks, weak_chapters, results)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                subject,
                int(grade),
                unit,
                "chapter" if unit is not None else "full paper",
                seed,
                # Sections B and C carry about 48 of a paper's 60 marks. Filing only the
                # objective score records a fifth of the paper as the whole of it, and the
                # progress view then shows a trend that is not her trend.
                int(marked.get("scored", 0)) + int(marked.get("written_out_of", 0) or 0),
                round(
                    float(marked.get("correct", 0))
                    + float(marked.get("written_awarded", 0) or 0)
                ),
                _whole_paper_percentage(marked),
                len(marked.get("unmarked", []) or []),
                int(written_marks),
                json.dumps(
                    sorted(
                        set(marked.get("weak_chapters", []) or [])
                        | set(marked.get("weak_written_chapters", []) or [])
                    )
                ),
                # Only what the progress view needs, not the questions themselves.
                json.dumps(
                    [
                        {
                            "id": item.get("id"),
                            "correct": item.get("correct"),
                            "unit": item.get("unit"),
                            "unit_title": item.get("unit_title"),
                            "slo_code": item.get("slo_code"),
                        }
                        for item in (marked.get("results") or [])
                        if item.get("marked")
                    ]
                ),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


# What it does: Lists the papers a student has sat, newest first.
# Parameters: session_id (str); subject, grade - narrow to one book; limit (int).
# Returns: List[Dict] - one summary per attempt.
def list_attempts(
    session_id: str,
    subject: Optional[str] = None,
    grade: Optional[int] = None,
    limit: int = 30,
) -> List[Dict[str, Any]]:
    conn = _connect()
    try:
        clauses = ["session_id = ?"]
        values: List[Any] = [session_id]
        if subject:
            clauses.append("subject = ?")
            values.append(subject)
        if grade:
            clauses.append("grade = ?")
            values.append(int(grade))
        values.append(max(1, min(limit, 100)))

        rows = conn.execute(
            f"""
            SELECT id, subject, grade, unit, scope, scored, correct, percentage,
                   unmarked, written_marks, weak_chapters, created_at
            FROM paper_attempts
            WHERE {' AND '.join(clauses)}
            ORDER BY datetime(created_at) DESC, id DESC
            LIMIT ?
            """,
            values,
        ).fetchall()
        return [
            {
                **{key: row[key] for key in row.keys() if key != "weak_chapters"},
                "weak_chapters": json.loads(row["weak_chapters"] or "[]"),
            }
            for row in rows
        ]
    finally:
        conn.close()


# What it does: Summarises how a student is doing, chapter by chapter.
# Parameters: session_id (str); subject (str); grade (int).
# Returns: Dict - overall figures and a per-chapter record built from every attempt.
def progress(session_id: str, subject: str, grade: int) -> Dict[str, Any]:
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT scored, correct, percentage, results, created_at
            FROM paper_attempts
            WHERE session_id = ? AND subject = ? AND grade = ?
            ORDER BY datetime(created_at), id
            """,
            (session_id, subject, int(grade)),
        ).fetchall()
    finally:
        conn.close()

    chapters: Dict[int, Dict[str, Any]] = {}
    scored = correct = 0
    trend: List[Dict[str, Any]] = []

    for row in rows:
        scored += int(row["scored"])
        correct += int(row["correct"])
        trend.append({"percentage": float(row["percentage"]), "at": row["created_at"]})
        for item in json.loads(row["results"] or "[]"):
            unit = item.get("unit")
            if not isinstance(unit, int):
                continue
            record = chapters.setdefault(
                unit, {"unit": unit, "title": item.get("unit_title"), "asked": 0, "right": 0}
            )
            record["asked"] += 1
            record["right"] += 1 if item.get("correct") else 0

    for record in chapters.values():
        record["percentage"] = round(100 * record["right"] / record["asked"], 1)

    return {
        "subject": subject,
        "grade": grade,
        "attempts": len(rows),
        "scored": scored,
        "correct": correct,
        "percentage": round(100 * correct / scored, 1) if scored else 0.0,
        "trend": trend,
        # Weakest first: that is the order a student should revise in.
        "chapters": sorted(chapters.values(), key=lambda item: item["percentage"]),
    }


# What it does: Removes one saved attempt belonging to a session.
# Parameters: attempt_id (int); session_id (str) - the owner.
# Returns: bool - True when a row was removed.
def delete_attempt(attempt_id: int, session_id: str) -> bool:
    conn = _connect()
    try:
        cursor = conn.execute(
            "DELETE FROM paper_attempts WHERE id = ? AND session_id = ?",
            (int(attempt_id), session_id),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()
