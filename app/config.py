"""Settings.

Every secret comes from the .env file in the project root (copy .env.example).
Nothing here is required: a missing key only switches that feature off.
  no ANTHROPIC_API_KEY   -> sign extraction uses the keyword matcher, photos cannot be read
  no SARVAM_API_KEY      -> voice notes try Groq, else are refused
  no TELEGRAM_BOT_TOKEN  -> only the web page and API run
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")
SARVAM_API_KEY = _get("SARVAM_API_KEY")
GROQ_API_KEY = _get("GROQ_API_KEY")
TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN")

# Who gets the guardian alert for checks made on the web page (the page has no Telegram identity).
# A Telegram chat id: send /whoami to the bot from that account to see it.
# Empty = use the most recently linked guardian.
DEMO_GUARDIAN_CHAT_ID = _get("RAKSHAK_DEMO_GUARDIAN_CHAT_ID")

# Model that reads screenshots and extracts warning signs.
MODEL = _get("RAKSHAK_MODEL", "claude-opus-5-5")
LLM_ENABLED = bool(ANTHROPIC_API_KEY)

DB_PATH = Path(_get("RAKSHAK_DB") or ROOT / "rakshak.db")   # log of timestamp, risk, sign codes, ms (tests point this elsewhere)
# Telugu voice for replies (Sarvam text-to-speech). See app/tts.py.
TTS_ON = _get("RAKSHAK_TTS", "on").lower() != "off"
TTS_MODEL = _get("RAKSHAK_TTS_MODEL", "bulbul:v4-flash")
TTS_SPEAKER = _get("RAKSHAK_TTS_SPEAKER", "kavitha_te_conversation")
TTS_PACE = float(_get("RAKSHAK_TTS_PACE", "0.9"))        # 1.0 is normal speed; 0.8-0.9 is relaxed
TTS_DIR = ROOT / "audio_cache"     # generated reply audio, keyed by a hash of the text and voice

AUDIO_DIR = ROOT / "audio"         # optional pre-recorded replies: high.mp3, medium.mp3, low.mp3 (or .ogg)
PAGE = ROOT / "index.html"
