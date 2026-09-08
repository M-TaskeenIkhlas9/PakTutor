"""
Turn an answer into audio on the server.

The browser's own speech engine is free and instant, so it stays the first choice. But
it is not dependable: Chrome on Linux lists voices it cannot play, some desktops have no
voice at all, and a student then presses Listen and hears nothing. This is the fallback —
the espeak-ng library, which is already on the machine as a shared library, speaks
English, Urdu and Hindi, needs no API key, no network and no daily allowance, and sounds
the same on every device.

It is a plain synthesiser, not a warm human voice. That is the trade: it always works.
"""

from __future__ import annotations

import ctypes
import io
import re
import threading
import wave
from typing import Optional

# espeak-ng constants.
_AUDIO_OUTPUT_SYNCHRONOUS = 2
_CHARS_UTF8 = 1

# Longer than this and the file is too big to be worth sending over mobile data.
MAX_CHARACTERS = 4000

_VOICES = {"english": b"en", "urdu": b"ur", "roman-urdu": b"en", "hindi": b"hi"}

_LIBRARY_NAMES = ("libespeak-ng.so.1", "libespeak-ng.so", "libespeak.so.1")

_lock = threading.Lock()
_library = None
_rate = 22050
_callback = None


# What it does: Opens the speech library once, if this machine has one.
# Parameters: none.
# Returns: bool - True when speech can be produced here.
def available() -> bool:
    global _library, _rate, _callback
    if _library is not None:
        return True
    for name in _LIBRARY_NAMES:
        try:
            library = ctypes.CDLL(name)
        except OSError:
            continue
        rate = library.espeak_Initialize(_AUDIO_OUTPUT_SYNCHRONOUS, 0, None, 0)
        if rate <= 0:
            continue
        _library, _rate = library, rate
        return True
    return False


# What it does: Chooses the espeak voice for a language, falling back to English.
# Parameters: language (str) - "english", "urdu", "roman-urdu" or "hindi".
# Returns: bytes - the voice name espeak knows.
def voice_for(language: str) -> bytes:
    return _VOICES.get((language or "").lower(), b"en")


# What it does: Speaks a passage and returns it as a WAV file.
# Parameters: text (str) - what to say; language (str) - which voice; speed (int) - words
#   per minute, slower than default because this is a lesson.
# Returns: Optional[bytes] - the WAV file, or None when this machine cannot speak.
def to_wav(text: str, language: str = "english", speed: int = 150) -> Optional[bytes]:
    if not available():
        return None

    passage = re.sub(r"\s+", " ", text or "").strip()[:MAX_CHARACTERS]
    if not passage:
        return None

    samples = bytearray()

    # espeak hands the audio back in chunks through this callback rather than returning it.
    prototype = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)

    def collect(wav, count, events):  # noqa: ANN001 - signature is fixed by the library
        if count > 0:
            samples.extend(ctypes.string_at(wav, count * 2))
        return 0

    handler = prototype(collect)

    # The library keeps one global synthesiser, so two requests must not overlap.
    with _lock:
        _library.espeak_SetSynthCallback(handler)
        _library.espeak_SetVoiceByName(voice_for(language))
        _library.espeak_SetParameter(1, int(speed), 0)  # 1 = rate, in words per minute
        encoded = passage.encode("utf-8")
        _library.espeak_Synth(encoded, len(encoded) + 1, 0, 0, 0, _CHARS_UTF8, None, None)
        _library.espeak_Synchronize()

    if not samples:
        return None

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(_rate)
        out.writeframes(bytes(samples))
    return buffer.getvalue()
