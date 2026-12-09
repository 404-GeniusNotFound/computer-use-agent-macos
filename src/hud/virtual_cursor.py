#!/usr/bin/env python3
"""
Virtual Cursor Controller: Native macOS Floating Overlay IPC Driver
Antigravity-OS Universal Actuation Subsystem

Controls the native Swift Cocoa NSPanel virtual cursor overlay (`bin/antigravity_cursor`).
Communicates via bidirectional stdin/stdout JSON pipes.
Supports 60-120 FPS Flash-Hogan minimum-jerk Bézier gliding, click ripples, and reticle pulsing.
"""

import os
import sys
import json
import time
import atexit
import select
import logging
import threading
import subprocess
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List

logger = logging.getLogger("VirtualCursorController")


class VirtualCursorController:
    """
    Python IPC controller managing the native `bin/antigravity_cursor` floating overlay.
    """

    _instance: Optional["VirtualCursorController"] = None
    _instance_lock = threading.Lock()

    def __init__(
        self,
        binary_path: Optional[str] = None,
        auto_start: bool = False,
        auto_compile: bool = True,
        mock: Optional[bool] = None,
    ):
        self.workspace_root = Path(__file__).resolve().parent.parent.parent
        self.binary_path = binary_path or str(self.workspace_root / "bin" / "antigravity_cursor")
        self.auto_compile = auto_compile

        if mock is None:
            mock = bool(
                os.environ.get("ANTIGRAVITY_MOCK_CURSOR")
                or os.environ.get("ANTIGRAVITY_TESTING_MOCK")
            )
        self.mock = mock

        self._process: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._current_pos: Tuple[float, float] = (200.0, 200.0)
        self._is_visible: bool = True
        self._history: List[Dict[str, Any]] = []

        atexit.register(self.stop)

        if auto_start:
            self.start()

    @classmethod
    def get_instance(cls, **kwargs) -> "VirtualCursorController":
        """Access the process-wide VirtualCursorController singleton."""
        with cls._instance_lock:
            if cls._instance is None or not cls._instance.is_running():
                cls._instance = cls(**kwargs)
            return cls._instance

    def _ensure_binary_compiled(self) -> bool:
        """Compiles bin/antigravity_cursor if missing and auto_compile is True."""
        if os.path.exists(self.binary_path) and os.access(self.binary_path, os.X_OK):
            return True

        if not self.auto_compile:
            return False

        build_script = self.workspace_root / "bin" / "build_hud.sh"
        if build_script.exists() and os.access(str(build_script), os.X_OK):
            logger.info("Compiling antigravity_cursor via bin/build_hud.sh...")
            res = subprocess.run([str(build_script)], capture_output=True, text=True)
            return res.returncode == 0 and os.path.exists(self.binary_path)

        # Fallback to direct swiftc compilation
        src_path = self.workspace_root / "src" / "hud" / "VirtualCursorPanel.swift"
        if src_path.exists():
            os.makedirs(os.path.dirname(self.binary_path), exist_ok=True)
            cmd = [
                "swiftc", "-O", "-parse-as-library",
                str(src_path),
                "-o", self.binary_path,
                "-framework", "Cocoa",
                "-framework", "AppKit",
                "-framework", "QuartzCore"
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            return res.returncode == 0 and os.path.exists(self.binary_path)

        return False

    def start(self, timeout: float = 3.0) -> bool:
        """Spawns the native overlay subprocess and performs ping-pong handshake."""
        with self._lock:
            if self.is_running():
                return True

            if self.mock:
                logger.info("VirtualCursorController operating in mock mode.")
                return True

            if not os.path.exists(self.binary_path):
                if not self._ensure_binary_compiled():
                    logger.warning(f"Binary {self.binary_path} not found and compilation failed. Falling back to mock.")
                    self.mock = True
                    return True

            try:
                self._process = subprocess.Popen(
                    [self.binary_path],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                    preexec_fn=os.setsid if hasattr(os, "setsid") else None,
                )
            except Exception as e:
                logger.error(f"Failed to spawn {self.binary_path}: {e}")
                self.mock = True
                return True

        # Perform ping handshake
        ready = self.ping(timeout=timeout)
        if not ready:
            logger.warning("VirtualCursorController handshake timed out. Falling back to mock.")
            self.stop()
            self.mock = True
            return True

        return True

    def is_running(self) -> bool:
        """Returns True if the subprocess is alive (or if mock mode is active)."""
        if self.mock:
            return True
        return self._process is not None and self._process.poll() is None

    def _send_command(self, cmd_dict: Dict[str, Any], wait_reply: bool = True, timeout: float = 1.0) -> Dict[str, Any]:
        """Writes JSON command to stdin and reads response from stdout."""
        if self.mock:
            self._history.append(dict(cmd_dict))
            cmd_name = cmd_dict.get("cmd") or cmd_dict.get("command") or ""
            if cmd_name == "ping":
                return {"ok": True, "pong": True}
            elif cmd_name == "position" or cmd_name == "get_position":
                return {"ok": True, "x": self._current_pos[0], "y": self._current_pos[1]}
            return {"ok": True, "cmd": cmd_name, "mock": True}

        with self._lock:
            if not self.is_running():
                return {"ok": False, "error": "Virtual cursor process not running"}

            try:
                payload = json.dumps(cmd_dict) + "\n"
                assert self._process.stdin is not None
                self._process.stdin.write(payload)
                self._process.stdin.flush()
                self._history.append(dict(cmd_dict))

                if not wait_reply:
                    return {"ok": True}

                # Poll stdout with timeout using select (or readline on pipe)
                rlist, _, _ = select.select([self._process.stdout], [], [], timeout)
                if not rlist:
                    return {"ok": False, "error": "Timeout waiting for overlay response"}

                line = self._process.stdout.readline()
                if not line:
                    return {"ok": False, "error": "EOF from overlay process"}

                return json.loads(line.strip())
            except Exception as e:
                logger.error(f"IPC error: {e}")
                return {"ok": False, "error": str(e)}

    def ping(self, timeout: float = 1.5) -> bool:
        """Verifies process responsiveness."""
        resp = self._send_command({"cmd": "ping"}, wait_reply=True, timeout=timeout)
        return resp.get("pong") is True or resp.get("ok") is True

    def glide_to(
        self,
        x: float,
        y: float,
        duration_ms: float = 180.0,
        from_pos: Optional[Tuple[float, float]] = None,
        cp: Optional[Tuple[float, float]] = None,
        wait: bool = True,
    ) -> bool:
        """
        Smoothly glides the virtual reticle to (x, y) using Flash-Hogan interpolation.
        """
        if not self.is_running():
            self.start()

        cmd: Dict[str, Any] = {
            "cmd": "glide",
            "to": [float(x), float(y)],
            "duration_ms": float(duration_ms),
        }
        if from_pos is not None:
            cmd["from"] = [float(from_pos[0]), float(from_pos[1])]
        if cp is not None:
            cmd["cp"] = [float(cp[0]), float(cp[1])]

        timeout = (duration_ms / 1000.0) + 1.5
        resp = self._send_command(cmd, wait_reply=wait, timeout=timeout)
        if resp.get("ok"):
            self._current_pos = (float(x), float(y))
            return True
        return False

    def click(
        self,
        x: Optional[float] = None,
        y: Optional[float] = None,
        glide: bool = False,
        duration_ms: float = 120.0,
        wait: bool = True,
    ) -> bool:
        """
        Triggers a click animation: reticle contracts to 12px and emits expanding ripple ring.
        If (x, y) are provided, moves or glides to target first.
        """
        if not self.is_running():
            self.start()

        cmd: Dict[str, Any] = {"cmd": "click"}
        if x is not None and y is not None:
            cmd["x"] = float(x)
            cmd["y"] = float(y)
            cmd["glide"] = bool(glide)
            cmd["duration_ms"] = float(duration_ms)

        timeout = ((duration_ms / 1000.0) if glide else 0.0) + 1.5
        resp = self._send_command(cmd, wait_reply=wait, timeout=timeout)
        if resp.get("ok"):
            if x is not None and y is not None:
                self._current_pos = (float(x), float(y))
            return True
        return False

    def pulse(self, wait: bool = True) -> bool:
        """Triggers click ripple pulse at the current position."""
        if not self.is_running():
            self.start()

        resp = self._send_command({"cmd": "pulse"}, wait_reply=wait, timeout=1.0)
        return resp.get("ok") is True

    def hide(self, wait: bool = True) -> bool:
        """Hides the virtual cursor reticle overlay."""
        resp = self._send_command({"cmd": "hide"}, wait_reply=wait, timeout=1.0)
        if resp.get("ok"):
            self._is_visible = False
            return True
        return False

    def show(self, wait: bool = True) -> bool:
        """Shows the virtual cursor reticle overlay."""
        resp = self._send_command({"cmd": "show"}, wait_reply=wait, timeout=1.0)
        if resp.get("ok"):
            self._is_visible = True
            return True
        return False

    def get_position(self) -> Tuple[float, float]:
        """Returns current reticle desktop position."""
        if not self.mock and self.is_running():
            resp = self._send_command({"cmd": "get_position"}, wait_reply=True, timeout=0.5)
            if resp.get("ok") and "x" in resp and "y" in resp:
                self._current_pos = (float(resp["x"]), float(resp["y"]))
        return self._current_pos

    def stop(self, timeout: float = 2.0) -> bool:
        """Stops the overlay subprocess cleanly."""
        with self._lock:
            if self._process is None:
                return True

            try:
                if self._process.stdin and not self._process.stdin.closed:
                    try:
                        self._process.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                        self._process.stdin.flush()
                    except Exception:
                        pass
                self._process.wait(timeout=timeout)
            except Exception:
                try:
                    self._process.terminate()
                    self._process.wait(timeout=1.0)
                except Exception:
                    self._process.kill()
            finally:
                if self._process is not None:
                    for pipe in (self._process.stdin, self._process.stdout, self._process.stderr):
                        if pipe is not None and not pipe.closed:
                            try:
                                pipe.close()
                            except Exception:
                                pass
                self._process = None

            return True

    def __enter__(self) -> "VirtualCursorController":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()
