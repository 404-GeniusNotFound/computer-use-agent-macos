#!/usr/bin/env python3
"""
🧪 Test Suite: Viewport-Only Extraction Defaults & Offscreen Escape Hatch (Phase 4)
Antigravity-OS Sensory Tuning Verification

Validates:
  1. chrome_cdp.build_interactive_elements_js defaults to visible_only=True (filtering offscreen elements).
  2. chrome_cdp.build_interactive_elements_js supports include_offscreen=True escape hatch.
  3. chrome_cdp.ChromeCDPInspector.extract_interactive_elements defaults to visible_only=True, filtering offscreen and zero-area elements.
  4. chrome_cdp.ChromeCDPInspector.extract_interactive_elements retains offscreen elements when include_offscreen=True.
  5. chrome_cdp.ChromeCDPInspector.inspect, find_element, find_element_by_text forward viewport parameters.
  6. structural_grounder.StructuralGrounder.extract_ax_elements defaults to visible_only=True, filtering elements outside main display or with zero dimensions.
  7. structural_grounder.StructuralGrounder.extract_ax_elements retains offscreen elements when include_offscreen=True.
  8. structural_grounder.StructuralGrounder.capture_frame and ground_and_locate forward viewport parameters.
  9. unified_sensor.UnifiedSensor.sense defaults to visible_only=True, include_offscreen=False.
  10. unified_sensor.UnifiedSensor.sense forwards visible_only and include_offscreen to chrome_cdp and grounder calls.
  11. unified_sensor.UnifiedSensor returns visible_only and include_offscreen in result dictionary.
"""

import os
import sys
import json
import unittest
from unittest.mock import MagicMock, patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from perception.chrome_cdp import (
    ChromeCDPInspector,
    build_interactive_elements_js,
    JS_GET_INTERACTIVE_ELEMENTS,
    JS_EXTRACT_ELEMENTS
)
from perception.structural_grounder import StructuralGrounder
from perception.unified_sensor import UnifiedSensor, sense


class TestChromeCDPViewportDefaults(unittest.TestCase):
    """Test suite for Chrome CDP DOM viewport filtering defaults and escape hatch."""

    def test_01_build_interactive_elements_js_defaults(self):
        """Verify build_interactive_elements_js defaults to visible_only=True with viewport filters."""
        default_js = build_interactive_elements_js()
        self.assertIn("rect.bottom < 0", default_js)
        self.assertIn("rect.top > window.innerHeight", default_js)
        self.assertIn("rect.right < 0", default_js)
        self.assertIn("rect.left > window.innerWidth", default_js)
        self.assertIn("rect.width <= 0 || rect.height <= 0", default_js)

        # Verify exported constants match default
        self.assertEqual(default_js, JS_GET_INTERACTIVE_ELEMENTS)
        self.assertEqual(default_js, JS_EXTRACT_ELEMENTS)

    def test_02_build_interactive_elements_js_offscreen_escape_hatch(self):
        """Verify include_offscreen=True omits viewport boundary filtering."""
        offscreen_js = build_interactive_elements_js(include_offscreen=True)
        self.assertNotIn("rect.bottom < 0 || rect.top > window.innerHeight", offscreen_js)
        self.assertNotIn("rect.right < 0 || rect.left > window.innerWidth", offscreen_js)
        # Zero area check is preserved
        self.assertIn("rect.width <= 0 || rect.height <= 0", offscreen_js)

        # visible_only=False also omits viewport filter
        non_visible_js = build_interactive_elements_js(visible_only=False)
        self.assertNotIn("rect.bottom < 0 || rect.top > window.innerHeight", non_visible_js)

    def test_03_extract_interactive_elements_default_filtering(self):
        """Verify extract_interactive_elements defaults to visible_only=True and filters offscreen elements."""
        inspector = ChromeCDPInspector()
        mock_raw_elements = [
            {"id": "onscreen_btn", "tag": "button", "role": "button", "text": "Submit",
             "bounds": {"x": 100, "y": 200, "w": 80, "h": 30}},
            {"id": "offscreen_top", "tag": "button", "role": "button", "text": "Hidden Above",
             "bounds": {"x": 100, "y": -150, "w": 80, "h": 30}},
            {"id": "offscreen_left", "tag": "button", "role": "button", "text": "Hidden Left",
             "bounds": {"x": -200, "y": 100, "w": 80, "h": 30}},
            {"id": "zero_dim", "tag": "button", "role": "button", "text": "Ghost",
             "bounds": {"x": 100, "y": 100, "w": 0, "h": 0}},
        ]

        with patch.object(inspector, "execute_javascript", return_value=mock_raw_elements), \
             patch.object(inspector, "get_window_bounds", return_value={"x": 0, "y": 0, "w": 1280, "h": 800}):
            elements = inspector.extract_interactive_elements()

            # By default (visible_only=True, include_offscreen=False), only onscreen_btn survives
            self.assertEqual(len(elements), 1)
            self.assertEqual(elements[0]["id"], "onscreen_btn")

    def test_04_extract_interactive_elements_include_offscreen_escape_hatch(self):
        """Verify include_offscreen=True retains offscreen elements while filtering zero dimensions."""
        inspector = ChromeCDPInspector()
        mock_raw_elements = [
            {"id": "onscreen_btn", "tag": "button", "role": "button", "text": "Submit",
             "bounds": {"x": 100, "y": 200, "w": 80, "h": 30}},
            {"id": "offscreen_top", "tag": "button", "role": "button", "text": "Hidden Above",
             "bounds": {"x": 100, "y": -150, "w": 80, "h": 30}},
            {"id": "offscreen_left", "tag": "button", "role": "button", "text": "Hidden Left",
             "bounds": {"x": -200, "y": 100, "w": 80, "h": 30}},
            {"id": "zero_dim", "tag": "button", "role": "button", "text": "Ghost",
             "bounds": {"x": 100, "y": 100, "w": 0, "h": 0}},
        ]

        with patch.object(inspector, "execute_javascript", return_value=mock_raw_elements), \
             patch.object(inspector, "get_window_bounds", return_value={"x": 0, "y": 0, "w": 1280, "h": 800}):
            elements = inspector.extract_interactive_elements(include_offscreen=True)

            # Both onscreen and offscreen elements are retained, zero_dim is filtered
            self.assertEqual(len(elements), 3)
            ids = [e["id"] for e in elements]
            self.assertIn("onscreen_btn", ids)
            self.assertIn("offscreen_top", ids)
            self.assertIn("offscreen_left", ids)
            self.assertNotIn("zero_dim", ids)

    def test_05_inspect_and_find_element_forward_viewport_parameters(self):
        """Verify inspect(), find_element(), and find_element_by_text forward viewport parameters."""
        inspector = ChromeCDPInspector()

        with patch.object(inspector, "extract_interactive_elements", return_value=[]) as mock_extract:
            inspector.inspect(include_offscreen=True, visible_only=False)
            mock_extract.assert_called_with(
                tab_id=None,
                include_offscreen=True,
                visible_only=False,
                highlight_elements=False,
                tab_url_pattern=None
            )

        with patch.object(inspector, "extract_interactive_elements", return_value=[{"index": 1, "text": "Search"}]) as mock_extract:
            el = inspector.find_element("Search", include_offscreen=True, visible_only=False)
            self.assertIsNotNone(el)
            mock_extract.assert_called_with(
                highlight_elements=False,
                tab_id=None,
                include_offscreen=True,
                visible_only=False
            )

        with patch.object(inspector, "extract_interactive_elements", return_value=[{"index": 1, "text": "Click Me", "role": "button"}]) as mock_extract:
            el = inspector.find_element_by_text("Click", include_offscreen=True, visible_only=False)
            self.assertIsNotNone(el)
            mock_extract.assert_called_with(
                include_offscreen=True,
                visible_only=False
            )


class TestStructuralGrounderAXViewportDefaults(unittest.TestCase):
    """Test suite for StructuralGrounder AX tree viewport defaults and escape hatch."""

    def setUp(self):
        self.mock_ax = MagicMock()
        self.grounder = StructuralGrounder(accessibility_inspector=self.mock_ax)

    def test_06_extract_ax_elements_defaults_to_visible_only(self):
        """Verify extract_ax_elements defaults to visible_only=True and filters elements outside main display."""
        # Main display: 0, 0, 1920, 1080
        display_bounds = {"x": 0.0, "y": 0.0, "w": 1920.0, "h": 1080.0}
        raw_items = [
            {"title": "Visible Button", "role": "AXButton", "bounds": [200, 200, 100, 40]},
            {"title": "Offscreen Right", "role": "AXButton", "bounds": [2500, 200, 100, 40]},
            {"title": "Offscreen Bottom", "role": "AXButton", "bounds": [200, 1500, 100, 40]},
            {"title": "Offscreen Negative", "role": "AXButton", "bounds": [-300, 200, 100, 40]},
            {"title": "Zero Area Element", "role": "AXButton", "bounds": [200, 200, 0, 40]},
        ]
        self.mock_ax.inspect.return_value = raw_items

        # Default invocation (visible_only=True, include_offscreen=False)
        elements = self.grounder.extract_ax_elements(
            app_name="Finder",
            display_bounds=display_bounds
        )

        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0]["text"], "Visible Button")
        self.assertEqual(elements[0]["source"], "ax")

    def test_07_extract_ax_elements_include_offscreen_escape_hatch(self):
        """Verify extract_ax_elements retains offscreen elements when include_offscreen=True."""
        display_bounds = {"x": 0.0, "y": 0.0, "w": 1920.0, "h": 1080.0}
        raw_items = [
            {"title": "Visible Button", "role": "AXButton", "bounds": [200, 200, 100, 40]},
            {"title": "Offscreen Right", "role": "AXButton", "bounds": [2500, 200, 100, 40]},
            {"title": "Offscreen Bottom", "role": "AXButton", "bounds": [200, 1500, 100, 40]},
            {"title": "Offscreen Negative", "role": "AXButton", "bounds": [-300, 200, 100, 40]},
            {"title": "Zero Area Element", "role": "AXButton", "bounds": [200, 200, 0, 40]},
        ]
        self.mock_ax.inspect.return_value = raw_items

        elements = self.grounder.extract_ax_elements(
            app_name="Finder",
            include_offscreen=True,
            display_bounds=display_bounds
        )

        # Offscreen elements retained (4 items), zero area filtered
        self.assertEqual(len(elements), 4)
        titles = [e["text"] for e in elements]
        self.assertIn("Visible Button", titles)
        self.assertIn("Offscreen Right", titles)
        self.assertIn("Offscreen Bottom", titles)
        self.assertIn("Offscreen Negative", titles)
        self.assertNotIn("Zero Area Element", titles)

    def test_08_capture_frame_and_ground_locate_forward_viewport_parameters(self):
        """Verify capture_frame and ground_and_locate forward visible_only and include_offscreen."""
        with patch.object(self.grounder, "extract_ax_elements", return_value=[]) as mock_extract_ax, \
             patch.object(self.grounder, "extract_dom_elements", return_value=[]) as mock_extract_dom:

            # Native app routing to extract_ax_elements
            self.grounder.capture_frame(app_name="Finder", visible_only=True, include_offscreen=False)
            mock_extract_ax.assert_called_once()
            _, kwargs = mock_extract_ax.call_args
            self.assertTrue(kwargs["visible_only"])
            self.assertFalse(kwargs["include_offscreen"])

            # Web browser routing to extract_dom_elements
            self.grounder.capture_frame(app_name="Google Chrome", visible_only=False, include_offscreen=True)
            mock_extract_dom.assert_called_once()
            _, kwargs_dom = mock_extract_dom.call_args
            self.assertFalse(kwargs_dom["visible_only"])
            self.assertTrue(kwargs_dom["include_offscreen"])


class TestUnifiedSensorViewportDefaults(unittest.TestCase):
    """Test suite for UnifiedSensor visible_only and include_offscreen forwarding."""

    def test_09_sense_defaults_forward_visible_only(self):
        """Verify UnifiedSensor.sense defaults to visible_only=True, include_offscreen=False and forwards them."""
        mock_cdp = MagicMock()
        mock_cdp.extract_interactive_elements.return_value = [
            {"id": "btn1", "bounds": {"x": 50, "y": 50, "w": 100, "h": 30}, "text": "Save", "role": "button"}
        ]
        mock_grounder = MagicMock()
        mock_grounder.extract_ax_elements.return_value = [
            {"rect": {"x": 60, "y": 60, "w": 80, "h": 30}, "text": "Close", "role": "button"}
        ]

        sensor = UnifiedSensor(mock=True, grounder=mock_grounder)

        with patch("perception.unified_sensor.ChromeCDPInspector", return_value=mock_cdp):
            res = sensor.sense(
                app_name="Google Chrome",
                mode="dom"
            )
            self.assertTrue(res.get("ok"))
            self.assertTrue(res.get("visible_only"))
            self.assertFalse(res.get("include_offscreen"))

            # Verify parameters were passed to CDP
            mock_cdp.extract_interactive_elements.assert_called_once()
            _, cdp_kwargs = mock_cdp.extract_interactive_elements.call_args
            self.assertTrue(cdp_kwargs.get("visible_only"))
            self.assertFalse(cdp_kwargs.get("include_offscreen"))

            # Verify parameters were passed to grounder
            mock_grounder.extract_ax_elements.assert_called_once()
            _, ax_kwargs = mock_grounder.extract_ax_elements.call_args
            self.assertTrue(ax_kwargs.get("visible_only"))
            self.assertFalse(ax_kwargs.get("include_offscreen"))

    def test_10_sense_include_offscreen_escape_hatch_forwarding(self):
        """Verify UnifiedSensor.sense forwards include_offscreen=True escape hatch."""
        mock_cdp = MagicMock()
        mock_cdp.extract_interactive_elements.return_value = []
        mock_grounder = MagicMock()
        mock_grounder.extract_dom_elements.return_value = []
        mock_grounder.extract_ax_elements.return_value = []

        sensor = UnifiedSensor(mock=True)

        res = sensor.sense(
            app_name="Google Chrome",
            mode="dom",
            visible_only=False,
            include_offscreen=True,
            grounder=mock_grounder
        )
        self.assertTrue(res.get("ok"))
        self.assertFalse(res.get("visible_only"))
        self.assertTrue(res.get("include_offscreen"))

        # Verify grounder received include_offscreen=True and visible_only=False
        mock_grounder.extract_dom_elements.assert_called_once()
        _, dom_kwargs = mock_grounder.extract_dom_elements.call_args
        self.assertFalse(dom_kwargs.get("visible_only"))
        self.assertTrue(dom_kwargs.get("include_offscreen"))

        mock_grounder.extract_ax_elements.assert_called_once()
        _, ax_kwargs = mock_grounder.extract_ax_elements.call_args
        self.assertFalse(ax_kwargs.get("visible_only"))
        self.assertTrue(ax_kwargs.get("include_offscreen"))

    def test_11_convenience_sense_function_forwards_parameters(self):
        """Verify module-level sense() function forwards visible_only and include_offscreen."""
        mock_grounder = MagicMock()
        mock_grounder.extract_dom_elements.return_value = []
        mock_grounder.extract_ax_elements.return_value = []

        res = sense(
            app_name="Google Chrome",
            mode="dom",
            visible_only=True,
            include_offscreen=False,
            grounder=mock_grounder,
            mock=True
        )
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("visible_only"))
        self.assertFalse(res.get("include_offscreen"))


if __name__ == "__main__":
    unittest.main()
