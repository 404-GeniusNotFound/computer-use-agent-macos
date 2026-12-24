#!/usr/bin/env python3
"""
🌐 CDPActuator: Virtual Chromium Input & Cursor Actuator via Chrome DevTools Protocol (CDP)
Antigravity-OS Universal Actuation Subsystem

Controls Chromium browser instances over WebSocket (default port 9222) using:
  - Input.dispatchMouseEvent (move, click, drag, bezier strokes with Flash-Hogan biological easing)
  - Input.dispatchKeyEvent (typing, keystrokes, modifiers)
  - Input.insertText

Guarantees ZERO physical hardware cursor movement or macOS desktop interference.
All actions route directly into the Chromium rendering pipeline at the viewport level.
"""

import sys
import os
import time
import json
import math
import random
import urllib.request
import urllib.error
from typing import Optional, Dict, Any, Tuple, List, Union

# Candidate import roots for Antigravity-OS
CANDIDATE_ROOTS = [
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..")),
    os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
]
for root in CANDIDATE_ROOTS:
    if os.path.exists(root) and root not in sys.path:
        sys.path.insert(0, root)

try:
    from perception.chrome_cdp import MinimalWebSocketClient
except ImportError:
    MinimalWebSocketClient = None


# Speed Profiles for Flash-Hogan biological and machine virtual actuation
CDP_SPEED_PROFILES = {
    "instant": {
        "name": "instant",
        "step_delay_ms": 0.0,
        "apply_curvature": False,
        "apply_flash_hogan": False,
    },
    "fast": {
        "name": "fast",
        "step_delay_ms": 3.0,
        "apply_curvature": False,
        "apply_flash_hogan": True,
    },
    "human": {
        "name": "human",
        "step_delay_ms": 8.0,
        "apply_curvature": True,
        "apply_flash_hogan": True,
    },
    "slow_sketch": {
        "name": "slow_sketch",
        "step_delay_ms": 30.0,
        "apply_curvature": True,
        "apply_flash_hogan": True,
    }
}

# Mouse Button Mapping for CDP
BUTTON_MAP = {
    "left": {"button": "left", "buttons": 1},
    "right": {"button": "right", "buttons": 2},
    "middle": {"button": "middle", "buttons": 4},
    "none": {"button": "none", "buttons": 0},
    "back": {"button": "back", "buttons": 8},
    "forward": {"button": "forward", "buttons": 16},
}


def flash_hogan_minimum_jerk(tau: float) -> float:
    """
    Flash-Hogan (1985) Minimum-Jerk trajectory polynomial:
        s(tau) = 10*tau^3 - 15*tau^4 + 6*tau^5 for tau in [0, 1].
    Guarantees zero initial and terminal velocity (s`=0) and acceleration (s``=0),
    minimizing integral of squared jerk across the movement duration.
    """
    tau = max(0.0, min(1.0, float(tau)))
    return 10.0 * (tau ** 3) - 15.0 * (tau ** 4) + 6.0 * (tau ** 5)


def interpolate_quadratic_bezier(
    p0: Union[Tuple[float, float], List[float]],
    p1: Union[Tuple[float, float], List[float]],
    p2: Union[Tuple[float, float], List[float]],
    s: float
) -> Tuple[float, float]:
    """
    Evaluates quadratic Bézier curve at parameter s in [0, 1]:
        B(s) = (1 - s)^2 * p0 + 2 * (1 - s) * s * p1 + s^2 * p2
    """
    s = max(0.0, min(1.0, float(s)))
    omt = 1.0 - s
    x = omt * omt * float(p0[0]) + 2.0 * omt * s * float(p1[0]) + s * s * float(p2[0])
    y = omt * omt * float(p0[1]) + 2.0 * omt * s * float(p1[1]) + s * s * float(p2[1])
    return (round(x, 2), round(y, 2))


def compute_bezier_curvature(
    p0: Union[Tuple[float, float], List[float]],
    p1: Union[Tuple[float, float], List[float]],
    p2: Union[Tuple[float, float], List[float]],
    s: float
) -> float:
    """
    Computes exact geometric curvature kappa(s) of quadratic Bézier curve at parameter s in [0, 1].
        kappa(s) = |x`(s)*y``(s) - y`(s)*x``(s)| / (x`(s)^2 + y`(s)^2 + 1e-6)^(3/2)
    """
    p0_x, p0_y = float(p0[0]), float(p0[1])
    p1_x, p1_y = float(p1[0]), float(p1[1])
    p2_x, p2_y = float(p2[0]), float(p2[1])

    omt = 1.0 - s
    dx = 2.0 * (omt * (p1_x - p0_x) + s * (p2_x - p1_x))
    dy = 2.0 * (omt * (p1_y - p0_y) + s * (p2_y - p1_y))

    ddx = 2.0 * (p2_x - 2.0 * p1_x + p0_x)
    ddy = 2.0 * (p2_y - 2.0 * p1_y + p0_y)

    speed_sq = dx * dx + dy * dy
    if speed_sq < 1e-6:
        return 0.0

    numerator = abs(dx * ddy - dy * ddx)
    denominator = speed_sq ** 1.5
    return float(numerator / (denominator + 1e-9))


class CDPActuator:
    """
    Virtual cursor and input actuator over Chrome DevTools Protocol (CDP) WebSocket port 9222.
    Dispatches mouse movements, clicks, drags, biological Bézier curves, and keystrokes
    entirely within the Chromium viewport without touching host operating system cursor.
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 9222,
        tab_id: Optional[str] = None,
        target_id: Optional[str] = None,
        timeout: float = 3.0,
        mock: Optional[bool] = None,
    ):
        self.host = host
        self.port = port
        self.tab_id = tab_id or target_id
        self.timeout = timeout
        if mock is None:
            mock = bool(
                os.environ.get("ANTIGRAVITY_MOCK_CDP")
                or os.environ.get("ANTIGRAVITY_TESTING")
            )
        self.mock = mock
        self._ws = None
        self._call_counter = 1000
        self.last_pos: Tuple[float, float] = (0.0, 0.0)
        self.dispatched_events: List[Dict[str, Any]] = []

    @property
    def ws_url(self) -> Optional[str]:
        """Returns the active WebSocket URL for the connected target."""
        return getattr(self._ws, "url", None) if self._ws is not None else None

    def evaluate(self, expression: str, return_by_value: bool = True) -> Any:
        """Evaluates a JavaScript expression in the active page context."""
        res = self.send_command("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": return_by_value
        })
        val = res.get("result", {}).get("value")
        if val is None and self.mock:
            return f"mock_eval({expression})"
        return val

    def evaluate_javascript(
        self,
        expression: str,
        target_id: Optional[str] = None,
        return_by_value: bool = True
    ) -> Any:
        """
        Evaluates a JavaScript expression in the Chromium page context.
        Delegates to evaluate(expression, return_by_value=return_by_value)
        and handles target_id connection if specified.
        """
        if target_id is not None and target_id != self.tab_id:
            self.tab_id = target_id
            if self._ws is not None:
                self.close()
                self.connect(force=True)
        return self.evaluate(expression, return_by_value=return_by_value)

    def evaluate_js(
        self,
        expression: str,
        target_id: Optional[str] = None,
        return_by_value: bool = True
    ) -> Any:
        """Alias for evaluate_javascript."""
        return self.evaluate_javascript(expression, target_id=target_id, return_by_value=return_by_value)

    def eval_js(
        self,
        expression: str,
        target_id: Optional[str] = None,
        return_by_value: bool = True
    ) -> Any:
        """Alias for evaluate_javascript."""
        return self.evaluate_javascript(expression, target_id=target_id, return_by_value=return_by_value)

    def execute_javascript(
        self,
        expression: str,
        target_id: Optional[str] = None,
        return_by_value: bool = True
    ) -> Any:
        """Alias for evaluate_javascript."""
        return self.evaluate_javascript(expression, target_id=target_id, return_by_value=return_by_value)

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def is_available(self) -> bool:
        """Returns True if the CDP HTTP inspection endpoint is reachable."""
        if self.mock:
            return True
        for h in (self.host, "[::1]", "localhost", "127.0.0.1"):
            try:
                url = f"http://{h}:{self.port}/json/version"
                req = urllib.request.Request(url, headers={"User-Agent": "CDPActuator"})
                with urllib.request.urlopen(req, timeout=min(1.0, self.timeout)) as resp:
                    if resp.status == 200:
                        self.host = h
                        return True
            except Exception:
                continue
        return False

    def get_targets(self) -> List[Dict[str, Any]]:
        """Fetch list of active page targets from the CDP endpoint."""
        if self.mock:
            return [{
                "id": "mock-page-01",
                "type": "page",
                "title": "Mock Target",
                "webSocketDebuggerUrl": f"ws://{self.host}:{self.port}/devtools/page/mock-page-01"
            }]
        hosts_to_try = [self.host]
        if self.host in ("localhost", "127.0.0.1"):
            hosts_to_try.extend(["[::1]", "127.0.0.1", "localhost"])
        last_err = None
        for h in dict.fromkeys(hosts_to_try):
            try:
                url = f"http://{h}:{self.port}/json/list"
                req = urllib.request.Request(url, headers={"User-Agent": "CDPActuator"})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    self.host = h
                    return [t for t in data if t.get("type") == "page"]
            except Exception as e:
                last_err = e
                continue
        raise ConnectionError(
            f"Failed to query CDP targets on {self.host}:{self.port}: {last_err}. "
            "Ensure Google Chrome is launched with --remote-debugging-port=9222."
        ) from last_err

    def connect(self, force: bool = False):
        """Establish persistent WebSocket connection to the chosen target tab."""
        if self.mock:
            return
        if self._ws is not None and not force:
            return

        targets = self.get_targets()
        if not targets:
            raise RuntimeError(
                f"No active CDP page targets found on {self.host}:{self.port}. "
                "Ensure Chrome is running with remote debugging enabled."
            )

        target = None
        if self.tab_id:
            for t in targets:
                if t.get("id") == self.tab_id or self.tab_id in t.get("webSocketDebuggerUrl", ""):
                    target = t
                    break
        if not target:
            target = targets[0]

        ws_url = target.get("webSocketDebuggerUrl")
        if not ws_url:
            raise RuntimeError("Selected CDP page target lacks webSocketDebuggerUrl")

        if MinimalWebSocketClient is None:
            raise ImportError("MinimalWebSocketClient is required but could not be imported")

        self._ws = MinimalWebSocketClient(ws_url, timeout=self.timeout)
        self._ws.connect()

    def close(self):
        """Closes any active WebSocket connection."""
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                pass
            self._ws = None

    def send_command(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Dispatches an arbitrary CDP JSON-RPC command and waits for response.
        If mock mode is active, stores the command in dispatched_events.
        """
        self._call_counter += 1
        call_id = self._call_counter
        payload = {
            "id": call_id,
            "method": method,
            "params": params or {}
        }

        if self.mock:
            self.dispatched_events.append(payload)
            return {"id": call_id, "result": {}}

        if self._ws is None:
            self.connect()

        effective_timeout = timeout or self.timeout
        self._ws.send_text(json.dumps(payload))

        start_t = time.time()
        while time.time() - start_t < effective_timeout:
            raw_msg = self._ws.recv_text()
            msg = json.loads(raw_msg)
            if msg.get("id") == call_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP Error ({method}): {msg['error']}")
                return msg.get("result", {})

        raise TimeoutError(f"Timed out waiting for CDP {method} response (call_id={call_id})")

    def _get_button_props(self, button_name: str) -> Tuple[str, int]:
        """Maps friendly button names to CDP button string and bitmask."""
        cfg = BUTTON_MAP.get(button_name.lower(), BUTTON_MAP["left"])
        return cfg["button"], cfg["buttons"]

    # =========================================================================
    # CORE MOUSE ACTUATION (Input.dispatchMouseEvent)
    # =========================================================================

    def move(self, x: float, y: float) -> Dict[str, Any]:
        """
        Dispatches Input.dispatchMouseEvent (mouseMoved) to viewport coordinates (x, y).
        """
        x_val, y_val = float(x), float(y)
        params = {
            "type": "mouseMoved",
            "x": x_val,
            "y": y_val,
            "button": "none",
            "buttons": 0,
            "pointerType": "mouse"
        }
        res = self.send_command("Input.dispatchMouseEvent", params)
        self.last_pos = (x_val, y_val)
        return {"ok": True, "action": "move", "x": x_val, "y": y_val, "cdp_result": res}

    def mouse_down(
        self,
        x: Optional[float] = None,
        y: Optional[float] = None,
        button: str = "left",
        click_count: int = 1
    ) -> Dict[str, Any]:
        """Presses mouse button at (x, y) or current position."""
        if x is not None and y is not None:
            if self.last_pos != (float(x), float(y)):
                self.move(x, y)
        curr_x, curr_y = self.last_pos
        btn_str, btn_mask = self._get_button_props(button)

        params = {
            "type": "mousePressed",
            "x": curr_x,
            "y": curr_y,
            "button": btn_str,
            "buttons": btn_mask,
            "clickCount": int(click_count),
            "pointerType": "mouse"
        }
        res = self.send_command("Input.dispatchMouseEvent", params)
        return {"ok": True, "action": "mouse_down", "x": curr_x, "y": curr_y, "cdp_result": res}

    def mouse_up(
        self,
        x: Optional[float] = None,
        y: Optional[float] = None,
        button: str = "left",
        click_count: int = 1
    ) -> Dict[str, Any]:
        """Releases mouse button at (x, y) or current position."""
        if x is not None and y is not None:
            if self.last_pos != (float(x), float(y)):
                self.move(x, y)
        curr_x, curr_y = self.last_pos
        btn_str, btn_mask = self._get_button_props(button)

        params = {
            "type": "mouseReleased",
            "x": curr_x,
            "y": curr_y,
            "button": btn_str,
            "buttons": btn_mask,
            "clickCount": int(click_count),
            "pointerType": "mouse"
        }
        res = self.send_command("Input.dispatchMouseEvent", params)
        return {"ok": True, "action": "mouse_up", "x": curr_x, "y": curr_y, "cdp_result": res}

    def click(
        self,
        x: float,
        y: float,
        button: str = "left",
        click_count: int = 1,
        delay_ms: float = 40.0
    ) -> Dict[str, Any]:
        """
        Dispatches complete virtual click sequence:
          1. Input.dispatchMouseEvent: mouseMoved -> (x, y)
          2. Input.dispatchMouseEvent: mousePressed -> (x, y)
          3. Optional dwell delay (delay_ms)
          4. Input.dispatchMouseEvent: mouseReleased -> (x, y)
        """
        t0 = time.perf_counter()
        self.move(x, y)
        self.mouse_down(x, y, button=button, click_count=click_count)
        if delay_ms > 0 and not self.mock:
            time.sleep(delay_ms / 1000.0)
        self.mouse_up(x, y, button=button, click_count=click_count)
        elapsed = (time.perf_counter() - t0) * 1000.0

        return {
            "ok": True,
            "action": "click",
            "x": float(x),
            "y": float(y),
            "button": button,
            "click_count": click_count,
            "elapsed_ms": round(elapsed, 2)
        }

    def double_click(
        self,
        x: float,
        y: float,
        button: str = "left",
        delay_ms: float = 40.0
    ) -> Dict[str, Any]:
        """Executes double click with clickCount 1 followed by clickCount 2."""
        t0 = time.perf_counter()
        self.click(x, y, button=button, click_count=1, delay_ms=delay_ms)
        if delay_ms > 0 and not self.mock:
            time.sleep(delay_ms / 1000.0)
        self.click(x, y, button=button, click_count=2, delay_ms=delay_ms)
        elapsed = (time.perf_counter() - t0) * 1000.0
        return {
            "ok": True,
            "action": "double_click",
            "x": float(x),
            "y": float(y),
            "button": button,
            "elapsed_ms": round(elapsed, 2)
        }

    def right_click(
        self,
        x: float,
        y: float,
        delay_ms: float = 40.0
    ) -> Dict[str, Any]:
        """Executes virtual right click."""
        return self.click(x, y, button="right", click_count=1, delay_ms=delay_ms)

    def drag(
        self,
        start_x: float,
        start_y: float,
        end_x: float,
        end_y: float,
        steps: int = 20,
        delay_ms: float = 5.0,
        button: str = "left",
        speed_mode: str = "instant"
    ) -> Dict[str, Any]:
        """
        Executes virtual drag from (start_x, start_y) to (end_x, end_y).
        Uses Flash-Hogan biological easing polynomial if speed_mode is human or slow_sketch.
        """
        t0 = time.perf_counter()
        steps = max(1, int(steps))
        mode = speed_mode.lower() if speed_mode else "instant"
        btn_str, btn_mask = self._get_button_props(button)

        # Move to start and press down
        self.move(start_x, start_y)
        self.mouse_down(start_x, start_y, button=button, click_count=1)

        step_delay_sec = (delay_ms / 1000.0) if delay_ms > 0 else 0.0
        if mode in CDP_SPEED_PROFILES and delay_ms <= 0:
            step_delay_sec = CDP_SPEED_PROFILES[mode]["step_delay_ms"] / 1000.0

        for i in range(1, steps + 1):
            tau = float(i) / float(steps)
            if mode in ("human", "slow_sketch"):
                s = flash_hogan_minimum_jerk(tau)
            else:
                s = tau

            curr_x = round(float(start_x) + (float(end_x) - float(start_x)) * s, 2)
            curr_y = round(float(start_y) + (float(end_y) - float(start_y)) * s, 2)

            drag_params = {
                "type": "mouseMoved",
                "x": curr_x,
                "y": curr_y,
                "button": btn_str,
                "buttons": btn_mask,
                "pointerType": "mouse"
            }
            self.send_command("Input.dispatchMouseEvent", drag_params)
            self.last_pos = (curr_x, curr_y)

            if step_delay_sec > 0 and not self.mock:
                time.sleep(step_delay_sec)

        # Release mouse at destination
        self.mouse_up(end_x, end_y, button=button, click_count=1)
        elapsed = (time.perf_counter() - t0) * 1000.0

        return {
            "ok": True,
            "action": "drag",
            "start": (float(start_x), float(start_y)),
            "end": (float(end_x), float(end_y)),
            "steps": steps,
            "speed_mode": mode,
            "elapsed_ms": round(elapsed, 2)
        }

    def stroke_bezier(
        self,
        p0: Union[Tuple[float, float], List[float]],
        p1: Union[Tuple[float, float], List[float]],
        p2: Union[Tuple[float, float], List[float]],
        steps: int = 30,
        speed_mode: str = "human",
        delay_ms: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Executes a biologically smooth quadratic Bézier stroke from p0 via control point p1 to p2.
        Uses Flash-Hogan minimum-jerk easing:
            s(tau) = 10*tau^3 - 15*tau^4 + 6*tau^5
        and adapts step timing using Viviani`s Two-Thirds Power Law curvature deceleration.
        """
        t0 = time.perf_counter()
        steps = max(1, int(steps))
        mode = speed_mode.lower() if speed_mode else "human"
        profile = CDP_SPEED_PROFILES.get(mode, CDP_SPEED_PROFILES["human"])

        base_delay_sec = (delay_ms / 1000.0) if delay_ms is not None else (profile["step_delay_ms"] / 1000.0)
        apply_curvature = profile.get("apply_curvature", False)
        apply_flash_hogan = profile.get("apply_flash_hogan", True)

        p0_x, p0_y = float(p0[0]), float(p0[1])
        p2_x, p2_y = float(p2[0]), float(p2[1])
        chord_len = math.hypot(p2_x - p0_x, p2_y - p0_y) + 1.0

        # Move to start and press down
        self.move(p0_x, p0_y)
        self.mouse_down(p0_x, p0_y, button="left", click_count=1)

        trajectory = [(p0_x, p0_y)]

        for i in range(1, steps + 1):
            tau = float(i) / float(steps)
            s = flash_hogan_minimum_jerk(tau) if apply_flash_hogan else tau
            curr_x, curr_y = interpolate_quadratic_bezier(p0, p1, p2, s)
            trajectory.append((curr_x, curr_y))

            params = {
                "type": "mouseMoved",
                "x": curr_x,
                "y": curr_y,
                "button": "left",
                "buttons": 1,
                "pointerType": "mouse"
            }
            self.send_command("Input.dispatchMouseEvent", params)
            self.last_pos = (curr_x, curr_y)

            # Step delay with curvature scaling
            if base_delay_sec > 0:
                step_sec = base_delay_sec
                if apply_curvature:
                    kappa = compute_bezier_curvature(p0, p1, p2, s)
                    dimless_kappa = kappa * chord_len
                    # Viviani factor: v proportional to kappa^(-1/3) => dt proportional to (1+kappa)^(1/3)
                    viviani_factor = (1.0 + min(8.0, dimless_kappa)) ** (1.0 / 3.0)
                    step_sec *= viviani_factor

                if not self.mock:
                    time.sleep(step_sec)

        # Release at end point
        self.mouse_up(p2_x, p2_y, button="left", click_count=1)
        elapsed = (time.perf_counter() - t0) * 1000.0

        return {
            "ok": True,
            "action": "stroke_bezier",
            "p0": [p0_x, p0_y],
            "p1": [float(p1[0]), float(p1[1])],
            "p2": [p2_x, p2_y],
            "steps": steps,
            "speed_mode": mode,
            "elapsed_ms": round(elapsed, 2),
            "points_count": len(trajectory)
        }

    def scroll(
        self,
        x: float = 0.0,
        y: float = 0.0,
        delta_x: float = 0.0,
        delta_y: float = 0.0
    ) -> Dict[str, Any]:
        """Dispatches Input.dispatchMouseEvent with type="mouseWheel"."""
        curr_x = float(x) if x != 0.0 or y != 0.0 else self.last_pos[0]
        curr_y = float(y) if x != 0.0 or y != 0.0 else self.last_pos[1]

        params = {
            "type": "mouseWheel",
            "x": curr_x,
            "y": curr_y,
            "deltaX": float(delta_x),
            "deltaY": float(delta_y),
            "pointerType": "mouse"
        }
        res = self.send_command("Input.dispatchMouseEvent", params)
        return {
            "ok": True,
            "action": "scroll",
            "x": curr_x,
            "y": curr_y,
            "delta_x": delta_x,
            "delta_y": delta_y,
            "cdp_result": res
        }

    # =========================================================================
    # CORE KEYBOARD ACTUATION (Input.dispatchKeyEvent)
    # =========================================================================

    def type_text(self, text: str, delay_ms: float = 10.0) -> Dict[str, Any]:
        """
        Dispatches virtual keystrokes via Input.dispatchKeyEvent directly into Chromium.
        Each character generates a keyDown followed by keyUp event with correct text values.
        """
        if not text:
            return {"ok": True, "action": "type_text", "characters": 0}

        t0 = time.perf_counter()
        typed_count = 0
        step_delay_sec = (delay_ms / 1000.0) if delay_ms > 0 else 0.0

        for ch in text:
            if ch in ("\n", "\r"):
                key_name = "Enter"
                code_name = "Enter"
                text_val = "\r"
                vk = 13
            elif ch == "\t":
                key_name = "Tab"
                code_name = "Tab"
                text_val = "\t"
                vk = 9
            elif ch == "\b":
                key_name = "Backspace"
                code_name = "Backspace"
                text_val = ""
                vk = 8
            else:
                key_name = ch
                code_name = f"Key{ch.upper()}" if ch.isalpha() else ""
                text_val = ch
                vk = ord(ch.upper()) if ch.isalnum() else 0

            down_params = {
                "type": "keyDown",
                "text": text_val,
                "unmodifiedText": text_val,
                "key": key_name
            }
            if code_name:
                down_params["code"] = code_name
            if vk:
                down_params["windowsVirtualKeyCode"] = vk
                down_params["nativeVirtualKeyCode"] = vk

            self.send_command("Input.dispatchKeyEvent", down_params)

            up_params = {
                "type": "keyUp",
                "key": key_name
            }
            if code_name:
                up_params["code"] = code_name
            if vk:
                up_params["windowsVirtualKeyCode"] = vk
                up_params["nativeVirtualKeyCode"] = vk

            self.send_command("Input.dispatchKeyEvent", up_params)
            typed_count += 1

            if step_delay_sec > 0 and not self.mock:
                time.sleep(step_delay_sec)

        elapsed = (time.perf_counter() - t0) * 1000.0
        return {
            "ok": True,
            "action": "type_text",
            "characters": typed_count,
            "elapsed_ms": round(elapsed, 2)
        }

    def key_press(self, key: str, modifiers: int = 0) -> Dict[str, Any]:
        """
        Dispatches a specific named virtual key (e.g., "Enter", "Escape", "Tab", "ArrowDown").
        Modifiers bitmask: Alt=1, Ctrl=2, Meta/Cmd=4, Shift=8.
        """
        down_params = {
            "type": "keyDown",
            "key": key,
            "modifiers": modifiers
        }
        up_params = {
            "type": "keyUp",
            "key": key,
            "modifiers": modifiers
        }
        self.send_command("Input.dispatchKeyEvent", down_params)
        self.send_command("Input.dispatchKeyEvent", up_params)
        return {"ok": True, "action": "key_press", "key": key, "modifiers": modifiers}

    def insert_text(self, text: str) -> Dict[str, Any]:
        """Convenience method using Input.insertText for fast direct text insertion."""
        res = self.send_command("Input.insertText", {"text": text})
        return {"ok": True, "action": "insert_text", "length": len(text), "cdp_result": res}

    def batch_actions(
        self,
        actions: List[Dict[str, Any]],
        stop_on_error: bool = False
    ) -> Dict[str, Any]:
        """
        Executes a sequence of virtual browser actions over the active CDP session
        with aggregated timing, per-action results, and error reporting.

        Supported action types:
          - click: {"x", "y", "button", "click_count", "delay_ms"}
          - move: {"x", "y"}
          - drag: {"start_x", "start_y", "end_x", "end_y", "steps", "delay_ms", "button", "speed_mode"}
          - bezier: {"p0", "p1", "p2", "steps", "speed_mode", "delay_ms"}
          - type: {"text", "delay_ms"}
          - double_click: {"x", "y", "button", "delay_ms"}
          - right_click: {"x", "y", "delay_ms"}
          - scroll: {"x", "y", "delta_x", "delta_y"}
          - eval_js: {"code" | "expression"}
          - sleep / delay: {"delay_ms" | "ms" | "duration_ms" | "duration" | "seconds"}
        """
        t0 = time.perf_counter()
        results: List[Dict[str, Any]] = []
        errors: List[Dict[str, Any]] = []

        for idx, act in enumerate(actions):
            act_t0 = time.perf_counter()
            action_type = str(act.get("action") or act.get("type") or "").lower().strip()
            try:
                if action_type == "click":
                    res = self.click(
                        float(act.get("x", self.last_pos[0])),
                        float(act.get("y", self.last_pos[1])),
                        button=str(act.get("button", "left")),
                        click_count=int(act.get("click_count", 1)),
                        delay_ms=float(act.get("delay_ms", 40.0))
                    )
                elif action_type == "move":
                    if "x" not in act or "y" not in act:
                        raise ValueError("Action 'move' requires 'x' and 'y' coordinates")
                    res = self.move(float(act["x"]), float(act["y"]))
                elif action_type == "double_click":
                    res = self.double_click(
                        float(act.get("x", self.last_pos[0])),
                        float(act.get("y", self.last_pos[1])),
                        button=str(act.get("button", "left")),
                        delay_ms=float(act.get("delay_ms", 40.0))
                    )
                elif action_type == "right_click":
                    res = self.right_click(
                        float(act.get("x", self.last_pos[0])),
                        float(act.get("y", self.last_pos[1])),
                        delay_ms=float(act.get("delay_ms", 40.0))
                    )
                elif action_type == "drag":
                    sx = float(act.get("start_x", act.get("x", self.last_pos[0])))
                    sy = float(act.get("start_y", act.get("y", self.last_pos[1])))
                    ex = float(act.get("end_x", sx))
                    ey = float(act.get("end_y", sy))
                    steps = int(act.get("steps", 20))
                    delay_ms = float(act.get("delay_ms", 5.0))
                    button = str(act.get("button", "left"))
                    speed_mode = str(act.get("speed_mode", "instant"))
                    res = self.drag(sx, sy, ex, ey, steps=steps, delay_ms=delay_ms, button=button, speed_mode=speed_mode)
                elif action_type == "bezier":
                    p0 = act.get("p0", list(self.last_pos))
                    p1 = act.get("p1", list(self.last_pos))
                    p2 = act.get("p2", list(self.last_pos))
                    steps = int(act.get("steps", 30))
                    speed_mode = str(act.get("speed_mode", "human"))
                    delay_ms = float(act["delay_ms"]) if act.get("delay_ms") is not None else None
                    res = self.stroke_bezier(p0, p1, p2, steps=steps, speed_mode=speed_mode, delay_ms=delay_ms)
                elif action_type == "type":
                    text = str(act.get("text", ""))
                    delay_ms = float(act.get("delay_ms", 10.0))
                    res = self.type_text(text, delay_ms=delay_ms)
                elif action_type == "scroll":
                    x = float(act.get("x", self.last_pos[0]))
                    y = float(act.get("y", self.last_pos[1]))
                    dx = float(act.get("delta_x", 0.0))
                    dy = float(act.get("delta_y", 0.0))
                    res = self.scroll(x=x, y=y, delta_x=dx, delta_y=dy)
                elif action_type == "eval_js":
                    code = act.get("code") or act.get("expression")
                    if not code:
                        raise ValueError("Action 'eval_js' requires 'code' or 'expression'")
                    val = self.evaluate(code)
                    res = {"ok": True, "action": "eval_js", "result": val}
                elif action_type in ("sleep", "delay"):
                    delay_ms = act.get("delay_ms")
                    if delay_ms is None:
                        if "ms" in act:
                            delay_ms = act["ms"]
                        elif "duration_ms" in act:
                            delay_ms = act["duration_ms"]
                        elif "seconds" in act:
                            delay_ms = float(act["seconds"]) * 1000.0
                        elif "duration" in act:
                            d = float(act["duration"])
                            delay_ms = d * 1000.0 if d < 50.0 else d
                        else:
                            delay_ms = 0.0
                    delay_sec = max(0.0, float(delay_ms) / 1000.0)
                    if delay_sec > 0.0 and not self.mock:
                        time.sleep(delay_sec)
                    res = {"ok": True, "action": action_type, "delay_ms": float(delay_ms)}
                elif action_type in ("key_press", "key"):
                    key = str(act.get("key", ""))
                    modifiers = int(act.get("modifiers", 0))
                    res = self.key_press(key, modifiers=modifiers)
                elif action_type in ("insert_text", "insert"):
                    text = str(act.get("text", ""))
                    res = self.insert_text(text)
                else:
                    raise ValueError(f"Unknown batch action type: '{action_type}'")

                elapsed_act = (time.perf_counter() - act_t0) * 1000.0
                if isinstance(res, dict) and "elapsed_ms" not in res:
                    res["elapsed_ms"] = round(elapsed_act, 2)
                res["index"] = idx
                results.append(res)

            except Exception as e:
                elapsed_act = (time.perf_counter() - act_t0) * 1000.0
                err_dict = {
                    "ok": False,
                    "action": action_type,
                    "index": idx,
                    "error": str(e),
                    "elapsed_ms": round(elapsed_act, 2)
                }
                results.append(err_dict)
                errors.append(err_dict)
                if stop_on_error:
                    break

        total_elapsed = (time.perf_counter() - t0) * 1000.0
        succeeded = sum(1 for r in results if r.get("ok"))
        failed = len(errors)

        return {
            "ok": (failed == 0),
            "count": len(results),
            "total_actions": len(actions),
            "succeeded": succeeded,
            "failed": failed,
            "elapsed_ms": round(total_elapsed, 2),
            "results": results,
            "errors": errors
        }

    def execute_batch(self, actions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Executes a list of virtual actions sequentially (delegates to batch_actions)."""
        return self.batch_actions(actions)
