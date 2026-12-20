"""Telegram bot (long polling). Runs inside the FastAPI app, no webhook needed.

What a user can send:
  a text or forwarded message     -> checked
  a photo or screenshot           -> read with the LLM's vision, then checked
  a voice note                    -> speech-to-text, then checked
  /check                          -> four yes/no buttons, scored with no LLM
  /guardian                       -> makes a link; whoever opens it and presses
                                     Start becomes this user's guardian
  /whoami                         -> replies with this chat's id (for the demo guardian setting)

On a high-risk result the guardian gets the risk level, the signs found and
the time. They never get the message text.
"""
import logging
import secrets

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from . import alerts, config, pipeline, store
from .signs import QUESTIONS

log = logging.getLogger("rakshak")     # short lines only: never message text, names or ids

# Guardian invites waiting to be accepted: token -> (user id, user's first name). Memory only.
_invites: dict[str, tuple[int, str]] = {}

WELCOME = ("నమస్తే. మీకు వచ్చిన మెసేజ్, స్క్రీన్‌షాట్ లేదా వాయిస్ నోట్ ఇక్కడ పంపండి. నేను చూసి చెబుతాను.\n\n"
           "Send me the message, screenshot or voice note you got. I will take a look.\n"
           "/check  answer four yes/no questions\n"
           "/guardian  add a family member who gets an alert on high risk\n"
           "/whoami  show this chat's id")


async def _send_result(update: Update, context: ContextTypes.DEFAULT_TYPE, result: dict) -> None:
    """Send the reply as text, then as Telugu audio, then the guardian alert on high risk."""
    chat = update.effective_chat
    await chat.send_message(f"{result['reply_te']}\n\n{result['reply_en']}")
    # The same audio the web page plays: your own recording of the opening line (if any), then the spoken reply.
    for url, folder in ((result.get("audio_intro_url"), config.AUDIO_DIR), (result.get("audio_url"), config.TTS_DIR)):
        if not url:
            continue
        try:
            with open(folder / url.rsplit("/", 1)[-1], "rb") as f:
                await chat.send_audio(f, title="Rakshak", filename="rakshak.mp3")
        except Exception as e:
            log.warning("telegram: could not send audio (%s)", type(e).__name__)
    if result["risk"] in alerts.ALERT_ON:
        # Stored on the result so the web page can show whether a family member was alerted.
        result["guardian_alert"] = await alerts.for_telegram_user(
            update.effective_user.id, update.effective_user.first_name, result)


async def _run(update: Update, context: ContextTypes.DEFAULT_TYPE, job) -> None:
    """Run one check and send the outcome, with a friendly message on bad input."""
    try:
        result = await job
    except pipeline.InputError as e:
        log.info("telegram: could not check that input")
        await update.effective_chat.send_message(str(e))
        return
    await _send_result(update, context, result)


# ---- commands -------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/start. With a g_<token> payload this is a guardian accepting an invite."""
    arg = context.args[0] if context.args else ""
    if arg.startswith("g_") and arg[2:] in _invites:
        user_id, name = _invites.pop(arg[2:])
        store.set_guardian(user_id, update.effective_chat.id)
        log.info("telegram: guardian linked")
        await update.message.reply_text(f"You are now the guardian for {name}. You will get an alert if they check something high risk.")
        await context.bot.send_message(user_id, f"{update.effective_user.first_name or 'Your guardian'} is now linked as your guardian.")
        return
    log.info("telegram: /start received")
    await update.message.reply_text(WELCOME)


async def guardian(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/guardian. Make a one-time link for the second person to open."""
    token = secrets.token_urlsafe(8)
    _invites[token] = (update.effective_user.id, update.effective_user.first_name or "your family member")
    link = f"https://t.me/{context.bot.username}?start=g_{token}"
    log.info("telegram: /guardian link created")
    await update.message.reply_text(f"Send this link to your family member. When they open it and press Start, they are linked:\n{link}")


async def whoami(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/whoami. Reply with this chat's id, for RAKSHAK_DEMO_GUARDIAN_CHAT_ID in .env."""
    log.info("telegram: /whoami received")
    await update.message.reply_text(
        f"Your chat id is {update.effective_chat.id}\n"
        f"To get web page demo alerts here, put this in .env and restart:\n"
        f"RAKSHAK_DEMO_GUARDIAN_CHAT_ID={update.effective_chat.id}")


def _question(i: int) -> tuple[str, InlineKeyboardMarkup]:
    _, en, te = QUESTIONS[i]
    buttons = [[InlineKeyboardButton("అవును / Yes", callback_data=f"q:{i}:1"),
                InlineKeyboardButton("కాదు / No", callback_data=f"q:{i}:0")]]
    return f"{i + 1}/4  {te}\n{en}", InlineKeyboardMarkup(buttons)


async def check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/check. Start the four questions."""
    context.user_data["answers"] = []
    log.info("telegram: /check started")
    text, keys = _question(0)
    await update.message.reply_text(text, reply_markup=keys)


async def answer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """A Yes/No button was pressed."""
    query = update.callback_query
    await query.answer()
    _, i, yes = query.data.split(":")
    answers = context.user_data.setdefault("answers", [])
    if int(i) != len(answers):                      # an old button
        return
    answers.append(yes == "1")
    await query.edit_message_reply_markup(None)
    if len(answers) < len(QUESTIONS):
        text, keys = _question(len(answers))
        await query.message.reply_text(text, reply_markup=keys)
        return
    context.user_data["answers"] = []
    await _send_result(update, context, await pipeline.check_answers(answers, source="telegram"))


# ---- messages ---------------------------------------------------------------

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.info("telegram: message received (text)")
    await _run(update, context, pipeline.check_text(update.message.text, source="telegram"))


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.info("telegram: message received (photo)")
    file = await update.message.photo[-1].get_file()            # largest size
    image = bytes(await file.download_as_bytearray())           # memory only
    await _run(update, context, pipeline.check_image(image, "image/jpeg", source="telegram"))


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    log.info("telegram: message received (voice)")
    media = update.message.voice or update.message.audio
    file = await media.get_file()
    audio = bytes(await file.download_as_bytearray())           # memory only, never saved
    await _run(update, context, pipeline.check_voice(audio, "voice.ogg", source="telegram"))


def build() -> Application:
    """Create the bot application with all handlers attached."""
    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("guardian", guardian))
    app.add_handler(CommandHandler("check", check))
    app.add_handler(CommandHandler("whoami", whoami))
    app.add_handler(CallbackQueryHandler(answer, pattern=r"^q:\d:[01]$"))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    return app
