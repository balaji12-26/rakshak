"""Telugu voice for replies, from Sarvam text-to-speech, cached on disk.

How it stays fast: every spoken reply is built from a small fixed set of sentences
(the opening line, nine reasons, a few "do not ..." lines, the 1930 line; see
reply.spoken(), which is shorter than the text reply).
Each sentence is turned into MP3 once and kept in audio_cache/. A reply's audio
is those MP3 pieces joined end to end, which needs no network at all.
At startup all the sentences are generated if missing, so no check ever waits.

Cache keys are a hash of the text plus the voice settings, so the same text is
never generated twice, and changing the voice makes new files instead of
reusing old ones. Only our own reply sentences are stored here. Nothing a
user sent is ever written to this folder.

Sarvam REST API, per their docs (docs.sarvam.ai, text-to-speech):
  POST https://api.sarvam.ai/text-to-speech   JSON, header api-subscription-key
  text, language_code "te-IN", model, speaker, pace (0.5-2.0, 0.8-0.9 = relaxed),
  temperature (lower = steadier), output_audio_codec "mp3", speech_sample_rate
  reply {"audios": ["<base64>"]}
"""
import asyncio
import base64
import hashlib
import logging
import time
from pathlib import Path

import httpx

from . import config, reply

log = logging.getLogger("rakshak")
_locks: dict[str, asyncio.Lock] = {}
_down_until = 0.0          # after a failure, skip Sarvam for a short while so checks do not hang


def enabled() -> bool:
    return bool(config.SARVAM_API_KEY) and config.TTS_ON


def _name(text: str, kind: str) -> str:
    """File name for a piece of text with the current voice settings."""
    settings = f"{config.TTS_MODEL}|{config.TTS_SPEAKER}|{config.TTS_PACE}|"
    return f"{kind}_{hashlib.sha256((settings + text).encode()).hexdigest()[:20]}.mp3"


async def _generate(text: str) -> bytes:
    async with httpx.AsyncClient(timeout=12) as http:
        r = await http.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={"api-subscription-key": config.SARVAM_API_KEY},
            json={"text": text, "language_code": "te-IN", "model": config.TTS_MODEL, "speaker": config.TTS_SPEAKER,
                  "pace": config.TTS_PACE,           # a little slow, for an elderly listener
                  "temperature": 0.4,                # steady and calm rather than expressive
                  "output_audio_codec": "mp3", "speech_sample_rate": 24000},
        )
        r.raise_for_status()
        return base64.b64decode(r.json()["audios"][0])


async def _sentence(text: str) -> Path:
    """MP3 for one sentence: from the cache, or generated once and saved."""
    path = config.TTS_DIR / _name(text, "s")
    if path.exists():
        return path
    async with _locks.setdefault(path.name, asyncio.Lock()):      # two checks never generate the same file
        if not path.exists():
            audio = await _generate(text)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(audio)
            tmp.rename(path)
    return path


async def reply_audio(sentences: list[str]):
    """Path of one MP3 that speaks these sentences in order, or None if it cannot be made.

    None means the caller falls back to the old voice (the browser's own speech).
    """
    global _down_until
    if not enabled() or not sentences:
        return None
    config.TTS_DIR.mkdir(exist_ok=True)
    out = config.TTS_DIR / _name("\n".join(sentences), "r")
    if out.exists():
        return out
    if time.time() < _down_until and not all((config.TTS_DIR / _name(s, "s")).exists() for s in sentences):
        return None
    try:
        parts = await asyncio.gather(*(_sentence(s) for s in sentences))
    except (httpx.HTTPError, KeyError, ValueError, OSError) as e:
        _down_until = time.time() + 60
        log.warning("tts: Sarvam failed (%s), falling back to the browser voice", type(e).__name__)
        return None
    # Sarvam's MP3 is a bare run of frames (no tags), so joining the bytes gives a valid MP3.
    out.write_bytes(b"".join(p.read_bytes() for p in parts))
    return out


async def pregenerate() -> None:
    """At startup: make sure every sentence is in the cache, so no check waits for audio."""
    if not enabled():
        log.info("tts: off (no SARVAM_API_KEY), replies use the browser voice")
        return
    config.TTS_DIR.mkdir(exist_ok=True)
    texts = reply.all_spoken()
    missing = [t for t in texts if not (config.TTS_DIR / _name(t, "s")).exists()]
    t0 = time.perf_counter()
    gate = asyncio.Semaphore(4)

    async def one(text: str) -> bool:
        async with gate:
            try:
                await _sentence(text)
                return True
            except Exception as e:
                log.warning("tts: could not pre-generate a sentence (%s)", type(e).__name__)
                return False

    made = sum(await asyncio.gather(*(one(t) for t in missing)))
    log.info("tts: %d of %d sentences ready, voice %s (generated %d in %.1f s)",
             len(texts) - len(missing) + made, len(texts), config.TTS_SPEAKER, made, time.perf_counter() - t0)
