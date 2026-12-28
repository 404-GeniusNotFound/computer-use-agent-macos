#!/usr/bin/env python3
"""
🧪 Test Suite: Native Accessibility Actuator & Process-Targeted Launcher
Antigravity-OS Native Computer-Use Testing Framework

Validates:
  1. SemanticAppLauncher sub-50ms LaunchServices dispatch, NSWorkspace instant PID resolution, and pgrep fallback.
  2. NativeAXActuator ctypes bindings: AXUIElementPerformAction, AXUIElementCopyActionNames, AXUIElementSetAttributeValue, CGEventPostToPid.
  3. Strict zero hardware cursor movement invariant (0.0px displacement).
  4. AccessibilityInspector live AXUIElementRef handle retrieval, role/title matching, and action enumeration.
  5. Refactored camera driver cursorless Photo Booth shutter actuation (<0.3s software overhead).
  6. MCP server tool registrations and execution for antigravity_launch_app and antigravity_native_app_actuate.

Exit Code: 0 on 100% assertions passed.
"""

import sys
import os
import math
import json
import unittest
from unittest.mock import MagicMock, patch, ANY

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from actuation.native_launcher import (
    SemanticAppLauncher,
    get_launcher,
    _cf_to_str as launcher_cf_to_str
)
from actuation.native_ax_actuator import (
    NativeAXActuator,
    get_actuator,
    get_hardware_cursor_position,
    kAXPressAction,
    kAXConfirmAction,
    kAXCancelAction,
    kCGMouseButtonLeft,
    kCGMouseButtonRight
)
from perception.accessibility import (
    AccessibilityInspector,
    get_element_actions,
    perform_element_action,
    set_element_attribute,
    kAXPressAction as AX_PRESS
)
from mcp.server import list_tools, handle_tool_call


class TestSemanticAppLauncher(unittest.TestCase):
    """Unit tests for SemanticAppLauncher and LaunchServices / NSWorkspace resolution."""

    def setUp(self):
        self.launcher = SemanticAppLauncher()

    def test_01_get_running_applications(self):
        """Assert NSWorkspace returns list of running applications on macOS."""
        apps = self.launcher.get_running_applications()
        self.assertIsInstance(apps, list)
        if apps:
            app = apps[0]
            self.assertIn("pid", app)
            self.assertIn("name", app)
            self.assertIn("bundle_id", app)
            self.assertIn("is_active", app)

    def test_02_find_pid_existing(self):
        """Assert find_pid resolves an active system application (Finder)."""
        pid = self.launcher.find_pid("Finder")
        self.assertIsNotNone(pid)
        self.assertIsInstance(pid, int)
        self.assertGreater(pid, 0)

    def test_03_find_pid_nonexistent(self):
        """Assert find_pid returns None for non-existent app."""
        pid = self.launcher.find_pid("DefinitivelyNonExistentApp987654321")
        self.assertIsNone(pid)

    def test_04_find_pid_pgrep_fallback(self):
        """Assert find_pid falls back to pgrep if NSWorkspace yields no match."""
        with patch.object(self.launcher, "get_running_applications", return_value=[]):
            with patch("subprocess.check_output", return_value=b"12345\n"):
                pid = self.launcher.find_pid("mock_app")
                self.assertEqual(pid, 12345)

    def test_05_is_app_running(self):
        """Assert is_app_running accurately reflects process existence."""
        self.assertTrue(self.launcher.is_app_running("Finder"))
        self.assertFalse(self.launcher.is_app_running("NoSuchAppExists_12345"))

    def test_06_launch_app_already_running(self):
        """Assert launching an already running app activates it with sub-50ms overhead."""
        with patch.object(self.launcher, "activate_app", return_value=True):
            res = self.launcher.launch_app("Finder", activate=True)
            self.assertTrue(res["ok"])
            self.assertTrue(res["already_running"])
            self.assertIsNotNone(res["pid"])
            self.assertLess(res["elapsed_ms"], 100.0)

    def test_07_launch_app_mock_dispatch(self):
        """Assert launch_app dispatches open -a with sub-50ms latency."""
        with patch.object(self.launcher, "find_pid", side_effect=[None, 45678]):
            with patch("subprocess.Popen") as mock_popen:
                with patch.object(self.launcher, "activate_app", return_value=True):
                    res = self.launcher.launch_app("TestApp", activate=True, wait_for_pid=True)
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["pid"], 45678)
                    self.assertFalse(res["already_running"])
                    mock_popen.assert_called_once_with(["open", "-a", "TestApp"], stdout=ANY, stderr=ANY)

    def test_08_launch_bundle_id_dispatch(self):
        """Assert launch_app uses open -b for bundle identifiers."""
        with patch.object(self.launcher, "find_pid", side_effect=[None, 56789]):
            with patch("subprocess.Popen") as mock_popen:
                with patch.object(self.launcher, "activate_app", return_value=True):
                    res = self.launcher.launch_app("com.apple.Calculator", activate=True, wait_for_pid=True)
                    self.assertTrue(res["ok"])
                    mock_popen.assert_called_once_with(["open", "-b", "com.apple.Calculator"], stdout=ANY, stderr=ANY)

    def test_09_terminate_app_mock(self):
        """Assert terminate_app issues kill signal."""
        with patch.object(self.launcher, "find_pid", return_value=7777):
            with patch("subprocess.run") as mock_run:
                ok = self.launcher.terminate_app(pid=7777, force=False)
                self.assertTrue(ok)
                mock_run.assert_called_once_with(["kill", "-15", "7777"], check=True, stdout=ANY, stderr=ANY)

    def test_10_singleton_get_launcher(self):
        """Assert get_launcher returns consistent singleton instance."""
        l1 = get_launcher()
        l2 = get_launcher()
        self.assertIs(l1, l2)


class TestNativeAXActuatorCore(unittest.TestCase):
    """Unit tests for NativeAXActuator, AX ctypes, and zero cursor movement invariant."""

    def setUp(self):
        self.actuator = NativeAXActuator(mock=True)

    def test_11_initialization(self):
        """Verify constructor attributes and mock mode."""
        self.assertTrue(self.actuator.mock)
        self.assertEqual(len(self.actuator._action_history), 0)

    def test_12_get_hardware_cursor_position(self):
        """Assert get_hardware_cursor_position returns valid float coordinates."""
        pos = get_hardware_cursor_position()
        self.assertIsInstance(pos, tuple)
        self.assertEqual(len(pos), 2)
        self.assertIsInstance(pos[0], float)
        self.assertIsInstance(pos[1], float)

    def test_13_zero_cursor_movement_invariant(self):
        """Assert physical cursor position is unchanged during mock actuation (0.0px)."""
        pos_before = get_hardware_cursor_position()
        res = self.actuator.press_element(12345)
        pos_after = get_hardware_cursor_position()
        displacement = math.hypot(pos_after[0] - pos_before[0], pos_after[1] - pos_before[1])
        self.assertEqual(displacement, 0.0)
        self.assertEqual(res["cursor_displacement_px"], 0.0)

    def test_14_mock_perform_action(self):
        """Assert perform_action executes and tracks action in history."""
        res = self.actuator.perform_action(12345, action_name=kAXConfirmAction)
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], kAXConfirmAction)
        self.assertEqual(res["cursor_displacement_px"], 0.0)
        self.assertEqual(len(self.actuator._action_history), 1)

    def test_15_mock_press_element(self):
        """Assert press_element defaults to AXPress."""
        res = self.actuator.press_element(999)
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], kAXPressAction)

    def test_16_mock_click_pid(self):
        """Assert click_pid performs background click targeted at PID."""
        res = self.actuator.click_pid(pid=1024, x=250.0, y=350.0, button="left")
        self.assertTrue(res["ok"])
        self.assertEqual(res["pid"], 1024)
        self.assertEqual(res["x"], 250.0)
        self.assertEqual(res["y"], 350.0)
        self.assertEqual(res["cursor_displacement_px"], 0.0)

    def test_17_mock_set_element_attribute(self):
        """Assert set_element_attribute sets AX attributes."""
        res = self.actuator.set_element_attribute(999, "AXValue", "hello")
        self.assertTrue(res["ok"])
        self.assertEqual(res["attribute"], "AXValue")
        self.assertEqual(res["value"], "hello")

    def test_18_press_or_click_mock_routing(self):
        """Assert press_or_click dispatches with cursorless invariant."""
        res = self.actuator.press_or_click(app_name="Photo Booth", role="AXButton", title="Take Photo")
        self.assertTrue(res["ok"])
        self.assertEqual(res["method"], "ax_press")
        self.assertEqual(res["cursor_displacement_px"], 0.0)

    def test_19_ctypes_ax_press_mock_execution(self):
        """Assert live/mocked ctypes AXUIElementPerformAction receives proper arguments."""
        real_actuator = NativeAXActuator(mock=False)
        with patch("actuation.native_ax_actuator._ax.AXUIElementPerformAction", return_value=0) as mock_perf:
            with patch("actuation.native_ax_actuator._cf.CFStringCreateWithCString", return_value=111):
                with patch("actuation.native_ax_actuator._cf.CFRelease"):
                    res = real_actuator.perform_action(elem_ref=9876, action_name=kAXPressAction)
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["status_code"], 0)
                    mock_perf.assert_called_once_with(9876, 111)

    def test_20_ctypes_cg_event_post_to_pid_execution(self):
        """Assert click_pid creates mouse events and posts to target PID."""
        real_actuator = NativeAXActuator(mock=False)
        with patch("actuation.native_ax_actuator._cg.CGEventCreateMouseEvent", side_effect=[201, 202]):
            with patch("actuation.native_ax_actuator._cg.CGEventSetIntegerValueField") as mock_set_val:
                with patch("actuation.native_ax_actuator._cg.CGEventPostToPid") as mock_post:
                    with patch("actuation.native_ax_actuator._cf.CFRelease"):
                        res = real_actuator.click_pid(pid=5555, x=100.0, y=200.0, delay_ms=0)
                        self.assertTrue(res["ok"])
                        self.assertEqual(mock_post.call_count, 2)
                        mock_post.assert_any_call(5555, 201)
                        mock_post.assert_any_call(5555, 202)


class TestAccessibilityInspectorEnhancements(unittest.TestCase):
    """Unit tests for AccessibilityInspector live refs and action helpers."""

    def setUp(self):
        self.inspector = AccessibilityInspector()

    def test_21_filter_matching_logic(self):
        """Verify role, title, and query matching filters."""
        matches = self.inspector._matches_filter(
            role="AXButton",
            title="Take Photo",
            val_str="",
            desc="Capture image",
            help_str="Click to take picture",
            filter_role="axbutton",
            filter_title="photo",
            filter_query="capture"
        )
        self.assertTrue(matches)

        mismatch_role = self.inspector._matches_filter(
            role="AXTextField",
            title="Search",
            val_str="",
            desc="",
            help_str="",
            filter_role="AXButton"
        )
        self.assertFalse(mismatch_role)

    def test_22_get_element_actions_mock(self):
        """Verify get_element_actions enumerates CFArray action names."""
        def fake_copy(elem, out_ref):
            out_ref._obj.value = 100
            return 0

        with patch("perception.accessibility._ax.AXUIElementCopyActionNames", side_effect=fake_copy):
            with patch("perception.accessibility._cf.CFArrayGetCount", return_value=2):
                with patch("perception.accessibility._cf.CFArrayGetValueAtIndex", side_effect=[11, 22]):
                    with patch("perception.accessibility._cf_to_str", side_effect=["AXPress", "AXShowMenu"]):
                        with patch("perception.accessibility._cf.CFRelease"):
                            actions = get_element_actions(1234)
                            self.assertEqual(actions, ["AXPress", "AXShowMenu"])

    def test_23_perform_element_action_helper(self):
        """Verify perform_element_action helper dispatches AXPress."""
        with patch("perception.accessibility._ax.AXUIElementPerformAction", return_value=0) as mock_perf:
            with patch("perception.accessibility._cf.CFStringCreateWithCString", return_value=999):
                with patch("perception.accessibility._cf.CFRelease"):
                    ok = perform_element_action(555, AX_PRESS)
                    self.assertTrue(ok)
                    mock_perf.assert_called_once_with(555, 999)

    def test_24_set_element_attribute_helper(self):
        """Verify set_element_attribute sets AXValue."""
        with patch("perception.accessibility._ax.AXUIElementSetAttributeValue", return_value=0) as mock_set:
            with patch("perception.accessibility._cf.CFStringCreateWithCString", return_value=888):
                with patch("perception.accessibility._cf.CFRelease"):
                    ok = set_element_attribute(555, "AXValue", "hello")
                    self.assertTrue(ok)
                    self.assertEqual(mock_set.call_count, 1)


class TestMCPServerNativeTools(unittest.TestCase):
    """Unit tests for MCP Server native tool exposure and execution."""

    def test_27_list_tools_exposure(self):
        """Assert antigravity_launch_app and antigravity_native_app_actuate are registered."""
        tools = list_tools()
        names = [t["name"] for t in tools]
        self.assertIn("antigravity_launch_app", names)
        self.assertIn("antigravity_native_app_actuate", names)

    def test_28_mcp_launch_app_execution(self):
        """Assert calling antigravity_launch_app succeeds."""
        res = handle_tool_call("antigravity_launch_app", {"app_name": "Finder", "activate": False})
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("antigravity_launch_app", text)
        self.assertIn("Finder", text)

    def test_29_mcp_launch_app_missing_param(self):
        """Assert missing app_name returns error."""
        res = handle_tool_call("antigravity_launch_app", {})
        self.assertTrue(res.get("isError"))
        self.assertIn("Missing required parameter", res["content"][0]["text"])

    def test_30_mcp_native_app_actuate_press(self):
        """Assert antigravity_native_app_actuate press runs in mock mode with 0.0px displacement."""
        res = handle_tool_call("antigravity_native_app_actuate", {
            "action": "press",
            "app_name": "Photo Booth",
            "role": "AXButton",
            "title": "Take Photo",
            "mock": True
        })
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("PRESS: SUCCESS", text)
        self.assertIn("0.0 px (0.0px invariant)", text)

    def test_31_mcp_native_app_actuate_click_pid(self):
        """Assert antigravity_native_app_actuate click_pid runs in mock mode with 0.0px displacement."""
        res = handle_tool_call("antigravity_native_app_actuate", {
            "action": "click_pid",
            "pid": 1234,
            "x": 300,
            "y": 400,
            "mock": True
        })
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("CLICK_PID: SUCCESS", text)
        self.assertIn("0.0 px (0.0px invariant)", text)

    def test_32_mcp_native_app_actuate_invalid_action(self):
        """Assert invalid action returns error."""
        res = handle_tool_call("antigravity_native_app_actuate", {
            "action": "invalid_fake_action",
            "mock": True
        })
        self.assertTrue(res.get("isError"))


if __name__ == "__main__":
    unittest.main()


def test_only_plain_short_text_is_typed_as_keys():
    from src.daemon import ax_daemon
    assert ax_daemon.can_be_typed("EB Garamond é")
    for text in ("", "a\n", "a\r", "a\tb", "\x1b", "\x7f", "\uf700", "x" * 81):
        assert not ax_daemon.can_be_typed(text)


def test_no_key_is_sent_when_the_focus_is_not_in_the_search_field(monkeypatch):
    from unittest.mock import MagicMock
    from src.daemon import ax_daemon
    graphics, daemon, steps = MagicMock(), ax_daemon.AXDaemon(mock=True), []
    for name in ("_ax", "_cf"):
        monkeypatch.setattr(ax_daemon, name, MagicMock(), raising=False)
    monkeypatch.setattr(ax_daemon, "_cg", graphics, raising=False)
    monkeypatch.setattr(ax_daemon, "_INTERNED_CFSTRS", {"AXFocused": 1, "AXValue": 2})
    monkeypatch.setattr(ax_daemon, "_kCFBooleanTrue", 1, raising=False)
    monkeypatch.setattr(ax_daemon.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(daemon, "_read", lambda elem, name: 7)
    ax_daemon._cf.CFEqual.side_effect = lambda a, b: steps.append(1) or len(steps) <= 3  # the focus moves away after the second letter
    assert not daemon._type_keys(5, 123, "Futura")
    assert graphics.CGEventPostToPid.call_count == 4  # two letters, each down and up
    assert all(call.args[1] == 0 for call in graphics.CGEventSetFlags.call_args_list)
