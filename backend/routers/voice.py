"""
Voice transcription endpoint using multipart audio upload.
"""

from typing import Literal

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from backend.voice.transcriber import transcribe_audio

router = APIRouter()


class VoiceTranscribeResponse(BaseModel):
    transcript: str
    language_detected: Literal["urdu", "english"]


# What it does: Accepts an audio file and returns Whisper transcript plus Urdu/English detection.
# Parameters: audio (UploadFile) - multipart file field from the client (mp3/wav/webm).
# Returns: VoiceTranscribeResponse - transcript string and normalized language label.
@router.post("/transcribe", response_model=VoiceTranscribeResponse)
async def post_transcribe(audio: UploadFile = File(...)) -> VoiceTranscribeResponse:
    try:
        raw = await audio.read()
        filename = audio.filename or "audio.webm"
        result = transcribe_audio(raw, filename, content_type=audio.content_type)
        lang_raw = result.get("language_detected", "english")
        language_detected: Literal["urdu", "english"] = (
            "urdu" if lang_raw == "urdu" else "english"
        )
        return VoiceTranscribeResponse(
            transcript=result.get("transcript", ""),
            language_detected=language_detected,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to transcribe audio: {exc}",
        ) from exc
