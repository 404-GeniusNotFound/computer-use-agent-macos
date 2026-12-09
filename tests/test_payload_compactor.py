import os
import sys
import unittest
from unittest.mock import patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.perception.payload_compactor import (
    PayloadPolicy,
    PerceptionPayloadCompactor,
    Viewport,
    compact_perception_payload,
    estimate_tokens,
    extract_bounds,
)
from src.mcp.server import _dispatch_tool_call, list_tools


class TestPerceptionPayloadCompactor(unittest.TestCase):
    def setUp(self):
        self.viewport = Viewport(0, 0, 1280, 800)

    def test_filters_hidden_offscreen_inactive_and_noninteractive(self):
        candidates = [
            {"id": "share", "role": "button", "label": "Share", "bounds": [1100, 10, 100, 40], "source": "dom"},
            {"id": "hidden", "role": "button", "label": "Hidden", "bounds": [1, 1, 10, 10], "visible": False},
            {"id": "off", "role": "button", "label": "Offscreen", "bounds": [1500, 1, 10, 10]},
            {"id": "back", "role": "button", "label": "Background", "bounds": [1, 1, 10, 10], "active_window": False},
            {"id": "decor", "role": "heading", "label": "Decorative", "bounds": [1, 1, 10, 10]},
            {"id": "zero", "role": "button", "label": "Zero", "bounds": [1, 1, 0, 10]},
        ]

        result = compact_perception_payload(candidates, viewport=self.viewport)

        self.assertEqual(result.marks, [{"id": "share", "role": "button", "label": "Share"}])
        self.assertEqual(result.stats["hidden"], 2)
        self.assertEqual(result.stats["offscreen"], 1)
        self.assertEqual(result.stats["inactive_window"], 1)
        self.assertEqual(result.stats["noninteractive"], 1)

    def test_keeps_geometry_only_in_rich_map(self):
        candidate = {
            "id": "2",
            "tag": "[2]",
            "x": 15,
            "y": 17,
            "w": 29,
            "h": 29,
            "center_x": 29,
            "center_y": 31,
            "center": [29, 31],
            "role": "button",
            "label": "Menu",
            "source": "dom",
        }

        result = compact_perception_payload([candidate], viewport=self.viewport)

        self.assertEqual(result.text, '[2] button "Menu"')
        self.assertEqual(set(result.model_payload()), {"content", "estimated_tokens"})
        self.assertNotIn("center", result.model_payload()["content"])
        self.assertNotIn("bounds", result.model_payload()["content"])
        self.assertEqual(result.rich_map["2"]["center"], [29, 31])

    def test_clips_partially_visible_geometry_for_safe_local_actuation(self):
        candidate = {
            "id": "partial",
            "role": "button",
            "label": "Partially visible",
            "bounds": [-20, 10, 50, 40],
            "source": "dom",
        }

        result = compact_perception_payload([candidate], viewport=self.viewport)

        self.assertEqual(result.rich_map["partial"]["visible_bounds"], [0, 10.0, 30.0, 40.0])
        self.assertEqual(result.rich_map["partial"]["visible_center"], [15.0, 30.0])
        self.assertNotIn("visible_bounds", result.text)

    def test_suppresses_contours_when_semantic_elements_exist(self):
        candidates = [
            {"id": "share", "role": "button", "label": "Share", "bounds": [10, 10, 80, 30], "source": "dom"},
            *[
                {"id": f"c{i}", "role": "contour", "label": f"contour_{i}", "bounds": [i, i, 10, 10], "source": "contour"}
                for i in range(20)
            ],
        ]

        result = compact_perception_payload(candidates, viewport=self.viewport)

        self.assertEqual([mark["id"] for mark in result.marks], ["share"])
        self.assertEqual(result.stats["contours_suppressed"], 20)

    def test_problem_shape_stays_tiny_with_many_contours(self):
        candidates = [
            {"id": "share", "role": "button", "label": "Share", "bounds": [1100, 10, 100, 40], "source": "dom"},
            {"id": "title", "role": "textbox", "label": "Document title", "bounds": [20, 10, 300, 40], "source": "dom"},
            {"id": "body", "role": "document", "label": "Document body", "bounds": [100, 100, 900, 600], "source": "ax"},
            *[
                {"id": f"contour_{i}", "role": "contour", "label": f"contour_{i}", "bounds": [i % 1000, i % 700, 10, 10], "source": "contour"}
                for i in range(1, 141)
            ],
        ]

        result = compact_perception_payload(candidates, viewport=self.viewport)

        self.assertEqual(len(result.marks), 3)
        self.assertLess(len(result.text.encode("utf-8")), 150)
        self.assertLess(result.estimated_tokens, 40)
        self.assertEqual(result.stats["contours_suppressed"], 140)

    def test_uses_contours_only_as_fallback(self):
        contours = [
            {"id": "c1", "role": "contour", "label": "", "bounds": [20, 20, 20, 20], "source": "contour"},
            {"id": "c2", "role": "contour", "label": "", "bounds": [50, 20, 20, 20], "source": "contour"},
        ]

        result = compact_perception_payload(contours, viewport=self.viewport)

        self.assertEqual(result.marks, [
            {"id": "1", "role": "visual_target"},
            {"id": "2", "role": "visual_target"},
        ])
        self.assertNotIn("contour", result.text)

    def test_canvas_mode_limits_contours_to_canvas_bounds(self):
        candidates = [
            {"id": "canvas", "role": "canvas", "label": "Document body", "bounds": [100, 100, 500, 500], "source": "ax"},
            {"id": "inside", "role": "contour", "bounds": [150, 150, 10, 10], "source": "contour"},
            {"id": "outside", "role": "contour", "bounds": [800, 150, 10, 10], "source": "contour"},
        ]

        result = compact_perception_payload(candidates, viewport=self.viewport, mode="canvas")

        self.assertEqual({mark["id"] for mark in result.marks}, {"canvas", "2"})
        self.assertIn("visual_target", result.text)
        self.assertEqual(result.stats["contours_suppressed"], 1)

    def test_deduplicates_dom_and_ax_and_prefers_dom(self):
        candidates = [
            {"id": "ax-share", "role": "button", "label": "Share", "bounds": [10, 10, 100, 40], "source": "ax"},
            {"id": "dom-share", "role": "button", "label": "Share", "bounds": [10, 10, 100, 40], "source": "dom"},
        ]

        result = compact_perception_payload(candidates, viewport=self.viewport)

        self.assertEqual([mark["id"] for mark in result.marks], ["dom-share"])
        self.assertEqual(result.stats["duplicates"], 1)

    def test_hard_element_character_and_token_budgets(self):
        candidates = [
            {"id": str(i), "role": "button", "label": "A fairly long accessible button label", "bounds": [i * 10, 10, 8, 8], "source": "dom"}
            for i in range(20)
        ]
        policy = PayloadPolicy(max_elements=5, max_chars=100, max_estimated_tokens=20, max_label_chars=30)

        result = PerceptionPayloadCompactor(policy).compact(candidates, viewport=self.viewport)

        self.assertLessEqual(len(result.marks), 5)
        self.assertLessEqual(len(result.text), 100)
        self.assertLessEqual(result.estimated_tokens, 20)
        self.assertGreater(result.stats["budget_omitted"], 0)
        self.assertGreater(result.omitted, 0)

    def test_query_ranks_exact_match_first(self):
        candidates = [
            {"id": "save-as", "role": "button", "label": "Save as", "bounds": [10, 10, 10, 10], "source": "dom"},
            {"id": "share", "role": "button", "label": "Share", "bounds": [30, 10, 10, 10], "source": "dom"},
            {"id": "save", "role": "button", "label": "Save", "bounds": [50, 10, 10, 10], "source": "ax"},
        ]

        result = compact_perception_payload(candidates, viewport=self.viewport, query="save", mode="targeted")

        self.assertEqual(result.marks[0]["id"], "save")
        self.assertNotIn("share", {mark["id"] for mark in result.marks})
        self.assertEqual(result.stats["query_filtered"], 1)

    def test_sanitizes_multiline_labels(self):
        result = compact_perception_payload(
            [{"id": "x", "role": "button", "label": '  Share\n\t"now"  ', "bounds": [1, 1, 10, 10]}],
            viewport=self.viewport,
        )
        self.assertEqual(result.text, '[x] button "Share \'now\'"')

    def test_supports_common_bounds_representations(self):
        self.assertEqual(extract_bounds({"bounds": {"x": 1, "y": 2, "width": 3, "height": 4}}), (1.0, 2.0, 3.0, 4.0))
        self.assertEqual(extract_bounds({"bounds": [1, 2, 3, 4]}), (1.0, 2.0, 3.0, 4.0))
        self.assertEqual(extract_bounds({"x": 1, "y": 2, "w": 3, "h": 4}), (1.0, 2.0, 3.0, 4.0))

    def test_empty_result_is_small_and_explicit(self):
        result = compact_perception_payload([], viewport=self.viewport)
        self.assertEqual(result.text, "No visible interactive elements.")
        self.assertEqual(result.marks, [])
        self.assertEqual(result.estimated_tokens, estimate_tokens(result.text))

    def test_invalid_mode_and_policy_fail_fast(self):
        with self.assertRaises(ValueError):
            PayloadPolicy(max_elements=0)
        with self.assertRaises(ValueError):
            compact_perception_payload([], mode="debug")


class TestSensorPayloadBoundary(unittest.TestCase):
    class _FakeSensor:
        def sense(self, **kwargs):
            tag_map = {
                "1": {"id": "1", "role": "button", "label": "Share", "x": 1100, "y": 10, "w": 100, "h": 40, "center_x": 1150, "center_y": 30, "center": [1150, 30], "source": "dom"},
                "2": {"id": "2", "role": "textbox", "label": "Document title", "x": 20, "y": 10, "w": 300, "h": 40, "center_x": 170, "center_y": 30, "center": [170, 30], "source": "dom"},
                "3": {"id": "3", "role": "document", "label": "Document body", "x": 100, "y": 100, "w": 900, "h": 600, "center_x": 550, "center_y": 400, "center": [550, 400], "source": "ax"},
            }
            for index in range(4, 144):
                tag_map[str(index)] = {
                    "id": str(index),
                    "role": "contour",
                    "label": f"contour_{index}",
                    "x": index,
                    "y": index,
                    "w": 10,
                    "h": 10,
                    "center_x": index + 5,
                    "center_y": index + 5,
                    "center": [index + 5, index + 5],
                    "source": "contour",
                }
            return {
                "ok": True,
                "mode": "som",
                "count": len(tag_map),
                "tag_map": tag_map,
                "elements": list(tag_map.values()),
                "width": 1280,
                "height": 800,
                "image_path": "/tmp/marked.jpg",
                "clean_image_path": "/tmp/clean.jpg",
                "elapsed_ms": 2.5,
            }

    def test_mcp_sensor_never_serializes_raw_tag_map(self):
        with patch("src.mcp.server.get_sensor", return_value=self._FakeSensor()):
            result = _dispatch_tool_call("antigravity_sensor", {
                "mode": "som",
                "visible_only": True,
                "max_elements": 40,
                "max_output_chars": 4_000,
                "max_output_tokens": 800,
            })

        text = result["content"][0]["text"]
        self.assertFalse(result["isError"])
        self.assertIn("- Visible Targets:", text)
        self.assertIn('[1] button "Share"', text)
        self.assertIn('[2] textbox "Document title"', text)
        self.assertNotIn("Tag Map JSON", text)
        self.assertNotIn("center_x", text)
        self.assertNotIn("contour_", text)
        self.assertIn("140 raw candidates omitted", text)
        self.assertLess(len(text.encode("utf-8")), 1_000)

    def test_sensor_schema_exposes_structural_budget_controls(self):
        sensor = next(tool for tool in list_tools() if tool["name"] == "antigravity_sensor")
        properties = sensor["inputSchema"]["properties"]
        for name in (
            "visible_only",
            "include_offscreen",
            "interactive_only",
            "payload_mode",
            "perception_query",
            "max_elements",
            "max_output_chars",
            "max_output_tokens",
        ):
            self.assertIn(name, properties)


if __name__ == "__main__":
    unittest.main()
