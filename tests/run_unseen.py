"""Run tests/unseen.csv (text, label = scam or genuine) through both engines.

    .venv/bin/python tests/run_unseen.py        # one timed pass
    .venv/bin/python tests/run_unseen.py 3      # three passes, to see how steady the LLM is

These scripts are held out: nothing in the app was tuned to them. Do not edit the
rules to make a row pass and then quote the score as "unseen".

A row counts as correct when
  scam     -> the result is medium or high (the person is warned)
  genuine  -> the result is low
The stricter count (scam must be high) is printed too.
"""
import asyncio
import csv
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("RAKSHAK_DB", os.path.join(tempfile.gettempdir(), "rakshak_test.db"))
os.environ["RAKSHAK_TTS"] = "off"        # test scripts never call Sarvam text-to-speech

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config, keywords, llm  # noqa: E402
from app.masking import mask  # noqa: E402
from app.signs import by_weight, verdict  # noqa: E402


def judge(found):
    codes = by_weight(found)
    return verdict(found)[1], "".join(codes) or "-"


def correct(label, risk, strict=False):
    return risk == "low" if label == "genuine" else risk == "high" if strict else risk in ("medium", "high")


async def main() -> None:
    passes = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    with open(ROOT / "tests" / "unseen.csv", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    total = len(cases)
    for p in range(1, passes + 1):
        k_right = l_right = l_strict = k_strict = 0
        l_ms_all = []
        print(f"\nPass {p} of {passes}")
        print(f"{'#':>2}  {'label':7} | {'keywords':8} {'':2} {'signs':6} | {'llm':8} {'':2} {'signs':6} {'ms':>5} | text")
        print("-" * 112)
        for n, case in enumerate(cases, 1):
            label, masked = case["label"], mask(case["text"])
            k_risk, k_codes = judge(keywords.match(masked))
            k_ok = correct(label, k_risk); k_right += k_ok; k_strict += correct(label, k_risk, True)
            l_risk, l_codes, l_ms, l_ok = "(off)", "", 0.0, False
            if config.LLM_ENABLED:
                t = time.perf_counter()
                try:
                    l_risk, l_codes = judge(await llm.extract_signs(masked))
                except llm.LLMError as e:
                    l_risk, l_codes = "ERROR", str(e)[:20]
                l_ms = (time.perf_counter() - t) * 1000
                l_ms_all.append(l_ms)
                l_ok = correct(label, l_risk); l_right += l_ok; l_strict += correct(label, l_risk, True)
            print(f"{n:>2}  {label:7} | {k_risk:8} {'ok' if k_ok else 'XX':2} {k_codes:6} | {l_risk:8} {'ok' if l_ok else 'XX':2} {l_codes:6} {l_ms:5.0f} | {case['text'][:44]}")
        print("-" * 112)
        print(f"keywords   {k_right} of {total} correct   (strict, scam must be high: {k_strict} of {total})")
        if l_ms_all:
            print(f"llm        {l_right} of {total} correct   (strict, scam must be high: {l_strict} of {total})   "
                  f"average {sum(l_ms_all) / len(l_ms_all) / 1000:.1f} s, slowest {max(l_ms_all) / 1000:.1f} s")


if __name__ == "__main__":
    asyncio.run(main())
