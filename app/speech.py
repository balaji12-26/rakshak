"""Voice note -> text.

First choice is Sarvam speech-to-text (good on Telugu). If it fails and a
GROQ_API_KEY exists, Groq's hosted Whisper is tried. The audio is held in
memory for the request only and is never written to disk.

Sarvam REST API, per their docs (docs.sarvam.ai, speech-to-text):
  POST https://api.sarvam.ai/speech-to-text   multipart/form-data
  header  api-subscription-key
  fields  file (required), model=saaras:v4, language_code=unknown (auto-detect)
  reply   {"transcript": "...", "language_code": "te-IN", ...}
  Meant for clips under 30 seconds. OGG/Opus (Telegram voice notes) is accepted.
"""
import logging
import mimetypes

import httpx

from . import config


log = logging.getLogger("rakshak")


class SpeechError(Exception):
    """No speech service could turn the audio into text."""


def _mime(filename: str) -> str:
    """Content type from the file name. Telegram voice notes are OGG."""
    return mimetypes.guess_type(filename)[0] or "audio/ogg"


async def _sarvam(audio: bytes, filename: str) -> str:
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(
            "https://api.sarvam.ai/speech-to-text",
            headers={"api-subscription-key": config.SARVAM_API_KEY},
            files={"file": (filename, audio, _mime(filename))},
            data={"model": "saaras:v4", "language_code": "unknown"},
        )
        r.raise_for_status()
        return (r.json().get("transcript") or "").strip()


async def _groq(audio: bytes, filename: str) -> str:
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
            files={"file": (filename, audio, _mime(filename))},
            data={"model": "whisper-large-v3"},
        )
        r.raise_for_status()
        return (r.json().get("text") or "").strip()


async def transcribe(audio: bytes, filename: str = "voice.ogg") -> str:
    """Return the spoken words as text, or raise SpeechError."""
    errors = []
    if config.SARVAM_API_KEY:
        try:
            text = await _sarvam(audio, filename)
            if text:
                log.info("voice: transcribed by Sarvam")
                return text
            errors.append("Sarvam returned no text")
        except (httpx.HTTPError, ValueError) as e:
            errors.append(f"Sarvam: {e}")
            log.warning("voice: Sarvam failed (%s)", type(e).__name__)
    if config.GROQ_API_KEY:
        try:
            text = await _groq(audio, filename)
            if text:
                log.info("voice: transcribed by Groq")
                return text
            errors.append("Groq returned no text")
        except (httpx.HTTPError, ValueError) as e:
            errors.append(f"Groq: {e}")
            log.warning("voice: Groq failed (%s)", type(e).__name__)
    raise SpeechError("; ".join(errors) or "no SARVAM_API_KEY or GROQ_API_KEY set")
