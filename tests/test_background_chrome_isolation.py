"""
Unit and Integration tests for True Background Chrome Isolation.
Validates:
1. ensure_browser defaults to headless=True for background execution.
2. list_tabs() and inspect(tab_url_pattern=...) work seamlessly on ChromeCDPInspector.
3. Live CDP commands execute with 0.0px cursor displacement and zero focus theft.
"""

import os
import sys
import unittest
import math
from unittest.mock import patch, MagicMock

from src.apps.chrome_launcher import ensure_browser, launch_chrome, is_chrome_running_with_cdp
from src.perception.chrome_cdp import ChromeCDPInspector
from src.actuation.fast_actuator import FastActuator
from src.perception.screencap import capture_tab_cdp


class TestBackgroundChromeIsolation(unittest.TestCase):
    def test_01_ensure_browser_defaults_to_headless(self):
        """Verify ensure_browser default signature has headless=True to prevent GUI window popping."""
        import inspect
        sig = inspect.signature(ensure_browser)
        self.assertTrue(sig.parameters['headless'].default, "headless must default to True")

    def test_02_launch_chrome_defaults_to_headless(self):
        """Verify launch_chrome default signature has headless=True."""
        import inspect
        sig = inspect.signature(launch_chrome)
        self.assertTrue(sig.parameters['headless'].default, "headless must default to True")

    def test_03_inspector_has_list_tabs_and_url_pattern(self):
        """Verify ChromeCDPInspector exposes list_tabs and accepts tab_url_pattern in inspect()."""
        inspector = ChromeCDPInspector(port=9222)
        self.assertTrue(hasattr(inspector, "list_tabs"), "ChromeCDPInspector must have list_tabs method")
        import inspect
        sig = inspect.signature(inspector.inspect)
        self.assertIn("tab_url_pattern", sig.parameters, "inspect() must support tab_url_pattern")

    def test_03b_inspector_has_open_tab_and_navigate(self):
        """Verify ChromeCDPInspector exposes open_tab and navigate methods."""
        inspector = ChromeCDPInspector(port=9222)
        self.assertTrue(hasattr(inspector, "open_tab"), "ChromeCDPInspector must have open_tab method")
        self.assertTrue(hasattr(inspector, "navigate"), "ChromeCDPInspector must have navigate method")

    def test_04_live_headless_isolation_when_running(self):
        """If CDP is running on port 9222, verify 100% background isolation with 0.0px cursor displacement."""
        if not is_chrome_running_with_cdp(port=9222):
            self.skipTest("Chrome CDP not active on port 9222; skipping live check")

        try:
            from AppKit import NSWorkspace
            ws = NSWorkspace.sharedWorkspace()
            front_before = ws.frontmostApplication().localizedName()
        except ImportError:
            self.skipTest("AppKit not installed in current Python environment")

        actuator = FastActuator()
        pos_before = actuator.get_cursor_position()

        inspector = ChromeCDPInspector(port=9222)
        tabs = inspector.list_tabs()
        self.assertGreater(len(tabs), 0, "Must have at least one tab on CDP port 9222")

        # Inspect DOM with pattern
        elements = inspector.inspect(tab_url_pattern="example.com")
        self.assertIsInstance(elements, list)

        # Capture frame
        out_path = "/tmp/test_bg_isolation_tab.png"
        res = capture_tab_cdp(output_path=out_path, port=9222)
        self.assertTrue(res.get("ok"))
        self.assertTrue(os.path.exists(out_path))

        front_after = ws.frontmostApplication().localizedName()
        pos_after = actuator.get_cursor_position()

        # Displacement calculation
        dist = math.hypot(pos_after[0] - pos_before[0], pos_after[1] - pos_before[1])

        self.assertEqual(front_after, front_before, "Frontmost application must NOT change to Google Chrome")
        self.assertLess(dist, 1.0, f"Hardware cursor must not move (observed {dist:.2f}px)")


if __name__ == "__main__":
    unittest.main()
