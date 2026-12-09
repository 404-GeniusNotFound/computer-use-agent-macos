import json
#!/usr/bin/env python3
"""
🧪 Test Suite: VirtualSessionGuard & Zero-Focus Window Invariants
Antigravity-OS Universal Actuation Subsystem

Validates:
  1. Permanent elimination of AppleScript activate and auto_raise=True.
  2. VirtualSessionGuard browser CDP readiness assertion without window raising.
  3. VirtualSessionGuard native window readiness assertion without window raising.
  4. Non-activating invariants and graceful error handling when targets are unreachable.
"""

import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Path resolution
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from actuation.window_focus_guard import (
    VirtualSessionGuard,
    assert_frontmost_window
)


class TestVirtualSessionGuard(unittest.TestCase):
    """Unit tests for VirtualSessionGuard and zero-focus assertions."""

    def test_01_auto_raise_permanently_forbidden(self):
        """Assert that assert_frontmost_window(auto_raise=True) raises RuntimeError."""
        with self.assertRaises(RuntimeError) as ctx:
            assert_frontmost_window("Google Chrome", auto_raise=True)
        self.assertIn("auto_raise=True is permanently disabled", str(ctx.exception))

    def test_02_frontmost_window_read_only(self):
        """Assert that assert_frontmost_window(auto_raise=False) inspects without raising."""
        with patch("subprocess.run") as mock_sub:
            mock_sub.return_value = MagicMock(stdout="Antigravity IDE\n", returncode=0)
            res = assert_frontmost_window("Google Chrome", auto_raise=False)
            self.assertFalse(res.get("verified"))
            self.assertEqual(res.get("current_app"), "Antigravity IDE")
            self.assertTrue(res.get("zero_focus_stealing"))
            # Confirm no second osascript call with 'activate' was run
            self.assertEqual(mock_sub.call_count, 1)

    def test_03_virtual_session_guard_mock_browser_ready(self):
        """Assert VirtualSessionGuard reports ready in mock mode."""
        guard = VirtualSessionGuard(target_type="browser", mock=True)
        res = guard.assert_ready()
        self.assertTrue(res.get("verified"))
        self.assertTrue(res.get("ready"))
        self.assertTrue(res.get("occlusion_immune"))
        self.assertTrue(res.get("background"))
        self.assertEqual(res.get("target_type"), "browser")

    def test_04_virtual_session_guard_mock_native_ready(self):
        """Assert VirtualSessionGuard reports ready for native target in mock mode."""
        guard = VirtualSessionGuard(target_type="native", expected_app="Keynote", mock=True)
        res = guard.assert_ready()
        self.assertTrue(res.get("verified"))
        self.assertTrue(res.get("ready"))
        self.assertTrue(res.get("background"))
        self.assertEqual(res.get("app"), "Keynote")

    def test_05_virtual_session_guard_unreachable_endpoint(self):
        """Assert VirtualSessionGuard gracefully returns verified=False when port unreachable."""
        guard = VirtualSessionGuard(
            target_type="browser",
            port=65432,
            timeout=0.2,
            mock=False
        )
        res = guard.assert_ready()
        self.assertFalse(res.get("verified"))
        self.assertFalse(res.get("ready"))
        self.assertIn("unreachable", res.get("error", "").lower())
        self.assertTrue(res.get("background"))

    def test_06_virtual_session_guard_cdp_tab_discovery(self):
        """Assert VirtualSessionGuard parses matching CDP tab targets."""
        mock_targets = [
            {"id": "tab-1", "type": "page", "url": "https://example.com", "title": "Example"},
            {
                "id": "tab-2",
                "type": "page",
                "url": "https://docs.google.com/presentation/d/deck123/edit",
                "title": "My Pitch Deck",
                "webSocketDebuggerUrl": "ws://127.0.0.1:9222/devtools/page/tab-2"
            }
        ]
        with patch("urllib.request.urlopen") as mock_url:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps(mock_targets).encode("utf-8")
            mock_url.return_value.__enter__.return_value = mock_resp

            guard = VirtualSessionGuard(
                target_type="browser",
                expected_url_substring="docs.google.com/presentation",
                mock=False
            )
            res = guard.assert_ready()
            self.assertTrue(res.get("verified"))
            self.assertTrue(res.get("ready"))
            self.assertEqual(res.get("tab_id"), "tab-2")
            self.assertTrue(res.get("has_websocket"))


if __name__ == "__main__":
    unittest.main()
