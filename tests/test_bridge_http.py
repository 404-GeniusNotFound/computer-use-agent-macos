#!/usr/bin/env python3
"""
🧪 Test Suite: Chrome WebSocket & HTTP Dual-Transport Bridge Daemon
Antigravity-OS In-Browser Perception & Actuation Verification

Verifies:
  1. GET /status: Returns 200 OK with JSON {'ok': True, 'clients': ..., 'latest_dom_count': ...}.
  2. GET /inspect_dom: Calls inspect_dom() and returns 200 OK with JSON {'ok': True, 'elements': ...}.
  3. POST /execute_js: Executes script in tab and returns JSON {'ok': True, 'result': ...}.
  4. POST /click: Triggers element click and returns JSON status.
  5. StructuralGrounder Integration: Queries http://127.0.0.1:{port}/inspect_dom via _extract_via_extension_bridge.
  6. StructuralGrounder In-Tab Actuation: POSTs to http://127.0.0.1:{port}/click.
  7. HTTP OPTIONS CORS preflight and 404 handling.
  8. Direct invocation of target symbol ChromeBridgeDaemon._handle_http_request.

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import json
import time
import socket
import unittest
import urllib.request
import urllib.error
from unittest.mock import MagicMock

# Ensure project paths
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in [PROJECT_ROOT, os.path.join(PROJECT_ROOT, "src"), os.path.join(PROJECT_ROOT, "plugin", "server")]:
    if p not in sys.path:
        sys.path.insert(0, p)

from plugin.server.bridge_daemon import ChromeBridgeDaemon, ChromeWebSocketClient
from perception.structural_grounder import StructuralGrounder


class TestBridgeHTTPGateway(unittest.TestCase):
    """Verifies ChromeBridgeDaemon HTTP REST gateway endpoints."""

    def setUp(self):
        # Bind on ephemeral port (port=0) to prevent port collisions
        self.daemon = ChromeBridgeDaemon(host="127.0.0.1", port=0)
        self.daemon.start(background=True)
        # Wait briefly for socket to bind
        time.sleep(0.05)
        self.port = self.daemon.port
        self.base_url = f"http://127.0.0.1:{self.port}"

    def tearDown(self):
        self.daemon.stop()

    def test_01_http_get_status(self):
        """Verify HTTP GET /status returns 200 OK and valid JSON shape."""
        url = f"{self.base_url}/status"
        req = urllib.request.Request(url, headers={"User-Agent": "TestClient/1.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("application/json", resp.headers.get("Content-Type", ""))
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data.get("ok"))
        self.assertIn("clients", data)
        self.assertEqual(data["clients"], 0)
        self.assertIn("latest_dom_count", data)
        self.assertEqual(data["latest_dom_count"], 0)

    def test_02_http_get_inspect_dom(self):
        """Verify HTTP GET /inspect_dom returns 200 OK with elements array."""
        # Populate cached DOM elements on daemon
        sample_elements = [
            {"id": "btn-1", "tag": "button", "role": "button", "text": "Submit Form", "rect": {"x": 10, "y": 20, "w": 80, "h": 30}},
            {"id": "link-1", "tag": "a", "role": "link", "text": "Documentation", "rect": {"x": 100, "y": 20, "w": 120, "h": 20}}
        ]
        self.daemon.latest_dom = sample_elements

        url = f"{self.base_url}/inspect_dom"
        req = urllib.request.Request(url, headers={"User-Agent": "TestClient/1.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data.get("ok"))
        self.assertIn("elements", data)
        self.assertEqual(len(data["elements"]), 2)
        self.assertEqual(data["elements"][0]["id"], "btn-1")
        self.assertEqual(data["elements"][1]["text"], "Documentation")

    def test_03_http_post_execute_js(self):
        """Verify HTTP POST /execute_js passes code to execution engine and returns result."""
        self.daemon.execute_js = MagicMock(return_value={"count": 42, "url": "https://example.org"})

        url = f"{self.base_url}/execute_js"
        payload = json.dumps({"code": "return {count: 42, url: window.location.href};"}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "TestClient/1.0"}
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data.get("ok"))
        self.assertEqual(data.get("result"), {"count": 42, "url": "https://example.org"})
        self.daemon.execute_js.assert_called_once()

    def test_04_http_post_click(self):
        """Verify HTTP POST /click triggers click_element and returns JSON status."""
        self.daemon.click_element = MagicMock(return_value={"ok": True, "status": "ok", "clicked": True})

        url = f"{self.base_url}/click"
        payload = json.dumps({"target": "btn-action-primary"}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": "TestClient/1.0"}
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))

        self.assertTrue(data.get("ok"))
        self.assertEqual(data.get("status"), "ok")
        self.daemon.click_element.assert_called_once_with("btn-action-primary", timeout=3.0)

    def test_05_options_cors_preflight(self):
        """Verify OPTIONS request returns 204 No Content with CORS headers."""
        url = f"{self.base_url}/status"
        req = urllib.request.Request(url, method="OPTIONS")
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 204)
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "*")
            self.assertIn("GET", resp.headers.get("Access-Control-Allow-Methods", ""))

    def test_06_http_404_not_found(self):
        """Verify unknown endpoints return 404 Not Found."""
        url = f"{self.base_url}/unknown_endpoint"
        req = urllib.request.Request(url)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=3.0)
        self.assertEqual(ctx.exception.code, 404)

    def test_07_direct_handle_http_request_method(self):
        """Verify target symbol ChromeBridgeDaemon._handle_http_request directly."""
        self.assertTrue(hasattr(self.daemon, "_handle_http_request"))
        self.assertTrue(callable(self.daemon._handle_http_request))

        # Test socket mock interaction
        mock_sock = MagicMock()
        req_raw = b"GET /status HTTP/1.1\r\nHost: localhost\r\n\r\n"
        self.daemon._handle_http_request(mock_sock, req_raw)

        # Verify response sent through sock.sendall
        mock_sock.sendall.assert_called_once()
        sent_bytes = mock_sock.sendall.call_args[0][0]
        self.assertIn(b"HTTP/1.1 200 OK", sent_bytes)
        self.assertIn(b'"ok": true', sent_bytes)


class TestStructuralGrounderBridgeIntegration(unittest.TestCase):
    """Verifies StructuralGrounder interaction with HTTP Bridge Gateway."""

    def setUp(self):
        self.daemon = ChromeBridgeDaemon(host="127.0.0.1", port=0)
        self.daemon.start(background=True)
        time.sleep(0.05)
        self.port = self.daemon.port
        self.bridge_url = f"http://127.0.0.1:{self.port}"
        self.grounder = StructuralGrounder(bridge_url=self.bridge_url)

    def tearDown(self):
        self.daemon.stop()

    def test_01_extract_via_extension_bridge_http(self):
        """Verify _extract_via_extension_bridge queries HTTP /inspect_dom endpoint."""
        self.daemon.latest_dom = [
            {"id": "btn-download", "tag": "button", "role": "button", "text": "Download Zip", "rect": {"x": 50, "y": 100, "w": 90, "h": 32}}
        ]

        elements = self.grounder._extract_via_extension_bridge()
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]["id"], "btn-download")
        self.assertEqual(elements[0]["text"], "Download Zip")

    def test_02_extract_dom_elements_selects_extension_bridge(self):
        """Verify extract_dom_elements selects Channel 1 (extension_bridge) over HTTP."""
        self.daemon.latest_dom = [
            {"id": "btn-publish", "tag": "button", "role": "button", "text": "Publish Now", "rect": {"x": 200, "y": 40, "w": 100, "h": 35}}
        ]

        elements = self.grounder.extract_dom_elements("Google Chrome")
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]["id"], "btn-publish")
        self.assertEqual(elements[0]["channel"], "extension_bridge")
        self.assertEqual(self.grounder.last_channel_used, "extension_bridge")

    def test_03_actuate_in_tab_via_http_click(self):
        """Verify actuate_in_tab POSTs to /click endpoint."""
        self.daemon.click_element = MagicMock(return_value={"ok": True, "status": "ok", "clicked": True})

        res = self.grounder.actuate_in_tab({"id": "btn-publish", "text": "Publish Now"}, app_name="Google Chrome")
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("channel"), "extension_bridge")
        self.daemon.click_element.assert_called_once_with("btn-publish", timeout=3.0)


if __name__ == "__main__":
    print("=" * 70)
    print("🌐 Running Chrome WebSocket & HTTP Bridge Test Suite")
    print("=" * 70)
    unittest.main(verbosity=2)
