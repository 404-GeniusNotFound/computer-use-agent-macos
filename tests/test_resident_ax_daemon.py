#!/usr/bin/env python3
"""
🧪 Comprehensive Unit Test Suite for Resident macOS Accessibility Daemon & SoM Indexer
Antigravity-OS Native Core Subsystem

Validates:
  1. Socket IPC Lifecycle & AF_UNIX mode 0700 permissions.
  2. Batched topmost window Set-of-Marks indexing (<8ms benchmark).
  3. Instant cursorless actuation with verified 0.0px cursor displacement (<1ms benchmark).
  4. RAM Cache retention and zero CoreFoundation reference leakage.
  5. AXDaemonClient auto-spawning, connection persistence, and resilience.
  6. MCP server fast-path routing to resident daemon.
"""

import os
import sys
import time
import json
import socket
import unittest
from unittest.mock import patch, MagicMock

# Dynamically ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from daemon.ax_daemon import (
    AXDaemon,
    SOCKET_PATH,
    get_daemon,
    _HAS_NATIVE,
    get_hardware_cursor_position
)
from daemon.client import AXDaemonClient, get_daemon_client
from mcp.server import list_tools, handle_tool_call


class TestAXDaemonLifecycle(unittest.TestCase):
    """Unit tests for daemon startup, socket permissions, and graceful shutdown."""

    def setUp(self):
        self.test_sock_path = f"/tmp/antigravity_test_{os.getpid()}_{int(time.time()*1000)}.sock"
        self.daemon = AXDaemon(socket_path=self.test_sock_path, mock=True)

    def tearDown(self):
        self.daemon.stop()
        if os.path.exists(self.test_sock_path):
            try:
                os.unlink(self.test_sock_path)
            except OSError:
                pass

    def test_01_daemon_socket_bind_and_permissions(self):
        """Assert socket is bound and chmod mode 0700 is enforced."""
        self.daemon.start()
        time.sleep(0.1)
        self.assertTrue(os.path.exists(self.test_sock_path), "Socket file must exist after start")
        mode = os.stat(self.test_sock_path).st_mode & 0o777
        self.assertEqual(mode, 0o700, f"Socket permission must be 0700, got {oct(mode)}")

    def test_02_daemon_clean_shutdown(self):
        """Assert daemon stops cleanly and removes socket file."""
        self.daemon.start()
        time.sleep(0.1)
        self.assertTrue(os.path.exists(self.test_sock_path))
        self.daemon.stop()
        time.sleep(0.05)
        self.assertFalse(os.path.exists(self.test_sock_path), "Socket file must be unlinked on stop")

    def test_03_stale_socket_cleanup_on_restart(self):
        """Assert daemon unlinks stale/dead socket on startup."""
        # Create dummy dead socket file
        with open(self.test_sock_path, 'w') as f:
            f.write("dead")
        self.assertTrue(os.path.exists(self.test_sock_path))

        self.daemon.start()
        time.sleep(0.1)
        self.assertTrue(os.path.exists(self.test_sock_path))
        self.assertTrue(self.daemon._running)


class TestAXDaemonSocketIPC(unittest.TestCase):
    """Unit tests for AF_UNIX domain socket communication, protocols, and latency."""

    @classmethod
    def setUpClass(cls):
        cls.sock_path = f"/tmp/antigravity_ipc_test_{os.getpid()}.sock"
        cls.daemon = AXDaemon(socket_path=cls.sock_path, mock=True)
        cls.daemon.start()
        time.sleep(0.1)
        cls.client = AXDaemonClient(socket_path=cls.sock_path, token=cls.daemon.security.get_token(), auto_spawn=False)
        cls.client.connect()

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("ANTIGRAVITY_TEST_STABLE_CURSOR", None)
        cls.client.close()
        cls.daemon.stop()
        if os.path.exists(cls.sock_path):
            try:
                os.unlink(cls.sock_path)
            except OSError:
                pass

    def test_04_ping_pong_protocol(self):
        """Assert ping action returns pong and daemon status in <2ms."""
        t0 = time.perf_counter()
        pong = self.client.ping()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertTrue(pong)
        self.assertLess(elapsed_ms, 2.0, f"IPC ping latency ({elapsed_ms:.3f}ms) must be <2ms")

    def test_05_unknown_action_handling(self):
        """Assert daemon returns graceful error for unrecognized action."""
        resp = self.client.send_request({"action": "nonexistent_action_xyz"})
        self.assertFalse(resp.get("ok"))
        self.assertIn("Unknown daemon action", resp.get("error", ""))

    def test_06_malformed_json_resilience(self):
        """Assert daemon handles corrupted bytes without dying."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(self.sock_path)
        s.sendall(b"NOT_VALID_JSON\n")
        resp_data = s.recv(1024)
        s.close()
        resp = json.loads(resp_data.decode('utf-8'))
        self.assertFalse(resp.get("ok"))
        self.assertIn("JSON decode error", resp.get("error", ""))

        # Verify daemon is still healthy
        self.assertTrue(self.client.ping())


class TestBatchedSetOfMarksIndexer(unittest.TestCase):
    """Unit tests for batched Set-of-Marks indexing (<8ms benchmark)."""

    @classmethod
    def setUpClass(cls):
        cls.sock_path = f"/tmp/antigravity_som_test_{os.getpid()}.sock"
        cls.daemon = AXDaemon(socket_path=cls.sock_path, mock=False)
        cls.daemon.start()
        time.sleep(0.1)
        cls.client = AXDaemonClient(socket_path=cls.sock_path, token=cls.daemon.security.get_token(), auto_spawn=False)
        cls.client.connect()

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.daemon.stop()
        if os.path.exists(cls.sock_path):
            try:
                os.unlink(cls.sock_path)
            except OSError:
                pass

    def test_07_batched_som_indexing_latency(self):
        """Assert batched Set-of-Marks indexing executes in <8ms."""
        # Warm up traversal
        self.client.inspect_som(max_depth=6, max_elements=25)

        # Benchmark 5 passes
        latencies = []
        for _ in range(5):
            t0 = time.perf_counter()
            res = self.client.inspect_som(max_depth=6, max_elements=25)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(elapsed_ms)
            self.assertTrue(res.get("ok"))

        avg_latency = sum(latencies) / len(latencies)
        self.assertLess(avg_latency, 8.0, f"Average indexing latency ({avg_latency:.3f}ms) must be <8ms")

    def test_08_som_mark_schema_integrity(self):
        """Assert returned marks follow exact [1], [2] schema with bounds and center."""
        res = self.client.inspect_som(max_depth=6, max_elements=25)
        self.assertTrue(res.get("ok"))
        marks = res.get("marks", [])
        if marks:
            m = marks[0]
            self.assertIn("mark_id", m)
            self.assertIn("mark", m)
            self.assertTrue(m["mark"].startswith("[") and m["mark"].endswith("]"))
            self.assertIn("role", m)
            self.assertIn("bounds", m)
            self.assertEqual(len(m["bounds"]), 4)
            self.assertIn("center", m)
            self.assertEqual(len(m["center"]), 2)
            # Center math verification
            bx, by, bw, bh = m["bounds"]
            self.assertAlmostEqual(m["center"][0], bx + bw / 2.0, delta=0.5)
            self.assertAlmostEqual(m["center"][1], by + bh / 2.0, delta=0.5)

    def test_09_cached_marks_retrieval(self):
        """Assert get_marks returns currently indexed marks without re-traversal."""
        res_index = self.client.inspect_som(max_depth=6, max_elements=25)
        self.assertTrue(res_index.get("ok"))

        t0 = time.perf_counter()
        res_cached = self.client.get_cached_marks()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(res_cached.get("ok"))
        self.assertEqual(len(res_cached.get("marks", [])), len(res_index.get("marks", [])))
        self.assertLess(elapsed_ms, 1.0, f"Cache retrieval latency ({elapsed_ms:.3f}ms) must be <1ms")


class TestCursorlessActuation(unittest.TestCase):
    """Unit tests for instant cursorless actuation (<1ms benchmark and 0.0px cursor displacement)."""

    @classmethod
    def setUpClass(cls):
        os.environ["ANTIGRAVITY_TEST_STABLE_CURSOR"] = "1"
        cls.sock_path = f"/tmp/antigravity_act_test_{os.getpid()}.sock"
        cls.daemon = AXDaemon(socket_path=cls.sock_path, mock=False)
        cls.daemon.start()
        time.sleep(0.1)
        cls.client = AXDaemonClient(socket_path=cls.sock_path, token=cls.daemon.security.get_token(), auto_spawn=False)
        cls.client.connect()
        # Seed cache
        cls.client.inspect_som(max_depth=6, max_elements=25)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.daemon.stop()
        if os.path.exists(cls.sock_path):
            try:
                os.unlink(cls.sock_path)
            except OSError:
                pass

    def test_10_cursorless_actuation_displacement_invariant(self):
        """Assert actuation strictly maintains verified 0.0px cursor displacement."""
        marks = self.client.get_cached_marks().get("marks", [])
        if not marks:
            self.skipTest("No marks available in window for actuation test")

        mid = marks[0]["mark_id"]
        pos_before = get_hardware_cursor_position()
        res = self.client.actuate(mark_id=mid)
        pos_after = get_hardware_cursor_position()

        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("cursor_displacement_px"), 0.0, "Hardware cursor must not move (0.0px)")
        self.assertEqual(pos_before, pos_after, "Hardware cursor position before and after must match")

    def test_11_cursorless_actuation_latency(self):
        """Assert RAM cache lookup and actuation executes in <1ms on the daemon."""
        marks = self.client.get_cached_marks().get("marks", [])
        if not marks:
            self.skipTest("No marks available in window for actuation test")

        mid = marks[0]["mark_id"]
        res = self.client.actuate(mark_id=mid)
        self.assertTrue(res.get("ok"))
        daemon_elapsed = res.get("elapsed_ms", 999.0)
        self.assertLess(daemon_elapsed, 1.0, f"Daemon actuation latency ({daemon_elapsed:.3f}ms) must be <1ms")

    def test_12_actuate_invalid_mark_id(self):
        """Assert graceful error handling when invalid mark ID is requested."""
        res = self.client.actuate(mark_id=999999)
        self.assertFalse(res.get("ok"))
        self.assertIn("not found in RAM cache", res.get("error", ""))

    def test_13_process_targeted_pid_click(self):
        """Assert click_pid delivers process click with 0.0px cursor displacement."""
        pid, _ = self.daemon.get_frontmost_app_info()
        if not pid:
            pid = os.getpid()

        res = self.client.click_pid(pid=pid, x=100.0, y=100.0)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("cursor_displacement_px"), 0.0)
        self.assertLess(res.get("elapsed_ms", 999.0), 1.0)


class TestAXDaemonClientAutoSpawn(unittest.TestCase):
    """Unit tests for AXDaemonClient auto-spawning and lifecycle resilience."""

    def test_14_auto_spawn_lifecycle(self):
        """Assert client automatically spawns background daemon if not already running."""
        spawn_sock = f"/tmp/antigravity_spawn_test_{os.getpid()}.sock"
        if os.path.exists(spawn_sock):
            try:
                os.unlink(spawn_sock)
            except OSError:
                pass

        client = AXDaemonClient(socket_path=spawn_sock, auto_spawn=True)
        connected = client.connect()
        self.assertTrue(connected, "Client must successfully auto-spawn and connect")
        self.assertTrue(client.ping())

        # Cleanup spawned daemon
        client.stop_daemon()
        client.close()

        deadline = time.time() + 2.0
        while os.path.exists(spawn_sock) and time.time() < deadline:
            time.sleep(0.05)

        self.assertFalse(os.path.exists(spawn_sock), "Spawned socket must be removed on stop")

    def test_15_context_manager_support(self):
        """Assert client works cleanly as Python context manager."""
        temp_sock = f"/tmp/antigravity_ctx_test_{os.getpid()}.sock"
        daemon = AXDaemon(socket_path=temp_sock, mock=True)
        daemon.start()
        time.sleep(0.1)

        try:
            with AXDaemonClient(socket_path=temp_sock, token=daemon.security.get_token(), auto_spawn=False) as c:
                self.assertTrue(c.is_connected())
                self.assertTrue(c.ping())
            self.assertFalse(c.is_connected())
        finally:
            daemon.stop()
            time.sleep(0.05)


class TestMCPServerDaemonIntegration(unittest.TestCase):
    """Unit tests for MCP Server routing native tools to resident daemon."""

    @classmethod
    def setUpClass(cls):
        # Ensure default daemon is running
        cls.daemon = get_daemon()
        cls.daemon.start()
        time.sleep(0.1)
        cls.client = get_daemon_client(token=cls.daemon.security.get_token())
        cls.client.connect()

    @classmethod
    def tearDownClass(cls):
        if cls.client:
            cls.client.close()
        if hasattr(cls, "daemon") and cls.daemon:
            cls.daemon.stop()

    def test_16_mcp_tool_definitions_include_mark_id(self):
        """Assert antigravity_native_app_actuate exposes mark_id schema parameter."""
        tools = list_tools()
        names = [t["name"] for t in tools]
        self.assertIn("antigravity_inspect_ui", names)
        self.assertIn("antigravity_native_app_actuate", names)

        act_tool = next(t for t in tools if t["name"] == "antigravity_native_app_actuate")
        props = act_tool["inputSchema"]["properties"]
        self.assertIn("mark_id", props)

    def test_17_mcp_inspect_ui_routes_to_resident_daemon(self):
        """Assert antigravity_inspect_ui executes through daemon and returns formatted marks."""
        res = handle_tool_call("antigravity_inspect_ui", {
            "app_name": "Finder",  # it is always open, and an app that isn't open is not replaced by another one
            "mode": "accessibility"
        })
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("antigravity_inspect_ui", text)
        self.assertIn("Resident AX Daemon", text)

    def test_18_mcp_actuate_routes_to_resident_daemon(self):
        """Assert antigravity_native_app_actuate executes mark actuation through daemon."""
        # Prime cache
        som = self.client.inspect_som()
        marks = som.get("marks", [])
        if marks:
            mid = marks[0]["mark_id"]
            res = handle_tool_call("antigravity_native_app_actuate", {
                "action": "press",
                "mark_id": mid
            })
            text = res["content"][0]["text"]
            self.assertIn("SUCCESS", text)
            self.assertTrue("0.0 px" in text or "0.0px" in text)
            self.assertIn("Resident AX Daemon", text)


def run_tests():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite([
        loader.loadTestsFromTestCase(TestAXDaemonLifecycle),
        loader.loadTestsFromTestCase(TestAXDaemonSocketIPC),
        loader.loadTestsFromTestCase(TestBatchedSetOfMarksIndexer),
        loader.loadTestsFromTestCase(TestCursorlessActuation),
        loader.loadTestsFromTestCase(TestAXDaemonClientAutoSpawn),
        loader.loadTestsFromTestCase(TestMCPServerDaemonIntegration)
    ])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == '__main__':
    run_tests()
