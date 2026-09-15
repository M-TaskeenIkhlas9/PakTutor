"""
In-memory BM25 keyword index over the embedded textbook chunks.

Dense vectors alone are weak on OCR'd textbook text: exact terms ("Ohm's law",
"terminal velocity", "10.5 m/s") are what students actually type, and a small
sentence-transformer often ranks a loosely related paragraph above the exact page.
BM25 supplies the lexical half of a hybrid search; the retriever fuses both rankings.
"""

import math
from collections import Counter
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

import chromadb

from backend.ingestion.embedder import get_chroma_db_path, get_collection_name

# Unicode-aware tokenizer so Urdu queries tokenize as well as English ones.
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
# LaTeX command names are notation, not vocabulary. Left in, "\times" becomes the word
# "times" on every maths page, so a student asking "how many times" matches all of them,
# and "\frac" and "\leq" join the dictionary the spelling corrector works from.
_LATEX_COMMAND = re.compile(r"\\[a-zA-Z]+")

_K1 = 1.5
_B = 0.75

_LOCK = threading.Lock()
_INDEX: Optional["Bm25Index"] = None


# What it does: Splits text into lowercase word tokens (works for Latin and Urdu script).
# Parameters: text (str).
# Returns: List[str] - tokens.
def tokenize(text: str) -> List[str]:
    return [t.lower() for t in _TOKEN_RE.findall(_LATEX_COMMAND.sub(" ", text or ""))]


class Bm25Index:
    """BM25 ranking over all chunks currently stored in the Chroma collection."""

    # What it does: Builds the term statistics for a corpus of chunks.
    # Parameters: documents (List[str]), metadatas (List[Dict[str, Any]]), ids (List[str]).
    # Returns: None.
    def __init__(self, documents: List[str], metadatas: List[Dict[str, Any]], ids: List[str]) -> None:
        self.documents = documents
        self.metadatas = metadatas
        self.ids = ids
        self.doc_tokens: List[List[str]] = [tokenize(doc) for doc in documents]
        self.doc_len: List[int] = [len(tokens) for tokens in self.doc_tokens]
        self.avg_len: float = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0

        self.term_freqs: List[Dict[str, int]] = []
        doc_freq: Dict[str, int] = {}
        for tokens in self.doc_tokens:
            freqs: Dict[str, int] = {}
            for token in tokens:
                freqs[token] = freqs.get(token, 0) + 1
            self.term_freqs.append(freqs)
            for token in freqs:
                doc_freq[token] = doc_freq.get(token, 0) + 1

        total_docs = len(documents)
        # Words worth correcting against: the ones that actually carry meaning here.
        self._vocabulary: List[str] = []
        self.idf: Dict[str, float] = {
            term: math.log(1 + (total_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in doc_freq.items()
        }

    # What it does: Scores every candidate document against the query with BM25.
    # Parameters: query (str), candidate_positions (Optional[List[int]]) - restrict to these rows.
    # Returns: List[Tuple[int, float]] - (row index, score) sorted by score descending.
    # What it does: Repairs query words the book never uses, by finding the closest one it does.
    # Parameters: tokens (List[str]) - the words the student typed.
    # Returns: List[str] - the same words, with unknown ones swapped for their nearest match.
    def correct(self, tokens: List[str]) -> List[str]:
        # "nwtn ka frst law" matches nothing: neither the meaning model nor the keyword
        # index has ever seen those spellings. The book's own vocabulary is the dictionary
        # to correct against, so a misspelling lands on the word the book actually uses.
        import difflib

        fixed: List[str] = []
        for token in tokens:
            if len(token) < 4 or token in self.idf:
                fixed.append(token)
                continue
            near = difflib.get_close_matches(token, self.vocabulary(), n=8, cutoff=0.8)
            if not near:
                fixed.append(token)
                continue
            # Closeness decides first: "momentm" is nearer "momentum" than "movement".
            # Only when two candidates are equally close, as "frst" is to both "first"
            # and "frost", does the word the book uses more often win.
            ranked = sorted(
                near,
                key=lambda term: (
                    round(difflib.SequenceMatcher(None, token, term).ratio(), 2),
                    -self.idf.get(term, 99.0),
                ),
                reverse=True,
            )
            fixed.append(ranked[0])
        return fixed

    def search(self, query: str, candidate_positions: Optional[List[int]] = None) -> List[Tuple[int, float]]:
        query_tokens = tokenize(query)
        # A misspelled word matches nothing at all, so it is repaired against the book's
        # own vocabulary before scoring.
        query_tokens = self.correct(query_tokens)
        if not query_tokens or not self.documents:
            return []

        positions = candidate_positions if candidate_positions is not None else range(len(self.documents))
        scored: List[Tuple[int, float]] = []
        for pos in positions:
            freqs = self.term_freqs[pos]
            length = self.doc_len[pos] or 1
            score = 0.0
            for token in query_tokens:
                tf = freqs.get(token)
                if not tf:
                    continue
                idf = self.idf.get(token, 0.0)
                denom = tf + _K1 * (1 - _B + _B * length / (self.avg_len or 1))
                score += idf * (tf * (_K1 + 1)) / denom
            if score > 0:
                scored.append((pos, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored

    # What it does: Reports how many chunks the index covers.
    # Parameters: None.
    # Returns: int.
    # What it does: Lists the words the book uses, for correcting a misspelled query.
    # Parameters: none.
    # Returns: List[str] - vocabulary long enough to be worth matching against.
    def vocabulary(self) -> List[str]:
        if not self._vocabulary:
            # A scanned book leaves debris in its own vocabulary: "fors" appears once and
            # would beat "force" on spelling alone. A word the book uses on at least a
            # few pages is a word; anything rarer is noise.
            appears = Counter()
            for freqs in self.term_freqs:
                for term in freqs:
                    appears[term] += 1
            self._vocabulary = [
                term for term in self.idf if len(term) >= 4 and appears[term] >= 4
            ]
        return self._vocabulary

    def size(self) -> int:
        return len(self.documents)


# What it does: Loads every chunk from Chroma so the keyword index mirrors the vector store.
# Parameters: collection_name (Optional[str]).
# Returns: Tuple[List[str], List[Dict[str, Any]], List[str]] - documents, metadatas, ids.
def _load_corpus(collection_name: Optional[str] = None) -> Tuple[List[str], List[Dict[str, Any]], List[str]]:
    client = chromadb.PersistentClient(path=str(get_chroma_db_path()))
    coll = client.get_collection(name=collection_name or get_collection_name())
    result = coll.get(include=["documents", "metadatas"])
    documents = [d or "" for d in (result.get("documents") or [])]
    metadatas = [dict(m or {}) for m in (result.get("metadatas") or [])]
    ids = list(result.get("ids") or [])
    return documents, metadatas, ids


# What it does: Returns the shared BM25 index, rebuilding it when the collection size changes.
# Parameters: collection_name (Optional[str]), force (bool) - rebuild unconditionally.
# Returns: Optional[Bm25Index] - index, or None when the collection is empty or unreadable.
def get_index(collection_name: Optional[str] = None, force: bool = False) -> Optional[Bm25Index]:
    global _INDEX
    with _LOCK:
        try:
            client = chromadb.PersistentClient(path=str(get_chroma_db_path()))
            count = client.get_collection(name=collection_name or get_collection_name()).count()
        except Exception:
            return None
        if count == 0:
            _INDEX = None
            return None
        if _INDEX is not None and not force and _INDEX.size() == count:
            return _INDEX
        try:
            documents, metadatas, ids = _load_corpus(collection_name)
        except Exception:
            return None
        _INDEX = Bm25Index(documents, metadatas, ids)
        return _INDEX


# What it does: Clears the cached index so the next call rebuilds it (used after ingestion).
# Parameters: None.
# Returns: None.
def invalidate_index() -> None:
    global _INDEX
    with _LOCK:
        _INDEX = None


# What it does: Repairs the spelling of a whole question against the book's vocabulary.
# Parameters: query (str) - what the student typed.
# Returns: str - the same question with unknown words swapped for the nearest real ones.
def correct_spelling(query: str) -> str:
    index = get_index()
    if not index or not query:
        return query
    words = re.findall(r"\w+|\W+", query, re.UNICODE)
    out = []
    for piece in words:
        if piece.isalpha() and piece.isascii():
            fixed = index.correct([piece.lower()])[0]
            out.append(fixed if piece.islower() else fixed.capitalize() if piece[:1].isupper() else fixed)
        else:
            out.append(piece)
    return "".join(out)
