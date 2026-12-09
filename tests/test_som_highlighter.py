#!/usr/bin/env python3
"""
Unit & Integration Tests for Set-of-Marks Color Bounding Box Highlighter
Antigravity-OS Universal Perception Subsystem
"""

import os
import sys
import json
import math
import unittest
from pathlib import Path
from PIL import Image
import numpy as np

# Ensure project root in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.som_highlighter import (
    HighlighterMode,
    MarkColor,
    ColorPaletteGenerator,
    DOMSoMInjector,
    ImageSoMStamper,
)


class TestHighlighterMode(unittest.TestCase):
    """Validates HighlighterMode Enum invariants."""

    def test_enum_members_exist(self):
        self.assertEqual(HighlighterMode.VISIBLE_BOXES.value, "VISIBLE_BOXES")
        self.assertEqual(HighlighterMode.EPHEMERAL_FLASH.value, "EPHEMERAL_FLASH")
        self.assertEqual(HighlighterMode.OFFSCREEN_BUFFER.value, "OFFSCREEN_BUFFER")
        self.assertEqual(HighlighterMode.ZERO_VISION_DOM.value, "ZERO_VISION_DOM")

    def test_enum_string_comparison(self):
        self.assertEqual(HighlighterMode.VISIBLE_BOXES, "VISIBLE_BOXES")
        self.assertEqual(HighlighterMode.EPHEMERAL_FLASH, "EPHEMERAL_FLASH")
        self.assertEqual(HighlighterMode.OFFSCREEN_BUFFER, "OFFSCREEN_BUFFER")
        self.assertEqual(HighlighterMode.ZERO_VISION_DOM, "ZERO_VISION_DOM")


class TestColorPaletteGenerator(unittest.TestCase):
    """Validates Golden-Ratio Hue Spacing and Pre-computed HSV Ranges."""

    def setUp(self):
        self.gen = ColorPaletteGenerator(seed_hue=0.0)

    def test_golden_ratio_spacing(self):
        c0 = self.gen.get_color(0)
        c1 = self.gen.get_color(1)
        c2 = self.gen.get_color(2)

        # Formula: (seed_hue + i * 137.5) % 360
        self.assertAlmostEqual(c0.hue_deg, 0.0, places=2)
        self.assertAlmostEqual(c1.hue_deg, 137.507764 % 360, places=2)
        self.assertAlmostEqual(c2.hue_deg, (2 * 137.507764) % 360, places=2)

    def test_precomputed_hsv_ranges(self):
        c1 = self.gen.get_color(1)
        self.assertIsInstance(c1.hsv_lower, tuple)
        self.assertIsInstance(c1.hsv_upper, tuple)
        self.assertEqual(len(c1.hsv_lower), 3)
        self.assertEqual(len(c1.hsv_upper), 3)
        self.assertTrue(len(c1.hsv_ranges) >= 1)

        # Verify lower bound is <= upper bound for non-wrapping components
        self.assertLessEqual(c1.hsv_lower[1], c1.hsv_upper[1])
        self.assertLessEqual(c1.hsv_lower[2], c1.hsv_upper[2])

    def test_wraparound_hue_ranges(self):
        # Color with hue near 0 (e.g. index 0) wraps around 0 / 180 in OpenCV format
        c0 = self.gen.get_color(0)
        self.assertEqual(c0.hsv_cv[0], 0)
        # Should have 2 ranges due to low_h < 0 wraparound
        self.assertEqual(len(c0.hsv_ranges), 2)
        self.assertEqual(c0.hsv_ranges[0][0][0], 0)  # Starts at 0
        self.assertEqual(c0.hsv_ranges[1][1][0], 179) # Wraps to 179

    def test_palette_batch_generation(self):
        palette = self.gen.get_palette(count=8, start_index=1)
        self.assertEqual(len(palette), 8)
        indices = [c.index for c in palette]
        self.assertEqual(indices, list(range(1, 9)))

        # Ensure hex colors and RGB representations are valid
        for color in palette:
            self.assertTrue(color.hex.startswith("#"))
            self.assertEqual(len(color.hex), 7)
            for ch in color.rgb:
                self.assertTrue(0 <= ch <= 255)
            for ch in color.bgr:
                self.assertTrue(0 <= ch <= 255)

    def test_create_mask(self):
        import cv2
        # Create an artificial image filled with color 1's BGR
        c1 = self.gen.get_color(1)
        img = np.full((100, 100, 3), c1.bgr, dtype=np.uint8)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

        mask = self.gen.create_mask(hsv, 1)
        self.assertEqual(mask.shape, (100, 100))
        # Mask should be all 255 since entire image is color 1
        self.assertTrue(np.all(mask == 255))

        # Different color mask should be all 0
        mask_other = self.gen.create_mask(hsv, 2)
        self.assertTrue(np.all(mask_other == 0))


class TestDOMSoMInjector(unittest.TestCase):
    """Validates JS injection scripts, interactive selector filtering, and cleanup."""

    def setUp(self):
        self.injector = DOMSoMInjector()

    def test_interactive_selectors_coverage(self):
        selectors = self.injector.INTERACTIVE_SELECTORS
        required_targets = [
            "button",
            "a[href]",
            "input:not([type='hidden'])",
            "textarea",
            "select",
            "[role='button']",
            "[role='link']",
            "[role='checkbox']",
            "[contenteditable='true']",
            "[tabindex]:not([tabindex='-1'])",
        ]
        for target in required_targets:
            self.assertIn(target, selectors)

    def test_visible_boxes_mode_script(self):
        js = self.injector.generate_injection_script(mode=HighlighterMode.VISIBLE_BOXES)
        self.assertIn("antigravity-som-container", js)
        self.assertIn("MODE = 'VISIBLE_BOXES'", js)
        self.assertIn("2147483647", js)
        self.assertIn("pointerEvents", js)
        self.assertIn("2px solid", js)
        self.assertIn("[' + index + ']", js)

    def test_ephemeral_flash_mode_script(self):
        flash_duration = 350
        js = self.injector.generate_injection_script(
            mode=HighlighterMode.EPHEMERAL_FLASH,
            flash_duration_ms=flash_duration,
        )
        self.assertIn("MODE = 'EPHEMERAL_FLASH'", js)
        self.assertIn(f"FLASH_DURATION_MS = {flash_duration}", js)
        self.assertIn("setTimeout(function()", js)
        self.assertIn("removeExistingContainer()", js)

    def test_offscreen_buffer_mode_script(self):
        js = self.injector.generate_injection_script(mode=HighlighterMode.OFFSCREEN_BUFFER)
        self.assertIn("MODE = 'OFFSCREEN_BUFFER'", js)
        self.assertIn("elements_marked: 0", js)

    def test_zero_vision_dom_mode_script(self):
        js = self.injector.generate_injection_script(mode=HighlighterMode.ZERO_VISION_DOM)
        self.assertIn("MODE = 'ZERO_VISION_DOM'", js)
        self.assertIn("container_id: null", js)
        self.assertIn("document.body.appendChild(container)", js) # container is not appended in ZERO_VISION_DOM branch

    def test_cleanup_script_generation(self):
        cleanup_js = self.injector.generate_cleanup_script()
        self.assertIn("document.getElementById('antigravity-som-container')", cleanup_js)
        self.assertIn("removeChild", cleanup_js)

    def test_clear_highlights_with_runner(self):
        executed = []
        def mock_evaluator(script):
            executed.append(script)
            return True

        result = self.injector.clear_highlights(runner_fn=mock_evaluator)
        self.assertTrue(result)
        self.assertEqual(len(executed), 1)
        self.assertIn("antigravity-som-container", executed[0])

    def test_parse_injection_result(self):
        sample = {
            "mode": "VISIBLE_BOXES",
            "elements_marked": 2,
            "elements": [
                {"index": 1, "tag": "button", "text": "Submit", "rect": {"x": 10, "y": 20, "w": 80, "h": 30}},
                {"index": 2, "tag": "a", "text": "Home", "rect": {"x": 100, "y": 20, "w": 60, "h": 30}}
            ]
        }
        parsed = self.injector.parse_injection_result(json.dumps(sample))
        self.assertEqual(parsed["elements_marked"], 2)
        self.assertEqual(len(parsed["elements"]), 2)
        self.assertEqual(parsed["elements"][0]["tag"], "button")


class TestImageSoMStamper(unittest.TestCase):
    """Validates stamping colored boxes and badges onto offscreen image buffers."""

    def setUp(self):
        self.stamper = ImageSoMStamper()

    def test_stamp_boxes_pil_image(self):
        base_img = Image.new("RGB", (400, 300), color=(240, 240, 240))
        boxes = [
            (50, 60, 100, 40),
            (200, 150, 80, 50),
        ]
        annotated, mark_map = self.stamper.stamp_boxes(base_img, boxes)

        self.assertIsInstance(annotated, Image.Image)
        self.assertEqual(annotated.size, (400, 300))
        self.assertEqual(len(mark_map), 2)
        self.assertIn(1, mark_map)
        self.assertIn(2, mark_map)

        # Check mark 1 geometry
        m1 = mark_map[1]
        self.assertEqual(m1["rect"], (50, 60, 100, 40))
        self.assertEqual(m1["center"], (100, 80))
        self.assertEqual(m1["tag"], "[1]")

        # Check mark 2 geometry
        m2 = mark_map[2]
        self.assertEqual(m2["rect"], (200, 150, 80, 50))
        self.assertEqual(m2["center"], (240, 175))
        self.assertEqual(m2["tag"], "[2]")

    def test_stamp_boxes_numpy_array(self):
        base_np = np.full((300, 400, 3), 240, dtype=np.uint8)
        boxes = [
            {"x": 30, "y": 40, "w": 70, "h": 35},
            {"x": 150, "y": 100, "w": 90, "h": 45},
        ]
        annotated_np, mark_map = self.stamper.stamp_boxes(base_np, boxes)

        self.assertIsInstance(annotated_np, np.ndarray)
        self.assertEqual(annotated_np.shape, (300, 400, 3))
        self.assertEqual(len(mark_map), 2)
        self.assertEqual(mark_map[1]["rect"], (30, 40, 70, 35))
        self.assertEqual(mark_map[1]["center"], (65, 57))


if __name__ == "__main__":
    unittest.main()
