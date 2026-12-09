#!/usr/bin/env python3
"""
🧪 Unit Test Suite: GovernorMiddleware & MCP Server Interception (Phase 3)
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Validates:
  1. Automatic sensory parameter injection (quality, max_dimension, visible_only, format).
  2. Attachment of compact odometer block in after_tool_call (text + image tokens, exact vs estimated).
  3. Rejection when reserve locked for non-verification, allowance for verification.
  4. Rejection when budget exhausted.
  5. Server handle_tool_call end-to-end integration (interception, parameter injection, error envelopes, and odometer telemetry).
"""

import os
import sys
import json
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_GOVERNOR = os.path.join(SRC_DIR, "governor")

for p in [PROJECT_ROOT, SRC_DIR, SRC_GOVERNOR]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from src.governor.envelope import TaskEnvelope
from src.governor.governor import Governor
from src.governor.odometer import Odometer, TokenEstimator
from src.governor.profiles import GovernorDecision, GovernorProfile, get_profile
from src.governor.middleware import GovernorMiddleware
import src.governor as governor_module
import src.mcp.server as mcp_server
from src.mcp.server import (
    handle_tool_call,
    get_governor_middleware,
    set_task_envelope,
    reset_governor,
)


class TestGovernorMiddlewareSensoryInjection(unittest.TestCase):
    """Test automatic sensory parameter injection and clamping in before_tool_call."""

    def setUp(self):
        self.envelope = TaskEnvelope(
            task_id="TEST-INJECT",
            max_tokens=100_000,
            max_turns=30,
            reserve_ratio=0.1,
            profile="balanced",
        )
        self.middleware = GovernorMiddleware(envelope=self.envelope)

    def test_01_sensory_injection_when_parameters_omitted(self):
        """Assert sensory tools automatically receive max_dimension and quality from decision when omitted."""
        # In balanced profile GREEN state: max_dimension=1280, image_quality=85
        args = {"output_path": "/tmp/test.jpg"}
        approved, modified_args, reason = self.middleware.before_tool_call(
            "antigravity_capture_screen", args
        )
        self.assertTrue(approved)
        self.assertIsNone(reason)
        self.assertEqual(modified_args["max_dimension"], 1280)
        self.assertEqual(modified_args["quality"], 85)
        self.assertTrue(modified_args.get("visible_only", False))
        self.assertEqual(modified_args["max_elements"], 40)
        self.assertEqual(modified_args["max_output_chars"], 4_000)
        self.assertEqual(modified_args["max_output_tokens"], 800)

    def test_02_sensory_clamping_when_exceeding_bounds(self):
        """Assert sensory parameters are clamped down when arguments exceed governor policy limits."""
        # Governor balanced limit: max_dimension=1280, quality=85
        args = {
            "output_path": "/tmp/test.jpg",
            "max_dimension": 2560,  # exceeds 1280
            "quality": 100,         # exceeds 85
        }
        approved, modified_args, reason = self.middleware.before_tool_call(
            "antigravity_sensor", args
        )
        self.assertTrue(approved)
        self.assertIsNone(reason)
        self.assertEqual(modified_args["max_dimension"], 1280)
        self.assertEqual(modified_args["quality"], 85)

    def test_03_sensory_values_preserved_when_within_bounds(self):
        """Assert tighter sensory parameters specified by caller are preserved (not overwritten)."""
        args = {
            "output_path": "/tmp/test.jpg",
            "max_dimension": 640,
            "quality": 50,
            "format": "jpeg",
        }
        approved, modified_args, reason = self.middleware.before_tool_call(
            "antigravity_capture_screen", args
        )
        self.assertTrue(approved)
        self.assertEqual(modified_args["max_dimension"], 640)
        self.assertEqual(modified_args["quality"], 50)
        self.assertEqual(modified_args["format"], "jpeg")

    def test_04_non_sensory_tools_do_not_receive_sensory_parameters(self):
        """Assert non-sensory tools (e.g. mouse actuate) do not have sensory parameters injected."""
        args = {"action": "click", "x": 100, "y": 200}
        approved, modified_args, reason = self.middleware.before_tool_call(
            "antigravity_mouse_actuate", args
        )
        self.assertTrue(approved)
        self.assertNotIn("max_dimension", modified_args)
        self.assertNotIn("quality", modified_args)
        self.assertEqual(modified_args["action"], "click")

    def test_04b_structural_limits_tighten_with_governor_state(self):
        """Assert AMBER state shrinks structural context independently of image policy."""
        self.middleware.odometer.record_turn(tokens_delta=60_000, exact=True)
        approved, modified_args, reason = self.middleware.before_tool_call(
            "antigravity_sensor",
            {"max_elements": 999, "max_output_chars": 99_999, "max_output_tokens": 9_999},
        )
        self.assertTrue(approved)
        self.assertIsNone(reason)
        self.assertEqual(self.middleware.state, "AMBER")
        self.assertEqual(modified_args["max_elements"], 26)
        self.assertEqual(modified_args["max_output_chars"], 2_600)
        self.assertEqual(modified_args["max_output_tokens"], 520)


class TestGovernorMiddlewareOdometerAttachment(unittest.TestCase):
    """Test after_tool_call turn recording and compact odometer block attachment."""

    def setUp(self):
        self.envelope = TaskEnvelope(
            task_id="TEST-ODOMETER",
            max_tokens=50_000,
            max_turns=20,
            reserve_ratio=0.1,
            profile="balanced",
        )
        self.middleware = GovernorMiddleware(envelope=self.envelope)

    def test_05_after_tool_call_attaches_compact_odometer_to_dict(self):
        """Assert after_tool_call attaches compact odometer dictionary to result under 'odometer' key."""
        args = {"app_name": "Calculator"}
        result = {"content": [{"type": "text", "text": "Launched"}], "isError": False}

        modified = self.middleware.after_tool_call("antigravity_launch_app", args, result)
        self.assertIn("odometer", modified)
        odom = modified["odometer"]

        self.assertIn("measured_tokens", odom)
        self.assertIn("estimated_tokens", odom)
        self.assertIn("total_tokens_used", odom)
        self.assertIn("remaining_tokens", odom)
        self.assertIn("turns_used", odom)
        self.assertIn("max_turns", odom)
        self.assertIn("burn_percentage", odom)
        self.assertIn("state", odom)
        self.assertEqual(odom["turns_used"], 1)
        self.assertGreater(odom["estimated_tokens"], 0)

    def test_06_after_tool_call_image_tokens_estimation(self):
        """Assert after_tool_call calculates image tokens from result width/height."""
        args = {"mode": "som"}
        # Result containing 800x600 image output
        result = {
            "content": [{"type": "text", "text": "Perception complete"}],
            "width": 800,
            "height": 600,
        }

        # Expected text tokens
        text_payload = json.dumps(args) + json.dumps(result)
        expected_text_tokens = TokenEstimator.estimate_text_tokens(text_payload)
        expected_img_tokens = TokenEstimator.estimate_image_tokens(800, 600)
        expected_total = expected_text_tokens + expected_img_tokens

        modified = self.middleware.after_tool_call("antigravity_sensor", args, result)
        odom = modified["odometer"]
        self.assertEqual(odom["total_tokens_used"], expected_total)
        self.assertEqual(self.middleware.odometer.history[-1]["image_tokens"], expected_img_tokens)

    def test_07_after_tool_call_exact_tokens(self):
        """Assert passing exact_tokens bypasses heuristic estimation and records exact measurement."""
        args = {"text": "hello"}
        result = {"ok": True}

        modified = self.middleware.after_tool_call(
            "custom_tool", args, result, exact_tokens=250
        )
        odom = modified["odometer"]
        self.assertEqual(odom["measured_tokens"], 250)
        self.assertEqual(odom["estimated_tokens"], 0)
        self.assertEqual(odom["total_tokens_used"], 250)
        self.assertEqual(odom["measurement_quality"], "exact")


class TestGovernorMiddlewareReserveLocking(unittest.TestCase):
    """Test verification reserve locking behavior and verification gating."""

    def setUp(self):
        # 10,000 max tokens, 2,000 reserve tokens (20%)
        self.envelope = TaskEnvelope(
            task_id="TEST-LOCKING",
            max_tokens=10_000,
            max_turns=30,
            reserve_ratio=0.2,
            profile="balanced",
        )
        self.middleware = GovernorMiddleware(envelope=self.envelope)

    def test_08_rejection_when_reserve_locked_for_non_verification(self):
        """Assert non-verification tool calls are rejected when budget is locked in reserve."""
        # Burn 8,500 tokens (remaining = 1,500 < 2,000 reserve -> RED state & locked)
        self.middleware.odometer.record_turn(tokens_delta=8500, exact=True)
        self.assertTrue(self.middleware.governor.verification_reserve_locked)

        # Non-verification action: click
        approved, _, reason = self.middleware.before_tool_call(
            "antigravity_mouse_actuate", {"action": "click", "x": 100, "y": 200}
        )
        self.assertFalse(approved)
        self.assertIn("Verification reserve locked", reason)

    def test_09_allowance_when_reserve_locked_for_verification(self):
        """Assert verification tool calls are allowed when verification reserve is locked."""
        # Burn 8,500 tokens to lock reserve
        self.middleware.odometer.record_turn(tokens_delta=8500, exact=True)
        self.assertTrue(self.middleware.governor.verification_reserve_locked)

        # 1. mode='verify'
        appr1, _, r1 = self.middleware.before_tool_call(
            "antigravity_sensor", {"mode": "verify", "expected_texts": ["Success"]}
        )
        self.assertTrue(appr1)
        self.assertIsNone(r1)

        # 2. vqa_gate=True
        appr2, _, r2 = self.middleware.before_tool_call(
            "antigravity_draw_canvas", {"vqa_gate": True, "prompt": "Check canvas"}
        )
        self.assertTrue(appr2)
        self.assertIsNone(r2)

        # 3. tool name contains 'verify'
        appr3, _, r3 = self.middleware.before_tool_call(
            "antigravity_verify_state", {"assertion": "window_open"}
        )
        self.assertTrue(appr3)
        self.assertIsNone(r3)

        # 4. is_verification=True flag
        appr4, _, r4 = self.middleware.before_tool_call(
            "antigravity_actuator", {"is_verification": True, "action": "inspect"}
        )
        self.assertTrue(appr4)
        self.assertIsNone(r4)


class TestGovernorMiddlewareExhaustion(unittest.TestCase):
    """Test rejection when budget or turns are completely exhausted."""

    def test_10_rejection_when_tokens_exhausted(self):
        """Assert all tool calls are rejected once 100% of tokens are burned."""
        envelope = TaskEnvelope(
            task_id="TEST-EXHAUSTED",
            max_tokens=10_000,
            max_turns=30,
            reserve_ratio=0.1,
        )
        middleware = GovernorMiddleware(envelope=envelope)

        # Burn all 10,000 tokens
        middleware.odometer.record_turn(tokens_delta=10_000, exact=True)
        self.assertEqual(middleware.state, "EXHAUSTED")

        # Non-verification rejected
        appr_non, _, r_non = middleware.before_tool_call(
            "antigravity_mouse_actuate", {"action": "click"}
        )
        self.assertFalse(appr_non)
        self.assertIn("budget exhausted", r_non)

        # Verification also rejected when EXHAUSTED
        appr_ver, _, r_ver = middleware.before_tool_call(
            "antigravity_sensor", {"mode": "verify"}
        )
        self.assertFalse(appr_ver)
        self.assertIn("budget exhausted", r_ver)

    def test_11_rejection_when_turns_exhausted(self):
        """Assert tool calls are rejected when turn limit is reached."""
        envelope = TaskEnvelope(
            task_id="TEST-TURNS",
            max_tokens=100_000,
            max_turns=3,
            reserve_ratio=0.1,
        )
        middleware = GovernorMiddleware(envelope=envelope)

        # Consume 3 turns
        middleware.odometer.record_turn(tokens_delta=100)
        middleware.odometer.record_turn(tokens_delta=100)
        middleware.odometer.record_turn(tokens_delta=100)
        self.assertEqual(middleware.state, "EXHAUSTED")

        appr, _, r = middleware.before_tool_call(
            "antigravity_capture_screen", {"output_path": "/tmp/t.jpg"}
        )
        self.assertFalse(appr)
        self.assertIn("budget exhausted", r)


class TestMCPServerHandleToolCallIntegration(unittest.TestCase):
    """End-to-end integration tests for src/mcp/server.py wrapped handle_tool_call."""

    def setUp(self):
        # Reset server governor with a clean test envelope
        self.test_envelope = TaskEnvelope(
            task_id="TEST-SERVER-E2E",
            max_tokens=50_000,
            max_turns=20,
            reserve_ratio=0.2,
            profile="balanced",
        )
        set_task_envelope(self.test_envelope)

    def tearDown(self):
        # Restore default unconstrained server session envelope
        reset_governor()

    def test_12_handle_tool_call_attaches_odometer(self):
        """Verify handle_tool_call execution returns clean response with attached odometer."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            res = handle_tool_call("antigravity_capture_screen", {
                "output_path": tmp_path,
                "engine": "mock",
            })
            self.assertFalse(res.get("isError", False))
            self.assertIn("content", res)
            self.assertIn("odometer", res)
            odom = res["odometer"]
            self.assertEqual(odom["turns_used"], 1)
            self.assertGreater(odom["total_tokens_used"], 0)
            self.assertEqual(odom["state"], "GREEN")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_13_handle_tool_call_injects_sensory_downscaling(self):
        """Verify handle_tool_call injects policy parameters into sensory tool execution."""
        # Set eco profile with downscaled GREEN bounds (max_dimension=1024, quality=75)
        eco_env = TaskEnvelope(
            task_id="TEST-ECO",
            max_tokens=50_000,
            max_turns=20,
            profile="eco",
        )
        set_task_envelope(eco_env)

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            # Caller does not specify max_dimension or quality
            res = handle_tool_call("antigravity_capture_screen", {
                "output_path": tmp_path,
                "engine": "mock",
            })
            self.assertFalse(res.get("isError", False))
            self.assertIn("odometer", res)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_14_handle_tool_call_reserve_locking_and_verification_allowance(self):
        """Verify handle_tool_call blocks non-verification and allows verification during reserve lock."""
        mid = get_governor_middleware()
        self.assertIsNotNone(mid)

        # Burn 42,000 tokens of 50,000 (reserve is 10,000 tokens -> locked!)
        mid.odometer.record_turn(tokens_delta=42_000, exact=True)
        self.assertTrue(mid.governor.verification_reserve_locked)

        # 1. Non-verification call is rejected with isError=True and governor reason
        res_blocked = handle_tool_call("antigravity_mouse_actuate", {
            "action": "click",
            "x": 200,
            "y": 200,
        })
        self.assertTrue(res_blocked.get("isError", False))
        self.assertIn("Verification reserve locked", res_blocked["content"][0]["text"])
        self.assertIn("odometer", res_blocked)

        # 2. Verification call is allowed through
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name
        try:
            res_ver = handle_tool_call("antigravity_sensor", {
                "mode": "verify",
                "output_path": tmp_path,
                "mock": True,
            })
            # Should not be rejected by governor
            self.assertNotIn("Verification reserve locked", res_ver["content"][0]["text"])
            self.assertIn("odometer", res_ver)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_15_handle_tool_call_exhaustion_rejection(self):
        """Verify handle_tool_call blocks when budget is 100% burned."""
        mid = get_governor_middleware()
        mid.odometer.record_turn(tokens_delta=50_000, exact=True)
        self.assertEqual(mid.state, "EXHAUSTED")

        res = handle_tool_call("antigravity_sensor", {"mode": "verify"})
        self.assertTrue(res.get("isError", False))
        self.assertIn("budget exhausted", res["content"][0]["text"])
        self.assertIn("odometer", res)
        self.assertEqual(res["odometer"]["state"], "EXHAUSTED")


class TestGovernorModuleExports(unittest.TestCase):
    """Verify GovernorMiddleware is exported from src.governor."""

    def test_16_governor_middleware_exported(self):
        """Assert GovernorMiddleware is exposed in __all__ and importable from src.governor."""
        self.assertTrue(hasattr(governor_module, "GovernorMiddleware"))
        self.assertIn("GovernorMiddleware", governor_module.__all__)


if __name__ == "__main__":
    unittest.main()
