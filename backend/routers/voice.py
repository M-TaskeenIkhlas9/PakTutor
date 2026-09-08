"""
Voice: transcribing what a student says, and speaking an answer back.

Speaking on the server is the fallback for devices whose browser cannot speak — Chrome
on Linux in particular lists voices it will not play.
"""

from typing import Literal

from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from backend.voice.transcriber import transcribe_audio

router = APIRouter()


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=6000)
    language: Literal["english", "urdu", "roman-urdu", "hindi"] = "english"


# What it does: Speaks an answer on the server, for devices whose browser cannot.
# Parameters: payload (SpeakRequest) - the passage and which voice to use.
# Returns: Response - a WAV file the page can play, or 503 when this machine has no voice.
@router.post("/speak")
def post_speak(payload: SpeakRequest) -> Response:
    from backend.voice.synth import available, to_wav

    if not available():
        raise HTTPException(
            status_code=503,
            detail=(
                "This server has no speech voice installed, so reading aloud has to come "
                "from the browser. On Debian or Ubuntu: sudo apt install espeak-ng."
            ),
        )

    audio = to_wav(payload.text, payload.language)
    if not audio:
        raise HTTPException(status_code=500, detail="The passage could not be spoken.")

    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"Cache-Control": "public, max-age=3600"},
    )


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
