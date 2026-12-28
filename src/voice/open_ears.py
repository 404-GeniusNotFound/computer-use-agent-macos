# /// script
# requires-python = ">=3.10"
# dependencies = ["onnx-asr[cpu,hub]==0.13.0"]
# ///
"""Turns speech into text for the voice panel with an open model, on this Mac's CPU. No sound leaves the Mac.

The panel keeps this process running and sends one JSON line per message:
    {"id": 3, "rate": 48000, "bytes": 4096}    followed by that many bytes of mono float32 sound
    {"id": 3, "end": true}                     nothing more is coming for this one
    {"cancel": 3}
Each reply is a JSON line. Text comes while the person is still speaking, and once more at the end:
    {"id": 3, "text": "open"}
    {"id": 3, "text": "Open Spotify.", "final": true}

To use another model, set MAC_AGENT_EARS to any name that onnx-asr knows. Whisper covers more languages, such as Hindi,
but took over 8 seconds a sentence in our test, against about a quarter of a second for Parakeet:
    MAC_AGENT_EARS=onnx-community/whisper-large-v3-turbo

    uv run --script src/voice/open_ears.py --file hello.wav
"""
import json
import os
import sys
import threading

# Parakeet Ultra: NVIDIA's Parakeet v3, trained further by Moondream. CC BY 4.0, English and 24 other European languages.
ULTRA, FALLBACK = "maaaaat/parakeet-ultra-onnx", "nemo-parakeet-tdt-0.6b-v3"
ULTRA_VERSION = "b21e41758e4fdcfeb90a7a9020db8728aa3a9b6d"  # the exact files that were tested
MODEL = os.environ.get("MAC_AGENT_EARS") or ULTRA
QUANTIZATION = os.environ.get("MAC_AGENT_EARS_QUANTIZATION", "int8") or None
RATE = 16_000
SHORTEST, LONGEST, PAUSE = 0.3, 60, 0.4  # seconds: of sound worth reading, kept at most, between two readings


def load():
    """The chosen model. If the default can't be fetched, the original Parakeet v3 is used instead."""
    import onnx_asr

    kept = os.path.join(os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface"), "hub", "models--" + MODEL.replace("/", "--"))
    if os.path.islink(kept) and not os.path.exists(kept):  # it is on another disk, so don't download hundreds of megabytes to this one
        sys.exit(f"ears: the disk with {MODEL} is not connected. Apple's listening is used until the next start")
    try:
        return MODEL, onnx_asr.load_model(MODEL, quantization=QUANTIZATION, revision=ULTRA_VERSION if MODEL == ULTRA else None)
    except Exception as error:
        if MODEL != ULTRA:
            raise
        print(f"ears: {ULTRA} did not load ({error}), using {FALLBACK}", file=sys.stderr)
        return FALLBACK, onnx_asr.load_model(FALLBACK, quantization=QUANTIZATION)


class Ears:
    def __init__(self):
        self.name, self.model = load()

    def __call__(self, sound, rate):
        return self.model.recognize(sound, sample_rate=rate).strip()


def serve(ears, source, out):
    """Read sound as it arrives, and read out what has been said so far whenever there is time."""
    import numpy as np

    work = threading.Condition()
    state = {"id": None, "rate": RATE, "parts": [], "size": 0, "end": False, "closed": False}

    def send(**reply):
        out.write(json.dumps(reply).encode() + b"\n")
        out.flush()

    def read():
        while line := source.readline():
            try:
                message = json.loads(line)
                sound = source.read(int(message.get("bytes", 0)))
                with work:
                    if "cancel" in message:
                        if state["id"] == message["cancel"]:
                            state.update(id=None, parts=[], size=0, end=False)
                        continue
                    if state["id"] != message["id"]:
                        state.update(id=message["id"], parts=[], size=0, end=False)
                    if sound:
                        state["rate"] = int(message["rate"])
                        if state["size"] < LONGEST * state["rate"]:
                            state["parts"].append(np.frombuffer(sound, "<f4"))
                            state["size"] += len(sound) // 4
                    state["end"] = state["end"] or bool(message.get("end"))
                    work.notify()
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                print(f"ears: skipped a bad message: {error}", file=sys.stderr)
        with work:
            state["closed"] = True
            work.notify()

    threading.Thread(target=read, daemon=True).start()
    send(ready=True, model=getattr(ears, "name", ""))
    done, last = (None, 0), ""
    while True:
        with work:
            while True:
                number, size, rate, end = state["id"], state["size"], state["rate"], state["end"]
                if number is not None and (end or (size - (done[1] if done[0] == number else 0)) >= PAUSE * rate):
                    break
                if state["closed"]:
                    return
                work.wait()
            sound = np.concatenate(state["parts"]) if state["parts"] else np.zeros(0, "f4")
            if end:
                state.update(id=None, parts=[], size=0, end=False)
        if done[0] != number:
            last = ""
        done = (number, size)
        text = ""
        if len(sound) >= SHORTEST * rate:
            try:
                text = ears(sound, rate)
            except Exception as error:  # one bad recording must not end the listening
                print(f"ears: {error}", file=sys.stderr)
                send(id=number, error=str(error))
                if not end:
                    continue
        if end:
            send(id=number, text=text or last, final=True)
        elif text != last:
            last = text
            send(id=number, text=text)


def main():
    if "--file" in sys.argv:
        print(load()[1].recognize(sys.argv[sys.argv.index("--file") + 1]))
        return
    # Keep stdout for replies only: anything a library prints goes to stderr.
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    serve(Ears(), sys.stdin.buffer, out)


if __name__ == "__main__":
    main()
