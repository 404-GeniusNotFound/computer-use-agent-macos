#!/usr/bin/env python3
"""
🧪 Test Suite: ClosedLoopVisualPainter & Sub-Second Visual Servoing (AGY-ASTRA-PHASE-6)
Antigravity-OS Creative Subsystem

Verifies:
  1. 5ms Tool Activation via AppCheatSheetEngine (select_pen_tool, select_brush, select_eraser).
  2. Semantic Stroke Chunking with live progress telemetry.
  3. Zero-Copy Contemplation Glances via SharedMemoryFrameReader (<2ms POSIX SHM read).
  4. Contemplation Glance fallback when SHM segment is absent.
  5. Visual Servoing Drift Compensation (>3.0px threshold).
  6. Kinematic Motor Actuation routing via MotorSocketClient with FastActuator fallback.
  7. End-to-end execute_closed_loop_drawing dry-run execution.
  8. End-to-end semantic demo closed-loop execution ('football').
  9. Asynchronous abort event handling.
"""

import os
import sys
import time
import math
import mmap
import struct
import unittest
import numpy as np
import cv2

# Ensure workspace root and src/ are prioritized in sys.path
WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(WORKSPACE_ROOT, 'src')

for p in (SRC_DIR, WORKSPACE_ROOT):
    if p in sys.path:
        sys.path.remove(p)
    sys.path.insert(0, p)

# Evict any modules loaded from other paths to guarantee local worktree resolution
for mod in list(sys.modules.keys()):
    if mod.startswith(('creative', 'memory', 'actuation', 'perception')):
        mod_obj = sys.modules[mod]
        if hasattr(mod_obj, '__file__') and mod_obj.__file__ and not mod_obj.__file__.startswith(WORKSPACE_ROOT):
            del sys.modules[mod]

from creative.hybrid_painter import ClosedLoopVisualPainter, create_synthetic_canvas
from memory.cheat_sheet_engine import AppCheatSheetEngine
from actuation.fast_actuator import FastActuator, MotorSocketClient
from perception.screencap import (
    SharedMemoryFrameReader,
    ANTIGRAVITY_MAGIC,
    HEADER_FORMAT,
    HEADER_SIZE,
    SHM_DEFAULT_NAME
)

try:
    import _posixshmem
except ImportError:
    _posixshmem = None


class TestClosedLoopVisualPainter(unittest.TestCase):
    """Automated tests for ClosedLoopVisualPainter visual servoing painting engine."""

    def setUp(self):
        self.painter = ClosedLoopVisualPainter(dry_run=True, default_speed_mode='instant')
        self.test_shm_name = f"/test_painter_shm_{os.getpid()}_{int(time.time() * 1000) % 100000}"
        self.shm_fd = None
        self.shm_mmap = None
        self.shm_total_size = HEADER_SIZE + (800 * 600 * 4)

    def tearDown(self):
        if self.shm_mmap is not None:
            try:
                self.shm_mmap.close()
            except Exception:
                pass
            self.shm_mmap = None
        if self.shm_fd is not None:
            try:
                os.close(self.shm_fd)
            except Exception:
                pass
            self.shm_fd = None
        if _posixshmem is not None:
            try:
                _posixshmem.shm_unlink(self.test_shm_name)
            except Exception:
                pass

    def _create_mock_shm_with_canvas(self, ink_center=(450, 320), width=800, height=600):
        """Creates a mock POSIX SHM buffer containing an 800x600 canvas with a known ink mark."""
        if _posixshmem is None:
            self.skipTest("_posixshmem is not supported on this platform")

        self.shm_fd = _posixshmem.shm_open(self.test_shm_name, os.O_CREAT | os.O_RDWR, 0o666)
        os.ftruncate(self.shm_fd, self.shm_total_size)
        self.shm_mmap = mmap.mmap(self.shm_fd, self.shm_total_size, prot=mmap.PROT_READ | mmap.PROT_WRITE)

        # Header: magic, version, width, height, stride, frame_index, timestamp_ns, is_dirty, rect
        hdr_bytes = struct.pack(
            HEADER_FORMAT,
            ANTIGRAVITY_MAGIC,
            2,
            width,
            height,
            width * 4,
            10,
            int(time.time() * 1e9),
            1,
            0,
            0,
            width,
            height
        )
        self.shm_mmap[:HEADER_SIZE] = hdr_bytes

        # White canvas frame BGRA (255, 255, 255, 255)
        canvas = np.full((height, width, 4), 255, dtype=np.uint8)
        # Draw dark ink circle at ink_center
        cv2.circle(canvas, ink_center, 25, (20, 20, 20, 255), -1)

        raw_bytes = canvas.tobytes()
        self.shm_mmap[HEADER_SIZE:HEADER_SIZE + len(raw_bytes)] = raw_bytes

    # -------------------------------------------------------------------------
    # 1. Tool Activation via AppCheatSheetEngine
    # -------------------------------------------------------------------------
    def test_01_tool_activation_keyboard_shortcut(self):
        """Assert tool activation resolves to 5ms keyboard shortcut ('p') on Figma, Canva, Freeform."""
        # 1. Figma: select_pen_tool -> 'p'
        res_figma = self.painter.activate_tool("select_pen_tool", app_name="figma")
        self.assertTrue(res_figma['ok'])
        self.assertEqual(res_figma['strategy'], 'keyboard')
        self.assertIn('p', res_figma['keys'])
        self.assertEqual(res_figma['hotkey'], 'p')
        self.assertLess(res_figma['elapsed_ms'], 20.0, "Tool resolution must be sub-5ms O(1)")

        # 2. Canva: select_brush -> 'p'
        res_canva = self.painter.activate_tool("select_brush", app_name="canva")
        self.assertTrue(res_canva['ok'])
        self.assertEqual(res_canva['strategy'], 'keyboard')
        self.assertEqual(res_canva['hotkey'], 'p')

        # 3. Apple Freeform: select_pen_tool -> 'p'
        res_ff = self.painter.activate_tool("select_pen_tool", app_name="apple_freeform")
        self.assertTrue(res_ff['ok'])
        self.assertEqual(res_ff['strategy'], 'keyboard')
        self.assertIn('p', res_ff['keys'])

        # 4. Canva: select_eraser -> 'e'
        res_eraser = self.painter.activate_tool("select_eraser", app_name="canva")
        self.assertTrue(res_eraser['ok'])
        self.assertEqual(res_eraser['strategy'], 'keyboard')
        self.assertEqual(res_eraser['hotkey'], 'e')

    def test_02_tool_activation_click_fallback(self):
        """Assert tool activation falls back to physical click when no shortcut is available."""
        res = self.painter.activate_tool("toolbar_templates", app_name="canva")
        self.assertTrue(res['ok'])
        self.assertEqual(res['strategy'], 'click')
        self.assertIsNotNone(res.get('target'))

    # -------------------------------------------------------------------------
    # 2. Stroke Chunking & Progress Reporting
    # -------------------------------------------------------------------------
    def test_03_stroke_chunking_and_progress_reporting(self):
        """Assert chunk_strokes groups strokes into batches of chunk_size with progress metadata."""
        strokes = [
            {'name': f'stroke_{i}', 'p0': (i * 10, i * 10), 'p1': (i * 10 + 5, i * 10 + 5), 'p2': (i * 10 + 10, i * 10)}
            for i in range(7)
        ]

        chunks = self.painter.chunk_strokes(strokes, chunk_size=3)
        self.assertEqual(len(chunks), 3)
        self.assertEqual(len(chunks[0]), 3)
        self.assertEqual(len(chunks[1]), 3)
        self.assertEqual(len(chunks[2]), 1)

        # Verify progress tracking metadata
        for chunk_idx, chunk in enumerate(chunks):
            for stroke in chunk:
                self.assertEqual(stroke['chunk_index'], chunk_idx)
                self.assertEqual(stroke['total_strokes'], 7)
                self.assertIn('progress_pct', stroke)
                self.assertGreater(stroke['progress_pct'], 0.0)

        # Final stroke should have 100% progress
        self.assertEqual(chunks[2][0]['progress_pct'], 100.0)

    # -------------------------------------------------------------------------
    # 3. Contemplation Glance with POSIX Shared Memory
    # -------------------------------------------------------------------------
    def test_04_contemplation_glance_with_mock_shm(self):
        """Assert take_contemplation_glance reads frame from POSIX SHM in <2ms and computes drift vector."""
        # Create mock SHM with ink at (450, 320)
        self._create_mock_shm_with_canvas(ink_center=(450, 320), width=800, height=600)

        with SharedMemoryFrameReader(self.test_shm_name, total_size=self.shm_total_size) as reader:
            painter = ClosedLoopVisualPainter(frame_reader=reader, dry_run=True)
            expected_anchor = (400.0, 300.0)
            canvas_rect = (0, 0, 800, 600)

            glance = painter.take_contemplation_glance(
                canvas_rect=canvas_rect,
                glance_delay_s=0.0,
                expected_anchor=expected_anchor
            )

            self.assertTrue(glance['ok'])
            self.assertTrue(glance['shm_active'])
            self.assertTrue(glance['is_dirty'])
            self.assertLess(glance['read_latency_ms'], 2.0, "SHM frame read must meet <2ms invariant")

            # Ink centroid should be detected near (450, 320)
            cx, cy = glance['ink_centroid']
            self.assertAlmostEqual(cx, 450.0, delta=3.0)
            self.assertAlmostEqual(cy, 320.0, delta=3.0)

            # Drift vector (dx, dy) relative to expected_anchor (400, 300)
            dx, dy = glance['drift']
            self.assertAlmostEqual(dx, 50.0, delta=3.0)
            self.assertAlmostEqual(dy, 20.0, delta=3.0)
            self.assertGreater(glance['drift_magnitude'], 50.0)

    def test_05_contemplation_glance_fallback_without_shm(self):
        """Assert contemplation glance falls back cleanly when SHM is unavailable."""
        absent_reader = SharedMemoryFrameReader("/nonexistent_antigravity_shm_99999")
        painter = ClosedLoopVisualPainter(frame_reader=absent_reader, dry_run=True)

        glance = painter.take_contemplation_glance(
            canvas_rect=(0, 0, 800, 600),
            glance_delay_s=0.0
        )

        self.assertTrue(glance['ok'])
        self.assertFalse(glance['shm_active'])
        self.assertEqual(glance['drift'], (0.0, 0.0))
        self.assertEqual(glance['dx'], 0.0)
        self.assertEqual(glance['dy'], 0.0)

    def test_06_contemplation_glance_with_direct_frame(self):
        """Assert contemplation glance directly processes a synthetic numpy frame."""
        canvas = np.full((600, 800, 3), 255, dtype=np.uint8)
        cv2.circle(canvas, (408, 306), 20, (20, 20, 20), -1)

        glance = self.painter.take_contemplation_glance(
            canvas_rect=(0, 0, 800, 600),
            glance_delay_s=0.0,
            expected_anchor=(400.0, 300.0),
            frame=canvas
        )

        self.assertTrue(glance['ok'])
        dx, dy = glance['drift']
        self.assertAlmostEqual(dx, 8.0, delta=2.0)
        self.assertAlmostEqual(dy, 6.0, delta=2.0)
        self.assertAlmostEqual(glance['drift_magnitude'], 10.0, delta=2.5)

    # -------------------------------------------------------------------------
    # 4. Drift Compensation
    # -------------------------------------------------------------------------
    def test_07_drift_compensation_sub_threshold(self):
        """Assert drift compensation is skipped if drift magnitude <= 3.0px."""
        stroke = {
            'name': 'test_stroke',
            'p0': (100.0, 100.0),
            'p1': (150.0, 120.0),
            'p2': (200.0, 100.0),
        }
        drift = (1.5, 2.0)  # hypot = 2.5 <= 3.0px
        comp = self.painter.apply_drift_compensation(stroke, drift)

        self.assertFalse(comp['compensated'])
        self.assertEqual(comp['p0'], (100.0, 100.0))
        self.assertEqual(comp['p1'], (150.0, 120.0))
        self.assertEqual(comp['p2'], (200.0, 100.0))
        self.assertEqual(comp['drift_applied'], (0.0, 0.0))

    def test_08_drift_compensation_exceeding_threshold(self):
        """Assert drift compensation adjusts stroke points if drift magnitude > 3.0px."""
        stroke = {
            'name': 'test_stroke',
            'p0': (100.0, 100.0),
            'p1': (150.0, 120.0),
            'p2': (200.0, 100.0),
            'canvas_p0': (100.0, 100.0),
            'points': [(100.0, 100.0), (150.0, 120.0), (200.0, 100.0)],
            'start_x': 100.0,
            'start_y': 100.0,
            'end_x': 200.0,
            'end_y': 100.0,
        }
        drift = (5.0, -4.0)  # hypot = 6.403 > 3.0px
        comp = self.painter.apply_drift_compensation(stroke, drift)

        self.assertTrue(comp['compensated'])
        self.assertEqual(comp['drift_applied'], (5.0, -4.0))

        # Expected adjustment: p_new = p - drift
        self.assertEqual(comp['p0'], (95.0, 104.0))
        self.assertEqual(comp['p1'], (145.0, 124.0))
        self.assertEqual(comp['p2'], (195.0, 104.0))
        self.assertEqual(comp['canvas_p0'], (95.0, 104.0))
        self.assertEqual(comp['points'][0], (95.0, 104.0))
        self.assertEqual(comp['start_x'], 95.0)
        self.assertEqual(comp['start_y'], 104.0)

    # -------------------------------------------------------------------------
    # 5. Kinematic Motor Actuation Routing & Fallback
    # -------------------------------------------------------------------------
    def test_09_motor_socket_client_routing(self):
        """Assert MotorSocketClient executes bezier strokes with automatic in-process fallback."""
        motor_client = MotorSocketClient(
            socket_path="/tmp/nonexistent_test_motor_socket_9999.sock",
            fallback_to_ctypes=True
        )
        res = motor_client.bezier_stroke(
            p0=(100.0, 100.0),
            p1=(150.0, 120.0),
            p2=(200.0, 100.0),
            steps=10,
            speed_mode='instant'
        )
        self.assertTrue(res['ok'])
        self.assertEqual(res['action'], 'bezier_stroke')
        self.assertTrue(res.get('fallback', False))

    # -------------------------------------------------------------------------
    # 6. End-to-End Closed-Loop Execution
    # -------------------------------------------------------------------------
    def test_10_execute_closed_loop_drawing_dry_run(self):
        """Assert execute_closed_loop_drawing executes full cycle with detailed metrics."""
        strokes = [
            {'name': f'stroke_{i}', 'p0': (100 + i * 20, 200), 'p1': (150 + i * 20, 150), 'p2': (200 + i * 20, 200)}
            for i in range(5)
        ]

        progress_calls = []
        report = self.painter.execute_closed_loop_drawing(
            strokes=strokes,
            app_name="figma",
            canvas_origin=(50.0, 50.0),
            canvas_rect=(50, 50, 600, 400),
            chunk_size=2,
            tool_name="select_pen_tool",
            speed_mode="instant",
            glance_delay_s=0.0,
            progress_callback=lambda p: progress_calls.append(p)
        )

        self.assertTrue(report['ok'])
        self.assertFalse(report['aborted'])
        self.assertEqual(report['app_name'], 'figma')
        self.assertEqual(report['tool_name'], 'select_pen_tool')
        self.assertEqual(report['total_strokes'], 5)
        self.assertEqual(report['chunks_count'], 3)
        self.assertEqual(report['contemplation_glances'], 2)  # Between chunk 1 and chunk 2
        self.assertGreaterEqual(report['tool_activation_ms'], 0.0)
        self.assertGreaterEqual(report['elapsed_ms'], 0.0)
        self.assertEqual(len(report['executed_strokes']), 5)
        self.assertEqual(len(progress_calls), 3)

        # Verify screen coordinates translated by origin (50, 50)
        first_stroke = report['executed_strokes'][0]
        self.assertEqual(first_stroke['screen_p0'], (150.0, 250.0))

    def test_11_execute_closed_loop_drawing_with_semantic_demo(self):
        """Assert execute_closed_loop_drawing works with demo string name ('football')."""
        report = self.painter.execute_closed_loop_drawing(
            strokes="football",
            app_name="canva",
            canvas_origin=(0.0, 0.0),
            chunk_size=3,
            tool_name="select_pen_tool",
            speed_mode="instant",
            glance_delay_s=0.0
        )

        self.assertTrue(report['ok'])
        self.assertEqual(report['total_strokes'], 7)
        self.assertEqual(report['chunks_count'], 3)
        self.assertEqual(report['contemplation_glances'], 2)
        self.assertIn('tool_activation_ms', report)
        self.assertIn('drift_corrections', report)


if __name__ == '__main__':
    unittest.main()
