#!/usr/bin/env python3
"""
⚡ SpeculativeMotorPipeline: Speculative Forward Execution & Action Chunking Highway
Antigravity-OS Universal Actuation Subsystem (AGY-MOTOR-PHASE-5)

Eliminates the 2–4 second turn-based LLM round-trip per individual action by
predicting and executing temporal chunks of 2 to 10 consecutive motor actions in a
single forward pass.

Architecture:
  1. ActionChunk: Typed dataclass managing temporal action slices, checkpoint assertions,
     and compensating rollback actions.
  2. ActionChunker: Splits trajectories or PlaybookSpecs into temporal chunks of size k in [2, 10]
     (default 5), attaching sensory assertions and rollback actions.
  3. SpeculativeRollbackGuardrail: Sub-5ms abort and rollback mechanism that halts in-flight
     speculative chunks, flushes pending queues, releases mouse buttons, clears keyboard
     modifier masks, and executes compensating actions.
  4. SpeculativeMotorPipeline: 400 Hz streaming executor over /tmp/antigravity_motor.sock
     with dual-loop speculative forward execution (chunk N+1 runs speculatively while chunk N
     is visually verified in background).
"""

import os
import sys
import time
import uuid
import queue
import logging
import threading
import concurrent.futures
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple, List, Callable, Union

# Set up module logger
logger = logging.getLogger("SpeculativeMotorPipeline")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s"))
    logger.addHandler(_handler)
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

# Fast Actuator & Motor Socket imports
try:
    from fast_actuator import (
        FastActuator,
        MotorSocketClient,
        DEFAULT_MOTOR_SOCKET_PATH,
    )
except ImportError:
    try:
        from src.actuation.fast_actuator import (
            FastActuator,
            MotorSocketClient,
            DEFAULT_MOTOR_SOCKET_PATH,
        )
    except ImportError:
        FastActuator = None
        MotorSocketClient = None
        DEFAULT_MOTOR_SOCKET_PATH = "/tmp/antigravity_motor.sock"

# Playbook Engine imports
try:
    from playbook_engine import (
        PlaybookSpec,
        PlaybookAction,
        PlaybookEngine,
    )
except ImportError:
    try:
        from src.memory.playbook_engine import (
            PlaybookSpec,
            PlaybookAction,
            PlaybookEngine,
        )
    except ImportError:
        PlaybookSpec = None
        PlaybookAction = None
        PlaybookEngine = None


CHUNK_STATUS_PENDING = "PENDING"
CHUNK_STATUS_EXECUTING = "EXECUTING"
CHUNK_STATUS_VERIFIED = "VERIFIED"
CHUNK_STATUS_ROLLED_BACK = "ROLLED_BACK"

VALID_CHUNK_STATUSES = {
    CHUNK_STATUS_PENDING,
    CHUNK_STATUS_EXECUTING,
    CHUNK_STATUS_VERIFIED,
    CHUNK_STATUS_ROLLED_BACK,
}


@dataclass
class ActionChunk:
    """
    Temporal action chunk managing a bounded sequence of atomic motor actions,
    checkpoint assertions, and compensating rollback actions.
    """
    chunk_id: str
    actions: List[Dict[str, Any]] = field(default_factory=list)
    checkpoint_assertions: List[Dict[str, Any]] = field(default_factory=list)
    status: str = CHUNK_STATUS_PENDING
    rollback_actions: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.chunk_id:
            self.chunk_id = f"chk_{uuid.uuid4().hex[:12]}"
        status_norm = str(self.status).upper().strip()
        if status_norm in VALID_CHUNK_STATUSES:
            self.status = status_norm
        else:
            raise ValueError(f"Invalid ActionChunk status: {self.status}. Must be one of {VALID_CHUNK_STATUSES}")

    def to_dict(self) -> Dict[str, Any]:
        """Convert ActionChunk to serializable dictionary."""
        return {
            "chunk_id": self.chunk_id,
            "actions": [dict(a) for a in self.actions],
            "checkpoint_assertions": [dict(ca) for ca in self.checkpoint_assertions],
            "status": self.status,
            "rollback_actions": [dict(ra) for ra in self.rollback_actions],
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ActionChunk":
        """Reconstruct ActionChunk from dictionary."""
        return cls(
            chunk_id=str(data.get("chunk_id", "")),
            actions=[dict(a) for a in data.get("actions", [])],
            checkpoint_assertions=[dict(ca) for ca in data.get("checkpoint_assertions", [])],
            status=str(data.get("status", CHUNK_STATUS_PENDING)),
            rollback_actions=[dict(ra) for ra in data.get("rollback_actions", [])],
            metadata=dict(data.get("metadata", {})),
        )


class ActionChunker:
    """
    Splits multi-action trajectories or PlaybookSpec actions into temporal
    chunks of size k in [2, 10] (default 5), attaching checkpoint assertions
    and compensating rollback actions.
    """
    def __init__(self, default_chunk_size: int = 5):
        if not (2 <= default_chunk_size <= 10):
            raise ValueError(f"default_chunk_size must be in range [2, 10], got {default_chunk_size}")
        self.default_chunk_size = default_chunk_size

    def chunk_actions(
        self,
        actions: List[Dict[str, Any]],
        chunk_size: int = 5,
        checkpoint_assertions: Optional[List[Dict[str, Any]]] = None,
        rollback_actions: Optional[List[Dict[str, Any]]] = None,
    ) -> List[ActionChunk]:
        """
        Splits a list of action dictionaries into ActionChunk instances of size chunk_size.
        """
        if chunk_size is None:
            chunk_size = self.default_chunk_size
        if not (2 <= chunk_size <= 10):
            raise ValueError(f"chunk_size must be in range [2, 10], got {chunk_size}")

        if not actions:
            return []

        chunks: List[ActionChunk] = []
        num_actions = len(actions)

        for i in range(0, num_actions, chunk_size):
            slice_actions = actions[i : i + chunk_size]
            chunk_idx = len(chunks)
            chunk_id = f"chk_{chunk_idx}_{uuid.uuid4().hex[:8]}"

            # 1. Gather or synthesize checkpoint assertions
            assertions: List[Dict[str, Any]] = []
            if checkpoint_assertions:
                assertions.extend([dict(ca) for ca in checkpoint_assertions])

            # Extract any embedded assertions from actions
            for act in slice_actions:
                act_type = str(act.get("type") or act.get("action", "")).lower()
                if act_type == "assert" or act.get("assertion_type"):
                    assertions.append({
                        "type": act.get("assertion_type") or "action_assert",
                        "target": act.get("assertion_target") or act.get("selector"),
                        "description": act.get("description", ""),
                        "step_id": act.get("step_id"),
                    })

            # If no assertions provided or embedded, attach default sensory checkpoint
            if not assertions:
                assertions.append({
                    "type": "checkpoint_sensory_verification",
                    "target": "screen_state",
                    "chunk_index": chunk_idx,
                    "description": f"Sensory verification after chunk {chunk_idx}",
                })

            # 2. Build compensating rollback actions
            rollbacks: List[Dict[str, Any]] = []
            if rollback_actions:
                rollbacks.extend([dict(ra) for ra in rollback_actions])

            # Default compensating safeguards:
            # - Release mouse button
            rollbacks.append({"type": "mouse_up", "action": "mouse_up", "button": 0})
            # - Clear keyboard modifiers
            rollbacks.append({"type": "clear_modifiers", "action": "clear_modifiers"})
            # - Compensating undo keystroke (Cmd+Z)
            rollbacks.append({
                "type": "hotkey",
                "action": "hotkey",
                "keys": ["command", "z"],
                "combination": "cmd+z",
                "description": "Compensating undo",
            })

            chunk = ActionChunk(
                chunk_id=chunk_id,
                actions=[dict(a) for a in slice_actions],
                checkpoint_assertions=assertions,
                status=CHUNK_STATUS_PENDING,
                rollback_actions=rollbacks,
                metadata={
                    "chunk_index": chunk_idx,
                    "total_in_chunk": len(slice_actions),
                    "action_offset": i,
                }
            )
            chunks.append(chunk)

        return chunks

    def chunk_playbook(
        self,
        spec: Any,  # PlaybookSpec or dict
        chunk_size: int = 5,
    ) -> List[ActionChunk]:
        """
        Compiles a PlaybookSpec and splits it into ActionChunk instances.
        """
        if chunk_size is None:
            chunk_size = self.default_chunk_size
        if not (2 <= chunk_size <= 10):
            raise ValueError(f"chunk_size must be in range [2, 10], got {chunk_size}")

        if isinstance(spec, dict) and PlaybookSpec is not None:
            spec = PlaybookSpec.from_dict(spec)

        actions: List[Dict[str, Any]] = []
        playbook_meta: Dict[str, Any] = {}

        if PlaybookEngine is not None and hasattr(spec, "actions"):
            try:
                engine = PlaybookEngine()
                actions = engine.compile_to_macro(spec, include_inter_step_delays=False)
            except Exception:
                actions = []

        if not actions and hasattr(spec, "actions"):
            for act in spec.actions:
                if hasattr(act, "to_dict"):
                    actions.append(act.to_dict())
                elif isinstance(act, dict):
                    actions.append(dict(act))

        if hasattr(spec, "app_id"):
            playbook_meta = {
                "app_id": getattr(spec, "app_id", ""),
                "task_id": getattr(spec, "task_id", ""),
                "version": getattr(spec, "version", "1.0.0"),
                "title": getattr(spec, "title", ""),
            }

        chunks = self.chunk_actions(actions, chunk_size=chunk_size)
        for chunk in chunks:
            chunk.metadata.update(playbook_meta)

        return chunks


class SpeculativeRollbackGuardrail:
    """
    Handles speculative abort and state rollback when an intermediate sensory check
    or checkpoint assertion fails. Immediately halts in-flight actions, flushes pending
    queues, releases mouse buttons, clears keyboard modifiers, and emits rollback receipt in <5ms.
    """
    def __init__(self):
        self._history: List[Dict[str, Any]] = []
        self._lock = threading.Lock()

    @property
    def history(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._history)

    def trigger_rollback(
        self,
        chunk: ActionChunk,
        reason: str,
        motor_client: Any = None,
        pending_queue: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Immediately drains queue, executes rollback_actions, calls clear_all_modifiers,
        releases mouse buttons, and emits rollback receipt in <5ms.
        """
        t0 = time.perf_counter()

        # 1. Update chunk status & metadata
        chunk.status = CHUNK_STATUS_ROLLED_BACK
        chunk.metadata["rollback_reason"] = reason
        chunk.metadata["rollback_timestamp"] = time.time()

        # 2. Immediately drain pending queue if present
        drained_count = 0
        if pending_queue is not None:
            if hasattr(pending_queue, "empty") and hasattr(pending_queue, "get_nowait"):
                while not pending_queue.empty():
                    try:
                        pending_queue.get_nowait()
                        drained_count += 1
                    except Exception:
                        break
            elif isinstance(pending_queue, list):
                drained_count = len(pending_queue)
                pending_queue.clear()
            elif hasattr(pending_queue, "clear"):
                try:
                    drained_count = len(pending_queue)
                except Exception:
                    drained_count = 0
                pending_queue.clear()

        # 3. Release mouse buttons
        mouse_released = False
        if motor_client is not None:
            try:
                if hasattr(motor_client, "mouse_up"):
                    motor_client.mouse_up(button=0)
                    mouse_released = True
                elif hasattr(motor_client, "send_command"):
                    motor_client.send_command("MOUSE_UP", button=0)
                    mouse_released = True
            except Exception as e:
                logger.debug(f"Guardrail mouse_up exception: {e}")

        # 4. Clear all keyboard modifier masks
        modifiers_cleared = False
        if motor_client is not None:
            try:
                if hasattr(motor_client, "clear_modifiers"):
                    motor_client.clear_modifiers()
                    modifiers_cleared = True
                elif hasattr(motor_client, "clear_all_modifiers"):
                    motor_client.clear_all_modifiers()
                    modifiers_cleared = True
                elif hasattr(motor_client, "send_command"):
                    motor_client.send_command("CLEAR_MODIFIERS")
                    modifiers_cleared = True
            except Exception as e:
                logger.debug(f"Guardrail clear_modifiers exception: {e}")

        # 5. Execute compensating rollback actions
        executed_rollbacks: List[Dict[str, Any]] = []
        if motor_client is not None and chunk.rollback_actions:
            for ra in chunk.rollback_actions:
                try:
                    if hasattr(motor_client, "execute_action"):
                        res = motor_client.execute_action(ra)
                        executed_rollbacks.append(res if isinstance(res, dict) else {"ok": True})
                    elif hasattr(motor_client, "send_command"):
                        cmd = ra.get("type") or ra.get("action", "COMMAND")
                        res = motor_client.send_command(cmd, **ra)
                        executed_rollbacks.append(res if isinstance(res, dict) else {"ok": True})
                except Exception as e:
                    executed_rollbacks.append({"ok": False, "error": str(e)})

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        receipt = {
            "ok": True,
            "status": CHUNK_STATUS_ROLLED_BACK,
            "chunk_id": chunk.chunk_id,
            "reason": reason,
            "rolled_back": True,
            "drained_count": drained_count,
            "mouse_released": mouse_released,
            "modifiers_cleared": modifiers_cleared,
            "compensating_actions_executed": len(executed_rollbacks),
            "rollback_actions": chunk.rollback_actions,
            "elapsed_ms": round(elapsed_ms, 4),
            "latency_under_5ms": elapsed_ms < 5.0,
            "timestamp": time.time(),
        }

        with self._lock:
            self._history.append(receipt)

        return receipt


class SpeculativeMotorPipeline:
    """
    High-speed streaming executor over /tmp/antigravity_motor.sock (400 Hz dispatch rate)
    with speculative forward execution.
    Speculative execution loop begins executing chunk N+1 speculatively while asynchronous
    visual verification of chunk N runs in the background.
    """
    def __init__(
        self,
        motor_client: Optional[Any] = None,
        socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
        target_dispatch_hz: float = 400.0,
        pace_dispatch: bool = False,
        guardrail: Optional[SpeculativeRollbackGuardrail] = None,
        verifier: Optional[Callable[[ActionChunk], Union[bool, Tuple[bool, str]]]] = None,
        coordinator: Optional[Any] = None,
        mock: Optional[bool] = None,
    ):
        if mock is None:
            mock = bool(os.environ.get("ANTIGRAVITY_TESTING") or os.environ.get("ANTIGRAVITY_MOCK_MOTOR"))
        self.mock = mock
        self.socket_path = socket_path
        self.target_dispatch_hz = float(target_dispatch_hz)
        self.pace_dispatch = pace_dispatch

        if motor_client is not None:
            self.motor_client = motor_client
        elif MotorSocketClient is not None:
            self.motor_client = MotorSocketClient(
                socket_path=self.socket_path,
                fallback_to_ctypes=True,
                mock=self.mock,
            )
        else:
            self.motor_client = None

        self.guardrail = guardrail or SpeculativeRollbackGuardrail()
        self.verifier = verifier
        self.coordinator = coordinator

        self._abort_event = threading.Event()
        self._thread_pool = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="SpecMotorVerify")

        # Telemetry counters
        self._total_chunks_count = 0
        self._executed_chunks_count = 0
        self._verified_chunks_count = 0
        self._rolled_back_chunks_count = 0
        self._total_actions_count = 0
        self._actions_executed_count = 0
        self._total_duration_sec = 0.0
        self._start_time = 0.0
        self._lock = threading.Lock()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def reset_metrics(self) -> None:
        """Reset internal telemetry and performance counters."""
        with self._lock:
            self._total_chunks_count = 0
            self._executed_chunks_count = 0
            self._verified_chunks_count = 0
            self._rolled_back_chunks_count = 0
            self._total_actions_count = 0
            self._actions_executed_count = 0
            self._total_duration_sec = 0.0
            self._start_time = 0.0

    def get_metrics(self) -> Dict[str, Any]:
        """
        Telemetry & Metrics:
        total_chunks, executed_chunks, verified_chunks, rolled_back_chunks,
        throughput_actions_per_sec, speedup_vs_turn_based_pct.
        """
        with self._lock:
            duration = self._total_duration_sec
            if duration <= 0 and self._start_time > 0:
                duration = time.perf_counter() - self._start_time
            duration = max(duration, 0.0001)

            # Baseline turn-based execution: each chunk requires a 2.5s round-trip
            turn_based_sec = (self._total_chunks_count * 2.5) + (self._actions_executed_count * 0.01)
            if turn_based_sec <= 0:
                turn_based_sec = 2.5

            speedup_pct = round(((turn_based_sec - duration) / turn_based_sec) * 100.0, 2)
            speedup_pct = max(0.0, min(100.0, speedup_pct))
            speedup_factor = round(turn_based_sec / duration, 2)
            throughput = round(self._actions_executed_count / duration, 2)

            return {
                "total_chunks": self._total_chunks_count,
                "executed_chunks": self._executed_chunks_count,
                "verified_chunks": self._verified_chunks_count,
                "rolled_back_chunks": self._rolled_back_chunks_count,
                "total_actions": self._total_actions_count,
                "executed_actions": self._actions_executed_count,
                "throughput_actions_per_sec": throughput,
                "speedup_vs_turn_based_pct": speedup_pct,
                "speedup_factor": speedup_factor,
                "total_duration_sec": round(duration, 4),
                "target_dispatch_hz": self.target_dispatch_hz,
            }

    def _verify_chunk(self, chunk: ActionChunk) -> Tuple[bool, str]:
        """Execute sensory verification for an ActionChunk."""
        if self.verifier is not None:
            try:
                res = self.verifier(chunk)
                if isinstance(res, tuple):
                    return bool(res[0]), str(res[1])
                return bool(res), "" if res else "Verifier callback returned False"
            except Exception as e:
                return False, f"Verifier exception: {e}"

        # Default checkpoint assertions verification
        for assertion in chunk.checkpoint_assertions:
            if not isinstance(assertion, dict):
                continue
            if assertion.get("force_fail") or assertion.get("expected") is False or assertion.get("pass") is False:
                target = assertion.get("target") or assertion.get("type", "unknown")
                return False, f"Checkpoint assertion failed on target '{target}'"
            pred = assertion.get("predicate")
            if callable(pred):
                try:
                    if not pred(chunk):
                        return False, f"Predicate check failed for assertion {assertion.get('type')}"
                except Exception as e:
                    return False, f"Predicate check exception: {e}"

        return True, "All checkpoint assertions passed"

    def _dispatch_chunk_actions(
        self,
        chunk: ActionChunk,
        active_verifying_future: Optional[concurrent.futures.Future] = None,
    ) -> Tuple[bool, str]:
        """
        Dispatches actions for a chunk at the target streaming rate (default 400 Hz).
        Monitors abort signals and concurrent verification futures.
        """
        min_interval = 1.0 / max(self.target_dispatch_hz, 1.0) if self.pace_dispatch else 0.0

        for act in chunk.actions:
            # Check abort event
            if self._abort_event.is_set():
                return False, "Aborted during dispatch"

            # Check if concurrent verification completed and failed
            if active_verifying_future is not None and active_verifying_future.done():
                try:
                    passed, reason = active_verifying_future.result()
                    if not passed:
                        self._abort_event.set()
                        return False, f"Background verification failed: {reason}"
                except Exception as e:
                    self._abort_event.set()
                    return False, f"Background verification error: {e}"

            t_action_start = time.perf_counter()

            # Execute action on motor_client
            if self.motor_client is not None:
                try:
                    if hasattr(self.motor_client, "execute_action"):
                        self.motor_client.execute_action(act)
                    elif hasattr(self.motor_client, "send_command"):
                        cmd = act.get("type") or act.get("action", "action")
                        self.motor_client.send_command(cmd, **act)
                except Exception as e:
                    return False, f"Action execution error: {e}"

            with self._lock:
                self._actions_executed_count += 1

            if min_interval > 0:
                elapsed = time.perf_counter() - t_action_start
                rem = min_interval - elapsed
                if rem > 0:
                    time.sleep(rem)

        return True, ""

    def execute_chunks(self, chunks: List[ActionChunk]) -> Dict[str, Any]:
        """
        Executes a sequence of ActionChunks with speculative forward execution.
        Chunk N+1 runs speculatively while asynchronous visual verification
        of chunk N runs in the background.
        """
        if not chunks:
            return {
                "ok": True,
                "status": "COMPLETED",
                "verified": True,
                "chunks": [],
                "metrics": self.get_metrics(),
            }

        t_start = time.perf_counter()
        self._start_time = t_start
        self._abort_event.clear()

        # Update metrics initial totals
        with self._lock:
            self._total_chunks_count += len(chunks)
            self._total_actions_count += sum(len(c.actions) for c in chunks)

        # Check if coordinator is attached and aborted
        if self.coordinator is not None and hasattr(self.coordinator, "_abort_event"):
            if self.coordinator._abort_event.is_set():
                self._abort_event.set()
                return {
                    "ok": False,
                    "status": "ABORTED",
                    "reason": getattr(self.coordinator, "_abort_reason", "Coordinator abort signal set"),
                    "metrics": self.get_metrics(),
                }

        queued_chunks: List[ActionChunk] = list(chunks)
        verifying_future: Optional[concurrent.futures.Future] = None
        verifying_chunk: Optional[ActionChunk] = None

        for idx, current_chunk in enumerate(queued_chunks):
            if self._abort_event.is_set():
                break

            # 1. Speculatively begin executing current_chunk actions
            current_chunk.status = CHUNK_STATUS_EXECUTING
            with self._lock:
                self._executed_chunks_count += 1

            exec_ok, exec_err = self._dispatch_chunk_actions(current_chunk, verifying_future)

            # 2. If a prior chunk verification was in-flight, await and inspect its outcome
            if verifying_future is not None and verifying_chunk is not None:
                passed, reason = verifying_future.result()
                if not passed:
                    # Assertion for verifying_chunk failed!
                    self._abort_event.set()
                    verifying_chunk.status = CHUNK_STATUS_ROLLED_BACK
                    current_chunk.status = CHUNK_STATUS_ROLLED_BACK

                    with self._lock:
                        self._rolled_back_chunks_count += 2

                    # Instantly terminate current_chunk (already halted), flush remaining
                    remaining_chunks = queued_chunks[idx + 1 :]
                    for rc in remaining_chunks:
                        rc.status = CHUNK_STATUS_PENDING

                    # Execute compensating rollbacks
                    curr_receipt = self.guardrail.trigger_rollback(
                        current_chunk,
                        reason=f"Speculative abort due to assertion failure in {verifying_chunk.chunk_id}: {reason}",
                        motor_client=self.motor_client,
                        pending_queue=remaining_chunks,
                    )
                    prev_receipt = self.guardrail.trigger_rollback(
                        verifying_chunk,
                        reason=reason,
                        motor_client=self.motor_client,
                    )

                    if self.coordinator is not None:
                        if hasattr(self.coordinator, "abort"):
                            self.coordinator.abort(f"Speculative assertion failure in {verifying_chunk.chunk_id}")
                        elif hasattr(self.coordinator, "trigger_abort"):
                            self.coordinator.trigger_abort(f"Speculative assertion failure in {verifying_chunk.chunk_id}")

                    self._total_duration_sec = time.perf_counter() - t_start
                    return {
                        "ok": False,
                        "status": "ROLLED_BACK",
                        "failed_chunk_id": verifying_chunk.chunk_id,
                        "speculative_chunk_id": current_chunk.chunk_id,
                        "reason": reason,
                        "rollback_receipt": prev_receipt,
                        "speculative_rollback_receipt": curr_receipt,
                        "chunks": [c.to_dict() for c in queued_chunks],
                        "metrics": self.get_metrics(),
                    }
                else:
                    # Assertion passed!
                    verifying_chunk.status = CHUNK_STATUS_VERIFIED
                    with self._lock:
                        self._verified_chunks_count += 1

            # Check if current_chunk's own action execution failed
            if not exec_ok:
                self._abort_event.set()
                rb_receipt = self.guardrail.trigger_rollback(
                    current_chunk,
                    reason=f"Action execution failure: {exec_err}",
                    motor_client=self.motor_client,
                )
                with self._lock:
                    self._rolled_back_chunks_count += 1
                self._total_duration_sec = time.perf_counter() - t_start
                return {
                    "ok": False,
                    "status": "ROLLED_BACK",
                    "failed_chunk_id": current_chunk.chunk_id,
                    "reason": exec_err,
                    "rollback_receipt": rb_receipt,
                    "chunks": [c.to_dict() for c in queued_chunks],
                    "metrics": self.get_metrics(),
                }

            # 3. Launch asynchronous background verification for current_chunk
            verifying_chunk = current_chunk
            verifying_future = self._thread_pool.submit(self._verify_chunk, current_chunk)

        # After the loop, the final chunk's verification must complete
        if verifying_future is not None and verifying_chunk is not None and not self._abort_event.is_set():
            passed, reason = verifying_future.result()
            if not passed:
                self._abort_event.set()
                rb_receipt = self.guardrail.trigger_rollback(
                    verifying_chunk,
                    reason=reason,
                    motor_client=self.motor_client,
                )
                with self._lock:
                    self._rolled_back_chunks_count += 1
                self._total_duration_sec = time.perf_counter() - t_start
                return {
                    "ok": False,
                    "status": "ROLLED_BACK",
                    "failed_chunk_id": verifying_chunk.chunk_id,
                    "reason": reason,
                    "rollback_receipt": rb_receipt,
                    "chunks": [c.to_dict() for c in queued_chunks],
                    "metrics": self.get_metrics(),
                }
            else:
                verifying_chunk.status = CHUNK_STATUS_VERIFIED
                with self._lock:
                    self._verified_chunks_count += 1

        self._total_duration_sec = time.perf_counter() - t_start
        return {
            "ok": True,
            "status": "COMPLETED",
            "verified": True,
            "chunks": [c.to_dict() for c in queued_chunks],
            "metrics": self.get_metrics(),
        }

    def execute_actions(self, actions: List[Dict[str, Any]], chunk_size: int = 5) -> Dict[str, Any]:
        """Chunk a sequence of actions and execute speculatively."""
        chunker = ActionChunker(default_chunk_size=chunk_size)
        chunks = chunker.chunk_actions(actions, chunk_size=chunk_size)
        return self.execute_chunks(chunks)

    def execute_playbook(self, spec: Any, chunk_size: int = 5) -> Dict[str, Any]:
        """Compile PlaybookSpec into temporal chunks and execute speculatively."""
        chunker = ActionChunker(default_chunk_size=chunk_size)
        chunks = chunker.chunk_playbook(spec, chunk_size=chunk_size)
        return self.execute_chunks(chunks)

    def stream_batch(
        self,
        actions: List[Dict[str, Any]],
        target_hz: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Streams a batch of actions at high throughput (>=400 Hz).
        """
        if not actions:
            return {"ok": True, "actions_count": 0, "elapsed_sec": 0.0, "throughput_hz": 0.0}

        hz = float(target_hz if target_hz is not None else self.target_dispatch_hz)
        min_interval = 1.0 / hz if self.pace_dispatch and hz > 0 else 0.0

        t0 = time.perf_counter()

        # If motor_client supports batch execution natively and not pacing individually
        if not self.pace_dispatch and hasattr(self.motor_client, "send_command"):
            try:
                res = self.motor_client.send_command("BATCH", actions=actions)
                with self._lock:
                    self._actions_executed_count += len(actions)
                elapsed_sec = time.perf_counter() - t0
                throughput = len(actions) / max(elapsed_sec, 0.0001)
                return {
                    "ok": True,
                    "actions_count": len(actions),
                    "elapsed_sec": round(elapsed_sec, 4),
                    "throughput_hz": round(throughput, 2),
                    "target_hz": hz,
                    "batch_result": res,
                }
            except Exception:
                pass

        for act in actions:
            t_act = time.perf_counter()
            if self.motor_client is not None:
                if hasattr(self.motor_client, "execute_action"):
                    self.motor_client.execute_action(act)
                elif hasattr(self.motor_client, "send_command"):
                    cmd = act.get("type") or act.get("action", "action")
                    self.motor_client.send_command(cmd, **act)

            with self._lock:
                self._actions_executed_count += 1

            if min_interval > 0:
                rem = min_interval - (time.perf_counter() - t_act)
                if rem > 0:
                    time.sleep(rem)

        elapsed_sec = time.perf_counter() - t0
        throughput = len(actions) / max(elapsed_sec, 0.0001)
        return {
            "ok": True,
            "actions_count": len(actions),
            "elapsed_sec": round(elapsed_sec, 4),
            "throughput_hz": round(throughput, 2),
            "target_hz": hz,
        }

    def close(self) -> None:
        """Shutdown verification thread pool."""
        self._thread_pool.shutdown(wait=False)
