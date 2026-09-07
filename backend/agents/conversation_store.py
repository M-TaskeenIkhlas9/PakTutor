"""
Saved conversations, so a student can reopen what they studied last week.

Chat history lives beside progress in backend/data/paktutor.db. Each book keeps its own
thread list, because a class 9 physics question and a class 10 biology question are
different study sessions.
"""

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "paktutor.db"
_INIT_LOCK = threading.Lock()
_INITIALIZED = False

# A thread's name is its first question, trimmed to something that fits a list row.
_TITLE_CHARS = 70


# What it does: Opens the shared database, creating the conversation tables on first use.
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
                    CREATE TABLE IF NOT EXISTS conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        session_id TEXT NOT NULL,
                        subject TEXT,
                        grade INTEGER,
                        title TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                    );
                    CREATE TABLE IF NOT EXISTS conversation_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        conversation_id INTEGER NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        sources TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                    );
                    CREATE INDEX IF NOT EXISTS idx_conv_session
                        ON conversations(session_id, updated_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_msg_conv
                        ON conversation_messages(conversation_id, id);
                    """
                )
                conn.commit()
                _INITIALIZED = True
    return conn


# What it does: Starts a new thread for one book and names it after the first question.
# Parameters: session_id (str), subject (str), grade (Optional[int]), title (str).
# Returns: int - the new conversation id.
def create_conversation(session_id: str, subject: str, grade: Optional[int], title: str) -> int:
    clean = " ".join((title or "New conversation").split())[:_TITLE_CHARS]
    with _connect() as conn:
        cursor = conn.execute(
            "INSERT INTO conversations (session_id, subject, grade, title) VALUES (?, ?, ?, ?)",
            (session_id, (subject or "").lower() or None, grade, clean),
        )
        return int(cursor.lastrowid)


# What it does: Appends one message to a thread and marks the thread as just used.
# Parameters: conversation_id (int), role (str), content (str), sources (Optional[List[Dict]]).
# Returns: None.
def add_message(
    conversation_id: int,
    role: str,
    content: str,
    sources: Optional[List[Dict[str, Any]]] = None,
) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO conversation_messages (conversation_id, role, content, sources) "
            "VALUES (?, ?, ?, ?)",
            (conversation_id, role, content, json.dumps(sources or [], ensure_ascii=False)),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (conversation_id,),
        )


# What it does: Confirms a thread belongs to this student before reading or writing it.
# Parameters: conversation_id (int), session_id (str).
# Returns: bool.
def owns_conversation(conversation_id: int, session_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM conversations WHERE id = ? AND session_id = ?",
            (conversation_id, session_id),
        ).fetchone()
    return row is not None


# What it does: Lists a student's saved threads, most recently used first.
# Parameters: session_id (str), limit (int), subject (Optional[str]), grade (Optional[int]).
# Returns: List[Dict[str, Any]] - thread summaries with message counts.
def list_conversations(
    session_id: str,
    limit: int = 50,
    subject: Optional[str] = None,
    grade: Optional[int] = None,
) -> List[Dict[str, Any]]:
    query = [
        "SELECT c.id, c.subject, c.grade, c.title, c.created_at, c.updated_at,",
        "       COUNT(m.id) AS message_count",
        "FROM conversations c LEFT JOIN conversation_messages m ON m.conversation_id = c.id",
        "WHERE c.session_id = ?",
    ]
    params: List[Any] = [session_id]
    if subject:
        query.append("AND c.subject = ?")
        params.append(subject.lower())
    if grade is not None:
        query.append("AND c.grade = ?")
        params.append(int(grade))
    query.append("GROUP BY c.id ORDER BY c.updated_at DESC LIMIT ?")
    params.append(int(limit))

    with _connect() as conn:
        rows = conn.execute(" ".join(query), params).fetchall()
    return [dict(row) for row in rows]


# What it does: Reads one saved thread in full.
# Parameters: conversation_id (int).
# Returns: Optional[Dict[str, Any]] - the thread with its messages, or None.
def get_conversation(conversation_id: int) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        head = conn.execute(
            "SELECT id, session_id, subject, grade, title, created_at, updated_at "
            "FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if head is None:
            return None
        rows = conn.execute(
            "SELECT role, content, sources, created_at FROM conversation_messages "
            "WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()

    messages = []
    for row in rows:
        try:
            sources = json.loads(row["sources"] or "[]")
        except Exception:
            sources = []
        messages.append(
            {
                "role": row["role"],
                "content": row["content"],
                "sources": sources,
                "created_at": row["created_at"],
            }
        )
    conversation = dict(head)
    conversation["messages"] = messages
    return conversation


# What it does: Reads the last few turns of a thread, oldest first.
# Parameters: conversation_id (int), limit (int) - how many messages to return.
# Returns: List[Dict[str, Any]] - role, content and sources for each recent message.
#
# A tutor who cannot remember the previous answer cannot resolve "the last numerical",
# "explain that again" or "what about its SI unit".
def get_recent_messages(conversation_id: int, limit: int = 6) -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT role, content, sources FROM conversation_messages "
            "WHERE conversation_id = ? ORDER BY id DESC LIMIT ?",
            (conversation_id, int(limit)),
        ).fetchall()

    messages: List[Dict[str, Any]] = []
    for row in reversed(rows):
        try:
            sources = json.loads(row["sources"] or "[]")
        except Exception:
            sources = []
        messages.append({"role": row["role"], "content": row["content"], "sources": sources})
    return messages


# What it does: Deletes one saved thread and its messages.
# Parameters: conversation_id (int).
# Returns: None.
def delete_conversation(conversation_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM conversation_messages WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
