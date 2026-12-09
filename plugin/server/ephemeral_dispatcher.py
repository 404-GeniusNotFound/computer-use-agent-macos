#!/usr/bin/env python3
"""
⚡ EphemeralDispatcher: Dynamic Sandbox Allocation & Sensory-Gated Clean-Room Dispatcher
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Cross-Layer Fullstack / Control Layer

Implements:
  1. SandboxType & SandboxStatus Enums:
     - IN_MEMORY_LIGHTWEIGHT, EPHEMERAL_WORKTREE, EPHEMERAL_BROWSER_TAB
     - IDLE, ALLOCATED, EXECUTING, TEARDOWN, POOLED
  2. SandboxInstance Dataclass:
     - sandbox_id, sandbox_type, status, workspace_path, target_id, created_at, metadata
  3. EphemeralSandboxPool:
     - Thread-safe pool with max_sandboxes capacity (default 5 to respect 16 GB RAM boundary).
     - acquire_sandbox(sandbox_type, name_prefix): dynamically provisions git worktrees,
       temp execution dirs, or CDP targets.
     - release_sandbox(sandbox, force_cleanup): recycles or destroys isolated sandbox resources.
     - teardown_all(): cleanly purges all allocated/pooled instances.
  4. EphemeralTaskEnvelope:
     - Generates and validates squad.task-envelope.v2 typed dicts with task_id, domain,
       assigned_specialist, playbook_path, goal_budget, in_scope, and acceptance_criteria.
  5. EphemeralDispatcher:
     - Coordinates clean-room execution workflow:
       (1) Acquire sandbox from pool.
       (2) Attach GrindSession GoalBudget to enforce non-surrender sensory gates.
       (3) Execute task runner callable or command.
       (4) Parse and validate raw squad.task-result.v1 JSON receipt (rejecting markdown fences).
       (5) Teardown/recycle sandbox immediately to prevent memory leaks.
       (6) Fault isolation: catches worker exceptions and returns structured failure receipts.
"""

import os
import sys
import time
import json
import uuid
import shutil
import logging
import tempfile
import threading
import traceback
import subprocess
import urllib.request
import urllib.error
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Tuple, Union, Callable, TypedDict

# Set up module logger
logger = logging.getLogger("EphemeralDispatcher")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

# Robust path resolution across repository root, src/, and plugin/ directories
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(CURRENT_DIR) in ("controller", "server", "actuation", "perception", "memory"):
    PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
else:
    PROJECT_ROOT = CURRENT_DIR

SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_ACTUATION = os.path.join(SRC_DIR, "actuation")
SRC_PERCEPTION = os.path.join(SRC_DIR, "perception")
SRC_CONTROLLER = os.path.join(SRC_DIR, "controller")
SRC_MEMORY = os.path.join(SRC_DIR, "memory")
PLUGIN_SERVER = os.path.join(PROJECT_ROOT, "plugin", "server")

for p in [CURRENT_DIR, PROJECT_ROOT, SRC_DIR, SRC_ACTUATION, SRC_PERCEPTION, SRC_CONTROLLER, SRC_MEMORY, PLUGIN_SERVER]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

# GrindTool imports
try:
    from grind_tool import (
        GoalBudget,
        GrindSession,
        SensoryAssertionResult,
        CanvasSensoryGate,
        WebSensoryGate,
        AppSensoryGate
    )
except ImportError:
    try:
        from src.controller.grind_tool import (
            GoalBudget,
            GrindSession,
            SensoryAssertionResult,
            CanvasSensoryGate,
            WebSensoryGate,
            AppSensoryGate
        )
    except ImportError:
        GoalBudget = None
        GrindSession = None
        SensoryAssertionResult = None
        CanvasSensoryGate = None
        WebSensoryGate = None
        AppSensoryGate = None


# =============================================================================
# Helper Utilities
# =============================================================================

def find_git_repo_root(start_path: Optional[str] = None) -> Optional[str]:
    """Finds the top-level git repository directory if running inside a git checkout."""
    curr = start_path or CURRENT_DIR
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=curr,
            capture_output=True,
            text=True,
            timeout=3.0
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return None


# =============================================================================
# 1. Sandbox Enums & Dataclass
# =============================================================================

class SandboxType(str, Enum):
    """Execution sandbox category."""
    IN_MEMORY_LIGHTWEIGHT = "IN_MEMORY_LIGHTWEIGHT"
    EPHEMERAL_WORKTREE = "EPHEMERAL_WORKTREE"
    EPHEMERAL_BROWSER_TAB = "EPHEMERAL_BROWSER_TAB"


class SandboxStatus(str, Enum):
    """Lifecycle state of a sandbox instance."""
    IDLE = "IDLE"
    ALLOCATED = "ALLOCATED"
    EXECUTING = "EXECUTING"
    TEARDOWN = "TEARDOWN"
    POOLED = "POOLED"


@dataclass
class SandboxInstance:
    """Represents an isolated ephemeral execution sandbox container."""
    sandbox_id: str
    sandbox_type: SandboxType
    status: SandboxStatus = SandboxStatus.IDLE
    workspace_path: Optional[str] = None
    target_id: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes instance metadata to dictionary."""
        return {
            "sandbox_id": self.sandbox_id,
            "sandbox_type": self.sandbox_type.value if hasattr(self.sandbox_type, "value") else str(self.sandbox_type),
            "status": self.status.value if hasattr(self.status, "value") else str(self.status),
            "workspace_path": self.workspace_path,
            "target_id": self.target_id,
            "created_at": self.created_at,
            "metadata": self.metadata
        }


# =============================================================================
# 2. EphemeralSandboxPool
# =============================================================================

class EphemeralSandboxPool:
    """
    Thread-safe resource pool for managing ephemeral execution environments.
    Enforces max_sandboxes capacity boundary (default 5 to respect 16 GB RAM limits).
    """

    def __init__(
        self,
        max_sandboxes: int = 5,
        repo_root: Optional[str] = None,
        cdp_port: int = 9222
    ):
        self.max_sandboxes: int = max(1, int(max_sandboxes))
        self.repo_root: str = repo_root or find_git_repo_root() or PROJECT_ROOT
        self.cdp_port: int = int(cdp_port)

        self._active_sandboxes: Dict[str, SandboxInstance] = {}
        self._pooled_sandboxes: List[SandboxInstance] = []
        self._lock = threading.RLock()

    def get_active_count(self) -> int:
        """Returns count of actively allocated sandboxes."""
        with self._lock:
            return len(self._active_sandboxes)

    def get_pooled_count(self) -> int:
        """Returns count of idle, pooled sandboxes waiting for reuse."""
        with self._lock:
            return len(self._pooled_sandboxes)

    def get_sandbox(self, sandbox_id: str) -> Optional[SandboxInstance]:
        """Retrieves a sandbox instance by ID if currently active or pooled."""
        with self._lock:
            if sandbox_id in self._active_sandboxes:
                return self._active_sandboxes[sandbox_id]
            for sb in self._pooled_sandboxes:
                if sb.sandbox_id == sandbox_id:
                    return sb
        return None

    def acquire_sandbox(
        self,
        sandbox_type: Union[SandboxType, str] = SandboxType.IN_MEMORY_LIGHTWEIGHT,
        name_prefix: str = "sandbox"
    ) -> SandboxInstance:
        """
        Acquires an isolated execution sandbox from the pool or allocates a new one.
        Enforces max_sandboxes capacity limit.
        """
        if isinstance(sandbox_type, str):
            try:
                sandbox_type = SandboxType(sandbox_type)
            except ValueError:
                sandbox_type = SandboxType[sandbox_type]

        with self._lock:
            # Enforce max capacity clamp
            if len(self._active_sandboxes) >= self.max_sandboxes:
                raise RuntimeError(
                    f"EphemeralSandboxPool capacity exceeded: {len(self._active_sandboxes)}/{self.max_sandboxes} "
                    f"active sandboxes. Release an active sandbox before allocating new instances."
                )

            # Check if an existing pooled sandbox matches the requested type
            for i, pooled in enumerate(self._pooled_sandboxes):
                if pooled.sandbox_type == sandbox_type:
                    sandbox = self._pooled_sandboxes.pop(i)
                    sandbox.status = SandboxStatus.ALLOCATED
                    self._active_sandboxes[sandbox.sandbox_id] = sandbox
                    logger.debug(f"Reused pooled sandbox: {sandbox.sandbox_id} ({sandbox_type.value})")
                    return sandbox

            # Allocate new instance
            sandbox_id = f"{name_prefix}_{uuid.uuid4().hex[:8]}"
            workspace_path = None
            target_id = None
            meta: Dict[str, Any] = {}

            if sandbox_type == SandboxType.IN_MEMORY_LIGHTWEIGHT:
                workspace_path = tempfile.mkdtemp(prefix=f"agy_mem_{sandbox_id}_")
                meta["created_via"] = "tempfile.mkdtemp"

            elif sandbox_type == SandboxType.EPHEMERAL_WORKTREE:
                worktree_dir = os.path.join(tempfile.gettempdir(), f"agy_worktree_{sandbox_id}")
                meta["worktree_path"] = worktree_dir
                meta["repo_root"] = self.repo_root

                # Attempt dynamic git worktree creation
                try:
                    cmd = ["git", "worktree", "add", "--detach", worktree_dir, "HEAD"]
                    res = subprocess.run(
                        cmd,
                        cwd=self.repo_root,
                        capture_output=True,
                        text=True,
                        timeout=10.0
                    )
                    if res.returncode == 0:
                        workspace_path = worktree_dir
                        meta["worktree_detached"] = True
                    else:
                        logger.warning(
                            f"git worktree add failed ({res.stderr.strip()}); fallback to isolated temp directory"
                        )
                        os.makedirs(worktree_dir, exist_ok=True)
                        workspace_path = worktree_dir
                        meta["worktree_fallback"] = True
                except Exception as e:
                    logger.warning(f"git worktree invocation error: {e}; fallback to isolated temp directory")
                    os.makedirs(worktree_dir, exist_ok=True)
                    workspace_path = worktree_dir
                    meta["worktree_fallback"] = True

            elif sandbox_type == SandboxType.EPHEMERAL_BROWSER_TAB:
                meta["cdp_port"] = self.cdp_port
                try:
                    # Attempt CDP target creation via Chrome Companion HTTP API
                    new_tab_url = f"http://127.0.0.1:{self.cdp_port}/json/new?about:blank"
                    req = urllib.request.Request(new_tab_url, method="PUT")
                    with urllib.request.urlopen(req, timeout=1.0) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        target_id = data.get("id")
                        meta["webSocketDebuggerUrl"] = data.get("webSocketDebuggerUrl")
                except urllib.error.HTTPError as http_err:
                    http_err.close()
                    target_id = f"cdp_tab_{sandbox_id}"
                    meta["cdp_mock"] = True
                except Exception:
                    # Fallback for offline or unit test execution
                    target_id = f"cdp_tab_{sandbox_id}"
                    meta["cdp_mock"] = True

            instance = SandboxInstance(
                sandbox_id=sandbox_id,
                sandbox_type=sandbox_type,
                status=SandboxStatus.ALLOCATED,
                workspace_path=workspace_path,
                target_id=target_id,
                metadata=meta
            )
            self._active_sandboxes[sandbox_id] = instance
            logger.debug(f"Allocated new sandbox: {sandbox_id} ({sandbox_type.value})")
            return instance

    def release_sandbox(
        self,
        sandbox: SandboxInstance,
        force_cleanup: bool = False
    ) -> None:
        """
        Releases an active sandbox back to the pool or forcefully purges its resources.
        """
        with self._lock:
            if sandbox.sandbox_id in self._active_sandboxes:
                del self._active_sandboxes[sandbox.sandbox_id]

            if force_cleanup:
                self._destroy_sandbox(sandbox)
            else:
                # Recycle instance into pooled sandboxes
                sandbox.status = SandboxStatus.POOLED
                self._pooled_sandboxes.append(sandbox)
                logger.debug(f"Recycled sandbox to pool: {sandbox.sandbox_id}")

    def teardown_all(self) -> None:
        """Cleanly destroys all active and pooled sandbox instances."""
        with self._lock:
            all_instances = list(self._active_sandboxes.values()) + list(self._pooled_sandboxes)
            self._active_sandboxes.clear()
            self._pooled_sandboxes.clear()

            for sb in all_instances:
                self._destroy_sandbox(sb)
            logger.info(f"EphemeralSandboxPool: Torn down all {len(all_instances)} sandbox instances")

    def _destroy_sandbox(self, sandbox: SandboxInstance) -> None:
        """Internal helper to clean up filesystem and CDP resources."""
        sandbox.status = SandboxStatus.TEARDOWN
        try:
            # 1. Git Worktree teardown
            if sandbox.sandbox_type == SandboxType.EPHEMERAL_WORKTREE:
                if sandbox.metadata.get("worktree_detached") and sandbox.workspace_path:
                    try:
                        subprocess.run(
                            ["git", "worktree", "remove", "--force", sandbox.workspace_path],
                            cwd=self.repo_root,
                            capture_output=True,
                            text=True,
                            timeout=5.0
                        )
                        subprocess.run(
                            ["git", "worktree", "prune"],
                            cwd=self.repo_root,
                            capture_output=True,
                            text=True,
                            timeout=3.0
                        )
                    except Exception as e:
                        logger.debug(f"Worktree remove warning: {e}")

                if sandbox.workspace_path and os.path.exists(sandbox.workspace_path):
                    shutil.rmtree(sandbox.workspace_path, ignore_errors=True)

            # 2. In-memory temporary directory teardown
            elif sandbox.sandbox_type == SandboxType.IN_MEMORY_LIGHTWEIGHT:
                if sandbox.workspace_path and os.path.exists(sandbox.workspace_path):
                    shutil.rmtree(sandbox.workspace_path, ignore_errors=True)

            # 3. Chrome browser tab target teardown
            elif sandbox.sandbox_type == SandboxType.EPHEMERAL_BROWSER_TAB:
                if sandbox.target_id and not sandbox.metadata.get("cdp_mock"):
                    try:
                        close_url = f"http://127.0.0.1:{self.cdp_port}/json/close/{sandbox.target_id}"
                        req = urllib.request.Request(close_url)
                        with urllib.request.urlopen(req, timeout=1.0) as resp:
                            pass
                    except urllib.error.HTTPError as http_err:
                        http_err.close()
                    except Exception:
                        pass

        finally:
            sandbox.status = SandboxStatus.IDLE


# =============================================================================
# 3. EphemeralTaskEnvelope Helper
# =============================================================================

class EphemeralTaskEnvelopeDict(TypedDict, total=False):
    """TypedDict representation of squad.task-envelope.v2."""
    protocol: str
    task_id: str
    domain: str
    assigned_specialist: str
    playbook_path: Optional[str]
    goal_budget: Optional[Dict[str, Any]]
    in_scope: List[str]
    acceptance_criteria: List[str]
    metadata: Optional[Dict[str, Any]]


class EphemeralTaskEnvelope:
    """Helper for generating and validating squad.task-envelope.v2 envelopes."""

    PROTOCOL_VERSION = "squad.task-envelope.v2"
    REQUIRED_KEYS = (
        "protocol",
        "task_id",
        "domain",
        "assigned_specialist",
        "in_scope",
        "acceptance_criteria"
    )

    @classmethod
    def create(
        cls,
        task_id: str,
        domain: str,
        assigned_specialist: str,
        in_scope: List[str],
        acceptance_criteria: List[str],
        playbook_path: Optional[str] = None,
        goal_budget: Optional[Union[Dict[str, Any], Any]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Generates a validated squad.task-envelope.v2 envelope dictionary."""
        budget_dict = None
        if goal_budget is not None:
            if isinstance(goal_budget, dict):
                budget_dict = goal_budget
            elif hasattr(goal_budget, "min_exploration_turns"):
                budget_dict = {
                    "min_exploration_turns": goal_budget.min_exploration_turns,
                    "min_wall_clock_sec": goal_budget.min_wall_clock_sec,
                    "max_token_spend": goal_budget.max_token_spend,
                    "required_assertions": list(goal_budget.required_assertions),
                    "failure_escalation_enabled": getattr(goal_budget, "failure_escalation_enabled", True)
                }

        envelope: Dict[str, Any] = {
            "protocol": cls.PROTOCOL_VERSION,
            "task_id": str(task_id),
            "domain": str(domain),
            "assigned_specialist": str(assigned_specialist),
            "playbook_path": str(playbook_path) if playbook_path else None,
            "goal_budget": budget_dict,
            "in_scope": list(in_scope),
            "acceptance_criteria": list(acceptance_criteria),
            "metadata": metadata or {}
        }
        cls.validate(envelope)
        return envelope

    @classmethod
    def validate(cls, envelope: Any) -> bool:
        """
        Validates envelope conforms to squad.task-envelope.v2.
        Raises ValueError if invalid, otherwise returns True.
        """
        if not isinstance(envelope, dict):
            raise ValueError(f"Task envelope must be a dictionary, got {type(envelope).__name__}")

        if envelope.get("protocol") != cls.PROTOCOL_VERSION:
            raise ValueError(
                f"Invalid protocol: expected '{cls.PROTOCOL_VERSION}', got '{envelope.get('protocol')}'"
            )

        for key in cls.REQUIRED_KEYS:
            if key not in envelope:
                raise ValueError(f"Missing required field in task envelope: '{key}'")

        if not envelope.get("task_id") or not isinstance(envelope["task_id"], str):
            raise ValueError("Field 'task_id' must be a non-empty string")

        if not envelope.get("domain") or not isinstance(envelope["domain"], str):
            raise ValueError("Field 'domain' must be a non-empty string")

        if not envelope.get("assigned_specialist") or not isinstance(envelope["assigned_specialist"], str):
            raise ValueError("Field 'assigned_specialist' must be a non-empty string")

        if not isinstance(envelope.get("in_scope"), list):
            raise ValueError("Field 'in_scope' must be a list of strings")

        if not isinstance(envelope.get("acceptance_criteria"), list):
            raise ValueError("Field 'acceptance_criteria' must be a list of strings")

        if envelope.get("playbook_path") is not None and not isinstance(envelope["playbook_path"], str):
            raise ValueError("Field 'playbook_path' must be a string or None")

        if envelope.get("goal_budget") is not None and not isinstance(envelope["goal_budget"], dict):
            raise ValueError("Field 'goal_budget' must be a dict or None")

        return True

    @classmethod
    def is_valid(cls, envelope: Any) -> Tuple[bool, Optional[str]]:
        """Non-raising validation helper returning (is_valid, error_reason)."""
        try:
            cls.validate(envelope)
            return True, None
        except ValueError as e:
            return False, str(e)


# =============================================================================
# 4. EphemeralDispatcher
# =============================================================================

class EphemeralDispatcher:
    """
    Coordinates clean-room subagent execution:
      1. Acquires isolated sandbox from EphemeralSandboxPool.
      2. Attaches GrindSession GoalBudget enforcing non-surrender sensory gates.
      3. Dispatches task runner callable or command.
      4. Parses and validates raw squad.task-result.v1 JSON receipt (rejecting markdown fences).
      5. Immediately tears down / recycles sandbox to prevent memory degradation.
      6. Provides complete fault isolation: captures worker exceptions and returns
         structured failure receipts without hanging coordinator.
    """

    def __init__(self, pool: Optional[EphemeralSandboxPool] = None):
        self.pool: EphemeralSandboxPool = pool if pool is not None else EphemeralSandboxPool()

    def validate_raw_result(
        self,
        raw_output: Union[str, Dict[str, Any]],
        expected_task_id: str
    ) -> Dict[str, Any]:
        """
        Parses and validates squad.task-result.v1 payload.
        STRICT INVARIANT: Strictly rejects markdown code blocks (e.g. ```json).
        """
        if isinstance(raw_output, str):
            stripped = raw_output.strip()
            # Explicit markdown code block rejection invariant
            if stripped.startswith("```") or "```json" in stripped or stripped.endswith("```"):
                raise ValueError(
                    "Receipt rejected: squad.task-result.v1 must be raw JSON without markdown code fences"
                )
            try:
                receipt = json.loads(stripped)
            except Exception as e:
                raise ValueError(f"Failed to parse raw JSON receipt: {e}")
        elif isinstance(raw_output, dict):
            receipt = raw_output
        else:
            raise ValueError(f"Unexpected runner result type: {type(raw_output).__name__}")

        if not isinstance(receipt, dict):
            raise ValueError("Parsed receipt is not a JSON object")

        if receipt.get("schema") != "squad.task-result.v1":
            raise ValueError(
                f"Invalid receipt schema: expected 'squad.task-result.v1', got '{receipt.get('schema')}'"
            )

        if receipt.get("task_id") != expected_task_id:
            raise ValueError(
                f"Receipt task_id mismatch: expected '{expected_task_id}', got '{receipt.get('task_id')}'"
            )

        if receipt.get("status") not in ("COMPLETED", "FAILED", "BLOCKED"):
            raise ValueError(f"Invalid receipt status: '{receipt.get('status')}'")

        if "evidence" not in receipt or not isinstance(receipt["evidence"], dict):
            raise ValueError("Receipt missing or invalid 'evidence' dictionary")

        return receipt

    def dispatch(
        self,
        envelope: Dict[str, Any],
        runner_fn: Any,
        sandbox_type: Optional[SandboxType] = None,
        timeout: float = 60.0
    ) -> Dict[str, Any]:
        """
        Executes a task in a clean-room sandbox with GrindSession sensory assertions.
        Guarantees sandbox cleanup and fault isolation.
        """
        # Validate task envelope
        EphemeralTaskEnvelope.validate(envelope)
        task_id = envelope["task_id"]

        # Infer sandbox type from domain if not explicitly provided
        if sandbox_type is None:
            domain = str(envelope.get("domain", "")).upper()
            if "BROWSER" in domain:
                sandbox_type = SandboxType.EPHEMERAL_BROWSER_TAB
            elif "WORKTREE" in domain or "REPO" in domain or "GIT" in domain:
                sandbox_type = SandboxType.EPHEMERAL_WORKTREE
            else:
                sandbox_type = SandboxType.IN_MEMORY_LIGHTWEIGHT
        elif isinstance(sandbox_type, str):
            sandbox_type = SandboxType(sandbox_type)

        sandbox: Optional[SandboxInstance] = None
        try:
            # 1. Acquire sandbox from pool
            sandbox = self.pool.acquire_sandbox(
                sandbox_type=sandbox_type,
                name_prefix=f"task_{task_id}"
            )
            sandbox.status = SandboxStatus.EXECUTING

            # 2. Attach GrindSession GoalBudget
            budget_dict = envelope.get("goal_budget")
            budget = None
            if budget_dict and GoalBudget is not None:
                budget = GoalBudget(
                    min_exploration_turns=budget_dict.get("min_exploration_turns", 3),
                    min_wall_clock_sec=float(budget_dict.get("min_wall_clock_sec", 120.0)),
                    max_token_spend=int(budget_dict.get("max_token_spend", 50000)),
                    required_assertions=list(budget_dict.get("required_assertions", ["canvas_delta"])),
                    failure_escalation_enabled=bool(budget_dict.get("failure_escalation_enabled", True))
                )
            elif GoalBudget is not None:
                budget = GoalBudget()

            session = GrindSession(budget=budget) if (GrindSession is not None and budget is not None) else None

            # 3. Execute task runner callable or command
            if callable(runner_fn):
                # Flexible execution signature matching
                try:
                    raw_result = runner_fn(sandbox=sandbox, session=session, envelope=envelope)
                except TypeError:
                    try:
                        raw_result = runner_fn(sandbox, session)
                    except TypeError:
                        try:
                            raw_result = runner_fn(sandbox)
                        except TypeError:
                            raw_result = runner_fn()

            elif isinstance(runner_fn, (str, list)):
                cmd = runner_fn if isinstance(runner_fn, list) else runner_fn
                cwd = sandbox.workspace_path or os.getcwd()
                res = subprocess.run(
                    cmd,
                    shell=isinstance(runner_fn, str),
                    cwd=cwd,
                    capture_output=True,
                    text=True,
                    timeout=timeout
                )
                if res.returncode != 0:
                    raise RuntimeError(f"Command execution failed (code {res.returncode}): {res.stderr.strip()}")
                raw_result = res.stdout.strip()
            else:
                raise TypeError(
                    f"runner_fn must be callable or command string/list, got {type(runner_fn).__name__}"
                )

            # 4. Parse and validate raw squad.task-result.v1 JSON receipt
            receipt = self.validate_raw_result(raw_result, expected_task_id=task_id)

            # Enforce non-surrender sensory gate on completion
            if receipt.get("status") == "COMPLETED" and session is not None:
                can_exit, reason = session.can_terminate()
                if not can_exit:
                    raise RuntimeError(f"Non-surrender sensory gate violation: {reason}")

            return receipt

        except Exception as exc:
            # 6. Fault isolation: return structured failure receipt without hanging coordinator
            logger.error(f"EphemeralDispatcher: Execution exception for task '{task_id}': {exc}")
            return {
                "schema": "squad.task-result.v1",
                "task_id": task_id,
                "status": "FAILED",
                "error": str(exc),
                "evidence": {
                    "error_type": type(exc).__name__,
                    "traceback": traceback.format_exc(),
                    "architectural_invariants_verified": False
                }
            }
        finally:
            # 5. Immediate teardown / release to prevent memory leaks
            if sandbox is not None:
                try:
                    self.pool.release_sandbox(sandbox, force_cleanup=True)
                except Exception as e:
                    logger.warning(f"Error tearing down sandbox '{sandbox.sandbox_id}': {e}")
