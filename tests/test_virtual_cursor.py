#!/usr/bin/env python3
"""
Unit & Integration Tests for Native macOS Virtual Cursor Overlay & Controller
Antigravity-OS Universal Actuation Subsystem
"""

import os
import sys
import time
import unittest
import subprocess
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.hud.virtual_cursor import VirtualCursorController
from src.actuation.fast_actuator import FastActuator, FastActuatorDaemon, FastActuatorClient


class TestVirtualCursorBinary(unittest.TestCase):
    """Validates compilation and CLI flags of the native Swift binary."""

    @classmethod
    def setUpClass(cls):
        cls.bin_path = PROJECT_ROOT / "bin" / "antigravity_cursor"
        if not cls.bin_path.exists():
            build_script = PROJECT_ROOT / "bin" / "build_hud.sh"
            res = subprocess.run([str(build_script)], capture_output=True, text=True)
            assert res.returncode == 0, f"build_hud.sh failed: {res.stderr}"

    def test_binary_exists_and_executable(self):
        self.assertTrue(self.bin_path.exists(), f"{self.bin_path} does not exist")
        self.assertTrue(os.access(str(self.bin_path), os.X_OK), f"{self.bin_path} is not executable")

    def test_swift_self_tests(self):
        res = subprocess.run([str(self.bin_path), "--test"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"--test failed: {res.stdout}")
        self.assertIn("All VirtualCursorPanel self-tests passed successfully!", res.stdout)

    def test_swift_benchmark(self):
        res = subprocess.run([str(self.bin_path), "--benchmark"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"--benchmark failed: {res.stdout}")
        self.assertIn("Benchmark complete", res.stdout)


class TestVirtualCursorController(unittest.TestCase):
    """Validates the Python IPC VirtualCursorController lifecycle and protocol."""

    def setUp(self):
        self.ctrl = VirtualCursorController(auto_start=False)

    def tearDown(self):
        if self.ctrl.is_running():
            self.ctrl.stop()

    def test_subprocess_lifecycle(self):
        self.assertFalse(self.ctrl.is_running())
        started = self.ctrl.start(timeout=2.0)
        self.assertTrue(started)
        self.assertTrue(self.ctrl.is_running())

        # Ping
        self.assertTrue(self.ctrl.ping())

        # Stop
        stopped = self.ctrl.stop()
        self.assertTrue(stopped)
        self.assertFalse(self.ctrl.is_running())

    def test_context_manager(self):
        with VirtualCursorController() as vc:
            self.assertTrue(vc.is_running())
            self.assertTrue(vc.ping())
        self.assertFalse(vc.is_running())

    def test_ipc_commands(self):
        self.ctrl.start()

        # Glide
        glide_ok = self.ctrl.glide_to(550.0, 350.0, duration_ms=60.0)
        self.assertTrue(glide_ok)

        # Get Position
        pos = self.ctrl.get_position()
        self.assertAlmostEqual(pos[0], 550.0, delta=5.0)
        self.assertAlmostEqual(pos[1], 350.0, delta=5.0)

        # Click
        click_ok = self.ctrl.click(550.0, 350.0)
        self.assertTrue(click_ok)

        # Pulse
        pulse_ok = self.ctrl.pulse()
        self.assertTrue(pulse_ok)

        # Hide & Show
        self.assertTrue(self.ctrl.hide())
        self.assertFalse(self.ctrl._is_visible)
        self.assertTrue(self.ctrl.show())
        self.assertTrue(self.ctrl._is_visible)

    def test_mock_controller_fallback(self):
        mock_ctrl = VirtualCursorController(mock=True)
        self.assertTrue(mock_ctrl.start())
        self.assertTrue(mock_ctrl.is_running())
        self.assertTrue(mock_ctrl.ping())
        self.assertTrue(mock_ctrl.glide_to(100, 200))
        self.assertEqual(mock_ctrl.get_position(), (100.0, 200.0))
        self.assertTrue(mock_ctrl.click(100, 200))
        self.assertTrue(mock_ctrl.pulse())
        self.assertTrue(mock_ctrl.hide())
        self.assertTrue(mock_ctrl.show())
        self.assertTrue(mock_ctrl.stop())


class TestFastActuatorVirtualCursorIntegration(unittest.TestCase):
    """Validates FastActuator integration with virtual_cursor=True."""

    def setUp(self):
        self.mock_vc = VirtualCursorController(mock=True)
        self.actuator = FastActuator(
            mock=True,
            virtual_cursor=True,
            virtual_cursor_controller=self.mock_vc
        )

    def test_actuator_virtual_cursor_initialization(self):
        self.assertTrue(self.actuator.virtual_cursor)
        self.assertEqual(self.actuator.virtual_cursor_controller, self.mock_vc)

    def test_mouse_move_virtual_glide(self):
        self.actuator.mouse_move(420.0, 380.0)
        self.assertEqual(self.actuator.last_synthetic_pos, (420.0, 380.0))
        self.assertEqual(self.actuator.get_cursor_position(), (420.0, 380.0))
        # Ensure command was logged in mock controller history
        cmds = [h.get("cmd") for h in self.mock_vc._history]
        self.assertIn("glide", cmds)

    def test_clicks_with_virtual_cursor(self):
        # Left click
        self.actuator.left_click(500.0, 300.0)
        self.assertEqual(self.actuator.last_synthetic_pos, (500.0, 300.0))

        # Right click
        self.actuator.right_click(520.0, 320.0)
        self.assertEqual(self.actuator.last_synthetic_pos, (520.0, 320.0))

        # Double click
        self.actuator.double_click(540.0, 340.0)
        self.assertEqual(self.actuator.last_synthetic_pos, (540.0, 340.0))

        cmds = [h.get("cmd") for h in self.mock_vc._history]
        self.assertIn("pulse", cmds)

    def test_bezier_stroke_virtual_glide(self):
        res = self.actuator.execute_bezier_stroke(
            p0=(100, 100),
            p1=(200, 300),
            p2=(400, 500),
            steps=15
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res.get("virtual_cursor"))
        self.assertEqual(res["last_point"], (400.0, 500.0))
        self.assertEqual(self.actuator.last_synthetic_pos, (400.0, 500.0))


class TestFastActuatorDaemonVirtualCursor(unittest.TestCase):
    """Validates FastActuatorDaemon commands for virtual cursor."""

    def setUp(self):
        self.mock_vc = VirtualCursorController(mock=True)
        self.actuator = FastActuator(mock=True, virtual_cursor=True, virtual_cursor_controller=self.mock_vc)
        self.daemon = FastActuatorDaemon(mock=True, actuator=self.actuator, virtual_cursor=True)

    def test_status_reports_virtual_cursor(self):
        res = self.daemon.dispatch_command({"cmd": "STATUS"})
        self.assertTrue(res["ok"])
        self.assertTrue(res.get("virtual_cursor"))

    def test_toggle_virtual_cursor_command(self):
        res = self.daemon.dispatch_command({"cmd": "SET_VIRTUAL_CURSOR", "enabled": False})
        self.assertTrue(res["ok"])
        self.assertFalse(self.daemon.actuator.virtual_cursor)

        status = self.daemon.dispatch_command({"cmd": "GET_VIRTUAL_CURSOR"})
        self.assertTrue(status["ok"])
        self.assertFalse(status["virtual_cursor"])

        # Re-enable
        res = self.daemon.dispatch_command({"cmd": "SET_VIRTUAL_CURSOR", "enabled": True})
        self.assertTrue(res["ok"])
        self.assertTrue(self.daemon.actuator.virtual_cursor)

    def test_glide_daemon_command(self):
        res = self.daemon.dispatch_command({"cmd": "GLIDE", "x": 600, "y": 400, "duration_ms": 50})
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], "glide")
        self.assertEqual(self.daemon.actuator.last_synthetic_pos, (600.0, 400.0))


if __name__ == "__main__":
    unittest.main()
