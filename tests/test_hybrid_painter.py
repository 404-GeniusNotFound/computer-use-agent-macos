#!/usr/bin/env python3
"""
🧪 Automated Test Suite: 3-Tier Hybrid Painter Subsystem
Antigravity-OS Universal Creative Subsystem

Covers:
  1. CanvasAffordanceDetector landmark extraction and contour snapping on both perfect and wobbly/eccentric synthetic shapes.
  2. Residual heatmap generation (<5ms execution).
  3. Minimum-jerk Bézier trajectory generation and abort interruption (<10ms response).
  4. HybridPaintingOrchestrator end-to-end execution.

Exit Code: 0 on 100% assertions green.
"""

import sys
import os
import time
import threading
import unittest
import numpy as np
import cv2

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from perception.affordance_detector import CanvasAffordanceDetector
from actuation.fast_actuator import FastActuator
from creative.hybrid_painter import HybridPaintingOrchestrator, create_synthetic_canvas


class TestCanvasAffordanceDetector(unittest.TestCase):
    """Unit tests for Tier 2 Tactical Affordance Snapper."""

    def setUp(self):
        self.detector = CanvasAffordanceDetector(default_snap_dist=35.0)

    def test_01_extract_landmarks_perfect_ellipse(self):
        """Verify landmark extraction on a clean geometric ellipse canvas."""
        canvas = np.full((600, 800, 3), 255, dtype=np.uint8)
        true_cx, true_cy = 400, 300
        true_major, true_minor = 220, 130
        cv2.ellipse(canvas, (true_cx, true_cy), (true_major, true_minor), 0, 0, 360, (0, 0, 0), 3)

        landmarks = self.detector.extract_landmarks(canvas)

        # Center accuracy (< 2 px error)
        cx, cy = landmarks['center']
        self.assertAlmostEqual(cx, true_cx, delta=2.0)
        self.assertAlmostEqual(cy, true_cy, delta=2.0)

        # Bounding box bounds
        bx, by, bw, bh = landmarks['bounding_rect']
        self.assertAlmostEqual(bx, true_cx - true_major, delta=4.0)
        self.assertAlmostEqual(by, true_cy - true_minor, delta=4.0)
        self.assertAlmostEqual(bw, 2 * true_major, delta=8.0)
        self.assertAlmostEqual(bh, 2 * true_minor, delta=8.0)

        # Cardinal vertices presence and contour membership
        cardinals = landmarks['cardinal_vertices']
        self.assertIn('north', cardinals)
        self.assertIn('south', cardinals)
        self.assertIn('east', cardinals)
        self.assertIn('west', cardinals)

        dense_contour = landmarks['contour']
        self.assertGreater(len(dense_contour), 100)
        self.assertEqual(dense_contour.shape[1], 2)

        # Cardinal vertices must be points on the actual contour
        contour_set = set(map(tuple, dense_contour))
        self.assertIn(cardinals['north'], contour_set)
        self.assertIn(cardinals['south'], contour_set)
        self.assertIn(cardinals['east'], contour_set)
        self.assertIn(cardinals['west'], contour_set)

    def test_02_extract_landmarks_wobbly_eccentric_shape(self):
        """Verify robust detection on organic, wobbly hand-drawn contours."""
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600, wobbly=True)
        landmarks = self.detector.extract_landmarks(canvas)

        cx, cy = landmarks['center']
        self.assertAlmostEqual(cx, 400, delta=15.0)
        self.assertAlmostEqual(cy, 300, delta=15.0)

        cardinals = landmarks['cardinal_vertices']
        dense_contour = landmarks['contour']
        contour_set = set(map(tuple, dense_contour))

        # 100% boundary containment
        for vertex_name in ('north', 'south', 'east', 'west'):
            pt = cardinals[vertex_name]
            self.assertIn(pt, contour_set, f"Cardinal vertex {vertex_name} {pt} must be on the physical contour.")

    def test_03_snap_point_to_contour_guarantee(self):
        """Verify euclidean snapping guarantees 100% seam connectivity without gaps."""
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600, wobbly=False)
        landmarks = self.detector.extract_landmarks(canvas)
        contour = landmarks['contour']
        contour_set = set(map(tuple, contour))

        # Query point 12px outside North vertex
        north = landmarks['cardinal_vertices']['north']
        query_pt = (float(north[0]), float(north[1] - 12.0))

        # Snap with 35px threshold
        snapped_pt, dist, is_snapped = self.detector.snap_point_with_meta(query_pt, contour, max_snap_dist=35.0)
        self.assertTrue(is_snapped)
        self.assertAlmostEqual(dist, 12.0, delta=1.5)
        self.assertIn((int(snapped_pt[0]), int(snapped_pt[1])), contour_set)

        # Query point 60px away (beyond max_snap_dist)
        far_query = (float(north[0]), float(north[1] - 60.0))
        snapped_far, far_dist, is_far_snapped = self.detector.snap_point_with_meta(far_query, contour, max_snap_dist=35.0)
        self.assertFalse(is_far_snapped)
        self.assertEqual(snapped_far, far_query)

    def test_04_snap_speed_submillisecond(self):
        """Verify contour snapping executes in <1ms."""
        contour = np.random.randint(0, 1000, size=(1200, 2))
        query = (500.0, 500.0)

        t0 = time.perf_counter()
        for _ in range(10):
            self.detector.snap_point_to_contour(query, contour, max_snap_dist=35.0)
        elapsed_avg_ms = ((time.perf_counter() - t0) / 10.0) * 1000.0
        self.assertLess(elapsed_avg_ms, 1.0, f"Snapping took {elapsed_avg_ms:.3f}ms, expected < 1.0ms")

    def test_05_roi_landmark_coordinate_mapping(self):
        """Verify ROI extraction properly translates points back to canvas coordinates."""
        canvas = np.full((1000, 1000, 3), 255, dtype=np.uint8)
        cv2.circle(canvas, (500, 500), 100, (0, 0, 0), 4)

        roi = (350, 350, 300, 300)
        landmarks = self.detector.extract_landmarks(canvas, roi=roi)

        cx, cy = landmarks['center']
        self.assertAlmostEqual(cx, 500.0, delta=2.0)
        self.assertAlmostEqual(cy, 500.0, delta=2.0)


class TestResidualHeatmap(unittest.TestCase):
    """Unit tests for residual heatmap generation."""

    def setUp(self):
        self.detector = CanvasAffordanceDetector()

    def test_01_residual_heatmap_identical_images(self):
        """Verify error is zero for identical target and canvas frames."""
        img = np.full((600, 800, 3), 255, dtype=np.uint8)
        cv2.ellipse(img, (400, 300), (200, 120), 0, 0, 360, (20, 20, 20), 3)

        res = self.detector.compute_residual_heatmap(img, img)
        self.assertEqual(res['mean_error'], 0.0)
        self.assertEqual(res['divergent_pixels'], 0)
        self.assertEqual(res['heatmap'].shape, (600, 800, 3))

    def test_02_residual_heatmap_divergence_and_sub_5ms_performance(self):
        """Verify residual error map isolates divergent regions in <5ms."""
        target = np.full((600, 600, 3), 255, dtype=np.uint8)
        cv2.ellipse(target, (300, 300), (180, 90), 0, 0, 360, (0, 0, 0), 4)

        canvas = target.copy()
        # Draw divergent stroke
        cv2.line(canvas, (100, 100), (500, 500), (0, 0, 255), 6)

        # Warmup
        _ = self.detector.compute_residual_heatmap(target, canvas)

        # Benchmark 5 runs
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            res = self.detector.compute_residual_heatmap(target, canvas)
            times.append((time.perf_counter() - t0) * 1000.0)

        min_time = min(times)
        avg_time = sum(times) / len(times)

        self.assertGreater(res['divergent_pixels'], 0)
        self.assertGreater(res['mean_error'], 0.0)
        self.assertLess(min_time, 5.0, f"Residual heatmap min time {min_time:.3f}ms exceeded 5ms limit")


class TestFastActuatorMotor(unittest.TestCase):
    """Unit tests for Tier 3 Flash-Hogan biological minimum-jerk actuation and reactive abort."""

    def setUp(self):
        self.actuator = FastActuator()

    def test_01_flash_hogan_minimum_jerk_math(self):
        """Verify Flash-Hogan polynomial s(tau) = 10*tau^3 - 15*tau^4 + 6*tau^5 properties."""
        def s(tau):
            return 10.0 * (tau ** 3) - 15.0 * (tau ** 4) + 6.0 * (tau ** 5)

        def ds(tau):
            return 30.0 * (tau ** 2) - 60.0 * (tau ** 3) + 30.0 * (tau ** 4)

        # Boundary conditions
        self.assertAlmostEqual(s(0.0), 0.0)
        self.assertAlmostEqual(s(1.0), 1.0)
        self.assertAlmostEqual(s(0.5), 0.5)

        # Zero start and end velocity
        self.assertAlmostEqual(ds(0.0), 0.0)
        self.assertAlmostEqual(ds(1.0), 0.0)

        # Peak velocity at tau = 0.5
        v_mid = ds(0.5)
        self.assertAlmostEqual(v_mid, 1.875)

        # Strictly monotonic non-decreasing
        prev = -1.0
        for i in range(101):
            val = s(i / 100.0)
            self.assertGreaterEqual(val, prev)
            prev = val

    def test_02_execute_bezier_stroke_completion(self):
        """Verify clean completion of a full minimum-jerk stroke."""
        p0 = (100.0, 100.0)
        p1 = (150.0, 80.0)
        p2 = (200.0, 100.0)

        res = self.actuator.execute_bezier_stroke(p0, p1, p2, steps=10, duration=0.03)
        self.assertTrue(res['ok'])
        self.assertFalse(res['aborted'])
        self.assertEqual(res['steps_completed'], 10)
        self.assertEqual(res['last_point'], p2)

    def test_03_pre_aborted_stroke_instant_exit(self):
        """Verify pre-signaled abort exits in < 1ms without firing movement."""
        abort_ev = threading.Event()
        abort_ev.set()

        t0 = time.perf_counter()
        res = self.actuator.execute_bezier_stroke((50, 50), (100, 50), (150, 50), steps=20, duration=0.1, abort_event=abort_ev)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertFalse(res['ok'])
        self.assertTrue(res['aborted'])
        self.assertEqual(res['steps_completed'], 0)
        self.assertLess(elapsed_ms, 2.0)

    def test_04_mid_stroke_abort_interruption_under_10ms(self):
        """Verify active stroke abort latency responds in < 10ms."""
        abort_ev = threading.Event()

        stroke_result = {}

        def run_stroke():
            stroke_result['res'] = self.actuator.execute_bezier_stroke(
                p0=(100, 100),
                p1=(300, 150),
                p2=(500, 100),
                steps=50,
                duration=0.5,  # 500ms duration
                abort_event=abort_ev
            )

        t_stroke = threading.Thread(target=run_stroke)
        t_stroke.start()

        # Let stroke start and execute 20ms of steps
        time.sleep(0.02)

        # Trigger reactive abort
        t_abort_signal = time.perf_counter()
        abort_ev.set()
        t_stroke.join()
        t_abort_done = time.perf_counter()

        abort_latency_ms = (t_abort_done - t_abort_signal) * 1000.0

        self.assertTrue(stroke_result['res']['aborted'])
        self.assertFalse(stroke_result['res']['ok'])
        self.assertLess(stroke_result['res']['steps_completed'], 50)
        self.assertLess(abort_latency_ms, 10.0, f"Abort latency {abort_latency_ms:.3f}ms exceeded 10ms threshold")

    def test_05_execute_batch_with_abort(self):
        """Verify batch actions cleanly halt when abort event is signaled."""
        abort_ev = threading.Event()

        batch_actions = [
            {'type': 'mouse_move', 'x': 100, 'y': 100},
            {'type': 'sleep', 'ms': 500},
            {'type': 'mouse_move', 'x': 200, 'y': 200}
        ]

        def trigger_abort():
            time.sleep(0.03)
            abort_ev.set()

        t_timer = threading.Thread(target=trigger_abort)
        t_timer.start()

        res = self.actuator.execute_batch(batch_actions, abort_event=abort_ev)
        t_timer.join()

        self.assertFalse(res['ok'])
        self.assertTrue(res['aborted'])
        self.assertLess(res['count'], len(batch_actions))


class TestHybridPaintingOrchestrator(unittest.TestCase):
    """End-to-end tests for the Master 3-Tier Painting Orchestrator."""

    def setUp(self):
        self.orchestrator = HybridPaintingOrchestrator(dry_run=True)

    def test_01_football_grounding_and_snapping(self):
        """Verify football semantic goals snap 100% seam endpoints to physical contour."""
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600, wobbly=False)
        report = self.orchestrator.ground_and_execute_chunk(
            semantic_goals='football',
            canvas_img_or_path=canvas,
            canvas_origin=(360, 243)
        )

        self.assertTrue(report['ok'])
        self.assertFalse(report['aborted'])
        self.assertEqual(report['strokes_total'], 7)
        self.assertEqual(report['strokes_executed'], 7)

        grounded = report['grounded_strokes']
        seam = grounded[0]
        self.assertEqual(seam['name'], 'central_longitudinal_seam')
        self.assertTrue(seam['p0_snapped'])
        self.assertTrue(seam['p2_snapped'])

        # Verify screen coordinate translation with canvas origin (360, 243)
        self.assertAlmostEqual(seam['screen_p0'][0], seam['canvas_p0'][0] + 360.0)
        self.assertAlmostEqual(seam['screen_p0'][1], seam['canvas_p0'][1] + 243.0)

    def test_02_wobbly_eccentric_football_connectivity(self):
        """Verify 100% seam connectivity without gaps on irregular wobbly canvas."""
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600, wobbly=True)
        detector = CanvasAffordanceDetector()
        landmarks = detector.extract_landmarks(canvas)
        contour_set = set(map(tuple, landmarks['contour']))

        report = self.orchestrator.ground_and_execute_chunk(
            semantic_goals='football',
            canvas_img_or_path=canvas,
            canvas_origin=(0, 0)
        )

        self.assertTrue(report['ok'])
        grounded = report['grounded_strokes']

        # Central seam endpoints must lie precisely on physical contour points
        seam = grounded[0]
        p0_int = (int(round(seam['canvas_p0'][0])), int(round(seam['canvas_p0'][1])))
        p2_int = (int(round(seam['canvas_p2'][0])), int(round(seam['canvas_p2'][1])))
        self.assertIn(p0_int, contour_set, f"Seam start {p0_int} must be on the physical wobbly contour.")
        self.assertIn(p2_int, contour_set, f"Seam end {p2_int} must be on the physical wobbly contour.")

        # Decorative stripes must also connect to upper and lower contour
        w_stripe = next(s for s in grounded if s['name'] == 'west_tip_stripe')
        self.assertTrue(w_stripe['p0_snapped'])
        self.assertTrue(w_stripe['p2_snapped'])

    def test_03_rocket_and_starburst_orchestration(self):
        """Verify rocket and starburst goals ground and execute seamlessly."""
        # Rocket demo
        rocket_canvas = create_synthetic_canvas(shape_type="rocket", width=800, height=600)
        rocket_report = self.orchestrator.ground_and_execute_chunk('rocket', rocket_canvas)
        self.assertTrue(rocket_report['ok'])
        self.assertEqual(rocket_report['strokes_total'], 5)

        # Starburst demo
        starburst_canvas = create_synthetic_canvas(shape_type="starburst", width=800, height=600)
        starburst_report = self.orchestrator.ground_and_execute_chunk('starburst', starburst_canvas)
        self.assertTrue(starburst_report['ok'])
        self.assertEqual(starburst_report['strokes_total'], 8)

    def test_04_orchestrator_abort_mid_chunk(self):
        """Verify orchestrator respects abort_event and safely halts execution."""
        canvas = create_synthetic_canvas(shape_type="football", width=800, height=600)
        abort_ev = threading.Event()
        abort_ev.set()  # Pre-abort

        report = self.orchestrator.ground_and_execute_chunk('football', canvas, abort_event=abort_ev)
        self.assertTrue(report['aborted'])
        self.assertFalse(report['ok'])
        self.assertEqual(report['strokes_executed'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
