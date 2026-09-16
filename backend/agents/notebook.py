"""
A student's own notebook: what she wrote down, and what she got wrong.

Two things live here and they are deliberately the same thing.

The first is an ordinary note, written by her about whatever she wants. The second is a
mistake: a question she got wrong, what she did instead, and the working that was correct.
The app fills those three in, because it already knows them from marking her paper — but it
never writes the fourth, which is the one sentence she tells her future self. Material a
student produces herself is remembered better than material she is handed, even when the
handed material is reviewed several times, so that sentence is the part that has to be hers
and the part the notebook is really for.

What neither is, is storage. Notes nobody is ever tested on are forgotten inside a week;
retrieval is what builds memory, not writing. So every note carries when it was last
looked at and how often, and the notebook can say which ones are due.

They live in the same backend/data/paktutor.db as chat history, topics and paper attempts.
"""

import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "paktutor.db"
_INIT_LOCK = threading.Lock()
_INITIALIZED = False

KINDS = ("mistake", "note")

# How long before a note is worth seeing again, by how many times it has been reviewed.
# Widening gaps: a thing recalled correctly three times does not need asking again next week.
_REVIEW_GAPS_DAYS = (1, 3, 7, 21, 45, 90)


# What it does: Opens the shared database, creating the notes table on first use.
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
                    CREATE TABLE IF NOT EXISTS notes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        kind TEXT NOT NULL DEFAULT 'note',
                        subject TEXT,
                        grade INTEGER,
                        unit INTEGER,
                        title TEXT,
                        -- Her own words. For a mistake this is the takeaway; for a note it
                        -- is the whole of it. Never written by the app.
                        body TEXT NOT NULL DEFAULT '',
                        -- The three parts of a mistake the app already knows.
                        question TEXT,
                        wrong_turn TEXT,
                        fix TEXT,
                        -- Where it came from: a paper, a page, a conversation.
                        source TEXT,
                        source_ref TEXT,
                        pinned INTEGER NOT NULL DEFAULT 0,
                        reviews INTEGER NOT NULL DEFAULT 0,
                        last_reviewed_at TEXT,
                        due_at TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE INDEX IF NOT EXISTS idx_notes_session
                        ON notes(session_id, created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_notes_book
                        ON notes(session_id, subject, grade, unit);
                    CREATE INDEX IF NOT EXISTS idx_notes_due
                        ON notes(session_id, due_at);
                    """
                )
                conn.commit()
                _INITIALIZED = True
    return conn


# What it does: Gives the moment a note should next be looked at.
# Parameters: reviews (int) - how many times it has been reviewed already.
# Returns: str - an ISO timestamp.
def _next_due(reviews: int) -> str:
    gap = _REVIEW_GAPS_DAYS[min(reviews, len(_REVIEW_GAPS_DAYS) - 1)]
    return (datetime.now(timezone.utc) + timedelta(days=gap)).isoformat(timespec="seconds")


# What it does: Turns a database row into what the app sends to the page.
# Parameters: row (sqlite3.Row).
# Returns: Dict[str, Any].
def _as_note(row: sqlite3.Row) -> Dict[str, Any]:
    note = {key: row[key] for key in row.keys()}
    note["pinned"] = bool(note.get("pinned"))
    return note


# What it does: Writes a new note or mistake into the book.
# Parameters: session_id (str); kind (str) - "note" or "mistake"; the rest are the fields,
#             all optional except that a note needs either a body or a question.
# Returns: Dict[str, Any] - the note as saved.
def add_note(
    session_id: str,
    *,
    kind: str = "note",
    subject: Optional[str] = None,
    grade: Optional[int] = None,
    unit: Optional[int] = None,
    title: Optional[str] = None,
    body: str = "",
    question: Optional[str] = None,
    wrong_turn: Optional[str] = None,
    fix: Optional[str] = None,
    source: Optional[str] = None,
    source_ref: Optional[str] = None,
) -> Dict[str, Any]:
    kind = kind if kind in KINDS else "note"
    conn = _connect()
    try:
        cursor = conn.execute(
            """
            INSERT INTO notes
                (session_id, kind, subject, grade, unit, title, body,
                 question, wrong_turn, fix, source, source_ref, due_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                kind,
                subject,
                grade,
                unit,
                (title or "").strip() or None,
                (body or "").strip(),
                question,
                wrong_turn,
                fix,
                source,
                source_ref,
                _next_due(0),
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return _as_note(row)
    finally:
        conn.close()


# What it does: Lists a student's notes, newest first, pinned ones above the rest.
# Parameters: session_id (str); subject, grade, unit, kind - narrow the list; search (str) -
#             match her words, the question or the title; limit (int).
# Returns: List[Dict[str, Any]].
def list_notes(
    session_id: str,
    *,
    subject: Optional[str] = None,
    grade: Optional[int] = None,
    unit: Optional[int] = None,
    kind: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    clauses = ["session_id = ?"]
    values: List[Any] = [session_id]
    for column, value in (("subject", subject), ("grade", grade), ("unit", unit), ("kind", kind)):
        if value is not None:
            clauses.append(f"{column} = ?")
            values.append(value)
    if search and search.strip():
        clauses.append("(body LIKE ? OR title LIKE ? OR question LIKE ?)")
        like = f"%{search.strip()}%"
        values.extend([like, like, like])

    conn = _connect()
    try:
        rows = conn.execute(
            f"SELECT * FROM notes WHERE {' AND '.join(clauses)} "
            "ORDER BY pinned DESC, created_at DESC LIMIT ?",
            (*values, int(limit)),
        ).fetchall()
        return [_as_note(row) for row in rows]
    finally:
        conn.close()


# What it does: Reads one note, only if it belongs to this student.
# Parameters: note_id (int), session_id (str).
# Returns: Optional[Dict[str, Any]].
def get_note(note_id: int, session_id: str) -> Optional[Dict[str, Any]]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM notes WHERE id = ? AND session_id = ?", (int(note_id), session_id)
        ).fetchone()
        return _as_note(row) if row else None
    finally:
        conn.close()


# Fields a student is allowed to change after the fact.
_EDITABLE = ("title", "body", "unit", "pinned", "wrong_turn", "fix")


# What it does: Changes a note she already wrote.
# Parameters: note_id (int), session_id (str), changes (Dict) - the fields to set.
# Returns: Optional[Dict[str, Any]] - the note as saved, or None when it is not hers.
def update_note(note_id: int, session_id: str, changes: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    wanted = {k: v for k, v in changes.items() if k in _EDITABLE and v is not None}
    if not wanted:
        return get_note(note_id, session_id)
    if "pinned" in wanted:
        wanted["pinned"] = 1 if wanted["pinned"] else 0

    sets = ", ".join(f"{key} = ?" for key in wanted)
    conn = _connect()
    try:
        conn.execute(
            f"UPDATE notes SET {sets}, updated_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND session_id = ?",
            (*wanted.values(), int(note_id), session_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_note(note_id, session_id)


# What it does: Removes a note.
# Parameters: note_id (int), session_id (str).
# Returns: bool - True when something was deleted.
def delete_note(note_id: int, session_id: str) -> bool:
    conn = _connect()
    try:
        cursor = conn.execute(
            "DELETE FROM notes WHERE id = ? AND session_id = ?", (int(note_id), session_id)
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


# What it does: Records that a note has been looked at again, and sets the next date.
# Parameters: note_id (int), session_id (str), recalled (bool) - whether she got it right.
# Returns: Optional[Dict[str, Any]] - the note as saved.
#
# Getting it wrong sends it back to the start of the ladder rather than further along it:
# the point of the gaps is to ask again sooner about the things she has not got yet.
def mark_reviewed(note_id: int, session_id: str, recalled: bool = True) -> Optional[Dict[str, Any]]:
    note = get_note(note_id, session_id)
    if note is None:
        return None
    reviews = int(note.get("reviews") or 0) + 1 if recalled else 0
    conn = _connect()
    try:
        conn.execute(
            "UPDATE notes SET reviews = ?, last_reviewed_at = CURRENT_TIMESTAMP, due_at = ? "
            "WHERE id = ? AND session_id = ?",
            (reviews, _next_due(reviews), int(note_id), session_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_note(note_id, session_id)


# What it does: The notes it is time to be asked about again.
# Parameters: session_id (str); subject, grade - narrow to one book; limit (int).
# Returns: List[Dict[str, Any]] - longest overdue first.
#
# A note written and never revisited is forgotten inside a week, so this is the half of a
# notebook that does the work. Mistakes come before ordinary notes: a mistake she has not
# yet fixed is worth more of her time than a definition she copied out.
def due_for_review(
    session_id: str,
    *,
    subject: Optional[str] = None,
    grade: Optional[int] = None,
    limit: int = 20,
) -> List[Dict[str, Any]]:
    clauses = ["session_id = ?", "(due_at IS NULL OR due_at <= ?)"]
    values: List[Any] = [session_id, datetime.now(timezone.utc).isoformat(timespec="seconds")]
    for column, value in (("subject", subject), ("grade", grade)):
        if value is not None:
            clauses.append(f"{column} = ?")
            values.append(value)

    conn = _connect()
    try:
        rows = conn.execute(
            f"SELECT * FROM notes WHERE {' AND '.join(clauses)} "
            "ORDER BY CASE kind WHEN 'mistake' THEN 0 ELSE 1 END, due_at ASC LIMIT ?",
            (*values, int(limit)),
        ).fetchall()
        return [_as_note(row) for row in rows]
    finally:
        conn.close()


# What it does: A count of what is in the book and what is waiting.
# Parameters: session_id (str); subject, grade - narrow to one book.
# Returns: Dict[str, Any] - totals, and the units with the most mistakes first.
def summary(
    session_id: str, *, subject: Optional[str] = None, grade: Optional[int] = None
) -> Dict[str, Any]:
    clauses = ["session_id = ?"]
    values: List[Any] = [session_id]
    for column, value in (("subject", subject), ("grade", grade)):
        if value is not None:
            clauses.append(f"{column} = ?")
            values.append(value)
    where = " AND ".join(clauses)

    conn = _connect()
    try:
        counts = conn.execute(
            f"SELECT kind, COUNT(*) AS n FROM notes WHERE {where} GROUP BY kind", values
        ).fetchall()
        units = conn.execute(
            f"SELECT unit, COUNT(*) AS n FROM notes WHERE {where} AND kind = 'mistake' "
            "AND unit IS NOT NULL GROUP BY unit ORDER BY n DESC LIMIT 10",
            values,
        ).fetchall()
        due = conn.execute(
            f"SELECT COUNT(*) AS n FROM notes WHERE {where} AND (due_at IS NULL OR due_at <= ?)",
            (*values, datetime.now(timezone.utc).isoformat(timespec="seconds")),
        ).fetchone()
    finally:
        conn.close()

    by_kind = {row["kind"]: row["n"] for row in counts}
    return {
        "notes": by_kind.get("note", 0),
        "mistakes": by_kind.get("mistake", 0),
        "due": due["n"] if due else 0,
        "units": [{"unit": row["unit"], "mistakes": row["n"]} for row in units],
    }
