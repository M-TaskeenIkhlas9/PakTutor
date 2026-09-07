"""
Per-student progress tracking, stored in SQLite.

This used to be a dictionary in memory, which meant every restart wiped a student's quiz
history and weak topics. Progress is the one thing a study app must not forget, so it now
lives in backend/data/paktutor.db.
"""

import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "paktutor.db"
_INIT_LOCK = threading.Lock()
_INITIALIZED = False

# Quiz averages below this count as a weak topic.
WEAK_TOPIC_THRESHOLD = 60.0
# Rolling window for the average response time reported by /api/stats.
_MAX_TRACKED_RESPONSES = 500


# What it does: Opens a SQLite connection, creating the schema on first use.
# Parameters: None.
# Returns: sqlite3.Connection - connection with row access by name.
def _connect() -> sqlite3.Connection:
    global _INITIALIZED
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(_DB_PATH, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if not _INITIALIZED:
        with _INIT_LOCK:
            if not _INITIALIZED:
                _create_schema(conn)
                _INITIALIZED = True
    return conn


# What it does: Creates the tables used for progress tracking.
# Parameters: conn (sqlite3.Connection).
# Returns: None.
def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            subject TEXT,
            asked_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS quiz_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            topic TEXT NOT NULL,
            score REAL NOT NULL,
            taken_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS counters (
            name TEXT PRIMARY KEY,
            value INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS response_times (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            duration_ms REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_questions_session ON questions(session_id);
        CREATE INDEX IF NOT EXISTS idx_scores_session ON quiz_scores(session_id);
        """
    )
    conn.commit()


# What it does: Records that a session exists before writing anything else for it.
# Parameters: conn (sqlite3.Connection), session_id (str).
# Returns: None.
def _ensure_session(conn: sqlite3.Connection, session_id: str) -> None:
    conn.execute("INSERT OR IGNORE INTO sessions (session_id) VALUES (?)", (session_id,))


# What it does: Adds one to a named global counter.
# Parameters: name (str).
# Returns: None.
def _bump_counter(name: str) -> None:
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO counters (name, value) VALUES (?, 1) "
                "ON CONFLICT(name) DO UPDATE SET value = value + 1",
                (name,),
            )
    except Exception:
        return


# What it does: Stores one quiz score against a topic for this student.
# Parameters: session_id (str), topic (str), score (float).
# Returns: None.
def update_tracker(session_id: str, topic: str, score: float) -> None:
    try:
        normalized = (topic or "unknown").strip().lower()
        with _connect() as conn:
            _ensure_session(conn, session_id)
            conn.execute(
                "INSERT INTO quiz_scores (session_id, topic, score) VALUES (?, ?, ?)",
                (session_id, normalized, float(score)),
            )
    except Exception:
        # Tracking must never break a student's answer.
        return


# What it does: Records a chat question and the subject it was asked in.
# Parameters: session_id (str), subject (str).
# Returns: None.
def track_question(session_id: str, subject: str) -> None:
    try:
        with _connect() as conn:
            _ensure_session(conn, session_id)
            conn.execute(
                "INSERT INTO questions (session_id, subject) VALUES (?, ?)",
                (session_id, (subject or "").strip().lower() or None),
            )
    except Exception:
        return


# What it does: Counts a generated quiz.
# Parameters: None.
# Returns: None.
def increment_quizzes_generated() -> None:
    _bump_counter("quizzes_generated")


# What it does: Counts an evaluated quiz.
# Parameters: None.
# Returns: None.
def increment_quizzes_evaluated() -> None:
    _bump_counter("quizzes_evaluated")


# What it does: Stores how long one answer took, keeping only the recent window.
# Parameters: duration_ms (float).
# Returns: None.
def record_response_time(duration_ms: float) -> None:
    try:
        with _connect() as conn:
            conn.execute("INSERT INTO response_times (duration_ms) VALUES (?)", (float(duration_ms),))
            conn.execute(
                "DELETE FROM response_times WHERE id NOT IN "
                "(SELECT id FROM response_times ORDER BY id DESC LIMIT ?)",
                (_MAX_TRACKED_RESPONSES,),
            )
    except Exception:
        return


# What it does: Names the subject with the most questions across all students.
# Parameters: None.
# Returns: Optional[str] - subject slug, or None when nothing is recorded.
def get_most_popular_subject() -> Optional[str]:
    try:
        with _connect() as conn:
            row = conn.execute(
                "SELECT subject, COUNT(*) AS n FROM questions "
                "WHERE subject IS NOT NULL GROUP BY subject ORDER BY n DESC LIMIT 1"
            ).fetchone()
        return row["subject"] if row else None
    except Exception:
        return None


# What it does: Counts every question asked across all students.
# Parameters: None.
# Returns: int.
def get_total_questions_asked() -> int:
    try:
        with _connect() as conn:
            return int(conn.execute("SELECT COUNT(*) AS n FROM questions").fetchone()["n"])
    except Exception:
        return 0


# What it does: Counts the distinct students seen.
# Parameters: None.
# Returns: int.
def get_unique_session_count() -> int:
    try:
        with _connect() as conn:
            return int(conn.execute("SELECT COUNT(*) AS n FROM sessions").fetchone()["n"])
    except Exception:
        return 0


# What it does: Returns the counters and average answer time used by /api/stats.
# Parameters: None.
# Returns: Dict[str, Any].
def get_metrics_snapshot() -> Dict[str, Any]:
    snapshot: Dict[str, Any] = {
        "quizzes_generated": 0,
        "quizzes_evaluated": 0,
        "average_response_time_ms": None,
    }
    try:
        with _connect() as conn:
            for row in conn.execute("SELECT name, value FROM counters"):
                snapshot[row["name"]] = int(row["value"])
            avg = conn.execute("SELECT AVG(duration_ms) AS ms FROM response_times").fetchone()["ms"]
            snapshot["average_response_time_ms"] = round(avg) if avg is not None else None
    except Exception:
        return snapshot
    return snapshot


# What it does: Lists the topics where this student averages below the weak-topic threshold.
# Parameters: session_id (str).
# Returns: List[Dict[str, float]] - topic and average score, weakest first.
def get_weak_topics(session_id: str) -> List[Dict[str, float]]:
    try:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT topic, AVG(score) AS avg_score, COUNT(*) AS attempts "
                "FROM quiz_scores WHERE session_id = ? GROUP BY topic "
                "HAVING avg_score < ? ORDER BY avg_score ASC",
                (session_id, WEAK_TOPIC_THRESHOLD),
            ).fetchall()
        return [
            {
                "topic": row["topic"],
                "average_score": round(float(row["avg_score"]), 2),
                "attempts": int(row["attempts"]),
            }
            for row in rows
        ]
    except Exception:
        return []


# What it does: Summarizes one student's activity for the progress panel.
# Parameters: session_id (str).
# Returns: Dict[str, Any] - subjects studied, questions asked, topic averages, weak topics.
def get_study_summary(session_id: str) -> Dict[str, Any]:
    try:
        with _connect() as conn:
            subjects = [
                row["subject"]
                for row in conn.execute(
                    "SELECT DISTINCT subject FROM questions "
                    "WHERE session_id = ? AND subject IS NOT NULL ORDER BY subject",
                    (session_id,),
                )
            ]
            asked = int(
                conn.execute(
                    "SELECT COUNT(*) AS n FROM questions WHERE session_id = ?", (session_id,)
                ).fetchone()["n"]
            )
            scores = {
                row["topic"]: round(float(row["avg_score"]), 2)
                for row in conn.execute(
                    "SELECT topic, AVG(score) AS avg_score FROM quiz_scores "
                    "WHERE session_id = ? GROUP BY topic",
                    (session_id,),
                )
            }
        return {
            "session_id": session_id,
            "subjects_studied": subjects,
            "questions_asked": asked,
            "quiz_scores": scores,
            "weak_topics": get_weak_topics(session_id),
        }
    except Exception as exc:
        raise RuntimeError(f"Failed to build study summary: {exc}") from exc
