"""
FastAPI entrypoint for PakTutor AI backend.
"""

import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.agents.topic_tracker import (
    get_metrics_snapshot,
    get_most_popular_subject,
    get_total_questions_asked,
    get_unique_session_count,
)
from backend.ingestion.embedder import (
    check_embedding_model_matches,
    get_collection_document_count,
    get_index_summary,
)
from backend.routers import (
    chat,
    conversations,
    notes,
    pages,
    papers,
    quiz,
    snap,
    tracker,
    units,
    voice,
)

_backend_dir = Path(__file__).resolve().parent
load_dotenv(_backend_dir / ".env")


# Phones on the same wifi reach the app by the machine's LAN address, which is never in the
# configured list, so allow private addresses on any port as well.
LOCAL_ORIGIN_PATTERN = (
    r"^http://(localhost|127\.0\.0\.1|"
    r"192\.168\.\d{1,3}\.\d{1,3}|"
    r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(:\d+)?$"
)


# What it does: Parses comma-separated CORS origins from environment variables.
# Parameters: None (reads CORS_ORIGINS from backend/.env).
# Returns: List[str] - list of allowed frontend origins for browser requests.
def load_cors_origins() -> List[str]:
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173",
    )
    try:
        return [origin.strip() for origin in raw.split(",") if origin.strip()]
    except Exception as exc:
        raise RuntimeError(f"Invalid CORS_ORIGINS configuration: {exc}") from exc


# What it does: Builds aggregated API metrics for dashboards and monitoring endpoints.
# Parameters: None.
# Returns: Dict[str, Any] - counters describing usage, vector store size, and popularity.
def build_public_stats() -> Dict[str, Any]:
    try:
        metrics = get_metrics_snapshot()
        total_chunks = get_collection_document_count()
        index = get_index_summary()
        return {
            "total_textbook_pages_embedded": index["pages"],
            "total_chunks_in_vector_store": total_chunks,
            "classes_indexed": index["grades"],
            "books_indexed": index["books"],
            "units_indexed": index["units"],
            "content_types": index["content_types"],
            "source_files": index["source_files"],
            "embedding_model": index["embedding_model"],
            "index_warning": check_embedding_model_matches(),
            "average_response_time_ms": metrics.get("average_response_time_ms"),
            "unique_users": get_unique_session_count(),
            "questions_answered": get_total_questions_asked(),
            "quizzes_generated": metrics.get("quizzes_generated", 0),
            "quizzes_evaluated": metrics.get("quizzes_evaluated", 0),
            "most_popular_subject": get_most_popular_subject(),
        }
    except Exception as exc:
        raise RuntimeError(f"Failed to assemble stats payload: {exc}") from exc


app = FastAPI(title="PakTutor AI API")

_startup_warning = check_embedding_model_matches()
if _startup_warning:
    print(f"[PakTutor] WARNING: {_startup_warning}", flush=True)

try:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=load_cors_origins(),
        allow_origin_regex=LOCAL_ORIGIN_PATTERN,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
except Exception as exc:
    raise RuntimeError(f"Failed to configure CORS middleware: {exc}") from exc

# What it does: Loads the embedding model and keyword index before the first request.
# Parameters: None.
# Returns: None.
@app.on_event("startup")
def warm_up_retrieval() -> None:
    """Cold-loading the sentence-transformer inside the first chat request cost ~12 seconds.

    Warming it at boot keeps the first student question as fast as the rest.
    """
    import threading

    def _warm() -> None:
        try:
            from backend.ingestion.embedder import build_huggingface_embeddings
            from backend.rag import lexical

            build_huggingface_embeddings()
            index = lexical.get_index()
            size = index.size() if index else 0
            print(f"[PakTutor] retrieval warm: embeddings loaded, {size} chunks indexed.", flush=True)
        except Exception as exc:
            print(f"[PakTutor] warm-up skipped: {exc}", flush=True)

    threading.Thread(target=_warm, name="paktutor-warmup", daemon=True).start()


# The free tier has one daily token budget shared by everyone using this server, so a runaway
# tab or a page left refreshing must not spend it all.
_RATE_WINDOW_SECONDS = 3600
_RATE_MAX_REQUESTS = 60
_rate_log: Dict[str, List[float]] = {}
_rate_lock = threading.Lock()


@app.middleware("http")
async def limit_question_rate(request: Request, call_next):
    """Caps how many questions one student can ask per hour."""
    # Everything here costs either a model call or real server work: answering, marking,
    # building a paper, and synthesising speech. The last was uncapped and is the one a
    # careless page could hammer.
    if request.method != "POST" or not request.url.path.startswith(
        ("/api/chat", "/api/quiz", "/api/papers/build", "/api/voice", "/api/snap")
    ):
        return await call_next(request)

    who = request.client.host if request.client else "unknown"
    now = time.time()
    with _rate_lock:
        recent = [t for t in _rate_log.get(who, []) if now - t < _RATE_WINDOW_SECONDS]
        if len(recent) >= _RATE_MAX_REQUESTS:
            wait = int((_RATE_WINDOW_SECONDS - (now - recent[0])) / 60) + 1
            return JSONResponse(
                status_code=429,
                content={
                    "detail": (
                        f"That is {_RATE_MAX_REQUESTS} questions in an hour, which is the limit "
                        f"on this free plan. Try again in about {wait} minutes."
                    )
                },
            )
        recent.append(now)
        _rate_log[who] = recent

    return await call_next(request)


# What it does: Answers whether the service is up, without touching the model or the index.
# Parameters: None.
# Returns: Dict[str, Any] - a small status payload for a load balancer or uptime check.
@app.get("/health", tags=["health"])
def health() -> Dict[str, Any]:
    return {"status": "ok", "service": "paktutor"}


# What it does: Reports whether the server has everything it needs to answer questions.
# Parameters: None.
# Returns: Dict[str, Any] - what is present and what is missing, for a deployment check.
@app.get("/health/ready", tags=["health"])
def ready() -> Dict[str, Any]:
    from backend.rag import question_bank
    from backend.voice.synth import available as voice_available

    checks = {
        "textbooks_indexed": get_collection_document_count() > 0,
        "question_bank": question_bank.summary().get("total", 0) > 0,
        "model_key": bool(os.getenv("GROQ_API_KEY", "").strip()),
        "server_voice": voice_available(),
    }
    # The voice is a convenience; the other three are the service.
    essential = ("textbooks_indexed", "question_bank", "model_key")
    return {
        "status": "ready" if all(checks[name] for name in essential) else "incomplete",
        "checks": checks,
    }


app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(quiz.router, prefix="/api/quiz", tags=["quiz"])
app.include_router(papers.router, prefix="/api/papers", tags=["papers"])
app.include_router(voice.router, prefix="/api/voice", tags=["voice"])
app.include_router(snap.router, prefix="/api/snap", tags=["snap"])
app.include_router(notes.router, prefix="/api/notes", tags=["notes"])
app.include_router(tracker.router, prefix="/api/tracker", tags=["tracker"])
app.include_router(units.router, prefix="/api/units", tags=["units"])
app.include_router(pages.router, prefix="/api/page-image", tags=["pages"])
app.include_router(
    conversations.router, prefix="/api/conversations", tags=["conversations"]
)


# What it does: Lightweight health probe confirming the API process is online.
# Parameters: None.
# Returns: Dict[str, str] - static status message for uptime checks.
@app.get("/")
def read_root() -> Dict[str, str]:
    try:
        return {"status": "PakTutor AI is running"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# What it does: Exposes aggregate product metrics for README/CV tracking endpoints.
# Parameters: None.
# Returns: Dict[str, Any] - counters covering usage and vector store health.
@app.get("/api/stats")
def get_stats() -> Dict[str, Any]:
    try:
        return build_public_stats()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read stats: {exc}") from exc


# What it does: Starts the Uvicorn server when executing this module directly.
# Parameters: None.
# Returns: None.
def main() -> None:
    try:
        import uvicorn

        uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=False)
    except Exception as exc:
        raise RuntimeError(f"Failed to launch Uvicorn server: {exc}") from exc


if __name__ == "__main__":
    main()
