#!/usr/bin/env python3
"""
🧪 Test Suite: Single-Batch Macro Execution (Canvas & Browser Actions)
Antigravity-OS Universal Actuation Subsystem

Validates:
  1. CDPActuator.batch_actions sequential execution of 10+ distinct action types:
     (click, move, drag, bezier, type, double_click, right_click, scroll, eval_js, sleep/delay).
  2. Aggregated timing, success counts, and error reporting.
  3. Error resilience: stop_on_error=False (continues and aggregates errors) vs stop_on_error=True (early exit).
  4. antigravity_browser_actuate MCP schema exposes \x27batch_actions\x27 enum and \x27actions\x27 property.
  5. antigravity_browser_actuate MCP tool handler execution with action=\x27batch_actions\x27.
  6. antigravity_browser_actuate MCP tool handler execution with implicit action when \x27actions\x27 is provided.
  7. antigravity_browser_actuate error aggregation in MCP responses.
  8. antigravity_draw_canvas support for batching stroke_groups and drawing_commands.
  9. antigravity_draw_canvas support for nested stroke lists.
"""

import sys
import os
import json
import unittest
from typing import Dict, Any, List

# Ensure repository root is in python path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.actuation.cdp_actuator import CDPActuator
from src.mcp.server import handle_tool_call, list_tools


class TestCDPActuatorBatchActions(unittest.TestCase):
    """Direct unit tests for CDPActuator.batch_actions execution engine."""

    def setUp(self):
        # Enable mock CDP mode for deterministic in-memory execution
        self.actuator = CDPActuator(port=9222, mock=True)

    def test_01_atomic_10_plus_batch_execution(self):
        """Verify CDPActuator.batch_actions can execute 10+ browser operations atomically."""
        macro_actions = [
            {"action": "move", "x": 100, "y": 150},
            {"action": "click", "x": 100, "y": 150, "button": "left", "click_count": 1},
            {"action": "type", "text": "Antigravity OS Macro Test"},
            {"action": "double_click", "x": 100, "y": 150, "button": "left"},
            {"action": "right_click", "x": 100, "y": 150},
            {"action": "drag", "start_x": 100, "start_y": 150, "end_x": 300, "end_y": 350, "steps": 5},
            {"action": "bezier", "p0": [300, 350], "p1": [400, 200], "p2": [500, 350], "steps": 10},
            {"action": "scroll", "x": 500, "y": 350, "delta_x": 0, "delta_y": 100},
            {"action": "eval_js", "code": "document.title"},
            {"action": "sleep", "delay_ms": 10},
            {"action": "delay", "duration": 0.01},
            {"action": "click", "x": 500, "y": 350}
        ]

        report = self.actuator.batch_actions(macro_actions)

        self.assertTrue(report["ok"], f"Batch execution failed: {report.get('errors')}")
        self.assertEqual(report["total_actions"], 12)
        self.assertEqual(report["succeeded"], 12)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(len(report["errors"]), 0)
        self.assertEqual(report["count"], 12)
        self.assertGreater(report["elapsed_ms"], 0.0)

        # Verify dispatched mock events were recorded
        self.assertGreater(len(self.actuator.dispatched_events), 15)

    def test_02_eval_js_in_batch(self):
        """Verify eval_js evaluates expression and preserves returned values."""
        actions = [
            {"action": "eval_js", "code": "window.location.href"},
            {"action": "eval_js", "expression": "1 + 1"}
        ]
        report = self.actuator.batch_actions(actions)
        self.assertTrue(report["ok"])
        self.assertEqual(report["succeeded"], 2)
        res1 = report["results"][0]
        res2 = report["results"][1]
        self.assertEqual(res1["action"], "eval_js")
        self.assertEqual(res2["action"], "eval_js")
        self.assertIn("mock_eval", res1["result"])
        self.assertIn("mock_eval", res2["result"])

    def test_03_error_handling_continue_on_error(self):
        """Verify batch continues when stop_on_error=False and reports failed actions."""
        actions = [
            {"action": "move", "x": 50, "y": 50},
            {"action": "invalid_unknown_action", "data": 123},
            {"action": "type", "text": "Resume after failure"},
            {"action": "eval_js"}  # Missing code/expression
        ]

        report = self.actuator.batch_actions(actions, stop_on_error=False)

        self.assertFalse(report["ok"])
        self.assertEqual(report["total_actions"], 4)
        self.assertEqual(report["succeeded"], 2)
        self.assertEqual(report["failed"], 2)
        self.assertEqual(len(report["errors"]), 2)

        # First error at index 1
        self.assertEqual(report["errors"][0]["index"], 1)
        self.assertIn("Unknown batch action type", report["errors"][0]["error"])

        # Second error at index 3
        self.assertEqual(report["errors"][1]["index"], 3)
        self.assertIn("requires \x27code\x27 or \x27expression\x27", report["errors"][1]["error"])

        # Succeeded actions
        self.assertTrue(report["results"][0]["ok"])
        self.assertTrue(report["results"][2]["ok"])

    def test_04_error_handling_stop_on_error(self):
        """Verify batch halts immediately when stop_on_error=True upon first failure."""
        actions = [
            {"action": "move", "x": 50, "y": 50},
            {"action": "unknown_action_fail"},
            {"action": "type", "text": "Should not be executed"}
        ]

        report = self.actuator.batch_actions(actions, stop_on_error=True)

        self.assertFalse(report["ok"])
        self.assertEqual(report["total_actions"], 3)
        self.assertEqual(report["succeeded"], 1)
        self.assertEqual(report["failed"], 1)
        self.assertEqual(len(report["results"]), 2, "Should have halted after second action")
        self.assertEqual(report["errors"][0]["index"], 1)

    def test_05_execute_batch_backward_compatibility(self):
        """Verify execute_batch delegates to batch_actions preserving compatibility."""
        actions = [
            {"action": "move", "x": 10, "y": 20},
            {"action": "click", "x": 10, "y": 20}
        ]
        res = self.actuator.execute_batch(actions)
        self.assertTrue(res["ok"])
        self.assertEqual(res["count"], 2)
        self.assertEqual(res["succeeded"], 2)


class TestMCPBrowserActuateBatchMacro(unittest.TestCase):
    """Tests verifying MCP tool antigravity_browser_actuate batch_actions execution."""

    def test_06_schema_declares_batch_actions_and_actions(self):
        """Verify MCP schema exposes batch_actions in action enum and actions property."""
        tools = list_tools()
        browser_tool = next((t for t in tools if t["name"] == "antigravity_browser_actuate"), None)
        self.assertIsNotNone(browser_tool)

        props = browser_tool["inputSchema"]["properties"]
        self.assertIn("action", props)
        self.assertIn("batch_actions", props["action"]["enum"])
        self.assertIn("actions", props)
        self.assertEqual(props["actions"]["type"], "array")
        self.assertIn("stop_on_error", props)

    def test_07_mcp_browser_actuate_explicit_batch_actions(self):
        """Verify handle_tool_call with action=\x27batch_actions\x27 executes sequence cleanly."""
        actions = [
            {"action": "move", "x": 200, "y": 250},
            {"action": "click", "x": 200, "y": 250},
            {"action": "type", "text": "Antigravity Browser Macro"},
            {"action": "eval_js", "code": "document.body.scrollWidth"}
        ]

        resp = handle_tool_call("antigravity_browser_actuate", {
            "action": "batch_actions",
            "actions": actions,
            "mock": True
        })

        self.assertIn("content", resp)
        self.assertFalse(resp.get("isError", False))
        text = resp["content"][0]["text"]
        self.assertIn("batch_actions", text)
        self.assertIn("4 actions (4 succeeded, 0 failed)", text)

    def test_08_mcp_browser_actuate_implicit_batch(self):
        """Verify handle_tool_call with actions array auto-detects batch execution."""
        actions = [
            {"action": "click", "x": 150, "y": 150},
            {"action": "scroll", "delta_y": 50}
        ]

        resp = handle_tool_call("antigravity_browser_actuate", {
            "actions": actions,
            "mock": True
        })

        self.assertIn("content", resp)
        self.assertFalse(resp.get("isError", False))
        text = resp["content"][0]["text"]
        self.assertIn("batch_actions", text)
        self.assertIn("2 actions (2 succeeded, 0 failed)", text)

    def test_09_mcp_browser_actuate_error_reporting(self):
        """Verify handle_tool_call flags isError=True when batch actions fail."""
        actions = [
            {"action": "move", "x": 10, "y": 10},
            {"action": "invalid_fail_action"}
        ]

        resp = handle_tool_call("antigravity_browser_actuate", {
            "action": "batch_actions",
            "actions": actions,
            "mock": True
        })

        self.assertIn("content", resp)
        self.assertTrue(resp.get("isError", False))
        text = resp["content"][0]["text"]
        self.assertIn("1 succeeded, 1 failed", text)
        self.assertIn("Errors:", text)


class TestMCPDrawCanvasBatching(unittest.TestCase):
    """Tests verifying MCP tool antigravity_draw_canvas batch stroke execution."""

    def test_10_schema_declares_stroke_groups(self):
        """Verify MCP schema exposes stroke_groups and drawing_commands properties."""
        tools = list_tools()
        draw_tool = next((t for t in tools if t["name"] == "antigravity_draw_canvas"), None)
        self.assertIsNotNone(draw_tool)

        props = draw_tool["inputSchema"]["properties"]
        self.assertIn("stroke_groups", props)
        self.assertEqual(props["stroke_groups"]["type"], "array")
        self.assertIn("drawing_commands", props)

    def test_11_draw_canvas_stroke_groups_batch(self):
        """Verify antigravity_draw_canvas executes multiple batched stroke groups."""
        group1 = [
            {"p0": [50, 50], "p1": [75, 20], "p2": [100, 50]},
            {"p0": [100, 50], "p1": [125, 80], "p2": [150, 50]}
        ]
        group2 = [
            {"p0": [150, 50], "p1": [175, 20], "p2": [200, 50]},
            {"p0": [200, 50], "p1": [225, 80], "p2": [250, 50]}
        ]

        resp = handle_tool_call("antigravity_draw_canvas", {
            "stroke_groups": [group1, group2],
            "speed_mode": "fast",
            "dry_run": True
        })

        self.assertIn("content", resp)
        text = resp["content"][0]["text"]
        self.assertIn("4 dynamic strokes", text)
        self.assertIn("SUCCESS", text)

    def test_12_draw_canvas_nested_strokes_batch(self):
        """Verify antigravity_draw_canvas handles nested stroke lists in \x27strokes\x27."""
        nested_strokes = [
            [
                {"p0": [10, 10], "p1": [20, 30], "p2": [30, 10]},
                {"p0": [30, 10], "p1": [40, -10], "p2": [50, 10]}
            ],
            [
                {"p0": [60, 60], "p1": [70, 80], "p2": [80, 60]}
            ]
        ]

        resp = handle_tool_call("antigravity_draw_canvas", {
            "strokes": nested_strokes,
            "speed_mode": "fast",
            "dry_run": True
        })

        self.assertIn("content", resp)
        text = resp["content"][0]["text"]
        self.assertIn("3 dynamic strokes", text)
        self.assertIn("SUCCESS", text)

    def test_13_draw_canvas_drawing_commands_batch(self):
        """Verify antigravity_draw_canvas handles drawing_commands parameter."""
        commands = [
            {"p0": [10, 10], "p1": [20, 30], "p2": [30, 10]},
            {"p0": [30, 10], "p1": [40, -10], "p2": [50, 10]}
        ]

        resp = handle_tool_call("antigravity_draw_canvas", {
            "drawing_commands": commands,
            "speed_mode": "fast",
            "dry_run": True
        })

        self.assertIn("content", resp)
        text = resp["content"][0]["text"]
        self.assertIn("2 dynamic strokes", text)
        self.assertIn("SUCCESS", text)


if __name__ == "__main__":
    unittest.main()
