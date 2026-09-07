"""
Embed textbook chunks with sentence-transformers and persist them in a local ChromaDB store.
"""

import os
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import chromadb
from dotenv import load_dotenv
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document

# Loading a sentence-transformer takes seconds. Without these caches every query rebuilt the
# embedding model and the Chroma client, which put retrieval latency in the multi-second range.
_EMBEDDINGS_CACHE: Dict[str, "HuggingFaceEmbeddings"] = {}
_VECTORSTORE_CACHE: Dict[Tuple[str, str, str], "Chroma"] = {}
_CACHE_LOCK = threading.Lock()

# Load backend/.env when this module is imported so CHROMA_DB_PATH and COLLECTION_NAME resolve.
_backend_dir = Path(__file__).resolve().parent.parent
load_dotenv(_backend_dir / ".env")


def get_chroma_db_path() -> Path:
    """
    Reads CHROMA_DB_PATH from the environment and returns it as an absolute Path.
    Takes no parameters (backend/.env is loaded when this module is imported).
    Returns the resolved Path to the Chroma persistence directory under the backend root when relative.
    """
    raw = os.getenv("CHROMA_DB_PATH", "./data/chroma_db")
    path = Path(raw)
    if not path.is_absolute():
        path = (_backend_dir / path).resolve()
    return path


def get_collection_name() -> str:
    """
    Reads COLLECTION_NAME from the environment with a safe default for local development.
    Takes no parameters.
    Returns the Chroma collection name string.
    """
    return os.getenv("COLLECTION_NAME", "paktutor_textbooks")


# Default embedding model. all-MiniLM-L6-v2 is English-only, which made Urdu questions
# retrieve essentially at random in a bilingual tutor. The multilingual model maps Urdu and
# English into one space, so an Urdu question can match the English textbook passage.
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
_MODEL_MARKER_FILENAME = ".embedding_model"


def get_embedding_model_name() -> str:
    """
    Reads EMBEDDING_MODEL from the environment, falling back to the multilingual default.
    Takes no parameters.
    Returns the sentence-transformers model id used for both ingestion and query embedding.
    """
    return os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL).strip() or DEFAULT_EMBEDDING_MODEL


def _marker_path(persist_directory: Optional[Path] = None) -> Path:
    """
    Resolves the sidecar file that records which embedding model built the current index.
    Takes an optional persist directory (defaults to CHROMA_DB_PATH).
    Returns the Path of the marker file.
    """
    return (persist_directory or get_chroma_db_path()) / _MODEL_MARKER_FILENAME


def record_embedding_model(persist_directory: Optional[Path] = None) -> None:
    """
    Writes the active embedding model id next to the vector store after an ingest run.
    Takes an optional persist directory override.
    Returns None.
    """
    try:
        path = _marker_path(persist_directory)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(get_embedding_model_name())
    except Exception:
        return


def check_embedding_model_matches(persist_directory: Optional[Path] = None) -> Optional[str]:
    """
    Detects an index built with a different embedding model than the one now configured.
    Takes an optional persist directory override.
    Returns a warning string when the models differ, else None.

    This matters because both models emit 384-dim vectors: a mismatch does not raise, it
    silently returns irrelevant chunks.
    """
    try:
        path = _marker_path(persist_directory)
        if not path.exists():
            return None
        stored = path.read_text().strip()
        current = get_embedding_model_name()
        if stored and stored != current:
            return (
                f"Vector store was built with embedding model {stored!r} but {current!r} is configured now. "
                "Retrieval results will be meaningless until you re-run: "
                "PYTHONPATH=. backend/.venv/bin/python scripts/ingest_textbooks.py --force"
            )
    except Exception:
        return None
    return None


def _prefer_local_model(model_name: str) -> None:
    """
    Switches the model loader to offline mode when the model is already downloaded.
    Takes the sentence-transformers model id.
    Returns None.

    Otherwise every load asks huggingface.co whether the files changed, and on a slow or
    offline connection that check retries five times and costs about twenty seconds before
    falling back to the copy already on disk.
    """
    folder = f"models--{model_name.replace('/', '--')}"
    cached = Path.home() / ".cache" / "huggingface" / "hub" / folder
    if cached.exists():
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")


def build_huggingface_embeddings() -> HuggingFaceEmbeddings:
    """
    Returns the shared HuggingFaceEmbeddings instance for the configured (multilingual) model.
    Takes no parameters.
    Returns a cached HuggingFaceEmbeddings object; the model is loaded once per process.
    """
    model_name = get_embedding_model_name()
    with _CACHE_LOCK:
        cached = _EMBEDDINGS_CACHE.get(model_name)
        if cached is not None:
            return cached
    _prefer_local_model(model_name)
    try:
        embeddings = HuggingFaceEmbeddings(model_name=model_name)
    except Exception as exc:
        raise RuntimeError(
            f"Failed to initialize HuggingFace embeddings for {model_name!r}: {exc}"
        ) from exc
    with _CACHE_LOCK:
        _EMBEDDINGS_CACHE[model_name] = embeddings
    return embeddings


def clear_vectorstore_cache() -> None:
    """
    Drops cached vector store handles so the next call reconnects to a rebuilt collection.
    Takes no parameters.
    Returns None.
    """
    with _CACHE_LOCK:
        _VECTORSTORE_CACHE.clear()


def chroma_collection_has_documents(
    persist_directory: Optional[Path] = None,
    collection_name: Optional[str] = None,
) -> bool:
    """
    Checks whether the Chroma collection already contains at least one stored document (skip re-embedding).
    Takes optional persist directory Path and collection name (defaults from environment).
    Returns True if the collection exists and its document count is greater than zero, else False.
    """
    persist = persist_directory or get_chroma_db_path()
    name = collection_name or get_collection_name()
    try:
        if not persist.exists():
            return False
        client = chromadb.PersistentClient(path=str(persist))
        try:
            coll = client.get_collection(name=name)
        except Exception:
            return False
        return coll.count() > 0
    except Exception as exc:
        raise RuntimeError(f"Failed to check Chroma collection state: {exc}") from exc


# What it does: Reads the number of embedded chunks stored in the configured Chroma collection.
# Parameters: persist_directory (Optional[Path]), collection_name (Optional[str]) - optional overrides.
# Returns: int - document count, or 0 if the store or collection is missing.
def get_collection_document_count(
    persist_directory: Optional[Path] = None,
    collection_name: Optional[str] = None,
) -> int:
    persist = persist_directory or get_chroma_db_path()
    name = collection_name or get_collection_name()
    try:
        if not persist.exists():
            return 0
        client = chromadb.PersistentClient(path=str(persist))
        try:
            coll = client.get_collection(name=name)
        except Exception:
            return 0
        return int(coll.count())
    except Exception:
        return 0


# What it does: Deletes the configured Chroma collection so textbooks can be re-embedded from scratch.
# Parameters: persist_directory (Optional[Path]), collection_name (Optional[str]) - optional overrides.
# Returns: None (no error if the collection did not exist).
def reset_chroma_collection(
    persist_directory: Optional[Path] = None,
    collection_name: Optional[str] = None,
) -> None:
    persist = persist_directory or get_chroma_db_path()
    name = collection_name or get_collection_name()
    try:
        persist.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(persist))
        clear_vectorstore_cache()
        try:
            client.delete_collection(name=name)
        except Exception:
            return
    except Exception as exc:
        raise RuntimeError(f"Failed to reset Chroma collection: {exc}") from exc


def get_chroma_vectorstore(
    persist_directory: Optional[Path] = None,
    collection_name: Optional[str] = None,
    embeddings: Optional[HuggingFaceEmbeddings] = None,
) -> Chroma:
    """
    Returns a LangChain Chroma vector store connected to the persisted DB and collection.
    Takes optional persist path, collection name, and embeddings instance (created if omitted).
    Returns a Chroma vectorstore ready for add_documents or similarity search.
    """
    persist = persist_directory or get_chroma_db_path()
    name = collection_name or get_collection_name()
    emb = embeddings or build_huggingface_embeddings()
    key = (str(persist), name, get_embedding_model_name())

    with _CACHE_LOCK:
        cached = _VECTORSTORE_CACHE.get(key)
    if cached is not None:
        return cached

    try:
        persist.mkdir(parents=True, exist_ok=True)
        store = Chroma(
            collection_name=name,
            embedding_function=emb,
            persist_directory=str(persist),
        )
    except Exception as exc:
        raise RuntimeError(f"Failed to open or create Chroma vector store: {exc}") from exc

    with _CACHE_LOCK:
        _VECTORSTORE_CACHE[key] = store
    return store


def add_documents_to_chroma(
    documents: List[Document],
    persist_directory: Optional[Path] = None,
    collection_name: Optional[str] = None,
) -> Chroma:
    """
    Embeds the given documents and writes them into ChromaDB at the configured path and collection.
    Takes a list of LangChain Document objects plus optional persist path and collection name overrides.
    Returns the Chroma instance after documents have been added and persisted.
    """
    if not documents:
        return get_chroma_vectorstore(persist_directory, collection_name)

    persist = persist_directory or get_chroma_db_path()
    name = collection_name or get_collection_name()
    embeddings = build_huggingface_embeddings()

    try:
        persist.mkdir(parents=True, exist_ok=True)
        store = get_chroma_vectorstore(
            persist_directory=persist,
            collection_name=name,
            embeddings=embeddings,
        )
        store.add_documents(documents)
        record_embedding_model(persist)
        return store
    except Exception as exc:
        raise RuntimeError(f"Failed to add documents to Chroma: {exc}") from exc


# What it does: Embeds documents into Chroma in batches (for large OCR ingestion runs).
# Parameters: documents (List[Document]), batch_size (int) - chunk batch size for add_documents.
# Returns: Chroma - vector store after all batches are written.
def add_documents_to_chroma_batched(
    documents: List[Document],
    batch_size: int = 100,
    persist_directory: Optional[Path] = None,
    collection_name: Optional[str] = None,
) -> Chroma:
    if not documents:
        return get_chroma_vectorstore(persist_directory, collection_name)

    persist = persist_directory or get_chroma_db_path()
    name = collection_name or get_collection_name()
    embeddings = build_huggingface_embeddings()

    try:
        persist.mkdir(parents=True, exist_ok=True)
        store = get_chroma_vectorstore(
            persist_directory=persist,
            collection_name=name,
            embeddings=embeddings,
        )
        total = len(documents)
        for start in range(0, total, batch_size):
            batch = documents[start : start + batch_size]
            store.add_documents(batch)
            done = min(start + batch_size, total)
            print(f"  Embedded {done}/{total} chunks...", flush=True)
        record_embedding_model(persist)
        return store
    except Exception as exc:
        raise RuntimeError(f"Failed to add batched documents to Chroma: {exc}") from exc


# What it does: Summarizes what is actually in the vector store (pages, units, content types).
# Parameters: collection_name (Optional[str]).
# Returns: Dict[str, Any] - index composition used by /api/stats and diagnostics.
def get_index_summary(collection_name: Optional[str] = None) -> dict:
    persist = get_chroma_db_path()
    name = collection_name or get_collection_name()
    empty = {
        "chunks": 0,
        "pages": 0,
        "grades": [],
        "books": {},
        "units": [],
        "subjects": [],
        "content_types": {},
        "source_files": [],
        "embedding_model": get_embedding_model_name(),
    }
    try:
        if not persist.exists():
            return empty
        client = chromadb.PersistentClient(path=str(persist))
        try:
            coll = client.get_collection(name=name)
        except Exception:
            return empty
        result = coll.get(include=["metadatas"])
    except Exception:
        return empty

    metadatas = [m or {} for m in (result.get("metadatas") or [])]
    pages = {(m.get("source_file"), m.get("page_number")) for m in metadatas if m.get("page_number")}
    units = sorted({int(m["chapter"]) for m in metadatas if m.get("chapter") is not None})
    grades = sorted({int(m["grade"]) for m in metadatas if m.get("grade") is not None})
    # Units restart at 1 in every book, so report them per book and class instead of one list.
    per_book: dict = {}
    for meta in metadatas:
        key = str(meta.get("source_file", "unknown"))
        entry = per_book.setdefault(key, {"chunks": 0, "grade": meta.get("grade"), "units": set()})
        entry["chunks"] += 1
        if meta.get("chapter") is not None:
            entry["units"].add(int(meta["chapter"]))
    books = {
        name: {
            "chunks": v["chunks"],
            "grade": v["grade"],
            "units": len(v["units"]),
        }
        for name, v in sorted(per_book.items())
    }
    subjects = sorted({str(m.get("subject")) for m in metadatas if m.get("subject")})
    sources = sorted({str(m.get("source_file")) for m in metadatas if m.get("source_file")})
    content_types: dict = {}
    for meta in metadatas:
        key = str(meta.get("content_type", "unknown"))
        content_types[key] = content_types.get(key, 0) + 1

    return {
        "chunks": len(metadatas),
        "pages": len(pages),
        "grades": grades,
        "books": books,
        "units": units,
        "subjects": subjects,
        "content_types": content_types,
        "source_files": sources,
        "embedding_model": get_embedding_model_name(),
    }
