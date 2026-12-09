#!/usr/bin/env python3
"""
Unit & Integration Tests for Adaptive Context-Aware Actuator Router
Antigravity-OS Universal Actuation Subsystem

Validates:
  1. Low-latency probe_window_state (<2ms target)
  2. 2D geometry subtraction & occlusion detection
  3. Dynamic routing to VirtualCursorController + FastActuator when VISIBLE
  4. Dynamic routing to CDPActuator / Web Companion DOM execution when MINIMIZED or OCCLUDED
  5. 0.00px cursor displacement & 0 focus theft preservation in background modes
"""

import os
import sys
import time
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.actuation.adaptive_actuator_router import (
    WindowState,
    subtract_rect,
    compute_visible_area,
    rect_from_cg_bounds,
    is_window_minimized_ax,
    is_window_minimized_applescript,
    probe_window_state,
    AdaptiveActuator,
    _PID_CACHE,
    get_pid_fast,
)


class TestWindowStateAndGeometry(unittest.TestCase):
    """Unit tests for WindowState enum and 2D occlusion geometry engine."""

    def test_window_state_enum_members(self):
        self.assertEqual(WindowState.VISIBLE, "VISIBLE")
        self.assertEqual(WindowState.MINIMIZED, "MINIMIZED")
        self.assertEqual(WindowState.OCCLUDED, "OCCLUDED")
        self.assertEqual(WindowState.NOT_FOUND, "NOT_FOUND")
        self.assertEqual(len(WindowState), 4)

    def test_subtract_rect_disjoint(self):
        a = (0.0, 0.0, 100.0, 100.0)
        b = (200.0, 200.0, 300.0, 300.0)
        res = subtract_rect(a, b)
        self.assertEqual(res, [a])

    def test_subtract_rect_full_overlap(self):
        a = (50.0, 50.0, 100.0, 100.0)
        b = (0.0, 0.0, 200.0, 200.0)
        res = subtract_rect(a, b)
        self.assertEqual(res, [])

    def test_subtract_rect_partial_slice(self):
        # b covers left half of a
        a = (0.0, 0.0, 100.0, 100.0)
        b = (0.0, 0.0, 50.0, 100.0)
        res = subtract_rect(a, b)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0], (50.0, 0.0, 100.0, 100.0))

    def test_compute_visible_area_unoccluded(self):
        target = (0.0, 0.0, 1000.0, 800.0)
        area = compute_visible_area(target, [])
        self.assertAlmostEqual(area, 800000.0)

    def test_compute_visible_area_full_occlusion(self):
        target = (100.0, 100.0, 900.0, 700.0)
        occluder = (0.0, 0.0, 1920.0, 1080.0)
        area = compute_visible_area(target, [occluder])
        self.assertEqual(area, 0.0)

    def test_compute_visible_area_multi_foreground_occlusion(self):
        # Two side-by-side windows covering the target completely
        target = (0.0, 0.0, 1000.0, 1000.0)
        occ1 = (0.0, 0.0, 500.0, 1000.0)
        occ2 = (500.0, 0.0, 1000.0, 1000.0)
        area = compute_visible_area(target, [occ1, occ2])
        self.assertEqual(area, 0.0)

    def test_rect_from_cg_bounds(self):
        bounds = {"X": 100.0, "Y": 200.0, "Width": 800.0, "Height": 600.0}
        rect = rect_from_cg_bounds(bounds)
        self.assertEqual(rect, (100.0, 200.0, 900.0, 800.0))
        self.assertIsNone(rect_from_cg_bounds({"X": 0, "Y": 0, "Width": 0, "Height": 0}))
        self.assertIsNone(rect_from_cg_bounds({}))


class TestProbeWindowState(unittest.TestCase):
    """Unit tests for probe_window_state logic with mocks and latency profiling."""

    def setUp(self):
        _PID_CACHE.clear()

    @patch("src.actuation.adaptive_actuator_router.get_pid_fast")
    def test_probe_not_found_when_no_pid(self, mock_pid_fast):
        mock_pid_fast.return_value = 0
        state = probe_window_state("GhostApplicationX")
        self.assertEqual(state, WindowState.NOT_FOUND)

    @patch("src.actuation.adaptive_actuator_router.get_pid_fast")
    @patch("src.actuation.adaptive_actuator_router.is_window_minimized_ax")
    def test_probe_minimized_via_ax(self, mock_ax_min, mock_pid_fast):
        mock_pid_fast.return_value = 12345
        mock_ax_min.return_value = True
        state = probe_window_state("Google Chrome")
        self.assertEqual(state, WindowState.MINIMIZED)

    @patch("src.actuation.adaptive_actuator_router.get_pid_fast")
    @patch("src.actuation.adaptive_actuator_router.is_window_minimized_ax")
    @patch("src.actuation.adaptive_actuator_router.Quartz")
    def test_probe_when_ax_returns_none(self, mock_quartz, mock_ax_min, mock_pid_fast):
        mock_pid_fast.return_value = 12345
        mock_ax_min.return_value = None
        mock_quartz.kCGWindowListOptionOnScreenOnly = 1
        mock_quartz.kCGWindowListExcludeDesktopElements = 2
        mock_quartz.kCGNullWindowID = 0
        mock_quartz.CGWindowListCopyWindowInfo.return_value = []
        state = probe_window_state("Google Chrome")
        self.assertEqual(state, WindowState.OCCLUDED)

    @patch("src.actuation.adaptive_actuator_router.get_pid_fast")
    @patch("src.actuation.adaptive_actuator_router.is_window_minimized_ax")
    @patch("src.actuation.adaptive_actuator_router.Quartz")
    def test_probe_occluded_offscreen(self, mock_quartz, mock_ax_min, mock_pid_fast):
        mock_pid_fast.return_value = 12345
        mock_ax_min.return_value = False
        # Window not in on-screen list
        mock_quartz.kCGWindowListOptionOnScreenOnly = 1
        mock_quartz.kCGWindowListExcludeDesktopElements = 2
        mock_quartz.kCGNullWindowID = 0
        mock_quartz.CGWindowListCopyWindowInfo.return_value = []

        state = probe_window_state("Google Chrome")
        self.assertEqual(state, WindowState.OCCLUDED)

    @patch("src.actuation.adaptive_actuator_router.get_pid_fast")
    @patch("src.actuation.adaptive_actuator_router.is_window_minimized_ax")
    @patch("src.actuation.adaptive_actuator_router.Quartz")
    def test_probe_occluded_by_foreground_windows(self, mock_quartz, mock_ax_min, mock_pid_fast):
        mock_pid_fast.return_value = 12345
        mock_ax_min.return_value = False

        mock_quartz.kCGWindowListOptionOnScreenOnly = 1
        mock_quartz.kCGWindowListExcludeDesktopElements = 2
        mock_quartz.kCGNullWindowID = 0
        mock_quartz.kCGWindowOwnerPID = "kCGWindowOwnerPID"
        mock_quartz.kCGWindowOwnerName = "kCGWindowOwnerName"
        mock_quartz.kCGWindowLayer = "kCGWindowLayer"
        mock_quartz.kCGWindowBounds = "kCGWindowBounds"

        # Foreground window covering target completely
        fg_window = {
            "kCGWindowOwnerPID": 99999,
            "kCGWindowOwnerName": "CoveringApp",
            "kCGWindowLayer": 0,
            "kCGWindowBounds": {"X": 0.0, "Y": 0.0, "Width": 1920.0, "Height": 1080.0}
        }
        target_window = {
            "kCGWindowOwnerPID": 12345,
            "kCGWindowOwnerName": "Google Chrome",
            "kCGWindowLayer": 0,
            "kCGWindowBounds": {"X": 100.0, "Y": 100.0, "Width": 800.0, "Height": 600.0}
        }
        mock_quartz.CGWindowListCopyWindowInfo.return_value = [fg_window, target_window]

        state = probe_window_state("Google Chrome")
        self.assertEqual(state, WindowState.OCCLUDED)

    @patch("src.actuation.adaptive_actuator_router.get_pid_fast")
    @patch("src.actuation.adaptive_actuator_router.is_window_minimized_ax")
    @patch("src.actuation.adaptive_actuator_router.Quartz")
    def test_probe_visible_when_frontmost(self, mock_quartz, mock_ax_min, mock_pid_fast):
        mock_pid_fast.return_value = 12345
        mock_ax_min.return_value = False

        mock_quartz.kCGWindowListOptionOnScreenOnly = 1
        mock_quartz.kCGWindowListExcludeDesktopElements = 2
        mock_quartz.kCGNullWindowID = 0
        mock_quartz.kCGWindowOwnerPID = "kCGWindowOwnerPID"
        mock_quartz.kCGWindowOwnerName = "kCGWindowOwnerName"
        mock_quartz.kCGWindowLayer = "kCGWindowLayer"
        mock_quartz.kCGWindowBounds = "kCGWindowBounds"

        target_window = {
            "kCGWindowOwnerPID": 12345,
            "kCGWindowOwnerName": "Google Chrome",
            "kCGWindowLayer": 0,
            "kCGWindowBounds": {"X": 100.0, "Y": 100.0, "Width": 800.0, "Height": 600.0}
        }
        mock_quartz.CGWindowListCopyWindowInfo.return_value = [target_window]

        state = probe_window_state("Google Chrome")
        self.assertEqual(state, WindowState.VISIBLE)

    @patch("src.actuation.adaptive_actuator_router.get_pid_fast")
    @patch("src.actuation.adaptive_actuator_router.is_window_minimized_ax")
    @patch("src.actuation.adaptive_actuator_router.Quartz")
    def test_probe_visible_when_partially_occluded(self, mock_quartz, mock_ax_min, mock_pid_fast):
        mock_pid_fast.return_value = 12345
        mock_ax_min.return_value = False

        mock_quartz.kCGWindowListOptionOnScreenOnly = 1
        mock_quartz.kCGWindowListExcludeDesktopElements = 2
        mock_quartz.kCGNullWindowID = 0
        mock_quartz.kCGWindowOwnerPID = "kCGWindowOwnerPID"
        mock_quartz.kCGWindowOwnerName = "kCGWindowOwnerName"
        mock_quartz.kCGWindowLayer = "kCGWindowLayer"
        mock_quartz.kCGWindowBounds = "kCGWindowBounds"

        # Foreground window covering only 10%
        small_fg = {
            "kCGWindowOwnerPID": 99999,
            "kCGWindowOwnerName": "SmallNote",
            "kCGWindowLayer": 0,
            "kCGWindowBounds": {"X": 100.0, "Y": 100.0, "Width": 100.0, "Height": 60.0}
        }
        target_window = {
            "kCGWindowOwnerPID": 12345,
            "kCGWindowOwnerName": "Google Chrome",
            "kCGWindowLayer": 0,
            "kCGWindowBounds": {"X": 100.0, "Y": 100.0, "Width": 800.0, "Height": 600.0}
        }
        mock_quartz.CGWindowListCopyWindowInfo.return_value = [small_fg, target_window]

        state = probe_window_state("Google Chrome")
        self.assertEqual(state, WindowState.VISIBLE)

    def test_probe_window_state_latency_under_2ms(self):
        """Validates that probe_window_state executes in <2ms on macOS."""
        # Warmup
        probe_window_state("Google Chrome")

        iterations = 50
        t0 = time.perf_counter()
        for _ in range(iterations):
            probe_window_state("Google Chrome")
        elapsed_ms = (time.perf_counter() - t0) / iterations * 1000.0

        print(f"\n[BENCHMARK] probe_window_state mean latency: {elapsed_ms:.3f}ms")
        self.assertLess(elapsed_ms, 2.0, f"probe_window_state exceeded 2ms latency target: {elapsed_ms:.3f}ms")


class TestAdaptiveActuatorRouting(unittest.TestCase):
    """Validates AdaptiveActuator dynamic routing between Visible and Background modes."""

    def test_click_routes_to_virtual_cursor_when_visible(self):
        actuator = AdaptiveActuator(
            state_probe=lambda app: WindowState.VISIBLE,
            mock=True
        )
        res = actuator.click(target_x=350.0, target_y=450.0, selector="#submit")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "visible_virtual_cursor")
        self.assertEqual(res["state"], "VISIBLE")
        self.assertTrue(res["is_trusted"])
        self.assertEqual(res["cursor_displacement_px"], 0.0)
        self.assertFalse(res["focus_stolen"])
        self.assertEqual(actuator.last_routed_mode, "visible_virtual_cursor")

        # Verify Virtual Cursor Controller recorded Bézier glide and pulse
        vc_history = actuator.virtual_cursor_controller._history
        glide_cmds = [c for c in vc_history if c.get("cmd") == "glide"]
        pulse_cmds = [c for c in vc_history if c.get("cmd") == "pulse"]
        self.assertGreaterEqual(len(glide_cmds), 1)
        self.assertGreaterEqual(len(pulse_cmds), 1)
        self.assertEqual(glide_cmds[-1]["to"], [350.0, 450.0])

    def test_type_text_routes_to_fast_actuator_when_visible(self):
        actuator = AdaptiveActuator(
            state_probe=lambda app: WindowState.VISIBLE,
            mock=True
        )
        res = actuator.type_text("Hello Visible World", selector="#input-field")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "visible_virtual_cursor")
        self.assertEqual(res["state"], "VISIBLE")
        self.assertEqual(res["text"], "Hello Visible World")
        self.assertEqual(actuator.last_routed_mode, "visible_virtual_cursor")

    def test_click_routes_to_cdp_when_minimized(self):
        actuator = AdaptiveActuator(
            state_probe=lambda app: WindowState.MINIMIZED,
            mock=True
        )
        res = actuator.click(target_x=200.0, target_y=300.0, selector="#docked-btn")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "cdp_virtual")
        self.assertEqual(res["state"], "MINIMIZED")
        self.assertFalse(res["is_trusted"])  # DOM virtual click
        self.assertEqual(res["cursor_displacement_px"], 0.0)
        self.assertFalse(res["focus_stolen"])
        self.assertEqual(actuator.last_routed_mode, "cdp_virtual")

        # Verify CDP actuator received virtual events without touching hardware
        cdp_events = actuator.cdp_actuator.dispatched_events
        methods = [e["method"] for e in cdp_events]
        self.assertIn("Runtime.evaluate", methods)
        self.assertIn("Input.dispatchMouseEvent", methods)

    def test_type_text_routes_to_cdp_when_minimized(self):
        actuator = AdaptiveActuator(
            state_probe=lambda app: WindowState.MINIMIZED,
            mock=True
        )
        res = actuator.type_text("Background Typing", selector="#query-box")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "cdp_virtual")
        self.assertEqual(res["state"], "MINIMIZED")
        self.assertEqual(res["text"], "Background Typing")
        self.assertEqual(res["cursor_displacement_px"], 0.0)
        self.assertFalse(res["focus_stolen"])
        self.assertEqual(actuator.last_routed_mode, "cdp_virtual")

        # Verify CDP actuator received insertText
        cdp_events = actuator.cdp_actuator.dispatched_events
        methods = [e["method"] for e in cdp_events]
        self.assertIn("Input.insertText", methods)

    def test_click_routes_to_cdp_when_occluded(self):
        actuator = AdaptiveActuator(
            state_probe=lambda app: WindowState.OCCLUDED,
            mock=True
        )
        res = actuator.click(target_x=100.0, target_y=200.0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "cdp_virtual")
        self.assertEqual(res["state"], "OCCLUDED")
        self.assertEqual(actuator.last_routed_mode, "cdp_virtual")

    def test_type_text_routes_to_cdp_when_occluded(self):
        actuator = AdaptiveActuator(
            state_probe=lambda app: WindowState.OCCLUDED,
            mock=True
        )
        res = actuator.type_text("Occluded Input")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "cdp_virtual")
        self.assertEqual(res["state"], "OCCLUDED")
        self.assertEqual(actuator.last_routed_mode, "cdp_virtual")

    def test_actions_when_window_not_found(self):
        actuator = AdaptiveActuator(
            state_probe=lambda app: WindowState.NOT_FOUND,
            mock=True
        )
        res_click = actuator.click(target_x=100.0, target_y=100.0)
        self.assertFalse(res_click["ok"])
        self.assertEqual(res_click["mode"], "not_found")
        self.assertIn("not found", res_click["error"])

        res_type = actuator.type_text("test")
        self.assertFalse(res_type["ok"])
        self.assertEqual(res_type["mode"], "not_found")
        self.assertIn("not found", res_type["error"])

    def test_dynamic_auto_switching(self):
        """Validates that a single AdaptiveActuator instance auto-switches modes dynamically."""
        current_state = WindowState.VISIBLE

        def dynamic_probe(app):
            nonlocal current_state
            return current_state

        actuator = AdaptiveActuator(state_probe=dynamic_probe, mock=True)

        # 1. First action: window is VISIBLE -> Mode A
        res1 = actuator.click(100.0, 100.0)
        self.assertEqual(res1["mode"], "visible_virtual_cursor")

        # 2. Window gets minimized by user -> Mode B
        current_state = WindowState.MINIMIZED
        res2 = actuator.click(200.0, 200.0, selector="#btn")
        self.assertEqual(res2["mode"], "cdp_virtual")

        # 3. Window restored to screen -> Mode A
        current_state = WindowState.VISIBLE
        res3 = actuator.type_text("Back on screen")
        self.assertEqual(res3["mode"], "visible_virtual_cursor")

        # 4. Window occluded by other windows -> Mode B
        current_state = WindowState.OCCLUDED
        res4 = actuator.type_text("Occluded again")
        self.assertEqual(res4["mode"], "cdp_virtual")

    def test_context_manager_lifecycle(self):
        with AdaptiveActuator(mock=True) as actuator:
            self.assertIsNotNone(actuator)
            state = actuator.get_state()
            self.assertIn(state, [WindowState.VISIBLE, WindowState.MINIMIZED, WindowState.OCCLUDED, WindowState.NOT_FOUND])


if __name__ == "__main__":
    unittest.main()
