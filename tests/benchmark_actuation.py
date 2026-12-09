#!/usr/bin/env python3
"""
⚡ Benchmark Suite: Universal Desktop Actuation & Perception
Antigravity-OS Test Automation

Benchmarks:
  1. Batch CGEvent execution speed: Asserts 20 events execute in <100ms in memory.
  2. Native Accessibility element discovery: Asserts discovery latency <50ms.
  3. Action matrix verification: Clicks, drags, keycodes, Unicode text, and hotkeys.
  4. Set-of-Mark (SoM) visual tagger: Contour detection, badge stamping, coordinate mapping.

Exit Code: 0 on 100% assertions green.
"""

import os
import sys
import time
import json
import unittest

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from actuation.fast_actuator import FastActuator
from perception.accessibility import AccessibilityInspector
from perception.som_tagger import SoMTagger
from PIL import Image, ImageDraw


class TestDesktopActuationAndPerception(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actuator = FastActuator()
        cls.inspector = AccessibilityInspector()
        cls.tagger = SoMTagger()

        # Warm up frameworks
        warmup_actions = [{'action': 'mouse_move', 'x': 100, 'y': 100}]
        cls.actuator.execute_batch(warmup_actions)
        cls.inspector.inspect(app_name='Finder')

    def test_01_batch_cgevent_execution_speed(self):
        """Benchmark batch CGEvent execution speed: assert 20 events execute in <100ms."""
        actions = [{'action': 'mouse_move', 'x': 200 + i, 'y': 200 + i} for i in range(20)]

        t0 = time.perf_counter()
        result = self.actuator.execute_batch(actions)
        t1 = time.perf_counter()

        elapsed_ms = (t1 - t0) * 1000.0

        print(f"\n[BENCHMARK 1] 20 Batch CGEvents executed in {elapsed_ms:.3f}ms (reported: {result['elapsed_ms']:.3f}ms)")
        self.assertTrue(result['ok'])
        self.assertEqual(result['count'], 20)
        self.assertLess(elapsed_ms, 100.0, f"Batch CGEvent execution took {elapsed_ms:.2f}ms >= 100ms limit")

    def test_02_accessibility_element_discovery_latency(self):
        """Benchmark accessibility element discovery: assert discovery latency <50ms."""
        t0 = time.perf_counter()
        elements = self.inspector.inspect(app_name='Finder')
        t1 = time.perf_counter()

        latency_ms = (t1 - t0) * 1000.0

        print(f"[BENCHMARK 2] Accessibility element discovery completed in {latency_ms:.3f}ms (elements: {len(elements)})")
        self.assertIsInstance(elements, list)
        self.assertLess(latency_ms, 50.0, f"Accessibility discovery took {latency_ms:.2f}ms >= 50ms limit")

        if elements:
            first = elements[0]
            self.assertIn('role', first)
            self.assertIn('bounds', first)
            self.assertEqual(len(first['bounds']), 4)

    def test_03_actuator_action_matrix(self):
        """Verify individual action dispatching (clicks, drags, keystrokes, hotkeys)."""
        test_macro = [
            {'action': 'mouse_move', 'x': 150, 'y': 150},
            {'action': 'left_click', 'x': 150, 'y': 150},
            {'action': 'right_click', 'x': 150, 'y': 150},
            {'action': 'double_click', 'x': 150, 'y': 150},
            {'action': 'drag', 'start_x': 150, 'start_y': 150, 'end_x': 160, 'end_y': 160, 'steps': 3},
            {'action': 'type_text', 'text': 'Universal Desktop Actuator'},
            {'action': 'key_press', 'key': 'escape'},
            {'action': 'hotkey', 'keys': ['cmd', 'c']}
        ]

        t0 = time.perf_counter()
        res = self.actuator.execute_batch(test_macro)
        t1 = time.perf_counter()

        elapsed_ms = (t1 - t0) * 1000.0
        print(f"[VERIFY 3] Full 8-action macro executed in {elapsed_ms:.3f}ms")
        self.assertTrue(res['ok'])
        self.assertEqual(res['count'], 8)

    def test_04_som_tagger_grounding(self):
        """Verify Set-of-Mark tagger detection, badge stamping, and coordinate mapping format."""
        # Create synthetic UI screenshot
        canvas = Image.new('RGB', (600, 400), color=(245, 247, 250))
        draw = ImageDraw.Draw(canvas)
        # Button 1
        draw.rectangle([30, 30, 160, 70], fill=(37, 99, 235), outline=(29, 78, 216), width=2)
        # Search bar
        draw.rectangle([180, 30, 500, 70], fill=(255, 255, 255), outline=(203, 213, 225), width=2)
        # Card
        draw.rectangle([30, 100, 500, 300], fill=(255, 255, 255), outline=(226, 232, 240), width=1)

        test_img_path = '/tmp/ag_test_canvas.png'
        test_out_path = '/tmp/ag_test_tagged.png'
        canvas.save(test_img_path)

        tagged_img, tag_map = self.tagger.tag_image(test_img_path, output_path=test_out_path)

        print(f"[VERIFY 4] SoM detected {len(tag_map)} visual marks: {list(tag_map.keys())}")
        self.assertGreater(len(tag_map), 0)
        self.assertTrue(os.path.exists(test_out_path))

        first_key = next(iter(tag_map))
        entry = tag_map[first_key]
        for coord_field in ['x', 'y', 'w', 'h', 'center_x', 'center_y']:
            self.assertIn(coord_field, entry)


def run_benchmarks():
    print("=" * 70)
    print("🚀 Running Antigravity-OS Actuation & Perception Benchmarks")
    print("=" * 70)

    suite = unittest.TestLoader().loadTestsFromTestCase(TestDesktopActuationAndPerception)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("=" * 70)
    if result.wasSuccessful():
        print("✅ ALL BENCHMARKS AND ASSERTIONS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print(f"❌ BENCHMARK FAILURES: {len(result.failures)}, ERRORS: {len(result.errors)}")
        sys.exit(1)


if __name__ == '__main__':
    run_benchmarks()
