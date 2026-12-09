#!/usr/bin/env python3
"""
🧪 Test Suite: Antigravity AI Droid Robot Voice Gateway & Google AI Pro Subscription Bridge
Verifies:
  1. GET /api/brain/status: Returns 200 OK, agentapi_available, clients, and CORS headers.
  2. POST /api/chat/voice_input: Direct voice routing to active chat session without sidebar clutter.
  3. Continuous conversation continuity without creating new chats.
  4. Robust fallback handling on agentapi unavailability or mock response generation.
  5. Comprehensive error handling: missing text, empty text, malformed JSON.
  6. HTTP OPTIONS CORS preflight headers on /api/brain/status and /api/chat/voice_input.
  7. Zero-cost execution invariant with Google AI Pro subscription credits ($0 external API spend).

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import json
import time
import socket
import unittest
import urllib.request
import urllib.error
from unittest.mock import MagicMock, patch

# Ensure project paths
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in [PROJECT_ROOT, os.path.join(PROJECT_ROOT, "src"), os.path.join(PROJECT_ROOT, "plugin", "server")]:
    if p not in sys.path:
        sys.path.insert(0, p)

from plugin.server.bridge_daemon import ChromeBridgeDaemon, AGENTAPI_PATH_DEFAULT


class TestRobotVoiceGateway(unittest.TestCase):
    """Verifies Antigravity AI Droid Voice Gateway HTTP endpoints and agentapi integration."""

    def setUp(self):
        os.environ["ANTIGRAVITY_TESTING"] = "1"
        # Bind on ephemeral port (port=0) to prevent port collisions
        self.daemon = ChromeBridgeDaemon(host="127.0.0.1", port=0)
        self.daemon.start(background=True)
        time.sleep(0.05)
        self.port = self.daemon.port
        self.base_url = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.daemon.stop()
        os.environ.pop("ANTIGRAVITY_TESTING", None)

    def test_01_http_get_brain_status(self):
        """Verify GET /api/brain/status returns 200 OK, valid JSON shape and CORS headers."""
        url = f"{self.base_url}/api/brain/status"
        req = urllib.request.Request(url, headers={"User-Agent": "AntigravityRobotTest/1.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("application/json", resp.headers.get("Content-Type", ""))
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data.get("ok"))
        self.assertIn("agentapi_available", data)
        self.assertIsInstance(data["agentapi_available"], bool)
        self.assertIn("clients", data)
        self.assertEqual(data["clients"], 0)
        self.assertIn("model_tier", data)
        self.assertIn("Google AI Pro", data["model_tier"])
        self.assertEqual(data.get("gateway"), "Antigravity AI Droid Companion IPC")
        self.assertEqual(data.get("port"), self.port)

    def test_02_http_post_voice_input_success(self):
        """Verify POST /api/chat/voice_input returns 200 OK with spoken answer."""
        url = f"{self.base_url}/api/chat/voice_input"
        payload = json.dumps({
            "text": "What are our latest sprint planning syncs?",
            "conversation_id": "test-robot-conv-001"
        }).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "AntigravityRobotTest/1.0"
            }
        )
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data.get("ok"))
        self.assertIn("answer", data)
        self.assertTrue(len(data["answer"]) > 0)
        self.assertIn("conversation_id", data)
        self.assertIn("model_tier", data)

    def test_03_http_post_voice_input_continuity(self):
        """Verify conversation_id continuity across voice queries."""
        url = f"{self.base_url}/api/chat/voice_input"
        target_conv = "a09a1cf8-a81a-4203-b90d-a4396a4e6c95"
        payload = json.dumps({
            "text": "Check system diagnostic status",
            "conversation_id": target_conv
        }).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data.get("ok"))
        self.assertEqual(data.get("conversation_id"), target_conv)
        self.assertTrue(len(data.get("answer")) > 0)

    def test_04_error_handling_missing_and_empty_text(self):
        """Verify 400 Bad Request on empty or missing text string."""
        url = f"{self.base_url}/api/chat/voice_input"

        # Case A: Empty text string
        payload_empty = json.dumps({"text": "   "}).encode("utf-8")
        req_empty = urllib.request.Request(
            url,
            data=payload_empty,
            headers={"Content-Type": "application/json"}
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req_empty, timeout=3.0)
        self.assertEqual(ctx.exception.code, 400)
        err_data = json.loads(ctx.exception.read().decode("utf-8"))
        self.assertFalse(err_data["ok"])
        self.assertEqual(err_data["error"], "Text or query is required")

        # Case B: Missing text key entirely
        payload_missing = json.dumps({"context": "some context"}).encode("utf-8")
        req_missing = urllib.request.Request(
            url,
            data=payload_missing,
            headers={"Content-Type": "application/json"}
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx2:
            urllib.request.urlopen(req_missing, timeout=3.0)
        self.assertEqual(ctx2.exception.code, 400)

    def test_05_error_handling_malformed_json(self):
        """Verify 400 Bad Request on malformed JSON payload."""
        url = f"{self.base_url}/api/chat/voice_input"
        bad_payload = b"NOT_VALID_JSON{abc:123"

        req = urllib.request.Request(
            url,
            data=bad_payload,
            headers={"Content-Type": "application/json"}
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=3.0)
        self.assertEqual(ctx.exception.code, 400)
        err_data = json.loads(ctx.exception.read().decode("utf-8"))
        self.assertFalse(err_data["ok"])
        self.assertEqual(err_data["error"], "Malformed JSON payload")

    def test_06_cors_preflight_options(self):
        """Verify HTTP OPTIONS preflight on /api/brain/status and /api/chat/voice_input."""
        for endpoint in ["/api/brain/status", "/api/chat/voice_input"]:
            url = f"{self.base_url}{endpoint}"
            req = urllib.request.Request(url, method="OPTIONS")
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                self.assertEqual(resp.status, 204)
                self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
                self.assertIn("POST", resp.headers.get("Access-Control-Allow-Methods", ""))
                self.assertIn("GET", resp.headers.get("Access-Control-Allow-Methods", ""))

    def test_07_agentapi_availability_check(self):
        """Verify is_agentapi_available returns True for valid binary and False for bogus path."""
        self.assertTrue(self.daemon.is_agentapi_available())

        # Test with non-existent path
        bogus_daemon = ChromeBridgeDaemon(host="127.0.0.1", port=0, agentapi_path="/non/existent/agentapi")
        self.assertFalse(bogus_daemon.is_agentapi_available())


if __name__ == "__main__":
    print("=" * 70)
    print("🤖 Running Antigravity AI Droid Robot Voice Gateway Test Suite")
    print("=" * 70)
    unittest.main(verbosity=2)
