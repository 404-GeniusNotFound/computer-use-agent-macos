#!/usr/bin/env python3
"""
🧪 Test Suite: OpenJarvis Spec Search & Self-Healing Subsystem (spec_search.py)
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Cross-Layer Fullstack / Control Layer

Validates:
  1. FailureTrace:
     - Serialization (to_dict, to_json, from_dict, from_json).
     - JSON roundtrip and schema integrity.
  2. TraceCollector:
     - Disk persistence in ~/.antigravity/traces/<app_id>/<trace_id>.json.
     - Trace retrieval, app-filtered listing, deletion, and purging.
  3. CloudTeacherProposer & Pluggable Providers (Stage 2: Propose):
     - HeuristicTeacherProvider repairing selector drift.
     - HeuristicTeacherProvider keyboard shortcut fallback.
     - HeuristicTeacherProvider wait_ms scaling.
     - HeuristicTeacherProvider retry step insertion.
     - CloudGatewayTeacherProvider graceful fallback to heuristics.
     - CustomCallableProvider execution.
  4. LocalTestGate (Stage 3: Gate):
     - Clean-room candidate verification in EphemeralSandboxPool via EphemeralDispatcher.
     - Non-surrender GrindSession sensory assertions.
     - Detection and rejection of flawed / invalid candidate playbooks.
     - Custom mock runner rejection.
  5. AtomicPlaybookUpdater (Stage 4: Run On-Device):
     - Semver minor auto-incrementing ('1.0.0' -> '1.1.0').
     - Healing metadata provenance (last_healed_from_trace, healed_at, healing_diagnosis).
     - Atomic PlaybookEngine disk persistence.
  6. SpecSearchEngine (Full 4-Stage Loop):
     - End-to-end Diagnose -> Propose -> Gate -> Commit cycle.
     - Gate rejection handling.
     - execute_with_self_healing intercepting failure, healing playbook, and succeeding on retry.
  7. Lockstep 0-diff parity between src/controller/spec_search.py and plugin/server/spec_search.py.

Exit Code: 0 on 100% assertions green.
"""

import os
import sys
import time
import json
import shutil
import tempfile
import unittest
from typing import Dict, Any

# Path resolution
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_CONTROLLER = os.path.join(PROJECT_ROOT, "src", "controller")
SRC_MEMORY = os.path.join(PROJECT_ROOT, "src", "memory")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")

for p in [PROJECT_ROOT, SRC_CONTROLLER, SRC_MEMORY, PLUGIN_SERVER]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from spec_search import (
    FailureTrace,
    TraceCollector,
    BaseTeacherProvider,
    HeuristicTeacherProvider,
    CloudGatewayTeacherProvider,
    CustomCallableProvider,
    CloudTeacherProposer,
    LocalTestGate,
    AtomicPlaybookUpdater,
    SpecSearchEngine
)
from playbook_engine import PlaybookSpec, PlaybookAction, PlaybookEngine
from ephemeral_dispatcher import EphemeralSandboxPool, EphemeralDispatcher, EphemeralTaskEnvelope


class TestFailureTraceAndCollector(unittest.TestCase):
    """Unit tests for FailureTrace data structure and TraceCollector storage."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="antigravity_test_traces_")
        self.collector = TraceCollector(storage_dir=self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_failure_trace_creation_and_defaults(self):
        """Assert FailureTrace creates unique trace_id with trc_ prefix and defaults."""
        trace = FailureTrace(
            task_id="test_task",
            app_id="google_slides",
            error_message="Click failed on slide thumbnail",
            error_type="ElementNotFound"
        )
        self.assertTrue(trace.trace_id.startswith("trc_"))
        self.assertEqual(trace.task_id, "test_task")
        self.assertEqual(trace.app_id, "google_slides")
        self.assertEqual(trace.error_type, "ElementNotFound")
        self.assertIsInstance(trace.timestamp, float)
        self.assertEqual(trace.attempted_actions, [])
        self.assertEqual(trace.sensory_failures, [])
        self.assertEqual(trace.metadata, {})

    def test_02_failure_trace_to_dict_and_to_json(self):
        """Assert FailureTrace serialization roundtrip to/from dict and json."""
        original = FailureTrace(
            trace_id="trc_custom_001",
            task_id="canva_draw",
            app_id="canva_whiteboard",
            playbook_spec={"task_id": "canva_draw", "actions": [{"step_id": 1, "action_type": "click"}]},
            error_message="Element unclickable at coordinates (100, 200)",
            error_type="ClickInterception",
            failed_step_index=0,
            attempted_actions=[{"step": 1, "status": "failed"}],
            dom_snapshot={"tag": "div", "id": "canvas"},
            frame_summaries=["frame_1.png"],
            sensory_failures=["canvas_delta"],
            timestamp=1700000000.0,
            metadata={"browser": "chrome", "attempt": 1}
        )

        d = original.to_dict()
        self.assertEqual(d["trace_id"], "trc_custom_001")
        self.assertEqual(d["failed_step_index"], 0)
        self.assertEqual(d["sensory_failures"], ["canvas_delta"])

        j = original.to_json()
        reconstituted = FailureTrace.from_json(j)
        self.assertEqual(reconstituted.trace_id, original.trace_id)
        self.assertEqual(reconstituted.task_id, original.task_id)
        self.assertEqual(reconstituted.app_id, original.app_id)
        self.assertEqual(reconstituted.error_message, original.error_message)
        self.assertEqual(reconstituted.error_type, original.error_type)
        self.assertEqual(reconstituted.failed_step_index, original.failed_step_index)
        self.assertEqual(reconstituted.sensory_failures, original.sensory_failures)
        self.assertEqual(reconstituted.metadata, original.metadata)

    def test_03_trace_collector_save_and_get(self):
        """Assert TraceCollector saves FailureTrace to disk and retrieves cleanly."""
        trace = FailureTrace(
            trace_id="trc_disk_01",
            task_id="task_save_test",
            app_id="apple_freeform",
            error_message="Assertion failed"
        )
        saved_path = self.collector.save_trace(trace)
        self.assertTrue(os.path.isfile(saved_path))

        retrieved = self.collector.get_trace("trc_disk_01")
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.trace_id, "trc_disk_01")
        self.assertEqual(retrieved.app_id, "apple_freeform")
        self.assertEqual(retrieved.error_message, "Assertion failed")

    def test_04_trace_collector_list_and_filter(self):
        """Assert TraceCollector lists traces and filters by app_id."""
        t1 = FailureTrace(trace_id="trc_list_01", app_id="google_slides", task_id="t1", timestamp=100.0)
        t2 = FailureTrace(trace_id="trc_list_02", app_id="google_slides", task_id="t2", timestamp=200.0)
        t3 = FailureTrace(trace_id="trc_list_03", app_id="canva_whiteboard", task_id="t3", timestamp=300.0)

        self.collector.save_trace(t1)
        self.collector.save_trace(t2)
        self.collector.save_trace(t3)

        all_traces = self.collector.list_traces()
        self.assertEqual(len(all_traces), 3)
        # Verify sorted newest first
        self.assertEqual(all_traces[0].trace_id, "trc_list_03")

        slides_traces = self.collector.list_traces(app_id="google_slides")
        self.assertEqual(len(slides_traces), 2)
        trace_ids = [t.trace_id for t in slides_traces]
        self.assertIn("trc_list_01", trace_ids)
        self.assertIn("trc_list_02", trace_ids)
        self.assertNotIn("trc_list_03", trace_ids)

    def test_05_trace_collector_delete_and_clear(self):
        """Assert TraceCollector deletes individual traces and clears storage."""
        t1 = FailureTrace(trace_id="trc_del_01", app_id="app1", task_id="t1")
        t2 = FailureTrace(trace_id="trc_del_02", app_id="app2", task_id="t2")
        self.collector.save_trace(t1)
        self.collector.save_trace(t2)

        deleted = self.collector.delete_trace("trc_del_01")
        self.assertTrue(deleted)
        self.assertIsNone(self.collector.get_trace("trc_del_01"))
        self.assertIsNotNone(self.collector.get_trace("trc_del_02"))

        # Clear all
        self.collector.clear_traces()
        self.assertEqual(len(self.collector.list_traces()), 0)


class TestTeacherProviders(unittest.TestCase):
    """Unit tests for Stage 2 Teacher Providers (Heuristic, CloudGateway, Custom)."""

    def setUp(self):
        self.heuristic_provider = HeuristicTeacherProvider()

    def test_06_heuristic_repair_selector_drift(self):
        """Assert HeuristicTeacherProvider repairs selector drift on failing step."""
        spec = PlaybookSpec(
            app_id="google_slides",
            task_id="create_slide",
            version="1.0.0",
            actions=[
                PlaybookAction(step_id=1, action_type="click", selector="#old-thumbnail-btn"),
                PlaybookAction(step_id=2, action_type="type_text", description="Type title")
            ]
        )
        trace = FailureTrace(
            task_id="create_slide",
            app_id="google_slides",
            playbook_spec=spec.to_dict(),
            error_message="ElementNotFound: Selector '#old-thumbnail-btn' not found in DOM",
            error_type="ElementNotFound",
            failed_step_index=0,
            metadata={"suggested_selector": "[data-testid='slide-thumb-1']"}
        )

        patched_spec, rationale, confidence = self.heuristic_provider.propose(trace)
        self.assertEqual(patched_spec.actions[0].selector, "[data-testid='slide-thumb-1']")
        self.assertIn("selector drift", rationale.lower())
        self.assertGreater(confidence, 0.8)

    def test_07_heuristic_repair_shortcut_fallback(self):
        """Assert HeuristicTeacherProvider switches intercepted click to keyboard shortcut."""
        spec = PlaybookSpec(
            app_id="canva_whiteboard",
            task_id="select_tool",
            version="1.0.0",
            actions=[
                PlaybookAction(step_id=1, action_type="click", selector=".text-tool-btn", key_shortcut="t")
            ]
        )
        trace = FailureTrace(
            task_id="select_tool",
            app_id="canva_whiteboard",
            playbook_spec=spec.to_dict(),
            error_message="ClickInterception: Element .text-tool-btn is covered by modal overlay",
            error_type="ClickInterception",
            failed_step_index=0
        )

        patched_spec, rationale, confidence = self.heuristic_provider.propose(trace)
        self.assertEqual(patched_spec.actions[0].action_type, "key_press")
        self.assertEqual(patched_spec.actions[0].key_shortcut, "t")
        self.assertIsNone(patched_spec.actions[0].selector)
        self.assertIn("shortcut fallback", rationale.lower())
        self.assertGreaterEqual(confidence, 0.9)

    def test_08_heuristic_repair_wait_ms_scaling(self):
        """Assert HeuristicTeacherProvider scales wait_ms on timing and timeout errors."""
        spec = PlaybookSpec(
            app_id="figma",
            task_id="load_canvas",
            version="1.0.0",
            actions=[
                PlaybookAction(step_id=1, action_type="wait", wait_ms=50),
                PlaybookAction(step_id=2, action_type="click", selector="#canvas")
            ]
        )
        trace = FailureTrace(
            task_id="load_canvas",
            app_id="figma",
            playbook_spec=spec.to_dict(),
            error_message="TimeoutError: Canvas not ready after 50ms wait",
            error_type="TimeoutError",
            failed_step_index=0
        )

        patched_spec, rationale, confidence = self.heuristic_provider.propose(trace)
        # Scaled by 3x (minimum 250ms)
        self.assertGreaterEqual(patched_spec.actions[0].wait_ms, 250)
        self.assertIn("wait_ms", rationale.lower())
        self.assertGreaterEqual(confidence, 0.8)

    def test_09_heuristic_repair_retry_step(self):
        """Assert HeuristicTeacherProvider inserts retry steps for transient failures."""
        spec = PlaybookSpec(
            app_id="apple_freeform",
            task_id="drag_shape",
            version="1.0.0",
            actions=[
                PlaybookAction(step_id=1, action_type="click", selector="#shape")
            ]
        )
        trace = FailureTrace(
            task_id="drag_shape",
            app_id="apple_freeform",
            playbook_spec=spec.to_dict(),
            error_message="Transient network latency caused dropped click",
            error_type="TransientFailure",
            failed_step_index=0
        )

        patched_spec, rationale, confidence = self.heuristic_provider.propose(trace)
        # Actions should have expanded with wait and retry step
        self.assertGreater(len(patched_spec.actions), 1)
        self.assertIn("retry", rationale.lower())

    def test_10_cloud_gateway_provider_fallback(self):
        """Assert CloudGatewayTeacherProvider gracefully falls back to heuristics when offline."""
        cloud_provider = CloudGatewayTeacherProvider(gateway_url=None)
        proposer = CloudTeacherProposer(provider=cloud_provider)

        spec = PlaybookSpec(
            app_id="app",
            task_id="t1",
            actions=[PlaybookAction(step_id=1, action_type="click", selector="#btn")]
        )
        trace = FailureTrace(
            task_id="t1",
            app_id="app",
            playbook_spec=spec.to_dict(),
            error_message="ElementNotFound: #btn",
            error_type="ElementNotFound",
            failed_step_index=0
        )

        patched, rationale, conf = proposer.propose_patch(trace)
        self.assertIsNotNone(patched)
        self.assertIn("selector drift", rationale.lower())

    def test_11_custom_callable_provider(self):
        """Assert CustomCallableProvider correctly routes custom proposition logic."""
        def custom_repair(trace: FailureTrace):
            spec = PlaybookSpec(app_id=trace.app_id, task_id=trace.task_id, version="9.9.9")
            return spec, "Custom expert patch", 0.99

        proposer = CloudTeacherProposer(provider=custom_repair)
        trace = FailureTrace(task_id="custom", app_id="test")
        patched, rationale, conf = proposer.propose_patch(trace)
        self.assertEqual(patched.version, "9.9.9")
        self.assertEqual(rationale, "Custom expert patch")
        self.assertEqual(conf, 0.99)


class TestLocalTestGate(unittest.TestCase):
    """Unit tests for Stage 3 LocalTestGate sandbox verification."""

    def setUp(self):
        self.pool = EphemeralSandboxPool(max_sandboxes=3)
        self.dispatcher = EphemeralDispatcher(pool=self.pool)
        self.gate = LocalTestGate(dispatcher=self.dispatcher)

    def tearDown(self):
        self.pool.teardown_all()

    def test_12_local_test_gate_valid_candidate_passes(self):
        """Assert LocalTestGate passes on valid candidate PlaybookSpec."""
        candidate = PlaybookSpec(
            app_id="google_slides",
            task_id="create_slide",
            version="1.1.0",
            actions=[
                PlaybookAction(step_id=1, action_type="key_press", key_shortcut="t"),
                PlaybookAction(step_id=2, action_type="wait", wait_ms=100)
            ]
        )
        result = self.gate.verify_candidate(candidate)
        self.assertTrue(result["passed"])
        self.assertIsNone(result["error"])
        self.assertGreaterEqual(result["duration_ms"], 0.0)
        self.assertIn("candidate_playbook_valid", result["assertions_satisfied"])

    def test_13_local_test_gate_empty_actions_fails(self):
        """Assert LocalTestGate rejects candidate PlaybookSpec with 0 action steps."""
        candidate = PlaybookSpec(app_id="app", task_id="empty_task", actions=[])
        result = self.gate.verify_candidate(candidate)
        self.assertFalse(result["passed"])
        self.assertIn("0 action steps", result["error"])

    def test_14_local_test_gate_invalid_step_fails(self):
        """Assert LocalTestGate rejects candidate PlaybookSpec with negative wait_ms."""
        candidate = PlaybookSpec(
            app_id="app",
            task_id="invalid_wait",
            actions=[PlaybookAction(step_id=1, action_type="wait", wait_ms=-500)]
        )
        result = self.gate.verify_candidate(candidate)
        self.assertFalse(result["passed"])
        self.assertIn("negative wait_ms", result["error"])

    def test_15_local_test_gate_mock_runner_blocking(self):
        """Assert LocalTestGate blocks candidate when mock runner raises or signals rejection."""
        def rejecting_runner(candidate_spec, **kwargs):
            return {"status": "FAILED", "passed": False, "error": "Sensory divergence detected"}

        candidate = PlaybookSpec(
            app_id="app",
            task_id="t1",
            actions=[PlaybookAction(step_id=1, action_type="wait", wait_ms=50)]
        )
        result = self.gate.verify_candidate(candidate, mock_runner=rejecting_runner)
        self.assertFalse(result["passed"])
        self.assertIn("Sensory divergence detected", result["error"])


class TestAtomicPlaybookUpdater(unittest.TestCase):
    """Unit tests for Stage 4 AtomicPlaybookUpdater."""

    def setUp(self):
        self.temp_storage = tempfile.mkdtemp(prefix="antigravity_playbooks_")
        self.engine = PlaybookEngine(storage_dir=self.temp_storage)
        self.updater = AtomicPlaybookUpdater()

    def tearDown(self):
        shutil.rmtree(self.temp_storage, ignore_errors=True)

    def test_16_semver_increment(self):
        """Assert increment_semver auto-increments minor semver version."""
        self.assertEqual(AtomicPlaybookUpdater.increment_semver("1.0.0"), "1.1.0")
        self.assertEqual(AtomicPlaybookUpdater.increment_semver("1.1.0"), "1.2.0")
        self.assertEqual(AtomicPlaybookUpdater.increment_semver("2.4.9"), "2.5.0")
        self.assertEqual(AtomicPlaybookUpdater.increment_semver("invalid"), "1.1.0")
        self.assertEqual(AtomicPlaybookUpdater.increment_semver(""), "1.1.0")

    def test_17_commit_healed_playbook_metadata_and_persistence(self):
        """Assert commit_healed_playbook increments version, updates metadata, and persists to disk."""
        candidate = PlaybookSpec(
            app_id="google_slides",
            task_id="presentation_create",
            version="1.0.0",
            title="Create Presentation",
            actions=[PlaybookAction(step_id=1, action_type="key_press", key_shortcut="Enter")]
        )

        committed = self.updater.commit_healed_playbook(
            engine=self.engine,
            candidate_spec=candidate,
            trace_id="trc_heal_999",
            diagnosis="Repaired selector drift"
        )

        self.assertEqual(committed.version, "1.1.0")
        self.assertEqual(committed.metadata["last_healed_from_trace"], "trc_heal_999")
        self.assertEqual(committed.metadata["healing_diagnosis"], "Repaired selector drift")
        self.assertIn("healed_at", committed.metadata)

        # Verify disk persistence via PlaybookEngine
        reloaded = self.engine.get_playbook("google_slides", "presentation_create")
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded.version, "1.1.0")
        self.assertEqual(reloaded.metadata["last_healed_from_trace"], "trc_heal_999")


class TestSpecSearchEngine(unittest.TestCase):
    """Integration tests for the unified SpecSearchEngine 4-stage learning loop."""

    def setUp(self):
        self.trace_dir = tempfile.mkdtemp(prefix="test_ss_traces_")
        self.playbook_dir = tempfile.mkdtemp(prefix="test_ss_playbooks_")

        self.collector = TraceCollector(storage_dir=self.trace_dir)
        self.engine = PlaybookEngine(storage_dir=self.playbook_dir)
        self.proposer = CloudTeacherProposer()
        self.pool = EphemeralSandboxPool(max_sandboxes=3)
        self.dispatcher = EphemeralDispatcher(pool=self.pool)
        self.gate = LocalTestGate(dispatcher=self.dispatcher)
        self.updater = AtomicPlaybookUpdater()

        self.search_engine = SpecSearchEngine(
            collector=self.collector,
            proposer=self.proposer,
            gate=self.gate,
            updater=self.updater,
            playbook_engine=self.engine,
            dispatcher=self.dispatcher
        )

    def tearDown(self):
        self.pool.teardown_all()
        shutil.rmtree(self.trace_dir, ignore_errors=True)
        shutil.rmtree(self.playbook_dir, ignore_errors=True)

    def test_18_diagnose_and_heal_end_to_end(self):
        """Assert full 4-stage loop: Diagnose -> Propose -> Gate -> Commit."""
        initial_spec = PlaybookSpec(
            app_id="canva_whiteboard",
            task_id="setup_canvas",
            version="1.0.0",
            actions=[
                PlaybookAction(step_id=1, action_type="click", selector="#stale-btn"),
                PlaybookAction(step_id=2, action_type="wait", wait_ms=100)
            ]
        )
        self.engine.save_playbook(initial_spec)

        trace = FailureTrace(
            task_id="setup_canvas",
            app_id="canva_whiteboard",
            playbook_spec=initial_spec.to_dict(),
            error_message="NoSuchElementException: #stale-btn missing after DOM update",
            error_type="NoSuchElementException",
            failed_step_index=0,
            metadata={"suggested_selector": "[data-testid='canvas-setup-btn']"}
        )

        result = self.search_engine.diagnose_and_heal(trace)

        # Verify Stage 1: Trace persisted
        self.assertIsNotNone(self.collector.get_trace(trace.trace_id))

        # Verify Stage 2, 3, 4 output
        self.assertEqual(result["status"], "HEALED")
        self.assertEqual(result["stage"], "COMMITTED")
        self.assertEqual(result["trace_id"], trace.trace_id)
        self.assertEqual(result["healed_version"], "1.1.0")
        self.assertTrue(result["gate_result"]["passed"])

        # Verify on-device committed playbook
        reloaded = self.engine.get_playbook("canva_whiteboard", "setup_canvas")
        self.assertEqual(reloaded.version, "1.1.0")
        self.assertEqual(reloaded.actions[0].selector, "[data-testid='canvas-setup-btn']")
        self.assertEqual(reloaded.metadata["last_healed_from_trace"], trace.trace_id)

    def test_19_diagnose_and_heal_gate_rejection(self):
        """Assert diagnose_and_heal halts at Stage 3 when candidate patch fails gate."""
        def rejecting_mock(candidate_spec, **kwargs):
            return {"passed": False, "status": "FAILED", "error": "Regression in assertion gate"}

        rejecting_gate = LocalTestGate(dispatcher=self.dispatcher)
        # Monkey-patch verify_candidate to simulate failure
        rejecting_gate.verify_candidate = lambda spec, **kwargs: {
            "passed": False,
            "duration_ms": 10.0,
            "assertions_satisfied": [],
            "error": "Regression in assertion gate"
        }

        search_engine_strict = SpecSearchEngine(
            collector=self.collector,
            proposer=self.proposer,
            gate=rejecting_gate,
            updater=self.updater,
            playbook_engine=self.engine,
            dispatcher=self.dispatcher
        )

        trace = FailureTrace(
            task_id="task_reject",
            app_id="google_slides",
            error_message="Initial failure",
            error_type="ExecutionError"
        )
        result = search_engine_strict.diagnose_and_heal(trace)

        self.assertEqual(result["status"], "GATE_REJECTED")
        self.assertEqual(result["stage"], "GATED")
        self.assertIn("Regression in assertion gate", result["error"])

    def test_20_execute_with_self_healing_success_on_retry(self):
        """Assert execute_with_self_healing catches failure, heals playbook, and succeeds on retry."""
        attempt_count = 0

        spec = PlaybookSpec(
            app_id="google_slides",
            task_id="self_healing_test",
            version="1.0.0",
            actions=[
                PlaybookAction(step_id=1, action_type="click", selector="#flaky-btn", key_shortcut="Enter")
            ]
        )
        self.engine.save_playbook(spec)

        envelope = EphemeralTaskEnvelope.create(
            task_id="self_healing_test",
            domain="IN_MEMORY",
            assigned_specialist="fullstack-architect",
            in_scope=["self-healing execution"],
            acceptance_criteria=["Succeed on retry after healing"],
            goal_budget={"min_exploration_turns": 1, "min_wall_clock_sec": 0.0, "required_assertions": ["done"]}
        )
        envelope["playbook_spec"] = spec.to_dict()

        def flaking_runner(sandbox=None, session=None, envelope=None, **kwargs):
            nonlocal attempt_count
            attempt_count += 1
            cur_spec = (envelope.get("playbook_spec") or {}) if envelope else {}
            # If still on broken selector and version 1.0.0, fail
            if cur_spec.get("version") == "1.0.0" and cur_spec.get("actions", [{}])[0].get("action_type") == "click":
                raise RuntimeError("ElementNotFound: #flaky-btn not clickable")

            # Success on healed version
            if session is not None:
                from grind_tool import SensoryAssertionResult
                session.record_turn(1)
                session.record_assertion(SensoryAssertionResult(name="done", passed=True, metric_value=1.0, threshold=0.5, message="Execution complete"))

            return {
                "schema": "squad.task-result.v1",
                "task_id": envelope["task_id"],
                "status": "COMPLETED",
                "evidence": {
                    "healed_execution": True,
                    "attempt": attempt_count,
                    "architectural_invariants_verified": True
                }
            }

        receipt = self.search_engine.execute_with_self_healing(envelope, flaking_runner)

        self.assertEqual(attempt_count, 2)
        self.assertEqual(receipt["status"], "COMPLETED")
        self.assertIn("self_healing", receipt)
        self.assertEqual(receipt["self_healing"]["status"], "HEALED")
        self.assertEqual(receipt["self_healing"]["healed_version"], "1.1.0")

    def test_21_lockstep_parity_0_diff(self):
        """Assert src/controller/spec_search.py and plugin/server/spec_search.py have 0 diff."""
        src_path = os.path.join(SRC_CONTROLLER, "spec_search.py")
        plugin_path = os.path.join(PLUGIN_SERVER, "spec_search.py")

        self.assertTrue(os.path.isfile(src_path), f"Missing {src_path}")
        self.assertTrue(os.path.isfile(plugin_path), f"Missing {plugin_path}")

        with open(src_path, "r", encoding="utf-8") as f1, open(plugin_path, "r", encoding="utf-8") as f2:
            src_content = f1.read()
            plugin_content = f2.read()

        self.assertEqual(
            src_content,
            plugin_content,
            "src/controller/spec_search.py and plugin/server/spec_search.py must have 100% lockstep parity (0 diff lines)."
        )


if __name__ == "__main__":
    unittest.main()
