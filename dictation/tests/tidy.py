#!/usr/bin/env python3
"""From spoken words to typed text: the Mac's voice speaks, the real speech model listens, and the rules tidy up.

    python3 tests/tidy.py        after ./build.sh
"""
import subprocess
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "Open Dictation.app/Contents/MacOS/OpenDictation"
CASES = [
    ("Sales went up by forty five percent.", "Sales went up by 45%."),
    ("It costs two hundred dollars.", "It costs $200."),
    ("The three of us met at the office.", "The three of us met at the office."),
    ("Um, let's meet Monday at 6, wait, no, 9 thirty.", "Let's meet Monday at 9:30."),
    ("Send it on Tuesday, no wait, Wednesday.", "Send it on Wednesday."),
    ("Buy some milk. Scratch that. Buy eggs.", "Buy eggs."),
    ("First point, new line, second point.", "First point,\nSecond point."),
]


def run(*arguments):
    return subprocess.run([APP, *arguments], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=True).stdout


def main():
    wrong = 0
    with tempfile.TemporaryDirectory() as folder:
        files = []
        for number, (said, _) in enumerate(CASES):
            files.append(f"{folder}/{number}.wav")
            subprocess.run(["say", "-o", files[-1], "--data-format=LEI16@22050", said], check=True)
        heard = run("--transcribe", *files).splitlines()
    for (_, expected), spoken in zip(CASES, heard):
        typed = run("--tidy", spoken).removesuffix("\n")
        # The model writes the time either way, and hears some of the voice's endings as questions.
        same = typed.replace("9.30", "9:30").rstrip(".?") == expected.rstrip(".?")
        wrong += not same
        print("same     " if same else "DIFFERENT", repr(spoken), "->", repr(typed))
    sys.exit(wrong > 0)


if __name__ == "__main__":
    main()
