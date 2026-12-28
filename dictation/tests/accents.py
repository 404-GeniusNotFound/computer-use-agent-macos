#!/usr/bin/env python3
"""How many words the speech model gets wrong, for several of the Mac's English voices.

    python3 tests/accents.py        after ./build.sh
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "Open Dictation.app/Contents/MacOS/OpenDictation"
ACCENTS = {"en_US": "American", "en_GB": "British", "en_IN": "Indian", "en_AU": "Australian", "en_IE": "Irish", "en_ZA": "South African"}
SENTENCES = [
    "Please send the report to the design team by Friday.",
    "I will be late today because the train was cancelled.",
    "Can you check whether the second paragraph still makes sense?",
    "Thanks for the update, let us talk about the budget tomorrow morning.",
]
LIMIT = 0.15


def words(text):
    return re.findall(r"[a-z']+", text.lower())


def errors(said, heard):
    row = list(range(len(heard) + 1))
    for i, a in enumerate(said, 1):
        last, row[0] = row[0], i
        for j, b in enumerate(heard, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (a != b))
    return row[-1]


def main():
    novelty = {"Albert", "Bad", "Bahh", "Bells", "Boing", "Bubbles", "Cellos", "Good", "Jester", "Junior", "Organ", "Ralph", "Fred", "Kathy",
               "Superstar", "Trinoids", "Whisper", "Wobble", "Zarvox", "Eddy", "Flo", "Grandma", "Grandpa", "Reed", "Rocko", "Sandy", "Shelley"}
    voices = {}
    for line in subprocess.run(["say", "-v", "?"], capture_output=True, text=True, check=True).stdout.splitlines():
        match = re.match(r"(.+?)\s+(en_[A-Z]{2})\s+#", line)
        if match and match[2] in ACCENTS and match[1].split()[0] not in novelty:
            voices.setdefault(match[2], match[1])
    total_wrong = total = 0
    with tempfile.TemporaryDirectory() as folder:
        files = []
        for place, voice in voices.items():
            for number, sentence in enumerate(SENTENCES):
                files.append((place, sentence, f"{folder}/{place}{number}.wav"))
                subprocess.run(["say", "-v", voice, "-o", files[-1][2], "--data-format=LEI16@22050", sentence], check=True)
        heard = subprocess.run([APP, "--transcribe", *(file for _, _, file in files)], stdout=subprocess.PIPE, text=True, check=True).stdout.splitlines()
    assert len(heard) == len(files), heard
    for place, voice in voices.items():
        rows = [(words(said), words(text), text) for (where, said, _), text in zip(files, heard) if where == place]
        wrong, count = sum(errors(a, b) for a, b, _ in rows), sum(len(a) for a, _, _ in rows)
        total_wrong, total = total_wrong + wrong, total + count
        print(f"{ACCENTS[place]:14} {voice:12} {wrong} of {count} words wrong")
        for a, b, text in rows:
            if a != b:
                print(f"    heard: {text}")
    sys.exit(total_wrong > LIMIT * total)


if __name__ == "__main__":
    main()
