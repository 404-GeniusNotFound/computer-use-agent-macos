#!/usr/bin/env python3
"""
🧪 Test Suite: HybridPaintingOrchestrator CDP Virtual Actuator & Auto-Raise
Antigravity-OS Universal Creative & Native Subsystem

Validates:
  1. HybridPaintingOrchestrator initialization with engine='virtual_cdp' and mocked CDPActuator.
  2. Routing Bézier strokes to self.cdp_actuator.stroke_bezier(p0, p1, p2, speed_mode=speed_mode).
  3. Routing linear segments to self.cdp_actuator.drag(sx, sy, ex, ey, speed_mode=speed_mode).
  4. Zero physical cursor displacement (0.0px) invariant during CDP actuation.
  5. Dynamic engine selection: engine='auto' selects CDP when available and falls back to hardware when offline.
  6. Explicit engine='hardware' routing to FastActuator.
  7. End-to-end ground_and_execute_chunk with engine='virtual_cdp'.
  8. MCP Server antigravity_draw_canvas exposes 'engine' schema parameter and reports engine_used.
  9. AXDaemon auto-raise and NSRunningApplication frontmost integration in run_playbook and actuate_mark.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from creative.hybrid_painter import HybridPaintingOrchestrator, create_synthetic_canvas
from actuation.cdp_actuator import CDPActuator
from actuation.fast_actuator import FastActuator
from mcp.server import list_tools, handle_tool_call
from daemon.ax_daemon import AXDaemon, get_daemon


class TestHybridPainterCDPInitialization(unittest.TestCase):
    """Unit tests for HybridPaintingOrchestrator engine initialization and fallbacks."""

    def test_01_init_virtual_cdp_with_mock_actuator(self):
        """Verify initialization with engine='virtual_cdp' and mocked CDPActuator."""
        mock_cdp = MagicMock(spec=CDPActuator)
        mock_cdp.is_available.return_value = True

        orch = HybridPaintingOrchestrator(engine='virtual_cdp', cdp_actuator=mock_cdp)
        self.assertEqual(orch.active_engine, 'virtual_cdp')
        self.assertEqual(orch.cdp_actuator, mock_cdp)

    def test_02_init_auto_selecting_cdp_when_available(self):
        """Verify engine='auto' selects virtual_cdp when port 9222 responds / is available."""
        mock_cdp = MagicMock(spec=CDPActuator)
        mock_cdp.is_available.return_value = True

        orch = HybridPaintingOrchestrator(engine='auto', cdp_actuator=mock_cdp)
        self.assertEqual(orch.active_engine, 'virtual_cdp')
        self.assertEqual(orch.cdp_actuator, mock_cdp)

    def test_03_init_auto_fallback_to_hardware_when_offline(self):
        """Verify engine='auto' falls back to 'hardware' when port 9222 does not respond."""
        with patch.object(CDPActuator, 'is_available', return_value=False):
            orch = HybridPaintingOrchestrator(engine='auto')
            self.assertEqual(orch.active_engine, 'hardware')
            self.assertIsNone(orch.cdp_actuator)

    def test_04_init_hardware_explicit(self):
        """Verify explicit engine='hardware' always selects hardware and leaves cdp_actuator None."""
        mock_cdp = MagicMock(spec=CDPActuator)
        mock_cdp.is_available.return_value = True

        orch = HybridPaintingOrchestrator(engine='hardware', cdp_actuator=mock_cdp)
        self.assertEqual(orch.active_engine, 'hardware')
        self.assertIsNone(orch.cdp_actuator)


class TestHybridPainterCDPActuation(unittest.TestCase):
    """Unit tests for stroke routing and zero physical cursor displacement invariant."""

    def setUp(self):
        self.mock_cdp = MagicMock(spec=CDPActuator)
        self.mock_cdp.is_available.return_value = True
        self.mock_cdp.stroke_bezier.return_value = {'ok': True, 'action': 'stroke_bezier', 'steps': 25}
        self.mock_cdp.drag.return_value = {'ok': True, 'action': 'drag', 'steps': 15}

        self.mock_actuator = MagicMock(spec=FastActuator)
        self.mock_actuator.get_cursor_position.return_value = (500.0, 400.0)

        self.orchestrator = HybridPaintingOrchestrator(
            actuator=self.mock_actuator,
            engine='virtual_cdp',
            cdp_actuator=self.mock_cdp,
            default_speed_mode='human',
            dry_run=False
        )

    def test_05_route_bezier_stroke_to_cdp(self):
        """Verify quadratic Bézier curves route to cdp_actuator.stroke_bezier."""
        p0 = (100.0, 200.0)
        p1 = (150.0, 50.0)
        p2 = (200.0, 200.0)

        res = self.orchestrator._execute_single_stroke(
            p0=p0, p1=p1, p2=p2, is_linear=False, speed_mode='human'
        )

        self.assertTrue(res['ok'])
        self.mock_cdp.stroke_bezier.assert_called_once_with(p0, p1, p2, speed_mode='human')
        self.mock_cdp.drag.assert_not_called()
        self.mock_actuator.execute_bezier_stroke.assert_not_called()

    def test_06_route_linear_segment_to_cdp_drag(self):
        """Verify linear segments route to cdp_actuator.drag with correct endpoints."""
        p0 = (100.0, 100.0)
        p1 = (150.0, 150.0)
        p2 = (200.0, 200.0)

        res = self.orchestrator._execute_single_stroke(
            p0=p0, p1=p1, p2=p2, is_linear=True, speed_mode='fast'
        )

        self.assertTrue(res['ok'])
        self.mock_cdp.drag.assert_called_once_with(100.0, 100.0, 200.0, 200.0, speed_mode='fast')
        self.mock_cdp.stroke_bezier.assert_not_called()
        self.mock_actuator.execute_bezier_stroke.assert_not_called()

    def test_07_zero_physical_cursor_displacement_invariant(self):
        """Verify 0.0px physical cursor movement during virtual CDP stroke execution."""
        initial_pos = self.mock_actuator.get_cursor_position()

        # Execute Bézier stroke via CDP
        self.orchestrator._execute_single_stroke((50, 50), (100, 10), (150, 50), is_linear=False)
        pos_after_bezier = self.mock_actuator.get_cursor_position()

        # Execute Drag stroke via CDP
        self.orchestrator._execute_single_stroke((20, 20), (20, 20), (80, 80), is_linear=True)
        pos_after_drag = self.mock_actuator.get_cursor_position()

        # Assert physical hardware cursor position is unchanged (0.0px displacement)
        disp_bezier = ((pos_after_bezier[0] - initial_pos[0]) ** 2 + (pos_after_bezier[1] - initial_pos[1]) ** 2) ** 0.5
        disp_drag = ((pos_after_drag[0] - initial_pos[0]) ** 2 + (pos_after_drag[1] - initial_pos[1]) ** 2) ** 0.5

        self.assertEqual(disp_bezier, 0.0)
        self.assertEqual(disp_drag, 0.0)
        self.assertFalse(self.mock_actuator.execute_bezier_stroke.called)
        self.assertFalse(self.mock_actuator.drag.called)

    def test_08_ground_and_execute_chunk_virtual_cdp(self):
        """Verify full ground_and_execute_chunk routes strokes to CDPActuator."""
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600)
        report = self.orchestrator.ground_and_execute_chunk(
            semantic_goals="football",
            canvas_img_or_path=canvas,
            speed_mode="human"
        )

        self.assertTrue(report['ok'])
        self.assertFalse(report['aborted'])
        self.assertEqual(report['engine_used'], 'virtual_cdp')
        self.assertGreater(report['strokes_executed'], 0)

        # Verify CDP was called for strokes
        total_cdp_calls = self.mock_cdp.stroke_bezier.call_count + self.mock_cdp.drag.call_count
        self.assertEqual(total_cdp_calls, report['strokes_executed'])
        self.assertFalse(self.mock_actuator.execute_bezier_stroke.called)

    def test_09_ground_and_execute_chunk_hardware_mode(self):
        """Verify ground_and_execute_chunk routes to FastActuator when engine is hardware."""
        self.mock_actuator.execute_bezier_stroke.return_value = {'ok': True, 'aborted': False}
        hw_orch = HybridPaintingOrchestrator(
            actuator=self.mock_actuator,
            engine='hardware',
            dry_run=False
        )
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600)
        report = hw_orch.ground_and_execute_chunk(
            semantic_goals="football",
            canvas_img_or_path=canvas,
            speed_mode="fast"
        )

        self.assertTrue(report['ok'])
        self.assertEqual(report['engine_used'], 'hardware')
        self.assertGreater(self.mock_actuator.execute_bezier_stroke.call_count, 0)
        self.assertFalse(self.mock_cdp.stroke_bezier.called)


class TestMCPServerEngineIntegration(unittest.TestCase):
    """Unit tests for antigravity_draw_canvas MCP tool schema and execution."""

    def test_10_tool_schema_exposes_engine_parameter(self):
        """Verify antigravity_draw_canvas schema contains optional engine parameter with correct enum."""
        tools = list_tools()
        draw_tool = next((t for t in tools if t['name'] == 'antigravity_draw_canvas'), None)
        self.assertIsNotNone(draw_tool)

        props = draw_tool['inputSchema']['properties']
        self.assertIn('engine', props)
        engine_prop = props['engine']
        self.assertEqual(engine_prop['type'], 'string')
        self.assertEqual(engine_prop['default'], 'auto')
        self.assertEqual(set(engine_prop['enum']), {'auto', 'virtual_cdp', 'hardware'})

    def test_11_handle_tool_call_reports_engine_used(self):
        """Verify handle_tool_call passes engine and includes '- Engine Used:' in response text."""
        args = {
            'preset': 'football',
            'speed_mode': 'fast',
            'dry_run': True,
            'engine': 'virtual_cdp'
        }
        res = handle_tool_call('antigravity_draw_canvas', args)
        self.assertIn('content', res)
        text = res['content'][0]['text']
        self.assertIn('- Engine Used:', text)
        self.assertIn('virtual_cdp', text)


class TestAXDaemonAutoRaiseIntegration(unittest.TestCase):
    """Unit tests for AXDaemon auto-raise on native apps before input dispatch."""

    def setUp(self):
        self.daemon = AXDaemon(mock=True)

    def test_12_ensure_app_frontmost_mock_mode(self):
        """Verify ensure_app_frontmost returns True in mock mode without throwing."""
        res = self.daemon.ensure_app_frontmost(app_name="Photo Booth", pid=99001)
        self.assertTrue(res)

    def test_13_run_playbook_ensures_frontmost(self):
        """Verify run_playbook triggers ensure_app_frontmost and executes playbook."""
        with patch.object(self.daemon, 'ensure_app_frontmost', wraps=self.daemon.ensure_app_frontmost) as mock_ensure:
            res = self.daemon.run_playbook(app_name="Photo Booth", action="prepare")
            self.assertTrue(res['ok'])
            mock_ensure.assert_called_once_with(app_name="Photo Booth")

    def test_14_actuate_mark_ensures_frontmost_and_zero_displacement(self):
        """Verify actuate_mark ensures frontmost state and verifies 0.0px cursor displacement."""
        # Pre-populate mock marks cache
        self.daemon.index_topmost_window(app_name="Photo Booth")

        with patch.object(self.daemon, 'ensure_app_frontmost', wraps=self.daemon.ensure_app_frontmost) as mock_ensure:
            res = self.daemon.actuate_mark(mark_id=1, action="press", app_name="Photo Booth")
            self.assertTrue(res['ok'])
            self.assertEqual(res['cursor_displacement_px'], 0.0)
            mock_ensure.assert_called_once()


if __name__ == '__main__':
    unittest.main(verbosity=2)
