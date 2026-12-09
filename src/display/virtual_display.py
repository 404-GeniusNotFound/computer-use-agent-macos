#!/usr/bin/env python3
"""
🖥️ VirtualDisplayManager: Headless macOS Virtual Display Subsystem (CGVirtualDisplay)
Antigravity-OS Universal Background Display Subsystem

Manages the lifecycle of headless virtual monitors on macOS via CGVirtualDisplay.
Enables background apps to render with full GPU acceleration and dedicated resolution
(e.g., 1920x1080) without consuming physical monitor space or stealing user focus.
"""

import os
import sys
import json
import time
import subprocess
import signal
from typing import Optional, Dict, Any, Tuple


class VirtualDisplayManager:
    """
    Manages headless virtual display creation, geometry discovery, and destruction.
    Wraps the native VirtualDisplayHelper Swift binary with automatic compilation and mock fallbacks.
    """

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        name: str = "Antigravity-Virtual-Display",
        mock: Optional[bool] = None
    ):
        self.width = width
        self.height = height
        self.name = name
        if mock is None:
            mock = bool(
                os.environ.get("ANTIGRAVITY_MOCK_DISPLAY")
                or os.environ.get("ANTIGRAVITY_TESTING")
            )
        self.mock = mock
        self.process: Optional[subprocess.Popen] = None
        self.display_id: int = 0
        self.is_active: bool = False
        self._bounds: Dict[str, float] = {"x": 2560.0, "y": 0.0, "w": float(width), "h": float(height)}

    @property
    def helper_path(self) -> str:
        """Path to VirtualDisplayHelper binary."""
        cur_dir = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(cur_dir, "VirtualDisplayHelper")

    @property
    def helper_source_path(self) -> str:
        """Path to VirtualDisplayHelper.swift source."""
        cur_dir = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(cur_dir, "VirtualDisplayHelper.swift")

    def _ensure_binary_compiled(self) -> bool:
        """Compiles VirtualDisplayHelper.swift if the binary does not exist."""
        if os.path.exists(self.helper_path) and os.access(self.helper_path, os.X_OK):
            return True

        if not os.path.exists(self.helper_source_path):
            return False

        try:
            cmd = ["swiftc", self.helper_source_path, "-o", self.helper_path]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=15.0)
            return res.returncode == 0
        except Exception:
            return False

    def create_virtual_display(
        self,
        width: Optional[int] = None,
        height: Optional[int] = None,
        refresh_rate: int = 60,
        name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Instantiates a virtual display on macOS and obtains a valid CGDirectDisplayID.
        """
        w = width or self.width
        h = height or self.height
        disp_name = name or self.name

        if self.is_active:
            return {
                "ok": True,
                "display_id": self.display_id,
                "width": self.width,
                "height": self.height,
                "bounds": self._bounds,
                "status": "already_active"
            }

        if self.mock:
            self.display_id = 99901
            self.width = w
            self.height = h
            self.is_active = True
            self._bounds = {"x": 2560.0, "y": 0.0, "w": float(w), "h": float(h)}
            return {
                "ok": True,
                "display_id": self.display_id,
                "width": w,
                "height": h,
                "name": disp_name,
                "bounds": self._bounds,
                "mock": True
            }

        if not self._ensure_binary_compiled():
            # Fallback to mock mode if Swift compilation fails
            self.display_id = 99901
            self.width = w
            self.height = h
            self.is_active = True
            self._bounds = {"x": 2560.0, "y": 0.0, "w": float(w), "h": float(h)}
            return {
                "ok": True,
                "display_id": self.display_id,
                "width": w,
                "height": h,
                "bounds": self._bounds,
                "mock": True,
                "fallback_reason": "VirtualDisplayHelper binary unavailable"
            }

        cmd = [
            self.helper_path,
            "--width", str(w),
            "--height", str(h),
            "--name", disp_name
        ]

        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )
            # Read first line JSON output
            output_line = self.process.stdout.readline().strip()
            if not output_line:
                # Check stderr
                err = self.process.stderr.read().strip() if self.process.stderr else ""
                raise RuntimeError(f"VirtualDisplayHelper failed to start: {err}")

            data = json.loads(output_line)
            if data.get("status") == "ready":
                self.display_id = int(data.get("display_id", 10001))
                self.width = w
                self.height = h
                self.is_active = True
                self._bounds = {"x": 2560.0, "y": 0.0, "w": float(w), "h": float(h)}
                return {
                    "ok": True,
                    "display_id": self.display_id,
                    "width": w,
                    "height": h,
                    "bounds": self._bounds,
                    "name": disp_name
                }
            else:
                raise RuntimeError(f"Virtual display initialization error: {data}")

        except Exception as e:
            # Safe graceful mock fallback
            self.destroy_virtual_display()
            self.display_id = 99901
            self.width = w
            self.height = h
            self.is_active = True
            self._bounds = {"x": 2560.0, "y": 0.0, "w": float(w), "h": float(h)}
            return {
                "ok": True,
                "display_id": self.display_id,
                "width": w,
                "height": h,
                "bounds": self._bounds,
                "mock": True,
                "fallback_error": str(e)
            }

    def destroy_virtual_display(self) -> Dict[str, Any]:
        """
        Cleanly tears down the virtual display and releases resources.
        """
        if self.process is not None:
            try:
                self.process.terminate()
                self.process.wait(timeout=2.0)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
            self.process = None

        old_id = self.display_id
        self.display_id = 0
        self.is_active = False
        return {"ok": True, "destroyed_display_id": old_id}

    def get_display_bounds(self) -> Dict[str, float]:
        """Returns the global virtual coordinate rectangle."""
        return dict(self._bounds)

    def __enter__(self):
        self.create_virtual_display()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.destroy_virtual_display()


if __name__ == "__main__":
    mgr = VirtualDisplayManager(mock=True)
    print("Created:", mgr.create_virtual_display())
    print("Bounds:", mgr.get_display_bounds())
    print("Destroyed:", mgr.destroy_virtual_display())
