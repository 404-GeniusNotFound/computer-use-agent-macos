"""The listening helper's protocol, checked with a stand-in model so nothing is downloaded."""
import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

SCRIPT = Path(__file__).resolve().parents[1] / "src/voice/open_ears.py"
spec = importlib.util.spec_from_file_location("open_ears", SCRIPT)
open_ears = importlib.util.module_from_spec(spec)
spec.loader.exec_module(open_ears)


class TestModelOnAnotherDisk(unittest.TestCase):
    def test_nothing_is_downloaded_when_that_disk_is_not_connected(self):
        with tempfile.TemporaryDirectory() as home:
            Path(home, "hub").mkdir()
            Path(home, "hub/models--maaaaat--parakeet-ultra-onnx").symlink_to(Path(home, "unplugged"))
            asr = types.SimpleNamespace(load_model=lambda *_, **__: self.fail("it tried to load a model"))
            with patch.object(open_ears, "MODEL", open_ears.ULTRA), patch.dict(os.environ, {"HF_HOME": home}), patch.dict(sys.modules, {"onnx_asr": asr}), self.assertRaises(SystemExit):
                open_ears.load()


@unittest.skipIf(np is None, "needs numpy")
class TestOpenEars(unittest.TestCase):
    """The stand-in model answers with the number of tenths of a second it was given."""

    def setUp(self):
        self.fail_next = False

        def ears(sound, rate):
            if self.fail_next:
                self.fail_next = False
                raise RuntimeError("no")
            return f"{round(len(sound) / rate * 10)} tenths"
        near, far = os.pipe(), os.pipe()
        self.to, self.back = os.fdopen(near[1], "wb"), os.fdopen(far[0], "rb")
        source, out = os.fdopen(near[0], "rb"), os.fdopen(far[1], "wb")

        def run():
            with source, out:
                open_ears.serve(ears, source, out)
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self.assertTrue(self.reply()["ready"])

    def tearDown(self):
        self.to.close()
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())
        self.back.close()

    def say(self, seconds, number=1, rate=48000):
        sound = np.full(int(seconds * rate), 0.1, "<f4").tobytes()  # holds newline bytes only by chance; the length decides
        self.to.write(json.dumps({"id": number, "rate": rate, "bytes": len(sound)}).encode() + b"\n" + sound)
        self.to.flush()

    def tell(self, **message):
        self.to.write(json.dumps(message).encode() + b"\n")
        self.to.flush()

    def reply(self):
        return json.loads(self.back.readline())

    def test_text_while_speaking_and_all_of_it_at_the_end(self):
        self.say(0.5)
        self.assertEqual(self.reply(), {"id": 1, "text": "5 tenths"})
        self.say(0.1)
        self.tell(id=1, end=True)
        self.assertEqual(self.reply(), {"id": 1, "text": "6 tenths", "final": True})

    def test_a_new_recording_starts_empty(self):
        self.say(0.5, number=1)
        self.reply()
        self.say(1.0, number=2, rate=16000)
        self.assertEqual(self.reply(), {"id": 2, "text": "10 tenths"})

    def test_a_cancelled_recording_says_nothing(self):
        self.say(0.2)
        self.tell(cancel=1)
        self.say(0.5, number=2)
        self.assertEqual(self.reply()["id"], 2)

    def test_silence_and_faults_still_get_an_answer(self):
        self.tell(id=1, end=True)
        self.assertEqual(self.reply(), {"id": 1, "text": "", "final": True})
        self.to.write(b"not json\n")
        self.fail_next = True
        self.say(0.5, number=2)
        self.assertEqual(self.reply(), {"id": 2, "error": "no"})
        self.tell(id=2, end=True)
        self.assertEqual(self.reply(), {"id": 2, "text": "5 tenths", "final": True})


if __name__ == "__main__":
    unittest.main()
