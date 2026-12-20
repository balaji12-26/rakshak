"""Run the screenshot fixtures in tests/screenshots/ through the pipeline several times.

    .venv/bin/python tests/run_screenshots.py          # 3 runs each
    .venv/bin/python tests/run_screenshots.py 10 03    # 10 runs, only files starting with 03

Calls the pipeline directly, not POST /check, so repeated high-risk runs do not
send a stream of guardian alerts to Telegram. Needs ANTHROPIC_API_KEY (vision).
"""
import asyncio
import collections
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("RAKSHAK_DB", os.path.join(tempfile.gettempdir(), "rakshak_test.db"))
os.environ["RAKSHAK_TTS"] = "off"        # test scripts never call Sarvam text-to-speech

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import pipeline  # noqa: E402

EXPECTED = {"01": "high", "02": "high", "03": "high", "04": "high", "05": "low"}


async def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    only = sys.argv[2] if len(sys.argv) > 2 else ""
    files = [f for f in sorted((ROOT / "tests" / "screenshots").glob("*.png")) if f.name.startswith(only)]
    gate = asyncio.Semaphore(5)

    async def one(f: Path) -> dict:
        async with gate:
            try:
                return await pipeline.check_image(f.read_bytes(), "image/png", source="test")
            except pipeline.InputError as e:
                return {"risk": "ERROR", "score": 0, "signs": [], "ms": 0, "masked_text": str(e)}

    print(f"{'file':28} {'expected':8} {'run':>3}  {'actual':7} {'':3} {'pts':>3}  {'signs':7} {'ms':>5}")
    all_ok = True
    for f in files:
        want = EXPECTED.get(f.name[:2], "?")
        results = await asyncio.gather(*(one(f) for _ in range(runs)))
        for n, r in enumerate(results, 1):
            codes = "".join(s["code"] for s in r["signs"]) or "-"
            ok = r["risk"] == want
            all_ok &= ok
            print(f"{f.name:28} {want:8} {n:>3}  {r['risk']:7} {'ok' if ok else 'XX':3} {r['score']:>3}  {codes:7} {r['ms']:>5}")
        if only:                                             # detail view: what was read each time
            texts = collections.Counter(r["masked_text"].replace("\n", " / ") for r in results)
            print(f"\nText read from {f.name} ({len(texts)} different readings in {runs} runs):")
            for text, count in texts.most_common():
                print(f"  x{count}: {text}")
            for r in results:
                print("  ", r["risk"], "|", "; ".join(f"{s['code']}: {s['evidence']}" for s in r["signs"]))
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    asyncio.run(main())
