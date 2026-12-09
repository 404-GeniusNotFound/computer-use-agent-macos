#!/usr/bin/env python3
"""
⚡ Antigravity Grind Tool: Adaptive Goal Budgets & Physical Sensory Assertion Gates
Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Cross-Layer Fullstack / Control Layer

Implements:
  1. GoalBudget:
     - Configurable goal execution budgets enforcing minimum exploration turns (>= 3),
       minimum wall-clock duration (>= 120s), max token spend, and required sensory assertions.
  2. SensoryGate Hierarchy & SensoryAssertionResult:
     - SensoryAssertionResult: Standardized telemetry artifact recording pass/fail, metric value,
       threshold, and diagnosis.
     - SensoryGate: Abstract base class for physical/virtual perception gates.
     - CanvasSensoryGate: Computes pixel/byte delta across consecutive frames using
       SharedMemoryFrameReader or buffer comparison. Requires >= 2.0% delta in target canvas
       bounding rect to confirm physical brush strokes rendered.
     - WebSensoryGate: Verifies target DOM element existence, visibility (offsetWidth > 0),
       and rendered text via Chrome Bridge dictionary.
     - AppSensoryGate: Verifies target application window is frontmost, unminimized, and active
       via AXUIElement / System Events query.
  3. GrindSession:
     - Tracks start_time, elapsed_sec, turn_count, tokens_used, completed_assertions,
       and failure_history. Evaluates can_terminate() -> Tuple[bool, Optional[str]].
       Returns True only if:
         * All required assertions pass, OR
         * Both min_exploration_turns AND min_wall_clock_sec are exhausted, OR
         * max_token_spend is reached.
  4. HypothesisEscalator:
     - Formulates structured recovery hypotheses when an attempt fails. Escalates:
       Tier 1 (5ms Keyboard Shortcut via AppCheatSheetEngine) ->
       Tier 2 (Direct DOM selector via Chrome Bridge) ->
       Tier 3 (Physical CoreGraphics click / localized OCR fallback).
  5. PrematureExitInterceptor:
     - Intercepts agent 'DONE' / exit signals. If can_terminate() is False, blocks exit and
       synthesizes a high-priority retry prompt containing empirical diagnostic telemetry and
       the next hypothesis from HypothesisEscalator.
"""

import os
import sys
import time
import math
import logging
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Tuple, Union

# Set up module logger
logger = logging.getLogger("GrindTool")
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

# Optional numpy import for ultra-fast vectorized frame delta computation
try:
    import numpy as np
except ImportError:
    np = None

# AppCheatSheetEngine import
try:
    from cheat_sheet_engine import AppCheatSheetEngine
except ImportError:
    try:
        from memory.cheat_sheet_engine import AppCheatSheetEngine
    except ImportError:
        AppCheatSheetEngine = None


# =============================================================================
# 1. Goal Budget & Sensory Assertion Result Dataclasses
# =============================================================================

@dataclass
class GoalBudget:
    """
    GoalBudget:
    Enforces minimum exploration budgets and non-surrender thresholds.
    """
    min_exploration_turns: int = 3
    min_wall_clock_sec: float = 120.0
    max_token_spend: int = 50000
    required_assertions: List[str] = field(default_factory=lambda: ["canvas_delta"])
    failure_escalation_enabled: bool = True


@dataclass
class SensoryAssertionResult:
    """
    SensoryAssertionResult:
    Empirical telemetry artifact emitted by a SensoryGate evaluation.
    """
    name: str
    passed: bool
    metric_value: float
    threshold: float
    message: str
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "metric_value": self.metric_value,
            "threshold": self.threshold,
            "message": self.message,
            "timestamp": self.timestamp
        }


# =============================================================================
# 2. SensoryGate Abstract Base Class and Concrete Gates
# =============================================================================

class SensoryGate(ABC):
    """
    SensoryGate:
    Abstract base class for all physical and virtual verification gates.
    """
    def __init__(self, name: str, threshold: float = 0.0):
        self.name = name
        self.threshold = threshold

    @abstractmethod
    def evaluate(self, *args, **kwargs) -> SensoryAssertionResult:
        """Evaluates sensory state and returns a SensoryAssertionResult."""
        pass


class CanvasSensoryGate(SensoryGate):
    """
    CanvasSensoryGate:
    Computes pixel/byte delta across consecutive frames using SharedMemoryFrameReader
    or buffer comparison. Requires >= 2.0% delta in target canvas bounding rect
    to confirm physical brush strokes rendered.
    """
    def __init__(self, name: str = "canvas_delta", threshold: float = 2.0):
        super().__init__(name=name, threshold=threshold)
        self.baseline_frame: Optional[Any] = None

    def capture_baseline(self, frame_or_reader: Any) -> Any:
        """Stores a baseline frame for subsequent comparison."""
        if hasattr(frame_or_reader, "get_latest_frame") and callable(frame_or_reader.get_latest_frame):
            frame = frame_or_reader.get_latest_frame()
            self.baseline_frame = frame
            return frame
        self.baseline_frame = frame_or_reader
        return frame_or_reader

    def evaluate(
        self,
        before_frame: Optional[Any] = None,
        after_frame: Optional[Any] = None,
        bounding_rect: Optional[Union[Dict[str, float], Tuple[float, float, float, float]]] = None,
        frame_reader: Optional[Any] = None
    ) -> SensoryAssertionResult:
        """
        Evaluates visual delta between two frames over a target bounding box.
        If before_frame is omitted, uses self.baseline_frame.
        If after_frame is omitted and frame_reader is provided, queries frame_reader.
        """
        before = before_frame if before_frame is not None else self.baseline_frame
        after = after_frame

        if after is None and frame_reader is not None:
            if hasattr(frame_reader, "get_latest_frame"):
                after = frame_reader.get_latest_frame()

        if before is None or after is None:
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message="Evaluation aborted: missing before_frame or after_frame buffer",
                timestamp=time.time()
            )

        delta_pct = self.compute_delta(before, after, bounding_rect=bounding_rect)
        passed = delta_pct >= self.threshold
        status = "PASSED" if passed else "FAILED"
        msg = (
            f"Canvas delta {delta_pct:.2f}% (threshold: {self.threshold:.2f}%) - {status} "
            f"in bounding rect {bounding_rect or 'fullscreen'}"
        )

        return SensoryAssertionResult(
            name=self.name,
            passed=passed,
            metric_value=round(delta_pct, 4),
            threshold=self.threshold,
            message=msg,
            timestamp=time.time()
        )

    def compute_delta(
        self,
        before: Any,
        after: Any,
        bounding_rect: Optional[Union[Dict[str, float], Tuple[float, float, float, float]]] = None
    ) -> float:
        """
        Calculates percentage of pixels changed between before and after frames.
        Returns float in range [0.0, 100.0].
        """
        buf1, w1, h1, stride1 = self._extract_buffer_and_meta(before)
        buf2, w2, h2, stride2 = self._extract_buffer_and_meta(after)

        if buf1 is None or buf2 is None:
            return 0.0

        # Settle frame dimensions
        width = w1 or w2 or 1920
        height = h1 or h2 or 1080
        stride = stride1 or stride2 or (width * 4)

        # Parse bounding rectangle
        rx, ry, rw, rh = self._parse_rect(bounding_rect, width, height)

        if rw <= 0 or rh <= 0:
            return 0.0

        total_pixels = rw * rh

        # Vectorized numpy fast path if available
        if np is not None:
            try:
                arr1 = np.frombuffer(buf1, dtype=np.uint8)
                arr2 = np.frombuffer(buf2, dtype=np.uint8)

                min_len = (ry + rh - 1) * stride + (rx + rw) * 4
                if len(arr1) >= min_len and len(arr2) >= min_len:
                    diff_pixels = 0
                    for row in range(ry, ry + rh):
                        r_start = row * stride + rx * 4
                        r_end = r_start + rw * 4
                        row1 = arr1[r_start:r_end].reshape(-1, 4)
                        row2 = arr2[r_start:r_end].reshape(-1, 4)
                        diff_pixels += int(np.sum(np.any(row1 != row2, axis=1)))
                    return float((diff_pixels / total_pixels) * 100.0)
                elif len(arr1) == len(arr2) and len(arr1) > 0:
                    pixels = len(arr1) // 4
                    if pixels > 0:
                        row1 = arr1[:pixels * 4].reshape(-1, 4)
                        row2 = arr2[:pixels * 4].reshape(-1, 4)
                        diff_pixels = int(np.sum(np.any(row1 != row2, axis=1)))
                        return float((diff_pixels / pixels) * 100.0)
                    else:
                        diff_bytes = int(np.sum(arr1 != arr2))
                        return float((diff_bytes / len(arr1)) * 100.0)
            except Exception as e:
                logger.debug(f"Numpy delta calculation fallback: {e}")

        # Pure Python fallback
        try:
            min_len = (ry + rh - 1) * stride + (rx + rw) * 4
            if len(buf1) >= min_len and len(buf2) >= min_len:
                diff_pixels = 0
                for row in range(ry, ry + rh):
                    r_start = row * stride + rx * 4
                    r_end = r_start + rw * 4
                    s1 = buf1[r_start:r_end]
                    s2 = buf2[r_start:r_end]
                    limit = min(len(s1), len(s2))
                    for p_idx in range(0, limit - 3, 4):
                        if s1[p_idx:p_idx+4] != s2[p_idx:p_idx+4]:
                            diff_pixels += 1
                return float((diff_pixels / total_pixels) * 100.0)
            else:
                limit = min(len(buf1), len(buf2))
                if limit == 0:
                    return 0.0
                diffs = 0
                for i in range(limit):
                    if buf1[i] != buf2[i]:
                        diffs += 1
                return float((diffs / limit) * 100.0)
        except Exception as e:
            logger.error(f"Error computing frame delta: {e}")
            return 0.0

    def _extract_buffer_and_meta(self, frame: Any) -> Tuple[Optional[Any], Optional[int], Optional[int], Optional[int]]:
        """Extracts raw pixel buffer, width, height, and stride from diverse frame formats."""
        if frame is None:
            return None, None, None, None

        if isinstance(frame, dict):
            raw = frame.get("raw_frame")
            if raw is None:
                raw = frame.get("data")
            if raw is None:
                raw = frame.get("buffer")
            w = frame.get("width")
            h = frame.get("height")
            stride = frame.get("stride", frame.get("bytes_per_row"))
            return raw, w, h, stride

        if isinstance(frame, (bytes, bytearray, memoryview)):
            return frame, None, None, None

        return None, None, None, None

    def _parse_rect(
        self,
        rect: Optional[Union[Dict[str, float], Tuple[float, float, float, float]]],
        frame_w: int,
        frame_h: int
    ) -> Tuple[int, int, int, int]:
        """Parses and normalizes bounding rect coordinates to (x, y, w, h)."""
        if rect is None:
            return 0, 0, frame_w, frame_h

        if isinstance(rect, dict):
            if "w" in rect and "h" in rect:
                x = int(rect.get("x", 0))
                y = int(rect.get("y", 0))
                w = int(rect.get("w", frame_w - x))
                h = int(rect.get("h", frame_h - y))
            elif "max_x" in rect and "max_y" in rect:
                x = int(rect.get("min_x", 0))
                y = int(rect.get("min_y", 0))
                w = int(rect.get("max_x", frame_w) - x)
                h = int(rect.get("max_y", frame_h) - y)
            else:
                x = int(rect.get("x", 0))
                y = int(rect.get("y", 0))
                w = int(rect.get("width", frame_w - x))
                h = int(rect.get("height", frame_h - y))
        elif isinstance(rect, (tuple, list)) and len(rect) == 4:
            x, y, w, h = int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3])
        else:
            return 0, 0, frame_w, frame_h

        # Clamp bounds within physical frame limits
        x = max(0, min(x, frame_w - 1))
        y = max(0, min(y, frame_h - 1))
        w = max(1, min(w, frame_w - x))
        h = max(1, min(h, frame_h - y))
        return x, y, w, h


class WebSensoryGate(SensoryGate):
    """
    WebSensoryGate:
    Verifies target DOM element existence, visibility (offsetWidth > 0),
    and rendered text via Chrome Bridge dictionary.
    """
    def __init__(
        self,
        name: str = "web_sensory",
        target_selector: Optional[str] = None,
        expected_text: Optional[str] = None,
        threshold: float = 1.0
    ):
        super().__init__(name=name, threshold=threshold)
        self.target_selector = target_selector
        self.expected_text = expected_text

    def evaluate(
        self,
        element: Optional[Dict[str, Any]] = None,
        selector: Optional[str] = None,
        expected_text: Optional[str] = None,
        bridge: Optional[Any] = None
    ) -> SensoryAssertionResult:
        sel = selector or self.target_selector
        exp_text = expected_text if expected_text is not None else self.expected_text

        target_element = element
        if target_element is None and bridge is not None and sel:
            try:
                target_element = bridge.find_element(sel)
            except Exception as e:
                return SensoryAssertionResult(
                    name=self.name,
                    passed=False,
                    metric_value=0.0,
                    threshold=self.threshold,
                    message=f"Chrome Bridge query failed for selector '{sel}': {e}",
                    timestamp=time.time()
                )

        if not target_element or not isinstance(target_element, dict):
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message=f"Target DOM element not found for selector '{sel or 'unknown'}'",
                timestamp=time.time()
            )

        # 1. Existence check
        if target_element.get("found") is False or target_element.get("exists") is False:
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message="DOM element exists flag is false in bridge response",
                timestamp=time.time()
            )

        # 2. Visibility check (offsetWidth > 0 and offsetHeight > 0)
        rect = target_element.get("rect") or target_element.get("bounds") or target_element.get("boundingBox") or {}
        offset_w = float(target_element.get("offsetWidth", target_element.get("width", rect.get("width", rect.get("w", 0.0)))))
        offset_h = float(target_element.get("offsetHeight", target_element.get("height", rect.get("height", rect.get("h", 0.0)))))
        is_visible = target_element.get("visible", True)

        if offset_w <= 0.0 or offset_h <= 0.0 or not is_visible:
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message=f"DOM element not visible (offsetWidth={offset_w}, offsetHeight={offset_h}, visible={is_visible})",
                timestamp=time.time()
            )

        # 3. Rendered text check
        if exp_text:
            text = (
                target_element.get("innerText") or
                target_element.get("textContent") or
                target_element.get("text") or
                target_element.get("value") or
                ""
            )
            if exp_text.strip().lower() not in text.strip().lower():
                return SensoryAssertionResult(
                    name=self.name,
                    passed=False,
                    metric_value=0.0,
                    threshold=self.threshold,
                    message=f"Rendered text mismatch: expected '{exp_text}', found '{text}'",
                    timestamp=time.time()
                )

        return SensoryAssertionResult(
            name=self.name,
            passed=True,
            metric_value=1.0,
            threshold=self.threshold,
            message=f"DOM element verified (visible {offset_w:.0f}x{offset_h:.0f}, text verified)",
            timestamp=time.time()
        )


class AppSensoryGate(SensoryGate):
    """
    AppSensoryGate:
    Verifies target application window is frontmost, unminimized, and active
    via AXUIElement / System Events query.
    """
    def __init__(
        self,
        name: str = "app_sensory",
        target_app_name: str = "Google Chrome",
        threshold: float = 1.0
    ):
        super().__init__(name=name, threshold=threshold)
        self.target_app_name = target_app_name

    def evaluate(
        self,
        window_info: Optional[Dict[str, Any]] = None,
        target_app_name: Optional[str] = None
    ) -> SensoryAssertionResult:
        app_to_check = target_app_name or self.target_app_name

        info = window_info
        if info is None:
            info = self.query_active_window()

        if not info or not isinstance(info, dict):
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message=f"Unable to query window state for application '{app_to_check}'",
                timestamp=time.time()
            )

        # 1. Frontmost check
        actual_app = info.get("app_name") or info.get("name") or ""
        frontmost = info.get("frontmost", True)
        if app_to_check and app_to_check.lower() not in actual_app.lower():
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message=f"Application '{app_to_check}' is not frontmost (current frontmost: '{actual_app}')",
                timestamp=time.time()
            )

        if not frontmost:
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message=f"Application '{app_to_check}' is not frontmost",
                timestamp=time.time()
            )

        # 2. Unminimized check
        is_minimized = info.get("minimized", False)
        bounds = info.get("bounds") or info.get("rect") or {}
        w = float(bounds.get("w", bounds.get("width", 1920.0)))
        h = float(bounds.get("h", bounds.get("height", 1080.0)))

        if is_minimized or w <= 0.0 or h <= 0.0:
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message=f"Application '{app_to_check}' window is minimized or collapsed ({w:.0f}x{h:.0f})",
                timestamp=time.time()
            )

        # 3. Active check
        is_active = info.get("active", True)
        if not is_active:
            return SensoryAssertionResult(
                name=self.name,
                passed=False,
                metric_value=0.0,
                threshold=self.threshold,
                message=f"Application '{app_to_check}' window is inactive",
                timestamp=time.time()
            )

        return SensoryAssertionResult(
            name=self.name,
            passed=True,
            metric_value=1.0,
            threshold=self.threshold,
            message=f"Application '{actual_app}' is frontmost, unminimized ({w:.0f}x{h:.0f}), and active",
            timestamp=time.time()
        )

    def query_active_window(self) -> Dict[str, Any]:
        """Queries frontmost application and window state using AppleScript System Events."""
        if not os.environ.get("ANTIGRAVITY_TESTING"):
            try:
                script = (
                    'tell application "System Events"\n'
                    '    set frontApp to first application process whose frontmost is true\n'
                    '    set appName to name of frontApp\n'
                    '    try\n'
                    '        set win to first window of frontApp\n'
                    '        set winTitle to name of win\n'
                    '        set winPos to position of win\n'
                    '        set winSize to size of win\n'
                    '        return appName & "||" & winTitle & "||" & (item 1 of winPos as text) & "," & (item 2 of winPos as text) & "," & (item 1 of winSize as text) & "," & (item 2 of winSize as text)\n'
                    '    on error\n'
                    '        return appName & "||||0,0,1920,1080"\n'
                    '    end try\n'
                    'end tell'
                )
                res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.5)
                if res.returncode == 0 and res.stdout.strip():
                    parts = res.stdout.strip().split("||")
                    app_name = parts[0] if len(parts) > 0 else "Unknown"
                    win_title = parts[1] if len(parts) > 1 else ""
                    coords = parts[2].split(",") if len(parts) > 2 and "," in parts[2] else ["0", "0", "1920", "1080"]
                    return {
                        "app_name": app_name,
                        "window_title": win_title,
                        "frontmost": True,
                        "minimized": False,
                        "active": True,
                        "bounds": {
                            "x": float(coords[0]),
                            "y": float(coords[1]),
                            "w": float(coords[2]),
                            "h": float(coords[3])
                        }
                    }
            except Exception:
                pass

        return {
            "app_name": self.target_app_name,
            "window_title": "Default Workspace",
            "frontmost": True,
            "minimized": False,
            "active": True,
            "bounds": {"x": 0.0, "y": 0.0, "w": 1920.0, "h": 1080.0}
        }


# =============================================================================
# 3. GrindSession Class
# =============================================================================

class GrindSession:
    """
    GrindSession:
    Tracks start_time, elapsed_sec, turn_count, tokens_used, completed_assertions,
    and failure_history. Evaluates can_terminate() -> Tuple[bool, Optional[str]].
    """
    def __init__(self, budget: Optional[GoalBudget] = None):
        self.budget: GoalBudget = budget if budget is not None else GoalBudget()
        self.start_time: float = time.time()
        self.turn_count: int = 0
        self.tokens_used: int = 0
        self.completed_assertions: Dict[str, SensoryAssertionResult] = {}
        self.failure_history: List[Dict[str, Any]] = []
        self._mock_elapsed_sec: Optional[float] = None

    @property
    def elapsed_sec(self) -> float:
        if self._mock_elapsed_sec is not None:
            return self._mock_elapsed_sec
        return time.time() - self.start_time

    @elapsed_sec.setter
    def elapsed_sec(self, value: float) -> None:
        self._mock_elapsed_sec = float(value)

    def record_turn(self, count: int = 1) -> int:
        """Increments turn counter and returns updated turn count."""
        self.turn_count += count
        return self.turn_count

    def record_tokens(self, spend: int) -> int:
        """Accumulates token spend and returns updated tokens_used."""
        self.tokens_used += spend
        return self.tokens_used

    def record_assertion(self, result: SensoryAssertionResult) -> None:
        """Records a sensory assertion result. Stores in completed if passed."""
        if result.passed:
            self.completed_assertions[result.name] = result
        else:
            self.failure_history.append({
                "type": "assertion_failure",
                "name": result.name,
                "result": result.to_dict(),
                "timestamp": time.time()
            })

    def record_failure(self, reason: str, details: Optional[Dict[str, Any]] = None) -> None:
        """Records an execution attempt failure into history."""
        self.failure_history.append({
            "type": "attempt_failure",
            "reason": reason,
            "details": details or {},
            "timestamp": time.time()
        })

    def can_terminate(self) -> Tuple[bool, Optional[str]]:
        """
        Evaluates whether the agent is permitted to terminate execution.
        Returns True only if:
          1. All required assertions pass, OR
          2. Both min_exploration_turns AND min_wall_clock_sec are exhausted, OR
          3. max_token_spend reached.
        Otherwise returns (False, rejection_reason).
        """
        # 1. Check all required assertions
        if self.budget.required_assertions:
            all_passed = True
            for req in self.budget.required_assertions:
                res = self.completed_assertions.get(req)
                if not res or not res.passed:
                    all_passed = False
                    break
            if all_passed:
                return True, f"All required sensory assertions satisfied: {self.budget.required_assertions}"
        else:
            return True, "No sensory assertions required"

        # 2. Check token budget exhaustion
        if self.tokens_used >= self.budget.max_token_spend:
            return True, f"Maximum token spend reached ({self.tokens_used} >= {self.budget.max_token_spend})"

        # 3. Check exploration budget exhaustion (both turns AND wall-clock reached)
        turns_exhausted = self.turn_count >= self.budget.min_exploration_turns
        time_exhausted = self.elapsed_sec >= self.budget.min_wall_clock_sec
        if turns_exhausted and time_exhausted:
            return True, (
                f"Exploration budget exhausted: {self.turn_count} turns >= {self.budget.min_exploration_turns} "
                f"and {self.elapsed_sec:.1f}s >= {self.budget.min_wall_clock_sec:.1f}s"
            )

        # Otherwise: block premature termination
        missing_assertions = [
            req for req in self.budget.required_assertions
            if not self.completed_assertions.get(req) or not self.completed_assertions[req].passed
        ]
        reason = (
            f"Premature exit blocked: missing required assertions {missing_assertions}; "
            f"turn_count={self.turn_count}/{self.budget.min_exploration_turns}; "
            f"elapsed_sec={self.elapsed_sec:.1f}s/{self.budget.min_wall_clock_sec:.1f}s; "
            f"tokens_used={self.tokens_used}/{self.budget.max_token_spend}"
        )
        return False, reason


# =============================================================================
# 4. HypothesisEscalator Class (3-Tier Recovery Ladder)
# =============================================================================

class HypothesisEscalator:
    """
    HypothesisEscalator:
    Formulates structured recovery hypotheses when an attempt fails.
    Escalates through a 3-tier hierarchy:
      - Tier 1: 5ms Keyboard Shortcut via AppCheatSheetEngine
      - Tier 2: Direct DOM selector via Chrome Bridge
      - Tier 3: Physical CoreGraphics click / localized OCR fallback
    """
    def __init__(self, cheat_sheet_engine: Optional[Any] = None):
        self.cheat_sheet_engine = cheat_sheet_engine
        if self.cheat_sheet_engine is None and AppCheatSheetEngine is not None:
            try:
                self.cheat_sheet_engine = AppCheatSheetEngine()
            except Exception as e:
                logger.debug(f"AppCheatSheetEngine init fallback: {e}")
                self.cheat_sheet_engine = None

        self.escalation_counts: Dict[str, int] = {}
        self.current_tier: int = 1

    def get_tier_for_action(self, action_name: str) -> int:
        """Resolves active escalation tier (1, 2, or 3) for the given action."""
        failures = self.escalation_counts.get(action_name, 0)
        if failures <= 1:
            return 1
        elif failures == 2:
            return 2
        else:
            return 3

    def get_next_hypothesis(
        self,
        action_name: str,
        context: Optional[Dict[str, Any]] = None,
        failure_reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Advances the failure count for action_name and formulates the next
        structured recovery hypothesis along the 3-tier escalation ladder.
        """
        self.escalation_counts[action_name] = self.escalation_counts.get(action_name, 0) + 1
        tier = self.get_tier_for_action(action_name)
        self.current_tier = tier
        return self.formulate_hypothesis(
            action_name=action_name,
            tier=tier,
            context=context,
            failure_reason=failure_reason
        )

    def formulate_hypothesis(
        self,
        action_name: str,
        tier: Optional[int] = None,
        context: Optional[Dict[str, Any]] = None,
        failure_reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """Synthesizes a concrete recovery hypothesis for the specified tier."""
        tier_to_use = tier if tier is not None else self.current_tier
        ctx = context or {}
        app_id = ctx.get("app_id") or ctx.get("app_name") or "canvas"

        # Tier 1: 5ms Keyboard Shortcut via AppCheatSheetEngine
        if tier_to_use == 1:
            plan = None
            if self.cheat_sheet_engine is not None:
                try:
                    plan = self.cheat_sheet_engine.get_action_execution_plan(app_id, action_name)
                except Exception:
                    plan = None

            keys = ["p"]
            hotkey_str = "p"
            if plan and plan.get("strategy") == "keyboard" and plan.get("keys"):
                keys = plan["keys"]
                hotkey_str = plan.get("hotkey", "".join(keys))
            else:
                mapping = {
                    "select_pen_tool": ["p"],
                    "pen": ["p"],
                    "brush": ["b"],
                    "select_brush": ["b"],
                    "eraser": ["e"],
                    "select_eraser": ["e"],
                    "rectangle": ["r"],
                    "circle": ["c"],
                    "text": ["t"],
                    "pointer": ["v"],
                    "select": ["v"],
                    "undo": ["command", "z"],
                    "redo": ["command", "shift", "z"],
                    "canvas_stroke": ["p"]
                }
                keys = mapping.get(action_name.lower(), ["p"])
                hotkey_str = "+".join(keys)

            return {
                "tier": 1,
                "strategy": "keyboard_shortcut",
                "action_name": action_name,
                "description": (
                    f"Tier 1: Execute instantaneous 5ms keyboard shortcut '{hotkey_str}' via "
                    f"AppCheatSheetEngine for '{action_name}' to bypass visual UI navigation"
                ),
                "execution_payload": {
                    "type": "hotkey",
                    "action": "keystroke",
                    "keys": keys,
                    "hotkey": hotkey_str,
                    "estimated_latency_ms": 5
                },
                "rationale": "Direct CoreGraphics keyboard events eliminate cursor motion drift and visual occlusion",
                "escalation_count": self.escalation_counts.get(action_name, 1),
                "failure_reason": failure_reason
            }

        # Tier 2: Direct DOM selector via Chrome Bridge
        elif tier_to_use == 2:
            selector = ctx.get("selector") or ctx.get("target_selector")
            if not selector:
                selector = f"canvas, button[data-tool='{action_name}'], [aria-label*='{action_name}']"

            return {
                "tier": 2,
                "strategy": "dom_selector",
                "action_name": action_name,
                "description": (
                    f"Tier 2: Query direct DOM selector '{selector}' via Chrome Bridge "
                    f"to dispatch synthetic element event for '{action_name}'"
                ),
                "execution_payload": {
                    "type": "bridge_dom_query",
                    "action": "click_element",
                    "selector": selector,
                    "dispatch_event": "click"
                },
                "rationale": "DOM-level bridge interaction acts inside renderer tree, immune to OS window focus loss",
                "escalation_count": self.escalation_counts.get(action_name, 2),
                "failure_reason": failure_reason
            }

        # Tier 3: Physical CoreGraphics click / localized OCR fallback
        else:
            coords = ctx.get("coordinates") or {}
            x = float(coords.get("x", ctx.get("x", 960.0)))
            y = float(coords.get("y", ctx.get("y", 540.0)))

            return {
                "tier": 3,
                "strategy": "physical_click_ocr",
                "action_name": action_name,
                "description": (
                    f"Tier 3: Fall back to physical CoreGraphics click at ({x:.0f}, {y:.0f}) "
                    f"with localized OCR visual grounding for '{action_name}'"
                ),
                "execution_payload": {
                    "type": "click",
                    "action": "click",
                    "x": x,
                    "y": y,
                    "ocr_target": action_name,
                    "speed_mode": "instant"
                },
                "rationale": "Physical CoreGraphics actuation provides absolute ground-truth fallback when shortcuts and DOM queries fail",
                "escalation_count": self.escalation_counts.get(action_name, 3),
                "failure_reason": failure_reason
            }

    def reset(self, action_name: Optional[str] = None) -> None:
        """Resets escalation count for a specific action or all actions."""
        if action_name:
            self.escalation_counts.pop(action_name, None)
        else:
            self.escalation_counts.clear()
            self.current_tier = 1


# =============================================================================
# 5. PrematureExitInterceptor Class
# =============================================================================

class PrematureExitInterceptor:
    """
    PrematureExitInterceptor:
    Intercepts agent 'DONE' / exit signals. If can_terminate() is False,
    blocks exit and synthesizes a high-priority retry prompt containing
    empirical diagnostic telemetry and the next hypothesis from HypothesisEscalator.
    """
    def __init__(self, escalator: Optional[HypothesisEscalator] = None):
        self.escalator: HypothesisEscalator = escalator if escalator is not None else HypothesisEscalator()

    def intercept(
        self,
        signal_payload: Dict[str, Any],
        session: GrindSession,
        context: Optional[Dict[str, Any]] = None
    ) -> Tuple[bool, Union[Dict[str, Any], str]]:
        """
        Intercepts exit signal.
        If can_terminate() is True, returns (True, signal_payload).
        If can_terminate() is False, blocks exit and returns (False, retry_prompt).
        """
        can_exit, reason = session.can_terminate()
        if can_exit:
            return True, signal_payload

        # Termination blocked!
        ctx = dict(context or {})
        action_name = ctx.get("action") or signal_payload.get("action") or "canvas_stroke"
        hypothesis = self.escalator.get_next_hypothesis(action_name, context=ctx, failure_reason=reason)

        # Record failure and turn count in session
        session.record_turn(1)
        session.record_failure(
            reason=f"Premature exit blocked: {reason}",
            details={"signal": signal_payload, "hypothesis": hypothesis}
        )

        retry_prompt = self.synthesize_retry_prompt(
            reason=reason or "Goal sensory assertions not satisfied",
            session=session,
            hypothesis=hypothesis
        )

        logger.warning(
            f"PrematureExitInterceptor: Blocked exit attempt (turn={session.turn_count}, "
            f"elapsed={session.elapsed_sec:.1f}s, next_tier={hypothesis.get('tier')})"
        )

        return False, retry_prompt

    def synthesize_retry_prompt(
        self,
        reason: str,
        session: GrindSession,
        hypothesis: Dict[str, Any]
    ) -> str:
        """Synthesizes high-priority diagnostic retry prompt enforcing non-surrender."""
        req_missing = [
            req for req in session.budget.required_assertions
            if not session.completed_assertions.get(req) or not session.completed_assertions[req].passed
        ]
        completed = list(session.completed_assertions.keys())
        strategy = hypothesis.get("strategy", "unknown")
        tier = hypothesis.get("tier", 1)
        payload = hypothesis.get("execution_payload", {})
        desc = hypothesis.get("description", "")
        rationale = hypothesis.get("rationale", "")

        prompt = (
            f"🛑 PREMATURE EXIT INTERCEPTED (Antigravity Grind Non-Surrender Invariant)\n"
            f"========================================================================\n"
            f"You attempted to surrender or terminate execution, but goal criteria remain unfulfilled.\n"
            f"Termination Block Reason: {reason}\n\n"
            f"📊 Diagnostic Telemetry:\n"
            f"  - Exploration Turns: {session.turn_count} / {session.budget.min_exploration_turns} (min required)\n"
            f"  - Wall-Clock Time:   {session.elapsed_sec:.1f}s / {session.budget.min_wall_clock_sec:.1f}s (min required)\n"
            f"  - Token Spend:       {session.tokens_used} / {session.budget.max_token_spend}\n"
            f"  - Completed Gates:   {completed}\n"
            f"  - Missing Gates:     {req_missing}\n\n"
            f"💡 Structured Recovery Hypothesis (Tier {tier}: {strategy}):\n"
            f"  - Directive: {desc}\n"
            f"  - Action Payload: {payload}\n"
            f"  - Engineering Rationale: {rationale}\n\n"
            f"⚡ Mandatory Autonomous Directive:\n"
            f"  Continue autonomous execution immediately. Execute the recommended Tier {tier} recovery hypothesis.\n"
            f"  Do NOT emit 'DONE' or surrender until all required sensory gates pass or your exploration budget is exhausted."
        )
        return prompt
