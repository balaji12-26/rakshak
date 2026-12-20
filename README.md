# Rakshak

**Ask before you pay.** A Telugu scam check for elders, with the family kept in the loop.

Built by Team CityCoders at Vayuthon 2026.

## What it is

Elders lose money to fake police calls, fake KYC messages and fake customer care. Rakshak is for the moment after the scammer has made contact and before the money moves.

The person sends one of four things:

- a text message
- a screenshot
- a Telugu voice note
- answers to four yes/no questions

Rakshak replies with a risk level (low, medium or high), the reasons, what to do next, and a Telugu voice message. On high risk, a linked family member gets an alert on Telegram.

It runs as a Telegram bot and a web page, both served by one Python app.

## How it decides

```
input -> text -> personal details masked -> AI lists warning signs -> our code scores them -> reply -> log -> family alert
```

- The AI has one narrow job: report which warning signs are present, each with a quote, as strict JSON.
- The AI never decides the risk. A fixed rulebook in `app/signs.py` does.
- If the AI is unavailable, a keyword engine (`app/keywords.py`) takes over.
- The four yes/no questions use no AI.

| Sign | Meaning | Points |
|---|---|---|
| E | Asks to move money | 3 |
| F | Asks for OTP, PIN, CVV, card details or Aadhaar | 3 |
| G | Asks to install an app, open a link or share the screen | 3 |
| A | Claims to be police, a bank, a court or a government office | 2 |
| B | Threatens arrest, a case, a freeze or a service cut-off | 2 |
| C | Demands secrecy or staying on the call | 2 |
| D | Urgency | 1 |
| H | Offer too good to be true | 1 |
| I | KYC or account expiry notice | 1 |

- **High:** 5 or more points, or any of E, F, G together with any of A, B, C.
- **Medium:** 2 to 4 points.
- **Low:** under 2 points. Sign A alone scores 0.

If the person says the money has already gone, Rakshak shows a separate "ACT NOW" result with steps, starting with the 1930 cyber helpline.

## How to run

You need Python 3.12 (the version it was built and tested on) and Node.js (only to download the page's fonts and animation libraries).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm install
cp .env.example .env
```

Open `.env` and fill in the keys you have. Every key is optional:

| Key | Used for | Without it |
|---|---|---|
| `ANTHROPIC_API_KEY` | Finding warning signs, reading screenshots | Keyword engine only, no screenshots |
| `SARVAM_API_KEY` | Voice notes to text, Telugu voice replies | Groq for voice notes, browser voice on the page |
| `GROQ_API_KEY` | Backup for voice notes | No backup |
| `TELEGRAM_BOT_TOKEN` | The Telegram bot and family alerts | Web page and API only |

Start the app:

```bash
.venv/bin/python -m uvicorn app.main:app --port 8765
```

Then open http://localhost:8765.

Telegram commands: `/start`, `/check` (the four questions), `/guardian` (link a family member), `/whoami`.

## Tests

```bash
.venv/bin/python -m pytest tests -q        # rules, masking, wording. No keys needed.
.venv/bin/python tests/run_cases.py        # our own cases, both engines
.venv/bin/python tests/run_unseen.py       # held-out scripts
.venv/bin/python tests/run_screenshots.py  # drawn screenshot fixtures
```

## Test results

- **Unseen scripts:** 20 scripts (10 scam, 10 genuine) written separately from the build. On the first run, before any tuning, 19 of 20 were judged correctly, with an average reply of 2.3 seconds. The miss was a genuine son asking for Rs 2,000, flagged medium.
- **Keyword engine alone** on the same 20: 17 of 20.
- **Our own cases:** 31 of 31 on both engines. We wrote and tuned against these, so they only show nothing is broken.
- **Screenshots:** 5 drawn test images, 3 runs each, all 15 as expected.
- **Unit tests:** 39 pass.

## Privacy

- The user starts every check. Rakshak does not listen to calls.
- Phone numbers, OTPs, Aadhaar, card, account, UPI, PAN and email are replaced with tags like `[PHONE]` before the AI sees the text.
- The log keeps only the time, the result, the sign codes and the response time. No message text, no audio.
- The family alert carries the risk level, the signs and the time. Not the message.

## Limits

- 20 unseen scripts is a small sample.
- No real elderly users have tested it.
- The Telugu wording was written with AI help and still needs a check by a native speaker.
- Text alone cannot tell a real family member from an impostor.
- A screenshot cannot be masked before the AI reads it. Its text is masked after.
- Voice notes are sent to Sarvam or Groq to be turned into text.
- The test screenshots are drawn images and the test voice clip is a computer voice.
- Telegram is the prototype channel. WhatsApp is planned and not built.
- A low result does not mean a message is genuine. The reply says: "No warning signs found yet. Still verify."

## Layout

```
app/         the backend: pipeline, rulebook, masking, bot, voice
index.html   the web page
tests/       unit tests, test cases, screenshot fixtures
audio/       voice samples
```
