"""The Phonon helper's protocol, checked with a stand-in voice so no model is needed."""
import importlib.util
import io
import json
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "src/voice/phonon_voice.py"
spec = importlib.util.spec_from_file_location("phonon_voice", SCRIPT)
phonon_voice = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phonon_voice)


class Chunk:
    def astype(self, _):
        return self

    def tobytes(self):
        return b"\n\x00\x00\x00" * 3  # contains a newline byte, as real audio can


class FakeTTS:
    sample_rate = 24000

    def __init__(self):
        self.voices = []

    def stream(self, text, voice):
        self.voices.append(voice)
        if text == "broken":
            raise RuntimeError("no")
        return self

    def __enter__(self):
        return iter([Chunk(), Chunk()])

    def __exit__(self, *_):
        return False


def run(*requests):
    out, tts = io.BytesIO(), FakeTTS()
    phonon_voice.serve(tts, [r if isinstance(r, str) else json.dumps(r) for r in requests], out)
    out.seek(0)
    heads = []
    while line := out.readline():
        head = json.loads(line)
        out.read(head.get("bytes", 0))
        heads.append(head)
    return heads, tts


class TestPhononVoice(unittest.TestCase):
    def test_speaks_and_finishes(self):
        heads, tts = run({"id": 1, "text": "Hello", "voice": "Russell"})
        self.assertEqual(heads[0], {"ready": True, "rate": 24000})
        self.assertEqual(heads[1:], [{"id": 1, "bytes": 12}, {"id": 1, "bytes": 12}, {"id": 1, "done": True}])
        self.assertEqual(tts.voices, ["Russell"])

    def test_unknown_voice_uses_the_default(self):
        self.assertEqual(run({"id": 1, "text": "Hello", "voice": "Someone"})[1].voices, ["Juniper"])

    def test_a_bad_sentence_does_not_stop_the_next(self):
        heads, _ = run("not json", {"id": 1, "text": "broken"}, {"id": 2, "text": "Hello"})
        self.assertIn({"id": 1, "error": "no"}, heads)
        self.assertEqual(heads[-1], {"id": 2, "done": True})

    def test_never_uses_the_non_commercial_model(self):
        self.assertEqual(phonon_voice.MODEL, "hf://gradium/phonon-31m-en")


if __name__ == "__main__":
    unittest.main()
