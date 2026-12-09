#!/usr/bin/env python3
"""
🧪 Test Suite: Speculative Forward Execution & Action Chunking Highway (AGY-MOTOR-PHASE-5)
Validates:
  1. ActionChunk dataclass, serialization roundtrip, and status validation.
  2. ActionChunker temporal chunking (k in [2, 10], default 5) and bounds validation.
  3. ActionChunker compilation and chunking of PlaybookSpec from PlaybookEngine.
  4. High-throughput 400 Hz batch motor streaming.
  5. Speculative forward execution when checkpoint assertions pass (100% verified).
  6. SpeculativeRollbackGuardrail immediate abort (<5ms), queue drain, modifier clearing,
     mouse button release, and compensating action dispatch.
  7. Speculative pipeline failure handling and multi-chunk rollback cascades.
  8. Integration with DecoupledCoordinator and PlaybookEngine.
  9. 100% lockstep parity between src/actuation/ and plugin/server/ (0 diff).
"""

import os
import sys
import time
import queue
import unittest
import subprocess
from typing import Dict, Any, List

# Setup sys.path for test discovery
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_ACTUATION = os.path.join(PROJECT_ROOT, "src", "actuation")
SRC_CONTROLLER = os.path.join(PROJECT_ROOT, "src", "controller")
SRC_MEMORY = os.path.join(PROJECT_ROOT, "src", "memory")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")

for p in [PROJECT_ROOT, SRC_ACTUATION, SRC_CONTROLLER, SRC_MEMORY, PLUGIN_SERVER]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from speculative_motor_pipeline import (
    ActionChunk,
    ActionChunker,
    SpeculativeRollbackGuardrail,
    SpeculativeMotorPipeline,
    CHUNK_STATUS_PENDING,
    CHUNK_STATUS_EXECUTING,
    CHUNK_STATUS_VERIFIED,
    CHUNK_STATUS_ROLLED_BACK,
)
from playbook_engine import PlaybookSpec, PlaybookAction, PlaybookEngine
from decoupled_coordinator import DecoupledCoordinator


class MockMotorClient:
    """Mock motor client for fast, deterministic unit testing."""
    def __init__(self):
        self.dispatched_actions: List[Dict[str, Any]] = []
        self.commands_received: List[Dict[str, Any]] = []
        self.mouse_up_called: int = 0
        self.mouse_down_called: int = 0
        self.clear_modifiers_called: int = 0
        self.connected: bool = True

    def is_connected(self) -> bool:
        return self.connected

    def execute_action(self, action: Dict[str, Any]) -> Dict[str, Any]:
        self.dispatched_actions.append(dict(action))
        act_type = str(action.get("type") or action.get("action", "")).lower()
        if act_type == "mouse_up":
            self.mouse_up_called += 1
        elif act_type == "mouse_down":
            self.mouse_down_called += 1
        elif act_type == "clear_modifiers":
            self.clear_modifiers_called += 1
        return {"ok": True, "action": act_type}

    def send_command(self, command: str, **kwargs) -> Dict[str, Any]:
        entry = {"command": command, **kwargs}
        self.commands_received.append(entry)
        cmd_upper = command.upper()
        if cmd_upper == "MOUSE_UP":
            self.mouse_up_called += 1
            return {"ok": True, "action": "mouse_up"}
        elif cmd_upper == "CLEAR_MODIFIERS":
            self.clear_modifiers_called += 1
            return {"ok": True, "action": "clear_modifiers"}
        elif cmd_upper == "BATCH":
            actions = kwargs.get("actions", [])
            for a in actions:
                self.dispatched_actions.append(dict(a))
            return {"ok": True, "action": "batch", "count": len(actions)}
        return {"ok": True, "command": command}

    def mouse_up(self, button: int = 0) -> Dict[str, Any]:
        self.mouse_up_called += 1
        return {"ok": True, "action": "mouse_up", "button": button}

    def clear_modifiers(self) -> Dict[str, Any]:
        self.clear_modifiers_called += 1
        return {"ok": True, "action": "clear_modifiers"}

    def clear_all_modifiers(self) -> Dict[str, Any]:
        self.clear_modifiers_called += 1
        return {"ok": True, "action": "clear_modifiers"}


class TestActionChunkAndChunker(unittest.TestCase):
    """Unit tests for ActionChunk dataclass and ActionChunker temporal chunking."""

    def test_01_action_chunk_creation_and_serialization(self):
        """Assert ActionChunk initializes, validates statuses, and roundtrips to/from dict."""
        chunk = ActionChunk(
            chunk_id="chk_unit_001",
            actions=[{"type": "click", "x": 100, "y": 200}],
            checkpoint_assertions=[{"type": "sensory_delta", "target": "screen"}],
            status="PENDING",
            rollback_actions=[{"type": "mouse_up"}],
            metadata={"priority": "high"},
        )
        self.assertEqual(chunk.chunk_id, "chk_unit_001")
        self.assertEqual(chunk.status, CHUNK_STATUS_PENDING)
        self.assertEqual(len(chunk.actions), 1)

        # Dictionary serialization roundtrip
        d = chunk.to_dict()
        self.assertIsInstance(d, dict)
        self.assertEqual(d["chunk_id"], "chk_unit_001")
        self.assertEqual(d["status"], "PENDING")

        reconstructed = ActionChunk.from_dict(d)
        self.assertEqual(reconstructed.chunk_id, chunk.chunk_id)
        self.assertEqual(reconstructed.actions, chunk.actions)
        self.assertEqual(reconstructed.checkpoint_assertions, chunk.checkpoint_assertions)
        self.assertEqual(reconstructed.rollback_actions, chunk.rollback_actions)
        self.assertEqual(reconstructed.metadata, chunk.metadata)

        # Invalid status should raise ValueError
        with self.assertRaises(ValueError):
            ActionChunk(chunk_id="chk_bad", status="INVALID_STATUS")

    def test_02_action_chunker_k5_chunking(self):
        """Assert ActionChunker splits 17 actions into chunks of size 5 (5, 5, 5, 2)."""
        chunker = ActionChunker(default_chunk_size=5)
        raw_actions = [{"type": "click", "step_id": i, "x": i * 10, "y": i * 10} for i in range(17)]

        chunks = chunker.chunk_actions(raw_actions, chunk_size=5)
        self.assertEqual(len(chunks), 4)
        self.assertEqual(len(chunks[0].actions), 5)
        self.assertEqual(len(chunks[1].actions), 5)
        self.assertEqual(len(chunks[2].actions), 5)
        self.assertEqual(len(chunks[3].actions), 2)

        # Verify chunk IDs and status
        for idx, chk in enumerate(chunks):
            self.assertTrue(chk.chunk_id.startswith(f"chk_{idx}_"))
            self.assertEqual(chk.status, CHUNK_STATUS_PENDING)
            # Verify default sensory assertions attached
            self.assertGreaterEqual(len(chk.checkpoint_assertions), 1)
            self.assertEqual(chk.checkpoint_assertions[0]["type"], "checkpoint_sensory_verification")
            # Verify default rollback actions attached
            rollback_types = [ra.get("type") for ra in chk.rollback_actions]
            self.assertIn("mouse_up", rollback_types)
            self.assertIn("clear_modifiers", rollback_types)
            self.assertIn("hotkey", rollback_types)

    def test_03_action_chunker_bounds_validation(self):
        """Assert ActionChunker validates chunk_size in [2, 10]."""
        chunker = ActionChunker()
        actions = [{"type": "click"} for _ in range(10)]

        # Valid sizes
        for k in [2, 5, 10]:
            chunks = chunker.chunk_actions(actions, chunk_size=k)
            self.assertTrue(len(chunks) > 0)

        # Out of bounds
        with self.assertRaises(ValueError):
            chunker.chunk_actions(actions, chunk_size=1)
        with self.assertRaises(ValueError):
            chunker.chunk_actions(actions, chunk_size=11)
        with self.assertRaises(ValueError):
            ActionChunker(default_chunk_size=1)
        with self.assertRaises(ValueError):
            ActionChunker(default_chunk_size=15)

        # Empty actions returns empty list
        self.assertEqual(chunker.chunk_actions([], chunk_size=5), [])

    def test_04_action_chunker_embedded_assertions(self):
        """Assert embedded assertion steps are parsed into checkpoint_assertions."""
        chunker = ActionChunker()
        actions = [
            {"type": "click", "x": 100, "y": 100},
            {"type": "assert", "assertion_type": "element_exists", "selector": "#submit_btn"},
            {"type": "click", "x": 200, "y": 200},
        ]
        chunks = chunker.chunk_actions(actions, chunk_size=5)
        self.assertEqual(len(chunks), 1)
        self.assertTrue(any(ca.get("type") == "element_exists" for ca in chunks[0].checkpoint_assertions))


class TestPlaybookSpecChunking(unittest.TestCase):
    """Unit tests for chunking PlaybookSpec instances compiled from PlaybookEngine."""

    def test_05_chunk_playbook_spec(self):
        """Assert PlaybookSpec compiles and chunks into ActionChunk objects with metadata."""
        engine = PlaybookEngine()
        spec = PlaybookSpec(
            app_id="google_slides",
            task_id="create_blank_presentation",
            version="1.0.0",
            title="Create Google Slides Presentation",
            actions=[
                PlaybookAction(step_id=1, action_type="click", coordinates=(200, 150), description="Click blank template"),
                PlaybookAction(step_id=2, action_type="wait", wait_ms=100, description="Wait for canvas"),
                PlaybookAction(step_id=3, action_type="type_text", key_shortcut="Q3 Financial Overview", description="Title text"),
                PlaybookAction(step_id=4, action_type="key_press", key_shortcut="enter", description="Confirm title"),
                PlaybookAction(step_id=5, action_type="assert", assertion_type="title_contains", assertion_target="Q3 Financial", description="Verify title"),
                PlaybookAction(step_id=6, action_type="hotkey", key_shortcut="cmd+m", description="New slide"),
                PlaybookAction(step_id=7, action_type="click", coordinates=(500, 300), description="Select slide body"),
            ]
        )

        chunker = ActionChunker()
        chunks = chunker.chunk_playbook(spec, chunk_size=5)

        self.assertEqual(len(chunks), 2)
        self.assertEqual(len(chunks[0].actions), 5)
        self.assertEqual(len(chunks[1].actions), 2)

        for chk in chunks:
            self.assertEqual(chk.metadata.get("app_id"), "google_slides")
            self.assertEqual(chk.metadata.get("task_id"), "create_blank_presentation")
            self.assertEqual(chk.metadata.get("version"), "1.0.0")

        # Chunk 0 contains step 5 assertion
        self.assertTrue(any("title_contains" in str(ca.get("type", "")) for ca in chunks[0].checkpoint_assertions))

    def test_06_chunk_playbook_from_dict(self):
        """Assert chunk_playbook handles dictionary representations cleanly."""
        chunker = ActionChunker()
        spec_dict = {
            "app_id": "figma",
            "task_id": "setup_frame",
            "version": "2.0.0",
            "actions": [
                {"step_id": i, "action_type": "click", "coordinates": [i * 50, i * 50]}
                for i in range(8)
            ]
        }
        chunks = chunker.chunk_playbook(spec_dict, chunk_size=4)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].metadata.get("app_id"), "figma")


class TestHighThroughputBatchStreaming(unittest.TestCase):
    """Unit tests for 400 Hz batch motor streaming executor."""

    def test_07_batch_streaming_throughput(self):
        """Assert stream_batch streams 100 actions at >=400 Hz throughput."""
        client = MockMotorClient()
        pipeline = SpeculativeMotorPipeline(motor_client=client, target_dispatch_hz=400.0, mock=True)

        actions = [{"type": "move", "x": i, "y": i} for i in range(100)]
        res = pipeline.stream_batch(actions, target_hz=400.0)

        self.assertTrue(res["ok"])
        self.assertEqual(res["actions_count"], 100)
        self.assertEqual(len(client.dispatched_actions), 100)
        self.assertGreaterEqual(res["throughput_hz"], 400.0)

        pipeline.close()

    def test_08_batch_streaming_empty(self):
        """Assert stream_batch handles empty actions gracefully."""
        pipeline = SpeculativeMotorPipeline(mock=True)
        res = pipeline.stream_batch([])
        self.assertTrue(res["ok"])
        self.assertEqual(res["actions_count"], 0)
        pipeline.close()


class TestSpeculativeExecutionSuccess(unittest.TestCase):
    """Unit tests for speculative forward execution when assertions succeed (100% verified)."""

    def test_09_speculative_forward_execution_success(self):
        """Assert chunks execute speculatively and are all marked VERIFIED upon assertion success."""
        client = MockMotorClient()
        execution_timeline = []

        def tracking_verifier(chunk: ActionChunk):
            execution_timeline.append((f"verify_start_{chunk.chunk_id}", time.perf_counter()))
            time.sleep(0.01)  # Simulate 10ms visual verification
            execution_timeline.append((f"verify_end_{chunk.chunk_id}", time.perf_counter()))
            return True, "Sensory verification verified"

        pipeline = SpeculativeMotorPipeline(
            motor_client=client,
            target_dispatch_hz=400.0,
            verifier=tracking_verifier,
            mock=True,
        )

        chunker = ActionChunker(default_chunk_size=5)
        actions = [{"type": "click", "step_id": i, "x": i * 10, "y": i * 10} for i in range(15)]
        chunks = chunker.chunk_actions(actions, chunk_size=5)
        self.assertEqual(len(chunks), 3)

        result = pipeline.execute_chunks(chunks)

        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "COMPLETED")
        self.assertTrue(result["verified"])

        # Assert all 3 chunks transitioned to VERIFIED
        for chk in chunks:
            self.assertEqual(chk.status, CHUNK_STATUS_VERIFIED)

        # Assert telemetry metrics
        metrics = pipeline.get_metrics()
        self.assertEqual(metrics["total_chunks"], 3)
        self.assertEqual(metrics["executed_chunks"], 3)
        self.assertEqual(metrics["verified_chunks"], 3)
        self.assertEqual(metrics["rolled_back_chunks"], 0)
        self.assertEqual(metrics["total_actions"], 15)
        self.assertEqual(metrics["executed_actions"], 15)
        self.assertGreaterEqual(metrics["speedup_vs_turn_based_pct"], 50.0)

        # Verify all actions were dispatched to motor client
        self.assertEqual(len(client.dispatched_actions), 15)

        pipeline.close()


class TestSpeculativeRollbackGuardrail(unittest.TestCase):
    """Unit tests for SpeculativeRollbackGuardrail immediate abort (<5ms) and rollback dispatch."""

    def test_10_guardrail_direct_rollback_latency_and_actions(self):
        """Assert trigger_rollback halts queue, executes compensating actions, and emits receipt in <5ms."""
        guardrail = SpeculativeRollbackGuardrail()
        client = MockMotorClient()
        fake_queue = queue.Queue()
        for i in range(10):
            fake_queue.put({"action": f"pending_{i}"})

        chunk = ActionChunk(
            chunk_id="chk_fail_test",
            actions=[{"type": "drag", "start_x": 100, "start_y": 100, "end_x": 300, "end_y": 300}],
            status=CHUNK_STATUS_EXECUTING,
            rollback_actions=[
                {"type": "mouse_up", "button": 0},
                {"type": "clear_modifiers"},
                {"type": "hotkey", "combination": "cmd+z"},
            ]
        )

        receipt = guardrail.trigger_rollback(
            chunk=chunk,
            reason="Color delta exceeded threshold (12.4% > 2.0%)",
            motor_client=client,
            pending_queue=fake_queue,
        )

        # Assert sub-5ms latency invariant
        self.assertTrue(receipt["ok"])
        self.assertEqual(receipt["status"], CHUNK_STATUS_ROLLED_BACK)
        self.assertLess(receipt["elapsed_ms"], 5.0)
        self.assertTrue(receipt["latency_under_5ms"])

        # Assert queue drained
        self.assertEqual(receipt["drained_count"], 10)
        self.assertTrue(fake_queue.empty())

        # Assert mouse released and modifiers cleared
        self.assertTrue(receipt["mouse_released"])
        self.assertTrue(receipt["modifiers_cleared"])
        self.assertGreaterEqual(client.mouse_up_called, 1)
        self.assertGreaterEqual(client.clear_modifiers_called, 1)

        # Assert chunk updated
        self.assertEqual(chunk.status, CHUNK_STATUS_ROLLED_BACK)
        self.assertIn("Color delta exceeded", chunk.metadata.get("rollback_reason", ""))

        # Assert guardrail history
        self.assertEqual(len(guardrail.history), 1)

    def test_11_speculative_execution_failure_and_rollback_cascade(self):
        """Assert pipeline catches verification failure in Chunk N, halts Chunk N+1, flushes N+2, and rolls back."""
        client = MockMotorClient()

        # Verifier that passes Chunk 0 but fails Chunk 1
        def mock_verifier(chunk: ActionChunk):
            time.sleep(0.01)
            if chunk.metadata.get("chunk_index") == 1:
                return False, "Sensory divergence on chunk 1"
            return True, "Passed"

        pipeline = SpeculativeMotorPipeline(
            motor_client=client,
            target_dispatch_hz=400.0,
            verifier=mock_verifier,
            mock=True,
        )

        chunker = ActionChunker(default_chunk_size=5)
        actions = [{"type": "click", "step_id": i} for i in range(20)]  # 4 chunks: 0, 1, 2, 3
        chunks = chunker.chunk_actions(actions, chunk_size=5)
        self.assertEqual(len(chunks), 4)

        result = pipeline.execute_chunks(chunks)

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "ROLLED_BACK")
        self.assertEqual(result["failed_chunk_id"], chunks[1].chunk_id)
        self.assertIn("Sensory divergence on chunk 1", result["reason"])

        # Assert chunk states
        self.assertEqual(chunks[0].status, CHUNK_STATUS_VERIFIED)
        self.assertEqual(chunks[1].status, CHUNK_STATUS_ROLLED_BACK)
        self.assertEqual(chunks[2].status, CHUNK_STATUS_ROLLED_BACK)  # Speculatively executed chunk rolled back
        self.assertEqual(chunks[3].status, CHUNK_STATUS_PENDING)      # Flushed, never executed

        # Assert metrics
        metrics = pipeline.get_metrics()
        self.assertEqual(metrics["verified_chunks"], 1)
        self.assertEqual(metrics["rolled_back_chunks"], 2)

        # Assert rollback receipts generated
        self.assertIn("rollback_receipt", result)
        self.assertIn("speculative_rollback_receipt", result)
        self.assertTrue(result["rollback_receipt"]["latency_under_5ms"])

        pipeline.close()


class TestIntegrationDecoupledCoordinatorAndPlaybookEngine(unittest.TestCase):
    """Integration tests with DecoupledCoordinator and PlaybookEngine."""

    def test_12_integration_playbook_engine_execution(self):
        """Assert pipeline executes PlaybookEngine macro end-to-end."""
        client = MockMotorClient()
        pipeline = SpeculativeMotorPipeline(motor_client=client, mock=True)

        spec = PlaybookSpec(
            app_id="canva_whiteboard",
            task_id="draw_connector_arrow",
            actions=[
                PlaybookAction(step_id=1, action_type="click", coordinates=(100, 100)),
                PlaybookAction(step_id=2, action_type="drag", coordinates=(100, 100)),
                PlaybookAction(step_id=3, action_type="type_text", key_shortcut="flow step"),
                PlaybookAction(step_id=4, action_type="hotkey", key_shortcut="cmd+a"),
            ]
        )

        res = pipeline.execute_playbook(spec, chunk_size=2)
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "COMPLETED")
        self.assertEqual(len(res["chunks"]), 2)
        self.assertEqual(len(client.dispatched_actions), 4)

        pipeline.close()

    def test_13_integration_decoupled_coordinator_abort_synchronization(self):
        """Assert DecoupledCoordinator abort event is recognized by SpeculativeMotorPipeline."""
        client = MockMotorClient()
        coordinator = DecoupledCoordinator(motor_client=client, mock_actuation=True)

        # Pre-trigger abort on coordinator
        coordinator.abort("Operator emergency stop")

        pipeline = SpeculativeMotorPipeline(
            motor_client=client,
            coordinator=coordinator,
            mock=True
        )

        chunker = ActionChunker()
        chunks = chunker.chunk_actions([{"type": "click", "x": 10, "y": 10}], chunk_size=5)
        res = pipeline.execute_chunks(chunks)

        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "ABORTED")
        self.assertIn("Operator emergency stop", res["reason"])

        coordinator.stop()
        pipeline.close()



    def test_15_action_chunker_custom_assertions_and_rollbacks(self):
        """Assert ActionChunker accepts and attaches custom assertions and rollbacks."""
        chunker = ActionChunker()
        actions = [{"type": "move", "x": 10, "y": 20}, {"type": "click"}]
        custom_assert = [{"type": "custom_check", "threshold": 0.05}]
        custom_rb = [{"type": "escape_key"}]

        chunks = chunker.chunk_actions(
            actions,
            chunk_size=2,
            checkpoint_assertions=custom_assert,
            rollback_actions=custom_rb
        )
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].checkpoint_assertions[0]["type"], "custom_check")
        rb_types = [r["type"] for r in chunks[0].rollback_actions]
        self.assertIn("escape_key", rb_types)
        self.assertIn("mouse_up", rb_types)
        self.assertIn("clear_modifiers", rb_types)

    def test_16_pipeline_execute_actions_shortcut(self):
        """Assert pipeline.execute_actions chunks and executes directly."""
        client = MockMotorClient()
        pipeline = SpeculativeMotorPipeline(motor_client=client, mock=True)
        actions = [{"type": "click", "step_id": i} for i in range(10)]
        res = pipeline.execute_actions(actions, chunk_size=5)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["chunks"]), 2)
        self.assertEqual(len(client.dispatched_actions), 10)
        pipeline.close()

    def test_17_pipeline_verifier_exception_handling(self):
        """Assert verifier exceptions trigger guardrail rollback cleanly."""
        client = MockMotorClient()
        def buggy_verifier(chunk):
            raise RuntimeError("Sensory camera disconnected!")

        pipeline = SpeculativeMotorPipeline(
            motor_client=client,
            verifier=buggy_verifier,
            mock=True
        )
        chunks = ActionChunker().chunk_actions([{"type": "click"}], chunk_size=2)
        res = pipeline.execute_chunks(chunks)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "ROLLED_BACK")
        self.assertIn("Sensory camera disconnected!", res["reason"])
        pipeline.close()

    def test_18_pipeline_context_manager_and_metrics_reset(self):
        """Assert pipeline works as context manager and reset_metrics clears counters."""
        client = MockMotorClient()
        with SpeculativeMotorPipeline(motor_client=client, mock=True) as pipe:
            res = pipe.stream_batch([{"type": "click"}, {"type": "move"}])
            self.assertTrue(res["ok"])
            m1 = pipe.get_metrics()
            self.assertGreater(m1["executed_actions"], 0)
            pipe.reset_metrics()
            m2 = pipe.get_metrics()
            self.assertEqual(m2["executed_actions"], 0)
            self.assertEqual(m2["total_chunks"], 0)

    def test_19_guardrail_fast_actuator_integration(self):
        """Assert guardrail interacts seamlessly with FastActuator in mock mode."""
        from fast_actuator import FastActuator
        actuator = FastActuator(mock=True)
        guardrail = SpeculativeRollbackGuardrail()
        chunk = ActionChunk(chunk_id="chk_act", status=CHUNK_STATUS_EXECUTING)
        receipt = guardrail.trigger_rollback(chunk, reason="Manual trigger", motor_client=actuator)
        self.assertTrue(receipt["ok"])
        self.assertTrue(receipt["mouse_released"])
        self.assertTrue(receipt["modifiers_cleared"])
        self.assertLess(receipt["elapsed_ms"], 5.0)


class TestLockstepParity(unittest.TestCase):
    """Verify 100% lockstep parity between src/ and plugin/server/ implementations."""

    def test_14_lockstep_parity(self):
        """Assert 0 diff lines between src/actuation/ and plugin/server/."""
        src_file = os.path.join(PROJECT_ROOT, "src", "actuation", "speculative_motor_pipeline.py")
        plugin_file = os.path.join(PROJECT_ROOT, "plugin", "server", "speculative_motor_pipeline.py")

        self.assertTrue(os.path.exists(src_file), f"Missing {src_file}")
        self.assertTrue(os.path.exists(plugin_file), f"Missing {plugin_file}")

        with open(src_file, "r", encoding="utf-8") as f:
            src_content = f.read()
        with open(plugin_file, "r", encoding="utf-8") as f:
            plugin_content = f.read()

        self.assertEqual(src_content, plugin_content, "Parity mismatch between src/ and plugin/server/")

        # Verify diff -u is clean
        proc = subprocess.run(
            ["diff", "-u", src_file, plugin_file],
            capture_output=True,
            text=True
        )
        self.assertEqual(proc.returncode, 0, f"diff -u failed with: {proc.stdout}")
        self.assertEqual(proc.stdout.strip(), "", "Expected 0 diff lines")


if __name__ == "__main__":
    unittest.main(verbosity=2)
