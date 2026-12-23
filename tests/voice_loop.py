#!/usr/bin/env python3
"""Real models, no microphone: Phonon says some sentences, and the open listening model writes them down.

    python3 tests/voice_loop.py          needs uv, and downloads both models the first time
"""
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from array import array
from pathlib import Path

VOICE = Path(__file__).resolve().parents[1] / "src/voice"
SENTENCES = ["Open Spotify and play some jazz.", "Find a hotel in Chennai for Saturday.", "No, press the second button.", "Yes."]


def words(text):
    return re.findall(r"[a-z]+", text.lower())


def main():
    with tempfile.TemporaryDirectory() as folder:
        recordings = []
        for number, sentence in enumerate(SENTENCES):
            path = f"{folder}/{number}.wav"
            subprocess.run(["uv", "run", "--quiet", "--script", VOICE / "phonon_voice.py", "--save", path, sentence], check=True)
            with wave.open(path) as sound:
                assert (sound.getsampwidth(), sound.getnchannels()) == (2, 1), "expected 16-bit mono"
                samples = array("h", sound.readframes(sound.getnframes()))
                recordings.append((sound.getframerate(), array("f", (s / 32768 for s in samples))))

    ears = subprocess.Popen(["uv", "run", "--quiet", "--script", VOICE / "open_ears.py"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    started = time.time()
    print(json.loads(ears.stdout.readline()), f"after {time.time() - started:.1f} s")
    wrong = 0
    for number, (sentence, (rate, sound)) in enumerate(zip(SENTENCES, recordings), 1):
        ended = []

        def speak():  # at the speed of speech, as a microphone would
            for at in range(0, len(sound), rate // 20):
                part = sound[at:at + rate // 20].tobytes()
                ears.stdin.write(json.dumps({"id": number, "rate": rate, "bytes": len(part)}).encode() + b"\n" + part)
                ears.stdin.flush()
                time.sleep(0.05)
            ended.append(time.time())
            ears.stdin.write(json.dumps({"id": number, "end": True}).encode() + b"\n")
            ears.stdin.flush()
        threading.Thread(target=speak, daemon=True).start()
        early = 0
        while not (reply := json.loads(ears.stdout.readline())).get("final"):
            early += 1
        same = words(reply["text"]) == words(sentence)
        wrong += not same
        print(f"{'same     ' if same else 'DIFFERENT'} {(time.time() - ended[0]) * 1000:4.0f} ms after the last word, {early} early: {sentence!r} -> {reply['text']!r}")
    ears.stdin.close()
    ears.wait(10)
    sys.exit(1 if wrong > 1 else 0)  # one slip in four is a model's mistake, not a broken helper


if __name__ == "__main__":
    main()
