"""Guardian alerts: one short Telegram message when a check is high risk.

The alert carries the risk level, the signs found and the time. Never the message text.
It is sent for a high-risk check, and for an ACT NOW result, where it is labelled
"money may already be lost".

Who gets it:
  a Telegram check   the guardian that user linked with /guardian
  a web page check   the page has no Telegram identity, so a demo guardian is used:
                     RAKSHAK_DEMO_GUARDIAN_CHAT_ID from .env, or if that is empty,
                     the most recently linked guardian. These alerts start with "Demo:".

Each function returns a small status dict that is put on the result as "guardian_alert",
so the web page can say truthfully whether a family member was alerted:
  {"sent": True,  "time": "..."}                   the alert was delivered to Telegram
  {"sent": False, "reason": "none"}                nobody is linked or configured
  {"sent": False, "reason": "failed"}              someone is configured but sending failed
"""
import logging
import time

from . import config, store

log = logging.getLogger("rakshak")
_bot = None            # the running Telegram bot, set by main.py at startup


def set_bot(bot) -> None:
    global _bot
    _bot = bot


def bot_running() -> bool:
    return _bot is not None


ALERT_ON = ("high", "act_now")      # result types that alert the guardian


def _text(result: dict, who: str, demo: bool) -> str:
    signs = "\n".join(f"- {s['label']}" for s in result["signs"]) or "- (none listed)"
    if result["risk"] == "act_now":
        what = "\n".join(f"- {w['label']}" for w in result.get("what_happened") or []) or "- (not stated)"
        return (f"{'Demo: ' if demo else ''}Rakshak alert: ACT NOW, money may already be lost\n"
                f"{who} says it has already happened.\nTime: {result['ts']}\nWhat happened:\n{what}\n\n"
                f"Please call them now and help them call 1930 and their bank.")
    return (f"{'Demo: ' if demo else ''}Rakshak alert: HIGH RISK\n{who} just checked something that looks like a scam.\n"
            f"Time: {result['ts']}\nSigns found:\n{signs}\n\nPlease call them now.")


async def _send(chat_id, result: dict, who: str, demo: bool) -> dict:
    if not chat_id or _bot is None:
        return {"sent": False, "reason": "none"}
    try:
        await _bot.send_message(chat_id, _text(result, who, demo))
    except Exception as e:                      # the guardian blocked the bot, a wrong chat id, no network
        log.warning("alert: could not send the guardian alert (%s)", type(e).__name__)
        return {"sent": False, "reason": "failed"}
    log.info("alert: guardian alert sent%s", " (demo)" if demo else "")
    return {"sent": True, "time": time.strftime("%H:%M")}


async def for_telegram_user(user_id: int, name: str, result: dict) -> dict:
    """High-risk check made in Telegram: alert the guardian this user linked."""
    return await _send(store.get_guardian(user_id), result, name or "Your family member", demo=False)


async def for_web_check(result: dict) -> dict:
    """High-risk check made on the web page: alert the demo guardian."""
    chat_id = config.DEMO_GUARDIAN_CHAT_ID or store.latest_guardian()
    return await _send(chat_id, result, "Someone using the Rakshak web page", demo=True)
