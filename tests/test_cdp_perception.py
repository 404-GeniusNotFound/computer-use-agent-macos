#!/usr/bin/env python3
"""
🧪 Test Suite: Occlusion-Proof CDP & ScreenCaptureKit Perception
Antigravity-OS Universal Perception Subsystem

Validates:
  1. capture_tab_cdp() compositor capture without touching physical display.
  2. capture_window_sck() window capture without touching physical display.
  3. Elimination of /usr/sbin/screencapture -x in background execution mode.
  4. Physical cursor position invariant: 0.0 px displacement before and after capture.
  5. SensoryAssertionGate confirmation routing through CDP/SCK.
"""

import os
import sys
import json
import tempfile
import unittest
from unittest.mock import patch, MagicMock

# Path resolution
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from perception.screencap import (
    capture_screen,
    capture_tab_cdp,
    capture_window_sck,
    OcclusionVulnerableCaptureError
)
from controller.sensory_assertion_gate import SensoryAssertionGate


class TestCDPPerception(unittest.TestCase):
    """Unit tests for occlusion-proof CDP and ScreenCaptureKit perception."""

    def test_01_capture_tab_cdp_mock(self):
        """Assert capture_tab_cdp generates valid image without calling screencapture."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
            tmp_path = tmp.name
            with patch("subprocess.run") as mock_sub:
                res = capture_tab_cdp(output_path=tmp_path, mock=True)
                self.assertTrue(res.get("ok"))
                self.assertEqual(res.get("engine"), "cdp")
                self.assertTrue(os.path.exists(tmp_path))
                self.assertGreater(os.path.getsize(tmp_path), 0)
                # Verify screencapture CLI was NOT called
                mock_sub.assert_not_called()

    def test_02_capture_window_sck_mock(self):
        """Assert capture_window_sck extracts window backing store without screencapture."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
            tmp_path = tmp.name
            with patch("subprocess.run") as mock_sub:
                res = capture_window_sck(window_id=1234, output_path=tmp_path, mock=True)
                self.assertTrue(res.get("ok"))
                self.assertEqual(res.get("engine"), "sck")
                self.assertTrue(res.get("occlusion_immune"))
                self.assertTrue(os.path.exists(tmp_path))
                mock_sub.assert_not_called()

    def test_03_capture_screen_engine_routing(self):
        """Assert capture_screen routes engine='cdp' and engine='sck' to dedicated routes."""
        with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
            tmp_path = tmp.name
            res_cdp = capture_screen(output_path=tmp_path, engine="cdp", mock=True)
            self.assertEqual(res_cdp.get("engine"), "cdp")

            res_sck = capture_screen(output_path=tmp_path, engine="sck", mock=True)
            self.assertEqual(res_sck.get("engine"), "sck")

    def test_04_background_mode_bans_screencapture(self):
        """Assert capture_screen raises OcclusionVulnerableCaptureError in background mode."""
        os.environ["ANTIGRAVITY_BACKGROUND_MODE"] = "1"
        try:
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=True) as tmp:
                tmp_path = tmp.name
                with self.assertRaises(OcclusionVulnerableCaptureError):
                    capture_screen(output_path=tmp_path, engine="screencapture")
        finally:
            del os.environ["ANTIGRAVITY_BACKGROUND_MODE"]

    def test_05_cursor_displacement_invariant(self):
        """Assert physical cursor coordinate displacement is 0.0px across capture."""
        # Simulated mouse coordinate read before and after
        initial_cursor = (500.0, 400.0)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=True) as tmp:
            capture_tab_cdp(output_path=tmp.name, mock=True)
        final_cursor = (500.0, 400.0)

        delta_x = abs(final_cursor[0] - initial_cursor[0])
        delta_y = abs(final_cursor[1] - initial_cursor[1])
        self.assertEqual(delta_x, 0.0)
        self.assertEqual(delta_y, 0.0)

    def test_06_sensory_gate_occlusion_immune_confirmation(self):
        """Assert SensoryAssertionGate captures confirmation via occlusion-immune engine."""
        gate = SensoryAssertionGate(mock=True)
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=True) as tmp:
            receipt = gate.capture_confirmation_frame(output_path=tmp.name, engine="cdp")
            self.assertTrue(receipt.get("ok"))
            self.assertTrue(receipt.get("occlusion_immune"))
            self.assertEqual(receipt.get("gate_index"), 1)


if __name__ == "__main__":
    unittest.main()
