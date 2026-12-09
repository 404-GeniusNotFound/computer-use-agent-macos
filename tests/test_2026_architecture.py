#!/usr/bin/env python3
"""
🧪 Test Suite: 2026 Autonomous Computer-Use Architecture
Antigravity-OS Universal Subsystem Verification

Comprehensive tests for:
  1. ActionChunkBuffer: Action chunking, Flash-Hogan polynomial pacing, Viviani Two-Thirds
     Power Law curvature deceleration, and sub-millisecond interruptible abort listeners (<1ms).
  2. SpatialMemoryGraph: Schema spatial.memory.v1, canvas frame transforms, landmark nodes
     (forehead, chin, left_eye, right_eye, bridge_hub), <1ms anchor retrieval, and JSON persistence.
  3. InvariantSynthesizer: Discrepancy capture, Reflexion diagnostic reasoning, ExpeL declarative
     invariant synthesis, and safe atomic rule commits to rules/AGENTS.md.
  4. MCP Tool Integration: antigravity_spatial_memory registration, actions (register_canvas,
     commit_feature, get_anchor, list_anchors, get_state), and JSON-RPC compliance.

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import json
import time
import shutil
import tempfile
import unittest
from typing import Dict, Any

# Ensure project root and src/ are on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
SERVER_DIR = os.path.join(PROJECT_ROOT, 'plugin', 'server')
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

from actuation.fast_actuator import ActionChunkBuffer, FastActuator, SPEED_PROFILES, compute_bezier_curvature
from memory.spatial_graph import SpatialMemoryGraph
from memory.invariant_synthesizer import InvariantSynthesizer
from mcp_server import list_tools, handle_tool_call, get_spatial_graph


class MockFastActuator:
    """Mock actuator for headless unit testing of ActionChunkBuffer without driving display."""
    def __init__(self):
        self.log = []

    def left_click(self, x=None, y=None):
        self.log.append(('left_click', x, y))

    def right_click(self, x=None, y=None):
        self.log.append(('right_click', x, y))

    def double_click(self, x=None, y=None):
        self.log.append(('double_click', x, y))

    def mouse_move(self, x, y):
        self.log.append(('mouse_move', x, y))

    def mouse_down(self, x=None, y=None, button=0):
        self.log.append(('mouse_down', x, y, button))

    def mouse_up(self, x=None, y=None, button=0):
        self.log.append(('mouse_up', x, y, button))

    def type_text(self, text):
        self.log.append(('type_text', text))

    def key_press(self, key):
        self.log.append(('key_press', key))

    def hotkey(self, keys):
        self.log.append(('hotkey', keys))

    def drag(self, start_x, start_y, end_x, end_y, steps=10, delay_ms=0, speed_mode=None, abort_event=None):
        self.log.append(('drag', start_x, start_y, end_x, end_y))
        if abort_event and abort_event.is_set():
            return {'ok': False, 'aborted': True}
        return {'ok': True, 'aborted': False, 'steps_completed': steps}

    def execute_bezier_stroke(self, p0, p1, p2, steps=20, duration=None, speed_mode=None, abort_event=None):
        self.log.append(('bezier_stroke', p0, p1, p2))
        if abort_event and abort_event.is_set():
            return {'ok': False, 'aborted': True, 'steps_completed': 0, 'last_point': p0, 'elapsed_ms': 0.1}
        return {'ok': True, 'aborted': False, 'steps_completed': steps, 'last_point': p2, 'elapsed_ms': 1.0}

    def execute_batch(self, actions, speed_mode='instant', abort_event=None):
        self.log.append(('execute_batch', len(actions)))
        return {'ok': True, 'count': len(actions), 'elapsed_ms': 0.5}


class TestActionChunkBuffer(unittest.TestCase):
    """Verifies ActionChunkBuffer macro compilation, kinematics, and interruptibility."""

    def setUp(self):
        self.mock_actuator = MockFastActuator()
        self.buffer = ActionChunkBuffer(actuator=self.mock_actuator)

    def test_01_stroke_buffering_and_segmentation(self):
        """Verify adding strokes with 2, 3, and polyline points."""
        # 2-point stroke -> drag
        self.buffer.add_stroke([(100, 100), (200, 200)])
        self.assertEqual(len(self.buffer.actions), 1)
        self.assertEqual(self.buffer.actions[0]['action'], 'drag')

        # 3-point stroke -> quadratic Bézier
        self.buffer.add_stroke([(200, 200), (250, 150), (300, 200)])
        self.assertEqual(len(self.buffer.actions), 2)
        self.assertEqual(self.buffer.actions[1]['action'], 'bezier_stroke')

        # 5-point stroke -> chained quadratic Béziers
        self.buffer.add_stroke([(0, 0), (10, 20), (20, 0), (30, -20), (40, 0)])
        self.assertGreaterEqual(len(self.buffer.actions), 4)

    def test_02_trajectory_compilation_kinematics(self):
        """Verify Flash-Hogan pacing polynomial and Viviani Two-Thirds Law deceleration."""
        self.buffer.clear()
        p0 = (100.0, 100.0)
        p1 = (150.0, 50.0)
        p2 = (200.0, 100.0)
        self.buffer.add_stroke([p0, p1, p2], speed_mode='human')

        compiled = self.buffer.compile_trajectory(speed_mode='human')
        self.assertEqual(len(compiled), 1)
        item = compiled[0]
        self.assertEqual(item['action'], 'compiled_bezier')
        waypoints = item['waypoints']
        self.assertGreater(len(waypoints), 0)

        # 1. Verify Flash-Hogan polynomial progress s(tau) = 10tau^3 - 15tau^4 + 6tau^5
        s_values = [w['s'] for w in waypoints]
        self.assertAlmostEqual(s_values[-1], 1.0, places=2)
        for i in range(len(s_values) - 1):
            self.assertLessEqual(s_values[i], s_values[i + 1])

        # 2. Verify Viviani Two-Thirds Power Law curvature deceleration
        # Higher curvature points must have higher step delay
        curvatures = [w['kappa'] for w in waypoints]
        delays = [w['delay_ms'] for w in waypoints]
        self.assertGreater(max(curvatures), 0.0)
        max_idx = curvatures.index(max(curvatures))
        base_delay = SPEED_PROFILES['human']['step_delay_ms']
        self.assertGreater(delays[max_idx], base_delay)

    def test_03_submillisecond_abort_check_latency(self):
        """Verify abort check overhead is strictly sub-millisecond (< 1.0ms)."""
        latencies = []
        for _ in range(500):
            t0 = time.perf_counter()
            res = self.buffer.execute(abort_listener=lambda: True)
            t1 = time.perf_counter()
            latencies.append((t1 - t0) * 1000.0)
            self.assertTrue(res['aborted'])

        avg_latency = sum(latencies) / len(latencies)
        max_latency = max(latencies)
        print(f"\n  [ActionChunkBuffer] Abort check latency: avg={avg_latency:.5f}ms, max={max_latency:.5f}ms")
        self.assertLess(avg_latency, 0.5)
        self.assertLess(max_latency, 1.0, f"Max abort check latency exceeded 1ms: {max_latency}ms")

    def test_04_execution_and_interruption(self):
        """Verify execution completes normally or aborts mid-stream on trigger."""
        self.buffer.clear()
        self.buffer.add_action({'action': 'click', 'x': 100, 'y': 100})
        self.buffer.add_action({'action': 'click', 'x': 200, 'y': 200})

        # Normal execution
        res_normal = self.buffer.execute()
        self.assertTrue(res_normal['ok'])
        self.assertFalse(res_normal['aborted'])
        self.assertEqual(res_normal['executed_count'], 2)

        # Interrupted execution
        self.buffer.abort()
        res_abort = self.buffer.execute()
        self.assertFalse(res_abort['ok'])
        self.assertTrue(res_abort['aborted'])

        # Reset & clear
        self.buffer.clear()
        self.assertEqual(len(self.buffer.actions), 0)


class TestSpatialMemoryGraph(unittest.TestCase):
    """Verifies SpatialMemoryGraph schema spatial.memory.v1, landmark registration, and <1ms queries."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.storage_path = os.path.join(self.temp_dir, 'canvas_memory.json')
        self.graph = SpatialMemoryGraph(storage_path=self.storage_path)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_canvas_registration(self):
        """Verify canvas bounding box registration and transform calculation."""
        canvas = self.graph.register_canvas(100.0, 150.0, 800.0, 600.0, metadata={"source": "test"})
        self.assertEqual(canvas['x'], 100.0)
        self.assertEqual(canvas['y'], 150.0)
        self.assertEqual(canvas['width'], 800.0)
        self.assertEqual(canvas['height'], 600.0)

    def test_02_commit_features_and_coordinate_transforms(self):
        """Verify committing landmark nodes (forehead, chin, eyes, bridge) and normalized transforms."""
        self.graph.register_canvas(100.0, 100.0, 1000.0, 1000.0)

        landmarks = [
            ("forehead", 0.5, 0.2),
            ("chin", 0.5, 0.8),
            ("left_eye", 0.35, 0.4),
            ("right_eye", 0.65, 0.4),
            ("bridge_hub", 0.5, 0.45)
        ]

        for name, nx, ny in landmarks:
            node = self.graph.commit_feature(name, nx, ny, category="landmark")
            expected_screen_x = 100.0 + nx * 1000.0
            expected_screen_y = 100.0 + ny * 1000.0
            self.assertEqual(node['screen_x'], expected_screen_x)
            self.assertEqual(node['screen_y'], expected_screen_y)

        self.assertEqual(len(self.graph.nodes), 5)

    def test_03_submillisecond_anchor_retrieval(self):
        """Verify anchor coordinate retrieval is strictly sub-millisecond (< 1.0ms)."""
        self.graph.register_canvas(0.0, 0.0, 500.0, 500.0)
        self.graph.commit_feature("forehead", 0.5, 0.2)

        latencies = []
        for _ in range(1000):
            t0 = time.perf_counter()
            anchor = self.graph.get_anchor("forehead")
            t1 = time.perf_counter()
            latencies.append((t1 - t0) * 1000.0)
            self.assertIsNotNone(anchor)

        avg_lat = sum(latencies) / len(latencies)
        max_lat = max(latencies)
        print(f"\n  [SpatialMemoryGraph] Anchor query latency: avg={avg_lat:.5f}ms, max={max_lat:.5f}ms")
        self.assertLess(avg_lat, 0.1)
        self.assertLess(max_lat, 1.0, f"Anchor lookup exceeded 1ms: {max_lat}ms")

        # Test screen coords tuple
        coords = self.graph.get_screen_coords("forehead")
        self.assertEqual(coords, (250.0, 100.0))

    def test_04_serialization_and_schema_validation(self):
        """Verify serialization to canvas_memory.json adhering to spatial.memory.v1."""
        self.graph.register_canvas(50.0, 50.0, 600.0, 400.0)
        self.graph.commit_feature("bridge_hub", 0.5, 0.5)
        self.graph.add_edge("forehead", "bridge_hub", "aligned_with")

        json_str = self.graph.serialize()
        self.assertTrue(os.path.exists(self.storage_path))

        with open(self.storage_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        self.assertEqual(data.get('schema'), 'spatial.memory.v1')
        self.assertIn('nodes', data)
        self.assertIn('canvas', data)
        self.assertIn('bridge_hub', data['nodes'])

        # Reload in new instance
        new_graph = SpatialMemoryGraph(storage_path=self.storage_path)
        self.assertEqual(new_graph.schema if hasattr(new_graph, 'schema') else new_graph.SCHEMA, 'spatial.memory.v1')
        self.assertEqual(new_graph.nodes['bridge_hub']['norm_x'], 0.5)


class TestInvariantSynthesizer(unittest.TestCase):
    """Verifies InvariantSynthesizer ExpeL / Reflexion discrepancy detection and rule commits."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.rules_path = os.path.join(self.temp_dir, 'AGENTS.md')
        # Seed initial rules file
        with open(self.rules_path, 'w', encoding='utf-8') as f:
            f.write("# Global Agent Invariants\n\n## Invariant 1: Existing Base Rule\n")
        self.synthesizer = InvariantSynthesizer(rules_path=self.rules_path)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_record_discrepancy(self):
        """Verify recording runtime execution discrepancies."""
        record = self.synthesizer.record_discrepancy(
            incident_type="coordinate_drift",
            observed="cursor arrived at (120, 240)",
            expected="cursor snaps to anchor (100, 200)",
            context={"dpi_scale": 2.0, "canvas_offset": (100, 200)}
        )
        self.assertTrue(record['id'].startswith("DISC-"))
        self.assertEqual(record['incident_type'], "coordinate_drift")
        self.assertEqual(len(self.synthesizer.get_history()), 1)

    def test_02_synthesize_declarative_invariant(self):
        """Verify Reflexion diagnostic and declarative invariant rule generation."""
        record = self.synthesizer.record_discrepancy(
            incident_type="dpi_scaling_divergence",
            observed="synthetic CGEvent scaled twice",
            expected="1:1 physical coordinate warp",
            context={"screen": "Retina 2x"}
        )
        rule_md = self.synthesizer.synthesize_invariant(record)
        self.assertIn("### Invariant Rule:", rule_md)
        self.assertIn("Autonomous agents **MUST** ensure: 1:1 physical coordinate warp", rule_md)
        self.assertIn("Agents are **STRICTLY FORBIDDEN** from allowing: synthetic CGEvent scaled twice", rule_md)
        self.assertIn("Root cause diagnostic", record['diagnostic'])

    def test_03_safe_atomic_commit_and_deduplication(self):
        """Verify atomic commit to rules file, section preservation, and deduplication."""
        record = self.synthesizer.record_discrepancy(
            incident_type="event_tap_dropped",
            observed="mouseup dropped during high-frequency burst",
            expected="explicit micro-sleep before release"
        )
        rule_md = self.synthesizer.synthesize_invariant(record)

        ok1 = self.synthesizer.commit_to_rules(rule_md, category="Actuation")
        self.assertTrue(ok1)

        with open(self.rules_path, 'r', encoding='utf-8') as f:
            content = f.read()

        self.assertIn("Existing Base Rule", content)
        self.assertIn("## Invariants: Actuation", content)
        self.assertIn("Event Tap Dropped Safeguard", content)

        # Deduplication test: re-committing identical rule must not duplicate
        ok2 = self.synthesizer.commit_to_rules(rule_md, category="Actuation")
        self.assertTrue(ok2)

        with open(self.rules_path, 'r', encoding='utf-8') as f:
            content2 = f.read()

        self.assertEqual(content.count("Event Tap Dropped Safeguard"), 1)
        self.assertEqual(content2.count("Event Tap Dropped Safeguard"), 1)


class TestMCPSpatialMemoryTool(unittest.TestCase):
    """Verifies antigravity_spatial_memory tool registration, actions, and MCP format."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.storage_path = os.path.join(self.temp_dir, 'test_mcp_canvas_memory.json')

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_01_tool_registration(self):
        """Verify antigravity_spatial_memory tool is declared in list_tools()."""
        tools = list_tools()
        tool_names = [t['name'] for t in tools]
        self.assertIn("antigravity_spatial_memory", tool_names)

        spatial_tool = next(t for t in tools if t['name'] == "antigravity_spatial_memory")
        self.assertIn("inputSchema", spatial_tool)
        actions = spatial_tool['inputSchema']['properties']['action']['enum']
        for act in ["get_anchor", "commit_feature", "register_canvas", "list_anchors", "get_state"]:
            self.assertIn(act, actions)

    def test_02_register_canvas_call(self):
        """Test handle_tool_call with register_canvas action."""
        res = handle_tool_call("antigravity_spatial_memory", {
            "action": "register_canvas",
            "x": 200.0,
            "y": 150.0,
            "width": 1200.0,
            "height": 900.0,
            "storage_path": self.storage_path
        })
        self.assertIn("content", res)
        self.assertEqual(res["content"][0]["type"], "text")
        self.assertIn("Canvas registered", res["content"][0]["text"])

    def test_03_commit_feature_and_get_anchor_call(self):
        """Test handle_tool_call with commit_feature and <1ms get_anchor retrieval."""
        # 1. Commit feature
        res_commit = handle_tool_call("antigravity_spatial_memory", {
            "action": "commit_feature",
            "name": "bridge_hub",
            "norm_x": 0.5,
            "norm_y": 0.4,
            "storage_path": self.storage_path
        })
        self.assertIn("Feature committed", res_commit["content"][0]["text"])

        # 2. Get anchor
        res_anchor = handle_tool_call("antigravity_spatial_memory", {
            "action": "get_anchor",
            "name": "bridge_hub",
            "storage_path": self.storage_path
        })
        self.assertIn("Anchor found", res_anchor["content"][0]["text"])
        self.assertIn("bridge_hub", res_anchor["content"][0]["text"])

    def test_04_list_anchors_and_get_state_call(self):
        """Test handle_tool_call with list_anchors and get_state actions."""
        handle_tool_call("antigravity_spatial_memory", {
            "action": "commit_feature",
            "name": "left_eye",
            "norm_x": 0.35,
            "norm_y": 0.45,
            "storage_path": self.storage_path
        })

        res_list = handle_tool_call("antigravity_spatial_memory", {
            "action": "list_anchors",
            "storage_path": self.storage_path
        })
        self.assertIn("left_eye", res_list["content"][0]["text"])

        res_state = handle_tool_call("antigravity_spatial_memory", {
            "action": "get_state",
            "storage_path": self.storage_path
        })
        self.assertIn("spatial.memory.v1", res_state["content"][0]["text"])


def run_tests():
    print("=" * 70)
    print("🚀 Running 2026 Autonomous Computer-Use Architecture Test Suite")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite([
        loader.loadTestsFromTestCase(TestActionChunkBuffer),
        loader.loadTestsFromTestCase(TestSpatialMemoryGraph),
        loader.loadTestsFromTestCase(TestInvariantSynthesizer),
        loader.loadTestsFromTestCase(TestMCPSpatialMemoryTool)
    ])

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("=" * 70)
    if result.wasSuccessful():
        print(f"✅ ALL {result.testsRun} 2026 ARCHITECTURE TESTS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print(f"❌ FAILURES: {len(result.failures)}, ERRORS: {len(result.errors)}")
        sys.exit(1)


if __name__ == '__main__':
    run_tests()
