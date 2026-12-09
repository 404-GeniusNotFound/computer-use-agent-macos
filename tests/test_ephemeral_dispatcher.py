#!/usr/bin/env python3
"""
🧪 Test Suite: EphemeralDispatcher & EphemeralSandboxPool Subsystem
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Cross-Layer Fullstack / Control Layer

Validates:
  1. SandboxType & SandboxStatus Enums, SandboxInstance dataclass serialization.
  2. EphemeralSandboxPool:
     - In-memory lightweight directory allocation & cleanup.
     - Ephemeral git worktree allocation, detaching, and teardown.
     - Ephemeral browser tab / CDP target allocation and cleanup.
     - Pooling & reuse lifecycle.
     - Max capacity clamping (5 concurrent limit boundary).
     - Full teardown_all() resource purging.
     - Multithreaded concurrent pool safety.
  3. EphemeralTaskEnvelope:
     - Protocol validation (squad.task-envelope.v2).
     - Creation, required field validation, and is_valid non-raising helper.
  4. EphemeralDispatcher Clean-Room Execution:
     - Successful dispatch and raw JSON receipt return.
     - Non-surrender GrindSession sensory assertion gating.
     - Strict raw JSON receipt validation & markdown code fence rejection.
     - Complete worker fault isolation (exceptions never crash or hang coordinator).
     - Immediate sandbox teardown preventing memory degradation.
     - Shell command runner execution.
  5. DecoupledCoordinator Integration:
     - get_sandbox_pool() and dispatch_ephemeral_task() APIs.
     - Telemetry sandbox metrics.
     - Coordinator stop teardown hook.
  6. Lockstep 0-diff parity between src/ and plugin/server/ copies.

Exit Code: 0 on 100% assertions green.
"""

import os
import sys
import json
import time
import shutil
import unittest
import threading
from typing import Dict, Any

# Path resolution
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_CONTROLLER = os.path.join(PROJECT_ROOT, "src", "controller")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")

for p in [PROJECT_ROOT, SRC_CONTROLLER, PLUGIN_SERVER]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from ephemeral_dispatcher import (
    SandboxType,
    SandboxStatus,
    SandboxInstance,
    EphemeralSandboxPool,
    EphemeralTaskEnvelope,
    EphemeralDispatcher
)
from grind_tool import (
    GoalBudget,
    GrindSession,
    SensoryAssertionResult
)
from decoupled_coordinator import DecoupledCoordinator


class TestSandboxEnumsAndInstance(unittest.TestCase):
    """Unit tests for SandboxType, SandboxStatus, and SandboxInstance."""

    def test_01_sandbox_type_values(self):
        """Assert SandboxType enum defines lightweight, worktree, and browser tab types."""
        self.assertEqual(SandboxType.IN_MEMORY_LIGHTWEIGHT.value, "IN_MEMORY_LIGHTWEIGHT")
        self.assertEqual(SandboxType.EPHEMERAL_WORKTREE.value, "EPHEMERAL_WORKTREE")
        self.assertEqual(SandboxType.EPHEMERAL_BROWSER_TAB.value, "EPHEMERAL_BROWSER_TAB")
        self.assertEqual(SandboxType("IN_MEMORY_LIGHTWEIGHT"), SandboxType.IN_MEMORY_LIGHTWEIGHT)

    def test_02_sandbox_status_values(self):
        """Assert SandboxStatus enum covers complete lifecycle states."""
        expected_statuses = {"IDLE", "ALLOCATED", "EXECUTING", "TEARDOWN", "POOLED"}
        actual_statuses = {s.value for s in SandboxStatus}
        self.assertEqual(expected_statuses, actual_statuses)

    def test_03_sandbox_instance_serialization(self):
        """Assert SandboxInstance serializes all metadata and timestamps to dict."""
        instance = SandboxInstance(
            sandbox_id="test_sb_101",
            sandbox_type=SandboxType.IN_MEMORY_LIGHTWEIGHT,
            status=SandboxStatus.ALLOCATED,
            workspace_path="/tmp/test_ws",
            target_id="target_abc",
            metadata={"test_key": "test_val"}
        )
        d = instance.to_dict()
        self.assertEqual(d["sandbox_id"], "test_sb_101")
        self.assertEqual(d["sandbox_type"], "IN_MEMORY_LIGHTWEIGHT")
        self.assertEqual(d["status"], "ALLOCATED")
        self.assertEqual(d["workspace_path"], "/tmp/test_ws")
        self.assertEqual(d["target_id"], "target_abc")
        self.assertEqual(d["metadata"]["test_key"], "test_val")
        self.assertIsInstance(d["created_at"], float)


class TestEphemeralSandboxPool(unittest.TestCase):
    """Unit tests for EphemeralSandboxPool allocation, pooling, limits, and cleanup."""

    def setUp(self):
        self.pool = EphemeralSandboxPool(max_sandboxes=5)

    def tearDown(self):
        self.pool.teardown_all()

    def test_04_in_memory_allocation_and_release(self):
        """Assert IN_MEMORY_LIGHTWEIGHT allocates isolated temp directory and purges on release."""
        sandbox = self.pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT, name_prefix="unit_mem")
        self.assertEqual(sandbox.status, SandboxStatus.ALLOCATED)
        self.assertIsNotNone(sandbox.workspace_path)
        self.assertTrue(os.path.isdir(sandbox.workspace_path))
        self.assertEqual(self.pool.get_active_count(), 1)
        self.assertEqual(self.pool.get_pooled_count(), 0)

        ws_path = sandbox.workspace_path
        self.pool.release_sandbox(sandbox, force_cleanup=True)
        self.assertEqual(self.pool.get_active_count(), 0)
        self.assertFalse(os.path.exists(ws_path), "Workspace directory should be purged after force_cleanup")

    def test_05_pooling_and_reuse(self):
        """Assert released sandbox without force_cleanup is pooled and reused on next acquire."""
        sandbox1 = self.pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT, name_prefix="pool_test")
        sb_id = sandbox1.sandbox_id
        ws_path = sandbox1.workspace_path
        self.assertEqual(self.pool.get_active_count(), 1)

        # Release to pool
        self.pool.release_sandbox(sandbox1, force_cleanup=False)
        self.assertEqual(self.pool.get_active_count(), 0)
        self.assertEqual(self.pool.get_pooled_count(), 1)
        self.assertEqual(sandbox1.status, SandboxStatus.POOLED)

        # Re-acquire
        sandbox2 = self.pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT)
        self.assertEqual(sandbox2.sandbox_id, sb_id)
        self.assertEqual(sandbox2.workspace_path, ws_path)
        self.assertEqual(sandbox2.status, SandboxStatus.ALLOCATED)
        self.assertEqual(self.pool.get_active_count(), 1)
        self.assertEqual(self.pool.get_pooled_count(), 0)

    def test_06_max_capacity_clamping(self):
        """Assert pool capacity clamp raises RuntimeError when active count hits max_sandboxes."""
        pool = EphemeralSandboxPool(max_sandboxes=3)
        allocated = []
        try:
            for i in range(3):
                sb = pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT, name_prefix=f"clamp_{i}")
                allocated.append(sb)

            self.assertEqual(pool.get_active_count(), 3)

            # 4th allocation must fail
            with self.assertRaises(RuntimeError) as ctx:
                pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT, name_prefix="clamp_overflow")
            self.assertIn("capacity exceeded", str(ctx.exception))

            # Release one, then allocation should succeed
            pool.release_sandbox(allocated.pop(), force_cleanup=True)
            self.assertEqual(pool.get_active_count(), 2)

            sb_new = pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT, name_prefix="clamp_recovered")
            allocated.append(sb_new)
            self.assertEqual(pool.get_active_count(), 3)
        finally:
            pool.teardown_all()

    def test_07_ephemeral_worktree_lifecycle(self):
        """Assert EPHEMERAL_WORKTREE creates isolated git worktree / tempdir and removes cleanly."""
        sandbox = self.pool.acquire_sandbox(SandboxType.EPHEMERAL_WORKTREE, name_prefix="unit_wt")
        self.assertEqual(sandbox.sandbox_type, SandboxType.EPHEMERAL_WORKTREE)
        self.assertIsNotNone(sandbox.workspace_path)
        self.assertTrue(os.path.isdir(sandbox.workspace_path))

        ws_path = sandbox.workspace_path
        self.pool.release_sandbox(sandbox, force_cleanup=True)
        self.assertFalse(os.path.exists(ws_path))

    def test_08_ephemeral_browser_tab_lifecycle(self):
        """Assert EPHEMERAL_BROWSER_TAB allocates target_id and clears on release."""
        sandbox = self.pool.acquire_sandbox(SandboxType.EPHEMERAL_BROWSER_TAB, name_prefix="unit_tab")
        self.assertEqual(sandbox.sandbox_type, SandboxType.EPHEMERAL_BROWSER_TAB)
        self.assertIsNotNone(sandbox.target_id)
        self.assertIn("cdp_port", sandbox.metadata)

        self.pool.release_sandbox(sandbox, force_cleanup=True)
        self.assertEqual(self.pool.get_active_count(), 0)

    def test_09_teardown_all(self):
        """Assert teardown_all purges all active and pooled sandboxes."""
        sb1 = self.pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT)
        sb2 = self.pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT)
        self.pool.release_sandbox(sb2, force_cleanup=False)  # Into pooled

        self.assertEqual(self.pool.get_active_count(), 1)
        self.assertEqual(self.pool.get_pooled_count(), 1)

        p1 = sb1.workspace_path
        p2 = sb2.workspace_path

        self.pool.teardown_all()
        self.assertEqual(self.pool.get_active_count(), 0)
        self.assertEqual(self.pool.get_pooled_count(), 0)
        self.assertFalse(os.path.exists(p1))
        self.assertFalse(os.path.exists(p2))

    def test_10_multithreaded_concurrent_access(self):
        """Assert pool is thread-safe under concurrent acquire and release cycles."""
        pool = EphemeralSandboxPool(max_sandboxes=5)
        errors = []

        def worker(idx):
            try:
                for _ in range(5):
                    sb = pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT, name_prefix=f"th_{idx}")
                    time.sleep(0.005)
                    pool.release_sandbox(sb, force_cleanup=True)
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        pool.teardown_all()
        self.assertEqual(len(errors), 0, f"Encountered thread errors: {errors}")


class TestEphemeralTaskEnvelope(unittest.TestCase):
    """Unit tests for EphemeralTaskEnvelope generation and validation."""

    def test_11_create_valid_envelope(self):
        """Assert EphemeralTaskEnvelope.create generates compliant envelope dict."""
        budget = GoalBudget(min_exploration_turns=4, min_wall_clock_sec=60.0)
        env = EphemeralTaskEnvelope.create(
            task_id="TASK-401",
            domain="CROSS_LAYER_FULLSTACK",
            assigned_specialist="principal-fullstack-architect",
            in_scope=["step 1", "step 2"],
            acceptance_criteria=["all pass"],
            playbook_path="/tmp/playbook.md",
            goal_budget=budget,
            metadata={"custom": 123}
        )
        self.assertEqual(env["protocol"], "squad.task-envelope.v2")
        self.assertEqual(env["task_id"], "TASK-401")
        self.assertEqual(env["domain"], "CROSS_LAYER_FULLSTACK")
        self.assertEqual(env["assigned_specialist"], "principal-fullstack-architect")
        self.assertEqual(env["in_scope"], ["step 1", "step 2"])
        self.assertEqual(env["acceptance_criteria"], ["all pass"])
        self.assertEqual(env["playbook_path"], "/tmp/playbook.md")
        self.assertEqual(env["goal_budget"]["min_exploration_turns"], 4)
        self.assertEqual(env["metadata"]["custom"], 123)

    def test_12_validate_success(self):
        """Assert validate returns True on compliant envelope."""
        env = {
            "protocol": "squad.task-envelope.v2",
            "task_id": "T1",
            "domain": "BROWSER",
            "assigned_specialist": "web-specialist",
            "in_scope": ["read DOM"],
            "acceptance_criteria": ["element found"]
        }
        self.assertTrue(EphemeralTaskEnvelope.validate(env))

    def test_13_validate_missing_fields_raises(self):
        """Assert validate raises ValueError when required fields are missing."""
        invalid_envs = [
            {},
            {"protocol": "squad.task-envelope.v2"},
            {"protocol": "squad.task-envelope.v2", "task_id": "T1"},
            {"protocol": "squad.task-envelope.v2", "task_id": "T1", "domain": "D1"},
            {
                "protocol": "squad.task-envelope.v2",
                "task_id": "T1",
                "domain": "D1",
                "assigned_specialist": "spec",
                "in_scope": "not a list",
                "acceptance_criteria": []
            }
        ]
        for env in invalid_envs:
            with self.assertRaises(ValueError):
                EphemeralTaskEnvelope.validate(env)

    def test_14_validate_wrong_protocol_raises(self):
        """Assert validate rejects envelopes with non-matching protocol versions."""
        env = {
            "protocol": "squad.task-envelope.v1",
            "task_id": "T1",
            "domain": "D",
            "assigned_specialist": "S",
            "in_scope": [],
            "acceptance_criteria": []
        }
        with self.assertRaises(ValueError) as ctx:
            EphemeralTaskEnvelope.validate(env)
        self.assertIn("Invalid protocol", str(ctx.exception))

    def test_15_is_valid_helper(self):
        """Assert is_valid non-raising helper returns (bool, reason)."""
        valid_env = EphemeralTaskEnvelope.create(
            task_id="T_VAL",
            domain="SYS",
            assigned_specialist="architect",
            in_scope=["work"],
            acceptance_criteria=["done"]
        )
        ok, err = EphemeralTaskEnvelope.is_valid(valid_env)
        self.assertTrue(ok)
        self.assertIsNone(err)

        bad_env = {"protocol": "unknown"}
        ok, err = EphemeralTaskEnvelope.is_valid(bad_env)
        self.assertFalse(ok)
        self.assertIsNotNone(err)


class TestEphemeralDispatcher(unittest.TestCase):
    """Unit tests for EphemeralDispatcher clean-room execution and fault isolation."""

    def setUp(self):
        self.pool = EphemeralSandboxPool(max_sandboxes=5)
        self.dispatcher = EphemeralDispatcher(pool=self.pool)

    def tearDown(self):
        self.pool.teardown_all()

    def test_16_clean_room_execution_success(self):
        """Assert dispatcher executes callable in sandbox and returns validated receipt."""
        envelope = EphemeralTaskEnvelope.create(
            task_id="DISP-001",
            domain="TEST",
            assigned_specialist="tester",
            in_scope=["execute"],
            acceptance_criteria=["receipt returned"],
            goal_budget={"min_exploration_turns": 1, "min_wall_clock_sec": 0.0, "required_assertions": []}
        )

        def runner(sandbox, session):
            self.assertIsNotNone(sandbox.workspace_path)
            self.assertTrue(os.path.exists(sandbox.workspace_path))
            return {
                "schema": "squad.task-result.v1",
                "task_id": "DISP-001",
                "status": "COMPLETED",
                "evidence": {
                    "system_design_artifact": "/tmp/design.md",
                    "architectural_invariants_verified": True
                }
            }

        result = self.dispatcher.dispatch(envelope, runner)
        self.assertEqual(result["schema"], "squad.task-result.v1")
        self.assertEqual(result["task_id"], "DISP-001")
        self.assertEqual(result["status"], "COMPLETED")
        self.assertTrue(result["evidence"]["architectural_invariants_verified"])

        # Invariant: Sandbox immediately torn down
        self.assertEqual(self.pool.get_active_count(), 0)

    def test_17_grind_session_sensory_assertions(self):
        """Assert dispatcher enforces GrindSession non-surrender sensory gates."""
        envelope = EphemeralTaskEnvelope.create(
            task_id="DISP-SENSORY",
            domain="TEST",
            assigned_specialist="tester",
            in_scope=["render canvas"],
            acceptance_criteria=["canvas_delta satisfied"],
            goal_budget={
                "min_exploration_turns": 3,
                "min_wall_clock_sec": 60.0,
                "required_assertions": ["canvas_delta"]
            }
        )

        # 1. Premature exit without satisfying assertions -> blocked
        def premature_runner(sandbox, session):
            session.record_turn()
            return {
                "schema": "squad.task-result.v1",
                "task_id": "DISP-SENSORY",
                "status": "COMPLETED",
                "evidence": {"architectural_invariants_verified": True}
            }

        res_premature = self.dispatcher.dispatch(envelope, premature_runner)
        self.assertEqual(res_premature["status"], "FAILED")
        self.assertIn("Non-surrender sensory gate violation", res_premature["error"])
        self.assertEqual(self.pool.get_active_count(), 0)

        # 2. Satisfied sensory gate -> succeeds
        def successful_runner(sandbox, session):
            session.record_turn()
            session.record_assertion(SensoryAssertionResult(
                name="canvas_delta",
                passed=True,
                metric_value=5.5,
                threshold=2.0,
                message="Render verified"
            ))
            return {
                "schema": "squad.task-result.v1",
                "task_id": "DISP-SENSORY",
                "status": "COMPLETED",
                "evidence": {"architectural_invariants_verified": True}
            }

        res_success = self.dispatcher.dispatch(envelope, successful_runner)
        self.assertEqual(res_success["status"], "COMPLETED")
        self.assertEqual(self.pool.get_active_count(), 0)

    def test_18_raw_json_validation_and_markdown_fence_rejection(self):
        """Assert raw squad.task-result.v1 JSON is validated and markdown fences strictly rejected."""
        # 1. Valid raw JSON string passes
        valid_json = json.dumps({
            "schema": "squad.task-result.v1",
            "task_id": "T_FENCE",
            "status": "COMPLETED",
            "evidence": {"valid": True}
        })
        receipt = self.dispatcher.validate_raw_result(valid_json, expected_task_id="T_FENCE")
        self.assertEqual(receipt["status"], "COMPLETED")

        # 2. Markdown json code block rejection
        fenced_json = f"```json\n{valid_json}\n```"
        with self.assertRaises(ValueError) as ctx:
            self.dispatcher.validate_raw_result(fenced_json, expected_task_id="T_FENCE")
        self.assertIn("markdown code fences", str(ctx.exception))

        # 3. Markdown plain code block rejection
        fenced_plain = f"```\n{valid_json}\n```"
        with self.assertRaises(ValueError) as ctx:
            self.dispatcher.validate_raw_result(fenced_plain, expected_task_id="T_FENCE")
        self.assertIn("markdown code fences", str(ctx.exception))

        # 4. Dispatch with runner returning fenced markdown results in structured FAILED receipt
        env = EphemeralTaskEnvelope.create(
            task_id="T_FENCE_DISP",
            domain="SYS",
            assigned_specialist="architect",
            in_scope=["test"],
            acceptance_criteria=["done"],
            goal_budget={"required_assertions": []}
        )
        fenced_disp_json = f"```json\n{json.dumps({'schema': 'squad.task-result.v1', 'task_id': 'T_FENCE_DISP', 'status': 'COMPLETED', 'evidence': {}})}\n```"
        res = self.dispatcher.dispatch(env, lambda s, sess: fenced_disp_json)
        self.assertEqual(res["status"], "FAILED")
        self.assertIn("markdown code fences", res["error"])
        self.assertEqual(self.pool.get_active_count(), 0)

    def test_19_worker_fault_isolation(self):
        """Assert worker exceptions return structured failure receipts without raising."""
        env = EphemeralTaskEnvelope.create(
            task_id="DISP-FAIL",
            domain="SYS",
            assigned_specialist="architect",
            in_scope=["test"],
            acceptance_criteria=["done"]
        )

        def failing_runner(sandbox, session):
            raise RuntimeError("Critical memory segmentation fault in worker")

        res = self.dispatcher.dispatch(env, failing_runner)
        self.assertEqual(res["schema"], "squad.task-result.v1")
        self.assertEqual(res["task_id"], "DISP-FAIL")
        self.assertEqual(res["status"], "FAILED")
        self.assertIn("Critical memory segmentation fault", res["error"])
        self.assertEqual(res["evidence"]["error_type"], "RuntimeError")
        self.assertIn("traceback", res["evidence"])
        self.assertFalse(res["evidence"]["architectural_invariants_verified"])

        # Invariant: Sandbox was cleaned up even after crash
        self.assertEqual(self.pool.get_active_count(), 0)

    def test_20_shell_command_execution(self):
        """Assert dispatcher executes shell command runner and captures output."""
        env = EphemeralTaskEnvelope.create(
            task_id="CMD-EXEC",
            domain="SYS",
            assigned_specialist="architect",
            in_scope=["run shell"],
            acceptance_criteria=["pass"],
            goal_budget={"required_assertions": []}
        )
        payload = json.dumps({
            "schema": "squad.task-result.v1",
            "task_id": "CMD-EXEC",
            "status": "COMPLETED",
            "evidence": {"shell_ran": True}
        })
        cmd = f"echo '{payload}'"
        res = self.dispatcher.dispatch(env, cmd)
        self.assertEqual(res["status"], "COMPLETED")
        self.assertTrue(res["evidence"]["shell_ran"])
        self.assertEqual(self.pool.get_active_count(), 0)


class TestDecoupledCoordinatorIntegration(unittest.TestCase):
    """Unit tests for DecoupledCoordinator integration with EphemeralDispatcher & Pool."""

    def test_21_coordinator_get_sandbox_pool(self):
        """Assert DecoupledCoordinator initializes and exposes get_sandbox_pool()."""
        coord = DecoupledCoordinator(mock_actuation=True)
        pool = coord.get_sandbox_pool()
        self.assertIsNotNone(pool)
        self.assertIsInstance(pool, EphemeralSandboxPool)
        self.assertEqual(pool.get_active_count(), 0)

    def test_22_coordinator_dispatch_ephemeral_task(self):
        """Assert DecoupledCoordinator.dispatch_ephemeral_task coordinates clean execution."""
        coord = DecoupledCoordinator(mock_actuation=True)
        env = EphemeralTaskEnvelope.create(
            task_id="COORD-DISP-01",
            domain="SYS",
            assigned_specialist="architect",
            in_scope=["integrate"],
            acceptance_criteria=["clean execution"],
            goal_budget={"required_assertions": []}
        )

        def runner(sandbox, session):
            return {
                "schema": "squad.task-result.v1",
                "task_id": "COORD-DISP-01",
                "status": "COMPLETED",
                "evidence": {"integrated": True}
            }

        res = coord.dispatch_ephemeral_task(env, runner)
        self.assertEqual(res["status"], "COMPLETED")
        self.assertEqual(res["task_id"], "COORD-DISP-01")
        self.assertTrue(res["evidence"]["integrated"])

    def test_23_coordinator_telemetry_includes_sandboxes(self):
        """Assert get_telemetry includes sandboxes_active and sandboxes_pooled counts."""
        coord = DecoupledCoordinator(mock_actuation=True)
        tel = coord.get_telemetry()
        self.assertIn("sandboxes_active", tel)
        self.assertIn("sandboxes_pooled", tel)
        self.assertEqual(tel["sandboxes_active"], 0)
        self.assertEqual(tel["sandboxes_pooled"], 0)

    def test_24_coordinator_stop_tears_down_pool(self):
        """Assert stopping DecoupledCoordinator cleanly invokes pool.teardown_all()."""
        coord = DecoupledCoordinator(mock_actuation=True)
        pool = coord.get_sandbox_pool()
        sb = pool.acquire_sandbox(SandboxType.IN_MEMORY_LIGHTWEIGHT)
        ws_path = sb.workspace_path
        self.assertEqual(pool.get_active_count(), 1)

        coord.stop()
        self.assertEqual(pool.get_active_count(), 0)
        self.assertFalse(os.path.exists(ws_path))


class TestLockstepParity(unittest.TestCase):
    """Assert 100% lockstep parity (0 diff) between src/ and plugin/server/ copies."""

    def test_25_ephemeral_dispatcher_parity(self):
        """Assert 0 diff between src/controller/ephemeral_dispatcher.py and plugin/server/ephemeral_dispatcher.py."""
        src_path = os.path.join(PROJECT_ROOT, "src", "controller", "ephemeral_dispatcher.py")
        plugin_path = os.path.join(PROJECT_ROOT, "plugin", "server", "ephemeral_dispatcher.py")
        self.assertTrue(os.path.exists(src_path), f"Missing {src_path}")
        self.assertTrue(os.path.exists(plugin_path), f"Missing {plugin_path}")

        with open(src_path, "r", encoding="utf-8") as f1, open(plugin_path, "r", encoding="utf-8") as f2:
            src_content = f1.read()
            plugin_content = f2.read()

        self.assertEqual(src_content, plugin_content, "Parity mismatch in ephemeral_dispatcher.py")

    def test_26_decoupled_coordinator_parity(self):
        """Assert 0 diff between src/controller/decoupled_coordinator.py and plugin/server/decoupled_coordinator.py."""
        src_path = os.path.join(PROJECT_ROOT, "src", "controller", "decoupled_coordinator.py")
        plugin_path = os.path.join(PROJECT_ROOT, "plugin", "server", "decoupled_coordinator.py")
        self.assertTrue(os.path.exists(src_path), f"Missing {src_path}")
        self.assertTrue(os.path.exists(plugin_path), f"Missing {plugin_path}")

        with open(src_path, "r", encoding="utf-8") as f1, open(plugin_path, "r", encoding="utf-8") as f2:
            src_content = f1.read()
            plugin_content = f2.read()

        self.assertEqual(src_content, plugin_content, "Parity mismatch in decoupled_coordinator.py")


if __name__ == "__main__":
    unittest.main()
