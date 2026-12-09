#!/usr/bin/env python3
"""
🧪 Test Suite: OpenAI GPT-6 Astra Hybrid Computer-Use Standard Engine
Antigravity-OS Dual-Engine Browser Orchestration & Perception Verification

Comprehensive tests for:
  1. Chrome Launcher: CLI flag construction, CDP port 9222, DevTools restriction disabling,
     extension preloading, user-data-dir isolation, and browser liveness probing.
  2. Tri-Channel Priority:
     Priority 1: Extension WebSocket Bridge (ws://127.0.0.1:8765)
     Priority 2: CDP Port 9222 (Accessibility.getFullAXTree / DOM.getBoxModel)
     Priority 3: AppleScript JS execution
  3. Zero Silent Fallback Invariant:
     Strictly forbids falling back to native window AX elements (close/minimize)
     or screenshot cropping on web targets when DOM returns 0 elements.
     Immediately raises and returns PERCEPTION_BLOCKED structured error with remediation info.
  4. In-Tab Direct Actuation:
     Direct CDP / DOM element.click() in browser tab bypassing physical CoreGraphics mouse events.
  5. MCP Tools:
     Registration and execution of antigravity_launch_browser and antigravity_ground_and_click
     with actuation_mode (in_tab vs hardware_mouse).

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import json
import time
import unittest
from unittest.mock import MagicMock, patch

# Ensure paths
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in [PROJECT_ROOT, os.path.join(PROJECT_ROOT, "src"), os.path.join(PROJECT_ROOT, "plugin", "server")]:
    if p not in sys.path:
        sys.path.insert(0, p)

from apps.chrome_launcher import (
    build_chrome_args,
    is_chrome_running_with_cdp,
    ensure_browser,
    get_default_extension_path,
    get_default_user_data_dir
)
from perception.structural_grounder import (
    StructuralGrounder,
    PerceptionBlockedError
)
from perception.chrome_cdp import ChromeCDPInspector
from mcp_server import list_tools, handle_tool_call


class MockFastActuator:
    """Mock actuator tracking physical mouse interactions."""
    def __init__(self):
        self.clicks = []
        self.moves = []

    def left_click(self, x=None, y=None):
        self.clicks.append(("left_click", x, y))

    def mouse_move(self, x, y):
        self.moves.append(("mouse_move", x, y))


class TestChromeLauncher(unittest.TestCase):
    """Verifies macOS Chrome launcher arguments and orchestration."""

    def test_01_launcher_cli_flags(self):
        """Verify mandatory CLI flags: CDP 9222, disable restrictions, extension, and profile dir."""
        port = 9222
        ext_path = "/Users/USER/Projects/antigravity-os/plugin/extension"
        user_dir = "/tmp/test_chrome_profile"

        args = build_chrome_args(
            port=port,
            extension_path=ext_path,
            user_data_dir=user_dir,
            url="https://docs.google.com",
            headless=False
        )

        self.assertIn(f"--remote-debugging-port={port}", args)
        self.assertIn("--disable-features=DevToolsDebuggingRestrictions", args)
        self.assertIn(f"--load-extension={ext_path}", args)
        self.assertIn(f"--user-data-dir={user_dir}", args)
        self.assertIn("--no-first-run", args)
        self.assertIn("--no-default-browser-check", args)
        self.assertEqual(args[-1], "https://docs.google.com")

    def test_02_headless_and_custom_port(self):
        """Verify custom port and headless flag inclusion."""
        args = build_chrome_args(port=9333, headless=True)
        self.assertIn("--remote-debugging-port=9333", args)
        self.assertIn("--headless=new", args)

    @patch("urllib.request.urlopen")
    def test_03_is_chrome_running_with_cdp(self, mock_urlopen):
        """Verify CDP readiness HTTP probing."""
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        self.assertTrue(is_chrome_running_with_cdp(port=9222))

        # Test failure case
        mock_urlopen.side_effect = Exception("Connection refused")
        self.assertFalse(is_chrome_running_with_cdp(port=9222))

    @patch("apps.chrome_launcher.is_chrome_running_with_cdp")
    def test_04_ensure_browser_already_running(self, mock_is_running):
        """Verify ensure_browser returns immediately if Chrome is already active with CDP."""
        mock_is_running.return_value = True
        res = ensure_browser(port=9222)
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "already_running")
        self.assertEqual(res["port"], 9222)

    @patch("apps.chrome_launcher.launch_chrome")
    @patch("apps.chrome_launcher.is_chrome_running_with_cdp")
    def test_05_ensure_browser_launches_and_waits(self, mock_is_running, mock_launch):
        """Verify ensure_browser initiates launch and polls for CDP readiness."""
        # First call False (not running), then True (ready after launch)
        mock_is_running.side_effect = [False, True]
        mock_proc = MagicMock()
        mock_proc.pid = 4242
        mock_launch.return_value = mock_proc

        res = ensure_browser(port=9222, wait_timeout=2.0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "launched")
        self.assertEqual(res["pid"], 4242)
        mock_launch.assert_called_once()


class TestTriChannelPriority(unittest.TestCase):
    """Verifies GPT-6 Astra Tri-Channel Priority: 1. Bridge -> 2. CDP -> 3. AppleScript."""

    def setUp(self):
        self.mock_cdp = MagicMock()
        self.mock_ax = MagicMock()
        self.grounder = StructuralGrounder(cdp_inspector=self.mock_cdp, accessibility_inspector=self.mock_ax)

    @patch("perception.structural_grounder.get_bridge_daemon")
    def test_01_channel_1_extension_bridge_preferred(self, mock_get_daemon):
        """Channel 1 (Extension WebSocket Bridge) is preferred over CDP and AppleScript."""
        mock_daemon = MagicMock()
        mock_daemon.is_connected.return_value = True
        mock_daemon.inspect_dom.return_value = [
            {"id": "ext-btn-1", "role": "button", "text": "Share File", "rect": {"x": 50, "y": 50, "w": 80, "h": 30}}
        ]
        mock_get_daemon.return_value = mock_daemon

        elements = self.grounder.extract_dom_elements("Google Chrome")
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]["id"], "ext-btn-1")
        self.assertEqual(elements[0]["channel"], "extension_bridge")
        self.assertEqual(self.grounder.last_channel_used, "extension_bridge")

        # Verify CDP and AppleScript were not queried
        self.mock_cdp.execute_cdp_js.assert_not_called()
        self.mock_cdp.execute_applescript_js.assert_not_called()

    @patch("perception.structural_grounder.get_bridge_daemon")
    def test_02_channel_2_cdp_fallback_when_bridge_empty(self, mock_get_daemon):
        """Channel 2 (CDP Port 9222) is used when extension bridge is disconnected or empty."""
        mock_daemon = MagicMock()
        mock_daemon.is_connected.return_value = False
        mock_get_daemon.return_value = mock_daemon

        self.mock_cdp.is_cdp_available.return_value = True
        self.mock_cdp.execute_cdp_js.return_value = [
            {"id": "cdp-btn-1", "role": "button", "text": "Save Document", "rect": {"x": 100, "y": 100, "w": 60, "h": 25}}
        ]

        elements = self.grounder.extract_dom_elements("Google Chrome")
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]["id"], "cdp-btn-1")
        self.assertEqual(elements[0]["channel"], "cdp")
        self.assertEqual(self.grounder.last_channel_used, "cdp")

        # Verify AppleScript was not invoked
        self.mock_cdp.execute_applescript_js.assert_not_called()

    @patch("perception.structural_grounder.get_bridge_daemon")
    def test_03_channel_3_applescript_fallback(self, mock_get_daemon):
        """Channel 3 (AppleScript JS) is used when bridge and CDP are both unavailable."""
        mock_daemon = MagicMock()
        mock_daemon.is_connected.return_value = False
        mock_get_daemon.return_value = mock_daemon

        self.mock_cdp.is_cdp_available.return_value = False
        self.mock_cdp.execute_applescript_js.return_value = json.dumps([
            {"id": "as-btn-1", "role": "button", "text": "Download PDF", "rect": {"x": 200, "y": 200, "w": 90, "h": 32}}
        ])

        elements = self.grounder.extract_dom_elements("Google Chrome")
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]["id"], "as-btn-1")
        self.assertEqual(elements[0]["channel"], "applescript")
        self.assertEqual(self.grounder.last_channel_used, "applescript")


class TestZeroSilentFallbackInvariant(unittest.TestCase):
    """
    Verifies Zero Silent Degradation Invariant:
    If target is a web browser and DOM returns 0 elements, strictly FORBID falling back
    to outer native window buttons (close/minimize) or screenshot cropping.
    """

    def setUp(self):
        self.mock_cdp = MagicMock()
        self.mock_ax = MagicMock()
        self.grounder = StructuralGrounder(cdp_inspector=self.mock_cdp, accessibility_inspector=self.mock_ax)

    def test_01_web_browser_zero_dom_raises_perception_blocked(self):
        """Verify web targets with 0 DOM elements strictly forbid native AX fallback and raise error."""
        # Mock DOM extraction returning empty
        self.grounder.extract_dom_elements = MagicMock(return_value=[])

        # Native AX mock has outer window frame elements that MUST NOT be used
        self.mock_ax.inspect.return_value = [
            {"id": "ax-close", "role": "AXButton", "title": "close button", "bounds": [10, 10, 14, 14]},
            {"id": "ax-minimize", "role": "AXButton", "title": "minimize button", "bounds": [30, 10, 14, 14]}
        ]

        # Calling ground_and_locate on Google Chrome MUST raise PerceptionBlockedError
        with self.assertRaises(PerceptionBlockedError) as ctx:
            self.grounder.ground_and_locate(intent="close button", app_name="Google Chrome")

        self.assertEqual(ctx.exception.error_code, "PERCEPTION_BLOCKED")
        self.assertIn("strictly forbidden", str(ctx.exception))
        # Ensure AX inspector was NEVER called
        self.mock_ax.inspect.assert_not_called()

    def test_02_ground_and_click_returns_structured_perception_blocked(self):
        """Verify ground_and_click halts immediately and returns structured PERCEPTION_BLOCKED dict."""
        self.grounder.extract_dom_elements = MagicMock(return_value=[])

        res = self.grounder.ground_and_click(
            intent="Submit",
            app_name="Google Chrome",
            raise_on_blocked=False
        )

        self.assertFalse(res["ok"])
        self.assertFalse(res["matched"])
        self.assertEqual(res["error_code"], "PERCEPTION_BLOCKED")
        self.assertIn("remediation", res)
        self.assertIn("--remote-debugging-port=9222", res["remediation"])
        self.assertIn("antigravity_launch_browser", res["remediation"])

    def test_03_native_apps_permit_ax_extraction(self):
        """Verify non-browser apps (e.g. Finder) correctly use AX element extraction."""
        self.mock_ax.inspect.return_value = [
            {"role": "AXButton", "title": "New Folder", "bounds": [50, 50, 80, 30]}
        ]

        target = self.grounder.ground_and_locate(intent="New Folder", app_name="Finder")
        self.assertIsNotNone(target)
        self.assertEqual(target["text"], "New Folder")
        self.assertEqual(target["source"], "ax")
        self.mock_ax.inspect.assert_called_once()


class TestInTabDirectActuation(unittest.TestCase):
    """Verifies direct in-tab CDP / DOM element.click() vs CoreGraphics mouse actuation."""

    def setUp(self):
        self.grounder = StructuralGrounder()
        self.mock_actuator = MockFastActuator()
        self.mock_candidates = [
            {
                "id": "btn-commit",
                "role": "button",
                "text": "Commit Changes",
                "tag": "button",
                "rect": {"x": 200.0, "y": 300.0, "w": 120.0, "h": 40.0}
            }
        ]

    def test_01_in_tab_actuation_bypasses_hardware_mouse(self):
        """Verify actuation_mode=in_tab does not emit CoreGraphics mouse clicks."""
        self.grounder.actuate_in_tab = MagicMock(return_value={"ok": True, "method": "cdp", "clicked": True})

        res = self.grounder.ground_and_click(
            intent="Commit Changes",
            app_name="Google Chrome",
            candidates=self.mock_candidates,
            actuation_mode="in_tab",
            actuator=self.mock_actuator
        )

        self.assertTrue(res["ok"])
        self.assertEqual(res["actuation_mode"], "in_tab")
        self.assertEqual(len(self.mock_actuator.clicks), 0)
        self.grounder.actuate_in_tab.assert_called_once()

    def test_02_hardware_mouse_actuation_executes_clicks(self):
        """Verify actuation_mode=hardware_mouse executes physical clicks via actuator."""
        res = self.grounder.ground_and_click(
            intent="Commit Changes",
            app_name="Google Chrome",
            candidates=self.mock_candidates,
            actuation_mode="hardware_mouse",
            actuator=self.mock_actuator,
            window_bounds={"x": 0, "y": 0},
            toolbar_height=0
        )

        self.assertTrue(res["ok"])
        self.assertEqual(res["actuation_mode"], "hardware_mouse")
        self.assertEqual(len(self.mock_actuator.clicks), 1)
        action, cx, cy = self.mock_actuator.clicks[0]
        self.assertEqual(action, "left_click")
        self.assertEqual(cx, 260.0)
        self.assertEqual(cy, 320.0)

    def test_03_in_tab_mode_on_native_app_rejected(self):
        """Verify in_tab actuation mode fails on native non-browser applications."""
        mock_finder_candidates = [
            {"id": "finder-btn", "role": "button", "text": "Eject", "rect": {"x": 10, "y": 10, "w": 50, "h": 20}}
        ]
        res = self.grounder.ground_and_click(
            intent="Eject",
            app_name="Finder",
            candidates=mock_finder_candidates,
            actuation_mode="in_tab"
        )
        self.assertFalse(res["ok"])
        self.assertIn("only supported for web browser applications", res.get("in_tab_result", {}).get("error", ""))


class TestMCPAstraTools(unittest.TestCase):
    """Verifies MCP tool declarations and invocations for Astra standard."""

    def test_01_antigravity_launch_browser_registered(self):
        """Verify antigravity_launch_browser tool is declared with full schema."""
        tools = list_tools()
        names = [t["name"] for t in tools]
        self.assertIn("antigravity_launch_browser", names)

        tool = next(t for t in tools if t["name"] == "antigravity_launch_browser")
        props = tool["inputSchema"]["properties"]
        for p in ["port", "url", "user_data_dir", "headless"]:
            self.assertIn(p, props)

    def test_02_antigravity_ground_and_click_actuation_mode_registered(self):
        """Verify actuation_mode is declared on antigravity_ground_and_click schema."""
        tools = list_tools()
        tool = next(t for t in tools if t["name"] == "antigravity_ground_and_click")
        props = tool["inputSchema"]["properties"]
        self.assertIn("actuation_mode", props)
        self.assertEqual(props["actuation_mode"]["enum"], ["hardware_mouse", "in_tab"])

    @patch("mcp_server.ensure_browser")
    def test_03_handle_tool_call_launch_browser(self, mock_ensure):
        """Verify calling antigravity_launch_browser delegates to ensure_browser."""
        mock_ensure.return_value = {"ok": True, "status": "launched", "port": 9222, "pid": 1234}

        res = handle_tool_call("antigravity_launch_browser", {"port": 9222, "headless": True})
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("antigravity_launch_browser", text)
        self.assertIn("9222", text)
        mock_ensure.assert_called_once()


def run_tests():
    print("=" * 70)
    print("🚀 Running OpenAI GPT-6 Astra Hybrid Standard Architecture Test Suite")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite([
        loader.loadTestsFromTestCase(TestChromeLauncher),
        loader.loadTestsFromTestCase(TestTriChannelPriority),
        loader.loadTestsFromTestCase(TestZeroSilentFallbackInvariant),
        loader.loadTestsFromTestCase(TestInTabDirectActuation),
        loader.loadTestsFromTestCase(TestMCPAstraTools)
    ])

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("=" * 70)
    if result.wasSuccessful():
        print(f"✅ ALL {result.testsRun} ASTRA ENGINE TESTS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print(f"❌ FAILURES: {len(result.failures)}, ERRORS: {len(result.errors)}")
        sys.exit(1)


if __name__ == "__main__":
    run_tests()
