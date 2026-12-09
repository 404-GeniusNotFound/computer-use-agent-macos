#!/usr/bin/env python3
"""
🧪 Automated Test Suite for Antigravity-OS Metal Zero-Copy Visual Servoing Engine
Architectural Tier: Perception Layer (AGY-METAL-PHASE-7)

Validates:
  1. Swift streamer compilation with Metal and IOSurface frameworks.
  2. MetalVisionServoing initialization, frame consumption, and synthetic visual servoing loop (<80ms cycle time assertion).
  3. Template matching and drift vector computation.
  4. MetalSensoryGate pass/fail visual threshold assertions & landmark stability.
  5. ClosedLoopVisualPainter contemplation glance integration.
  6. Lockstep parity (0 diff lines between src/perception/screencap.py and plugin/server/screencap.py).
"""

import os
import sys
import time
import math
import subprocess
import unittest
import numpy as np

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(WORKSPACE_ROOT, "src")
PLUGIN_SERVER_DIR = os.path.join(WORKSPACE_ROOT, "plugin", "server")

for p in (PLUGIN_SERVER_DIR, SRC_DIR, WORKSPACE_ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.perception.screencap import (
    SharedMemoryFrameReader,
    MetalVisionServoing,
    MetalSensoryGate,
    SensoryGate,
    SensoryAssertionResult,
    ANTIGRAVITY_MAGIC,
    HEADER_SIZE,
    SHM_DEFAULT_NAME
)
import plugin.server.screencap as plugin_screencap
from src.creative.hybrid_painter import ClosedLoopVisualPainter


class TestMetalStreamerCompilation(unittest.TestCase):
    """Validates Swift ScreenCaptureKit daemon build script and Metal framework linkage."""

    def test_01_build_script_framework_flags(self):
        """Verify bin/build_streamer.sh contains -framework Metal and -framework IOSurface."""
        script_path = os.path.join(WORKSPACE_ROOT, "bin", "build_streamer.sh")
        self.assertTrue(os.path.exists(script_path), f"Script not found at {script_path}")
        with open(script_path, "r") as f:
            content = f.read()
        self.assertIn("-framework Metal", content)
        self.assertIn("-framework IOSurface", content)

    def test_02_swift_source_metal_invariants(self):
        """Verify src/perception/screen_stream.swift imports Metal and binds IOSurface to MTLTexture."""
        swift_path = os.path.join(WORKSPACE_ROOT, "src", "perception", "screen_stream.swift")
        self.assertTrue(os.path.exists(swift_path), f"Source not found at {swift_path}")
        with open(swift_path, "r") as f:
            content = f.read()
        self.assertIn("import Metal", content)
        self.assertIn("import IOSurface", content)
        self.assertIn("MTLCreateSystemDefaultDevice()", content)
        self.assertIn("CVPixelBufferGetIOSurface", content)
        self.assertIn("device.makeTexture", content)

    def test_03_recompile_streamer_binary(self):
        """Recompile bin/screencap_stream via ./bin/build_streamer.sh and verify exit code 0."""
        script_path = os.path.join(WORKSPACE_ROOT, "bin", "build_streamer.sh")
        proc = subprocess.run(
            [script_path],
            cwd=WORKSPACE_ROOT,
            capture_output=True,
            text=True
        )
        self.assertEqual(proc.returncode, 0, f"Build streamer failed:\n{proc.stderr}")
        streamer_bin = os.path.join(WORKSPACE_ROOT, "bin", "screencap_stream")
        self.assertTrue(os.path.exists(streamer_bin))
        self.assertTrue(os.access(streamer_bin, os.X_OK))

        # Check otool linkage for Metal and IOSurface
        otool_proc = subprocess.run(
            ["otool", "-L", streamer_bin],
            capture_output=True,
            text=True
        )
        self.assertEqual(otool_proc.returncode, 0)
        self.assertIn("Metal", otool_proc.stdout)
        self.assertIn("IOSurface", otool_proc.stdout)


class TestMetalVisionServoing(unittest.TestCase):
    """Unit and integration tests for MetalVisionServoing engine."""

    def setUp(self):
        self.servoing = MetalVisionServoing()
        self.width = 800
        self.height = 600
        self.synthetic_canvas = np.full((self.height, self.width, 4), 255, dtype=np.uint8)

    def test_04_initialization_and_mock_frame_injection(self):
        """Assert MetalVisionServoing accepts mock frames and normalizes frame metadata."""
        self.servoing.set_mock_frame(self.synthetic_canvas)
        frame = self.servoing.get_frame()
        self.assertIsNotNone(frame)
        self.assertEqual(frame["width"], self.width)
        self.assertEqual(frame["height"], self.height)
        self.assertEqual(frame["header"]["magic"], ANTIGRAVITY_MAGIC)

        img = self.servoing.get_frame_image()
        self.assertIsNotNone(img)
        self.assertEqual(img.shape[:2], (self.height, self.width))

        self.servoing.clear_mock_frame()
        # When cleared and no active SHM buffer, get_frame returns None
        self.assertIsNone(self.servoing._mock_frame)

    def test_05_drift_vector_computation(self):
        """Verify compute_visual_drift calculates correct dx, dy offsets."""
        # Zero drift
        d0 = self.servoing.compute_visual_drift((100.0, 100.0), (100.0, 100.0))
        self.assertEqual(d0, (0.0, 0.0))

        # Positive offset
        d1 = self.servoing.compute_visual_drift((250.0, 150.0), (258.5, 153.2))
        self.assertEqual(d1, (8.5, 3.2))

        # Negative offset
        d2 = self.servoing.compute_visual_drift((300.0, 300.0), (292.0, 285.4))
        self.assertEqual(d2, (-8.0, -14.6))

    def test_06_template_tracking_synthetic_translation(self):
        """Verify track_target detects landmark displacement and returns accurate drift."""
        # Baseline canvas: marker at (120, 100)
        c1 = np.full((self.height, self.width, 4), 255, dtype=np.uint8)
        c1[100:140, 120:160] = [0, 128, 255, 255] # distinctive color block
        self.servoing.set_baseline_frame(c1)
        self.servoing.set_mock_frame(c1)

        # Baseline track
        res0 = self.servoing.track_target(
            template_rect=(120, 100, 40, 40),
            search_rect=(100, 80, 80, 80),
            tolerance=0.05
        )
        self.assertTrue(res0["ok"])
        self.assertTrue(res0["found"])
        self.assertEqual(res0["drift"], (0.0, 0.0))
        self.assertEqual(res0["location"], (120, 100))
        self.assertEqual(res0["center"], (140.0, 120.0))
        self.assertLess(res0["elapsed_ms"], 80.0)

        # Translated canvas: marker shifted by (+7, +5) -> (127, 105)
        c2 = np.full((self.height, self.width, 4), 255, dtype=np.uint8)
        c2[105:145, 127:167] = [0, 128, 255, 255]
        self.servoing.set_mock_frame(c2)

        res1 = self.servoing.track_target(
            template_rect=(120, 100, 40, 40),
            search_rect=(100, 80, 80, 80),
            tolerance=0.05
        )
        self.assertTrue(res1["ok"])
        self.assertTrue(res1["found"])
        self.assertEqual(res1["location"], (127, 105))
        self.assertEqual(res1["drift"], (7.0, 5.0))
        self.assertEqual(res1["dx"], 7.0)
        self.assertEqual(res1["dy"], 5.0)
        self.assertLess(res1["elapsed_ms"], 80.0)

    def test_07_visual_servoing_step_latency_strictly_sub_80ms(self):
        """Assert visual servoing step cycle time is strictly <80ms (typical <5ms) over 100 iterations."""
        self.servoing.set_mock_frame(self.synthetic_canvas)
        target = (400.0, 300.0)
        latencies = []

        for i in range(100):
            step = self.servoing.execute_servoing_step(
                target_coords=target,
                tolerance=3.0,
                detected_coords=(401.5, 302.0)
            )
            self.assertTrue(step["ok"])
            self.assertTrue(step["converged"])
            self.assertLess(step["drift_magnitude"], 3.0)
            self.assertEqual(step["correction"], (-1.5, -2.0))
            latencies.append(step["cycle_time_ms"])

        avg_lat = sum(latencies) / len(latencies)
        max_lat = max(latencies)
        print(f"\n  [MetalVisionServoing] Servoing cycle latency (100 steps): avg={avg_lat:.4f}ms, max={max_lat:.4f}ms")

        self.assertLess(avg_lat, 80.0, f"Average cycle latency {avg_lat}ms exceeds 80ms limit")
        self.assertLess(max_lat, 80.0, f"Max cycle latency {max_lat}ms exceeds 80ms limit")
        self.assertLess(avg_lat, 5.0, f"Average cycle latency {avg_lat}ms exceeds 5.0ms target")

    def test_08_visual_servoing_convergence_threshold(self):
        """Assert convergence is False when drift exceeds tolerance."""
        self.servoing.set_mock_frame(self.synthetic_canvas)
        target = (200.0, 200.0)
        # Drift = (10.0, 10.0) -> magnitude = 14.14 > 3.0
        step = self.servoing.execute_servoing_step(
            target_coords=target,
            tolerance=3.0,
            detected_coords=(210.0, 210.0)
        )
        self.assertFalse(step["converged"])
        self.assertEqual(step["drift"], (10.0, 10.0))
        self.assertEqual(step["correction"], (-10.0, -10.0))


class TestMetalSensoryGate(unittest.TestCase):
    """Unit tests for MetalSensoryGate visual and landmark assertion gate."""

    def setUp(self):
        self.servoing = MetalVisionServoing()
        self.gate = MetalSensoryGate(name="test_metal_gate", threshold=2.0, servoing_engine=self.servoing)
        self.canvas_before = np.full((600, 800, 4), 255, dtype=np.uint8)
        self.canvas_after = self.canvas_before.copy()
        # Draw a 200x200 patch -> 40,000 / 480,000 = 8.33% change
        self.canvas_after[100:300, 100:300] = 0

    def test_09_gate_subclassing_invariant(self):
        """Assert MetalSensoryGate inherits from SensoryGate."""
        self.assertTrue(issubclass(MetalSensoryGate, SensoryGate))
        self.assertTrue(isinstance(self.gate, SensoryGate))

    def test_10_visual_delta_assertion_pass_and_fail(self):
        """Assert evaluate correctly passes when delta >= threshold and fails when below threshold."""
        # Pass case: 8.33% > 2.0%
        res_pass = self.gate.evaluate(
            before_frame=self.canvas_before,
            after_frame=self.canvas_after
        )
        self.assertTrue(res_pass.passed)
        self.assertGreaterEqual(res_pass.metric_value, 2.0)
        self.assertIn("PASSED", res_pass.message)

        # Fail case: Tiny 10x10 patch -> 100 / 480,000 = 0.02% < 2.0%
        canvas_tiny = self.canvas_before.copy()
        canvas_tiny[100:110, 100:110] = 0
        res_fail = self.gate.evaluate(
            before_frame=self.canvas_before,
            after_frame=canvas_tiny
        )
        self.assertFalse(res_fail.passed)
        self.assertLess(res_fail.metric_value, 2.0)
        self.assertIn("FAILED", res_fail.message)

    def test_11_landmark_stability_assertion(self):
        """Assert evaluate verifies landmark stability within threshold."""
        # Landmark stability pass (drift magnitude 1.41px <= threshold 3.0px)
        res_stable = self.gate.evaluate(
            expected_anchor=(300.0, 300.0),
            detected_anchor=(301.0, 301.0),
            mode="stability"
        )
        self.assertTrue(res_stable.passed)
        self.assertLessEqual(res_stable.metric_value, 3.0)

        # Landmark stability fail (drift magnitude 10.0px > threshold 2.0px)
        res_unstable = self.gate.evaluate(
            expected_anchor=(300.0, 300.0),
            detected_anchor=(310.0, 300.0),
            mode="stability"
        )
        self.assertFalse(res_unstable.passed)
        self.assertGreater(res_unstable.metric_value, 2.0)

    def test_12_evaluation_latency_sub_80ms(self):
        """Assert MetalSensoryGate evaluation latency is strictly <80ms (typical <2ms)."""
        t0 = time.perf_counter()
        res = self.gate.evaluate(
            before_frame=self.canvas_before,
            after_frame=self.canvas_after
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertTrue(res.passed)
        self.assertLess(elapsed_ms, 80.0)


class TestPainterClosedLoopIntegration(unittest.TestCase):
    """Validates integration of MetalVisionServoing into ClosedLoopVisualPainter."""

    def test_13_closed_loop_painter_contemplation_glance(self):
        """Assert contemplation glance uses MetalVisionServoing and produces servoing telemetry."""
        painter = ClosedLoopVisualPainter(dry_run=True)
        canvas = np.full((600, 800, 3), 255, dtype=np.uint8)
        canvas[295:305, 395:405] = [20, 20, 20] # dark ink near center (400, 300)

        glance = painter.take_contemplation_glance(
            canvas_rect=(0, 0, 800, 600),
            glance_delay_s=0.0,
            frame=canvas
        )
        self.assertTrue(glance["ok"])
        self.assertIsNotNone(glance.get("servoing_step"))
        self.assertLess(glance["glance_elapsed_ms"], 80.0)
        self.assertIn("drift", glance)


class TestLockstepParity(unittest.TestCase):
    """Assert 100% lockstep parity (0 diff lines) between perception and plugin/server screencap.py."""

    def test_14_screencap_lockstep_parity(self):
        src_path = os.path.join(WORKSPACE_ROOT, "src", "perception", "screencap.py")
        plugin_path = os.path.join(WORKSPACE_ROOT, "plugin", "server", "screencap.py")

        with open(src_path, "r") as f:
            src_lines = f.readlines()
        with open(plugin_path, "r") as f:
            plugin_lines = f.readlines()

        self.assertEqual(len(src_lines), len(plugin_lines), "Line counts differ between src and plugin/server")
        diff_count = 0
        for i, (l1, l2) in enumerate(zip(src_lines, plugin_lines)):
            if l1 != l2:
                diff_count += 1
        self.assertEqual(diff_count, 0, f"Found {diff_count} diff lines between screencap.py files")


if __name__ == "__main__":
    unittest.main()
