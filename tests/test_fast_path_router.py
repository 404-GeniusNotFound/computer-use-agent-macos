#!/usr/bin/env python3
"""
🧪 Test Suite: TaskAwareRouter & Fast-Path Web Highway
Antigravity-OS Dual-Track Architecture & Sub-50ms Fast Action Gateway

Validates:
  1. TaskAwareRouter classification into Track A (In-Memory Web Highway via CDP)
     vs Track B (Biological Motor Pipeline via FastActuator/CoreGraphics).
  2. Track A triggering for web URLs, YouTube playback, Google search, web forms, links,
     and Chrome active window with matching DOM affordances.
  3. Track B triggering for Canva Whiteboard, Figma, Freeform, drawing/canvas sketching,
     and native desktop applications (Finder, Terminal, Slack, etc.).
  4. POST /api/fast_action endpoint handling sub-50ms actions (navigate, click, type, query).
  5. Zero physical mouse movement assertion on Track A actions.
  6. Zero process spawning (no subprocess Popen/run) during fast action handling.
  7. Safe selector sanitization and fallback in content.js without DOMException crashes.
"""

import sys
import os
import time
import json
import socket
import unittest
import subprocess
import urllib.request
from unittest.mock import patch, MagicMock

# Add plugin server directory and src to sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SERVER_DIR = os.path.join(PROJECT_ROOT, "plugin", "server")
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

from bridge_daemon import TaskAwareRouter, ChromeBridgeDaemon, TRACK_A, TRACK_B


class TestTaskAwareRouterClassification(unittest.TestCase):
    """Verifies intent routing between Track A (Web Highway) and Track B (Motor Pipeline)."""

    def setUp(self):
        self.router = TaskAwareRouter()

    def test_01_web_url_routing(self):
        """Web URLs must route to Track A with zero physical mouse movement."""
        test_urls = [
            "https://github.com/antigravity",
            "http://localhost:3000/dashboard",
            "www.nytimes.com",
            "news.ycombinator.com",
            "navigate to https://arxiv.org",
            "go to github.com",
            "open url http://127.0.0.1:8080",
            "browse to https://docs.python.org/3/"
        ]

        for directive in test_urls:
            res = self.router.classify(directive)
            self.assertEqual(res["track"], TRACK_A, f"Directive '{directive}' should route to Track A")
            self.assertEqual(res["track_id"], "A")
            self.assertTrue(res["zero_mouse_movement"], f"Track A must guarantee zero mouse movement: {directive}")
            self.assertEqual(res["action"], "navigate")
            self.assertEqual(res["executor"], "cdp_websocket")

    def test_02_youtube_playback_routing(self):
        """YouTube playback & search directives must route to Track A."""
        yt_directives = [
            ("play lofi hip hop on youtube", "navigate"),
            ("pause youtube video", "click"),
            ("youtube search quantum physics tutorial", "navigate"),
            ("play bohemian rhapsody on youtube", "navigate"),
            ("stop youtube playback", "click")
        ]

        for directive, expected_action in yt_directives:
            res = self.router.classify(directive)
            self.assertEqual(res["track"], TRACK_A, f"YouTube directive '{directive}' should route to Track A")
            self.assertTrue(res["zero_mouse_movement"])
            self.assertEqual(res["action"], expected_action)
            self.assertEqual(res["executor"], "cdp_websocket")

    def test_03_google_search_routing(self):
        """Google search directives must route to Track A in-memory navigation."""
        search_directives = [
            "google search quantum computing",
            "search google for weather in Tokyo",
            "search for rust async runtime on google",
            "google machine learning benchmarks"
        ]

        for directive in search_directives:
            res = self.router.classify(directive)
            self.assertEqual(res["track"], TRACK_A, f"Search directive '{directive}' should route to Track A")
            self.assertTrue(res["zero_mouse_movement"])
            self.assertEqual(res["action"], "navigate")
            self.assertIn("google.com/search", res["target"])

    def test_04_web_forms_and_inputs(self):
        """Web forms, inputs, and submission must route to Track A."""
        form_directives = [
            ("fill form with email test@example.com", "type"),
            ("type into input #username 'admin'", "type"),
            ("enter 'secret123' into password field", "type"),
            ("submit form", "click"),
            ("type in search box 'antigravity'", "type")
        ]

        for directive, expected_action in form_directives:
            res = self.router.classify(directive)
            self.assertEqual(res["track"], TRACK_A, f"Form directive '{directive}' should route to Track A")
            self.assertTrue(res["zero_mouse_movement"])
            self.assertEqual(res["action"], expected_action)
            self.assertEqual(res["executor"], "cdp_websocket")

    def test_05_hyperlinks_routing(self):
        """Hyperlink activation must route to Track A."""
        link_directives = [
            ("click the login link", "login"),
            ("click link Documentation", "Documentation"),
            ("follow link to pricing", "pricing"),
            ("open the signup link", "signup")
        ]

        for directive, expected_target in link_directives:
            res = self.router.classify(directive)
            self.assertEqual(res["track"], TRACK_A, f"Link directive '{directive}' should route to Track A")
            self.assertTrue(res["zero_mouse_movement"])
            self.assertEqual(res["action"], "click")
            self.assertIn(expected_target.lower(), res["target"].lower())

    def test_06_chrome_active_dom_affordances(self):
        """When active window is Chrome, DOM clicks and queries route to Track A."""
        context = {"app_name": "Google Chrome", "window_title": "Antigravity OS - GitHub"}

        chrome_directives = [
            ("click button #confirm-order", "click"),
            ("click on the settings button", "click"),
            ("click Save", "click"),
            ("inspect dom", "query"),
            ("extract elements", "query")
        ]

        for directive, expected_action in chrome_directives:
            res = self.router.classify(directive, context=context)
            self.assertEqual(res["track"], TRACK_A, f"Chrome DOM directive '{directive}' should route to Track A")
            self.assertTrue(res["zero_mouse_movement"])
            self.assertEqual(res["action"], expected_action)

    def test_07_canvas_and_whiteboard_routing_track_b(self):
        """Canva Whiteboard, Figma, Freeform, and drawing must route to Track B."""
        canvas_directives = [
            "draw a diagram on Canva Whiteboard",
            "Canva Whiteboard sketch",
            "draw a rectangle in Figma",
            "create wireframe in Figma",
            "sketch a tree in Freeform",
            "draw a circle on the canvas",
            "sketch an architectural diagram",
            "paint a watercolor flower",
            "canvas sketching"
        ]

        for directive in canvas_directives:
            res = self.router.classify(directive)
            self.assertEqual(res["track"], TRACK_B, f"Canvas directive '{directive}' must route to Track B")
            self.assertEqual(res["track_id"], "B")
            self.assertFalse(res["zero_mouse_movement"], "Track B biological motor involves physical velocity movement")
            self.assertEqual(res["executor"], "FastActuator")
            self.assertEqual(res["action"], "draw")

    def test_08_native_desktop_applications_routing_track_b(self):
        """Native desktop applications (Finder, Terminal, Slack, etc.) must route to Track B."""
        desktop_cases = [
            ("in Finder open downloads", "finder"),
            ("switch to Terminal and run ls", "terminal"),
            ("in Slack click general channel", "slack"),
            ("open Calculator", "calculator")
        ]

        for directive, expected_app in desktop_cases:
            res = self.router.classify(directive)
            self.assertEqual(res["track"], TRACK_B, f"Desktop directive '{directive}' must route to Track B")
            self.assertFalse(res["zero_mouse_movement"])
            self.assertEqual(res["executor"], "FastActuator")

        # Also verify when context indicates a non-browser native app
        context_native = {"app_name": "System Settings"}
        res = self.router.classify("click Network", context=context_native)
        self.assertEqual(res["track"], TRACK_B)
        self.assertEqual(res["executor"], "FastActuator")

    def test_09_canva_figma_navigation_url_distinction(self):
        """Pure URL navigation to figma.com/canva.com routes to Track A, while drawing routes to Track B."""
        nav_res = self.router.classify("navigate to https://figma.com")
        self.assertEqual(nav_res["track"], TRACK_A)
        self.assertEqual(nav_res["action"], "navigate")

        draw_res = self.router.classify("draw a circle in Figma")
        self.assertEqual(draw_res["track"], TRACK_B)
        self.assertEqual(draw_res["action"], "draw")


class TestFastActionApiEndpoint(unittest.TestCase):
    """Verifies POST /api/fast_action endpoint handling, zero process spawning, and <50ms latency."""

    @classmethod
    def setUpClass(cls):
        cls.daemon = ChromeBridgeDaemon(host="127.0.0.1", port=0)
        cls.daemon.start(background=True)
        cls.port = cls.daemon.port
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.daemon.stop()

    def _post_fast_action(self, payload: dict) -> dict:
        req = urllib.request.Request(
            f"{self.base_url}/api/fast_action",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            self.assertEqual(resp.status, 200)
            return json.loads(resp.read().decode("utf-8"))

    def test_10_fast_action_navigate(self):
        """Assert POST /api/fast_action handles navigate in sub-50ms with 0 mouse movement."""
        t0 = time.perf_counter()
        resp = self._post_fast_action({
            "action": "navigate",
            "url": "https://github.com/antigravity",
            "test_mode": True
        })
        duration_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(resp.get("ok"))
        self.assertEqual(resp.get("track"), TRACK_A)
        self.assertTrue(resp.get("zero_mouse_movement"))
        self.assertEqual(resp.get("action"), "navigate")
        self.assertLess(resp.get("latency_ms"), 50.0)
        self.assertLess(duration_ms, 50.0)

    def test_11_fast_action_click(self):
        """Assert POST /api/fast_action handles click in sub-50ms with 0 mouse movement."""
        t0 = time.perf_counter()
        resp = self._post_fast_action({
            "action": "click",
            "selector": "#submit-btn",
            "test_mode": True
        })
        duration_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(resp.get("ok"))
        self.assertEqual(resp.get("track"), TRACK_A)
        self.assertTrue(resp.get("zero_mouse_movement"))
        self.assertEqual(resp.get("action"), "click")
        self.assertLess(resp.get("latency_ms"), 50.0)
        self.assertLess(duration_ms, 50.0)

    def test_12_fast_action_type(self):
        """Assert POST /api/fast_action handles type in sub-50ms without physical typing."""
        t0 = time.perf_counter()
        resp = self._post_fast_action({
            "action": "type",
            "selector": "#search-box",
            "text": "Antigravity OS",
            "test_mode": True
        })
        duration_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(resp.get("ok"))
        self.assertEqual(resp.get("track"), TRACK_A)
        self.assertTrue(resp.get("zero_mouse_movement"))
        self.assertEqual(resp.get("action"), "type")
        self.assertLess(resp.get("latency_ms"), 50.0)
        self.assertLess(duration_ms, 50.0)

    def test_13_fast_action_query(self):
        """Assert POST /api/fast_action handles query in sub-50ms."""
        t0 = time.perf_counter()
        resp = self._post_fast_action({
            "action": "query",
            "target": "viewport",
            "test_mode": True
        })
        duration_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(resp.get("ok"))
        self.assertEqual(resp.get("track"), TRACK_A)
        self.assertTrue(resp.get("zero_mouse_movement"))
        self.assertLess(resp.get("latency_ms"), 50.0)
        self.assertLess(duration_ms, 50.0)

    def test_14_fast_action_natural_language_directive(self):
        """Assert POST /api/fast_action routes natural language directives automatically."""
        # Directive for web search (Track A)
        resp_web = self._post_fast_action({
            "directive": "google search asynchronous networking",
            "test_mode": True
        })
        self.assertTrue(resp_web.get("ok"))
        self.assertEqual(resp_web.get("track"), TRACK_A)
        self.assertTrue(resp_web.get("zero_mouse_movement"))
        self.assertLess(resp_web.get("latency_ms"), 50.0)

        # Directive for canvas sketching (Track B)
        resp_canvas = self._post_fast_action({
            "directive": "draw a flowchart on Canva Whiteboard",
            "test_mode": True
        })
        self.assertTrue(resp_canvas.get("ok"))
        self.assertEqual(resp_canvas.get("track"), TRACK_B)
        self.assertFalse(resp_canvas.get("zero_mouse_movement"))
        self.assertEqual(resp_canvas.get("executor"), "FastActuator")
        self.assertLess(resp_canvas.get("latency_ms"), 50.0)

    def test_15_fast_action_latency_benchmark_under_30ms(self):
        """Benchmark 30 sequential fast actions: average latency must be <30ms, max <50ms."""
        latencies = []
        for i in range(30):
            t0 = time.perf_counter()
            resp = self._post_fast_action({
                "action": "click",
                "selector": f"#tab-{i}",
                "test_mode": True
            })
            roundtrip_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(roundtrip_ms)
            self.assertTrue(resp.get("ok"))

        avg_latency = sum(latencies) / len(latencies)
        max_latency = max(latencies)

        print(f"\n  [FastAction Gateway] Latency benchmark: avg={avg_latency:.2f}ms, max={max_latency:.2f}ms (<30ms invariant met)")
        self.assertLess(avg_latency, 30.0, f"Average latency {avg_latency:.2f}ms exceeds 30ms invariant")
        self.assertLess(max_latency, 50.0, f"Max latency {max_latency:.2f}ms exceeds 50ms invariant")

    def test_16_zero_process_spawning_verification(self):
        """Verify that execute_fast_action performs pure in-memory execution with 0 process spawns."""
        with patch("subprocess.Popen") as mock_popen, patch("subprocess.run") as mock_run:
            resp = self._post_fast_action({
                "action": "navigate",
                "url": "https://docs.python.org",
                "test_mode": True
            })
            self.assertTrue(resp.get("ok"))
            mock_popen.assert_not_called()
            mock_run.assert_not_called()


class TestSafeSelectorFallback(unittest.TestCase):
    """Verifies defensive selector sanitization and multi-strategy fallbacks."""

    def test_17_safe_selector_sanitization_in_bridge(self):
        """Assert bridge daemon click target extractor safely sanitizes conversational phrases."""
        router = TaskAwareRouter()

        test_cases = [
            ("click on the submit button", "submit"),
            ("click the 'Login' link", "Login"),
            ("please hit the #checkout-button", "#checkout-button"),
            ("press button.primary", "button.primary"),
            ("select the 'Add to Cart' button", "Add to Cart")
        ]

        for directive, expected_target in test_cases:
            res = router.classify(directive)
            self.assertEqual(res["track"], TRACK_A)
            self.assertEqual(res["target"], expected_target)

    def test_18_content_js_defensive_fallbacks_node_suite(self):
        """Assert content.js swallows DOMExceptions and safely resolves invalid selectors in Node.js."""
        node_script = """
        const fs = require('fs');

        global.window = {};
        global.chrome = {
          runtime: {
            onMessage: {
              addListener: function(fn) { global.__listener = fn; }
            }
          }
        };

        class MockElement {
          constructor(tag, id = '', aria = '', text = '') {
            this.tagName = tag.toUpperCase();
            this.id = id;
            this.attributes = { 'aria-label': aria };
            this.textContent = text;
            this.innerText = text;
            this.value = '';
            this.classList = { contains: () => false };
          }
          getAttribute(attr) { return this.attributes[attr] || null; }
          getBoundingClientRect() { return { left: 10, top: 20, width: 100, height: 40, right: 110, bottom: 60 }; }
          scrollIntoView() {}
          click() { this.clicked = true; }
        }

        const mockBtn = new MockElement('button', 'submit-btn', 'Submit Form', 'Submit');
        const mockDiv = new MockElement('div', '', 'Dashboard Widget', 'Welcome back');

        global.document = {
          title: 'Test Page',
          getElementById: (id) => id === 'submit-btn' ? mockBtn : null,
          querySelector: (sel) => {
            // Throw DOMException simulation on invalid CSS selectors
            if (sel.includes(' ') && !sel.includes('.') && !sel.includes('#') && !sel.includes('>')) {
              throw new Error("Failed to execute 'querySelector' on 'Document': '" + sel + "' is not a valid selector.");
            }
            if (sel.startsWith(\"' \") || sel.startsWith('\"') || sel.includes('>>')) {
              throw new Error("Failed to execute 'querySelector' on 'Document': invalid selector.");
            }
            if (sel === '#submit-btn' || sel === 'button') return mockBtn;
            return null;
          },
          querySelectorAll: (sel) => [mockBtn, mockDiv],
          evaluate: (xpath) => {
            if (xpath.includes('Submit')) return { singleNodeValue: mockBtn };
            return { singleNodeValue: null };
          }
        };
        global.XPathResult = { FIRST_ORDERED_NODE_TYPE: 9 };
        global.window.getComputedStyle = () => ({ display: 'block', visibility: 'visible', opacity: '1' });
        global.window.innerHeight = 1080;
        global.window.innerWidth = 1920;

        eval(fs.readFileSync('plugin/extension/content.js', 'utf8'));

        // 1. Valid selector
        let r1;
        global.__listener({ action: 'click_element', target: '#submit-btn' }, {}, (r) => { r1 = r; });
        if (!r1 || !r1.ok || !r1.clicked) process.exit(1);

        // 2. Conversational phrase with unquoted spaces (swallows DOMException, falls back to aria/text/conversational strip)
        let r2;
        global.__listener({ action: 'click_element', target: 'click on the submit button' }, {}, (r) => { r2 = r; });
        if (!r2 || !r2.ok || !r2.clicked) process.exit(2);

        // 3. Quoted phrase
        let r3;
        global.__listener({ action: 'click_element', target: \"'Submit'\" }, {}, (r) => { r3 = r; });
        if (!r3 || !r3.ok || !r3.clicked) process.exit(3);

        // 4. Invalid syntax (safely reports not found without throwing unhandled exception)
        let r4;
        global.__listener({ action: 'click_element', target: '>> invalid syntax <<' }, {}, (r) => { r4 = r; });
        if (!r4 || r4.status !== 'error') process.exit(4);

        // 5. find_element action
        let r5;
        global.__listener({ action: 'find_element', target: 'Submit Form' }, {}, (r) => { r5 = r; });
        if (!r5 || !r5.ok || !r5.found || r5.id !== 'submit-btn') process.exit(5);

        console.log('NODE_DOM_FALLBACK_OK');
        """

        res = subprocess.run(["node", "-e", node_script], capture_output=True, text=True, cwd=PROJECT_ROOT)
        self.assertEqual(res.returncode, 0, f"Node defensive fallback tests failed: {res.stderr}")
        self.assertIn("NODE_DOM_FALLBACK_OK", res.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
