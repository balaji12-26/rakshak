"""The one pipeline that both the Telegram bot and the web page use.

  input -> text -> mask PII -> LLM extracts signs (strict JSON) -> Python scores
        -> build reply -> log -> (the bot alerts the guardian if high)

Entry points, one per kind of input:
  check_text(text)        a typed or forwarded message
  check_image(bytes)      a photo or screenshot, read and judged by the LLM's vision in one call
  check_voice(bytes)      a voice note, turned into text by Sarvam or Groq
  check_answers([bool])   the four yes/no questions, scored with no LLM at all

Each returns the same dict, which is also the JSON the web page gets:
  {risk, score, signs:[{code,label,evidence}], masked_text, reply_te, reply_en, audio_url, ms}
plus id, ts, source and engine for the page's detail panel, and audio_intro_url.

Audio: audio_url is the Telugu reply spoken by Sarvam text-to-speech (cached, see tts.py).
If you have put your own recording in /audio (high.mp3, medium.mp3, low.mp3), it is used
for the opening line: audio_intro_url points to it and audio_url speaks the rest.
If Sarvam is unavailable audio_url is null and the page uses the browser's own voice.
"""
import logging
import time

from . import keywords, llm, reply, speech, store, tts
from .masking import mask
from .signs import ALREADY, HAPPENED, KNOWN, QUESTIONS, SIGNS, by_weight, verdict


log = logging.getLogger("rakshak")


class InputError(Exception):
    """The input could not be turned into text. The message is fit to show the user."""


async def _finish(masked_text: str, found: dict[str, str], engine: str, source: str, t0: float) -> dict:
    """Decide the result, build the reply and its audio, log it, remember it as the latest check.

    "risk" is the result type: high, medium or low for a scored check, or
      act_now  the person says it already happened: six steps, never a low or medium verdict
      none     nothing to check (a greeting or a question): a short help message
    """
    codes = by_weight(found)
    total, risk = verdict(found)
    happened = [w for w in found.get(ALREADY, "").split(",") if w in HAPPENED]
    own = None
    if risk == "act_now":
        reply_te, reply_en = reply.act_now()
        spoken = await tts.reply_audio(reply.ACT_NOW_SPOKEN)
    elif risk == "none":
        reply_te, reply_en = reply.HELP
        spoken = None
    else:
        known = KNOWN in found                                    # reads like family or a known person
        te, en = reply.sentences(risk, codes, known)
        reply_te, reply_en = " ".join(te), " ".join(en)
        own = reply.audio_file(risk)                              # your own recording of the opening line, if any
        say = reply.spoken(risk, codes, known)                    # shorter than the text, for listening
        spoken = await tts.reply_audio(say[1:] if own else say)   # joined from cached sentences: no waiting
    ms = int((time.perf_counter() - t0) * 1000)
    check_id, ts = store.log_check(risk, codes, ms)          # disk: ts, result type, codes, ms only
    result = {
        "id": check_id, "ts": ts, "source": source, "engine": engine,
        "risk": risk, "score": total,
        "signs": [{"code": c, "label": SIGNS[c][1], "evidence": found[c]} for c in codes],
        "what_happened": [{"code": w, "label": HAPPENED[w]} for w in happened],
        "masked_text": masked_text,
        "reply_te": reply_te, "reply_en": reply_en,
        "audio_url": f"/tts/{spoken.name}" if spoken else None,
        "audio_intro_url": f"/audio/{own.name}" if own else None,
        "ms": ms,
    }
    store.set_latest(result)                                 # memory only
    # Log line: no text, no names. Same facts as the SQLite row, plus where it came from.
    log.info("check: %s, %d ms (%s, %s, signs %s)", risk, ms, source, engine, "".join(codes) or "none")
    return result


async def _from_text(text: str, source: str, t0: float) -> dict:
    text = (text or "").strip()
    if not text:
        raise InputError("There was no text to check.")
    masked = mask(text)                                      # before any LLM call
    try:
        found, engine = await llm.extract_signs(masked), "llm"
    except llm.LLMError:
        found, engine = keywords.match(masked), "keywords"   # fallback
        log.warning("check: LLM unavailable, used the keyword matcher")
    return await _finish(masked, found, engine, source, t0)


async def check_text(text: str, source: str = "web") -> dict:
    return await _from_text(text, source, time.perf_counter())


async def check_image(image: bytes, media_type: str = "image/jpeg", source: str = "web") -> dict:
    """A photo or screenshot: one vision call reads the text and reports the signs."""
    t0 = time.perf_counter()
    try:
        text, found = await llm.read_image_signs(image, media_type)
    except llm.LLMError as e:
        raise InputError(f"Could not read the picture ({e}). Please type the message or use the four questions.")
    if not text:
        raise InputError("No readable text was found in the picture.")
    # The picture could not be masked before the call, so mask what came back.
    return await _finish(mask(text), {code: mask(quote) for code, quote in found.items()}, "llm", source, t0)


async def check_voice(audio: bytes, filename: str = "voice.ogg", source: str = "telegram") -> dict:
    t0 = time.perf_counter()
    try:
        text = await speech.transcribe(audio, filename)
    except speech.SpeechError as e:
        raise InputError(f"Could not understand the voice note ({e}). Please type the message or use the four questions.")
    return await _from_text(text, source, t0)


async def check_answers(answers: list[bool], source: str = "web") -> dict:
    """Four yes/no answers -> signs A, C, B, E. No LLM, no network."""
    t0 = time.perf_counter()
    if len(answers) != len(QUESTIONS):
        raise InputError("Please answer all four questions.")
    found, lines = {}, []
    for (code, question, _), yes in zip(QUESTIONS, answers):
        lines.append(f"{question} {'Yes' if yes else 'No'}")
        if yes:
            found[code] = "Answered yes"
    return await _finish("\n".join(lines), found, "questions", source, t0)
