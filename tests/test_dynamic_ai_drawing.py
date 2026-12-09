"""
Unit tests for Dynamic AI Vector Drawing and Preset Deprecation.
Verifies that:
1. antigravity_draw_canvas accepts dynamic lists of Bézier stroke dictionaries.
2. Calling antigravity_draw_canvas with dynamic strokes executes without static presets.
3. HybridPaintingOrchestrator executes dynamic strokes on blank canvases.
4. Legacy presets emit deprecation notices.
"""

import unittest
import numpy as np
from src.mcp.server import handle_tool_call, list_tools
from src.creative.hybrid_painter import (
    HybridPaintingOrchestrator,
    create_synthetic_canvas
)


class TestDynamicAIDrawing(unittest.TestCase):
    def setUp(self):
        self.dynamic_strokes = [
            {
                "name": "rocket_fuselage_left",
                "p0": (400, 150),
                "p1": (350, 250),
                "p2": (350, 450),
                "snap_p0": False,
                "snap_p2": False,
                "steps": 15,
                "duration": 0.05
            },
            {
                "name": "rocket_fuselage_right",
                "p0": (400, 150),
                "p1": (450, 250),
                "p2": (450, 450),
                "snap_p0": False,
                "snap_p2": False,
                "steps": 15,
                "duration": 0.05
            },
            {
                "name": "rocket_base",
                "p0": (350, 450),
                "p1": (400, 460),
                "p2": (450, 450),
                "snap_p0": False,
                "snap_p2": False,
                "steps": 10,
                "duration": 0.03
            }
        ]

    def test_01_blank_canvas_creation(self):
        """Verify create_synthetic_canvas with 'blank' produces a pure white canvas."""
        canvas = create_synthetic_canvas(shape_type="blank", width=400, height=300)
        self.assertEqual(canvas.shape, (300, 400, 3))
        self.assertTrue(np.all(canvas == 255), "Canvas must be completely blank white pixels")

    def test_02_dynamic_strokes_in_orchestrator(self):
        """Verify HybridPaintingOrchestrator executes dynamic caller-supplied strokes."""
        canvas = create_synthetic_canvas(shape_type="blank", width=800, height=600)
        orchestrator = HybridPaintingOrchestrator(dry_run=True, default_speed_mode="fast")
        report = orchestrator.ground_and_execute_chunk(
            semantic_goals=self.dynamic_strokes,
            canvas_img_or_path=canvas,
            speed_mode="fast"
        )
        self.assertFalse(report.get("aborted", True))
        self.assertEqual(report.get("strokes_total"), 3)
        self.assertEqual(report.get("strokes_executed"), 3)

    def test_03_mcp_draw_canvas_dynamic_strokes(self):
        """Verify antigravity_draw_canvas MCP tool processes dynamic strokes payload."""
        res = handle_tool_call("antigravity_draw_canvas", {
            "strokes": self.dynamic_strokes,
            "speed_mode": "fast",
            "dry_run": True
        })
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("3 dynamic strokes", text)
        self.assertIn("SUCCESS", text)
        self.assertNotIn("DEPRECATION NOTICE", text, "Dynamic strokes must not trigger deprecation notice")

    def test_04_mcp_draw_canvas_legacy_preset_deprecation(self):
        """Verify legacy presets emit deprecation notices in MCP responses."""
        res = handle_tool_call("antigravity_draw_canvas", {
            "preset": "football",
            "speed_mode": "fast",
            "dry_run": True
        })
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("DEPRECATION NOTICE", text, "Legacy presets must trigger deprecation notice")

    def test_05_schema_exposes_strokes(self):
        """Verify MCP schema exposes 'strokes' property."""
        tools = list_tools()
        draw_tool = next(t for t in tools if t["name"] == "antigravity_draw_canvas")
        props = draw_tool["inputSchema"]["properties"]
        self.assertIn("strokes", props)
        self.assertEqual(props["strokes"]["type"], "array")


if __name__ == "__main__":
    unittest.main()
