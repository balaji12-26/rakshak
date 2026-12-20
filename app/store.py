"""Storage, kept as small as the privacy promise.

On disk (SQLite, rakshak.db):
  checks     timestamp, risk, sign codes, ms. Nothing else. No text, no audio.
  guardians  which Telegram chat to alert for which user (two chat ids and when they were linked).
In memory only:
  the latest check, including its masked text, so the web page can show it.
  It is gone when the app stops.
"""
import sqlite3
import time

from . import config

_latest = None  # full result of the most recent check


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(config.DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY, ts TEXT, risk TEXT, codes TEXT, ms INTEGER)")
    con.execute("CREATE TABLE IF NOT EXISTS guardians (user_id INTEGER PRIMARY KEY, guardian_chat_id INTEGER)")
    if "linked_at" not in [row[1] for row in con.execute("PRAGMA table_info(guardians)")]:
        con.execute("ALTER TABLE guardians ADD COLUMN linked_at TEXT")      # added later: when the link was made
    return con


def log_check(risk: str, codes: list[str], ms: int) -> tuple[int, str]:
    """Write one log row. Returns (row id, timestamp)."""
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    with _db() as con:
        cur = con.execute("INSERT INTO checks (ts, risk, codes, ms) VALUES (?, ?, ?, ?)", (ts, risk, ",".join(codes), ms))
        return cur.lastrowid, ts


def set_latest(result: dict) -> None:
    global _latest
    _latest = result


def get_latest():
    return _latest


def set_guardian(user_id: int, guardian_chat_id: int) -> None:
    with _db() as con:
        con.execute("INSERT OR REPLACE INTO guardians (user_id, guardian_chat_id, linked_at) VALUES (?, ?, ?)",
                    (user_id, guardian_chat_id, time.strftime("%Y-%m-%d %H:%M:%S")))


def get_guardian(user_id: int):
    with _db() as con:
        row = con.execute("SELECT guardian_chat_id FROM guardians WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def latest_guardian():
    """Chat id of the most recently linked guardian, or None. Used for web page demo alerts."""
    with _db() as con:
        row = con.execute("SELECT guardian_chat_id FROM guardians ORDER BY linked_at DESC, rowid DESC LIMIT 1").fetchone()
    return row[0] if row else None
