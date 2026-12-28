# /// script
# requires-python = ">=3.10"
# dependencies = ["ptts==0.10.0"]
# ///
"""Speaks for the voice panel with Phonon 31M, on this Mac's CPU.

The panel keeps this process running and writes one JSON line per request:
    {"id": 3, "text": "The song is playing.", "voice": "Juniper"}
    {"stop": 3}
    {"warm": true}    get ready: after a long pause macOS may have moved the model out of memory
Each reply is a JSON line. A line with "bytes" is followed by that many bytes
of mono float32 audio at 24 kHz.

    uv run --script src/voice/phonon_voice.py --save hello.wav "Hello there"
"""
import json
import os
import queue
import sys
import threading

MODEL = "hf://gradium/phonon-31m-en"  # Apache 2.0. The 40M models are non-commercial.
VOICES = ("Juniper", "Russell")


def load():
    import ptts

    ptts.set_num_threads(4)
    return ptts.TTS(MODEL, lang="en")


def pick(voice):
    return voice if voice in VOICES else VOICES[0]


def serve(tts, lines, out):
    """Answer requests until the panel closes its end. A new request or a stop cuts off the old one."""
    requests, lock, newest = queue.Queue(), threading.Lock(), [0]

    def send(head, body=b""):
        out.write(json.dumps(head).encode() + b"\n" + body)
        out.flush()

    def read():
        for line in lines:
            try:
                request = json.loads(line)
                if "warm" in request:
                    requests.put(request)
                elif "stop" in request:
                    with lock:
                        newest[0] = max(newest[0], int(request["stop"]) + 1)
                else:
                    request["id"], request["text"] = int(request["id"]), str(request["text"])
                    with lock:
                        newest[0] = max(newest[0], request["id"])
                    requests.put(request)
            except (ValueError, KeyError, TypeError) as error:
                print(f"phonon: skipped a bad request: {error}", file=sys.stderr)
        requests.put(None)

    threading.Thread(target=read, daemon=True).start()
    send({"ready": True, "rate": tts.sample_rate})
    while (request := requests.get()) is not None:
        if "warm" in request:
            if requests.empty():  # not when something is waiting to be said
                tts.synth("Ready.", voice=VOICES[0])
            continue
        number = request["id"]
        try:
            with tts.stream(request["text"], voice=pick(request.get("voice"))) as audio:
                for chunk in audio:
                    if newest[0] > number:
                        break
                    body = chunk.astype("<f4").tobytes()
                    send({"id": number, "bytes": len(body)}, body)
            send({"id": number, "done": True})
        except BrokenPipeError:
            return
        except Exception as error:  # one bad sentence must not silence the panel
            print(f"phonon: {error}", file=sys.stderr)
            send({"id": number, "error": str(error)})


def main():
    if "--save" in sys.argv:
        path, text = sys.argv[2], " ".join(sys.argv[3:])
        print(f"{load().save(path, text, voice=VOICES[0]):.1f} s of speech in {path}")
        return
    # Keep stdout for audio only: anything a library prints goes to stderr.
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    tts = load()
    for voice in VOICES:  # the first use of a voice fetches it, so do that before it is needed
        tts.synth("Ready.", voice=voice)
    serve(tts, sys.stdin, out)


if __name__ == "__main__":
    main()
