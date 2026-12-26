import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
import private  # noqa: E402

FAKE = "AIzaSy" + "FAKE0fake1Fake2FAKE3fake4Fake5FAKE"  # made up, never a real key


class Secrets(unittest.TestCase):
    def test_hidden(self):
        for text, secret in (
                (f"GEMINI_API_KEY={FAKE}", FAKE), (FAKE, FAKE), (f"see {FAKE} here", FAKE), ("DB_PASSWORD = correct horse battery", "horse battery"),
                ("export STRIPE_KEY='sk_live_0000000000000000000000'", "sk_live"), ('{"client_secret": "abc-123"}', "abc-123"), ("Password: hunter2", "hunter2"),
                ("Your verification code is 493817.", "493817"), ("493 817 is your WhatsApp code", "493 817"), ("The password for the wifi is blue42", "blue42"),
                ("postgres://admin:s3cret@db.example.com/app", "s3cret"), ("https://example.com/reset?token=abcdef123456&lang=en", "abcdef123456"),
                ("API key\nq8w7e6r5t4y3", "q8w7e6r5t4y3"), ("auth_token: Bearer abcdefghi1", "abcdefghi1"),
                ("Card 4111 1111 1111 1111", "1111 1111"), ("-----BEGIN RSA PRIVATE KEY-----\nMIIabc\nxyz", "MIIabc"), ("ghp_" + "a1B2c3D4e5F6g7H8i9J0", "a1B2c3"),
                ("Zx81kQp04LmN77vTyR2sWc9HdE5bUaJ3", "Zx81kQp04"), ('[3] TextField "API key" = "q1w2e3r4"', "q1w2e3r4")):
            with self.subTest(text=text):
                self.assertNotIn(secret, private.mask(text))
                self.assertIn(private.HIDDEN, private.mask(text))
                self.assertEqual(private.mask(private.mask(text)), private.mask(text))

    def test_left_alone(self):
        for text in ("Total due $1,274.40, order 2043", "Meet at 5 pm on 5 February 2027", "Keyboard: US English", "The password is required", "Forgot password?",
                     "Call +91 98765 43210", "PIN code: 560001", "Tokens: 1,200 of 8,000", "Turkey: sunny", "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                     "/Users/someone/Projects/Computer-Use-Agent/Tests/Fixtures/Page1", "Tracking 1234567890123", "3 × 4 = 12"):
            with self.subTest(text=text):
                self.assertEqual(private.mask(text), text)

    def test_long_text_is_quick(self):
        began = time.time()
        for text in ("a" * 200_000, "a.b-" * 50_000, "KEY " * 50_000, "1 " * 100_000, "password " * 20_000, "\n" * 100_000):
            private.mask(text)
        # Half a second on an ordinary computer, 5.4 s once on GitHub's busy Intel Mac. A pattern that begins with a wildcard takes 45 s or more on either.
        self.assertLess(time.time() - began, 20)

    def test_screens(self):
        def seen(title, *marks):
            return private.screen({"title": title, "url": "", "text": "", "marks": [
                {"mark": n, "id": n, "role": role, "label": label, "value": value} for n, (role, label, value) in enumerate(marks, 1)]})
        whole = seen("TextEdit: .env — Edited", ("TextArea", "WHATEVER 12", "WHATEVER 12"), ("Button", "AXCloseButton", ""))
        self.assertEqual([(m["label"], m["value"]) for m in whole["marks"]], [("[hidden]", "[hidden]"), ("AXCloseButton", "")])
        parts = seen("Settings", ("TextField", "API key", "q1w2e3"), ("StaticText", "Access token", ""), ("StaticText", "abc123def", ""), ("StaticText", "Version 12", ""))
        self.assertEqual([m["label"] + "|" + m["value"] for m in parts["marks"]], ["API key|[hidden]", "Access token|", "[hidden]|", "Version 12|"])
        self.assertEqual(seen("TextEdit: Deck.key", ("TextArea", "Hello", "Hello"))["marks"][0]["value"], "Hello")


if __name__ == "__main__":
    unittest.main()
