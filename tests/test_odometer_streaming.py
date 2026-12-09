#!/usr/bin/env python3
"""
Unit Test Suite: Dynamic Token Streaming, Pre-Flight Estimator, and 90% Threshold Pause Protocol
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Validates:
  1. PreFlightEstimator across all 4 archetypes (MICRO_SURGICAL_PATCH, OPEN_WHITEBOARD_SCENE,
     CLOSED_APP_GUI, FULLSTACK_QA_BUILD) with keyword matching, bounds checking, and aliases.
  2. Odometer telemetry badge formatting (with and without turn_tokens) and threshold detection.
  3. GovernorMiddleware visible telemetry badge appended to tool output content text.
  4. GovernorMiddleware non-blocking continuous execution, telemetry reporting, and extension.
  5. MCP server handle_tool_call and execute_tool_call integration.
"""

import os
import sys
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_GOVERNOR = os.path.join(SRC_DIR, "governor")

for p in [SRC_GOVERNOR, SRC_DIR, PROJECT_ROOT]:
    if os.path.exists(p):
        if p in sys.path:
            sys.path.remove(p)
        sys.path.insert(0, p)

from src.governor.envelope import TaskEnvelope
from src.governor.odometer import (
    Odometer,
    TokenEstimator,
    PreFlightEstimate,
    PreFlightEstimator,
)
from src.governor.middleware import GovernorMiddleware
from src.governor.governor import Governor
import src.mcp.server as mcp_server
from src.mcp.server import handle_tool_call, execute_tool_call


class TestPreFlightEstimatorArchetypes(unittest.TestCase):
    """Tests PreFlightEstimator classification and bounds across the 4 archetypes."""

    def test_01_micro_surgical_patch(self):
        """Assert task with patch/typo keywords maps to MICRO_SURGICAL_PATCH (~500-1200 tok, 1 turn)."""
        tasks = [
            "Apply micro surgical patch to fix typo in login route",
            "Hotfix one-line bug in authentication check",
            "Quick fix single file syntax error",
        ]
        for task in tasks:
            est = PreFlightEstimator.classify_and_estimate_task(task)
            self.assertIsInstance(est, PreFlightEstimate)
            self.assertEqual(est.archetype, "MICRO_SURGICAL_PATCH")
            self.assertGreaterEqual(est.estimated_tokens, 500)
            self.assertLessEqual(est.estimated_tokens, 1200)
            self.assertEqual(est.min_tokens, 500)
            self.assertEqual(est.max_tokens, 1200)
            self.assertEqual(est.estimated_turns, 1)
            self.assertEqual(est.min_turns, 1)
            self.assertEqual(est.max_turns, 1)
            # Aliases
            self.assertEqual(est.tokens, est.estimated_tokens)
            self.assertEqual(est.turns, est.estimated_turns)

    def test_02_open_whiteboard_scene(self):
        """Assert task with drawing/canvas keywords maps to OPEN_WHITEBOARD_SCENE (~2000-3500 tok, 2 turns)."""
        tasks = [
            ("Draw architectural diagram on whiteboard canvas", "excalidraw"),
            ("Sketch flowchart shapes and connector strokes", "tldraw"),
            ("Render creative freehand illustration on virtual whiteboard", None),
        ]
        for desc, ctx in tasks:
            est = PreFlightEstimator.classify_and_estimate_task(desc, app_context=ctx)
            self.assertEqual(est.archetype, "OPEN_WHITEBOARD_SCENE")
            self.assertGreaterEqual(est.estimated_tokens, 2000)
            self.assertLessEqual(est.estimated_tokens, 3500)
            self.assertEqual(est.min_tokens, 2000)
            self.assertEqual(est.max_tokens, 3500)
            self.assertEqual(est.estimated_turns, 2)
            self.assertEqual(est.min_turns, 2)
            self.assertEqual(est.max_turns, 2)

    def test_03_closed_app_gui(self):
        """Assert task with GUI/desktop app keywords maps to CLOSED_APP_GUI (~4000-6500 tok, 3-5 turns)."""
        tasks = [
            ("Click button and fill out form inputs in desktop calculator app", "calculator"),
            ("Navigate native app settings window and toggle options", "system_settings"),
            ("Inspect UI elements on active screen and click submit", "desktop"),
        ]
        for desc, ctx in tasks:
            est = PreFlightEstimator.classify_and_estimate_task(desc, app_context=ctx)
            self.assertEqual(est.archetype, "CLOSED_APP_GUI")
            self.assertGreaterEqual(est.estimated_tokens, 4000)
            self.assertLessEqual(est.estimated_tokens, 6500)
            self.assertEqual(est.min_tokens, 4000)
            self.assertEqual(est.max_tokens, 6500)
            self.assertGreaterEqual(est.estimated_turns, 3)
            self.assertLessEqual(est.estimated_turns, 5)

    def test_04_fullstack_qa_build(self):
        """Assert task with QA/build keywords maps to FULLSTACK_QA_BUILD (~12000-20000 tok, 6-10 turns)."""
        tasks = [
            ("Execute fullstack end-to-end regression test suite and verify build", "ci/cd"),
            ("Run full-stack QA automation pipeline and certification", "pipeline"),
            ("Verify all integration tests and regression coverage across repo", "test_suite"),
        ]
        for desc, ctx in tasks:
            est = PreFlightEstimator.classify_and_estimate_task(desc, app_context=ctx)
            self.assertEqual(est.archetype, "FULLSTACK_QA_BUILD")
            self.assertGreaterEqual(est.estimated_tokens, 12000)
            self.assertLessEqual(est.estimated_tokens, 20000)
            self.assertEqual(est.min_tokens, 12000)
            self.assertEqual(est.max_tokens, 20000)
            self.assertGreaterEqual(est.estimated_turns, 6)
            self.assertLessEqual(est.estimated_turns, 10)

    def test_05_direct_archetype_name_matching(self):
        """Assert passing direct archetype names or keywords resolves cleanly."""
        for arch_name in ["MICRO_SURGICAL_PATCH", "OPEN_WHITEBOARD_SCENE", "CLOSED_APP_GUI", "FULLSTACK_QA_BUILD"]:
            est = PreFlightEstimator.classify_and_estimate_task(arch_name)
            self.assertEqual(est.archetype, arch_name)
            self.assertGreater(est.confidence, 0.9)

    def test_06_estimate_serialization(self):
        """Assert to_dict produces correct dictionary representation."""
        est = PreFlightEstimator.classify_and_estimate_task("micro patch")
        d = est.to_dict()
        self.assertEqual(d["archetype"], "MICRO_SURGICAL_PATCH")
        self.assertIn("min_tokens", d)
        self.assertIn("max_tokens", d)
        self.assertIn("estimated_tokens", d)
        self.assertIn("min_turns", d)
        self.assertIn("max_turns", d)
        self.assertIn("estimated_turns", d)
        self.assertIn("confidence", d)
        self.assertIn("rationale", d)


class TestOdometerTelemetryAndThreshold(unittest.TestCase):
    """Tests Odometer format_telemetry_badge and is_threshold_reached."""

    def test_01_badge_formatting_without_turn_tokens(self):
        """Assert badge formatting includes state, turn, tokens, and percentage."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        odo.record_turn(tokens_delta=1500, exact=True)
        badge = odo.format_telemetry_badge()
        self.assertIn("Odometer", badge)
        self.assertIn("GREEN", badge)
        self.assertIn("Turn 1/30", badge)
        self.assertIn("1,500/100,000", badge)
        self.assertIn("1.5%", badge)
        self.assertIn("Rem: 98,500", badge)

    def test_02_badge_formatting_with_turn_tokens(self):
        """Assert badge formatting displays turn delta token increment."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        odo.record_turn(tokens_delta=2500, exact=True)
        badge = odo.format_telemetry_badge(turn_tokens=2500)
        self.assertIn("+2,500 tok", badge)
        self.assertIn("Turn 1/30", badge)

    def test_03_is_threshold_reached_logic(self):
        """Assert is_threshold_reached accurately evaluates against the given ratio."""
        odo = Odometer(max_tokens=10_000, max_turns=30)
        self.assertFalse(odo.is_threshold_reached(0.90))

        # 5,000 tokens (50%)
        odo.record_turn(tokens_delta=5000, exact=True)
        self.assertFalse(odo.is_threshold_reached(0.90))
        self.assertTrue(odo.is_threshold_reached(0.50))

        # 8,999 tokens (89.99%)
        odo.record_turn(tokens_delta=3999, exact=True)
        self.assertFalse(odo.is_threshold_reached(0.90))

        # Reach 9,000 tokens (90%)
        odo.record_turn(tokens_delta=1, exact=True)
        self.assertTrue(odo.is_threshold_reached(0.90))

        # Exceed 90%
        odo.record_turn(tokens_delta=500, exact=True)
        self.assertTrue(odo.is_threshold_reached(0.90))


class TestGovernorMiddlewareStreamingBadge(unittest.TestCase):
    """Tests GovernorMiddleware visible telemetry badge injection in after_tool_call."""

    def test_01_after_tool_call_appends_badge_to_content_text(self):
        """Assert telemetry badge is appended visibly with newline to content[0]['text']."""
        envelope = TaskEnvelope(
            task_id="TEST-BADGE",
            max_tokens=50_000,
            max_turns=20,
        )
        middleware = GovernorMiddleware(envelope=envelope)

        mock_result = {
            "content": [
                {
                    "type": "text",
                    "text": "Screenshot captured successfully: /tmp/screen.jpg",
                }
            ]
        }

        updated = middleware.after_tool_call(
            tool_name="antigravity_capture_screen",
            arguments={"output_path": "/tmp/screen.jpg"},
            result=mock_result,
            exact_tokens=450,
        )

        self.assertIn("odometer", updated)
        first_content = updated["content"][0]["text"]
        self.assertTrue(first_content.startswith("Screenshot captured successfully: /tmp/screen.jpg\n"))
        self.assertIn("📊 [Odometer: GREEN]", first_content)
        self.assertIn("Turn 1/20", first_content)
        self.assertIn("+450 tok", first_content)

    def test_02_after_tool_call_preserves_non_content_dicts(self):
        """Assert after_tool_call attaches compact odometer dictionary even without content list."""
        envelope = TaskEnvelope(task_id="TEST-PLAIN", max_tokens=10_000)
        middleware = GovernorMiddleware(envelope=envelope)
        plain_result = {"status": "ok", "value": 42}

        updated = middleware.after_tool_call(
            tool_name="antigravity_actuate",
            arguments={},
            result=plain_result,
            exact_tokens=100,
        )
        self.assertIn("odometer", updated)
        self.assertEqual(updated["status"], "ok")


class TestGovernorMiddlewareThresholdPauseAndExtension(unittest.TestCase):
    """Tests non-blocking continuous execution, dynamic telemetry reporting, and budget extension."""

    def setUp(self):
        self.envelope = TaskEnvelope(
            task_id="TEST-THRESHOLD-CONTINUOUS",
            max_tokens=10_000,
            max_turns=20,
            reserve_ratio=0.1,
            threshold_pause_ratio=0.90,
            allow_threshold_pause=False,
            threshold_alerted=False,
        )
        self.middleware = GovernorMiddleware(envelope=self.envelope)

    def test_01_non_blocking_continuous_execution_at_90_percent(self):
        """Assert tool call is not blocked by artificial 90% threshold pause and live telemetry is reported."""
        # Burn 9,000 tokens (exactly 90%)
        self.middleware.odometer.record_turn(tokens_delta=9000, exact=True)
        self.assertTrue(self.middleware.odometer.is_threshold_reached(0.90))
        self.assertFalse(self.envelope.threshold_alerted)

        # Verification call allowed continuously without artificial threshold pause
        approved, modified_args, reason = self.middleware.before_tool_call(
            "antigravity_sensor", {"mode": "verify"}
        )
        self.assertTrue(approved)
        self.assertIsNone(reason)
        self.assertFalse(self.envelope.threshold_alerted)

        # Verify dynamic live telemetry badge in after_tool_call
        mock_result = {"content": [{"type": "text", "text": "Verification assertion complete"}]}
        res = self.middleware.after_tool_call("antigravity_sensor", {"mode": "verify"}, mock_result, exact_tokens=100)
        self.assertIn("odometer", res)
        badge_text = res["content"][0]["text"]
        self.assertIn("📊 [Odometer:", badge_text)
        self.assertIn("Turn 2/20", badge_text)
        self.assertIn("9,100/10,000", badge_text)
        self.assertIn("91.0%", badge_text)

    def test_02_verification_call_allowed_during_high_burn(self):
        """Assert verification tool calls are not blocked at 90% threshold for continuous execution."""
        self.middleware.odometer.record_turn(tokens_delta=9000, exact=True)

        # Verification call
        approved, modified_args, reason = self.middleware.before_tool_call(
            "antigravity_sensor", {"mode": "verify"}
        )
        self.assertTrue(approved)
        self.assertIsNone(reason)

    def test_03_subsequent_extension_behavior(self):
        """Assert extending the budget updates limits and allows non-verification actions."""
        self.middleware.odometer.record_turn(tokens_delta=9000, exact=True)

        # Before extension: at 90% burn in RED state, normal governor reserve locking rejects non-verification
        approved, _, reason = self.middleware.before_tool_call(
            "antigravity_mouse_actuate", {"action": "click"}
        )
        self.assertFalse(approved)
        self.assertIn("Verification reserve locked", reason)
        self.assertNotIn("Budget threshold reached", reason)

        # Extend budget from 10,000 to 20,000 (burn drops to 45% GREEN state)
        self.middleware.extend_budget(new_max_tokens=20_000)
        self.assertEqual(self.envelope.max_tokens, 20_000)
        self.assertEqual(self.middleware.odometer.max_tokens, 20_000)
        self.assertFalse(self.envelope.threshold_alerted)
        self.assertFalse(self.middleware.odometer.is_threshold_reached(0.90))

        # Subsequent call now succeeds!
        appr_after, _, r_after = self.middleware.before_tool_call(
            "antigravity_mouse_actuate", {"action": "click"}
        )
        self.assertTrue(appr_after)
        self.assertIsNone(r_after)

    def test_04_threshold_pause_rejection_removed_regardless_of_flag(self):
        """Assert threshold pause blocking is completely eliminated even if allow_threshold_pause is True."""
        self.envelope.allow_threshold_pause = True
        self.middleware.odometer.record_turn(tokens_delta=9000, exact=True)

        approved, _, reason = self.middleware.before_tool_call(
            "antigravity_sensor", {"mode": "verify"}
        )
        self.assertTrue(approved)
        self.assertIsNone(reason)
        self.assertFalse(self.envelope.threshold_alerted)


class TestMCPServerThresholdPauseIntegration(unittest.TestCase):
    """Tests mcp_server.handle_tool_call and execute_tool_call continuous execution and live telemetry."""

    def setUp(self):
        self.envelope = TaskEnvelope(
            task_id="TEST-MCP-INTEGRATION",
            max_tokens=10_000,
            threshold_pause_ratio=0.90,
            allow_threshold_pause=False,
            threshold_alerted=False,
        )
        mcp_server.set_task_envelope(self.envelope)

    def tearDown(self):
        mcp_server.reset_governor()

    def test_01_handle_tool_call_continuous_execution_telemetry(self):
        """Assert handle_tool_call does not produce 90% threshold pause rejection and preserves live telemetry."""
        middleware = mcp_server.get_governor_middleware()
        middleware.odometer.record_turn(tokens_delta=9000, exact=True)

        # Verification call succeeds continuously and returns dynamic telemetry badge
        res = handle_tool_call("antigravity_spatial_memory", {"action": "get_state", "mode": "verify"})
        self.assertFalse(res.get("isError", False))
        content_text = res["content"][0]["text"]
        self.assertNotIn("Budget threshold reached:", content_text)
        self.assertNotIn("Execution paused for user extension", content_text)
        self.assertIn("📊 [Odometer:", content_text)
        self.assertIn("9,120/10,000", content_text)
        self.assertIn("odometer", res)

    def test_02_execute_tool_call_alias(self):
        """Assert execute_tool_call alias matches handle_tool_call."""
        self.assertEqual(handle_tool_call, execute_tool_call)


if __name__ == "__main__":
    unittest.main()
