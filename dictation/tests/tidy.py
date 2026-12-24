#!/usr/bin/env python3
"""From spoken words to typed text, with the real number rules and the real speech model. Run after ./build.sh.

Each line is typed two ways: from its text, and from the Mac's voice saying it. Only the first must match exactly,
because the speech model may write a sentence in more than one right way.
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
    ("No one knows, and that is one reason to ask.", "No one knows, and that is one reason to ask."),
    ("Um, let's meet Monday at 6, wait, no, 9:30.", "Let's meet Monday at 9:30."),
    ("Send it on Tuesday, sorry, Wednesday.", "Send it on Wednesday."),
    ("Buy some milk. Scratch that. Buy eggs.", "Buy eggs."),
    ("First point, new line, second point.", "First point,\\nSecond point."),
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
    for (said, expected), spoken in zip(CASES, heard):
        typed = run("--tidy", said).removesuffix("\n").replace("\n", "\\n")
        wrong += typed != expected
        print("same     " if typed == expected else "DIFFERENT", repr(typed))
        print("    aloud:", repr(spoken), "->", repr(run("--tidy", spoken).removesuffix("\n")))
    sys.exit(wrong > 0)


if __name__ == "__main__":
    main()
