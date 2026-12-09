#!/usr/bin/env python3
"""
🧪 Automated Test Suite: Speed Control, Studio UI, and Antigravity MCP Plugin
Antigravity-OS Universal Test Suite

Covers:
  1. Actuation timing differentials between instant, fast, human, and slow_sketch modes.
  2. Flash-Hogan biological minimum-jerk easing and Viviani Two-Thirds Law curvature deceleration.
  3. Batch execution transit delay scaling across speed modes.
  4. HybridPaintingOrchestrator dynamic step and duration scaling.
  5. Standalone stdio MCP Server tool definitions, schemas, and dispatch handlers.
  6. Studio HTML and Digital Canvas DOM elements, speed selectors, AI preset hooks, and window API.

Exit Code: 0 on 100% assertions green.
"""

import sys
import os
import time
import re
import unittest
from html.parser import HTMLParser

# Ensure project root and src are in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from actuation.fast_actuator import FastActuator, SPEED_PROFILES, compute_bezier_curvature
from creative.hybrid_painter import HybridPaintingOrchestrator, create_synthetic_canvas
from mcp.server import list_tools, handle_tool_call, TOOL_DEFINITIONS


class SimpleDOMParser(HTMLParser):
    """Lightweight DOM validator extracting element IDs, classes, and tags."""
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.classes = set()
        self.tags = set()
        self.buttons = []
        self.inputs = []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        attrs_dict = dict(attrs)
        if 'id' in attrs_dict:
            self.ids.add(attrs_dict['id'])
        if 'class' in attrs_dict:
            for c in attrs_dict['class'].split():
                self.classes.add(c)
        if tag == 'button':
            self.buttons.append(attrs_dict)
        if tag == 'input':
            self.inputs.append(attrs_dict)


class TestSpeedControlTiming(unittest.TestCase):
    """Validates physical and simulation timing differentials across speed modes."""

    def setUp(self):
        self.actuator = FastActuator()
        # Warm up Quartz C bindings and internal modules so one-time initialization doesn't distort timing assertions
        self.actuator.drag(10, 10, 15, 15, steps=2, speed_mode='instant')

    def test_01_drag_speed_mode_timing_hierarchy(self):
        """Verify drag execution time strictly obeys: t_instant < t_fast < t_human < t_slow_sketch."""
        steps = 5

        # Instant mode (~0ms inter-step delay)
        t0 = time.perf_counter()
        res_instant = self.actuator.drag(100, 100, 200, 200, steps=steps, speed_mode='instant')
        t_instant = time.perf_counter() - t0
        self.assertTrue(res_instant['ok'])

        # Fast mode (2-4ms inter-step delay)
        t0 = time.perf_counter()
        res_fast = self.actuator.drag(100, 100, 200, 200, steps=steps, speed_mode='fast')
        t_fast = time.perf_counter() - t0
        self.assertTrue(res_fast['ok'])

        # Human mode (12-18ms inter-step delay)
        t0 = time.perf_counter()
        res_human = self.actuator.drag(100, 100, 200, 200, steps=steps, speed_mode='human')
        t_human = time.perf_counter() - t0
        self.assertTrue(res_human['ok'])

        # Slow sketch mode (30-50ms inter-step delay)
        t0 = time.perf_counter()
        res_slow = self.actuator.drag(100, 100, 200, 200, steps=steps, speed_mode='slow_sketch')
        t_slow = time.perf_counter() - t0
        self.assertTrue(res_slow['ok'])

        # Strict timing inequality assertion
        self.assertLess(t_instant, t_fast, f"Instant ({t_instant*1000:.1f}ms) must be faster than Fast ({t_fast*1000:.1f}ms)")
        self.assertLess(t_fast, t_human, f"Fast ({t_fast*1000:.1f}ms) must be faster than Human ({t_human*1000:.1f}ms)")
        self.assertLess(t_human, t_slow, f"Human ({t_human*1000:.1f}ms) must be faster than Slow Sketch ({t_slow*1000:.1f}ms)")

    def test_02_bezier_stroke_speed_mode_timing_hierarchy(self):
        """Verify Bézier stroke execution time strictly obeys: t_instant < t_fast < t_human < t_slow_sketch."""
        steps = 5
        p0 = (100, 100)
        p1 = (200, 50)
        p2 = (300, 100)

        # Instant mode
        t0 = time.perf_counter()
        res_instant = self.actuator.execute_bezier_stroke(p0, p1, p2, steps=steps, speed_mode='instant')
        t_instant = time.perf_counter() - t0
        self.assertTrue(res_instant['ok'])

        # Fast mode
        t0 = time.perf_counter()
        res_fast = self.actuator.execute_bezier_stroke(p0, p1, p2, steps=steps, speed_mode='fast')
        t_fast = time.perf_counter() - t0
        self.assertTrue(res_fast['ok'])

        # Human mode
        t0 = time.perf_counter()
        res_human = self.actuator.execute_bezier_stroke(p0, p1, p2, steps=steps, speed_mode='human')
        t_human = time.perf_counter() - t0
        self.assertTrue(res_human['ok'])

        # Slow sketch mode
        t0 = time.perf_counter()
        res_slow = self.actuator.execute_bezier_stroke(p0, p1, p2, steps=steps, speed_mode='slow_sketch')
        t_slow = time.perf_counter() - t0
        self.assertTrue(res_slow['ok'])

        # Strict timing hierarchy verification
        self.assertLess(t_instant, t_fast, f"Instant ({t_instant*1000:.1f}ms) must be faster than Fast ({t_fast*1000:.1f}ms)")
        self.assertLess(t_fast, t_human, f"Fast ({t_fast*1000:.1f}ms) must be faster than Human ({t_human*1000:.1f}ms)")
        self.assertLess(t_human, t_slow, f"Human ({t_human*1000:.1f}ms) must be faster than Slow Sketch ({t_slow*1000:.1f}ms)")

    def test_03_viviani_two_thirds_law_curvature_deceleration(self):
        """Verify Viviani Two-Thirds Law slows motor velocity down on high-curvature bends."""
        # 1. Straight flat Bézier (zero curvature)
        p0_flat = (100, 100)
        p1_flat = (200, 100)
        p2_flat = (300, 100)
        res_flat = self.actuator.execute_bezier_stroke(p0_flat, p1_flat, p2_flat, steps=8, speed_mode='human')

        # 2. High-curvature sharp hairpin bend
        p0_sharp = (100, 100)
        p1_sharp = (200, 350)
        p2_sharp = (110, 110)
        res_sharp = self.actuator.execute_bezier_stroke(p0_sharp, p1_sharp, p2_sharp, steps=8, speed_mode='human')

        # Geometric curvature verification
        kappa_flat = compute_bezier_curvature(p0_flat, p1_flat, p2_flat, 0.5)
        kappa_sharp = compute_bezier_curvature(p0_sharp, p1_sharp, p2_sharp, 0.5)
        self.assertAlmostEqual(kappa_flat, 0.0, places=4)
        self.assertGreater(kappa_sharp, 0.005)

        # High-curvature stroke must take longer than flat stroke due to Viviani deceleration + micro-pause
        self.assertGreater(res_sharp['elapsed_ms'], res_flat['elapsed_ms'],
                           f"Sharp curve ({res_sharp['elapsed_ms']}ms) must take longer than flat curve ({res_flat['elapsed_ms']}ms) due to Viviani deceleration.")

    def test_04_batch_transit_pauses(self):
        """Verify execute_batch applies pen-up transit pauses between consecutive strokes."""
        actions = [
            {'action': 'bezier_stroke', 'p0': [100, 100], 'p1': [150, 50], 'p2': [200, 100], 'steps': 3},
            {'action': 'bezier_stroke', 'p0': [250, 100], 'p1': [300, 50], 'p2': [350, 100], 'steps': 3},
        ]

        t0 = time.perf_counter()
        res_instant = self.actuator.execute_batch(actions, speed_mode='instant')
        t_instant = time.perf_counter() - t0

        t0 = time.perf_counter()
        res_human = self.actuator.execute_batch(actions, speed_mode='human')
        t_human = time.perf_counter() - t0

        self.assertTrue(res_instant['ok'])
        self.assertTrue(res_human['ok'])
        # Human mode batch includes 60-120ms transit pause between stroke 1 and stroke 2
        self.assertGreater(t_human, t_instant + 0.05,
                           f"Human mode batch ({t_human*1000:.1f}ms) must include natural transit delay compared to instant ({t_instant*1000:.1f}ms).")

    def test_05_hybrid_orchestrator_speed_mode_scaling(self):
        """Verify HybridPaintingOrchestrator dynamically scales stroke steps and durations per speed mode."""
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600)
        orchestrator = HybridPaintingOrchestrator(dry_run=True)

        report_instant = orchestrator.ground_and_execute_chunk('football', canvas, speed_mode='instant')
        report_fast = orchestrator.ground_and_execute_chunk('football', canvas, speed_mode='fast')
        report_human = orchestrator.ground_and_execute_chunk('football', canvas, speed_mode='human')
        report_slow = orchestrator.ground_and_execute_chunk('football', canvas, speed_mode='slow_sketch')

        self.assertEqual(report_instant['speed_mode'], 'instant')
        self.assertEqual(report_fast['speed_mode'], 'fast')
        self.assertEqual(report_human['speed_mode'], 'human')
        self.assertEqual(report_slow['speed_mode'], 'slow_sketch')

        # Steps scaling check
        seam_instant = report_instant['grounded_strokes'][0]
        seam_human = report_human['grounded_strokes'][0]
        seam_slow = report_slow['grounded_strokes'][0]

        self.assertLessEqual(seam_instant['steps'], seam_human['steps'])
        self.assertLess(seam_human['steps'], seam_slow['steps'])

        # Duration scaling check
        self.assertEqual(seam_instant['duration'], 0.0)
        self.assertGreater(seam_human['duration'], seam_instant['duration'])
        self.assertGreater(seam_slow['duration'], seam_human['duration'])


class TestMCPServer(unittest.TestCase):
    """Validates the standalone stdio MCP server tool definitions and execution handlers."""

    def test_01_tool_definitions_and_schemas(self):
        """Verify all 4 required MCP tools are declared with valid JSON schema properties."""
        tools = list_tools()
        self.assertGreaterEqual(len(tools), 5)

        tool_map = {t['name']: t for t in tools}
        expected_names = [
            'antigravity_draw_canvas',
            'antigravity_mouse_actuate',
            'antigravity_capture_screen',
            'antigravity_inspect_ui',
            'antigravity_browser_actuate'
        ]

        for name in expected_names:
            self.assertIn(name, tool_map, f"Missing required MCP tool: {name}")
            tool = tool_map[name]
            self.assertIn('description', tool)
            self.assertIn('inputSchema', tool)
            schema = tool['inputSchema']
            self.assertEqual(schema.get('type'), 'object')
            self.assertIn('properties', schema)

        # Validate antigravity_draw_canvas schema
        draw_props = tool_map['antigravity_draw_canvas']['inputSchema']['properties']
        self.assertIn('preset', draw_props)
        self.assertIn('speed_mode', draw_props)
        self.assertIn('canvas_origin', draw_props)
        self.assertIn('dry_run', draw_props)
        self.assertIn('human', draw_props['speed_mode']['enum'])

        # Validate antigravity_mouse_actuate schema
        mouse_props = tool_map['antigravity_mouse_actuate']['inputSchema']['properties']
        self.assertIn('action', mouse_props)
        self.assertIn('bezier', mouse_props['action']['enum'])
        self.assertIn('speed_mode', mouse_props)

    def test_02_handle_tool_call_draw_canvas_dry_run(self):
        """Verify antigravity_draw_canvas executes correctly in dry-run mode."""
        res = handle_tool_call('antigravity_draw_canvas', {
            'preset': 'football',
            'speed_mode': 'fast',
            'canvas_origin': '0,0',
            'dry_run': True
        })
        self.assertIn('content', res)
        text = res['content'][0]['text']
        self.assertIn('antigravity_draw_canvas', text)
        self.assertIn('football', text)
        self.assertIn('fast', text)

    def test_03_handle_tool_call_mouse_actuate(self):
        """Verify antigravity_mouse_actuate executes move and click actions."""
        res_move = handle_tool_call('antigravity_mouse_actuate', {'action': 'move', 'x': 50, 'y': 50})
        self.assertIn('content', res_move)
        self.assertIn('Moved cursor to (50, 50)', res_move['content'][0]['text'])

        res_click = handle_tool_call('antigravity_mouse_actuate', {'action': 'click', 'x': 50, 'y': 50})
        self.assertIn('content', res_click)
        self.assertIn('Clicked at (50, 50)', res_click['content'][0]['text'])

    def test_04_handle_tool_call_invalid_tool(self):
        """Verify invalid tool call raises ValueError."""
        with self.assertRaises(ValueError):
            handle_tool_call('non_existent_tool', {})


class TestStudioAndCanvasUI(unittest.TestCase):
    """Validates the DOM elements, speed buttons, AI presets, and JS API hooks in the HTML canvases."""

    def test_01_studio_html_dom_elements(self):
        """Verify examples/studio.html contains all required UI components."""
        studio_path = os.path.join(PROJECT_ROOT, 'examples', 'studio.html')
        self.assertTrue(os.path.exists(studio_path), f"studio.html not found at: {studio_path}")

        with open(studio_path, 'r', encoding='utf-8') as f:
            content = f.read()

        parser = SimpleDOMParser()
        parser.feed(content)

        # 1. Canvas element
        self.assertIn('paintCanvas', parser.ids)
        self.assertIn('canvas-container', parser.ids)

        # 2. Speed mode buttons
        self.assertIn('speedModeSelector', parser.ids)
        self.assertIn('speed-instant', parser.ids)
        self.assertIn('speed-fast', parser.ids)
        self.assertIn('speed-human', parser.ids)
        self.assertIn('speed-slow_sketch', parser.ids)

        # 3. AI Action presets
        self.assertIn('preset-spongebob', parser.ids)
        self.assertIn('preset-bikini-bottom', parser.ids)
        self.assertIn('preset-football', parser.ids)
        self.assertIn('preset-rocket', parser.ids)
        self.assertIn('aiPromptInput', parser.ids)
        self.assertIn('aiDrawBtn', parser.ids)

        # 4. Live telemetry indicators
        self.assertIn('strokeCount', parser.ids)
        self.assertIn('pointCount', parser.ids)
        self.assertIn('velocityGauge', parser.ids)
        self.assertIn('statusBadge', parser.ids)
        self.assertIn('activeSpeedModeBadge', parser.ids)
        self.assertIn('canvasBoundsTelemetry', parser.ids)

        # 5. Brush and Tool controls
        self.assertIn('tool-pencil', parser.ids)
        self.assertIn('tool-eraser', parser.ids)
        self.assertIn('brushSizeSlider', parser.ids)
        self.assertIn('colorPicker', parser.ids)

        # 6. Export and Clear buttons
        self.assertIn('exportPngBtn', parser.ids)
        self.assertIn('exportJsonBtn', parser.ids)
        self.assertIn('clearBtn', parser.ids)

        # 7. JavaScript API Hooks on window
        self.assertIn('window.setSpeedMode', content)
        self.assertIn('window.getSpeedMode', content)
        self.assertIn('window.executePreset', content)
        self.assertIn('window.getCanvasViewportBounds', content)
        self.assertIn('window.__recorded_strokes', content)
        self.assertIn('window.__telemetry', content)

    def test_02_digital_canvas_html_dom_elements(self):
        """Verify examples/digital_canvas.html contains speed mode controls and API hooks."""
        canvas_path = os.path.join(PROJECT_ROOT, 'examples', 'digital_canvas.html')
        self.assertTrue(os.path.exists(canvas_path), f"digital_canvas.html not found at: {canvas_path}")

        with open(canvas_path, 'r', encoding='utf-8') as f:
            content = f.read()

        parser = SimpleDOMParser()
        parser.feed(content)

        # Canvas element
        self.assertIn('paintCanvas', parser.ids)

        # Speed mode controls
        self.assertIn('speedModeSelector', parser.ids)
        self.assertIn('speed-instant', parser.ids)
        self.assertIn('speed-fast', parser.ids)
        self.assertIn('speed-human', parser.ids)
        self.assertIn('speed-slow_sketch', parser.ids)

        # AI Presets
        self.assertIn('preset-spongebob', parser.ids)
        self.assertIn('preset-bikini-bottom', parser.ids)
        self.assertIn('preset-football', parser.ids)
        self.assertIn('preset-rocket', parser.ids)

        # Telemetry
        self.assertIn('strokeCount', parser.ids)
        self.assertIn('pointCount', parser.ids)
        self.assertIn('statusBadge', parser.ids)
        self.assertIn('activeSpeedModeBadge', parser.ids)
        self.assertIn('velocityGauge', parser.ids)

        # JS hooks
        self.assertIn('window.setSpeedMode', content)
        self.assertIn('window.getCanvasViewportBounds', content)


if __name__ == '__main__':
    unittest.main(verbosity=2)
