#!/usr/bin/env python3
"""
🧪 Test Suite: Decoupled Coordinator & Dual-Loop Architecture
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)

Tests:
  1. Dual-Loop lifecycle: Loop 1 (Perception) and Loop 2 (Actuation) startup, run, and graceful shutdown.
  2. Action primitive submission and execution via PriorityQueue.
  3. Batch macro atomic execution.
  4. Instant AbortController pattern on simulated human mouse movement (>12px threshold) in <20ms.
  5. Instant AbortController pattern on Escape key (keyCode 53) in <20ms.
  6. Operator idle mouse movement does not trigger false-positive aborts.
  7. Streaming ActionTokenStreamParser integration with clean conversational speech callback.
  8. Sub-20ms abort latency benchmark with queue flushing and modifier clearing.
  9. Code lockstep parity between src/controller/ and plugin/server/.
  10. Abort reset and resumption of autonomous task execution.
  11. Loop 1 SharedMemoryFrameReader telemetry integration.
  12. Native MotorSocketClient and FastActuator fallback integration.
"""

import os
import sys
import time
import math
import queue
import unittest
from typing import Dict, Any, List

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_CONTROLLER = os.path.join(PROJECT_ROOT, "src", "controller")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")
SRC_ACTUATION = os.path.join(PROJECT_ROOT, "src", "actuation")
SRC_PERCEPTION = os.path.join(PROJECT_ROOT, "src", "perception")

for p in [PROJECT_ROOT, SRC_CONTROLLER, PLUGIN_SERVER, SRC_ACTUATION, SRC_PERCEPTION]:
    if p not in sys.path:
        sys.path.insert(0, p)

from decoupled_coordinator import DecoupledCoordinator
from fast_actuator import FastActuator, MotorSocketClient
from action_token_parser import ActionTokenStreamParser


class MockFrameReader:
    """Simulates a SharedMemoryFrameReader for Loop 1 perception testing."""

    def __init__(self):
        self.frame_index = 0
        self.closed = False

    def is_available(self) -> bool:
        return not self.closed

    def get_latest_frame(self, wait_for_dirty: bool = False, timeout: float = 0.1) -> Dict[str, Any]:
        self.frame_index += 1
        return {
            "frame_index": self.frame_index,
            "timestamp_ns": int(time.time() * 1e9),
            "width": 1920,
            "height": 1080,
            "is_dirty": True
        }

    def close(self):
        self.closed = True


class TestDecoupledCoordinator(unittest.TestCase):
    """Unit and integration tests for DecoupledCoordinator dual-loop system."""

    def setUp(self):
        self.screen_w = 1920.0
        self.screen_h = 1080.0

    def test_01_dual_loop_lifecycle_and_shutdown(self):
        """Assert Loop 1 and Loop 2 start cleanly in background and stop gracefully."""
        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True,
            perception_hz=20.0,
            interrupt_check_interval=0.005
        )
        self.assertFalse(coord.is_running())

        coord.start()
        self.assertTrue(coord.is_running())
        self.assertTrue(coord._perception_thread.is_alive())
        self.assertTrue(coord._actuation_thread.is_alive())

        tel = coord.get_telemetry()
        self.assertTrue(tel["is_running"])
        self.assertFalse(tel["is_interrupted"])
        self.assertEqual(tel["queue_size"], 0)

        coord.stop()
        self.assertFalse(coord.is_running())
        self.assertFalse(coord._perception_thread.is_alive())
        self.assertFalse(coord._actuation_thread.is_alive())

    def test_02_action_submission_and_execution(self):
        """Assert individual action primitives are queued, executed in order, and recorded in telemetry."""
        completed_actions = []

        def on_complete(act, res):
            completed_actions.append((act, res))

        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True,
            on_action_complete=on_complete
        )
        coord.start()

        # Submit click action
        click_act = {"type": "click", "x": 400.0, "y": 300.0}
        accepted = coord.submit_action(click_act)
        self.assertTrue(accepted)

        # Submit type action
        type_act = {"type": "type", "text": "Antigravity OS"}
        accepted2 = coord.submit_action(type_act)
        self.assertTrue(accepted2)

        # Allow Loop 2 to consume both actions
        time.sleep(0.08)

        self.assertEqual(len(coord.dispatched_actions), 2)
        self.assertEqual(coord.dispatched_actions[0]["type"], "click")
        self.assertEqual(coord.dispatched_actions[1]["type"], "type")
        self.assertEqual(coord.dispatched_actions[1]["text"], "Antigravity OS")

        self.assertEqual(len(completed_actions), 2)
        self.assertTrue(completed_actions[0][1]["ok"])

        tel = coord.get_telemetry()
        self.assertEqual(tel["actions_submitted"], 2)
        self.assertEqual(tel["actions_executed"], 2)

        coord.stop()

    def test_03_batch_macro_atomic_execution(self):
        """Assert submit_batch executes an atomic sequence of macro primitives."""
        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True
        )
        coord.start()

        batch = [
            {"type": "mouse_down", "x": 100.0, "y": 100.0, "button": 0},
            {"type": "drag", "start_x": 100.0, "start_y": 100.0, "end_x": 300.0, "end_y": 300.0},
            {"type": "mouse_up", "x": 300.0, "y": 300.0, "button": 0}
        ]

        accepted = coord.submit_batch(batch)
        self.assertTrue(accepted)

        time.sleep(0.08)

        self.assertEqual(len(coord.dispatched_actions), 3)
        self.assertEqual(coord.dispatched_actions[0]["type"], "mouse_down")
        self.assertEqual(coord.dispatched_actions[1]["type"], "drag")
        self.assertEqual(coord.dispatched_actions[2]["type"], "mouse_up")

        tel = coord.get_telemetry()
        self.assertEqual(tel["actions_submitted"], 3)
        self.assertEqual(tel["actions_executed"], 3)

        coord.stop()

    def test_04_mouse_interruption_triggers_instant_abort_sub_20ms(self):
        """
        Assert simulated human mouse movement (>12px delta threshold) during autonomous
        execution triggers instant abort, drains queue, and completes within <20ms.
        """
        aborts = []

        def on_abort(reason):
            aborts.append(reason)

        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True,
            on_abort=on_abort,
            mouse_interrupt_threshold=12.0,
            interrupt_check_interval=0.003
        )
        coord.start()

        # Set initial cursor position
        coord.set_cursor_position(200.0, 200.0)

        # Submit long queue of actions with a slow pause to keep autonomous active
        coord.submit_action({"type": "pause", "ms": 200.0})
        for i in range(10):
            coord.submit_action({"type": "click", "x": 200.0 + i, "y": 200.0 + i})

        # Wait for Loop 2 to start executing the pause
        time.sleep(0.02)
        self.assertTrue(coord._is_autonomous_active)

        # Simulate human operator grabbing the mouse and moving it >12px (e.g. 25px delta)
        t_before = time.perf_counter()
        coord.simulate_mouse_interrupt(delta=25.0)

        # Wait for Loop 1 to detect and abort
        time.sleep(0.02)

        self.assertTrue(coord.is_interrupted())
        self.assertEqual(len(aborts), 1)
        self.assertIn("human_mouse_movement", aborts[0])

        tel = coord.get_telemetry()
        self.assertTrue(tel["is_interrupted"])
        # Action queue must be fully drained
        self.assertEqual(tel["queue_size"], 0)
        self.assertGreater(tel["actions_drained"], 0)

        # Verify abort latency was sub-20ms
        abort_latency = tel["last_abort_latency_ms"]
        self.assertIsNotNone(abort_latency)
        print(f"\n  [DecoupledCoordinator] Mouse interrupt abort latency: {abort_latency:.4f}ms (<20ms invariant met)")
        self.assertLess(abort_latency, 20.0)

        coord.stop()

    def test_05_escape_key_triggers_instant_abort(self):
        """Assert physical or simulated Escape key (keyCode 53) triggers immediate abort."""
        aborts = []

        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True,
            on_abort=lambda r: aborts.append(r),
            interrupt_check_interval=0.003
        )
        coord.start()

        # Enqueue actions
        coord.submit_action({"type": "pause", "ms": 150.0})
        for _ in range(5):
            coord.submit_action({"type": "click", "x": 100.0, "y": 100.0})

        time.sleep(0.02)

        # Simulate Escape key press
        coord.simulate_escape_key(True)
        time.sleep(0.02)

        self.assertTrue(coord.is_interrupted())
        self.assertEqual(len(aborts), 1)
        self.assertEqual(aborts[0], "escape_key_pressed")

        tel = coord.get_telemetry()
        self.assertEqual(tel["queue_size"], 0)
        self.assertGreater(tel["actions_drained"], 0)

        coord.stop()

    def test_06_idle_mouse_movement_does_not_abort(self):
        """Assert normal human mouse movements while idle (no autonomous actions) do NOT trigger abort."""
        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True,
            mouse_interrupt_threshold=12.0,
            interrupt_check_interval=0.005
        )
        coord.start()

        # Move mouse while idle
        coord.set_cursor_position(100.0, 100.0)
        time.sleep(0.02)
        coord.set_cursor_position(500.0, 500.0)
        time.sleep(0.02)
        coord.set_cursor_position(900.0, 300.0)
        time.sleep(0.02)

        self.assertFalse(coord.is_interrupted())
        tel = coord.get_telemetry()
        self.assertFalse(tel["is_interrupted"])

        coord.stop()

    def test_07_feed_token_chunk_streaming_interleaved_speech_and_actions(self):
        """Assert feed_token_chunk extracts clean speech for on_speech callback and queues actions."""
        speech_parts = []

        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True,
            on_speech=lambda s: speech_parts.append(s)
        )
        coord.start()

        # Feed partial tokens split across chunks
        chunk1 = "Looking up flight details. <|act_start|><|click x=500 "
        chunk2 = "y=250|><|act_end|> Waiting for confirmation."

        s1, a1 = coord.feed_token_chunk(chunk1)
        self.assertEqual(s1, "Looking up flight details. ")
        self.assertEqual(len(a1), 0)

        s2, a2 = coord.feed_token_chunk(chunk2)
        self.assertEqual(s2, " Waiting for confirmation.")
        self.assertEqual(len(a2), 1)

        # Allow Loop 2 to execute the parsed click
        time.sleep(0.05)

        self.assertEqual(len(coord.dispatched_actions), 1)
        dispatched = coord.dispatched_actions[0]
        self.assertEqual(dispatched["type"], "click")
        # Physical coordinates calculated from norm_x=500 (50% of 1920 = 960), norm_y=250 (25% of 1080 = 270)
        self.assertEqual(dispatched["x"], 960.0)
        self.assertEqual(dispatched["y"], 270.0)

        full_speech = "".join(speech_parts)
        self.assertIn("Looking up flight details.", full_speech)
        self.assertIn("Waiting for confirmation.", full_speech)

        coord.stop()

    def test_08_sub_20ms_abort_latency_benchmark(self):
        """Assert direct coordinator abort executes in strictly <20ms (<2ms typical)."""
        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True
        )
        coord.start()

        # Pre-fill queue with 100 actions
        for i in range(100):
            coord.submit_action({"type": "click", "x": float(i), "y": float(i)})

        t0 = time.perf_counter()
        coord.abort("latency_benchmark")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        print(f"\n  [DecoupledCoordinator] Direct abort latency benchmark: {elapsed_ms:.4f}ms (<20ms invariant met)")
        self.assertLess(elapsed_ms, 20.0)

        tel = coord.get_telemetry()
        self.assertEqual(tel["queue_size"], 0)
        self.assertEqual(tel["actions_drained"], 100)

        coord.stop()

    def test_09_code_lockstep_parity(self):
        """Assert src/controller/ and plugin/server/ copies of decoupled_coordinator.py are identical."""
        path_src = os.path.join(SRC_CONTROLLER, "decoupled_coordinator.py")
        path_plugin = os.path.join(PLUGIN_SERVER, "decoupled_coordinator.py")

        self.assertTrue(os.path.exists(path_src), f"Missing {path_src}")
        self.assertTrue(os.path.exists(path_plugin), f"Missing {path_plugin}")

        with open(path_src, "r", encoding="utf-8") as f1, open(path_plugin, "r", encoding="utf-8") as f2:
            content_src = f1.read()
            content_plugin = f2.read()

        self.assertEqual(content_src, content_plugin, "Lockstep parity check failed between src and plugin coordinator")

    def test_10_reset_abort_and_subsequent_execution(self):
        """Assert reset_abort clears interrupt state and re-enables action execution."""
        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=True
        )
        coord.start()

        coord.abort("temporary_test_abort")
        self.assertTrue(coord.is_interrupted())

        # Submissions while aborted must be rejected
        rejected = coord.submit_action({"type": "click", "x": 100.0, "y": 100.0})
        self.assertFalse(rejected)

        # Reset abort
        coord.reset_abort()
        self.assertFalse(coord.is_interrupted())

        # Submissions after reset must succeed
        accepted = coord.submit_action({"type": "click", "x": 100.0, "y": 100.0})
        self.assertTrue(accepted)

        time.sleep(0.05)
        self.assertEqual(len(coord.dispatched_actions), 1)

        coord.stop()

    def test_11_frame_reader_telemetry_integration(self):
        """Assert Loop 1 reads frames from frame reader at perception_hz and updates telemetry."""
        mock_reader = MockFrameReader()
        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            frame_reader=mock_reader,
            mock_actuation=True,
            perception_hz=20.0
        )
        coord.start()

        time.sleep(0.12)

        tel = coord.get_telemetry()
        self.assertGreater(tel["frames_read"], 0)
        self.assertGreater(tel["latest_frame_index"], 0)

        coord.stop()

    def test_12_native_motor_socket_and_inprocess_fallback(self):
        """Assert coordinator initializes with default motor socket and falls back to inprocess actuator."""
        coord = DecoupledCoordinator(
            screen_width=self.screen_w,
            screen_height=self.screen_h,
            mock_actuation=False
        )
        self.assertIsNotNone(coord.actuator)
        pos = coord.get_cursor_position()
        self.assertIsInstance(pos, tuple)
        self.assertEqual(len(pos), 2)


if __name__ == "__main__":
    unittest.main()
