"""Live checks that need real keys: a screenshot and a Telugu voice clip.

    .venv/bin/python tests/live_check.py

  screenshot  tests/fixtures/scam_sms.png     -> LLM vision -> full pipeline
  voice       tests/fixtures/telugu_scam.wav  -> Sarvam, then Groq, each tried on its own
The voice clip is a computer voice saying, in Telugu: "I am speaking from the bank.
Your account will be blocked. Tell me your OTP now."
"""
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("RAKSHAK_DB", os.path.join(tempfile.gettempdir(), "rakshak_test.db"))
os.environ["RAKSHAK_TTS"] = "off"        # test scripts never call Sarvam text-to-speech
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config, pipeline, speech  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def show(result: dict) -> None:
    keep = ("risk", "score", "engine", "ms", "signs", "masked_text", "reply_en")
    print(json.dumps({k: result[k] for k in keep}, ensure_ascii=False, indent=2))


async def main() -> None:
    print("== screenshot through the pipeline")
    try:
        show(await pipeline.check_image((FIX / "scam_sms.png").read_bytes(), "image/png", source="test"))
    except pipeline.InputError as e:
        print("FAILED:", e)

    audio = (FIX / "telugu_scam.wav").read_bytes()
    for name, key, call in (("Sarvam", config.SARVAM_API_KEY, speech._sarvam), ("Groq", config.GROQ_API_KEY, speech._groq)):
        print(f"\n== voice: {name} on its own")
        if not key:
            print("skipped: no key")
            continue
        t = time.perf_counter()
        try:
            print(repr(await call(audio, "telugu_scam.wav")), f"({(time.perf_counter() - t) * 1000:.0f} ms)")
        except Exception as e:
            print("FAILED:", type(e).__name__, e)

    print("\n== voice through the pipeline (Sarvam first, Groq as fallback)")
    try:
        show(await pipeline.check_voice(audio, "telugu_scam.wav", source="test"))
    except pipeline.InputError as e:
        print("FAILED:", e)


if __name__ == "__main__":
    asyncio.run(main())
