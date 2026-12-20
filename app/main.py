"""The app. One process serves the web page, the API and the Telegram bot.

Run it from the project root:
    .venv/bin/python -m uvicorn app.main:app --port 8765
then open http://localhost:8765

Routes:
  GET  /         the web page (index.html)
  POST /check    {text} or {answers:[bool x4]} as JSON, or an image as multipart form
  GET  /latest   the most recent check from any source, so Telegram checks show on the page
  GET  /health   which optional services are switched on
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import alerts, config, llm, pipeline, store, tts

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# The HTTP client libraries log every request URL at INFO, and a Telegram URL contains
# the bot token. Keep them quiet; our own short lines (see "rakshak" loggers) say what happened.
for noisy in ("httpx", "httpx2", "httpcore", "telegram", "anthropic"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("rakshak")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start the Telegram bot's long polling next to the web server, and stop it cleanly."""
    bot = None
    if config.TELEGRAM_BOT_TOKEN:
        from . import bot as bot_module
        try:
            bot = bot_module.build()
            await bot.initialize()
            await bot.start()
            await bot.updater.start_polling()
            alerts.set_bot(bot.bot)             # lets web checks send guardian alerts too
            log.info("Telegram bot is polling as @%s", bot.bot.username)
        except Exception as e:
            # A wrong token or no network must not stop the web page from running.
            # Only the error type is logged: the message can contain the token.
            log.error("Telegram bot did NOT start (%s). Check TELEGRAM_BOT_TOKEN in .env. Web page and API still run.",
                      type(e).__name__)
            bot = None
    else:
        log.info("No TELEGRAM_BOT_TOKEN: web page and API only")
    asyncio.create_task(tts.pregenerate())  # Telugu audio for every reply sentence, so no check waits
    asyncio.create_task(llm.warm_up())      # so the first check does not pay for connection setup
    log.info("Sign extraction: %s", f"LLM ({config.MODEL})" if config.LLM_ENABLED else "keyword matcher (no ANTHROPIC_API_KEY)")
    yield
    if bot:
        await bot.updater.stop()
        await bot.stop()
        await bot.shutdown()


app = FastAPI(title="Rakshak", lifespan=lifespan)


@app.post("/check")
async def check(request: Request) -> dict:
    """Run one check. Accepts JSON {text} or {answers}, or a multipart form with an image.

    A high-risk result also alerts the demo guardian on Telegram (see alerts.py); the
    outcome is returned as "guardian_alert" so the page only claims what really happened.
    """
    try:
        result = await _run_check(request)
    except pipeline.InputError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError:
        raise HTTPException(status_code=400, detail="Send JSON {text} or {answers}, or a form with an image.")
    if result["risk"] in alerts.ALERT_ON:
        result["guardian_alert"] = await alerts.for_web_check(result)
    return result


async def _run_check(request: Request) -> dict:
    if request.headers.get("content-type", "").startswith("multipart/"):
        form = await request.form()
        image = form.get("image")
        if image is not None and hasattr(image, "read"):
            return await pipeline.check_image(await image.read(), image.content_type or "image/jpeg")
        return await pipeline.check_text(str(form.get("text") or ""))
    body = await request.json()
    if isinstance(body.get("answers"), list):
        return await pipeline.check_answers([bool(a) for a in body["answers"]])
    return await pipeline.check_text(str(body.get("text") or ""))


@app.get("/latest")
def latest():
    """The most recent check (kept in memory only), or null if there has been none."""
    return store.get_latest()


@app.get("/health")
def health() -> dict:
    return {"llm": config.LLM_ENABLED, "model": config.MODEL if config.LLM_ENABLED else None,
            "sarvam": bool(config.SARVAM_API_KEY), "tts_voice": config.TTS_SPEAKER if tts.enabled() else None, "groq": bool(config.GROQ_API_KEY),
            "telegram": alerts.bot_running(),
            "demo_guardian": "from .env" if config.DEMO_GUARDIAN_CHAT_ID else ("latest linked" if store.latest_guardian() else None)}


@app.get("/")
def page() -> FileResponse:
    return FileResponse(config.PAGE, headers={"Cache-Control": "no-store"})


# Static files the page needs: its libraries and fonts, and the pre-recorded audio.
app.mount("/node_modules", StaticFiles(directory=config.ROOT / "node_modules"), name="node_modules")
config.TTS_DIR.mkdir(exist_ok=True)
app.mount("/tts", StaticFiles(directory=config.TTS_DIR), name="tts")      # generated Telugu reply audio
config.AUDIO_DIR.mkdir(exist_ok=True)
app.mount("/audio", StaticFiles(directory=config.AUDIO_DIR), name="audio")
