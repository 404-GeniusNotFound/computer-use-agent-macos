#!/usr/bin/env python3
"""
🧪 Test Suite: Authenticated Chrome Launcher
Antigravity-OS Universal Subsystem Verification

Tests for launch_authenticated_chrome:
  1. Already running with CDP on port 9222 -> verifies /json/version and returns cleanly.
  2. Running without port 9222 -> gracefully terminates and relaunches with authentic profile.
  3. Not running -> directly launches with authentic profile and port 9222.
  4. Timeout handling -> returns ok: False with cdp_timeout.
  5. Process detection and termination helpers.
  6. Custom user-data-dir and CLI parameter parsing.
"""

import os
import sys
import json
import unittest
from unittest.mock import patch, MagicMock

# Resolve paths
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import tempfile
import shutil
from src.apps.chrome_launcher import (
    launch_authenticated_chrome,
    is_chrome_running_with_cdp,
    is_chrome_process_running,
    terminate_chrome,
    DEFAULT_CDP_PORT,
    DEFAULT_PROFILE_DIR,
    DEFAULT_AUTHENTICATED_PROFILE_DIR,
    get_default_user_data_dir,
    build_chrome_args,
    cleanup_stale_profile_locks,
    probe_socket,
    probe_cdp_port,
    ensure_browser,
    launch_chrome
)
from src.mcp.server import handle_tool_call


class TestAuthenticatedChromeLauncher(unittest.TestCase):
    """Unit test suite for launch_authenticated_chrome and related process management."""

    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    @patch("urllib.request.urlopen")
    def test_01_already_running_on_cdp_port(self, mock_urlopen, mock_is_cdp):
        """Chrome already running on port 9222 should verify /json/version and return cleanly."""
        mock_is_cdp.return_value = True

        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = json.dumps({
            "Browser": "Chrome/130.0.6723.117",
            "Protocol-Version": "1.3"
        }).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = launch_authenticated_chrome(port=9222)

        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("status"), "already_running")
        self.assertEqual(res.get("port"), 9222)
        self.assertIsNotNone(res.get("version"))
        self.assertEqual(res["version"].get("Browser"), "Chrome/130.0.6723.117")
        self.assertIn("already running with CDP", res.get("message", ""))

    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    @patch("src.apps.chrome_launcher.is_chrome_process_running")
    @patch("src.apps.chrome_launcher.terminate_chrome")
    @patch("subprocess.Popen")
    @patch("src.apps.chrome_launcher.find_chrome_binary")
    @patch("urllib.request.urlopen")
    def test_02_running_without_cdp_gracefully_restarts(
        self, mock_urlopen, mock_find_bin, mock_popen, mock_term, mock_is_proc, mock_is_cdp
    ):
        """If Chrome is running without port 9222, it terminates it and relaunches with port 9222 and session restore."""
        # CDP not active initially, then active after relaunch
        mock_is_cdp.side_effect = [False, True, True]
        mock_is_proc.return_value = True
        mock_term.return_value = True
        mock_find_bin.return_value = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

        mock_proc = MagicMock()
        mock_proc.pid = 9999
        mock_popen.return_value = mock_proc

        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = json.dumps({"Browser": "Chrome/130.0"}).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = launch_authenticated_chrome(port=9222, restore_session=True)

        # Assertions
        mock_term.assert_called_once()
        mock_popen.assert_called_once()
        called_cmd = mock_popen.call_args[0][0]

        self.assertIn("--remote-debugging-port=9222", called_cmd)
        self.assertIn("--restore-last-session", called_cmd)
        self.assertIn(f"--user-data-dir={DEFAULT_AUTHENTICATED_PROFILE_DIR}", called_cmd)
        self.assertIn("--disable-features=DevToolsDebuggingRestrictions", called_cmd)

        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("status"), "restarted")
        self.assertEqual(res.get("pid"), 9999)

    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    @patch("src.apps.chrome_launcher.is_chrome_process_running")
    @patch("src.apps.chrome_launcher.terminate_chrome")
    @patch("subprocess.Popen")
    @patch("src.apps.chrome_launcher.find_chrome_binary")
    def test_03_fresh_launch_when_not_running(
        self, mock_find_bin, mock_popen, mock_term, mock_is_proc, mock_is_cdp
    ):
        """If Chrome is not running at all, launches it directly with authentic profile."""
        mock_is_cdp.side_effect = [False, True]
        mock_is_proc.return_value = False
        mock_find_bin.return_value = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

        mock_proc = MagicMock()
        mock_proc.pid = 8888
        mock_popen.return_value = mock_proc

        res = launch_authenticated_chrome(port=9222, restore_session=True)

        mock_term.assert_not_called()
        mock_popen.assert_called_once()
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("status"), "launched")
        self.assertEqual(res.get("pid"), 8888)

    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    @patch("src.apps.chrome_launcher.is_chrome_process_running")
    @patch("subprocess.Popen")
    @patch("src.apps.chrome_launcher.find_chrome_binary")
    def test_04_cdp_timeout_returns_failure(
        self, mock_find_bin, mock_popen, mock_is_proc, mock_is_cdp
    ):
        """If CDP port does not respond within timeout, reports cdp_timeout cleanly."""
        mock_is_cdp.return_value = False
        mock_is_proc.return_value = False
        mock_find_bin.return_value = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

        mock_proc = MagicMock()
        mock_proc.pid = 7777
        mock_popen.return_value = mock_proc

        res = launch_authenticated_chrome(port=9222, wait_timeout=0.2)

        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("status"), "cdp_timeout")
        self.assertEqual(res.get("pid"), 7777)
        self.assertIn("not reachable within 0.2s", res.get("error", ""))

    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    @patch("src.apps.chrome_launcher.is_chrome_process_running")
    @patch("subprocess.Popen")
    @patch("src.apps.chrome_launcher.find_chrome_binary")
    def test_05_custom_profile_and_headless_arguments(
        self, mock_find_bin, mock_popen, mock_is_proc, mock_is_cdp
    ):
        """Custom profile path and headless mode are correctly passed to CLI args."""
        mock_is_cdp.side_effect = [False, True]
        mock_is_proc.return_value = False
        mock_find_bin.return_value = "/bin/chrome"

        mock_proc = MagicMock()
        mock_proc.pid = 6666
        mock_popen.return_value = mock_proc

        custom_dir = "/tmp/my_custom_profile"
        res = launch_authenticated_chrome(
            port=9333,
            user_data_dir=custom_dir,
            headless=True,
            url="https://slides.new",
            extra_args=["--window-size=1920,1080"]
        )

        called_cmd = mock_popen.call_args[0][0]
        self.assertIn("--remote-debugging-port=9333", called_cmd)
        self.assertIn(f"--user-data-dir={custom_dir}", called_cmd)
        self.assertIn("--headless=new", called_cmd)
        self.assertIn("--window-size=1920,1080", called_cmd)
        self.assertIn("https://slides.new", called_cmd)
        self.assertTrue(res.get("ok"))

    @patch("subprocess.run")
    def test_06_is_chrome_process_running_detection(self, mock_run):
        """Verifies process running detection via pgrep and osascript fallback."""
        # pgrep succeeds
        mock_proc_ok = MagicMock()
        mock_proc_ok.returncode = 0
        mock_proc_ok.stdout = "12345\n"
        mock_run.return_value = mock_proc_ok

        self.assertTrue(is_chrome_process_running())

        # pgrep returns 1 (no process)
        mock_proc_fail = MagicMock()
        mock_proc_fail.returncode = 1
        mock_proc_fail.stdout = ""
        mock_run.return_value = mock_proc_fail

        self.assertFalse(is_chrome_process_running())

    @patch("subprocess.run")
    @patch("src.apps.chrome_launcher.is_chrome_process_running")
    def test_07_terminate_chrome_graceful_sequence(self, mock_is_proc, mock_run):
        """Verifies terminate_chrome triggers graceful quit and verifies termination."""
        mock_is_proc.side_effect = [True, False]
        success = terminate_chrome(timeout=1.0)
        self.assertTrue(success)
        mock_run.assert_called()


    def test_08_dedicated_profile_routing_defaults(self):
        """Verifies dedicated profile routing defaults to ~/.antigravity/chrome_profile."""
        expected_dir = os.path.expanduser("~/.antigravity/chrome_profile")
        self.assertEqual(DEFAULT_PROFILE_DIR, expected_dir)
        self.assertEqual(get_default_user_data_dir(), os.path.abspath(expected_dir))

        args = build_chrome_args(port=9222)
        self.assertIn(f"--user-data-dir={os.path.abspath(expected_dir)}", args)
        self.assertIn("--remote-debugging-port=9222", args)

    def test_09_stale_profile_lock_cleanup(self):
        """Verifies stale lockfiles are cleaned up when process is dead and kept when process is alive."""
        temp_dir = tempfile.mkdtemp(prefix="test_chrome_profile_")
        try:
            lock_path = os.path.join(temp_dir, "SingletonLock")
            sock_path = os.path.join(temp_dir, "SingletonSocket")
            cookie_path = os.path.join(temp_dir, "SingletonCookie")

            # 1. Stale lock pointing to non-existent PID
            stale_pid = 999998
            try:
                os.symlink(f"host-{stale_pid}", lock_path)
            except OSError:
                with open(lock_path, "w") as f:
                    f.write(f"host-{stale_pid}")
            with open(sock_path, "w") as f:
                f.write("dummy_sock")
            with open(cookie_path, "w") as f:
                f.write("dummy_cookie")

            cleaned = cleanup_stale_profile_locks(temp_dir)
            self.assertTrue(cleaned)
            self.assertFalse(os.path.exists(lock_path))
            self.assertFalse(os.path.exists(sock_path))
            self.assertFalse(os.path.exists(cookie_path))

            # 2. Active lock pointing to current process
            live_pid = os.getpid()
            try:
                os.symlink(f"host-{live_pid}", lock_path)
            except OSError:
                with open(lock_path, "w") as f:
                    f.write(f"host-{live_pid}")

            cleaned_active = cleanup_stale_profile_locks(temp_dir)
            self.assertFalse(cleaned_active)
            self.assertTrue(os.path.exists(lock_path) or os.path.islink(lock_path))
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @patch("urllib.request.urlopen")
    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    def test_10_port_binding_and_socket_probe_success(self, mock_is_cdp, mock_urlopen):
        """Verifies probe_cdp_port returns clean version details when CDP is reachable."""
        mock_is_cdp.return_value = True
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b'{"Browser": "Chrome/130.0", "webSocketDebuggerUrl": "ws://..."}'
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        probe = probe_cdp_port(port=9222)
        self.assertTrue(probe["reachable"])
        self.assertTrue(probe["socket_open"])
        self.assertEqual(probe["port"], 9222)
        self.assertIsNotNone(probe["version"])
        self.assertIn("active and reachable", probe["diagnostic"])

    @patch("src.apps.chrome_launcher.probe_socket")
    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    def test_11_port_binding_closed_and_conflict_diagnostics(self, mock_is_cdp, mock_probe_sock):
        """Verifies diagnostic distinction between closed port vs non-CDP socket conflict."""
        mock_is_cdp.return_value = False

        # Case A: Port closed
        mock_probe_sock.return_value = False
        probe_closed = probe_cdp_port(port=9222)
        self.assertFalse(probe_closed["reachable"])
        self.assertFalse(probe_closed["socket_open"])
        self.assertIn("Port 9222 is closed", probe_closed["diagnostic"])

        # Case B: Socket open but no CDP (conflict)
        mock_probe_sock.return_value = True
        probe_conflict = probe_cdp_port(port=9222)
        self.assertFalse(probe_conflict["reachable"])
        self.assertTrue(probe_conflict["socket_open"])
        self.assertIn("Another process or conflicting service", probe_conflict["diagnostic"])

    @patch("src.apps.chrome_launcher.launch_chrome")
    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    def test_12_process_premature_exit_detection_in_ensure_browser(self, mock_is_cdp, mock_launch):
        """Verifies premature process exit (e.g. exit code 0 due to delegation) is caught immediately."""
        mock_is_cdp.return_value = False
        mock_proc = MagicMock()
        mock_proc.pid = 5555
        mock_proc.poll.return_value = 0
        mock_launch.return_value = mock_proc

        res = ensure_browser(port=9222, wait_timeout=2.0)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "launch_exited")
        self.assertEqual(res["exit_code"], 0)
        self.assertIn("exited immediately with returncode 0", res["diagnostic"])

    @patch("src.apps.chrome_launcher.launch_chrome")
    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    def test_13_process_premature_crash_exit_detection(self, mock_is_cdp, mock_launch):
        """Verifies crash exit code (>0) is detected with diagnostic error."""
        mock_is_cdp.return_value = False
        mock_proc = MagicMock()
        mock_proc.pid = 4444
        mock_proc.poll.return_value = 1
        mock_launch.return_value = mock_proc

        res = ensure_browser(port=9222, wait_timeout=2.0)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "launch_exited")
        self.assertEqual(res["exit_code"], 1)
        self.assertIn("exited with error code 1", res["diagnostic"])

    @patch("src.apps.chrome_launcher.terminate_chrome")
    @patch("src.apps.chrome_launcher.is_chrome_process_running")
    @patch("src.apps.chrome_launcher.launch_chrome")
    @patch("src.apps.chrome_launcher.is_chrome_running_with_cdp")
    def test_14_ensure_browser_coexists_with_default_chrome(
        self, mock_is_cdp, mock_launch, mock_is_proc, mock_terminate
    ):
        """Verifies ensure_browser launches isolated profile without terminating existing default Chrome."""
        mock_is_proc.return_value = True
        mock_is_cdp.side_effect = [False, True]
        mock_proc = MagicMock()
        mock_proc.pid = 3333
        mock_proc.poll.return_value = None
        mock_launch.return_value = mock_proc

        res = ensure_browser(port=9222, wait_timeout=2.0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["status"], "launched")
        mock_terminate.assert_not_called()

    @patch("apps.chrome_launcher.ensure_browser")
    def test_15_mcp_launch_browser_unauthenticated_error_propagation(self, mock_ensure):
        """Verifies antigravity_launch_browser sets isError=True on launch/port bind failure."""
        mock_ensure.return_value = {
            "ok": False,
            "status": "cdp_timeout",
            "port": 9222,
            "error": "Chrome launched with PID 1111, but CDP port 9222 was not reachable within 10.0s."
        }

        res = handle_tool_call("antigravity_launch_browser", {"port": 9222, "headless": True})
        self.assertTrue(res.get("isError"))
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("❌ [antigravity_launch_browser] Failed to launch Chrome on port 9222", text)
        self.assertIn("not reachable within 10.0s", text)

    @patch("apps.chrome_launcher.launch_authenticated_chrome")
    def test_16_mcp_launch_browser_authenticated_error_propagation(self, mock_auth_launch):
        """Verifies antigravity_launch_browser authenticated mode sets isError=True on failure."""
        mock_auth_launch.return_value = {
            "ok": False,
            "status": "cdp_timeout",
            "port": 9222,
            "error": "Authenticated Chrome failed to bind port 9222 within timeout."
        }

        res = handle_tool_call("antigravity_launch_browser", {"port": 9222, "authenticated": True})
        self.assertTrue(res.get("isError"))
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("❌ [antigravity_launch_browser] Authenticated Chrome launch failed on port 9222", text)

    @patch("apps.chrome_launcher.ensure_browser")
    def test_17_mcp_launch_browser_success_does_not_set_isError(self, mock_ensure):
        """Verifies antigravity_launch_browser does NOT set isError on success."""
        mock_ensure.return_value = {
            "ok": True,
            "status": "launched",
            "port": 9222,
            "pid": 2222
        }

        res = handle_tool_call("antigravity_launch_browser", {"port": 9222})
        self.assertNotIn("isError", res)
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("🚀 [antigravity_launch_browser] Result for port 9222", text)


if __name__ == "__main__":
    unittest.main()
