#!/usr/bin/env python3
"""
🧪 Test Suite: Antigravity Grind Tool & Non-Surrender Guardrails
Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Cross-Layer Fullstack / Control Layer

Validates:
  1. GoalBudget: Instantiation, defaults (min_exploration_turns=3, min_wall_clock_sec=120.0,
     max_token_spend=50000, required_assertions=['canvas_delta']), custom values, and limits.
  2. CanvasSensoryGate:
     - Detects visual changes >= 2.0% delta -> PASSED.
     - Detects visual changes < 2.0% delta -> FAILED.
     - Baseline frame capture and bounding rect region delta calculation.
     - MockFrameReader integration.
  3. WebSensoryGate:
     - Element existence, visibility (offsetWidth > 0), and rendered text matching.
     - Rejection on missing, hidden, or text-mismatched elements.
     - Mock Chrome Bridge query execution.
  4. AppSensoryGate:
     - Frontmost, unminimized, active window verification.
     - Rejection on background, minimized, or collapsed window states.
  5. GrindSession:
     - Turn tracking, elapsed time calculation, and token spend accumulation.
     - can_terminate() contract:
       * Rejects early termination if assertions unfulfilled and budget remains.
       * Accepts termination if all required assertions pass.
       * Accepts termination if BOTH min_exploration_turns AND min_wall_clock_sec are exhausted.
       * Accepts termination if max_token_spend is reached.
  6. HypothesisEscalator:
     - 3-tier recovery ladder:
       Tier 1: 5ms Keyboard Shortcut via AppCheatSheetEngine.
       Tier 2: Direct DOM selector via Chrome Bridge.
       Tier 3: Physical CoreGraphics click / localized OCR fallback.
     - Escalation progression and reset functionality.
  7. PrematureExitInterceptor:
     - Blocks exit when can_terminate() is False, returns high-priority retry prompt.
     - Permits exit when can_terminate() is True.
  8. DecoupledCoordinator Grind Integration:
     - attach_grind_budget and get_grind_session lifecycle.
     - intercept_completion_attempt blocking surrender and permitting legitimate completion.
     - Real-time telemetry reporting for grind status.
  9. Lockstep Parity:
     - Assert 0 diff between src/controller/grind_tool.py and plugin/server/grind_tool.py.
     - Assert 0 diff between src/controller/decoupled_coordinator.py and plugin/server/decoupled_coordinator.py.

Exit Code: 0 on 100% assertions green.
"""

import os
import sys
import time
import unittest
from typing import Dict, Any, List

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_CONTROLLER = os.path.join(PROJECT_ROOT, "src", "controller")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")
SRC_ACTUATION = os.path.join(PROJECT_ROOT, "src", "actuation")
SRC_PERCEPTION = os.path.join(PROJECT_ROOT, "src", "perception")
SRC_MEMORY = os.path.join(PROJECT_ROOT, "src", "memory")

for p in [PROJECT_ROOT, SRC_CONTROLLER, PLUGIN_SERVER, SRC_ACTUATION, SRC_PERCEPTION, SRC_MEMORY]:
    if p not in sys.path:
        sys.path.insert(0, p)

from grind_tool import (
    GoalBudget,
    SensoryAssertionResult,
    SensoryGate,
    CanvasSensoryGate,
    WebSensoryGate,
    AppSensoryGate,
    GrindSession,
    HypothesisEscalator,
    PrematureExitInterceptor
)
from decoupled_coordinator import DecoupledCoordinator


class MockFrameReader:
    """Simulates SharedMemoryFrameReader for CanvasSensoryGate testing."""
    def __init__(self, width: int = 100, height: int = 100, fill_byte: int = 0):
        self.width = width
        self.height = height
        self.stride = width * 4
        self.frame_index = 0
        self.buf = bytearray([fill_byte] * (self.stride * self.height))

    def get_latest_frame(self) -> Dict[str, Any]:
        self.frame_index += 1
        return {
            "raw_frame": bytes(self.buf),
            "width": self.width,
            "height": self.height,
            "stride": self.stride,
            "frame_index": self.frame_index
        }

    def mutate_pixels(self, changed_pixel_count: int, new_val: int = 255):
        """Mutates a given number of 4-byte pixels in the buffer."""
        total_pixels = self.width * self.height
        count = min(changed_pixel_count, total_pixels)
        for i in range(count):
            offset = i * 4
            self.buf[offset] = new_val
            self.buf[offset + 1] = new_val
            self.buf[offset + 2] = new_val
            self.buf[offset + 3] = 255


class TestGoalBudget(unittest.TestCase):
    """Unit tests for GoalBudget configuration and defaults."""

    def test_01_goal_budget_defaults(self):
        """Assert GoalBudget initializes with default parameters."""
        budget = GoalBudget()
        self.assertEqual(budget.min_exploration_turns, 3)
        self.assertEqual(budget.min_wall_clock_sec, 120.0)
        self.assertEqual(budget.max_token_spend, 50000)
        self.assertEqual(budget.required_assertions, ["canvas_delta"])
        self.assertTrue(budget.failure_escalation_enabled)

    def test_02_goal_budget_custom_parameters(self):
        """Assert GoalBudget accepts custom exploration budgets."""
        budget = GoalBudget(
            min_exploration_turns=5,
            min_wall_clock_sec=60.0,
            max_token_spend=20000,
            required_assertions=["canvas_delta", "web_sensory"],
            failure_escalation_enabled=False
        )
        self.assertEqual(budget.min_exploration_turns, 5)
        self.assertEqual(budget.min_wall_clock_sec, 60.0)
        self.assertEqual(budget.max_token_spend, 20000)
        self.assertEqual(len(budget.required_assertions), 2)
        self.assertFalse(budget.failure_escalation_enabled)


class TestCanvasSensoryGate(unittest.TestCase):
    """Unit tests for CanvasSensoryGate pixel delta assertions."""

    def setUp(self):
        self.gate = CanvasSensoryGate(threshold=2.0)
        self.w = 100
        self.h = 100
        self.total_pixels = self.w * self.h  # 10,000 pixels

    def test_03_canvas_delta_passed_above_threshold(self):
        """Assert >= 2.0% delta in target canvas bounding rect passes gate."""
        # 10,000 total pixels -> 2.0% is 200 pixels.
        # Mutate 250 pixels -> 2.5% delta
        reader1 = MockFrameReader(width=self.w, height=self.h, fill_byte=0)
        before_frame = reader1.get_latest_frame()

        reader2 = MockFrameReader(width=self.w, height=self.h, fill_byte=0)
        reader2.mutate_pixels(changed_pixel_count=250, new_val=255)
        after_frame = reader2.get_latest_frame()

        result = self.gate.evaluate(before_frame=before_frame, after_frame=after_frame)
        self.assertTrue(result.passed)
        self.assertGreaterEqual(result.metric_value, 2.0)
        self.assertEqual(result.threshold, 2.0)
        self.assertIn("PASSED", result.message)

    def test_04_canvas_delta_failed_below_threshold(self):
        """Assert < 2.0% delta in target canvas bounding rect fails gate."""
        # Mutate 50 pixels -> 0.5% delta < 2.0%
        reader1 = MockFrameReader(width=self.w, height=self.h, fill_byte=0)
        before_frame = reader1.get_latest_frame()

        reader2 = MockFrameReader(width=self.w, height=self.h, fill_byte=0)
        reader2.mutate_pixels(changed_pixel_count=50, new_val=255)
        after_frame = reader2.get_latest_frame()

        result = self.gate.evaluate(before_frame=before_frame, after_frame=after_frame)
        self.assertFalse(result.passed)
        self.assertLess(result.metric_value, 2.0)
        self.assertIn("FAILED", result.message)

    def test_05_canvas_delta_zero_change_fails(self):
        """Assert identical consecutive frames result in 0.0% delta and fail."""
        reader = MockFrameReader(width=self.w, height=self.h, fill_byte=100)
        frame1 = reader.get_latest_frame()
        frame2 = reader.get_latest_frame()

        result = self.gate.evaluate(before_frame=frame1, after_frame=frame2)
        self.assertFalse(result.passed)
        self.assertEqual(result.metric_value, 0.0)

    def test_06_canvas_baseline_capture_and_frame_reader(self):
        """Assert capture_baseline works seamlessly with evaluate and frame_reader."""
        reader = MockFrameReader(width=self.w, height=self.h, fill_byte=0)
        self.gate.capture_baseline(reader.get_latest_frame())

        # Mutate 300 pixels (3.0% delta)
        reader.mutate_pixels(changed_pixel_count=300, new_val=200)

        result = self.gate.evaluate(frame_reader=reader)
        self.assertTrue(result.passed)
        self.assertGreaterEqual(result.metric_value, 2.0)

    def test_07_canvas_bounding_rect_subregion(self):
        """Assert bounding_rect restricts delta computation to the specified sub-region."""
        reader1 = MockFrameReader(width=100, height=100, fill_byte=0)
        before_frame = reader1.get_latest_frame()

        # Mutate pixels in the top 20x20 region (400 pixels total)
        reader2 = MockFrameReader(width=100, height=100, fill_byte=0)
        reader2.mutate_pixels(changed_pixel_count=100, new_val=255)  # 100 pixels mutated
        after_frame = reader2.get_latest_frame()

        # In a 20x20 subregion (400 pixels), 100 changed pixels is 25.0% (> 2.0%)
        result = self.gate.evaluate(
            before_frame=before_frame,
            after_frame=after_frame,
            bounding_rect={"x": 0, "y": 0, "w": 20, "h": 20}
        )
        self.assertTrue(result.passed)
        self.assertGreaterEqual(result.metric_value, 2.0)


class TestWebSensoryGate(unittest.TestCase):
    """Unit tests for WebSensoryGate DOM element verification."""

    def setUp(self):
        self.gate = WebSensoryGate(target_selector="#canvas-root", expected_text="Drawing Canvas")

    def test_08_web_sensory_gate_success(self):
        """Assert visible DOM element with matching text passes WebSensoryGate."""
        element = {
            "found": True,
            "offsetWidth": 800,
            "offsetHeight": 600,
            "visible": True,
            "innerText": "Interactive Drawing Canvas v2"
        }
        res = self.gate.evaluate(element=element)
        self.assertTrue(res.passed)
        self.assertEqual(res.metric_value, 1.0)
        self.assertIn("verified", res.message)

    def test_09_web_sensory_gate_element_missing(self):
        """Assert missing DOM element fails WebSensoryGate."""
        res = self.gate.evaluate(element=None)
        self.assertFalse(res.passed)
        self.assertEqual(res.metric_value, 0.0)
        self.assertIn("not found", res.message)

    def test_10_web_sensory_gate_element_hidden_fails(self):
        """Assert DOM element with offsetWidth=0 fails visibility check."""
        element = {
            "found": True,
            "offsetWidth": 0,
            "offsetHeight": 600,
            "visible": False,
            "innerText": "Interactive Drawing Canvas"
        }
        res = self.gate.evaluate(element=element)
        self.assertFalse(res.passed)
        self.assertEqual(res.metric_value, 0.0)
        self.assertIn("not visible", res.message)

    def test_11_web_sensory_gate_text_mismatch_fails(self):
        """Assert DOM element with mismatched text fails rendered text check."""
        element = {
            "found": True,
            "offsetWidth": 800,
            "offsetHeight": 600,
            "visible": True,
            "innerText": "Settings Panel"
        }
        res = self.gate.evaluate(element=element, expected_text="Drawing Canvas")
        self.assertFalse(res.passed)
        self.assertIn("mismatch", res.message)


class TestAppSensoryGate(unittest.TestCase):
    """Unit tests for AppSensoryGate window status checks."""

    def setUp(self):
        self.gate = AppSensoryGate(target_app_name="Google Chrome")

    def test_12_app_sensory_gate_active_window_success(self):
        """Assert frontmost, unminimized, active window passes AppSensoryGate."""
        win_info = {
            "app_name": "Google Chrome",
            "frontmost": True,
            "minimized": False,
            "active": True,
            "bounds": {"x": 0, "y": 0, "w": 1920, "h": 1080}
        }
        res = self.gate.evaluate(window_info=win_info)
        self.assertTrue(res.passed)
        self.assertEqual(res.metric_value, 1.0)
        self.assertIn("frontmost", res.message)

    def test_13_app_sensory_gate_different_app_fails(self):
        """Assert different frontmost app fails AppSensoryGate."""
        win_info = {
            "app_name": "Finder",
            "frontmost": True,
            "minimized": False,
            "active": True,
            "bounds": {"x": 0, "y": 0, "w": 1920, "h": 1080}
        }
        res = self.gate.evaluate(window_info=win_info, target_app_name="Google Chrome")
        self.assertFalse(res.passed)
        self.assertIn("not frontmost", res.message)

    def test_14_app_sensory_gate_minimized_fails(self):
        """Assert minimized window fails AppSensoryGate."""
        win_info = {
            "app_name": "Google Chrome",
            "frontmost": True,
            "minimized": True,
            "active": False,
            "bounds": {"x": 0, "y": 0, "w": 0, "h": 0}
        }
        res = self.gate.evaluate(window_info=win_info)
        self.assertFalse(res.passed)
        self.assertIn("minimized", res.message)


class TestGrindSession(unittest.TestCase):
    """Unit tests for GrindSession metrics tracking and can_terminate() contract."""

    def test_15_grind_session_tracking(self):
        """Assert GrindSession records turns, tokens, and elapsed time."""
        budget = GoalBudget(min_exploration_turns=3, min_wall_clock_sec=120.0, max_token_spend=50000)
        session = GrindSession(budget=budget)

        self.assertEqual(session.turn_count, 0)
        session.record_turn(1)
        session.record_turn(2)
        self.assertEqual(session.turn_count, 3)

        self.assertEqual(session.tokens_used, 0)
        session.record_tokens(1500)
        session.record_tokens(500)
        self.assertEqual(session.tokens_used, 2000)

        # Elapsed time property
        self.assertGreaterEqual(session.elapsed_sec, 0.0)

    def test_16_can_terminate_premature_blocked(self):
        """Assert can_terminate() returns False when required assertions are unfulfilled and budget remains."""
        budget = GoalBudget(min_exploration_turns=3, min_wall_clock_sec=120.0, required_assertions=["canvas_delta"])
        session = GrindSession(budget=budget)
        session.record_turn(1)
        session.elapsed_sec = 10.0

        can_exit, reason = session.can_terminate()
        self.assertFalse(can_exit)
        self.assertIn("missing required assertions", reason)

    def test_17_can_terminate_allowed_when_assertions_pass(self):
        """Assert can_terminate() returns True when all required assertions pass."""
        budget = GoalBudget(min_exploration_turns=3, min_wall_clock_sec=120.0, required_assertions=["canvas_delta"])
        session = GrindSession(budget=budget)
        session.record_turn(1)  # Only 1 turn, but assertion passed!

        pass_result = SensoryAssertionResult(
            name="canvas_delta",
            passed=True,
            metric_value=4.2,
            threshold=2.0,
            message="Canvas delta passed"
        )
        session.record_assertion(pass_result)

        can_exit, reason = session.can_terminate()
        self.assertTrue(can_exit)
        self.assertIn("All required sensory assertions satisfied", reason)

    def test_18_can_terminate_allowed_when_exploration_budget_exhausted(self):
        """Assert can_terminate() returns True when BOTH min_exploration_turns AND min_wall_clock_sec are exhausted."""
        budget = GoalBudget(min_exploration_turns=3, min_wall_clock_sec=120.0, required_assertions=["canvas_delta"])
        session = GrindSession(budget=budget)

        # 1. Only turns exhausted: should still block
        session.record_turn(4)
        session.elapsed_sec = 30.0  # < 120s
        can_exit, _ = session.can_terminate()
        self.assertFalse(can_exit)

        # 2. Only time exhausted: should still block
        session.turn_count = 2  # < 3
        session.elapsed_sec = 130.0  # > 120s
        can_exit, _ = session.can_terminate()
        self.assertFalse(can_exit)

        # 3. Both turns AND time exhausted: permitted exit
        session.turn_count = 3
        session.elapsed_sec = 125.0
        can_exit, reason = session.can_terminate()
        self.assertTrue(can_exit)
        self.assertIn("Exploration budget exhausted", reason)

    def test_19_can_terminate_allowed_when_max_token_spend_reached(self):
        """Assert can_terminate() returns True when max_token_spend is reached."""
        budget = GoalBudget(max_token_spend=50000, required_assertions=["canvas_delta"])
        session = GrindSession(budget=budget)
        session.record_turn(1)
        session.record_tokens(55000)

        can_exit, reason = session.can_terminate()
        self.assertTrue(can_exit)
        self.assertIn("Maximum token spend reached", reason)


class TestHypothesisEscalator(unittest.TestCase):
    """Unit tests for HypothesisEscalator 3-tier escalation ladder."""

    def setUp(self):
        self.escalator = HypothesisEscalator()

    def test_20_tier_1_keyboard_shortcut_escalation(self):
        """Assert first failure produces Tier 1 5ms keyboard shortcut hypothesis."""
        hypo = self.escalator.get_next_hypothesis("select_pen_tool", context={"app_id": "canva_whiteboard"})
        self.assertEqual(hypo["tier"], 1)
        self.assertEqual(hypo["strategy"], "keyboard_shortcut")
        self.assertEqual(hypo["execution_payload"]["estimated_latency_ms"], 5)
        self.assertIn("5ms keyboard shortcut", hypo["description"])

    def test_21_tier_2_dom_selector_escalation(self):
        """Assert second failure escalates to Tier 2 DOM selector hypothesis."""
        self.escalator.get_next_hypothesis("select_pen_tool")  # Failure 1 -> Tier 1
        hypo2 = self.escalator.get_next_hypothesis("select_pen_tool")  # Failure 2 -> Tier 2

        self.assertEqual(hypo2["tier"], 2)
        self.assertEqual(hypo2["strategy"], "dom_selector")
        self.assertEqual(hypo2["execution_payload"]["type"], "bridge_dom_query")
        self.assertIn("DOM selector", hypo2["description"])

    def test_22_tier_3_physical_click_ocr_escalation(self):
        """Assert third failure escalates to Tier 3 physical click / OCR fallback."""
        self.escalator.get_next_hypothesis("select_pen_tool")  # Failure 1 -> Tier 1
        self.escalator.get_next_hypothesis("select_pen_tool")  # Failure 2 -> Tier 2
        hypo3 = self.escalator.get_next_hypothesis("select_pen_tool")  # Failure 3 -> Tier 3

        self.assertEqual(hypo3["tier"], 3)
        self.assertEqual(hypo3["strategy"], "physical_click_ocr")
        self.assertEqual(hypo3["execution_payload"]["type"], "click")
        self.assertIn("CoreGraphics click", hypo3["description"])

    def test_23_escalator_reset(self):
        """Assert reset() clears escalation counters."""
        self.escalator.get_next_hypothesis("action_a")
        self.escalator.get_next_hypothesis("action_a")
        self.assertEqual(self.escalator.get_tier_for_action("action_a"), 2)

        self.escalator.reset("action_a")
        self.assertEqual(self.escalator.get_tier_for_action("action_a"), 1)


class TestPrematureExitInterceptor(unittest.TestCase):
    """Unit tests for PrematureExitInterceptor non-surrender enforcement."""

    def setUp(self):
        self.interceptor = PrematureExitInterceptor()
        self.budget = GoalBudget(min_exploration_turns=3, min_wall_clock_sec=120.0, required_assertions=["canvas_delta"])
        self.session = GrindSession(budget=self.budget)

    def test_24_rejects_premature_exit_and_synthesizes_retry_prompt(self):
        """Assert premature exit is blocked with diagnostic telemetry and next hypothesis."""
        signal = {"status": "DONE", "action": "select_brush"}
        accepted, response = self.interceptor.intercept(signal, self.session)

        self.assertFalse(accepted)
        self.assertIsInstance(response, str)
        self.assertIn("PREMATURE EXIT INTERCEPTED", response)
        self.assertIn("Diagnostic Telemetry", response)
        self.assertIn("Structured Recovery Hypothesis", response)
        self.assertIn("Tier 1", response)

        # Turn count incremented on rejected exit
        self.assertEqual(self.session.turn_count, 1)

    def test_25_allows_exit_when_assertions_passed(self):
        """Assert exit is permitted when all required assertions have passed."""
        pass_res = SensoryAssertionResult(
            name="canvas_delta",
            passed=True,
            metric_value=3.5,
            threshold=2.0,
            message="Canvas stroke verified"
        )
        self.session.record_assertion(pass_res)

        signal = {"status": "DONE", "result": "Success"}
        accepted, response = self.interceptor.intercept(signal, self.session)

        self.assertTrue(accepted)
        self.assertEqual(response, signal)


class TestDecoupledCoordinatorGrindIntegration(unittest.TestCase):
    """Unit tests verifying DecoupledCoordinator integration with Grind Tool."""

    def test_26_coordinator_attach_grind_budget(self):
        """Assert DecoupledCoordinator cleanly attaches and returns GrindSession."""
        coord = DecoupledCoordinator(mock_actuation=True)
        budget = GoalBudget(min_exploration_turns=4, min_wall_clock_sec=60.0)

        session = coord.attach_grind_budget(budget)
        self.assertIsNotNone(session)
        self.assertIs(coord.get_grind_session(), session)
        self.assertEqual(session.budget.min_exploration_turns, 4)

        tel = coord.get_telemetry()
        self.assertTrue(tel["grind_active"])
        self.assertEqual(tel["grind_turns"], 0)
        self.assertFalse(tel["grind_can_terminate"])

    def test_27_coordinator_intercept_completion_attempt(self):
        """Assert intercept_completion_attempt blocks premature exit and allows completed exit."""
        coord = DecoupledCoordinator(mock_actuation=True)
        budget = GoalBudget(min_exploration_turns=3, min_wall_clock_sec=120.0, required_assertions=["canvas_delta"])
        session = coord.attach_grind_budget(budget)

        # Attempt premature completion
        allowed, prompt = coord.intercept_completion_attempt({"status": "DONE", "action": "pen"})
        self.assertFalse(allowed)
        self.assertIn("PREMATURE EXIT INTERCEPTED", prompt)

        # Satisfy assertion
        session.record_assertion(
            SensoryAssertionResult(name="canvas_delta", passed=True, metric_value=5.0, threshold=2.0, message="OK")
        )

        # Re-attempt completion
        allowed2, res2 = coord.intercept_completion_attempt({"status": "DONE", "summary": "Drawing finished"})
        self.assertTrue(allowed2)
        self.assertEqual(res2.get("status"), "DONE")


class TestLockstepParity(unittest.TestCase):
    """Unit tests asserting 100% lockstep parity across src/ and plugin/server/."""

    def test_28_grind_tool_lockstep_parity(self):
        """Assert 0 diff between src/controller/grind_tool.py and plugin/server/grind_tool.py."""
        src_path = os.path.join(SRC_CONTROLLER, "grind_tool.py")
        plugin_path = os.path.join(PLUGIN_SERVER, "grind_tool.py")

        self.assertTrue(os.path.exists(src_path), f"Missing {src_path}")
        self.assertTrue(os.path.exists(plugin_path), f"Missing {plugin_path}")

        with open(src_path, "r", encoding="utf-8") as f1, open(plugin_path, "r", encoding="utf-8") as f2:
            src_content = f1.read()
            plugin_content = f2.read()

        self.assertEqual(src_content, plugin_content, "Parity mismatch between src/ and plugin/ grind_tool.py")

    def test_29_decoupled_coordinator_lockstep_parity(self):
        """Assert 0 diff between src/controller/decoupled_coordinator.py and plugin/server/decoupled_coordinator.py."""
        src_path = os.path.join(SRC_CONTROLLER, "decoupled_coordinator.py")
        plugin_path = os.path.join(PLUGIN_SERVER, "decoupled_coordinator.py")

        self.assertTrue(os.path.exists(src_path), f"Missing {src_path}")
        self.assertTrue(os.path.exists(plugin_path), f"Missing {plugin_path}")

        with open(src_path, "r", encoding="utf-8") as f1, open(plugin_path, "r", encoding="utf-8") as f2:
            src_content = f1.read()
            plugin_content = f2.read()

        self.assertEqual(src_content, plugin_content, "Parity mismatch between src/ and plugin/ decoupled_coordinator.py")


if __name__ == "__main__":
    unittest.main()
