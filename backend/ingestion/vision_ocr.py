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

# Groq says exactly how long to wait: "Please try again in 3.36s", and sets Retry-After.
# Guessing instead - 20s, then 40s, then 60s - wastes most of a run waiting for a window
# that reopened seconds after the refusal, and then gives up while the key is still good.
_RETRY_IN = re.compile(r"try again in (?:(\d+)m)?([\d.]+)?s", re.IGNORECASE)


class _Refusal:
    """A 429 whose body has already been read, so _wait_for can still see it."""

    def __init__(self, body: str, headers) -> None:
        self._body = body
        self.headers = headers

    def read(self) -> bytes:
        return self._body.encode()


# What it does: Reads how long to wait out of a rate-limit refusal.
# Parameters: exc (urllib.error.HTTPError) - the 429.
# Returns: float - seconds to sleep, at least one and never more than two minutes.
def _wait_for(exc) -> float:
    try:
        body = exc.read().decode()
    except Exception:
        body = ""
    match = _RETRY_IN.search(body)
    if match:
        minutes = float(match.group(1) or 0)
        seconds = float(match.group(2) or 0)
        # Two minutes is plenty for a per-minute limit. A daily one is reported in minutes
        # and the caller decides whether to sit it out, so it is passed through whole.
        total = minutes * 60 + seconds + 0.75
        return total if minutes else min(120.0, max(1.0, total))
    header = (exc.headers or {}).get("retry-after") if getattr(exc, "headers", None) else None
    try:
        return min(120.0, max(1.0, float(header)))
    except (TypeError, ValueError):
        return 20.0


class DailyBudgetSpent(Exception):
    """The free tier's tokens-per-day allowance is gone for now.

    The allowance is a rolling window rather than a midnight reset, so it refills at the
    rate it was spent and the message says when there will be room again. A run that can
    afford to wait should; a person watching one should be told instead.
    """

    def __init__(self, body: str, wait_seconds: float = 0.0) -> None:
        super().__init__(body)
        self.wait_seconds = wait_seconds


# Groq distinguishes the two in the message, and they call for opposite responses: a
# per-minute limit reopens in seconds, the daily one not until tomorrow.
_DAILY_LIMIT = re.compile(r"tokens per day|\bTPD\b", re.IGNORECASE)


class _Truncated(Exception):
    """The model ran out of output budget part way through a page."""

    def __init__(self, partial: str) -> None:
        super().__init__("reply hit the output limit")
        self.partial = partial


_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
# Only these accept images; the list is checked against /v1/models when it changes. As of
# now Qwen is the only one Groq offers, and it is also the app's chat model, so reading
# pages and answering questions draw on the same daily allowance.
VISION_MODELS = ("qwen/qwen3.8-27b",)
_RENDER_WIDTH = 1200
# Groq's free tier enforces 1000 output tokens per minute and refuses a request that asks
# for more before running it — waiting does not help, the request has to be smaller. A
# dense page is therefore read in horizontal bands rather than in one go.
_MAX_OUTPUT_TOKENS = 900
_BANDS_FOR_DENSE_PAGE = 3
# How many times one page may wait out a rate limit before we give up and move on.
_MAX_WAITS = 40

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

# Maths pages need different instructions. A caret is enough for "10^5" in a physics
# problem, but it cannot write a fraction, a radical or a root index, which is most of
# what a maths exercise is made of. Asking for LaTeX gets those back intact, and the
# frontend already renders it.
MATHS_PROMPT = (
    "Transcribe this mathematics textbook page exactly as printed.\n"
    "Rules:\n"
    "- Write every mathematical expression as LaTeX between single $ signs. Use \\frac for "
    "fractions, \\sqrt for roots (\\sqrt[3]{x} for a cube root), ^ for powers and _ for "
    "subscripts.\n"
    "- Keep every exercise heading exactly as printed, for example 'EXERCISE 1.1'.\n"
    "- Keep every question number and every sub-part label, (i) (ii) (iii) or (a) (b) (c), "
    "and put each sub-part on its own line.\n"
    "- Keep option letters A. B. C. D. or (a) (b) (c) (d) as printed.\n"
    "- Where the page shows a figure or a geometric diagram, write [Figure] on its own line "
    "with the caption, and transcribe any labels or measurements printed on it.\n"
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
# Parameters: image_bytes (bytes), model (str), timeout (int); prompt (str) - which
#             instructions to send, defaulting to the general one.
# Returns: str - the transcribed page text.
def _transcribe_bytes(
    image_bytes: bytes, model: str, timeout: int = 240, prompt: Optional[str] = None
) -> str:
    encoded = base64.b64encode(image_bytes).decode()
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": _MAX_OUTPUT_TOKENS,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt or TRANSCRIBE_PROMPT},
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
    choice = body["choices"][0]
    text = str(choice["message"]["content"]).strip()
    if choice.get("finish_reason") == "length":
        # The page did not fit in one reply; the caller reads it in bands instead.
        raise _Truncated(text)
    return text


# What it does: Cuts a page image into overlapping horizontal bands.
# Parameters: image_bytes (bytes), bands (int) - how many strips; overlap (float) - the
#             fraction of a band repeated in the next one, so a line split down the middle
#             appears whole in at least one of them.
# Returns: List[bytes] - JPEG bytes, top to bottom.
def _bands(image_bytes: bytes, bands: int, overlap: float = 0.06) -> list:
    import io

    from PIL import Image

    page = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    width, height = page.size
    step = height / bands
    margin = int(step * overlap)
    strips = []
    for index in range(bands):
        top = max(0, int(index * step) - margin)
        bottom = min(height, int((index + 1) * step) + margin)
        buffer = io.BytesIO()
        page.crop((0, top, width, bottom)).save(buffer, format="JPEG", quality=88)
        strips.append(buffer.getvalue())
    return strips


# What it does: Joins band transcriptions, dropping the lines the overlap repeated.
# Parameters: parts (List[str]) - one transcription per band, top to bottom.
# Returns: str.
def _join_bands(parts: list) -> str:
    lines: list = []
    for part in parts:
        for line in (part or "").splitlines():
            stripped = line.strip()
            # The bands overlap on purpose, so the first lines of one repeat the last lines
            # of the one before. Drop a line that just appeared, but never a blank.
            if stripped and stripped in lines[-6:]:
                continue
            lines.append(stripped)
    return "\n".join(lines).strip()


# What it does: Transcribes one PDF page, in bands when it is too dense to fit in one reply.
# Parameters: pdf_path (Path), page_number (int), attempts (int) - tries per model;
#             prompt (str) - instructions to send, defaulting to the general ones.
# Returns: Optional[str] - transcription, or None when every attempt failed.
def transcribe_page(
    pdf_path: Path, page_number: int, attempts: int = 3, prompt: Optional[str] = None
) -> Optional[str]:
    from backend.routers.pages import render_page_image

    image = render_page_image(pdf_path.name, page_number, _RENDER_WIDTH)
    image_bytes = image.read_bytes()

    for model in VISION_MODELS:
        waits = 0
        attempt = 0
        while attempt < attempts:
            try:
                text = clean_transcription(_transcribe_bytes(image_bytes, model, prompt=prompt))
                if looks_like_commentary(text):
                    # The model narrated instead of transcribing; a retry usually behaves.
                    print("    reply was commentary, retrying", flush=True)
                    attempt += 1
                    continue
                if len(text) >= 40:
                    return text
                return None
            except _Truncated:
                banded = _transcribe_in_bands(image_bytes, model, prompt)
                if banded:
                    return banded
                attempt += 1
                continue
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    body = exc.read().decode(errors="replace")
                    if _DAILY_LIMIT.search(body):
                        raise DailyBudgetSpent(body, _wait_for(_Refusal(body, exc.headers))) from exc
                    exc = _Refusal(body, exc.headers)
                    # A rate limit is a wait, not a fault, so it does not spend an attempt.
                    # The tier reserves the whole output budget up front, which holds this
                    # to about one page a minute however quickly the model replies.
                    waits += 1
                    if waits > _MAX_WAITS:
                        break
                    time.sleep(_wait_for(exc))
                    continue
                if exc.code in (400, 404):
                    break  # try the next model
                attempt += 1
                time.sleep(5)
            except Exception:
                attempt += 1
                time.sleep(5)
    return None


# What it does: Reads a page too dense for one reply, one horizontal band at a time.
# Parameters: image_bytes (bytes), model (str), prompt (Optional[str]).
# Returns: Optional[str] - the joined transcription, or None when a band could not be read.
def _transcribe_in_bands(image_bytes: bytes, model: str, prompt: Optional[str]) -> Optional[str]:
    band_prompt = (prompt or TRANSCRIBE_PROMPT) + (
        "\nThis image is one horizontal strip cut out of a page, so it may begin or end "
        "mid-question. Transcribe what you can see and nothing more. Do not say the strip is "
        "incomplete and do not try to finish a cut-off line."
    )
    print(f"    dense page, reading it in {_BANDS_FOR_DENSE_PAGE} bands", flush=True)
    parts = []
    for index, strip in enumerate(_bands(image_bytes, _BANDS_FOR_DENSE_PAGE)):
        attempt = 0
        band_waits = 0
        while attempt < 8:
            try:
                parts.append(clean_transcription(_transcribe_bytes(strip, model, prompt=band_prompt)))
                break
            except _Truncated as exc:
                # Keep what arrived; a strip that still overflows is rare and partial text
                # beats none.
                parts.append(clean_transcription(exc.partial))
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    # A wait, not a fault - but bounded, so a dead key cannot spin here.
                    band_waits += 1
                    if band_waits > _MAX_WAITS:
                        return None
                    time.sleep(_wait_for(exc))
                    continue
                return None
            except Exception:
                attempt += 1
                time.sleep(5)
        else:
            return None
        if index < _BANDS_FOR_DENSE_PAGE - 1:
            time.sleep(8)
    joined = _join_bands(parts)
    return joined if len(joined) >= 40 else None
