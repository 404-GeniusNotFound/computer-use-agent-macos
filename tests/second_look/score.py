#!/usr/bin/env python3
"""How often Second look is right on the forty drafts, with the checks in code alone.

    python3 tests/second_look/score.py
"""
import datetime
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "src/agent"), str(Path(__file__).resolve().parent)]
import second_look  # noqa: E402
import cases  # noqa: E402
import closing_cases  # noqa: E402
import final_cases  # noqa: E402
import fresh_cases  # noqa: E402
import last_cases  # noqa: E402

TODAY = datetime.date(2026, 12, 24)


def score(cases, show=False):
    caught, unclear, false, longest = 0, 0, 0, 0.0
    for name, draft, windows, *expected in [*cases.WRONG, *cases.RIGHT]:
        began = time.perf_counter()
        found = second_look.compare(draft, windows, TODAY)
        longest = max(longest, time.perf_counter() - began)
        sure, rest = [c for c in found if c.sure], [c for c in found if not c.sure]
        right = bool(expected) and any(c.theirs == expected[0] for c in sure)
        wrong = [c for c in sure if not expected or c.theirs != expected[0]]
        caught, false, unclear = caught + right, false + bool(wrong), unclear + (bool(rest) and not right)
        if show and (expected and not right or wrong or rest):
            print(f"{'planted' if expected else 'correct'}: {name}\n    {draft}")
            for c in found:
                print(f"    {'warned' if c.sure else 'unclear'}: {c.kind} \"{c.your_value}\" against \"{c.their_value}\" in: {c.theirs}")
    return caught, unclear, false, longest


if __name__ == "__main__":
    for title, given in (("Forty, the first", cases), ("Twenty more", fresh_cases), ("Fifty-five more", final_cases), ("Forty-five more", last_cases),
                         ("Forty that it was never adjusted to", closing_cases)):
        print(f"\n{title}")
        caught, unclear, false, longest = score(given, show="--show" in sys.argv)
        print(f"Caught {caught} of {len(given.WRONG)}. Wrong warnings: {false} in {len(given.WRONG) + len(given.RIGHT)} drafts. "
              f"Left for Gemini: {unclear}. Slowest check {longest * 1000:.1f} ms.")
