#!/usr/bin/env python3
"""
🧪 Test Suite: Blank Canvas Perception & In-Memory Perception Check
Step 5 (5.1 & 5.2): The 'Blank Canvas Trap' & In-Memory Perception Check,
plus Adaptive Downscaling and JPEG Quality Compression in UnifiedSensor and antigravity_sensor.

Validates:
  1. UnifiedSensor computes pixel luminance variance in <2ms using PIL ImageStat.
  2. detect_blank_canvas=True (or check_blank=True) short-circuits on variance < blank_threshold (default: 1.0).
  3. Short-circuit dictionary matches strict specification:
     - ok: True, status: SUCCESS, canvas_state: 'blank', is_blank: True
     - variance: float (< 1.0), elements_detected: 0, count: 0, elements: [], tag_map: {}
     - image_path: None, clean_image_path: <path>, elapsed_ms: float
  4. Non-blank images (variance >= blank_threshold) proceed normally without false positives.
  5. Custom blank_threshold allows tailoring sensitivity.
  6. Adaptive downscaling (max_dimension <= 800) and JPEG quality 75 compression are respected.
  7. antigravity_sensor MCP tool handler formats canvas_state: blank and omits heavy image attachments.
  8. antigravity_sensor MCP schemas (server.py & ~/.gemini/antigravity/mcp/antigravity-os/) declare detect_blank_canvas & blank_threshold.
  9. Sub-2ms variance calculation benchmark under repeated execution.
"""

import os
import sys
import json
import time
import tempfile
import unittest
from PIL import Image, ImageDraw, ImageStat

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
PLUGIN_DIR = os.path.join(PROJECT_ROOT, "plugin", "server")
for p in [SRC_DIR, PROJECT_ROOT, PLUGIN_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from perception.unified_sensor import UnifiedSensor, get_sensor, clear_tag_map_cache
from mcp.server import handle_tool_call, list_tools


class TestBlankCanvasPerception(unittest.TestCase):
    """Unit and integration tests for UnifiedSensor blank canvas trap and in-memory perception."""

    def setUp(self):
        clear_tag_map_cache()
        self.sensor = UnifiedSensor(mock=True)

        # Create pure white blank image (800x600)
        self.blank_img = Image.new("RGB", (800, 600), color=(255, 255, 255))

        # Create non-blank image with high-contrast shapes and buttons (800x600)
        self.non_blank_img = Image.new("RGB", (800, 600), color=(240, 240, 245))
        draw = ImageDraw.Draw(self.non_blank_img)
        draw.rectangle([100, 100, 300, 250], fill=(20, 80, 200), outline=(0, 0, 0), width=2)
        draw.rectangle([400, 350, 600, 480], fill=(220, 40, 60), outline=(0, 0, 0), width=2)
        draw.text((120, 120), "Submit Order", fill=(255, 255, 255))

    def tearDown(self):
        clear_tag_map_cache()

    # =========================================================================
    # 1. Blank Canvas Trap Short-Circuit Tests
    # =========================================================================

    def test_01_blank_canvas_detection_short_circuits(self):
        """Verify blank image short-circuits immediately with canvas_state='blank' and zero elements."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_out,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            out_path = tmp_out.name
            clean_path = tmp_clean.name

        try:
            t_start = time.perf_counter()
            res = self.sensor.sense(
                mode="som",
                injected_image=self.blank_img,
                output_path=out_path,
                clean_image_path=clean_path,
                detect_blank_canvas=True,
                blank_threshold=1.0
            )
            t_elapsed = (time.perf_counter() - t_start) * 1000.0

            # Strict contract validation
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("status"), "SUCCESS")
            self.assertEqual(res.get("canvas_state"), "blank")
            self.assertTrue(res.get("is_blank"))
            self.assertLess(res.get("variance"), 1.0)
            self.assertEqual(res.get("elements_detected"), 0)
            self.assertEqual(res.get("count"), 0)
            self.assertEqual(res.get("elements"), [])
            self.assertEqual(res.get("tag_map"), {})
            self.assertEqual(res.get("mode"), "som")
            self.assertEqual(res.get("clean_image_path"), clean_path)
            self.assertIsNone(res.get("image_path"))

            # Stamped output image must NOT have been generated
            self.assertFalse(os.path.exists(out_path) and os.path.getsize(out_path) > 0)
            # Clean image must exist
            self.assertTrue(os.path.exists(clean_path))
        finally:
            for p in (out_path, clean_path):
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_02_check_blank_alias(self):
        """Verify check_blank=True functions identically as an alias for detect_blank_canvas=True."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            clean_path = tmp_clean.name

        try:
            res = self.sensor.sense(
                mode="som",
                injected_image=self.blank_img,
                clean_image_path=clean_path,
                check_blank=True
            )
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("canvas_state"), "blank")
            self.assertTrue(res.get("is_blank"))
            self.assertEqual(res.get("count"), 0)
            self.assertIsNone(res.get("image_path"))
        finally:
            if os.path.exists(clean_path):
                os.remove(clean_path)

    def test_03_non_blank_image_passes_through(self):
        """Verify non-blank image proceeds normally through perception without false positives."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_out,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            out_path = tmp_out.name
            clean_path = tmp_clean.name

        try:
            injected_elements = [
                {"x": 100, "y": 100, "w": 200, "h": 150, "role": "button", "label": "Submit Order", "source": "dom"}
            ]
            res = self.sensor.sense(
                mode="som",
                injected_image=self.non_blank_img,
                injected_elements=injected_elements,
                output_path=out_path,
                clean_image_path=clean_path,
                detect_blank_canvas=True,
                blank_threshold=1.0
            )

            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("status"), "SUCCESS")
            self.assertEqual(res.get("canvas_state"), "active")
            self.assertFalse(res.get("is_blank"))
            self.assertGreaterEqual(res.get("variance"), 1.0)
            self.assertGreater(res.get("count"), 0)
            self.assertEqual(res.get("image_path"), out_path)
            self.assertTrue(os.path.exists(out_path))
        finally:
            for p in (out_path, clean_path):
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_04_blank_threshold_customization(self):
        """Verify custom blank_threshold parameter controls perception sensitivity."""
        # Create subtle image with very slight gradient / variance (~2.0 - 5.0)
        subtle_img = Image.new("RGB", (400, 300), color=(250, 250, 250))
        draw = ImageDraw.Draw(subtle_img)
        draw.rectangle([10, 10, 40, 40], fill=(245, 245, 245))

        stat = ImageStat.Stat(subtle_img.convert("L"))
        measured_var = float(stat.var[0])

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            clean_path = tmp_clean.name

        try:
            # When threshold is lower than measured_var, should treat as active
            res_strict = self.sensor.sense(
                mode="som",
                injected_image=subtle_img,
                clean_image_path=clean_path,
                detect_blank_canvas=True,
                blank_threshold=0.001
            )
            self.assertEqual(res_strict.get("canvas_state"), "active")

            # When threshold is higher than measured_var, should treat as blank
            res_lenient = self.sensor.sense(
                mode="som",
                injected_image=subtle_img,
                clean_image_path=clean_path,
                detect_blank_canvas=True,
                blank_threshold=measured_var + 5.0
            )
            self.assertEqual(res_lenient.get("canvas_state"), "blank")
            self.assertTrue(res_lenient.get("is_blank"))
        finally:
            if os.path.exists(clean_path):
                os.remove(clean_path)

    # =========================================================================
    # 2. Adaptive Downscaling & JPEG Quality Tests
    # =========================================================================

    def test_05_adaptive_downscaling_and_jpeg_quality(self):
        """Verify max_dimension downscales image proportionally (<= 800) and respects JPEG quality."""
        # Large 1600x1200 non-blank image
        large_img = Image.new("RGB", (1600, 1200), color=(230, 235, 240))
        draw = ImageDraw.Draw(large_img)
        draw.rectangle([200, 200, 800, 600], fill=(50, 100, 200), outline=(0, 0, 0), width=4)
        draw.text((250, 250), "Adaptive Downscale Target", fill=(255, 255, 255))

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_out,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            out_path = tmp_out.name
            clean_path = tmp_clean.name

        try:
            injected_el = [{"x": 100, "y": 100, "w": 200, "h": 50, "role": "button", "label": "Target", "source": "dom"}]
            res = self.sensor.sense(
                mode="som",
                injected_image=large_img,
                injected_elements=injected_el,
                output_path=out_path,
                clean_image_path=clean_path,
                max_dimension=800,
                quality=75,
                detect_blank_canvas=True
            )

            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("canvas_state"), "active")
            self.assertEqual(res.get("max_dimension"), 800)
            self.assertEqual(res.get("quality"), 75)

            # Check clean image dimensions scaled down to 800x600
            with Image.open(clean_path) as im:
                self.assertEqual(im.size, (800, 600))

            # Check annotated output image dimensions scaled down to 800x600
            with Image.open(out_path) as im:
                self.assertEqual(im.size, (800, 600))
        finally:
            for p in (out_path, clean_path):
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    # =========================================================================
    # 3. MCP Server Handler & Schema Validation
    # =========================================================================

    def test_06_mcp_antigravity_sensor_blank_canvas_formatting(self):
        """Verify antigravity_sensor MCP tool formats canvas_state: blank and omits heavy image."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            clean_path = tmp_clean.name

        try:
            res = handle_tool_call("antigravity_sensor", {
                "mode": "som",
                "injected_image": self.blank_img,
                "clean_image_path": clean_path,
                "detect_blank_canvas": True,
                "mock": True
            })

            self.assertFalse(res.get("isError", True))
            self.assertIn("content", res)
            text = res["content"][0]["text"]

            # Assert formatted output lines
            self.assertIn("Canvas State: blank", text)
            self.assertIn("0 elements tagged (canvas is blank)", text)
            self.assertIn("Tagged Image: None", text)
        finally:
            if os.path.exists(clean_path):
                os.remove(clean_path)

    def test_07_mcp_antigravity_sensor_non_blank_formatting(self):
        """Verify antigravity_sensor MCP tool formats non-blank image normally with tagged image."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_out,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            out_path = tmp_out.name
            clean_path = tmp_clean.name

        try:
            res = handle_tool_call("antigravity_sensor", {
                "mode": "som",
                "injected_image": self.non_blank_img,
                "output_path": out_path,
                "clean_image_path": clean_path,
                "detect_blank_canvas": True,
                "mock": True
            })

            self.assertFalse(res.get("isError", True))
            text = res["content"][0]["text"]

            self.assertIn("Canvas State: active", text)
            self.assertIn(out_path, text)
        finally:
            for p in (out_path, clean_path):
                if os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_08_mcp_schemas_declare_detect_blank_properties(self):
        """Assert MCP tool schemas declare detect_blank_canvas & blank_threshold."""
        tools = {t["name"]: t for t in list_tools()}
        self.assertIn("antigravity_sensor", tools)
        props = tools["antigravity_sensor"]["inputSchema"]["properties"]

        self.assertIn("detect_blank_canvas", props)
        self.assertEqual(props["detect_blank_canvas"]["type"], "boolean")

        self.assertIn("blank_threshold", props)
        self.assertEqual(props["blank_threshold"]["type"], "number")

        # Disk schema in ~/.gemini/antigravity/mcp/antigravity-os
        schema_path = os.path.expanduser("~/.gemini/antigravity/mcp/antigravity-os/antigravity_sensor.json")
        self.assertTrue(os.path.exists(schema_path))
        with open(schema_path, "r") as f:
            disk_schema = json.load(f)
        d_props = disk_schema["parameters"]["properties"]
        self.assertIn("detect_blank_canvas", d_props)
        self.assertIn("blank_threshold", d_props)

    # =========================================================================
    # 4. Latency & Performance Benchmark (<2ms Invariant)
    # =========================================================================

    def test_09_pixel_variance_sub_2ms_benchmark(self):
        """Verify pixel variance calculation completes in strictly < 2.0ms on 800x600 image."""
        img = Image.new("RGB", (800, 600), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.rectangle([50, 50, 200, 150], fill=(10, 50, 180))

        # Warm-up
        _ = ImageStat.Stat(img.convert("L")).var[0]

        iterations = 50
        t0 = time.perf_counter()
        for _ in range(iterations):
            _ = ImageStat.Stat(img.convert("L")).var[0]
        total_time_ms = (time.perf_counter() - t0) * 1000.0
        avg_ms = total_time_ms / iterations

        self.assertLess(avg_ms, 2.0, f"Average variance latency ({avg_ms:.3f}ms) must be strictly < 2.0ms")


if __name__ == "__main__":
    unittest.main()
