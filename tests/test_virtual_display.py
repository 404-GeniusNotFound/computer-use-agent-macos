#!/usr/bin/env python3
"""
🧪 Test Suite: macOS Headless Virtual Display & PiP Live Preview
Antigravity-OS Universal Display & HUD Subsystems

Validates:
  1. VirtualDisplayManager headless 1080p display creation and geometry bounds.
  2. Clean destruction and lifecycle management of CGVirtualDisplay.
  3. Context manager support for VirtualDisplayManager.
  4. PiPController non-activating floating live preview overlay lifecycle.
  5. AppKit non-activating properties (.nonactivatingPanel, canBecomeKey=False).
"""

import os
import sys
import unittest

# Path resolution
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from display.virtual_display import VirtualDisplayManager
from hud.pip_controller import PiPController


class TestVirtualDisplayAndPiP(unittest.TestCase):
    """Unit tests for VirtualDisplayManager and PiPController."""

    def test_01_create_virtual_display_mock(self):
        """Assert virtual display creation returns valid display ID and 1080p resolution."""
        mgr = VirtualDisplayManager(width=1920, height=1080, mock=True)
        res = mgr.create_virtual_display()
        self.assertTrue(res.get("ok"))
        self.assertGreater(res.get("display_id"), 0)
        self.assertEqual(res.get("width"), 1920)
        self.assertEqual(res.get("height"), 1080)
        self.assertTrue(mgr.is_active)

    def test_02_virtual_display_bounds(self):
        """Assert get_display_bounds returns expected coordinate rectangle."""
        mgr = VirtualDisplayManager(width=1920, height=1080, mock=True)
        mgr.create_virtual_display()
        bounds = mgr.get_display_bounds()
        self.assertEqual(bounds.get("w"), 1920.0)
        self.assertEqual(bounds.get("h"), 1080.0)
        self.assertEqual(bounds.get("x"), 2560.0)
        self.assertEqual(bounds.get("y"), 0.0)

    def test_03_destroy_virtual_display(self):
        """Assert destroy_virtual_display deactivates display and resets ID."""
        mgr = VirtualDisplayManager(mock=True)
        mgr.create_virtual_display()
        self.assertTrue(mgr.is_active)

        dest_res = mgr.destroy_virtual_display()
        self.assertTrue(dest_res.get("ok"))
        self.assertFalse(mgr.is_active)
        self.assertEqual(mgr.display_id, 0)

    def test_04_virtual_display_context_manager(self):
        """Assert context manager creates and tears down virtual display cleanly."""
        with VirtualDisplayManager(mock=True) as mgr:
            self.assertTrue(mgr.is_active)
            self.assertGreater(mgr.display_id, 0)
        self.assertFalse(mgr.is_active)

    def test_05_pip_controller_lifecycle(self):
        """Assert PiPController show, running status, and hide operate cleanly."""
        pip = PiPController(mock=True)
        self.assertFalse(pip.is_running())

        show_res = pip.show()
        self.assertTrue(show_res.get("ok"))
        self.assertTrue(show_res.get("nonactivating"))
        self.assertFalse(show_res.get("canBecomeKey"))
        self.assertFalse(show_res.get("canBecomeMain"))
        self.assertTrue(pip.is_running())

        hide_res = pip.hide()
        self.assertTrue(hide_res.get("ok"))
        self.assertFalse(pip.is_running())


if __name__ == "__main__":
    unittest.main()
