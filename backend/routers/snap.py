"""
Answering a photograph of a question.

The hardest part of asking for help is saying what you are stuck on. A student weak at maths
does not know she is stuck on negative exponents; she knows question 2 looks like nonsense.
Every phrasing we can teach the app to understand still asks her to phrase something.

So let her skip it. She points her phone at the page, and the same vision model that reads
our textbooks reads her photo. What comes back is the question in text, which the ordinary
pipeline can answer as if she had typed it perfectly.
"""

import re
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

router = APIRouter()

# Phones take large photographs and the model does not need them; this is plenty to read a
# textbook page from, and keeps the upload quick on a slow connection.
_MAX_UPLOAD_BYTES = 12 * 1024 * 1024
_SEND_WIDTH = 1400

_ALLOWED = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}

_READ_PHOTO = (
    "This is a photograph of a page from a Pakistani school textbook, grade 9 or 10, taken "
    "by a student on her phone. It may be at an angle, shadowed or slightly blurred.\n"
    "Transcribe the questions printed on it, exactly as printed.\n"
    "Rules:\n"
    "- Write mathematics as LaTeX between single $ signs: \\frac for fractions, \\sqrt for "
    "roots, ^ for powers, _ for subscripts.\n"
    "- Keep every question number and every sub-part label, (i) (ii) (iii) or (a) (b) (c), "
    "each on its own line.\n"
    "- Keep the exercise heading if one is visible, such as 'EXERCISE 1.1'.\n"
    "- If the student has marked, circled or underlined one question, put the line "
    "'MARKED: <that question's number>' at the very top.\n"
    "- Do not solve anything. Do not add commentary.\n"
    "Reply with the transcription and nothing else. If the photo is too blurred to read, "
    "reply with exactly: UNREADABLE"
)

_MARKED = re.compile(r"(?im)^\s*MARKED:\s*(.+?)\s*$")


class SnapResponse(BaseModel):
    """What we read off the photograph, before anything is answered."""

    transcript: str
    marked: Optional[str] = None
    questions: List[str] = []


# What it does: Shrinks a phone photo to the width the model reads from.
# Parameters: raw (bytes) - the uploaded file.
# Returns: bytes - JPEG bytes.
def _prepare(raw: bytes) -> bytes:
    import io

    from PIL import Image, ImageOps

    try:
        image = Image.open(io.BytesIO(raw))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="That file is not an image we can read.") from exc

    # Phones record orientation in EXIF rather than rotating the pixels; without this a
    # photo taken in portrait arrives on its side and the model reads nothing.
    image = ImageOps.exif_transpose(image).convert("RGB")
    if image.width > _SEND_WIDTH:
        height = round(image.height * _SEND_WIDTH / image.width)
        image = image.resize((_SEND_WIDTH, height), Image.LANCZOS)

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=88, optimize=True)
    return buffer.getvalue()


# What it does: Splits a transcription into the separate questions it holds.
# Parameters: text (str) - the transcribed page.
# Returns: List[str] - one entry per numbered question, in order.
def split_questions(text: str) -> List[str]:
    questions: List[str] = []
    current: List[str] = []
    for line in (text or "").splitlines():
        if re.match(r"^\s*\d{1,2}\s*[.)]\s+\S", line):
            if current:
                questions.append("\n".join(current).strip())
            current = [line.strip()]
        elif current:
            current.append(line.strip())
    if current:
        questions.append("\n".join(current).strip())
    return [q for q in questions if len(q) > 4]


# What it does: Reads a photographed page and returns the questions printed on it.
# Parameters: photo (UploadFile) - the image; subject (str) - the tab the student is on.
# Returns: SnapResponse - the transcription, which question was marked, and the split list.
@router.post("/read", response_model=SnapResponse)
async def post_read(photo: UploadFile = File(...), subject: str = Form("mathematics")) -> SnapResponse:
    if photo.content_type and photo.content_type.lower() not in _ALLOWED:
        raise HTTPException(
            status_code=415,
            detail="Send a photo — JPEG, PNG or WebP. Other file types cannot be read.",
        )

    raw = await photo.read()
    if not raw:
        raise HTTPException(status_code=400, detail="That photo arrived empty. Try taking it again.")
    if len(raw) > _MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="That photo is too large. Most phones can send a smaller one from the gallery.",
        )

    from backend.ingestion.vision_ocr import VISION_MODELS, _transcribe_bytes, clean_transcription

    prepared = _prepare(raw)
    text = ""
    errors = []
    for model in VISION_MODELS:
        try:
            text = clean_transcription(_transcribe_bytes(prepared, model, prompt=_READ_PHOTO))
            if text:
                break
        except Exception as exc:  # a retired model, a rate limit, a timeout
            errors.append(f"{model}: {exc}")
            continue

    if not text or text.strip().upper().startswith("UNREADABLE"):
        raise HTTPException(
            status_code=422,
            detail=(
                "That photo could not be read. Hold the phone straight above the page, get "
                "the whole question in the frame, and make sure the page is well lit."
            ),
        )

    marked = None
    match = _MARKED.search(text)
    if match:
        marked = match.group(1).strip()
        text = _MARKED.sub("", text).strip()

    return SnapResponse(transcript=text, marked=marked, questions=split_questions(text))
