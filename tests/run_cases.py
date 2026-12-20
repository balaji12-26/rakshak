"""Run every row of tests/cases.csv and print a results table.

    .venv/bin/python tests/run_cases.py

Each case is masked once, then judged by BOTH engines:
  keywords  the regex fallback (always available)
  llm       the LLM, if ANTHROPIC_API_KEY is set
The table shows what each engine found and how long it took, then accuracy and
average ms per engine, and every case where the two disagree.
The exit code is 0 only if the main engine (the LLM when it is on) gets every case right.
"""
import asyncio
import csv
import os
import sys
import tempfile
import time
from pathlib import Path

# keep test runs out of the real log
os.environ.setdefault("RAKSHAK_DB", os.path.join(tempfile.gettempdir(), "rakshak_test.db"))
os.environ["RAKSHAK_TTS"] = "off"        # test scripts never call Sarvam text-to-speech

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config, keywords, llm  # noqa: E402
from app.masking import mask  # noqa: E402
from app.signs import by_weight, verdict  # noqa: E402


def judge(found: dict) -> tuple[str, str]:
    """(risk, sign codes as a string) for a set of found signs."""
    codes = by_weight(found)
    return verdict(found)[1], "".join(codes) or "-"


async def main() -> None:
    with open(ROOT / "tests" / "cases.csv", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    use_llm = config.LLM_ENABLED
    rows, disagreements = [], []
    stats = {"keywords": [0, 0.0], "llm": [0, 0.0]}          # engine: [right, total ms]
    llm_errors = 0

    for n, case in enumerate(cases, 1):
        want, masked = case["expected_risk"], mask(case["text"])

        t = time.perf_counter()
        k_risk, k_codes = judge(keywords.match(masked))
        k_ms = (time.perf_counter() - t) * 1000
        stats["keywords"][0] += k_risk == want
        stats["keywords"][1] += k_ms

        l_risk = l_codes = "-"
        l_ms = 0.0
        if use_llm:
            t = time.perf_counter()
            try:
                l_risk, l_codes = judge(await llm.extract_signs(masked))
            except llm.LLMError as e:
                l_risk, l_codes, llm_errors = "ERROR", str(e)[:40], llm_errors + 1
            l_ms = (time.perf_counter() - t) * 1000
            stats["llm"][0] += l_risk == want
            stats["llm"][1] += l_ms
            if l_risk != k_risk or set(l_codes) != set(k_codes):
                disagreements.append((n, want, k_risk, k_codes, l_risk, l_codes, case["text"][:60]))

        rows.append((n, want, k_risk, k_codes, k_ms, l_risk, l_codes, l_ms, case["text"][:40]))

    mark = lambda got, want: "ok" if got == want else "XX"
    print(f"{'#':>2}  {'expected':8} | {'keywords':8} {'':2} {'signs':7} {'ms':>5} | {'llm':8} {'':2} {'signs':7} {'ms':>6} | text")
    print("-" * 118)
    for n, want, kr, kc, kms, lr, lc, lms, text in rows:
        llm_part = f"{lr:8} {mark(lr, want):2} {lc:7} {lms:6.0f}" if use_llm else f"{'(off)':8} {'':2} {'':7} {'':6}"
        print(f"{n:>2}  {want:8} | {kr:8} {mark(kr, want):2} {kc:7} {kms:5.1f} | {llm_part} | {text}")
    print("-" * 118)
    total = len(cases)
    for engine in ("keywords", "llm"):
        if engine == "llm" and not use_llm:
            print("llm       not run: no ANTHROPIC_API_KEY in .env")
            continue
        right, ms = stats[engine]
        name = f"llm ({config.MODEL})" if engine == "llm" else engine
        print(f"{name:28} accuracy {right} of {total} ({100 * right / total:.0f}%)   average {ms / total:.0f} ms")
    if llm_errors:
        print(f"LLM errors: {llm_errors}")
    if use_llm:
        print(f"\nCases where the LLM and keywords disagree: {len(disagreements)}")
        for n, want, kr, kc, lr, lc, text in disagreements:
            print(f"  #{n} expected {want}: keywords {kr} [{kc}]  vs  llm {lr} [{lc}]   {text}")

    main_engine = "llm" if use_llm else "keywords"
    sys.exit(0 if stats[main_engine][0] == total else 1)


if __name__ == "__main__":
    asyncio.run(main())
