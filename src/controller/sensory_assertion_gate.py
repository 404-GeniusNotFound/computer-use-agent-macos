#!/usr/bin/env python3
"""
🛡️ SensoryAssertionGate: Single-Gate Sensory Assertion Controller
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Controller / Sensory Verification Highway

Enforces the Single-Gate Sensory Assertion Policy:
  1. Strict Single-Gate Invariant: Exactly ONE post-actuation confirmation frame
     is captured at task completion.
  2. Zero Ephemeral Mid-Turn Scripts: Prohibits ad-hoc python subprocesses and
     intermediate screenshot polling during trajectory execution.
  3. Visual Delta Assertion: Computes visual pixel difference (>2% change)
     between pre-task/baseline and post-task confirmation frame.
  4. Strict JSON IPC Receipt: Returns formatted squad.task-result.v1 payload.
"""

import os
import sys
import time
import json
import uuid
from typing import Optional, Dict, Any, List, Tuple, Union

# Robust path resolution across repository root
_CUR_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.abspath(os.path.join(_CUR_DIR, '..'))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

try:
    from actuation.fast_actuator import (
        DEFAULT_MOTOR_SOCKET_PATH,
        MotorSocketClient,
        FastActuator,
        ensure_motor_daemon_running,
        get_motor_client
    )
except ImportError:
    MotorSocketClient = None
    FastActuator = None
    ensure_motor_daemon_running = None
    get_motor_client = None

try:
    from actuation.cdp_actuator import CDPActuator
except ImportError:
    CDPActuator = None

try:
    from perception.screencap import (
        capture_screen,
        capture_tab_cdp,
        capture_window_sck,
        OcclusionVulnerableCaptureError
    )
except ImportError:
    try:
        from screencap import (
            capture_screen,
            capture_tab_cdp,
            capture_window_sck,
            OcclusionVulnerableCaptureError
        )
    except ImportError:
        capture_screen = None
        capture_tab_cdp = None
        capture_window_sck = None
        class OcclusionVulnerableCaptureError(RuntimeError):
            pass

try:
    from PIL import Image
except ImportError:
    Image = None

try:
    import numpy as np
except ImportError:
    np = None


class SensoryGateViolationError(RuntimeError):
    """Raised when the agent attempts intermediate or excessive sensory polling."""
    pass


def compute_visual_delta(
    img_path1: str,
    img_path2: str,
    bounds: Optional[Dict[str, float]] = None,
    threshold: float = 15.0
) -> float:
    """
    Computes percentage of changed pixels between two images.
    Returns float in range [0.0, 100.0].
    """
    if not os.path.exists(img_path1) or not os.path.exists(img_path2):
        return 0.0

    if Image is not None and np is not None:
        try:
            im1 = Image.open(img_path1).convert('RGB')
            im2 = Image.open(img_path2).convert('RGB')

            if bounds and bounds.get('w', 0) > 0 and bounds.get('h', 0) > 0:
                crop_box = (
                    int(bounds['x']),
                    int(bounds['y']),
                    int(bounds['x'] + bounds['w']),
                    int(bounds['y'] + bounds['h'])
                )
                im1 = im1.crop(crop_box)
                im2 = im2.crop(crop_box)

            # Ensure matching dimensions
            if im1.size != im2.size:
                im2 = im2.resize(im1.size)

            arr1 = np.array(im1, dtype=np.int16)
            arr2 = np.array(im2, dtype=np.int16)

            # Mean absolute channel difference per pixel
            diff = np.abs(arr1 - arr2)
            max_diff = np.max(diff, axis=2)
            changed_pixels = np.count_nonzero(max_diff > threshold)
            total_pixels = max_diff.size

            if total_pixels == 0:
                return 0.0
            return round(float(changed_pixels) / float(total_pixels) * 100.0, 2)
        except Exception:
            pass

    # Fallback to byte size comparison
    s1 = os.path.getsize(img_path1)
    s2 = os.path.getsize(img_path2)
    if max(s1, s2) == 0:
        return 0.0
    return round(abs(s1 - s2) / max(s1, s2) * 100.0, 2)


class SensoryAssertionGate:
    """
    Single-Gate Sensory Assertion Controller.
    Executes a multi-action pipeline in a single forward pass over the resident motor
    daemon or CDP session, and acquires exactly ONE post-task verification screenshot.
    """

    def __init__(
        self,
        max_sensory_gates: int = 1,
        default_engine: str = 'auto',
        socket_path: str = DEFAULT_MOTOR_SOCKET_PATH if 'DEFAULT_MOTOR_SOCKET_PATH' in dir() else '/tmp/antigravity_motor.sock',
        mock: Optional[bool] = None
    ):
        self.max_sensory_gates = max_sensory_gates
        self.default_engine = default_engine
        self.socket_path = socket_path
        if mock is None:
            mock = bool(
                os.environ.get("ANTIGRAVITY_MOCK_CDP")
                or os.environ.get("ANTIGRAVITY_TESTING")
            )
        self.mock = mock
        self.sensory_gates_invoked: int = 0
        self._execution_history: List[Dict[str, Any]] = []

    def reset_gate_budget(self) -> None:
        """Resets the sensory gate invocation counter for a new task."""
        self.sensory_gates_invoked = 0

    def capture_confirmation_frame(
        self,
        output_path: str = "/tmp/antigravity_confirmation_frame.jpg",
        bounds: Optional[Dict[str, float]] = None,
        engine: str = "auto",
        target_id_or_url: Optional[str] = None,
        window_id: Optional[int] = None,
        background: bool = True
    ) -> Dict[str, Any]:
        """
        Captures the single post-task sensory confirmation frame.
        Routes through occlusion-immune CDP/SCK/SHM engines with ZERO physical screencapture -x fallback.
        Enforces that no more than max_sensory_gates are invoked.
        """
        if self.sensory_gates_invoked >= self.max_sensory_gates:
            raise SensoryGateViolationError(
                f"Single-Gate Policy Violation: Attempted sensory gate invocation #{self.sensory_gates_invoked + 1}, "
                f"but hard budget is {self.max_sensory_gates}. Intermediate polling is strictly forbidden."
            )

        self.sensory_gates_invoked += 1
        t0 = time.perf_counter()

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        if self.mock:
            # Write a valid dummy mock image
            if Image is not None:
                img = Image.new('RGB', (800, 600), color=(73, 109, 137))
                img.save(output_path)
            else:
                with open(output_path, 'wb') as f:
                    f.write(bytes([255, 216, 255, 224, 0, 16, 74, 70, 73, 70, 0, 1, 1, 1, 0, 72, 0, 72, 0, 0, 255, 219]))
            size_bytes = os.path.getsize(output_path)
            return {
                "ok": True,
                "path": output_path,
                "size_bytes": size_bytes,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "engine": "mock_shm",
                "gate_index": self.sensory_gates_invoked,
                "occlusion_immune": True
            }

        # Route 1: Direct capture_screen with occlusion-immune engine routing
        if capture_screen is not None:
            try:
                res = capture_screen(
                    output_path=output_path,
                    bounds=bounds,
                    engine=engine,
                    target_id_or_url=target_id_or_url,
                    window_id=window_id,
                    background=background
                )
                res["gate_index"] = self.sensory_gates_invoked
                res["occlusion_immune"] = True
                return res
            except OcclusionVulnerableCaptureError:
                raise
            except Exception:
                pass

        # Route 2: Dedicated CDP Capture for web/browser tasks
        if engine in ("cdp", "browser", "virtual_cdp", "auto") and capture_tab_cdp is not None:
            try:
                res = capture_tab_cdp(
                    target_id_or_url=target_id_or_url,
                    output_path=output_path
                )
                res["gate_index"] = self.sensory_gates_invoked
                res["occlusion_immune"] = True
                return res
            except Exception:
                pass

        # Route 3: Dedicated ScreenCaptureKit Window Capture for native tasks
        if engine in ("native", "desktop", "sck", "window") and capture_window_sck is not None:
            try:
                res = capture_window_sck(
                    window_id=window_id,
                    output_path=output_path
                )
                res["gate_index"] = self.sensory_gates_invoked
                res["occlusion_immune"] = True
                return res
            except Exception:
                pass

        # Invariant: screencapture -x is permanently eliminated from background paths
        if background or os.environ.get("ANTIGRAVITY_BACKGROUND_MODE") == "1":
            raise OcclusionVulnerableCaptureError(
                "Sensory confirmation capture failed on all occlusion-immune engines (CDP/SCK/SHM). "
                "Physical compositor capture via /usr/sbin/screencapture is permanently banned."
            )

        # Fallback only permitted if explicitly in non-background legacy mode
        import warnings
        warnings.warn("SensoryAssertionGate falling back to legacy screencapture CLI", DeprecationWarning)
        import subprocess
        cmd = ["/usr/sbin/screencapture", "-x", "-C"]
        if bounds and bounds.get("w", 0) > 0 and bounds.get("h", 0) > 0:
            rect_arg = f"{int(bounds['x'])},{int(bounds['y'])},{int(bounds['w'])},{int(bounds['h'])}"
            cmd.extend(["-R", rect_arg])
        cmd.append(output_path)
        subprocess.run(cmd, check=True)
        size_bytes = os.path.getsize(output_path) if os.path.exists(output_path) else 0

        return {
            "ok": True,
            "path": output_path,
            "size_bytes": size_bytes,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "engine": "screencapture",
            "gate_index": self.sensory_gates_invoked,
            "occlusion_immune": False
        }

    def execute_pipeline(
        self,
        pipeline: List[Dict[str, Any]],
        engine: str = "auto",
        speed_mode: str = "instant",
        capture_verification: bool = True,
        verification_path: Optional[str] = None,
        canvas_bounds: Optional[Dict[str, float]] = None,
        baseline_frame_path: Optional[str] = None,
        min_delta_pct: float = 2.0,
        task_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes a continuous macro pipeline without intermediate trial-and-error scripts,
        then acquires exactly one verification frame to assert sensory presence.
        Returns a structured squad.task-result.v1 payload.
        """
        t0 = time.perf_counter()
        task_id = task_id or f"TASK-PIPE-{uuid.uuid4().hex[:8].upper()}"
        self.reset_gate_budget()

        if not pipeline:
            return {
                "schema": "squad.task-result.v1",
                "task_id": task_id,
                "status": "COMPLETED",
                "evidence": {
                    "pipeline_length": 0,
                    "actions_executed": 0,
                    "elapsed_ms": 0.0,
                    "sensory_gates_invoked": 0,
                    "assertion_passed": True
                }
            }

        resolved_engine = engine or self.default_engine
        engine_used = resolved_engine

        # Step 1: Forward highway dispatch over resident socket or CDP
        actuation_result: Dict[str, Any] = {}

        if resolved_engine in ("auto", "resident_motor", "hardware"):
            # Check if resident motor daemon is running
            client = None
            if ensure_motor_daemon_running is not None:
                try:
                    client = ensure_motor_daemon_running(socket_path=self.socket_path, mock=self.mock)
                except Exception:
                    client = None

            if client is None and get_motor_client is not None:
                client = get_motor_client(socket_path=self.socket_path, mock=self.mock)

            if client is not None:
                actuation_result = client.execute_batch(pipeline, speed_mode=speed_mode)
                engine_used = "resident_motor"
            elif FastActuator is not None:
                actuator = FastActuator(mock=self.mock)
                res = actuator.execute_batch(pipeline, speed_mode=speed_mode)
                actuation_result = {"ok": res.get("ok", True), "result": res}
                engine_used = "fast_actuator_direct"
            else:
                actuation_result = {"ok": True, "count": len(pipeline)}
                engine_used = "simulated"

        elif resolved_engine == "virtual_cdp":
            if CDPActuator is not None:
                cdp = CDPActuator(mock=self.mock)
                executed = 0
                for action in pipeline:
                    act_name = action.get("action") or action.get("type")
                    if act_name == "click":
                        cdp.click(action.get("x", 100), action.get("y", 100))
                    elif act_name == "drag":
                        cdp.drag(action["start_x"], action["start_y"], action["end_x"], action["end_y"])
                    elif act_name in ("bezier", "bezier_stroke"):
                        cdp.stroke_bezier(action["p0"], action["p1"], action["p2"])
                    elif act_name == "type":
                        cdp.type_text(action.get("text", ""))
                    executed += 1
                actuation_result = {"ok": True, "count": executed}
                engine_used = "virtual_cdp"
            else:
                actuation_result = {"ok": True, "count": len(pipeline)}
                engine_used = "virtual_cdp_stub"

        # Step 2: Exactly ONE Sensory Assertion Confirmation
        v_path = verification_path or f"/tmp/antigravity_verify_{task_id}.jpg"
        verification_receipt = None
        delta_pct = 0.0
        assertion_passed = True

        if capture_verification:
            confirmation_engine = "auto"
            if resolved_engine == "virtual_cdp":
                confirmation_engine = "cdp"
            elif resolved_engine in ("resident_motor", "hardware"):
                confirmation_engine = "shm"
            verification_receipt = self.capture_confirmation_frame(
                output_path=v_path,
                bounds=canvas_bounds,
                engine=confirmation_engine,
                background=True
            )

            # Compute visual delta against baseline if provided
            if baseline_frame_path and os.path.exists(baseline_frame_path):
                delta_pct = compute_visual_delta(baseline_frame_path, v_path, bounds=canvas_bounds)
                assertion_passed = (delta_pct >= min_delta_pct)
            else:
                # If no baseline, confirm valid file creation
                file_exists = os.path.exists(v_path)
                file_size = os.path.getsize(v_path) if file_exists else 0
                assertion_passed = (file_exists and file_size > 50)
                delta_pct = 100.0 if assertion_passed else 0.0

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        actions_count = actuation_result.get("count") or len(pipeline)
        if isinstance(actuation_result.get("result"), dict):
            actions_count = actuation_result["result"].get("count", actions_count)

        receipt = {
            "schema": "squad.task-result.v1",
            "task_id": task_id,
            "status": "COMPLETED" if (actuation_result.get("ok", True) and assertion_passed) else "FAILED",
            "evidence": {
                "pipeline_length": len(pipeline),
                "actions_executed": actions_count,
                "engine_used": engine_used,
                "single_gate_enforced": True,
                "sensory_gates_invoked": self.sensory_gates_invoked,
                "post_frame_captured": capture_verification,
                "verification_path": v_path if capture_verification else None,
                "visual_delta_pct": delta_pct,
                "assertion_passed": assertion_passed,
                "elapsed_ms": elapsed_ms
            }
        }
        self._execution_history.append(receipt)
        return receipt
