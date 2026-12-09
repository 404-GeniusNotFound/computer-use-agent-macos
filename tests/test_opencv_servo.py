#!/usr/bin/env python3
"""
Unit & Integration Tests for OpenCV Local Reflex Servo Engine
Antigravity-OS Universal Perception Subsystem
"""

import os
import sys
import time
import json
import math
import unittest
from pathlib import Path
from PIL import Image
import numpy as np
import cv2

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.som_highlighter import (
    HighlighterMode,
    ColorPaletteGenerator,
    DOMSoMInjector,
    ImageSoMStamper,
)
from src.perception.opencv_servo import (
    ServoTarget,
    ServoResult,
    OpenCVServoTracker,
    ReflexServoController,
)
from src.hud.virtual_cursor import VirtualCursorController


class TestOpenCVServoTracker(unittest.TestCase):
    """Validates OpenCV HSV thresholding, spatial moments, and Apple Silicon latency."""

    def setUp(self):
        self.palette = ColorPaletteGenerator()
        self.tracker = OpenCVServoTracker(palette_generator=self.palette)

    def test_centroid_calculation_accuracy(self):
        # Create blank 800x600 BGR canvas
        canvas = np.zeros((600, 800, 3), dtype=np.uint8)

        # Place mark 1 at x=200, y=150, w=100, h=60
        # Expected exact center: cx = 200 + 100/2 = 250, cy = 150 + 60/2 = 180
        color1 = self.palette.get_color(1)
        cv2.rectangle(canvas, (200, 150), (300, 210), color1.bgr, -1)

        target = self.tracker.track(canvas, target=1)
        self.assertTrue(target.found)
        self.assertIsNotNone(target.centroid)

        cx, cy = target.centroid
        self.assertAlmostEqual(cx, 250.0, delta=1.0)
        self.assertAlmostEqual(cy, 180.0, delta=1.0)
        self.assertGreater(target.area, 5000.0)

    def test_apple_silicon_sub_1_5ms_latency(self):
        # Benchmark tracker latency over 30 iterations on Apple Silicon
        canvas = np.zeros((800, 1280, 3), dtype=np.uint8)
        color1 = self.palette.get_color(1)
        cv2.rectangle(canvas, (400, 300), (520, 380), color1.bgr, -1)

        # Warm-up
        for _ in range(5):
            self.tracker.track(canvas, target=1)

        latencies = []
        for _ in range(30):
            res = self.tracker.track(canvas, target=1)
            latencies.append(res.latency_ms)

        mean_latency = float(np.mean(latencies))
        p95_latency = float(np.percentile(latencies, 95))

        # Must execute in <1.5ms on Apple Silicon
        self.assertLess(
            mean_latency,
            1.5,
            f"Mean OpenCV servo tracking latency {mean_latency:.3f}ms exceeds 1.5ms threshold",
        )
        self.assertLess(
            p95_latency,
            2.5,
            f"P95 latency {p95_latency:.3f}ms exceeds threshold",
        )

    def test_roi_accelerated_tracking(self):
        canvas = np.zeros((800, 1280, 3), dtype=np.uint8)
        color2 = self.palette.get_color(2)
        cv2.rectangle(canvas, (600, 400), (700, 480), color2.bgr, -1)

        # Search restricted to ROI
        roi = (550, 350, 200, 200)
        target = self.tracker.track(canvas, target=2, roi=roi)

        self.assertTrue(target.found)
        self.assertIsNotNone(target.centroid)
        cx, cy = target.centroid
        self.assertAlmostEqual(cx, 650.0, delta=1.0)
        self.assertAlmostEqual(cy, 440.0, delta=1.0)
        # ROI latency should be well under 1ms
        self.assertLess(target.latency_ms, 1.2)

    def test_multi_mark_discrimination(self):
        canvas = np.zeros((600, 800, 3), dtype=np.uint8)
        c1 = self.palette.get_color(1)
        c2 = self.palette.get_color(2)
        c3 = self.palette.get_color(3)

        cv2.rectangle(canvas, (50, 50), (120, 100), c1.bgr, -1)
        cv2.rectangle(canvas, (250, 200), (350, 280), c2.bgr, -1)
        cv2.rectangle(canvas, (500, 400), (600, 480), c3.bgr, -1)

        t1 = self.tracker.track(canvas, target=1)
        t2 = self.tracker.track(canvas, target=2)
        t3 = self.tracker.track(canvas, target=3)

        self.assertTrue(t1.found and t2.found and t3.found)
        self.assertAlmostEqual(t1.centroid[0], 85.0, delta=1.0)
        self.assertAlmostEqual(t2.centroid[0], 300.0, delta=1.0)
        self.assertAlmostEqual(t3.centroid[0], 550.0, delta=1.0)

    def test_missing_target_returns_safely(self):
        canvas = np.zeros((400, 400, 3), dtype=np.uint8)
        # Look for color 5 which is not present
        target = self.tracker.track(canvas, target=5)
        self.assertFalse(target.found)
        self.assertIsNone(target.centroid)
        self.assertEqual(target.area, 0.0)

    def test_pil_image_input(self):
        pil_img = Image.new("RGB", (300, 300), color=(0, 0, 0))
        # Stamp a box with ImageSoMStamper
        stamper = ImageSoMStamper(palette_generator=self.palette)
        annotated_pil, marks = stamper.stamp_boxes(pil_img, [(80, 80, 60, 40)])

        target = self.tracker.track(annotated_pil, target=1)
        self.assertTrue(target.found)
        self.assertIsNotNone(target.centroid)


class TestReflexServoController(unittest.TestCase):
    """Validates closed-loop servo feedback and VirtualCursorController actuation."""

    def setUp(self):
        self.palette = ColorPaletteGenerator()
        self.tracker = OpenCVServoTracker(palette_generator=self.palette)
        # Use mock VirtualCursorController for deterministic unit testing
        self.cursor = VirtualCursorController(mock=True, auto_start=True)
        self.servo = ReflexServoController(
            cursor_controller=self.cursor,
            tracker=self.tracker,
            palette_generator=self.palette,
        )

    def tearDown(self):
        if self.cursor.is_running():
            self.cursor.stop()

    def test_snap_to_mark_closed_loop(self):
        canvas = np.zeros((600, 800, 3), dtype=np.uint8)
        c1 = self.palette.get_color(1)
        cv2.rectangle(canvas, (350, 250), (450, 330), c1.bgr, -1)
        # Target center: cx=400, cy=290

        # Set initial cursor position away from target
        self.cursor._current_pos = (50.0, 50.0)

        result = self.servo.snap_to_mark(
            frame_or_provider=canvas,
            mark_index=1,
            tolerance_px=2.0,
            pulse_on_snap=True,
        )

        self.assertTrue(result.converged)
        self.assertIsNotNone(result.target_centroid)
        self.assertAlmostEqual(result.target_centroid[0], 400.0, delta=1.5)
        self.assertAlmostEqual(result.target_centroid[1], 290.0, delta=1.5)

        # Virtual cursor should have snapped to target position
        final_x, final_y = self.cursor.get_position()
        self.assertAlmostEqual(final_x, 400.0, delta=1.5)
        self.assertAlmostEqual(final_y, 290.0, delta=1.5)

        # Verify pulse command was issued in history
        history_cmds = [h.get("cmd") for h in self.cursor._history]
        self.assertIn("glide", history_cmds)
        self.assertIn("pulse", history_cmds)

    def test_snap_to_mark_missing_target(self):
        canvas = np.zeros((400, 400, 3), dtype=np.uint8)
        result = self.servo.snap_to_mark(
            frame_or_provider=canvas,
            mark_index=99,
            tolerance_px=2.0,
        )
        self.assertFalse(result.converged)
        self.assertIsNone(result.target_centroid)

    def test_dynamic_frame_provider(self):
        # Simulate dynamic camera feed moving slightly
        frames = []
        for offset in [0, 10, 20]:
            f = np.zeros((400, 400, 3), dtype=np.uint8)
            cv2.rectangle(f, (150 + offset, 150), (210 + offset, 210), self.palette.get_color(1).bgr, -1)
            frames.append(f)

        frame_idx = [0]
        def frame_feed():
            curr = frames[min(frame_idx[0], len(frames) - 1)]
            frame_idx[0] += 1
            return curr

        self.cursor._current_pos = (0.0, 0.0)
        result = self.servo.snap_to_mark(
            frame_or_provider=frame_feed,
            mark_index=1,
            max_iterations=3,
        )
        self.assertTrue(result.converged)
        self.assertGreaterEqual(result.iterations, 1)

    def test_execute_som_reflex_workflow(self):
        injector = DOMSoMInjector(palette_generator=self.palette)

        # Create canvas with mark 1
        canvas = np.zeros((600, 800, 3), dtype=np.uint8)
        cv2.rectangle(canvas, (200, 150), (280, 210), self.palette.get_color(1).bgr, -1)

        eval_calls = []
        def mock_evaluator(js):
            eval_calls.append(js)
            return json.dumps({
                "mode": "EPHEMERAL_FLASH",
                "elements_marked": 1,
                "elements": [{"index": 1, "tag": "button", "text": "Ok", "rect": {"x": 200, "y": 150, "w": 80, "h": 60}}]
            })

        reflex_data = self.servo.execute_som_reflex(
            dom_injector=injector,
            frame_provider=lambda: canvas,
            target_mark_index=1,
            mode=HighlighterMode.EPHEMERAL_FLASH,
            evaluator_fn=mock_evaluator,
            pulse_on_snap=True,
        )

        self.assertEqual(reflex_data["mode"], "EPHEMERAL_FLASH")
        self.assertEqual(reflex_data["target_mark_index"], 1)
        self.assertTrue(reflex_data["servo_result"]["converged"])
        self.assertAlmostEqual(reflex_data["servo_result"]["final_position"][0], 240.0, delta=1.5)
        self.assertAlmostEqual(reflex_data["servo_result"]["final_position"][1], 180.0, delta=1.5)
        self.assertEqual(len(eval_calls), 1)


if __name__ == "__main__":
    unittest.main()
