"""
Re-read exercise pages with a vision model.

Tesseract loses exactly what a numericals page depends on: superscripts, so "469.3 x 10^5 m"
becomes "469.3 x 10°m" and the problem cannot be solved. Groq's Qwen models accept images on
the same free key, and transcribe those pages cleanly.

This runs offline over a handful of pages per book, not per request, so answering stays fast
and free.
"""

import base64
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from backend.rag.llm import strip_reasoning

_backend_dir = Path(__file__).resolve().parent.parent
load_dotenv(_backend_dir / ".env")

_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
# Only these accept images; the list is checked against /v1/models when it changes.
VISION_MODELS = ("qwen/qwen3.8-27b", "qwen/qwen3.6-27b")
_RENDER_WIDTH = 1200

# Lines where the model talks about transcribing rather than transcribing.
_META_LINE = re.compile(
    r"(?i)^\s*(?:\*\*)?(?:step\s*\d|okay|sure|here (?:is|are)|i (?:will|'ll)|now i|first,|"
    r"transcription|header:|note:|end of (?:page|transcription)|as requested|let me)\b"
)
_META_ANYWHERE = re.compile(r"(?i)\btranscrib(?:e|ing|ed|tion)\b|\*\*step\s*\d")


# What it does: Removes a model's commentary so only the page text is kept.
# Parameters: text (str) - the model's reply.
# Returns: str - the transcription alone.
def clean_transcription(text: str) -> str:
    body = strip_reasoning(str(text or ""))
    body = re.sub(r"^\s*```[a-z]*\s*|\s*```\s*$", "", body.strip())
    kept = [line for line in body.split("\n") if not _META_LINE.match(line)]
    return "\n".join(kept).strip()


# What it does: True when a reply is the model describing its work rather than the page.
# Parameters: text (str).
# Returns: bool.
def looks_like_commentary(text: str) -> bool:
    return bool(_META_ANYWHERE.search(text or ""))


TRANSCRIBE_PROMPT = (
    "Transcribe this school textbook page exactly as printed.\n"
    "Rules:\n"
    "- Keep every question number and sub-part label (1., 2., a., b., i., ii.).\n"
    "- Write powers with a caret, for example 10^5 or 10^-10, never as a degree sign.\n"
    "- Keep units exactly as printed (mm, m, s, N, kg).\n"
    "- Keep option letters A. B. C. D. or (a) (b) (c) (d) as printed.\n"
    "- Do not solve anything, do not add commentary, do not summarise.\n"
    "- Do not describe what you are doing, do not write steps, headers or notes about the "
    "transcription, and do not wrap the text in code fences.\n"
    "Reply with the page text and nothing else."
)


# What it does: Reads the Groq key, failing loudly when it is missing.
# Parameters: None.
# Returns: str.
def _api_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY is missing in backend/.env")
    return key


# What it does: Sends one page image to a vision model and returns the transcription.
# Parameters: image_bytes (bytes), model (str), timeout (int).
# Returns: str - the transcribed page text.
def _transcribe_bytes(image_bytes: bytes, model: str, timeout: int = 240) -> str:
    encoded = base64.b64encode(image_bytes).decode()
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 3000,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": TRANSCRIBE_PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}},
                ],
            }
        ],
    }
    request = urllib.request.Request(
        _ENDPOINT,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {_api_key()}",
            "Content-Type": "application/json",
            "User-Agent": "PakTutor/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = json.load(response)
    return str(body["choices"][0]["message"]["content"]).strip()


# What it does: Transcribes one PDF page, retrying on rate limits and falling back a model.
# Parameters: pdf_path (Path), page_number (int), attempts (int).
# Returns: Optional[str] - transcription, or None when every attempt failed.
def transcribe_page(pdf_path: Path, page_number: int, attempts: int = 3) -> Optional[str]:
    from backend.routers.pages import render_page_image

    image = render_page_image(pdf_path.name, page_number, _RENDER_WIDTH)
    image_bytes = image.read_bytes()

    for model in VISION_MODELS:
        for attempt in range(attempts):
            try:
                text = clean_transcription(_transcribe_bytes(image_bytes, model))
                if looks_like_commentary(text):
                    # The model narrated instead of transcribing; a retry usually behaves.
                    print("    reply was commentary, retrying", flush=True)
                    continue
                if len(text) >= 40:
                    return text
                return None
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    # Free tier: wait out the window rather than dropping the page.
                    wait = 20 * (attempt + 1)
                    print(f"    rate limited, waiting {wait}s", flush=True)
                    time.sleep(wait)
                    continue
                if exc.code in (400, 404):
                    break  # try the next model
                time.sleep(5)
            except Exception:
                time.sleep(5)
    return None
