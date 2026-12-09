"""
Unit tests for PerceptionActuationBridge (Universal Perception-Actuation Bridge).
"""

import unittest
from unittest.mock import MagicMock, patch
from src.bridge.perception_actuation_bridge import PerceptionActuationBridge, BridgeBenchmarkResult


class TestPerceptionActuationBridge(unittest.TestCase):

    def setUp(self):
        self.bridge = PerceptionActuationBridge()

    def tearDown(self):
        self.bridge.close()

    def test_screen_coordinate_translation_formula(self):
        """Validates verified dynamic screen calibration formula."""
        geom = {
            "screenX": 1279,
            "screenY": 30,
            "outerWidth": 1281,
            "outerHeight": 1320,
            "innerWidth": 1281,
            "innerHeight": 1233,
            "toolbarHeight": 87
        }
        dom_x, dom_y = 36, 32
        sx, sy = self.bridge.translate_dom_to_screen(dom_x, dom_y, geom)
        self.assertEqual(sx, 1279 + 36)
        self.assertEqual(sy, 30 + 87 + 32)
        self.assertEqual(sx, 1315)
        self.assertEqual(sy, 149)

    def test_find_target_element_by_index(self):
        """Validates target lookup by numeric index string."""
        elements = [
            {"index": 1, "text": "Main menu", "center": {"x": 36, "y": 32}},
            {"index": 2, "text": "Compose", "center": {"x": 79, "y": 100}},
            {"index": 3, "text": "Inbox", "center": {"x": 83, "y": 160}}
        ]
        matched = self.bridge.find_target_element("2", elements)
        self.assertIsNotNone(matched)
        self.assertEqual(matched["text"], "Compose")
        self.assertEqual(matched["index"], 2)

    def test_find_target_element_by_exact_substring(self):
        """Validates target lookup by semantic text substring."""
        elements = [
            {"index": 1, "text": "Main menu", "center": {"x": 36, "y": 32}},
            {"index": 2, "text": "Compose email", "center": {"x": 79, "y": 100}},
            {"index": 3, "text": "Primary Inbox", "center": {"x": 83, "y": 160}}
        ]
        matched = self.bridge.find_target_element("compose", elements)
        self.assertIsNotNone(matched)
        self.assertEqual(matched["index"], 2)

    def test_find_target_element_by_fuzzy_tokens(self):
        """Validates target lookup by token overlap."""
        elements = [
            {"index": 1, "text": "Advanced search options in Gmail", "center": {"x": 948, "y": 31}},
            {"index": 2, "text": "Google Account Settings", "center": {"x": 1103, "y": 32}}
        ]
        matched = self.bridge.find_target_element("search options", elements)
        self.assertIsNotNone(matched)
        self.assertEqual(matched["index"], 1)

    def test_find_target_element_not_found(self):
        """Validates behavior when query does not match any element."""
        elements = [
            {"index": 1, "text": "Main menu", "center": {"x": 36, "y": 32}}
        ]
        matched = self.bridge.find_target_element("nonexistent_button_xyz", elements)
        self.assertIsNone(matched)

    def test_benchmark_result_serialization(self):
        """Validates BridgeBenchmarkResult dataclass formatting."""
        res = BridgeBenchmarkResult(
            target_query="Compose",
            target_matched="Compose",
            target_index=2,
            dom_coordinates=(79, 100),
            screen_coordinates=(1358, 217),
            window_origin=(1279, 30),
            toolbar_height=87,
            geometry_probe_ms=0.45,
            perception_extract_ms=0.22,
            search_match_ms=0.08,
            actuation_glide_ms=120.5,
            total_cycle_ms=121.25,
            clicked=False,
            status="SUCCESS"
        )
        d = res.to_dict()
        self.assertEqual(d["target_query"], "Compose")
        self.assertEqual(d["dom_coords"], "(79, 100)")
        self.assertEqual(d["screen_coords"], "(1358, 217)")
        self.assertEqual(d["total_cycle_ms"], 121.25)
        self.assertEqual(d["status"], "SUCCESS")

    @patch.object(PerceptionActuationBridge, 'probe_chrome_geometry')
    @patch.object(PerceptionActuationBridge, 'extract_dom_elements')
    def test_navigate_and_actuate_mocked(self, mock_extract, mock_probe):
        """Validates complete bridge execution with mocked virtual cursor."""
        mock_probe.return_value = {
            "screenX": 1000, "screenY": 50,
            "outerWidth": 1200, "outerHeight": 800,
            "innerWidth": 1200, "innerHeight": 715,
            "toolbarHeight": 85
        }
        mock_extract.return_value = [
            {"index": 1, "text": "Save Draft", "center": {"x": 50, "y": 40}}
        ]

        mock_cursor = MagicMock()
        mock_cursor.glide_to.return_value = None
        mock_cursor.pulse.return_value = None

        bridge = PerceptionActuationBridge(virtual_cursor=mock_cursor)
        result = bridge.navigate_and_actuate(query="Save Draft", speed_mode="instant")

        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.target_matched, "Save Draft")
        self.assertEqual(result.screen_coordinates, (1050, 175))
        mock_cursor.glide_to.assert_called_once_with(1050, 175, duration_ms=0.0, wait=True)
        mock_cursor.pulse.assert_called_once_with(wait=True)


if __name__ == "__main__":
    unittest.main()
