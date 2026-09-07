"""
Transcribe uploaded audio with Whisper, preferring Groq (free tier) over OpenAI.

Groq hosts whisper-large-v3, which is both stronger on Urdu than whisper-1 and covered
by the GROQ_API_KEY the rest of the app already uses. OpenAI is kept as a fallback so an
existing OPENAI_API_KEY still works.
"""

import io
import os
from pathlib import Path
from typing import Dict, Optional

from dotenv import load_dotenv
from openai import OpenAI

_backend_dir = Path(__file__).resolve().parent.parent
load_dotenv(_backend_dir / ".env")

_ALLOWED_SUFFIXES = {".mp3", ".wav", ".webm", ".m4a", ".ogg", ".mp4", ".mpga", ".flac"}
_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
_GROQ_WHISPER_MODEL = "whisper-large-v3"
_OPENAI_WHISPER_MODEL = "whisper-1"
_PLACEHOLDER_MARKERS = ("your_", "sk-xxx", "changeme", "replace")


# What it does: Validates the uploaded audio filename extension against supported formats.
# Parameters: filename (str) - original client-provided audio filename.
# Returns: None.
def validate_audio_filename(filename: str) -> None:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in _ALLOWED_SUFFIXES:
        raise ValueError(
            "Unsupported audio format. Supported: " + ", ".join(sorted(_ALLOWED_SUFFIXES))
        )


# What it does: Reads an API key and treats placeholder values from .env.example as missing.
# Parameters: name (str) - environment variable name.
# Returns: str - usable key, or "" when unset or still a placeholder.
def _real_key(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or any(marker in value.lower() for marker in _PLACEHOLDER_MARKERS):
        return ""
    return value


# What it does: Chooses the transcription provider available in this environment.
# Parameters: None.
# Returns: tuple[OpenAI, str] - configured client and the Whisper model id to call.
def build_transcription_client() -> tuple:
    groq_key = _real_key("GROQ_API_KEY")
    if groq_key:
        return OpenAI(api_key=groq_key, base_url=_GROQ_BASE_URL), _GROQ_WHISPER_MODEL

    openai_key = _real_key("OPENAI_API_KEY")
    if openai_key:
        return OpenAI(api_key=openai_key), _OPENAI_WHISPER_MODEL

    raise RuntimeError(
        "No transcription key found. Set GROQ_API_KEY (free, includes whisper-large-v3) "
        "or OPENAI_API_KEY in backend/.env."
    )


# What it does: Creates an OpenAI client (kept for backward compatibility with older imports).
# Parameters: None.
# Returns: OpenAI - API client instance.
def build_openai_client() -> OpenAI:
    client, _ = build_transcription_client()
    return client


# What it does: Normalizes a Whisper language code into the UI's urdu/english/unknown label.
# Parameters: language (str) - raw language code or name from the API.
# Returns: str - "urdu", "english", or "unknown".
def normalize_language(language: str) -> str:
    value = (language or "").lower()
    if value.startswith("ur") or "urdu" in value:
        return "urdu"
    if value.startswith("en") or "english" in value:
        return "english"
    return "unknown"


# What it does: Transcribes audio bytes with Whisper and returns transcript plus detected language.
# Parameters: audio_bytes (bytes), filename (str), content_type (Optional[str]) - uploaded audio payload.
# Returns: Dict[str, str] - transcript text and normalized language label (urdu/english/unknown).
def transcribe_audio(audio_bytes: bytes, filename: str, content_type: Optional[str] = None) -> Dict[str, str]:
    if not audio_bytes:
        raise ValueError("Audio file is empty.")

    validate_audio_filename(filename)
    client, model = build_transcription_client()

    try:
        audio_file = io.BytesIO(audio_bytes)
        audio_file.name = filename

        result = client.audio.transcriptions.create(
            model=model,
            file=audio_file,
            response_format="verbose_json",
        )
        transcript = (getattr(result, "text", "") or "").strip()
        language = getattr(result, "language", "") or ""
        return {
            "transcript": transcript,
            "language_detected": normalize_language(language),
            "model_used": model,
        }
    except Exception as exc:
        raise RuntimeError(f"Failed to transcribe audio with {model}: {exc}") from exc
