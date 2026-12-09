#!/usr/bin/env python3
"""
🧪 Test Suite: Sensory Pruning, Crop Verification & Adaptive Downscaling/Compression
Antigravity-OS Sensory Subsystem Verification

Validates:
  1. screencap.capture_screen supports crop_rect (alias/override for rect [x, y, w, h]).
  2. screencap.capture_screen supports max_dimension downscaling proportionally when max(w,h) > max_dimension.
  3. screencap.capture_screen supports quality parameter for JPEG compression size reduction.
  4. screencap.capture_screen supports format="png" and format="jpeg".
  5. unified_sensor.sense() accepts crop_rect, max_dimension, quality, format in mode="som" and mode="verify".
  6. unified_sensor.sense() applies crop and downscale to injected_image.
  7. mcp.server.handle_tool_call handles sensory pruning for antigravity_capture_screen and antigravity_sensor.
  8. MCP schemas in server.py and ~/.gemini/antigravity/mcp/antigravity-os declare crop_rect, max_dimension, quality, format.
"""

import os
import sys
import json
import tempfile
import unittest
from PIL import Image

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from perception.screencap import capture_screen
from perception.unified_sensor import UnifiedSensor, sense
from mcp.server import handle_tool_call, list_tools


class TestSensoryPruningScreencap(unittest.TestCase):
    """Test sensory pruning (cropping, downscaling, JPEG compression) in capture_screen."""

    def test_01_crop_rect_cropping(self):
        """Verify crop_rect crops output image to specified dimensions [x, y, w, h]."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            # Crop 300x200 from mock 1280x800
            res = capture_screen(
                output_path=tmp_path,
                mock=True,
                crop_rect=[50, 50, 300, 200]
            )
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("width"), 300)
            self.assertEqual(res.get("height"), 200)

            with Image.open(tmp_path) as im:
                self.assertEqual(im.size, (300, 200))
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_02_crop_rect_overrides_rect(self):
        """Verify crop_rect takes precedence over rect parameter."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            res = capture_screen(
                output_path=tmp_path,
                mock=True,
                rect=[10, 10, 100, 100],
                crop_rect=[20, 20, 400, 250]
            )
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("width"), 400)
            self.assertEqual(res.get("height"), 250)

            with Image.open(tmp_path) as im:
                self.assertEqual(im.size, (400, 250))
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_03_max_dimension_proportional_downscaling(self):
        """Verify max_dimension downscales image proportionally if max(w,h) > max_dimension."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            # Mock screen is 1280x800, max_dimension=640 should scale to 640x400
            res = capture_screen(
                output_path=tmp_path,
                mock=True,
                max_dimension=640
            )
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("width"), 640)
            self.assertEqual(res.get("height"), 400)

            with Image.open(tmp_path) as im:
                self.assertEqual(im.size, (640, 400))
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_04_max_dimension_no_upscaling(self):
        """Verify max_dimension does not upscale images already smaller than max_dimension."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            # Crop to 200x100, max_dimension=800 should keep 200x100
            res = capture_screen(
                output_path=tmp_path,
                mock=True,
                crop_rect=[0, 0, 200, 100],
                max_dimension=800
            )
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("width"), 200)
            self.assertEqual(res.get("height"), 100)

            with Image.open(tmp_path) as im:
                self.assertEqual(im.size, (200, 100))
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_05_quality_compression_ratio(self):
        """Verify lower quality produces measurably smaller file sizes for JPEG."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_high,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_low:
            path_high = tmp_high.name
            path_low = tmp_low.name

        try:
            res_high = capture_screen(output_path=path_high, mock=True, quality=95)
            res_low = capture_screen(output_path=path_low, mock=True, quality=25)

            size_high = os.path.getsize(path_high)
            size_low = os.path.getsize(path_low)

            self.assertGreater(size_high, size_low, f"Quality 95 ({size_high}B) must be larger than quality 25 ({size_low}B)")
        finally:
            for p in (path_high, path_low):
                if os.path.exists(p):
                    os.remove(p)

    def test_06_format_png_and_jpeg(self):
        """Verify format argument controls output format regardless of file extension."""
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tmp_png,              tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tmp_jpg:
            path_png = tmp_png.name
            path_jpg = tmp_jpg.name

        try:
            res_png = capture_screen(output_path=path_png, mock=True, format="png")
            self.assertTrue(res_png.get("ok"))
            with open(path_png, "rb") as f:
                header_png = f.read(8)
            self.assertTrue(header_png.startswith(b"\x89PNG"), "Output must be valid PNG")

            res_jpg = capture_screen(output_path=path_jpg, mock=True, format="jpeg")
            self.assertTrue(res_jpg.get("ok"))
            with open(path_jpg, "rb") as f:
                header_jpg = f.read(2)
            self.assertEqual(header_jpg, b"\xff\xd8", "Output must be valid JPEG")
        finally:
            for p in (path_png, path_jpg):
                if os.path.exists(p):
                    os.remove(p)


class TestSensoryPruningUnifiedSensor(unittest.TestCase):
    """Test sensory pruning integration in UnifiedSensor.sense()."""

    def setUp(self):
        self.sensor = UnifiedSensor(mock=True)

    def test_07_sense_som_with_pruning_and_downscale(self):
        """Verify sense(mode="som") respects crop_rect, max_dimension, and quality."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_out,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            out_path = tmp_out.name
            clean_path = tmp_clean.name

        try:
            res = self.sensor.sense(
                mode="som",
                output_path=out_path,
                clean_image_path=clean_path,
                crop_rect=[0, 0, 600, 400],
                max_dimension=300,
                quality=50
            )
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("quality"), 50)
            self.assertEqual(res.get("crop_rect"), [0, 0, 600, 400])
            self.assertEqual(res.get("max_dimension"), 300)

            # Check stamped image dimensions
            with Image.open(out_path) as im:
                self.assertEqual(im.size, (300, 200))
        finally:
            for p in (out_path, clean_path):
                if os.path.exists(p):
                    os.remove(p)

    def test_08_sense_with_injected_image_pruning(self):
        """Verify injected_image is pruned according to crop_rect and max_dimension."""
        injected = Image.new("RGB", (1000, 500), color=(100, 150, 200))

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_out,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            out_path = tmp_out.name
            clean_path = tmp_clean.name

        try:
            res = self.sensor.sense(
                mode="som",
                injected_image=injected,
                output_path=out_path,
                clean_image_path=clean_path,
                crop_rect=[0, 0, 500, 500],
                max_dimension=250,
                quality=60
            )
            self.assertTrue(res.get("ok"))
            with Image.open(clean_path) as im:
                self.assertEqual(im.size, (250, 250))
        finally:
            for p in (out_path, clean_path):
                if os.path.exists(p):
                    os.remove(p)

    def test_09_sense_verify_forwards_pruning(self):
        """Verify sense(mode="verify") respects crop_rect, max_dimension, and quality."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            clean_path = tmp_clean.name

        try:
            res = self.sensor.sense(
                mode="verify",
                clean_image_path=clean_path,
                capture_screenshot=True,
                expected_texts=["Mock Target"],
                crop_rect=[0, 0, 400, 300],
                max_dimension=200,
                quality=70,
                injected_dom_texts=["Mock Target"]
            )
            self.assertTrue(res.get("ok"))
            self.assertEqual(res.get("crop_rect"), [0, 0, 400, 300])
            self.assertEqual(res.get("max_dimension"), 200)
            self.assertEqual(res.get("quality"), 70)

            with Image.open(clean_path) as im:
                self.assertEqual(im.size, (200, 150))
        finally:
            if os.path.exists(clean_path):
                os.remove(clean_path)


class TestSensoryPruningMCPServer(unittest.TestCase):
    """Test MCP server handling of sensory pruning parameters and schema declarations."""

    def test_10_mcp_capture_screen_with_pruning(self):
        """Verify antigravity_capture_screen MCP handler accepts sensory pruning parameters."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            res = handle_tool_call("antigravity_capture_screen", {
                "output_path": tmp_path,
                "engine": "mock",
                "crop_rect": [0, 0, 500, 300],
                "max_dimension": 250,
                "quality": 60,
                "format": "jpeg"
            })
            self.assertFalse(res.get("isError", False))
            self.assertIn("content", res)
            self.assertTrue(len(res["content"]) > 0)

            with Image.open(tmp_path) as im:
                self.assertEqual(im.size, (250, 150))
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_11_mcp_sensor_with_pruning(self):
        """Verify antigravity_sensor MCP handler accepts sensory pruning parameters."""
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_out,              tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp_clean:
            out_path = tmp_out.name
            clean_path = tmp_clean.name

        try:
            res = handle_tool_call("antigravity_sensor", {
                "mode": "som",
                "output_path": out_path,
                "clean_image_path": clean_path,
                "crop_rect": [0, 0, 800, 400],
                "max_dimension": 400,
                "quality": 65,
                "format": "jpeg",
                "mock": True
            })
            self.assertFalse(res.get("isError", False))
            self.assertIn("content", res)

            with Image.open(out_path) as im:
                self.assertEqual(im.size, (400, 200))
        finally:
            for p in (out_path, clean_path):
                if os.path.exists(p):
                    os.remove(p)

    def test_12_mcp_schema_properties(self):
        """Assert MCP tool schemas declare crop_rect, max_dimension, quality, and format."""
        tools = {t["name"]: t for t in list_tools()}

        # 1. antigravity_capture_screen
        self.assertIn("antigravity_capture_screen", tools)
        cap_props = tools["antigravity_capture_screen"]["inputSchema"]["properties"]
        self.assertIn("crop_rect", cap_props)
        self.assertIn("max_dimension", cap_props)
        self.assertIn("quality", cap_props)
        self.assertIn("format", cap_props)

        # 2. antigravity_sensor
        self.assertIn("antigravity_sensor", tools)
        sensor_props = tools["antigravity_sensor"]["inputSchema"]["properties"]
        self.assertIn("crop_rect", sensor_props)
        self.assertIn("max_dimension", sensor_props)
        self.assertIn("quality", sensor_props)
        self.assertIn("format", sensor_props)
        # Verify mode enum remains intact
        self.assertEqual(sensor_props["mode"]["enum"], ["som", "dom", "query_ax", "verify", "prime"])

        # 3. Disk schemas in ~/.gemini/antigravity/mcp/antigravity-os
        schema_dir = os.path.expanduser("~/.gemini/antigravity/mcp/antigravity-os")
        sensor_json = os.path.join(schema_dir, "antigravity_sensor.json")
        cap_json = os.path.join(schema_dir, "antigravity_capture_screen.json")

        self.assertTrue(os.path.exists(sensor_json))
        self.assertTrue(os.path.exists(cap_json))

        with open(sensor_json, "r") as f:
            s_data = json.load(f)
        s_props = s_data["parameters"]["properties"]
        self.assertIn("crop_rect", s_props)
        self.assertIn("max_dimension", s_props)
        self.assertIn("quality", s_props)
        self.assertIn("format", s_props)
        self.assertEqual(s_props["mode"]["enum"], ["som", "dom", "query_ax", "verify", "prime"])

        with open(cap_json, "r") as f:
            c_data = json.load(f)
        c_props = c_data["parameters"]["properties"]
        self.assertIn("crop_rect", c_props)
        self.assertIn("max_dimension", c_props)
        self.assertIn("quality", c_props)
        self.assertIn("format", c_props)


if __name__ == "__main__":
    unittest.main()
