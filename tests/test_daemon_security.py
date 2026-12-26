#!/usr/bin/env python3
"""
🧪 Unit Test Suite for AX Daemon Security Subsystem
Antigravity-OS Native Core Subsystem

Validates:
  1. Runtime directory ~/.antigravity/run-v2/ created with strict mode 0700 permissions.
  2. Ephemeral 256-bit token written with strict mode 0600 permissions.
  3. Constant-time token verification (hmac.compare_digest).
  4. Raw AF_UNIX socket rejects unauthenticated commands with HTTP 401.
  5. Socket rejects invalid authentication tokens with HTTP 401.
  6. Socket accepts valid authentication token with HTTP 200 and allows subsequent commands.
"""

import os
import sys
import time
import json
import stat
import socket
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from daemon.security import DaemonSecurity
from daemon.ax_daemon import AXDaemon
from daemon.client import AXDaemonClient


class TestDaemonSecurity(unittest.TestCase):
    """Unit tests for DaemonSecurity primitives and permission invariants."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="antigravity_sec_test_")
        self.run_dir = os.path.join(self.temp_dir, "run")
        self.socket_path = os.path.join(self.run_dir, "test_daemon.sock")
        self.token_path = os.path.join(self.run_dir, "test_daemon.token")
        self.security = DaemonSecurity(
            run_dir=self.run_dir,
            socket_path=self.socket_path,
            token_path=self.token_path
        )

    def tearDown(self):
        self.security.cleanup()
        import shutil
        if os.path.exists(self.temp_dir):
            try:
                shutil.rmtree(self.temp_dir)
            except OSError:
                pass

    def test_01_runtime_directory_permissions_0700(self):
        """Assert run directory is created with strict mode 0700."""
        created_dir = self.security.ensure_run_dir()
        self.assertTrue(os.path.exists(created_dir))
        mode = stat.S_IMODE(os.stat(created_dir).st_mode)
        self.assertEqual(mode, 0o700, f"Runtime directory mode must be 0700, got {oct(mode)}")

        report = self.security.verify_file_permissions()
        self.assertTrue(report["run_dir_compliant"])

    def test_02_ephemeral_token_generation_and_permissions_0600(self):
        """Assert token is 256-bit (64 hex characters) and written with strict mode 0600."""
        token = self.security.generate_token()
        self.assertIsInstance(token, str)
        self.assertEqual(len(token), 64, "256-bit token hex must be 64 characters")

        self.assertTrue(os.path.exists(self.token_path))
        mode = stat.S_IMODE(os.stat(self.token_path).st_mode)
        self.assertEqual(mode, 0o600, f"Token file mode must be 0600, got {oct(mode)}")

        report = self.security.verify_file_permissions()
        self.assertTrue(report["token_compliant"])

    def test_03_constant_time_token_verification(self):
        """Assert token verification with hmac.compare_digest handles valid, invalid, and empty tokens."""
        token = self.security.generate_token()
        self.assertTrue(self.security.verify_token(token))
        self.assertFalse(self.security.verify_token("invalid_token_1234567890"))
        self.assertFalse(self.security.verify_token(""))
        self.assertFalse(self.security.verify_token(None))
        self.assertFalse(self.security.verify_token(token + "extra"))

    def test_04_unauthenticated_request_rejected_with_401(self):
        """Assert socket rejects any command prior to auth handshake with code 401."""
        daemon = AXDaemon(socket_path=self.socket_path, mock=True, security=self.security)
        daemon.start()
        time.sleep(0.1)

        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(2.0)
            s.connect(self.socket_path)
            # Send ping without prior auth handshake
            s.sendall(b'{"action": "ping"}\n')
            raw = s.recv(4096)
            s.close()

            resp = json.loads(raw.decode("utf-8"))
            self.assertFalse(resp.get("ok"))
            self.assertEqual(resp.get("code"), 401)
            self.assertIn("Unauthorized", resp.get("error", ""))
        finally:
            daemon.stop()

    def test_05_invalid_token_rejected_with_401(self):
        """Assert socket rejects invalid token auth command with code 401."""
        daemon = AXDaemon(socket_path=self.socket_path, mock=True, security=self.security)
        daemon.start()
        time.sleep(0.1)

        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(2.0)
            s.connect(self.socket_path)
            # Send auth with invalid token
            s.sendall(b'{"cmd": "auth", "token": "invalid_wrong_token"}\n')
            raw = s.recv(4096)
            s.close()

            resp = json.loads(raw.decode("utf-8"))
            self.assertFalse(resp.get("ok"))
            self.assertEqual(resp.get("code"), 401)
            self.assertIn("invalid authentication token", resp.get("error", ""))
        finally:
            daemon.stop()

    def test_06_valid_auth_handshake_succeeds_and_allows_commands(self):
        """Assert socket accepts valid token, returns 200, and enables subsequent IPC commands."""
        daemon = AXDaemon(socket_path=self.socket_path, mock=True, security=self.security)
        daemon.start()
        time.sleep(0.1)

        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(2.0)
            s.connect(self.socket_path)

            token = self.security.get_token()
            auth_payload = json.dumps({"cmd": "auth", "token": token}) + "\n"
            s.sendall(auth_payload.encode("utf-8"))
            raw_auth = s.recv(4096)
            auth_resp = json.loads(raw_auth.decode("utf-8"))

            self.assertTrue(auth_resp.get("ok"))
            self.assertEqual(auth_resp.get("code"), 200)

            # Subsequent command should now succeed
            s.sendall(b'{"action": "ping"}\n')
            raw_ping = s.recv(4096)
            ping_resp = json.loads(raw_ping.decode("utf-8"))

            self.assertTrue(ping_resp.get("ok"))
            self.assertEqual(ping_resp.get("status"), "pong")
            s.close()
        finally:
            daemon.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
