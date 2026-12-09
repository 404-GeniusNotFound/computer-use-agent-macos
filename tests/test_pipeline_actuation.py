#!/usr/bin/env python3
"""
🧪 Comprehensive Unit Test Suite for MCP Pipelined Actuation & Single-Gate Sensory Assertion
Antigravity-OS Universal Actuation Subsystem

Validates:
  1. MCP Tool Contract: antigravity_mouse_actuate supports 'batch', antigravity_pipeline_actuate is registered.
  2. MCP Batch Actuation: End-to-end execution of multi-primitive macros via stdio/MCP.
  3. Single-Gate Sensory Assertion: Enforces strictly 1 post-task confirmation frame and rejects intermediate polling.
  4. Visual Delta Assertion: Accurately computes pixel delta between baseline and post-actuation frames.
  5. Deterministic Forward Pass: Generates compliant squad.task-result.v1 receipt.
"""

import os
import sys
import time
import json
import unittest
os.environ.setdefault("ANTIGRAVITY_TESTING", "1")
from unittest.mock import patch, MagicMock

# Resolve project root
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from mcp.server import list_tools, handle_tool_call
from controller.sensory_assertion_gate import (
    SensoryAssertionGate,
    SensoryGateViolationError,
    compute_visual_delta
)
from PIL import Image


class TestMCPPipelineToolRegistration(unittest.TestCase):
    """Tests for MCP server tool schemas and registration."""

    def test_01_tools_list_contains_pipeline_and_batch(self):
        """Assert antigravity_pipeline_actuate and batch action are registered."""
        tools = list_tools()
        tool_names = [t["name"] for t in tools]
        self.assertIn("antigravity_pipeline_actuate", tool_names)
        self.assertIn("antigravity_mouse_actuate", tool_names)

        # Inspect antigravity_mouse_actuate schema
        mouse_tool = next(t for t in tools if t["name"] == "antigravity_mouse_actuate")
        props = mouse_tool["inputSchema"]["properties"]
        self.assertIn("batch", props["action"]["enum"])
        self.assertIn("actions", props)

        # Inspect antigravity_pipeline_actuate schema
        pipe_tool = next(t for t in tools if t["name"] == "antigravity_pipeline_actuate")
        pipe_props = pipe_tool["inputSchema"]["properties"]
        self.assertIn("pipeline", pipe_props)
        self.assertIn("engine", pipe_props)
        self.assertIn("speed_mode", pipe_props)
        self.assertIn("single_gate_assertion", pipe_props)
        self.assertIn("capture_verification", pipe_props)


class TestMCPEndToEndActuation(unittest.TestCase):
    """Tests for MCP tool dispatch calls."""

    @patch("mcp.server.get_motor_client")
    def test_01_mouse_actuate_batch_call(self, mock_get_client):
        """Verify calling antigravity_mouse_actuate with action: 'batch' executes cleanly."""
        mock_client = MagicMock()
        mock_client.execute_batch.return_value = {"ok": True, "count": 4, "elapsed_ms": 1.2}
        mock_get_client.return_value = mock_client

        args = {
            "action": "batch",
            "speed_mode": "instant",
            "actions": [
                {"action": "click", "x": 100, "y": 100},
                {"action": "move", "x": 150, "y": 150},
                {"action": "delay", "ms": 1},
                {"action": "bezier", "p0": [150, 150], "p1": [180, 120], "p2": [200, 150], "steps": 4}
            ]
        }
        res = handle_tool_call("antigravity_mouse_actuate", args)
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("Executed batch macro (4 actions)", text)

    @patch("mcp.server.get_motor_client")
    def test_02_pipeline_actuate_tool_call(self, mock_get_client):
        """Verify calling antigravity_pipeline_actuate executes single-gate pipeline."""
        mock_client = MagicMock()
        mock_client.execute_batch.return_value = {"ok": True, "count": 2, "elapsed_ms": 0.8}
        mock_get_client.return_value = mock_client

        verify_path = f"/tmp/test_mcp_pipe_{int(time.time()*1000)}.jpg"
        args = {
            "pipeline": [
                {"action": "click", "x": 200, "y": 200},
                {"action": "drag", "start_x": 200, "start_y": 200, "end_x": 250, "end_y": 250, "steps": 3}
            ],
            "speed_mode": "instant",
            "capture_verification": True,
            "verification_path": verify_path
        }
        try:
            res = handle_tool_call("antigravity_pipeline_actuate", args)
            self.assertIn("content", res)
            self.assertFalse(res.get("isError", False))
            text = res["content"][0]["text"]
            self.assertIn("Status: COMPLETED", text)
            self.assertIn("Single-Gate Enforced: True", text)
            self.assertIn("sensory gates invoked: 1", text)
            self.assertTrue(os.path.exists(verify_path))
        finally:
            if os.path.exists(verify_path):
                try:
                    os.unlink(verify_path)
                except OSError:
                    pass


class TestSensoryAssertionGate(unittest.TestCase):
    """Unit tests for SensoryAssertionGate logic, invariants, and visual delta calculation."""

    def setUp(self):
        self.gate = SensoryAssertionGate(mock=True, max_sensory_gates=1)
        self.temp_files = []

    def tearDown(self):
        for p in self.temp_files:
            if os.path.exists(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass

    def _create_temp_img(self, color, size=(200, 200)):
        path = f"/tmp/test_img_{len(self.temp_files)}_{int(time.time()*1000)}.jpg"
        img = Image.new('RGB', size, color=color)
        img.save(path)
        self.temp_files.append(path)
        return path

    def test_01_single_gate_invariant_enforced(self):
        """Assert intermediate/multiple sensory captures are strictly rejected."""
        p1 = f"/tmp/test_gate_1_{int(time.time()*1000)}.jpg"
        self.temp_files.append(p1)

        # First capture succeeds
        res1 = self.gate.capture_confirmation_frame(output_path=p1)
        self.assertTrue(res1.get("ok"))
        self.assertEqual(self.gate.sensory_gates_invoked, 1)

        # Second capture must raise SensoryGateViolationError
        p2 = f"/tmp/test_gate_2_{int(time.time()*1000)}.jpg"
        self.temp_files.append(p2)
        with self.assertRaises(SensoryGateViolationError) as ctx:
            self.gate.capture_confirmation_frame(output_path=p2)
        self.assertIn("Single-Gate Policy Violation", str(ctx.exception))

    def test_02_visual_delta_assertion_positive(self):
        """Verify pixel difference calculation passes when visual change occurs."""
        base_path = self._create_temp_img(color=(255, 255, 255))
        changed_path = self._create_temp_img(color=(0, 0, 0))

        delta = compute_visual_delta(base_path, changed_path)
        self.assertEqual(delta, 100.0)

        # Test execute_pipeline with visual delta assertion
        res = self.gate.execute_pipeline(
            pipeline=[{"action": "click", "x": 10, "y": 10}],
            baseline_frame_path=base_path,
            verification_path=changed_path,
            min_delta_pct=2.0
        )
        self.assertEqual(res["status"], "COMPLETED")
        self.assertTrue(res["evidence"]["assertion_passed"])
        self.assertEqual(res["evidence"]["visual_delta_pct"], 100.0)

    def test_03_visual_delta_assertion_negative(self):
        """Verify assertion fails when visual change is below threshold."""
        # In mock mode, capture_confirmation_frame writes color (73, 109, 137) of size (800, 600)
        base_path = self._create_temp_img(color=(73, 109, 137), size=(800, 600))
        same_path = f"/tmp/test_same_{int(time.time()*1000)}.jpg"
        self.temp_files.append(same_path)

        res = self.gate.execute_pipeline(
            pipeline=[{"action": "click", "x": 10, "y": 10}],
            baseline_frame_path=base_path,
            verification_path=same_path,
            min_delta_pct=2.0
        )
        self.assertEqual(res["status"], "FAILED")
        self.assertFalse(res["evidence"]["assertion_passed"])
        self.assertEqual(res["evidence"]["visual_delta_pct"], 0.0)

    def test_04_empty_pipeline_returns_completed(self):
        """Assert zero-action pipeline exits cleanly without spawning sensory gates."""
        res = self.gate.execute_pipeline([])
        self.assertEqual(res["status"], "COMPLETED")
        self.assertEqual(res["evidence"]["actions_executed"], 0)
        self.assertEqual(res["evidence"]["sensory_gates_invoked"], 0)


if __name__ == '__main__':
    unittest.main()
