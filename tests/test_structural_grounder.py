#!/usr/bin/env python3
"""
🧪 Test Suite: 2-Tier Fused Structural Grounding Engine
Antigravity-OS Perception & Actuation Verification

Comprehensive tests for:
  1. Coordinate Calibration: Universal Transform Matrix, dynamic toolbar offset,
     negative display origins, tuple unpacking, and dictionary/attribute access.
  2. Robust Fuzzy Semantic Matching: Exact match, case/whitespace normalization,
     substring containment, Levenshtein distance typo tolerance, and role filtering.
  3. Mock Extraction & Actuation: DOM & AX candidate resolution, ground_and_locate,
     and ground_and_click with MockFastActuator (dry_run and live actuation).
  4. Sub-Millisecond Matching Latency: Benchmarking 1,000 queries over 200 candidates (<1ms).
  5. MCP Tool Integration: antigravity_ground_and_click tool declaration and execution.

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import json
import time
import unittest
from typing import Dict, Any, List

# Ensure project root, src, and plugin/server are on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
SERVER_DIR = os.path.join(PROJECT_ROOT, "plugin", "server")
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

from perception.structural_grounder import (
    StructuralGrounder, CalibrationResult,
    fast_levenshtein_distance, fast_levenshtein_similarity
)
from mcp_server import list_tools, handle_tool_call


class MockFastActuator:
    """Mock actuator for headless unit testing of StructuralGrounder."""
    def __init__(self):
        self.clicks = []
        self.moves = []

    def left_click(self, x=None, y=None):
        self.clicks.append(("left_click", x, y))

    def mouse_move(self, x, y):
        self.moves.append(("mouse_move", x, y))


class TestCoordinateCalibration(unittest.TestCase):
    """Verifies Universal Transform Matrix coordinate calibration and ergonomics."""

    def setUp(self):
        self.grounder = StructuralGrounder()

    def test_01_universal_transform_equation(self):
        """
        Verify mathematical calibration equation:
            X_screen = X_win + X_client + W_client / 2
            Y_screen = Y_win + H_toolbar + Y_client + H_client / 2
        """
        win_bounds = {'x': 100.0, 'y': 150.0, 'w': 1200.0, 'h': 800.0}
        client_rect = {'x': 405.0, 'y': 715.0, 'w': 135.0, 'h': 44.0}
        toolbar_height = 85.0

        res = self.grounder.calibrate_coordinates(win_bounds, client_rect, toolbar_height)

        expected_x = 100.0 + 405.0 + (135.0 / 2.0)  # 572.5
        expected_y = 150.0 + 85.0 + 715.0 + (44.0 / 2.0)  # 972.0

        self.assertEqual(res.screen_x, expected_x)
        self.assertEqual(res.screen_y, expected_y)
        self.assertEqual(res.center, (expected_x, expected_y))

        # Check screen bounds
        self.assertEqual(res.bounds['x'], 100.0 + 405.0)
        self.assertEqual(res.bounds['y'], 150.0 + 85.0 + 715.0)
        self.assertEqual(res.bounds['w'], 135.0)
        self.assertEqual(res.bounds['h'], 44.0)

    def test_02_negative_display_origin_calibration(self):
        """Verify calibration handles external monitor offsets with negative origins."""
        win_bounds = (-1920.0, -100.0, 1920.0, 1080.0)
        client_rect = (50.0, 80.0, 200.0, 60.0)
        toolbar_height = 0.0

        res = self.grounder.calibrate_coordinates(win_bounds, client_rect, toolbar_height)

        expected_x = -1920.0 + 50.0 + 100.0  # -1770.0
        expected_y = -100.0 + 0.0 + 80.0 + 30.0  # 10.0

        self.assertEqual(res.screen_x, expected_x)
        self.assertEqual(res.screen_y, expected_y)

    def test_03_result_container_unpacking_and_dict_access(self):
        """Verify CalibrationResult supports tuple unpacking, dictionary access, and attributes."""
        win_bounds = {'x': 0.0, 'y': 0.0}
        client_rect = {'x': 200.0, 'y': 300.0, 'w': 50.0, 'h': 50.0}
        res = self.grounder.calibrate_coordinates(win_bounds, client_rect, 85.0)

        # 1. Tuple unpacking: x, y = res
        x, y = res
        self.assertEqual(x, 225.0)
        self.assertEqual(y, 410.0)

        # 2. Dictionary key access
        self.assertEqual(res['screen_x'], 225.0)
        self.assertEqual(res['screen_y'], 410.0)
        self.assertEqual(res['x'], 225.0)
        self.assertEqual(res['y'], 410.0)
        self.assertEqual(res['toolbar_height'], 85.0)

        # 3. Attribute access
        self.assertEqual(res.screen_x, 225.0)
        self.assertEqual(res.screen_y, 410.0)
        self.assertEqual(res.bounds['w'], 50.0)

    def test_04_probe_toolbar_height_fallbacks(self):
        """Verify probe_toolbar_height returns sensible browser default or 0 for native apps."""
        chrome_tb = self.grounder.probe_toolbar_height("Google Chrome")
        self.assertGreater(chrome_tb, 0.0)

        finder_tb = self.grounder.probe_toolbar_height("Finder")
        self.assertEqual(finder_tb, 0.0)


class TestFuzzyMatching(unittest.TestCase):
    """Verifies robust semantic fuzzy matching (exact, substring, Levenshtein, roles)."""

    def setUp(self):
        self.grounder = StructuralGrounder()
        self.candidates = [
            {'id': 'btn-1', 'role': 'button', 'text': 'Insert as new slide'},
            {'id': 'btn-2', 'role': 'button', 'text': 'Share with collaborators'},
            {'id': 'tab-1', 'role': 'tab', 'text': 'Themes and layouts'},
            {'id': 'link-1', 'role': 'link', 'text': 'Help & feedback'},
            {'id': 'btn-3', 'role': 'button', 'text': 'Present slideshow'},
            {'id': 'txt-1', 'role': 'statictext', 'text': 'Insert'}
        ]

    def test_01_exact_match(self):
        """Verify 1.0 exact match score."""
        match = self.grounder.fuzzy_match_target("Insert as new slide", self.candidates)
        self.assertIsNotNone(match)
        self.assertEqual(match['id'], 'btn-1')
        self.assertEqual(match['match_score'], 1.0)

    def test_02_case_and_whitespace_insensitivity(self):
        """Verify case and extra whitespace normalization."""
        match = self.grounder.fuzzy_match_target("   INSERT   as  NEW   slide   ", self.candidates)
        self.assertIsNotNone(match)
        self.assertEqual(match['id'], 'btn-1')
        self.assertEqual(match['match_score'], 1.0)

    def test_03_substring_and_token_containment(self):
        """Verify substring matching matches target candidate."""
        match = self.grounder.fuzzy_match_target("new slide", self.candidates)
        self.assertIsNotNone(match)
        self.assertEqual(match['id'], 'btn-1')
        self.assertGreaterEqual(match['match_score'], 0.8)

    def test_04_levenshtein_typo_tolerance(self):
        """Verify tolerance against OCR / prompt typos via Levenshtein."""
        match = self.grounder.fuzzy_match_target("Insrt as new slid", self.candidates)
        self.assertIsNotNone(match)
        self.assertEqual(match['id'], 'btn-1')
        self.assertGreaterEqual(match['match_score'], 0.8)

    def test_05_role_filtering_and_priority(self):
        """Verify role filter boosts or isolates elements matching requested role."""
        # Query 'Insert': without role, either btn-1 or txt-1 could match. With role='button', btn-1 or button role wins
        match = self.grounder.fuzzy_match_target("Insert", self.candidates, role="button")
        self.assertIsNotNone(match)
        self.assertEqual(match['role'], "button")

    def test_06_unmatched_returns_none(self):
        """Verify completely ungrounded intent returns None."""
        match = self.grounder.fuzzy_match_target("Nonexistent Zebra Widget", self.candidates, threshold=0.5)
        self.assertIsNone(match)


class TestMockExtractionAndActuation(unittest.TestCase):
    """Verifies ground_and_locate and ground_and_click with candidate fixtures and actuator."""

    def setUp(self):
        self.grounder = StructuralGrounder()
        self.mock_actuator = MockFastActuator()
        self.mock_candidates = [
            {
                'id': 'node-slide-btn',
                'role': 'button',
                'text': 'Insert as new slide',
                'rect': {'x': 400.0, 'y': 700.0, 'w': 100.0, 'h': 40.0}
            },
            {
                'id': 'node-share-btn',
                'role': 'button',
                'text': 'Share',
                'rect': {'x': 1100.0, 'y': 20.0, 'w': 80.0, 'h': 32.0}
            }
        ]

    def test_01_ground_and_locate_calibration(self):
        """Verify ground_and_locate calibrates candidate client rect to screen coords."""
        target = self.grounder.ground_and_locate(
            intent="Insert as new slide",
            candidates=self.mock_candidates,
            window_bounds={'x': 100.0, 'y': 100.0},
            toolbar_height=80.0
        )
        self.assertIsNotNone(target)
        # Expected X: 100 + 400 + 50 = 550.0
        # Expected Y: 100 + 80 + 700 + 20 = 900.0
        self.assertEqual(target['screen_x'], 550.0)
        self.assertEqual(target['screen_y'], 900.0)
        self.assertEqual(target['id'], 'node-slide-btn')

    def test_02_ground_and_click_dry_run(self):
        """Verify ground_and_click in dry_run mode performs no physical clicks."""
        res = self.grounder.ground_and_click(
            intent="Share",
            candidates=self.mock_candidates,
            window_bounds={'x': 50.0, 'y': 50.0},
            toolbar_height=70.0,
            dry_run=True,
            actuator=self.mock_actuator
        )
        self.assertTrue(res['ok'])
        self.assertTrue(res['dry_run'])
        self.assertEqual(len(self.mock_actuator.clicks), 0)
        # Expected Share coords: X=50+1100+40 = 1190.0, Y=50+70+20+16 = 156.0
        self.assertEqual(res['coords'], (1190.0, 156.0))

    def test_03_ground_and_click_live_actuation(self):
        """Verify ground_and_click executes click via actuator."""
        res = self.grounder.ground_and_click(
            intent="Insert as new slide",
            candidates=self.mock_candidates,
            window_bounds={'x': 0.0, 'y': 0.0},
            toolbar_height=0.0,
            dry_run=False,
            actuator=self.mock_actuator
        )
        self.assertTrue(res['ok'])
        self.assertFalse(res['dry_run'])
        self.assertEqual(len(self.mock_actuator.clicks), 1)
        action, cx, cy = self.mock_actuator.clicks[0]
        self.assertEqual(action, "left_click")
        self.assertEqual(cx, 450.0)  # 0 + 400 + 50
        self.assertEqual(cy, 720.0)  # 0 + 0 + 700 + 20


class TestSubmillisecondMatchingLatency(unittest.TestCase):
    """Verifies sub-millisecond execution latency invariant for fuzzy matching."""

    def setUp(self):
        self.grounder = StructuralGrounder()
        # Create candidate pool of 200 realistic DOM elements
        self.candidates = []
        verbs = ["Insert", "Delete", "Format", "View", "Tools", "Extensions", "Help", "Share", "Present", "Download"]
        nouns = ["Slide", "Shape", "Table", "Image", "Video", "Chart", "Diagram", "Comment", "Page", "Header"]
        roles = ["button", "menuitem", "tab", "link"]

        idx = 0
        for v in verbs:
            for n in nouns:
                for r in roles[:2]:
                    self.candidates.append({
                        'id': f"node-{idx}",
                        'role': r,
                        'text': f"{v} as new {n}",
                        'rect': {'x': 10.0 * (idx % 20), 'y': 5.0 * idx, 'w': 80.0, 'h': 30.0}
                    })
                    idx += 1

    def test_01_submillisecond_latency_benchmark(self):
        """Verify average fuzzy match latency across 1,000 queries is strictly < 0.5ms."""
        latencies = []
        queries = ["Insert as new Slide", "Format as new Table", "Present as new Chart", "Share as new Video", "Tools as new Diagram"]

        # Warm-up pass to eliminate initial Python interpreter dynamic cache cold-start spike
        for q in queries:
            self.grounder.fuzzy_match_target(q, self.candidates)

        import gc
        gc.collect()
        gc_was_enabled = gc.isenabled()
        gc.disable()
        try:
            for i in range(1000):
                q = queries[i % len(queries)]
                t0 = time.perf_counter()
                match = self.grounder.fuzzy_match_target(q, self.candidates)
                t1 = time.perf_counter()
                latencies.append((t1 - t0) * 1000.0)
                self.assertIsNotNone(match)
        finally:
            if gc_was_enabled:
                gc.enable()

        avg_latency = sum(latencies) / len(latencies)
        max_latency = max(latencies)
        print(f"\n  [StructuralGrounder] Fuzzy match latency ({len(self.candidates)} candidates): avg={avg_latency:.5f}ms, max={max_latency:.5f}ms")

        p99_latency = sorted(latencies)[int(len(latencies) * 0.99)]
        self.assertLess(avg_latency, 0.5, f"Average fuzzy match latency exceeded 0.5ms: {avg_latency}ms")
        self.assertLess(p99_latency, 1.0, f"P99 fuzzy match latency exceeded 1.0ms: {p99_latency}ms")
        self.assertLess(max_latency, 2.5, f"Max fuzzy match latency exceeded 2.5ms: {max_latency}ms")


class TestMCPGroundAndClickTool(unittest.TestCase):
    """Verifies antigravity_ground_and_click tool registration and parameters in mcp_server.py."""

    def test_01_tool_registration_and_schema(self):
        """Verify antigravity_ground_and_click is declared with all required parameters."""
        tools = list_tools()
        names = [t['name'] for t in tools]
        self.assertIn("antigravity_ground_and_click", names)

        tool = next(t for t in tools if t['name'] == "antigravity_ground_and_click")
        schema = tool['inputSchema']
        props = schema['properties']

        # Verify all target parameters
        for param in ["intent", "app_name", "role", "speed_mode", "dry_run"]:
            self.assertIn(param, props, f"Missing parameter: {param}")

        self.assertIn("intent", schema['required'])

    def test_02_handle_tool_call_dry_run(self):
        """Verify calling antigravity_ground_and_click returns formatted content."""
        res = handle_tool_call("antigravity_ground_and_click", {
            "intent": "Insert as new slide",
            "app_name": "Google Chrome",
            "dry_run": True
        })
        self.assertIn("content", res)
        self.assertEqual(res["content"][0]["type"], "text")
        text = res["content"][0]["text"]
        self.assertIn("antigravity_ground_and_click", text)
        self.assertIn("Insert as new slide", text)


def run_tests():
    print("=" * 70)
    print("🎯 Running 2-Tier Fused Structural Grounding Test Suite")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite([
        loader.loadTestsFromTestCase(TestCoordinateCalibration),
        loader.loadTestsFromTestCase(TestFuzzyMatching),
        loader.loadTestsFromTestCase(TestMockExtractionAndActuation),
        loader.loadTestsFromTestCase(TestSubmillisecondMatchingLatency),
        loader.loadTestsFromTestCase(TestMCPGroundAndClickTool)
    ])

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("=" * 70)
    if result.wasSuccessful():
        print(f"✅ ALL {result.testsRun} STRUCTURAL GROUNDER TESTS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print(f"❌ FAILURES: {len(result.failures)}, ERRORS: {len(result.errors)}")
        sys.exit(1)


if __name__ == "__main__":
    run_tests()
