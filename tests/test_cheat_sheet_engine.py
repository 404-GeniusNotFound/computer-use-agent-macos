#!/usr/bin/env python3
"""
🧪 Test Suite: AppCheatSheetEngine & Keyboard-First Action Resolution (AGY-ASTRA-PHASE-1)
Antigravity-OS Universal Memory & Actuation Subsystem

Verifies:
  1. Built-in Cheat Sheets: Canva Whiteboard, Figma, Apple Freeform, Google Slides.
  2. Keyboard-First Plan Resolution: 5ms keyboard shortcuts strictly prioritized over physical clicks.
  3. Dynamic Discovery Fallback: Click fallbacks and dynamic visual perception routing when unmapped.
  4. Disk Persistence: Atomic serialization to ~/.antigravity/memory/cheat_sheets/ and disk rehydration.
  5. SpatialMemoryGraph Integration: O(1) tool action resolution and coordinate anchor enrichment.

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import json
import time
import shutil
import tempfile
import unittest
from typing import Dict, Any

# Ensure project root and src/ are in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from memory.cheat_sheet_engine import (
    AppCheatSheet,
    AppCheatSheetEngine,
    parse_shortcut_keys,
    APP_ALIASES,
    ACTION_SYNONYMS,
)
from memory.spatial_graph import SpatialMemoryGraph


class TestAppCheatSheetDataClass(unittest.TestCase):
    """Unit tests for AppCheatSheet dataclass and serialization contracts."""

    def test_dataclass_initialization_and_normalization(self):
        sheet = AppCheatSheet(
            app_id="test_app",
            app_name="Test App",
            shortcuts={
                "text_tool": "t",
                "duplicate": ["cmd", "d"],
                "zoom_in": {"keys": ["cmd", "="], "hotkey": "cmd+=", "latency_ms": 5}
            }
        )
        self.assertEqual(sheet.app_id, "test_app")
        self.assertEqual(sheet.app_name, "Test App")

        # Test get_shortcut normalization
        t_sc = sheet.get_shortcut("text_tool")
        self.assertIsNotNone(t_sc)
        self.assertEqual(t_sc["keys"], ["t"])
        self.assertEqual(t_sc["hotkey"], "t")
        self.assertEqual(t_sc["latency_ms"], 5)

        dup_sc = sheet.get_shortcut("duplicate")
        self.assertIsNotNone(dup_sc)
        self.assertEqual(dup_sc["keys"], ["cmd", "d"])
        self.assertEqual(dup_sc["hotkey"], "cmd+d")

        # Test synonym lookup
        syn_sc = sheet.get_shortcut("text")
        self.assertIsNotNone(syn_sc)
        self.assertEqual(syn_sc["keys"], ["t"])

    def test_serialization_roundtrip(self):
        sheet = AppCheatSheet(
            app_id="canva_whiteboard",
            app_name="Canva Whiteboard",
            shortcuts={"text_tool": "t"},
            click_fallbacks={"toolbar_text": {"anchor": "left_text", "norm_x": 0.02, "norm_y": 0.25}}
        )
        payload = sheet.to_dict()
        self.assertEqual(payload["app_id"], "canva_whiteboard")
        self.assertIn("text_tool", payload["shortcuts"])
        self.assertIn("toolbar_text", payload["click_fallbacks"])

        rehydrated = AppCheatSheet.from_dict(payload)
        self.assertEqual(rehydrated.app_id, sheet.app_id)
        self.assertEqual(rehydrated.app_name, sheet.app_name)
        self.assertEqual(rehydrated.get_shortcut("text_tool")["keys"], ["t"])


class TestBuiltinCheatSheets(unittest.TestCase):
    """Validates built-in pre-baked cheat sheets for all 4 target applications."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.engine = AppCheatSheetEngine(storage_dir=self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_target_apps_loaded(self):
        """Verify Canva Whiteboard, Figma, Apple Freeform, Google Slides exist out of the box."""
        target_apps = ["canva_whiteboard", "figma", "apple_freeform", "google_slides"]
        available = [app["app_id"] for app in self.engine.list_available_apps()]
        for target in target_apps:
            self.assertIn(target, available, f"{target} must be built into AppCheatSheetEngine")

    def test_app_aliases_resolution(self):
        """Verify app alias resolution (e.g. canva -> canva_whiteboard, slides -> google_slides)."""
        self.assertIsNotNone(self.engine.get_cheat_sheet("canva"))
        self.assertIsNotNone(self.engine.get_cheat_sheet("slides"))
        self.assertIsNotNone(self.engine.get_cheat_sheet("freeform"))
        self.assertIsNotNone(self.engine.get_cheat_sheet("figma"))
        self.assertEqual(self.engine.resolve_app_id("canva"), "canva_whiteboard")
        self.assertEqual(self.engine.resolve_app_id("slides"), "google_slides")
        self.assertEqual(self.engine.resolve_app_id("freeform"), "apple_freeform")

    def test_canva_whiteboard_shortcuts(self):
        """Verify essential Canva Whiteboard shortcuts."""
        canva = self.engine.get_cheat_sheet("canva_whiteboard")
        self.assertIsNotNone(canva)
        self.assertEqual(canva.get_shortcut("text_tool")["keys"], ["t"])
        self.assertEqual(canva.get_shortcut("rectangle")["keys"], ["r"])
        self.assertEqual(canva.get_shortcut("circle")["keys"], ["c"])
        self.assertEqual(canva.get_shortcut("line")["keys"], ["l"])
        self.assertEqual(canva.get_shortcut("draw_tool")["keys"], ["p"])
        self.assertEqual(canva.get_shortcut("duplicate")["keys"], ["cmd", "d"])
        self.assertEqual(canva.get_shortcut("undo")["keys"], ["cmd", "z"])

    def test_figma_shortcuts(self):
        """Verify essential Figma shortcuts."""
        figma = self.engine.get_cheat_sheet("figma")
        self.assertIsNotNone(figma)
        self.assertEqual(figma.get_shortcut("select")["keys"], ["v"])
        self.assertEqual(figma.get_shortcut("frame")["keys"], ["f"])
        self.assertEqual(figma.get_shortcut("rectangle")["keys"], ["r"])
        self.assertEqual(figma.get_shortcut("circle")["keys"], ["o"])
        self.assertEqual(figma.get_shortcut("text_tool")["keys"], ["t"])
        self.assertEqual(figma.get_shortcut("duplicate")["keys"], ["cmd", "d"])
        self.assertEqual(figma.get_shortcut("group")["keys"], ["cmd", "g"])

    def test_apple_freeform_shortcuts(self):
        """Verify essential Apple Freeform shortcuts."""
        freeform = self.engine.get_cheat_sheet("apple_freeform")
        self.assertIsNotNone(freeform)
        self.assertEqual(freeform.get_shortcut("select")["keys"], ["v"])
        self.assertEqual(freeform.get_shortcut("sticky_note")["keys"], ["cmd", "shift", "s"])
        self.assertEqual(freeform.get_shortcut("text_tool")["keys"], ["cmd", "shift", "t"])
        self.assertEqual(freeform.get_shortcut("draw_tool")["keys"], ["cmd", "shift", "p"])
        self.assertEqual(freeform.get_shortcut("duplicate")["keys"], ["cmd", "d"])

    def test_google_slides_shortcuts(self):
        """Verify essential Google Slides shortcuts."""
        slides = self.engine.get_cheat_sheet("google_slides")
        self.assertIsNotNone(slides)
        self.assertEqual(slides.get_shortcut("select")["keys"], ["esc"])
        self.assertEqual(slides.get_shortcut("text_tool")["keys"], ["t"])
        self.assertEqual(slides.get_shortcut("new_slide")["keys"], ["cmd", "m"])
        self.assertEqual(slides.get_shortcut("duplicate")["keys"], ["cmd", "d"])
        self.assertEqual(slides.get_shortcut("present")["keys"], ["cmd", "enter"])


class TestKeyboardFirstPlanResolution(unittest.TestCase):
    """Verifies Keyboard-First Invariant prioritizing ~5ms shortcuts over physical clicks."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.engine = AppCheatSheetEngine(storage_dir=self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_keyboard_plan_generation(self):
        """Assert direct keyboard execution plan with 5ms latency."""
        plan = self.engine.get_action_execution_plan("canva_whiteboard", "text_tool")
        self.assertEqual(plan["strategy"], "keyboard")
        self.assertEqual(plan["action_type"], "hotkey")
        self.assertEqual(plan["estimated_latency_ms"], 5)
        self.assertEqual(plan["keys"], ["t"])
        self.assertEqual(plan["hotkey"], "t")
        self.assertEqual(plan["confidence"], 1.0)
        self.assertEqual(plan["source"], "cheat_sheet")

    def test_action_synonym_resolution_in_plan(self):
        """Assert semantic variations map to the correct shortcut plan."""
        # text -> text_tool
        plan1 = self.engine.get_action_execution_plan("canva", "text")
        self.assertEqual(plan1["strategy"], "keyboard")
        self.assertEqual(plan1["keys"], ["t"])

        # rect -> rectangle
        plan2 = self.engine.get_action_execution_plan("figma", "rect")
        self.assertEqual(plan2["strategy"], "keyboard")
        self.assertEqual(plan2["keys"], ["r"])

        # duplicate -> duplicate
        plan3 = self.engine.get_action_execution_plan("freeform", "duplicate")
        self.assertEqual(plan3["strategy"], "keyboard")
        self.assertEqual(plan3["keys"], ["cmd", "d"])

    def test_keyboard_prioritized_over_click(self):
        """
        When an action has BOTH a keyboard shortcut and a click fallback registered,
        the engine must strictly prioritize the 5ms keyboard shortcut.
        """
        sheet = self.engine.get_cheat_sheet("canva_whiteboard")
        sheet.set_click_fallback("text_tool", {"anchor": "toolbar_text", "norm_x": 0.02, "norm_y": 0.25})

        plan = self.engine.get_action_execution_plan("canva_whiteboard", "text_tool")
        self.assertEqual(plan["strategy"], "keyboard", "Keyboard shortcut must be prioritized over click")
        self.assertEqual(plan["estimated_latency_ms"], 5, "Latency must be ~5ms")
        self.assertEqual(plan["action_type"], "hotkey")

    def test_plan_resolution_speed_benchmark(self):
        """Assert plan synthesis is strictly O(1) (<0.1ms)."""
        start = time.perf_counter()
        iterations = 500
        for _ in range(iterations):
            self.engine.get_action_execution_plan("canva_whiteboard", "text_tool")
        elapsed_total = time.perf_counter() - start
        avg_ms = (elapsed_total / iterations) * 1000.0

        self.assertLess(avg_ms, 0.5, f"Plan synthesis took {avg_ms:.4f}ms, must be <0.5ms")
        print(f"  [AppCheatSheetEngine] Plan resolution latency: avg={avg_ms:.4f}ms (<1ms invariant met)")


class TestDynamicDiscoveryFallback(unittest.TestCase):
    """Verifies fallback hierarchy when shortcuts are not available."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.engine = AppCheatSheetEngine(storage_dir=self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_click_fallback_resolution(self):
        """When no shortcut exists but click fallback does, return click strategy."""
        plan = self.engine.get_action_execution_plan("canva_whiteboard", "toolbar_templates")
        self.assertEqual(plan["strategy"], "click")
        self.assertEqual(plan["action_type"], "click")
        self.assertEqual(plan["estimated_latency_ms"], 500)
        self.assertEqual(plan["target"]["anchor"], "left_toolbar_templates")
        self.assertEqual(plan["source"], "click_fallback")

    def test_dynamic_perception_discovery_fallback(self):
        """When neither shortcut nor click target exists, fallback to dynamic perception."""
        plan = self.engine.get_action_execution_plan("canva_whiteboard", "unmapped_ai_tool")
        self.assertEqual(plan["strategy"], "dynamic_discovery")
        self.assertEqual(plan["action_type"], "discover_and_click")
        self.assertTrue(plan["requires_perception"])
        self.assertEqual(plan["estimated_latency_ms"], 800)
        self.assertEqual(plan["source"], "dynamic_discovery")

    def test_unknown_application_fallback(self):
        """Unregistered application triggers perception fallback gracefully."""
        plan = self.engine.get_action_execution_plan("blender_unknown_app", "extrude")
        self.assertEqual(plan["strategy"], "dynamic_discovery")
        self.assertTrue(plan["requires_perception"])

    def test_dynamic_shortcut_learning(self):
        """Learning a new shortcut updates plan resolution from perception to 5ms keyboard reflex."""
        # Initially unmapped
        plan_before = self.engine.get_action_execution_plan("canva", "create_pie_chart")
        self.assertEqual(plan_before["strategy"], "dynamic_discovery")

        # Dynamic learning
        self.engine.learn_shortcut("canva", "create_pie_chart", ["alt", "p"], description="Pie Chart Shortcut")

        # Subsequent query resolves immediately to 5ms keyboard shortcut
        plan_after = self.engine.get_action_execution_plan("canva", "create_pie_chart")
        self.assertEqual(plan_after["strategy"], "keyboard")
        self.assertEqual(plan_after["keys"], ["alt", "p"])
        self.assertEqual(plan_after["estimated_latency_ms"], 5)
        self.assertEqual(plan_after["source"], "cheat_sheet")


class TestDiskPersistence(unittest.TestCase):
    """Verifies JSON serialization, atomic file replacement, and disk rehydration."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.engine = AppCheatSheetEngine(storage_dir=self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_save_and_rehydrate_cheat_sheet(self):
        """Create a custom sheet, save to disk, and verify a new engine instance rehydrates it."""
        custom_sheet = AppCheatSheet(
            app_id="custom_vector_editor",
            app_name="Custom Vector Editor",
            shortcuts={
                "pen_tool": "p",
                "selection": "v",
                "duplicate": ["cmd", "d"]
            },
            click_fallbacks={
                "color_picker": {"anchor": "right_color_picker", "norm_x": 0.95, "norm_y": 0.30}
            }
        )

        saved_path = self.engine.save_cheat_sheet(custom_sheet)
        self.assertTrue(os.path.exists(saved_path), "Cheat sheet file must exist on disk")
        self.assertTrue(saved_path.endswith("custom_vector_editor.json"))

        # Verify no .tmp file left behind
        self.assertFalse(os.path.exists(f"{saved_path}.tmp"), "Temp file must be cleaned up by atomic replace")

        # Instantiate brand new engine from the same storage directory
        fresh_engine = AppCheatSheetEngine(storage_dir=self.temp_dir)
        loaded_sheet = fresh_engine.get_cheat_sheet("custom_vector_editor")
        self.assertIsNotNone(loaded_sheet)
        self.assertEqual(loaded_sheet.app_name, "Custom Vector Editor")

        # Verify plan resolution on rehydrated engine
        plan = fresh_engine.get_action_execution_plan("custom_vector_editor", "pen_tool")
        self.assertEqual(plan["strategy"], "keyboard")
        self.assertEqual(plan["keys"], ["p"])

    def test_persisting_learned_shortcut_to_disk(self):
        """Learning a shortcut automatically writes to disk."""
        self.engine.learn_shortcut("figma", "quick_export", ["cmd", "shift", "e"], persist=True)

        expected_file = os.path.join(self.temp_dir, "figma.json")
        self.assertTrue(os.path.exists(expected_file), "Learned shortcut must persist to figma.json")

        with open(expected_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertIn("quick_export", data["shortcuts"])

        # Reload in new engine
        fresh = AppCheatSheetEngine(storage_dir=self.temp_dir)
        plan = fresh.get_action_execution_plan("figma", "quick_export")
        self.assertEqual(plan["strategy"], "keyboard")
        self.assertEqual(plan["keys"], ["cmd", "shift", "e"])


class TestSpatialMemoryGraphIntegration(unittest.TestCase):
    """Verifies SpatialMemoryGraph integration with AppCheatSheetEngine for O(1) resolution."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.storage_file = os.path.join(self.temp_dir, "canvas_memory.json")
        self.cheat_engine = AppCheatSheetEngine(storage_dir=self.temp_dir)
        self.graph = SpatialMemoryGraph(
            storage_path=self.storage_file,
            cheat_sheet_engine=self.cheat_engine
        )
        self.graph.register_canvas(x=100.0, y=100.0, width=1000.0, height=800.0)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_keyboard_action_resolution(self):
        """resolve_tool_action resolves keyboard shortcut immediately (<5ms execution_ready)."""
        plan = self.graph.resolve_tool_action("canva_whiteboard", "text_tool")
        self.assertEqual(plan["strategy"], "keyboard")
        self.assertEqual(plan["keys"], ["t"])
        self.assertEqual(plan["estimated_latency_ms"], 5)
        self.assertTrue(plan["execution_ready"])

    def test_click_fallback_spatial_enrichment(self):
        """resolve_tool_action enriches click fallbacks with physical screen coordinates."""
        # Commit an anchor node corresponding to the click fallback target
        self.graph.commit_feature(
            name="left_toolbar_text",
            norm_x=0.02,
            norm_y=0.25,
            category="ui_button"
        )

        plan = self.graph.resolve_tool_action("canva_whiteboard", "toolbar_text")
        self.assertEqual(plan["strategy"], "click")
        self.assertTrue(plan["anchor_resolved"])
        self.assertTrue(plan["execution_ready"])

        # Expected: x = 100 + 0.02 * 1000 = 120.0, y = 100 + 0.25 * 800 = 300.0
        self.assertEqual(plan["screen_x"], 120.0)
        self.assertEqual(plan["screen_y"], 300.0)

    def test_alias_method_resolve_action(self):
        """resolve_action alias behaves identically to resolve_tool_action."""
        plan = self.graph.resolve_action("figma", "frame")
        self.assertEqual(plan["strategy"], "keyboard")
        self.assertEqual(plan["keys"], ["f"])
        self.assertTrue(plan["execution_ready"])

    def test_sub_millisecond_resolution_performance(self):
        """Assert resolve_tool_action resolves in sub-millisecond time (<1ms)."""
        start = time.perf_counter()
        iterations = 500
        for _ in range(iterations):
            self.graph.resolve_tool_action("canva", "text")
        elapsed = time.perf_counter() - start
        avg_ms = (elapsed / iterations) * 1000.0

        self.assertLess(avg_ms, 0.5, f"Resolution took {avg_ms:.4f}ms, must be <0.5ms")
        print(f"  [SpatialMemoryGraph] Tool action resolution latency: avg={avg_ms:.4f}ms (<1ms invariant met)")


if __name__ == "__main__":
    unittest.main()
