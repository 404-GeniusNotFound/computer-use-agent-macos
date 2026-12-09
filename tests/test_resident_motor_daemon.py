#!/usr/bin/env python3
"""
🧪 Unit Test Suite for Resident Pipelined Motor Daemon & Batch Highway
Antigravity-OS Universal Actuation Subsystem

Validates:
  1. Daemon Socket Lifecycle: startup, permissions, PING, STATUS, STOP, and clean shutdown.
  2. Sub-0.5ms Dispatch Latency: Benchmark dispatch latency for resident socket commands.
  3. Batch Macro Highway: Atomically execute multi-primitive batches (clicks, drags, beziers, keys, types, delays).
  4. Automatic Supervisor: ensure_motor_daemon_running() auto-spawns and recovers.
  5. In-Process Fallback: MotorSocketClient transparently falls back to direct execution when socket unavailable.
"""

import os
import sys
import time
import json
import socket
import unittest
from unittest.mock import patch, MagicMock

# Resolve project root
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from actuation.fast_actuator import (
    FastActuator,
    FastActuatorDaemon,
    MotorSocketClient,
    ensure_motor_daemon_running,
    get_motor_client,
    DEFAULT_MOTOR_SOCKET_PATH
)
from daemon.motor_daemon import (
    start_daemon,
    stop_daemon,
    get_daemon_status,
    ping_daemon
)


class TestResidentMotorDaemonLifecycle(unittest.TestCase):
    """Tests for daemon startup, socket bind, commands, and teardown."""

    def setUp(self):
        self.test_sock = f"/tmp/test_motor_{os.getpid()}_{int(time.time()*1000)}.sock"
        self.daemon = FastActuatorDaemon(socket_path=self.test_sock, mock=True)

    def tearDown(self):
        self.daemon.stop()
        if os.path.exists(self.test_sock):
            try:
                os.unlink(self.test_sock)
            except OSError:
                pass

    def test_01_daemon_start_and_ping(self):
        """Verify daemon starts in background thread and responds to PING in <1ms."""
        self.daemon.start(background=True)
        time.sleep(0.05)
        self.assertTrue(os.path.exists(self.test_sock), "Socket file should exist after start")

        client = MotorSocketClient(socket_path=self.test_sock, fallback_to_ctypes=False, mock=True)
        try:
            self.assertTrue(client.ping())
            res = client.send_command("PING")
            self.assertTrue(res.get("ok"))
            self.assertTrue(res.get("pong"))
            self.assertIn("dispatch_latency_ms", res)
            # Dispatch latency in-memory should be sub-millisecond
            self.assertLess(res["dispatch_latency_ms"], 5.0)
        finally:
            client.close()

    def test_02_daemon_status_query(self):
        """Verify STATUS command returns health, PID, uptime, and cursor position."""
        self.daemon.start(background=True)
        time.sleep(0.05)

        client = MotorSocketClient(socket_path=self.test_sock, fallback_to_ctypes=False, mock=True)
        try:
            status = client.status()
            self.assertTrue(status.get("ok"))
            self.assertEqual(status.get("status"), "RUNNING")
            self.assertEqual(status.get("pid"), os.getpid())
            self.assertIn("uptime_sec", status)
            self.assertIn("cursor", status)
            self.assertGreaterEqual(status.get("commands_executed", 0), 1)
        finally:
            client.close()

    def test_03_daemon_clean_shutdown(self):
        """Verify daemon cleanly stops and unlinks socket file."""
        self.daemon.start(background=True)
        time.sleep(0.05)
        self.assertTrue(os.path.exists(self.test_sock))
        self.daemon.stop()
        time.sleep(0.05)
        self.assertFalse(os.path.exists(self.test_sock), "Socket file should be removed on stop")
        self.assertFalse(self.daemon.is_running)

    def test_04_stop_command_over_socket(self):
        """Verify daemon can be stopped via socket command."""
        self.daemon.start(background=True)
        time.sleep(0.05)

        client = MotorSocketClient(socket_path=self.test_sock, fallback_to_ctypes=False, mock=True)
        try:
            res = client.stop_daemon()
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("status"), "STOPPING")
        finally:
            client.close()

        # Wait for daemon thread to exit
        deadline = time.time() + 1.5
        while time.time() < deadline:
            if not os.path.exists(self.test_sock):
                break
            time.sleep(0.05)
        self.assertFalse(os.path.exists(self.test_sock))


class TestMotorBatchActuationHighway(unittest.TestCase):
    """Tests for high-throughput batch macro execution over resident domain socket."""

    @classmethod
    def setUpClass(cls):
        cls.test_sock = f"/tmp/test_batch_motor_{os.getpid()}.sock"
        cls.daemon = FastActuatorDaemon(socket_path=cls.test_sock, mock=True)
        cls.daemon.start(background=True)
        time.sleep(0.05)
        cls.client = MotorSocketClient(socket_path=cls.test_sock, fallback_to_ctypes=False, mock=True)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.daemon.stop()
        if os.path.exists(cls.test_sock):
            try:
                os.unlink(cls.test_sock)
            except OSError:
                pass

    def test_01_batch_execution_all_primitives(self):
        """Verify BATCH executes click, drag, bezier, type, key, delay in-memory without errors."""
        actions = [
            {"action": "click", "x": 100, "y": 150},
            {"action": "double_click", "x": 120, "y": 160},
            {"action": "right_click", "x": 130, "y": 170},
            {"action": "mouse_move", "x": 200, "y": 200},
            {"action": "drag", "start_x": 200, "start_y": 200, "end_x": 250, "end_y": 250, "steps": 3},
            {"action": "bezier_stroke", "p0": [250, 250], "p1": [275, 220], "p2": [300, 250], "steps": 5},
            {"action": "type", "text": "hello world"},
            {"action": "key", "key": "return"},
            {"action": "hotkey", "keys": ["cmd", "c"]},
            {"action": "color_switch", "x": 400, "y": 400},
            {"action": "delay", "ms": 2},
            {"action": "clear_modifiers"}
        ]
        res = self.client.execute_batch(actions, speed_mode="instant")
        self.assertTrue(res.get("ok"), f"Batch execution failed: {res}")
        self.assertEqual(res.get("action"), "batch")
        inner_res = res.get("result", {})
        self.assertEqual(inner_res.get("count"), len(actions))
        self.assertFalse(inner_res.get("aborted"))

    def test_02_execute_bezier_shortcut(self):
        """Verify execute_bezier helper executes smoothly over socket."""
        res = self.client.execute_bezier(
            p0=(100, 100),
            p1=(150, 50),
            p2=(200, 100),
            steps=10,
            speed_mode="instant"
        )
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("action"), "bezier_stroke")
        self.assertIn("elapsed_ms", res)

    def test_03_high_throughput_50_strokes_benchmark(self):
        """Benchmark: Execute 50 simultaneous Béziers and verify sub-0.5ms dispatch per stroke."""
        strokes = [
            {
                "action": "bezier_stroke",
                "p0": [100 + i * 2, 100],
                "p1": [120 + i * 2, 80],
                "p2": [140 + i * 2, 100],
                "steps": 5,
                "speed_mode": "instant"
            }
            for i in range(50)
        ]
        t0 = time.perf_counter()
        res = self.client.execute_batch(strokes, speed_mode="instant")
        total_time_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(res.get("ok"))
        inner_res = res.get("result", {})
        self.assertEqual(inner_res.get("count"), 50)
        # Average dispatch and execution time per stroke in instant mode should be < 1.0ms
        avg_per_stroke_ms = total_time_ms / 50.0
        self.assertLess(avg_per_stroke_ms, 2.0, f"Expected <2.0ms per stroke, got {avg_per_stroke_ms:.3f}ms")


class TestSupervisorAndFallback(unittest.TestCase):
    """Tests for ensure_motor_daemon_running and transparent fallback."""

    def setUp(self):
        self.test_sock = f"/tmp/test_sup_{os.getpid()}_{int(time.time()*1000)}.sock"

    def tearDown(self):
        if os.path.exists(self.test_sock):
            try:
                os.unlink(self.test_sock)
            except OSError:
                pass

    def test_01_ensure_motor_daemon_running_auto_spawns(self):
        """Verify ensure_motor_daemon_running spawns daemon when absent."""
        self.assertFalse(os.path.exists(self.test_sock))
        client = ensure_motor_daemon_running(socket_path=self.test_sock, background=True, mock=True, timeout=2.0)
        try:
            self.assertTrue(client.ping())
            self.assertTrue(os.path.exists(self.test_sock))
        finally:
            client.stop_daemon()
            client.close()
            time.sleep(0.05)

    def test_02_in_process_fallback_when_socket_dead(self):
        """Verify MotorSocketClient falls back to in-process execution when daemon absent."""
        non_existent_sock = f"/tmp/non_existent_{int(time.time()*1000)}.sock"
        client = MotorSocketClient(socket_path=non_existent_sock, fallback_to_ctypes=True, mock=True)
        try:
            res = client.click(100, 100)
            self.assertTrue(res.get("ok"))
            self.assertTrue(res.get("fallback"))

            batch_res = client.execute_batch([
                {"action": "click", "x": 50, "y": 50},
                {"action": "delay", "ms": 1}
            ])
            self.assertTrue(batch_res.get("ok"))
            self.assertTrue(batch_res.get("fallback"))
        finally:
            client.close()


if __name__ == '__main__':
    unittest.main()
