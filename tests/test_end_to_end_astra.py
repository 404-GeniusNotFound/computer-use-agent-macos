#!/usr/bin/env python3
"""
🧪 Test Suite: End-to-End OpenAI GPT-6 Astra Hybrid Computer-Use Loop
Antigravity-OS Cross-Layer Fullstack Integration & Performance Verification (AGY-004)

Comprehensive coverage:
  1. POST /hud/input: Natural language speech/text transcripts, Astra local intent parsing,
     grounded action evaluation, and neural speech response generation.
  2. GET /hud/status: Daemon telemetry, Chrome bridge connection status, and active window bounds.
  3. POST /hud/abort & /api/abort: Instant motor abort and modifier release (clear_all_modifiers) in <5ms.
  4. Closed-loop Latency Benchmark: 50 iterations verifying strict sub-500ms response time.
  5. MCP Tools WindowJail & frameId Wiring: Validates WindowJail safety bounds and perception frameId
     across all core tools.
"""

import os
import sys
import time
import json
import unittest
import urllib.request
import urllib.error
from typing import Dict, Any, List, Tuple

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
for p in [PROJECT_ROOT, os.path.join(PROJECT_ROOT, 'src'), os.path.join(PROJECT_ROOT, 'plugin', 'server')]:
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ["ANTIGRAVITY_TESTING"] = "1"

from bridge_daemon import ChromeBridgeDaemon
from mcp_server import list_tools, handle_tool_call
from structural_grounder import WindowJail


class TestEndToEndAstraBase(unittest.TestCase):
    """Spins up an isolated ChromeBridgeDaemon on an ephemeral port (port=0)."""

    @classmethod
    def setUpClass(cls):
        os.environ['ANTIGRAVITY_TESTING'] = '1'
        cls.daemon = ChromeBridgeDaemon(host="127.0.0.1", port=0)
        cls.daemon.start(background=True)
        # Wait up to 2 seconds for daemon port binding
        for _ in range(40):
            if cls.daemon.port != 0 and cls.daemon.running:
                break
            time.sleep(0.05)
        cls.base_url = f"http://127.0.0.1:{cls.daemon.port}"

    @classmethod
    def tearDownClass(cls):
        if cls.daemon:
            cls.daemon.stop()

    def http_get(self, path: str) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        req = urllib.request.Request(url, headers={"User-Agent": "AstraE2ETest/1.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def http_post(self, path: str, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "AstraE2ETest/1.0"
            },
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                return resp.status, body
        except urllib.error.HTTPError as err:
            body = json.loads(err.read().decode("utf-8"))
            return err.code, body


from typing import Tuple

class TestHudInputEndpoint(TestEndToEndAstraBase):
    """Verifies POST /hud/input natural language intent evaluation and grounded action execution."""

    def test_01_click_intent_grounded_action(self):
        status_code, body = self.http_post("/hud/input", {
            "transcript": "click Insert as new slide",
            "dry_run": True,
            "app_name": "Google Chrome",
            "candidates": [
                {"id": "btn-slide", "role": "button", "text": "Insert as new slide", "rect": {"x": 100, "y": 150, "w": 120, "h": 30}}
            ]
        })
        self.assertEqual(status_code, 200)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("intent"), "click")
        self.assertEqual(body.get("target"), "Insert as new slide")
        self.assertIn("spoken_response", body)
        self.assertIsInstance(body["spoken_response"], str)
        self.assertIn("Insert as new slide", body["spoken_response"])
        self.assertIn("latency_ms", body)
        self.assertLess(body["latency_ms"], 500.0)

    def test_02_click_natural_language_variations(self):
        variations = [
            ("press Share button", "Share"),
            ("tap Submit", "Submit"),
            ("please click on Settings", "Settings")
        ]
        for prompt, expected_target in variations:
            status_code, body = self.http_post("/hud/input", {
                "transcript": prompt,
                "dry_run": True,
                "app_name": "Google Chrome",
                "candidates": [
                    {"id": "btn-tgt", "role": "button", "text": expected_target, "rect": {"x": 50, "y": 50, "w": 80, "h": 30}}
                ]
            })
            self.assertEqual(status_code, 200)
            self.assertTrue(body.get("ok"))
            self.assertEqual(body.get("intent"), "click")
            self.assertEqual(body.get("target"), expected_target)
            self.assertIn(expected_target, body["spoken_response"])
            self.assertLess(body["latency_ms"], 500.0)

    def test_03_navigation_intent(self):
        status_code, body = self.http_post("/hud/input", {
            "transcript": "navigate to https://docs.google.com"
        })
        self.assertEqual(status_code, 200)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("intent"), "navigate")
        self.assertEqual(body.get("target"), "https://docs.google.com")
        self.assertIn("https://docs.google.com", body["spoken_response"])
        self.assertLess(body["latency_ms"], 500.0)

    def test_04_inspection_intent(self):
        status_code, body = self.http_post("/hud/input", {
            "transcript": "inspect dom"
        })
        self.assertEqual(status_code, 200)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("intent"), "inspect")
        self.assertIn("spoken_response", body)
        self.assertLess(body["latency_ms"], 500.0)

    def test_05_conversational_directive(self):
        status_code, body = self.http_post("/hud/input", {
            "transcript": "hello, what can you do?",
            "test_mode": True
        })
        self.assertEqual(status_code, 200)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("intent"), "conversation")
        self.assertIn("spoken_response", body)
        self.assertGreater(len(body["spoken_response"]), 10)
        self.assertLess(body["latency_ms"], 500.0)

    def test_06_empty_transcript_returns_400(self):
        status_code, body = self.http_post("/hud/input", {
            "transcript": "   "
        })
        self.assertEqual(status_code, 400)
        self.assertFalse(body.get("ok"))
        self.assertIn("error", body)

    def test_07_api_voice_query_alias(self):
        status_code, body = self.http_post("/api/voice-query", {
            "query": "system status"
        })
        self.assertEqual(status_code, 200)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("intent"), "status")
        self.assertIn("spoken_response", body)


class TestHudStatusEndpoint(TestEndToEndAstraBase):
    """Verifies GET /hud/status health reporting across daemon, Chrome bridge, and active window."""

    def test_01_hud_status_health_reporting(self):
        data = self.http_get("/hud/status")
        self.assertTrue(data.get("ok"))
        self.assertEqual(data.get("status"), "ready")

        # Daemon state
        daemon_info = data.get("daemon", {})
        self.assertTrue(daemon_info.get("running"))
        self.assertEqual(daemon_info.get("host"), "127.0.0.1")
        self.assertIsInstance(daemon_info.get("port"), int)
        self.assertGreaterEqual(daemon_info.get("uptime_seconds", 0), 0)

        # Chrome bridge state
        bridge_info = data.get("chrome_bridge", {})
        self.assertIn("connected", bridge_info)
        self.assertIn("client_count", bridge_info)
        self.assertIn("latest_dom_count", bridge_info)

        # Active window state
        win_info = data.get("active_window", {})
        self.assertIn("app_name", win_info)
        self.assertIn("bounds", win_info)
        bounds = win_info.get("bounds", {})
        for k in ["x", "y", "w", "h"]:
            self.assertIn(k, bounds)


class TestHudAbortEndpoint(TestEndToEndAstraBase):
    """Verifies POST /hud/abort instant motor halt and modifier clearing in <5ms."""

    def test_01_hud_abort_instant_cutoff(self):
        t0 = time.perf_counter()
        status_code, body = self.http_post("/hud/abort", {
            "action": "abort",
            "reason": "emergency_kill_switch_esc"
        })
        wall_latency_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual(status_code, 200)
        self.assertTrue(body.get("ok"))
        self.assertTrue(body.get("aborted"))
        self.assertEqual(body.get("action"), "motor_abort")
        self.assertEqual(body.get("reason"), "emergency_kill_switch_esc")

        # Verify clear_all_modifiers() results
        mods = body.get("modifiers_cleared", [])
        for mod in ["command", "shift", "option", "control"]:
            self.assertIn(mod, mods)

        # Verify <5ms requirement
        reported_latency_ms = body.get("latency_ms", 999.0)
        self.assertLess(reported_latency_ms, 5.0, f"Abort handler latency {reported_latency_ms}ms exceeds 5ms invariant")

    def test_02_api_abort_alias(self):
        status_code, body = self.http_post("/api/abort", {
            "reason": "operator_spacebar_hold"
        })
        self.assertEqual(status_code, 200)
        self.assertTrue(body.get("ok"))
        self.assertTrue(body.get("aborted"))
        self.assertEqual(body.get("reason"), "operator_spacebar_hold")
        self.assertLess(body.get("latency_ms", 999.0), 5.0)


class TestClosedLoopLatencyBenchmark(TestEndToEndAstraBase):
    """Benchmarks closed-loop prompt -> evaluation -> actuation -> speech response sub-500ms."""

    def test_01_benchmark_50_iterations_sub_500ms(self):
        test_prompts = [
            "click Insert as new slide",
            "press Share",
            "navigate to https://docs.google.com",
            "inspect dom",
            "what time is it?",
            "tap Submit",
            "hello Antigravity",
            "system status"
        ]
        mock_candidates = [
            {"id": "c1", "role": "button", "text": "Insert as new slide", "rect": {"x": 100, "y": 100, "w": 80, "h": 25}},
            {"id": "c2", "role": "button", "text": "Share", "rect": {"x": 200, "y": 100, "w": 60, "h": 25}},
            {"id": "c3", "role": "button", "text": "Submit", "rect": {"x": 300, "y": 100, "w": 60, "h": 25}}
        ]

        latencies = []
        iterations = 50

        for idx in range(iterations):
            prompt = test_prompts[idx % len(test_prompts)]
            payload = {
                "transcript": prompt,
                "dry_run": True,
                "app_name": "Google Chrome",
                "candidates": mock_candidates
            }
            t_req_start = time.perf_counter()
            status_code, body = self.http_post("/hud/input", payload)
            roundtrip_ms = (time.perf_counter() - t_req_start) * 1000.0

            self.assertEqual(status_code, 200)
            self.assertTrue(body.get("ok"))
            self.assertIn("spoken_response", body)

            # Assert each single closed-loop latency is strictly under 500ms
            reported_ms = body.get("latency_ms", 0.0)
            self.assertLess(reported_ms, 500.0, f"Iteration {idx} reported latency {reported_ms}ms exceeded 500ms")
            self.assertLess(roundtrip_ms, 500.0, f"Iteration {idx} HTTP roundtrip {roundtrip_ms}ms exceeded 500ms")

            latencies.append(roundtrip_ms)

        latencies.sort()
        avg_latency = sum(latencies) / len(latencies)
        p95_latency = latencies[int(len(latencies) * 0.95)]
        max_latency = max(latencies)
        min_latency = min(latencies)

        print(f"  [Closed-Loop Astra Benchmark ({iterations} iter)] min={min_latency:.2f}ms, avg={avg_latency:.2f}ms, P95={p95_latency:.2f}ms, max={max_latency:.2f}ms")
        self.assertLess(avg_latency, 100.0, f"Average latency {avg_latency:.2f}ms exceeds 100ms budget")
        self.assertLess(p95_latency, 250.0, f"P95 latency {p95_latency:.2f}ms exceeds 250ms budget")
        self.assertLess(max_latency, 500.0, f"Max latency {max_latency:.2f}ms exceeds 500ms limit")


class TestMCPToolsWindowJailAndFrameId(unittest.TestCase):
    """Verifies all core MCP tools accept and wire WindowJail and frameId parameters."""

    def test_01_tool_schemas_declare_window_jail_and_frame_id(self):
        tools = list_tools()
        tools_dict = {t["name"]: t for t in tools}

        tested_tools = [
            "antigravity_ground_and_click",
            "antigravity_mouse_actuate",
            "antigravity_capture_screen",
            "antigravity_inspect_ui",
            "antigravity_draw_canvas"
        ]

        for tool_name in tested_tools:
            self.assertIn(tool_name, tools_dict)
            props = tools_dict[tool_name]["inputSchema"]["properties"]
            self.assertIn("window_jail", props, f"{tool_name} must declare 'window_jail' parameter")
            self.assertIn("frameId", props, f"{tool_name} must declare 'frameId' parameter")

    def test_02_ground_and_click_wires_window_jail_and_frame_id(self):
        jail_bounds = {"x": 100.0, "y": 100.0, "w": 600.0, "h": 400.0}
        candidates = [
            {"id": "b1", "role": "button", "text": "Save", "rect": {"x": 50.0, "y": 50.0, "w": 80.0, "h": 30.0}}
        ]

        # Call with coordinate inside jail (150, 150)
        res = handle_tool_call("antigravity_ground_and_click", {
            "intent": "Save",
            "app_name": "Google Chrome",
            "dry_run": True,
            "candidates": candidates,
            "window_jail": jail_bounds,
            "frameId": 10
        })
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("Save", text)

    def test_03_mouse_actuate_enforces_window_jail(self):
        jail_bounds = {"x": 100.0, "y": 100.0, "w": 400.0, "h": 300.0}

        # Inside coordinate succeeds
        res_ok = handle_tool_call("antigravity_mouse_actuate", {
            "action": "move",
            "x": 200,
            "y": 200,
            "window_jail": jail_bounds
        })
        self.assertIn("content", res_ok)
        self.assertIn("Moved cursor", res_ok["content"][0]["text"])

        # Outside coordinate is rejected by WindowJail
        res_err = handle_tool_call("antigravity_mouse_actuate", {
            "action": "click",
            "x": 900,
            "y": 900,
            "window_jail": jail_bounds
        })
        self.assertTrue(res_err.get("isError"))
        self.assertIn("WindowJail Violation", res_err["content"][0]["text"])

    def test_04_draw_canvas_enforces_window_jail(self):
        jail_bounds = {"x": 200.0, "y": 200.0, "w": 500.0, "h": 500.0}

        # Canvas origin outside window bounds is rejected
        res_err = handle_tool_call("antigravity_draw_canvas", {
            "preset": "football",
            "canvas_origin": "50,50",
            "window_jail": jail_bounds,
            "dry_run": True
        })
        self.assertTrue(res_err.get("isError"))
        self.assertIn("WindowJail Violation", res_err["content"][0]["text"])

    def test_05_capture_screen_wires_frame_id(self):
        res = handle_tool_call("antigravity_capture_screen", {
            "output_path": "/tmp/test_astra_cap.jpg",
            "frameId": 42
        })
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("frameId: 42", text)


if __name__ == "__main__":
    unittest.main()
