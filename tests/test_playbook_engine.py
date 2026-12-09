#!/usr/bin/env python3
"""
🧪 Test Suite: PlaybookEngine & Procedural Macro Synthesis (AGY-PLAYBOOK-PHASE-1)
Antigravity-OS Universal Memory & Actuation Subsystem

Verifies:
  1. PlaybookAction & PlaybookSpec dataclass contracts, dictionaries, and validation.
  2. YAML Frontmatter + Structured Markdown Table serialization & roundtrip deserialization.
  3. Canonical Built-in Playbooks: Google Slides (presentation creation) & Canva Whiteboard (canvas setup).
  4. PlaybookEngine CRUD operations: disk persistence, atomic updates, alias resolution, deletion, cache invalidation.
  5. Fast Execution Compiler: compilation into motor macro action dictionaries ready for FastActuator/DecoupledCoordinator.
  6. SpatialMemoryGraph Integration: instant O(1) playbook lookup and macro compilation.
  7. Performance Invariant: sub-millisecond (<1.0ms) playbook retrieval and macro compilation.

Exit Code: 0 on 100% assertions green.
"""

import os
import sys
import time
import shutil
import tempfile
import unittest
from typing import Dict, Any, List

# Ensure project root and src/ are in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from memory.playbook_engine import (
    PlaybookAction,
    PlaybookSpec,
    PlaybookEngine,
    serialize_playbook_markdown,
    deserialize_playbook_markdown,
    parse_yaml_frontmatter,
    serialize_yaml_frontmatter,
    build_canonical_google_slides_playbook,
    build_canonical_canva_whiteboard_playbook,
    APP_ALIASES,
)
from memory.spatial_graph import SpatialMemoryGraph


class TestPlaybookDataClasses(unittest.TestCase):
    """Verifies PlaybookAction and PlaybookSpec dataclass initialization and dictionary contracts."""

    def test_playbook_action_initialization_and_to_dict(self):
        action = PlaybookAction(
            step_id=1,
            action_type="key_press",
            key_shortcut="cmd+m",
            selector=None,
            coordinates=None,
            wait_ms=100,
            assertion_type="count_min",
            assertion_target="2",
            description="Insert new slide"
        )
        self.assertEqual(action.step_id, 1)
        self.assertEqual(action.action_type, "key_press")
        self.assertEqual(action.key_shortcut, "cmd+m")
        self.assertIsNone(action.selector)
        self.assertIsNone(action.coordinates)
        self.assertEqual(action.wait_ms, 100)
        self.assertEqual(action.assertion_type, "count_min")
        self.assertEqual(action.assertion_target, "2")
        self.assertEqual(action.description, "Insert new slide")

        d = action.to_dict()
        self.assertEqual(d["step_id"], 1)
        self.assertEqual(d["action_type"], "key_press")
        self.assertEqual(d["key_shortcut"], "cmd+m")
        self.assertEqual(d["wait_ms"], 100)

        rehydrated = PlaybookAction.from_dict(d)
        self.assertEqual(rehydrated.step_id, action.step_id)
        self.assertEqual(rehydrated.action_type, action.action_type)
        self.assertEqual(rehydrated.key_shortcut, action.key_shortcut)
        self.assertEqual(rehydrated.wait_ms, action.wait_ms)
        self.assertEqual(rehydrated.assertion_type, action.assertion_type)

    def test_playbook_action_coordinates_parsing(self):
        # Tuple coordinates
        a1 = PlaybookAction(step_id=1, action_type="click", coordinates=(100, 200))
        d1 = a1.to_dict()
        self.assertEqual(d1["coordinates"], [100, 200])

        rehydrated = PlaybookAction.from_dict(d1)
        self.assertEqual(rehydrated.coordinates, (100, 200))

    def test_playbook_spec_initialization_and_to_dict(self):
        actions = [
            PlaybookAction(step_id=1, action_type="click", coordinates=(50, 50), description="Click icon"),
            PlaybookAction(step_id=2, action_type="type_text", key_shortcut="Hello", description="Type greeting"),
        ]
        spec = PlaybookSpec(
            app_id="test_app",
            task_id="test_task",
            version="1.0.0",
            title="Test Playbook",
            description="Playbook for testing dataclass contracts",
            avg_duration_sec=0.5,
            tags=["test", "automation"],
            actions=actions,
            metadata={"environment": "staging", "headless": False}
        )
        self.assertEqual(spec.app_id, "test_app")
        self.assertEqual(spec.task_id, "test_task")
        self.assertEqual(len(spec.actions), 2)
        self.assertEqual(spec.avg_duration_sec, 0.5)
        self.assertIn("automation", spec.tags)
        self.assertEqual(spec.metadata["environment"], "staging")

        d = spec.to_dict()
        self.assertEqual(d["schema"], "playbook.v1")
        self.assertEqual(d["app_id"], "test_app")
        self.assertEqual(len(d["actions"]), 2)

        rehydrated = PlaybookSpec.from_dict(d)
        self.assertEqual(rehydrated.app_id, spec.app_id)
        self.assertEqual(rehydrated.task_id, spec.task_id)
        self.assertEqual(len(rehydrated.actions), 2)
        self.assertEqual(rehydrated.actions[0].action_type, "click")
        self.assertEqual(rehydrated.actions[0].coordinates, (50, 50))


class TestMarkdownSerializationAndParsing(unittest.TestCase):
    """Verifies YAML Frontmatter + Structured Markdown Table serialization and roundtrip parsing."""

    def test_yaml_frontmatter_serialization_and_parsing(self):
        spec = PlaybookSpec(
            app_id="google_slides",
            task_id="new_deck",
            version="1.0.0",
            title="Create Google Slides Presentation",
            description="Create presentation and insert slides",
            avg_duration_sec=1.5,
            tags=["slides", "presentation"],
            metadata={"platform": "web", "retries": 3}
        )
        frontmatter_str = serialize_yaml_frontmatter(spec)
        self.assertTrue(frontmatter_str.startswith("---"))
        self.assertTrue(frontmatter_str.endswith("---"))
        self.assertIn("app_id: google_slides", frontmatter_str)
        self.assertIn("task_id: new_deck", frontmatter_str)
        self.assertIn("slides", frontmatter_str)
        self.assertIn("platform: web", frontmatter_str)

        # Parse back
        parsed = parse_yaml_frontmatter(frontmatter_str.replace("---", ""))
        self.assertEqual(parsed["app_id"], "google_slides")
        self.assertEqual(parsed["task_id"], "new_deck")
        self.assertEqual(parsed["version"], "1.0.0")
        self.assertEqual(parsed["avg_duration_sec"], 1.5)
        self.assertIn("slides", parsed["tags"])
        self.assertEqual(parsed["metadata"]["platform"], "web")

    def test_full_markdown_serialization_and_deserialization_roundtrip(self):
        actions = [
            PlaybookAction(
                step_id=1,
                action_type="click",
                selector="#nav-button",
                coordinates=(120, 42),
                wait_ms=100,
                assertion_type="exists",
                assertion_target="#nav-button",
                description="Click navigation button"
            ),
            PlaybookAction(
                step_id=2,
                action_type="key_press",
                key_shortcut="cmd+m",
                wait_ms=75,
                assertion_type="count_min",
                assertion_target="2",
                description="Insert slide via shortcut"
            ),
            PlaybookAction(
                step_id=3,
                action_type="type_text",
                key_shortcut="Antigravity Architecture",
                wait_ms=120,
                description="Type presentation title"
            ),
            PlaybookAction(
                step_id=4,
                action_type="assert",
                assertion_type="tool_active",
                assertion_target="pen_tool",
                wait_ms=50,
                description="Verify tool is armed"
            ),
        ]
        spec = PlaybookSpec(
            app_id="google_slides",
            task_id="deck_setup",
            version="1.2.0",
            title="Automated Deck Setup",
            description="Initializes presentation and sets title",
            avg_duration_sec=2.1,
            tags=["slides", "setup", "deck"],
            actions=actions,
            metadata={"platform": "web", "version_code": 42}
        )

        md = spec.to_markdown()
        self.assertTrue(md.startswith("---"))
        self.assertIn("| Step | Action Type |", md)
        self.assertIn("| 1 | click |", md)
        self.assertIn("| 2 | key_press |", md)

        rehydrated = PlaybookSpec.from_markdown(md)
        self.assertEqual(rehydrated.app_id, spec.app_id)
        self.assertEqual(rehydrated.task_id, spec.task_id)
        self.assertEqual(rehydrated.version, spec.version)
        self.assertEqual(rehydrated.title, spec.title)
        self.assertEqual(rehydrated.description, spec.description)
        self.assertAlmostEqual(rehydrated.avg_duration_sec, spec.avg_duration_sec, places=2)
        self.assertEqual(rehydrated.tags, spec.tags)
        self.assertEqual(rehydrated.metadata["platform"], "web")

        self.assertEqual(len(rehydrated.actions), 4)
        a1 = rehydrated.actions[0]
        self.assertEqual(a1.step_id, 1)
        self.assertEqual(a1.action_type, "click")
        self.assertEqual(a1.selector, "#nav-button")
        self.assertEqual(a1.coordinates, (120, 42))
        self.assertEqual(a1.wait_ms, 100)
        self.assertEqual(a1.assertion_type, "exists")
        self.assertEqual(a1.assertion_target, "#nav-button")
        self.assertEqual(a1.description, "Click navigation button")

        a2 = rehydrated.actions[1]
        self.assertEqual(a2.key_shortcut, "cmd+m")
        self.assertEqual(a2.wait_ms, 75)

    def test_markdown_parsing_robustness_with_missing_fields(self):
        md_text = """---
schema: playbook.v1
app_id: custom_app
task_id: minimal_task
version: 1.0.0
title: Minimal Task
description: Minimal action table test
---

# Minimal Task

| Step | Action Type | Key / Shortcut | Selector | Coordinates | Wait (ms) | Assertion Type | Assertion Target | Description |
|---|---|---|---|---|---|---|---|---|
| 1 | wait | - | - | - | 100 | - | - | Simple wait |
| 2 | key_press | escape | - | - | 50 | - | - | Escape key |
"""
        spec = PlaybookSpec.from_markdown(md_text)
        self.assertEqual(spec.app_id, "custom_app")
        self.assertEqual(spec.task_id, "minimal_task")
        self.assertEqual(len(spec.actions), 2)
        self.assertEqual(spec.actions[0].action_type, "wait")
        self.assertIsNone(spec.actions[0].key_shortcut)
        self.assertIsNone(spec.actions[0].coordinates)
        self.assertEqual(spec.actions[0].wait_ms, 100)
        self.assertEqual(spec.actions[1].key_shortcut, "escape")


class TestCanonicalBuiltinPlaybooks(unittest.TestCase):
    """Verifies built-in Canonical Playbooks for Google Slides and Canva Whiteboard."""

    def test_google_slides_canonical_playbook(self):
        spec = build_canonical_google_slides_playbook()
        self.assertEqual(spec.app_id, "google_slides")
        self.assertEqual(spec.task_id, "new_deck")
        self.assertEqual(spec.version, "1.0.0")
        self.assertEqual(len(spec.actions), 10)

        # Verify Cmd+M slide additions
        cmd_m_actions = [a for a in spec.actions if a.key_shortcut == "cmd+m"]
        self.assertEqual(len(cmd_m_actions), 5, "Must insert 5 slides via Cmd+M")

        # Verify title widgets and enter
        title_type = [a for a in spec.actions if a.action_type == "type_text"]
        self.assertTrue(len(title_type) >= 1)
        self.assertIn("Presentation", title_type[0].key_shortcut)

        # Verify final escape
        self.assertEqual(spec.actions[-1].key_shortcut, "escape")

    def test_canva_whiteboard_canonical_playbook(self):
        spec = build_canonical_canva_whiteboard_playbook()
        self.assertEqual(spec.app_id, "canva_whiteboard")
        self.assertEqual(spec.task_id, "whiteboard_canvas")
        self.assertEqual(spec.version, "1.0.0")
        self.assertEqual(len(spec.actions), 5)

        # Step 1: focus whiteboard canvas
        self.assertEqual(spec.actions[0].action_type, "click")
        self.assertIn("whiteboard-canvas", spec.actions[0].selector)

        # Step 2: zoom fit
        self.assertEqual(spec.actions[1].key_shortcut, "alt+0")

        # Step 3: draw tool hotkey P
        self.assertEqual(spec.actions[2].key_shortcut, "p")

        # Step 4: wait
        self.assertEqual(spec.actions[3].action_type, "wait")

        # Step 5: assert armed
        self.assertEqual(spec.actions[4].action_type, "assert")
        self.assertEqual(spec.actions[4].assertion_type, "tool_active")
        self.assertEqual(spec.actions[4].assertion_target, "draw_tool")


class TestPlaybookEngineCRUD(unittest.TestCase):
    """Verifies PlaybookEngine disk persistence, alias resolution, deletion, and cache invalidation."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.engine = PlaybookEngine(storage_dir=self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_preloaded_canonical_templates_in_empty_storage(self):
        # Empty storage directory should immediately serve canonical playbooks
        slides = self.engine.get_playbook("google_slides", "new_deck")
        self.assertIsNotNone(slides)
        self.assertEqual(slides.app_id, "google_slides")
        self.assertEqual(len(slides.actions), 10)

        canva = self.engine.get_playbook("canva_whiteboard", "whiteboard_canvas")
        self.assertIsNotNone(canva)
        self.assertEqual(canva.app_id, "canva_whiteboard")
        self.assertEqual(len(canva.actions), 5)

    def test_app_alias_resolution(self):
        # "canva" alias -> "canva_whiteboard"
        canva = self.engine.get_playbook("canva", "whiteboard_canvas")
        self.assertIsNotNone(canva)
        self.assertEqual(canva.app_id, "canva_whiteboard")

        # "slides" alias -> "google_slides"
        slides = self.engine.get_playbook("slides", "new_deck")
        self.assertIsNotNone(slides)
        self.assertEqual(slides.app_id, "google_slides")

    def test_save_and_retrieve_custom_playbook(self):
        custom_spec = PlaybookSpec(
            app_id="figma",
            task_id="create_component",
            version="1.0.0",
            title="Create Figma Component",
            description="Frame element and convert to component via Option+Cmd+K",
            avg_duration_sec=0.7,
            tags=["figma", "component"],
            actions=[
                PlaybookAction(step_id=1, action_type="key_press", key_shortcut="f", wait_ms=50, description="Select Frame tool"),
                PlaybookAction(step_id=2, action_type="drag", coordinates=(100, 100), wait_ms=100, description="Draw frame"),
                PlaybookAction(step_id=3, action_type="key_press", key_shortcut="cmd+option+k", wait_ms=50, description="Create Component"),
            ]
        )

        filepath = self.engine.save_playbook(custom_spec)
        self.assertTrue(os.path.isfile(filepath), f"File not found on disk: {filepath}")

        # Retrieve and verify
        retrieved = self.engine.get_playbook("figma", "create_component")
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.app_id, "figma")
        self.assertEqual(retrieved.task_id, "create_component")
        self.assertEqual(len(retrieved.actions), 3)
        self.assertEqual(retrieved.actions[2].key_shortcut, "cmd+option+k")

    def test_list_playbooks_all_and_filtered(self):
        all_playbooks = self.engine.list_playbooks()
        self.assertGreaterEqual(len(all_playbooks), 2)

        # Filter by app
        slides_only = self.engine.list_playbooks(app_id="google_slides")
        self.assertTrue(len(slides_only) >= 1)
        for p in slides_only:
            self.assertEqual(p.app_id, "google_slides")

        # Filter by alias
        canva_only = self.engine.list_playbooks(app_id="canva")
        self.assertTrue(len(canva_only) >= 1)
        for p in canva_only:
            self.assertEqual(p.app_id, "canva_whiteboard")

    def test_delete_playbook(self):
        custom_spec = PlaybookSpec(
            app_id="apple_freeform",
            task_id="quick_note",
            actions=[PlaybookAction(step_id=1, action_type="key_press", key_shortcut="cmd+shift+s")]
        )
        filepath = self.engine.save_playbook(custom_spec)
        self.assertTrue(os.path.isfile(filepath))

        deleted = self.engine.delete_playbook("apple_freeform", "quick_note")
        self.assertTrue(deleted)
        self.assertFalse(os.path.isfile(filepath))
        self.assertIsNone(self.engine.get_playbook("apple_freeform", "quick_note"))

        # Deleting non-existent should return False
        self.assertFalse(self.engine.delete_playbook("non_existent", "task"))

    def test_cache_invalidation(self):
        spec = PlaybookSpec(
            app_id="test_app",
            task_id="cache_test",
            title="Initial Title",
            actions=[PlaybookAction(step_id=1, action_type="wait", wait_ms=50)]
        )
        filepath = self.engine.save_playbook(spec)

        # Read once to cache
        cached = self.engine.get_playbook("test_app", "cache_test")
        self.assertEqual(cached.title, "Initial Title")

        # Directly modify file on disk
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        modified_content = content.replace("Initial Title", "Modified Title")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(modified_content)

        # Invalidate cache and reload
        self.engine.invalidate_cache()
        reloaded = self.engine.get_playbook("test_app", "cache_test")
        self.assertIsNotNone(reloaded)
        self.assertEqual(reloaded.title, "Modified Title")


class TestMacroCompiler(unittest.TestCase):
    """Verifies compilation of PlaybookSpec into sequential motor action dictionaries."""

    def setUp(self):
        self.engine = PlaybookEngine()

    def test_compile_google_slides_to_macro(self):
        slides = self.engine.get_playbook("google_slides", "new_deck")
        self.assertIsNotNone(slides)

        macro = self.engine.compile_to_macro(slides)
        self.assertEqual(len(macro), len(slides.actions))

        # Check step 1 (cmd+option+shift+n) -> hotkey
        item0 = macro[0]
        self.assertEqual(item0["type"], "hotkey")
        self.assertEqual(item0["action"], "hotkey")
        self.assertIn("cmd", item0["keys"])
        self.assertEqual(item0["wait_ms"], 500)

        # Check step 2 (click widget) -> left_click
        item1 = macro[1]
        self.assertEqual(item1["type"], "left_click")
        self.assertEqual(item1["x"], 120)
        self.assertEqual(item1["y"], 42)
        self.assertEqual(item1["selector"], "#docs-title-widget")

        # Check step 3 (type presentation title) -> type_text
        item2 = macro[2]
        self.assertEqual(item2["type"], "type_text")
        self.assertEqual(item2["text"], "Pitch Deck Presentation")

        # Check step 4 (enter key) -> key_press
        item3 = macro[3]
        self.assertEqual(item3["type"], "key_press")
        self.assertEqual(item3["key"], "enter")

        # Check step 5 (cmd+m) -> hotkey
        item4 = macro[4]
        self.assertEqual(item4["type"], "hotkey")
        self.assertEqual(item4["keys"], ["cmd", "m"])

    def test_compile_canva_whiteboard_to_macro(self):
        canva = self.engine.get_playbook("canva", "whiteboard_canvas")
        self.assertIsNotNone(canva)

        macro = self.engine.compile_to_macro(canva)
        self.assertEqual(len(macro), 5)

        # Step 1: click
        self.assertEqual(macro[0]["type"], "left_click")
        self.assertEqual(macro[0]["x"], 400)
        self.assertEqual(macro[0]["y"], 300)

        # Step 2: hotkey alt+0
        self.assertEqual(macro[1]["type"], "hotkey")
        self.assertEqual(macro[1]["keys"], ["alt", "0"])

        # Step 3: single key p
        self.assertEqual(macro[2]["type"], "key_press")
        self.assertEqual(macro[2]["key"], "p")

        # Step 4: wait -> sleep
        self.assertEqual(macro[3]["type"], "sleep")
        self.assertEqual(macro[3]["ms"], 100)

        # Step 5: assert
        self.assertEqual(macro[4]["type"], "assert")
        self.assertEqual(macro[4]["assertion_type"], "tool_active")
        self.assertEqual(macro[4]["assertion_target"], "draw_tool")

    def test_compile_with_inter_step_delays(self):
        spec = PlaybookSpec(
            app_id="app",
            task_id="task",
            actions=[
                PlaybookAction(step_id=1, action_type="key_press", key_shortcut="enter", wait_ms=100),
                PlaybookAction(step_id=2, action_type="click", coordinates=(10, 20), wait_ms=200),
            ]
        )
        macro_inter = self.engine.compile_to_macro(spec, include_inter_step_delays=True)
        # Should have: action 1, sleep 100ms, action 2, sleep 200ms = 4 items
        self.assertEqual(len(macro_inter), 4)
        self.assertEqual(macro_inter[1]["type"], "sleep")
        self.assertEqual(macro_inter[1]["ms"], 100)
        self.assertEqual(macro_inter[3]["type"], "sleep")
        self.assertEqual(macro_inter[3]["ms"], 200)


class TestSpatialMemoryGraphIntegration(unittest.TestCase):
    """Verifies PlaybookEngine integration with SpatialMemoryGraph for instant O(1) resolution."""

    def test_spatial_memory_graph_playbook_methods(self):
        graph = SpatialMemoryGraph()
        self.assertIsNotNone(graph.playbook_engine)

        # 1. get_playbook O(1)
        pb = graph.get_playbook("google_slides", "new_deck")
        self.assertIsNotNone(pb)
        self.assertEqual(pb.app_id, "google_slides")

        # 2. resolve_playbook_macro O(1)
        macro = graph.resolve_playbook_macro("google_slides", "new_deck")
        self.assertIsNotNone(macro)
        self.assertEqual(len(macro), 10)

        # 3. list_playbooks
        pbs = graph.list_playbooks()
        self.assertGreaterEqual(len(pbs), 2)

        # 4. to_dict metadata
        state = graph.to_dict()
        self.assertTrue(state["metadata"]["playbook_engine_active"])

    def test_sub_millisecond_lookup_benchmark(self):
        graph = SpatialMemoryGraph()

        # Warm up
        graph.get_playbook("google_slides", "new_deck")
        graph.resolve_playbook_macro("google_slides", "new_deck")

        iterations = 500
        t0 = time.perf_counter()
        for _ in range(iterations):
            _ = graph.get_playbook("google_slides", "new_deck")
            _ = graph.resolve_playbook_macro("google_slides", "new_deck")
        elapsed_sec = time.perf_counter() - t0

        avg_latency_ms = (elapsed_sec / (iterations * 2)) * 1000.0
        print(f"\n  [PlaybookEngine] O(1) Resolution latency: avg={avg_latency_ms:.4f}ms (<1.0ms invariant met)")
        self.assertLess(avg_latency_ms, 1.0, f"Lookup latency {avg_latency_ms}ms exceeds 1.0ms invariant")


if __name__ == "__main__":
    unittest.main()
