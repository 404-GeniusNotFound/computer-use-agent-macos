#!/usr/bin/env python3
"""
🧪 Test Suite: Native MCP CDP JavaScript Evaluation, Tab Management & Targeted AX Querying
Antigravity-OS Dual-Engine Test Automation (BACKEND-NATIVE-MCP-001)

Validates:
  1. CDPActuator.evaluate() and antigravity_browser_actuate action='eval_js'.
  2. antigravity_launch_browser tab actions: ['list_tabs', 'select_tab', 'close_tab', 'launch'].
  3. UnifiedSensor mode='query_ax' targeted element querying without dumping full hierarchy.
  4. 100% lockstep parity between src/ and plugin/server/ implementations.
"""

import sys
import os
import json
import unittest
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
PLUGIN_DIR = os.path.join(PROJECT_ROOT, "plugin", "server")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from src.mcp import server as src_mcp
import plugin.server.mcp_server as plugin_mcp
from actuation.cdp_actuator import CDPActuator
from perception.unified_sensor import UnifiedSensor, get_sensor


class TestCDPEvalJS(unittest.TestCase):
    """Verifies eval_js action in CDPActuator and MCP server layers."""

    def test_01_cdp_actuator_evaluate_mock(self):
        """Verify CDPActuator.evaluate returns mock evaluation in mock mode."""
        actuator = CDPActuator(mock=True)
        res = actuator.evaluate("document.title")
        self.assertEqual(res, "mock_eval(document.title)")

    def test_02_cdp_actuator_evaluate_live_dispatch(self):
        """Verify CDPActuator.evaluate dispatches Runtime.evaluate via send_command."""
        actuator = CDPActuator(mock=True)
        with patch.object(actuator, "send_command", return_value={"result": {"value": "Antigravity OS"}}) as mock_send:
            res = actuator.evaluate("document.title")
            mock_send.assert_called_once_with("Runtime.evaluate", {
                "expression": "document.title",
                "returnByValue": True
            })
            self.assertEqual(res, "Antigravity OS")

    def test_03_mcp_browser_actuate_schema(self):
        """Verify antigravity_browser_actuate inputSchema includes eval_js, code, and expression."""
        for mod in (src_mcp, plugin_mcp):
            tools = mod.list_tools()
            tool = next(t for t in tools if t["name"] == "antigravity_browser_actuate")
            props = tool["inputSchema"]["properties"]
            self.assertIn("eval_js", props["action"]["enum"])
            self.assertIn("code", props)
            self.assertIn("expression", props)

    def test_04_mcp_browser_actuate_eval_js_with_code(self):
        """Verify handle_tool_call with action='eval_js' and code."""
        for mod in (src_mcp, plugin_mcp):
            res = mod.handle_tool_call("antigravity_browser_actuate", {
                "action": "eval_js",
                "code": "document.location.href",
                "mock": True
            })
            self.assertNotIn("isError", res)
            text = res["content"][0]["text"]
            self.assertIn("eval_js", text)
            self.assertIn("mock_eval(document.location.href)", text)

    def test_05_mcp_browser_actuate_eval_js_with_expression(self):
        """Verify handle_tool_call with action='eval_js' and expression alias."""
        for mod in (src_mcp, plugin_mcp):
            res = mod.handle_tool_call("antigravity_browser_actuate", {
                "action": "eval_js",
                "expression": "2 + 2",
                "mock": True
            })
            self.assertNotIn("isError", res)
            text = res["content"][0]["text"]
            self.assertIn("eval_js", text)
            self.assertIn("mock_eval(2 + 2)", text)

    def test_06_mcp_browser_actuate_eval_js_missing_code(self):
        """Verify error handling when code/expression is missing for eval_js."""
        for mod in (src_mcp, plugin_mcp):
            res = mod.handle_tool_call("antigravity_browser_actuate", {
                "action": "eval_js",
                "mock": True
            })
            self.assertTrue(res.get("isError", False))
            self.assertIn("Parameter 'code' or 'expression' is required", res["content"][0]["text"])


class TestLaunchBrowserTabManagement(unittest.TestCase):
    """Verifies antigravity_launch_browser tab management actions."""

    def test_01_tool_schema_tab_actions(self):
        """Verify antigravity_launch_browser schema contains actions enum and tab_id."""
        for mod in (src_mcp, plugin_mcp):
            tools = mod.list_tools()
            tool = next(t for t in tools if t["name"] == "antigravity_launch_browser")
            props = tool["inputSchema"]["properties"]
            self.assertIn("action", props)
            self.assertEqual(props["action"]["enum"], ["launch", "list_tabs", "select_tab", "close_tab"])
            self.assertIn("tab_id", props)

    def test_02_list_tabs_mock(self):
        """Verify list_tabs in mock mode returns mock tab list."""
        for mod in (src_mcp, plugin_mcp):
            res = mod.handle_tool_call("antigravity_launch_browser", {
                "action": "list_tabs",
                "mock": True
            })
            self.assertNotIn("isError", res)
            text = res["content"][0]["text"]
            self.assertIn("Active Chrome tabs", text)
            self.assertIn("mock-page-01", text)

    def test_03_list_tabs_live_query(self):
        """Verify list_tabs queries CDP HTTP /json/list endpoint."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps([
            {"id": "tab-100", "title": "Google", "type": "page", "url": "https://google.com"}
        ]).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp

        with patch("urllib.request.urlopen", return_value=mock_resp):
            res = src_mcp.handle_tool_call("antigravity_launch_browser", {
                "action": "list_tabs",
                "port": 9222
            })
            self.assertNotIn("isError", res)
            text = res["content"][0]["text"]
            self.assertIn("tab-100", text)
            self.assertIn("Google", text)

    def test_04_select_tab_missing_id(self):
        """Verify select_tab requires tab_id."""
        for mod in (src_mcp, plugin_mcp):
            res = mod.handle_tool_call("antigravity_launch_browser", {
                "action": "select_tab",
                "mock": True
            })
            self.assertTrue(res.get("isError", False))
            self.assertIn("'tab_id' is required", res["content"][0]["text"])

    def test_05_select_tab_success(self):
        """Verify select_tab triggers /json/activate/{id}."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"Target activated"
        mock_resp.__enter__.return_value = mock_resp

        with patch("urllib.request.urlopen", return_value=mock_resp):
            res = src_mcp.handle_tool_call("antigravity_launch_browser", {
                "action": "select_tab",
                "tab_id": "target-42",
                "port": 9222
            })
            self.assertNotIn("isError", res)
            self.assertIn("target-42", res["content"][0]["text"])
            self.assertIn("Target activated", res["content"][0]["text"])

    def test_06_close_tab_missing_id(self):
        """Verify close_tab requires tab_id."""
        for mod in (src_mcp, plugin_mcp):
            res = mod.handle_tool_call("antigravity_launch_browser", {
                "action": "close_tab",
                "mock": True
            })
            self.assertTrue(res.get("isError", False))
            self.assertIn("'tab_id' is required", res["content"][0]["text"])

    def test_07_close_tab_success(self):
        """Verify close_tab triggers /json/close/{id}."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b"Target is closing"
        mock_resp.__enter__.return_value = mock_resp

        with patch("urllib.request.urlopen", return_value=mock_resp):
            res = src_mcp.handle_tool_call("antigravity_launch_browser", {
                "action": "close_tab",
                "tab_id": "target-99",
                "port": 9222
            })
            self.assertNotIn("isError", res)
            self.assertIn("target-99", res["content"][0]["text"])
            self.assertIn("Target is closing", res["content"][0]["text"])

    def test_08_unknown_action_error(self):
        """Verify unknown action returns an explicit error message."""
        for mod in (src_mcp, plugin_mcp):
            res = mod.handle_tool_call("antigravity_launch_browser", {
                "action": "invalid_action",
                "mock": True
            })
            self.assertTrue(res.get("isError", False))
            self.assertIn("Unknown action", res["content"][0]["text"])


class TestQueryAXPerception(unittest.TestCase):
    """Verifies mode='query_ax' targeted accessibility lookup."""

    def test_01_query_ax_mock_mode(self):
        """Verify query_ax mode in mock execution returns structured mock element."""
        sensor = UnifiedSensor(mock=True)
        res = sensor.sense(mode="query_ax", query="Submit", role="AXButton")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "query_ax")
        self.assertEqual(res["query"], "Submit")
        self.assertEqual(res["role"], "AXButton")
        self.assertGreaterEqual(res["count"], 1)
        self.assertIn("elements", res)
        self.assertIn("tag_map", res)
        self.assertEqual(res["elements"][0]["role"], "AXButton")

    def test_02_query_ax_with_injected_elements(self):
        """Verify targeted filtering over injected elements without full hierarchy dump."""
        elements = [
            {"x": 10, "y": 20, "w": 100, "h": 40, "role": "AXButton", "title": "Save Draft", "id": "btn-save"},
            {"x": 120, "y": 20, "w": 80, "h": 40, "role": "AXButton", "title": "Cancel", "id": "btn-cancel"},
            {"x": 10, "y": 80, "w": 200, "h": 30, "role": "AXTextField", "title": "Search Query", "id": "tf-search"}
        ]
        sensor = UnifiedSensor(mock=False)
        res = sensor.sense(
            mode="query_ax",
            query="Draft",
            role="AXButton",
            injected_elements=elements
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["elements"][0]["title"], "Save Draft")
        self.assertEqual(res["elements"][0]["role"], "AXButton")
        self.assertEqual(res["elements"][0]["center"], [60, 40])
        self.assertIn("1", res["tag_map"])

    def test_03_query_ax_first_only_limit(self):
        """Verify first_only=True returns at most 1 element."""
        elements = [
            {"x": 10, "y": 20, "w": 50, "h": 20, "role": "AXButton", "title": "Item 1"},
            {"x": 10, "y": 50, "w": 50, "h": 20, "role": "AXButton", "title": "Item 2"}
        ]
        sensor = UnifiedSensor(mock=False)
        res = sensor.sense(
            mode="query_ax",
            role="AXButton",
            first_only=True,
            injected_elements=elements
        )
        self.assertEqual(res["count"], 1)
        self.assertEqual(res["elements"][0]["title"], "Item 1")

    def test_04_query_ax_via_mcp_tool(self):
        """Verify antigravity_sensor MCP tool supports mode='query_ax'."""
        res = src_mcp.handle_tool_call("antigravity_sensor", {
            "mode": "query_ax",
            "query": "Settings",
            "mock": True
        })
        self.assertFalse(res.get("isError", False))
        text = res["content"][0]["text"]
        self.assertIn("query_ax mode", text)
        self.assertIn("Visible Targets", text)
        self.assertIn('button "Settings"', text)


class TestLockstepParity(unittest.TestCase):
    """Asserts 100% byte-for-byte parity across src/ and plugin/server/."""

    def test_01_mcp_server_parity(self):
        with open(os.path.join(SRC_DIR, "mcp", "server.py")) as f1, \
             open(os.path.join(PLUGIN_DIR, "mcp_server.py")) as f2:
            self.assertEqual(f1.read(), f2.read(), "src/mcp/server.py != plugin/server/mcp_server.py")

    def test_02_unified_sensor_parity(self):
        with open(os.path.join(SRC_DIR, "perception", "unified_sensor.py")) as f1, \
             open(os.path.join(PLUGIN_DIR, "unified_sensor.py")) as f2:
            self.assertEqual(f1.read(), f2.read(), "src/perception/unified_sensor.py != plugin/server/unified_sensor.py")

    def test_03_cdp_actuator_parity(self):
        with open(os.path.join(SRC_DIR, "actuation", "cdp_actuator.py")) as f1, \
             open(os.path.join(PLUGIN_DIR, "cdp_actuator.py")) as f2:
            self.assertEqual(f1.read(), f2.read(), "src/actuation/cdp_actuator.py != plugin/server/cdp_actuator.py")

    def test_04_mcp_json_schemas(self):
        schema_dir = os.environ.get("ANTIGRAVITY_SCHEMA_DIR", os.path.expanduser(
            "~/.gemini/antigravity/mcp/antigravity-os"))
        if "ANTIGRAVITY_SCHEMA_DIR" not in os.environ:
            legacy = os.path.join(schema_dir, ".legacy_schemas")
            if not os.path.isdir(schema_dir):
                self.skipTest("Optional Antigravity client schema directory is not installed")
            if not os.path.exists(os.path.join(schema_dir, "antigravity_launch_browser.json")) and os.path.isdir(legacy):
                schema_dir = legacy
        launch_json = os.path.join(schema_dir, "antigravity_launch_browser.json")
        actuate_json = os.path.join(schema_dir, "antigravity_browser_actuate.json")

        with open(launch_json) as f:
            data = json.load(f)
            props = data["parameters"]["properties"]
            self.assertIn("action", props)
            self.assertIn("tab_id", props)

        with open(actuate_json) as f:
            data = json.load(f)
            props = data["parameters"]["properties"]
            self.assertIn("eval_js", props["action"]["enum"])
            self.assertIn("code", props)
            self.assertIn("expression", props)


if __name__ == "__main__":
    unittest.main(verbosity=2)
