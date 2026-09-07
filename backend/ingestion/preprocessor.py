"""
Clean and normalize textbook text chunks before embedding.
"""

import re
from typing import List

from langchain_core.documents import Document

# Chunks shorter than this after cleaning carry almost no semantics and harm retrieval if repeated.
_MIN_CHUNK_CHARS = 60


# What it does: Removes invisible/non-printable control characters from text while preserving line breaks.
# Parameters: text (str) - raw extracted text from PDF.
# Returns: str - sanitized text safe for downstream chunk processing.
def remove_control_characters(text: str) -> str:
    pattern = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")
    return pattern.sub("", text)


# What it does: Normalizes whitespace by collapsing excessive spaces and repeated blank lines.
# Parameters: text (str) - text that may contain inconsistent spacing from PDF extraction.
# Returns: str - cleaned text with consistent spacing and paragraph breaks.
def normalize_whitespace(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# What it does: Performs full cleaning pipeline for one text string.
# Parameters: text (str) - raw or partially cleaned textbook text.
# Returns: str - final cleaned text ready to be embedded.
def clean_text(text: str) -> str:
    try:
        cleaned = remove_control_characters(text or "")
        return normalize_whitespace(cleaned)
    except Exception as exc:
        raise RuntimeError(f"Failed to clean text content: {exc}") from exc


# What it does: Cleans one LangChain Document while preserving metadata.
# Parameters: doc (Document) - source document containing page_content and metadata.
# Returns: Document - new document with cleaned page_content and same metadata.
def preprocess_document(doc: Document) -> Document:
    try:
        cleaned_content = clean_text(doc.page_content)
        return Document(page_content=cleaned_content, metadata=dict(doc.metadata))
    except Exception as exc:
        raise RuntimeError(f"Failed to preprocess document: {exc}") from exc


# What it does: Cleans a list of documents and drops chunks that are too short to embed meaningfully.
# Parameters: documents (List[Document]) - chunked docs from PDF loader.
# Returns: List[Document] - cleaned non-empty chunks for embedding.
def preprocess_documents(documents: List[Document]) -> List[Document]:
    cleaned_docs: List[Document] = []
    for doc in documents:
        try:
            cleaned_doc = preprocess_document(doc)
            if len(cleaned_doc.page_content) >= _MIN_CHUNK_CHARS:
                cleaned_docs.append(cleaned_doc)
        except Exception:
            # Skip malformed chunks to keep ingestion resilient for large textbook sets.
            continue
    return cleaned_docs
