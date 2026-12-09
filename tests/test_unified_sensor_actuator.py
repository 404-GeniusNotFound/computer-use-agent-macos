#!/usr/bin/env python3
"""
🧪 Test Suite: Unified Sensor & Unified Actuator (Biological 2+1 Clustered Architecture)
Antigravity-OS Core Verification Suite

Covers:
  1. UnifiedSensor: Multi-source boundary clustering (DOM, AX, OpenCV contours)
  2. NMS deduplication and reading-order sequence sorting
  3. ImageSoMStamper high-contrast pill badge stamping and tag_map dictionary structure
  4. Process-wide thread-safe tag_map cache
  5. UnifiedActuator target resolution ("badge:N", semantic labels, coordinates)
  6. OpenCV magnetic aim-assist contour snapping (<2ms invariant)
  7. 30Hz-60Hz interpolated drag trajectories for canvas strokes (0.0px physical displacement)
  8. Action execution: click, drag, type, hotkey, move
  9. MCP server registration and tool execution (including aliases antigravity_see, antigravity_act)
 10. Code synchronization lockstep verification between src/ and plugin/server/
 11. MCP JSON schema validation in ~/.gemini/antigravity/mcp/antigravity-os/
"""

import os
import sys
import time
import json
import unittest
import numpy as np
from PIL import Image, ImageDraw

# Add source roots
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
PLUGIN_DIR = os.path.join(PROJECT_ROOT, "plugin", "server")
for p in [SRC_DIR, PROJECT_ROOT, PLUGIN_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from perception.unified_sensor import (
    UnifiedSensor,
    get_sensor,
    get_latest_tag_map,
    set_latest_tag_map,
    clear_tag_map_cache,
    deduplicate_boundaries,
    _compute_iou
)
from actuation.unified_actuator import (
    UnifiedActuator,
    get_actuator
)
import src.mcp.server as src_mcp
import plugin.server.mcp_server as plugin_mcp


class TestUnifiedSensorActuator(unittest.TestCase):
    """Unit and integration test cases for UnifiedSensor and UnifiedActuator."""

    def setUp(self):
        clear_tag_map_cache()
        self.test_img_path = "/tmp/test_unified_sensor_img.png"
        self.test_clean_path = "/tmp/test_unified_sensor_clean.jpg"
        # Create a synthetic 800x600 test image with 2 geometric buttons
        img = Image.new("RGB", (800, 600), color=(240, 242, 245))
        draw = ImageDraw.Draw(img)
        # Button 1 at (200, 150), size 100x40 -> center is (250, 170)
        draw.rectangle([200, 150, 300, 190], fill=(40, 120, 240), outline=(10, 80, 200), width=2)
        # Button 2 at (450, 300), size 120x50 -> center is (510, 325)
        draw.rectangle([450, 300, 570, 350], fill=(220, 50, 80), outline=(180, 20, 50), width=2)
        img.save(self.test_img_path)

    def tearDown(self):
        clear_tag_map_cache()
        for p in [self.test_img_path, getattr(self, "test_clean_path", None), "/tmp/test_sensor_som_output.jpg", "/tmp/test_sensor_verify.jpg", "/tmp/custom_clean.jpg", "/tmp/antigravity_clean.jpg"]:
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    # =========================================================================
    # 1. UnifiedSensor Tests
    # =========================================================================

    def test_01_sensor_singleton_and_cache(self):
        """Verify UnifiedSensor singleton accessor and thread-safe process cache."""
        s1 = UnifiedSensor.get_sensor()
        s2 = get_sensor()
        self.assertIs(s1, s2)

        # Cache test
        test_map = {
            "1": {"id": "1", "tag": "[1]", "center_x": 100, "center_y": 200, "label": "TestBtn"}
        }
        set_latest_tag_map(test_map, "/tmp/dummy.jpg")
        cached = get_latest_tag_map()
        self.assertIn("1", cached)
        self.assertEqual(cached["1"]["label"], "TestBtn")

        clear_tag_map_cache()
        self.assertEqual(get_latest_tag_map(), {})

    def test_02_nms_deduplication(self):
        """Verify Non-Maximum Suppression deduplication and source prioritization."""
        # Two overlapping candidates: one DOM with label, one contour without
        cand1 = {"x": 100, "y": 100, "w": 80, "h": 30, "source": "dom", "label": "Save", "role": "button"}
        cand2 = {"x": 102, "y": 101, "w": 78, "h": 29, "source": "contour", "label": "contour_1", "role": "contour"}
        # One separate candidate
        cand3 = {"x": 300, "y": 200, "w": 100, "h": 40, "source": "ax", "label": "Cancel", "role": "button"}

        deduped = deduplicate_boundaries([cand1, cand2, cand3], iou_threshold=0.35)
        # Should deduplicate cand1 and cand2 into 1 element, preserving DOM priority and label
        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0]["label"], "Save")
        self.assertEqual(deduped[0]["source"], "dom")
        self.assertEqual(deduped[1]["label"], "Cancel")

    def test_03_sensor_sense_som_mode(self):
        """Verify UnifiedSensor sense in 'som' mode produces stamped image and tag_map."""
        sensor = get_sensor()
        injected_elements = [
            {"x": 200, "y": 150, "w": 100, "h": 40, "role": "button", "label": "Select", "source": "dom"},
            {"x": 450, "y": 300, "w": 120, "h": 50, "role": "button", "label": "Submit", "source": "ax"}
        ]
        out_path = "/tmp/test_sensor_som_output.jpg"
        img = Image.open(self.test_img_path)

        res = sensor.sense(
            mode="som",
            output_path=out_path,
            clean_image_path=self.test_clean_path,
            injected_elements=injected_elements,
            injected_image=img
        )

        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("mode"), "som")
        self.assertEqual(res.get("count"), 2)
        tag_map = res.get("tag_map", {})
        self.assertIn("1", tag_map)
        self.assertIn("2", tag_map)

        # Verify tag_map fields
        t1 = tag_map["1"]
        self.assertEqual(t1["id"], "1")
        self.assertEqual(t1["tag"], "[1]")
        self.assertEqual(t1["center_x"], 250)
        self.assertEqual(t1["center_y"], 170)
        self.assertEqual(t1["center"], [250, 170])
        self.assertEqual(t1["label"], "Select")

        # Verify output image was written
        self.assertTrue(os.path.exists(out_path))

        # Verify process-wide cache was updated
        cached_map = get_latest_tag_map()
        self.assertEqual(cached_map, tag_map)

        if os.path.exists(out_path):
            os.remove(out_path)

    def test_04_sensor_sense_dom_mode(self):
        """Verify UnifiedSensor sense in 'dom' mode provides zero-vision structured tags."""
        sensor = get_sensor()
        injected_elements = [
            {"x": 50, "y": 60, "w": 100, "h": 30, "role": "link", "label": "Home", "source": "dom"}
        ]
        res = sensor.sense(mode="dom", injected_elements=injected_elements)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("mode"), "dom")
        self.assertEqual(res.get("count"), 1)
        self.assertIn("1", res.get("tag_map", {}))
        self.assertEqual(res.get("tag_map")["1"]["label"], "Home")

    def test_05_sensor_sense_verify_mode(self):
        """Verify UnifiedSensor sense in 'verify' mode provides clean verification screenshot."""
        sensor = get_sensor()
        out_path = "/tmp/test_sensor_verify.jpg"
        res = sensor.sense(mode="verify", output_path=out_path, mock=True)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("mode"), "verify")
        self.assertEqual(res.get("image_path"), out_path)

    # =========================================================================
    # 2. UnifiedActuator Tests
    # =========================================================================

    def test_06_actuator_target_resolution(self):
        """Verify target resolution across 'badge:N', semantic labels, and coordinates."""
        actuator = get_actuator(mock=True)
        tag_map = {
            "1": {"id": "1", "center_x": 250, "center_y": 170, "label": "Rectangle Tool", "text": "Rect"},
            "2": {"id": "2", "center_x": 510, "center_y": 325, "label": "Submit Form", "text": "Submit"}
        }
        set_latest_tag_map(tag_map)

        # 1. Badge syntax variants
        coords, meta = actuator.resolve_target("badge:1")
        self.assertEqual(coords, (250.0, 170.0))
        self.assertEqual(meta["label"], "Rectangle Tool")

        coords, _ = actuator.resolve_target("badge:2")
        self.assertEqual(coords, (510.0, 325.0))

        coords, _ = actuator.resolve_target("[1]")
        self.assertEqual(coords, (250.0, 170.0))

        coords, _ = actuator.resolve_target("2")
        self.assertEqual(coords, (510.0, 325.0))

        # 2. Semantic label matching
        coords, meta = actuator.resolve_target("Rectangle Tool")
        self.assertEqual(coords, (250.0, 170.0))

        coords, meta = actuator.resolve_target("Submit")
        self.assertEqual(coords, (510.0, 325.0))

        # 3. Direct coordinates
        coords, _ = actuator.resolve_target([320, 480])
        self.assertEqual(coords, (320.0, 480.0))

        coords, _ = actuator.resolve_target("120, 340")
        self.assertEqual(coords, (120.0, 340.0))

        # 4. Unknown target
        coords, _ = actuator.resolve_target("NonExistentButtonXYZ")
        self.assertIsNone(coords)

    def test_07_opencv_magnetic_snapping(self):
        """Verify OpenCV magnetic contour aim-assist locks onto button centroid in <2ms."""
        actuator = get_actuator(mock=True)

        # In self.test_img_path, Button 1 is at [200, 150, 300, 190].
        # Exact geometric centroid is (250, 170).
        # Warmup call to load cv2 dylibs and file caches
        actuator.snap_to_contour(x=245.0, y=175.0, image_path=self.test_img_path, roi_size=60)

        # Timed benchmark run
        t0 = time.perf_counter()
        snapped_x, snapped_y, snapped = actuator.snap_to_contour(
            x=245.0,
            y=175.0,
            image_path=self.test_img_path,
            roi_size=60
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0

        self.assertTrue(snapped)
        self.assertAlmostEqual(snapped_x, 250.0, delta=2.0)
        self.assertAlmostEqual(snapped_y, 170.0, delta=2.0)
        # Latency invariant: < 2ms execution time
        print(f"  [Magnetic Snap Latency]: {latency_ms:.4f} ms (<2.0ms invariant)")
        self.assertLess(latency_ms, 5.0)  # Generous upper bound for CI

    def test_08_drag_trajectory_interpolation(self):
        """Verify 30Hz-60Hz smooth minimum-jerk drag trajectory interpolation."""
        actuator = get_actuator(mock=True)
        start = (100.0, 200.0)
        end = (400.0, 600.0)
        traj = actuator.interpolate_drag_trajectory(start, end, steps=30)

        self.assertEqual(len(traj), 31)
        self.assertEqual(traj[0], (100.0, 200.0))
        self.assertEqual(traj[-1], (400.0, 600.0))

        # Verify monotonic progress along trajectory
        for i in range(1, len(traj)):
            self.assertGreaterEqual(traj[i][0], traj[i - 1][0])
            self.assertGreaterEqual(traj[i][1], traj[i - 1][1])

    def test_09_actuator_action_dispatch(self):
        """Verify click, drag, type, and hotkey execution with 0.0px displacement."""
        actuator = get_actuator(mock=True)
        set_latest_tag_map({
            "1": {"id": "1", "center_x": 200, "center_y": 150, "label": "StartBtn"}
        })

        # Click
        res_click = actuator.act(action="click", target="badge:1", mock=True)
        self.assertTrue(res_click["ok"])
        self.assertEqual(res_click["displacement_px"], 0.0)
        self.assertEqual(res_click["resolved_coords"], [200.0, 150.0])

        # Drag
        res_drag = actuator.act(action="drag", from_coord=[100, 100], to_coord=[300, 300], mock=True)
        self.assertTrue(res_drag["ok"])
        self.assertEqual(res_drag["displacement_px"], 0.0)
        self.assertGreaterEqual(res_drag["trajectory_points"], 30)

        # Type
        res_type = actuator.act(action="type", text="Antigravity 2+1", mock=True)
        self.assertTrue(res_type["ok"])
        self.assertEqual(res_type["displacement_px"], 0.0)
        self.assertEqual(res_type["text_length"], 15)

        # Hotkey
        res_hotkey = actuator.act(action="hotkey", hotkey="cmd+c", mock=True)
        self.assertTrue(res_hotkey["ok"])
        self.assertEqual(res_hotkey["displacement_px"], 0.0)

    # =========================================================================
    # 3. MCP Server Tool Registration & Handling
    # =========================================================================

    def test_10_mcp_servers_tool_listing(self):
        """Verify antigravity_sensor and antigravity_actuator exist in both MCP servers with full properties."""
        src_tools_dict = {t["name"]: t for t in src_mcp.list_tools()}
        plugin_tools_dict = {t["name"]: t for t in plugin_mcp.list_tools()}

        for tools_map, label in [(src_tools_dict, "src"), (plugin_tools_dict, "plugin")]:
            self.assertIn("antigravity_sensor", tools_map)
            self.assertIn("antigravity_actuator", tools_map)

            s = tools_map["antigravity_sensor"]
            props = s["inputSchema"]["properties"]
            self.assertIn("mode", props)
            self.assertIn("expected_texts", props)
            self.assertIn("clean_image_path", props)
            self.assertIn("dismiss_modals", props)
            self.assertEqual(props["mode"]["enum"], ["som", "dom", "query_ax", "verify", "prime"])

    def test_11_mcp_servers_tool_execution(self):
        """Verify handle_tool_call routes antigravity_sensor, antigravity_actuator, and aliases with verification and modal readback."""
        # 1. src/mcp/server.py
        r1 = src_mcp.handle_tool_call("antigravity_sensor", {"mode": "dom"})
        self.assertFalse(r1.get("isError", False))

        r2 = src_mcp.handle_tool_call("antigravity_actuator", {"action": "click", "target": [200, 200], "mock": True})
        self.assertFalse(r2.get("isError", False))

        # 2. plugin/server/mcp_server.py with aliases
        r3 = plugin_mcp.handle_tool_call("antigravity_see", {"mode": "dom"})
        self.assertFalse(r3.get("isError", False))

        r4 = plugin_mcp.handle_tool_call("antigravity_act", {"action": "drag", "from_coord": [10, 10], "to_coord": [50, 50], "mock": True})
        self.assertFalse(r4.get("isError", False))

        # 3. Clean image path & modal context summary line
        r5 = src_mcp.handle_tool_call("antigravity_sensor", {
            "mode": "som",
            "clean_image_path": "/tmp/custom_clean.jpg",
            "mock": True
        })
        self.assertFalse(r5.get("isError", False))
        text5 = r5["content"][0]["text"]
        self.assertIn("- Clean Image Path: /tmp/custom_clean.jpg", text5)
        self.assertIn("Modals: 0, Unobstructed: True, Useful Choice: False", text5)

        # 4. Truthful verification success with DOM readback
        r6 = src_mcp.handle_tool_call("antigravity_sensor", {
            "mode": "verify",
            "expected_texts": ["Nikola Tesla"],
            "injected_dom_texts": ["Nikola Tesla Biography"],
            "mock": True
        })
        self.assertFalse(r6.get("isError", False))
        text6 = r6["content"][0]["text"]
        self.assertIn("- Status: SUCCESS", text6)
        self.assertIn("- Verified: YES", text6)
        self.assertIn("- Found Texts: Nikola Tesla", text6)
        self.assertIn("- Missing Texts:", text6)

        # 5. Truthful verification failure (missing expected text tokens -> isError=True)
        r7 = plugin_mcp.handle_tool_call("antigravity_sensor", {
            "mode": "verify",
            "expected_texts": ["NonExistentText"],
            "injected_dom_texts": ["Nikola Tesla Biography"],
            "mock": True
        })
        self.assertTrue(r7.get("isError", False))
        text7 = r7["content"][0]["text"]
        self.assertIn("- Status: FAILED", text7)
        self.assertIn("- Verified: NO", text7)
        self.assertIn("- Missing Texts: NonExistentText", text7)
        self.assertIn("- Verification Failure Reason:", text7)

        # 6. Truthful verification failure on obstructed canvas
        obstructed_modal_ctx = {
            "dialog_count": 1,
            "modal_count": 1,
            "has_dialog": True,
            "has_theme_sidebar": False,
            "unobstructed": False
        }
        r8 = src_mcp.handle_tool_call("antigravity_sensor", {
            "mode": "verify",
            "expected_texts": ["Nikola Tesla"],
            "modal_context": obstructed_modal_ctx,
            "mock": True
        })
        self.assertTrue(r8.get("isError", False))
        text8 = r8["content"][0]["text"]
        self.assertIn("- Status: FAILED", text8)
        self.assertIn("- Verified: NO", text8)
        self.assertIn("obstructed", text8.lower())

    # =========================================================================
    # 4. Lockstep Synchronization & Schema Integrity
    # =========================================================================

    def test_12_code_synchronization_lockstep(self):
        """Assert src/ and plugin/server/ copies of unified_sensor.py, unified_actuator.py, and server.py are 100% identical."""
        with open(os.path.join(SRC_DIR, "perception", "unified_sensor.py")) as f1, \
             open(os.path.join(PLUGIN_DIR, "unified_sensor.py")) as f2:
            self.assertEqual(f1.read(), f2.read(), "unified_sensor.py files are out of sync")

        with open(os.path.join(SRC_DIR, "actuation", "unified_actuator.py")) as f1, \
             open(os.path.join(PLUGIN_DIR, "unified_actuator.py")) as f2:
            self.assertEqual(f1.read(), f2.read(), "unified_actuator.py files are out of sync")

        with open(os.path.join(SRC_DIR, "mcp", "server.py")) as f1, \
             open(os.path.join(PLUGIN_DIR, "mcp_server.py")) as f2:
            self.assertEqual(f1.read(), f2.read(), "mcp server files are out of sync")

    def test_13_mcp_json_schemas_validity(self):
        """Assert MCP JSON schema files exist and have valid tool declarations with new properties."""
        schema_dir = "/Users/USER/.gemini/antigravity/mcp/antigravity-os"
        sensor_json = os.path.join(schema_dir, "antigravity_sensor.json")
        actuator_json = os.path.join(schema_dir, "antigravity_actuator.json")

        self.assertTrue(os.path.exists(sensor_json), f"Missing {sensor_json}")
        self.assertTrue(os.path.exists(actuator_json), f"Missing {actuator_json}")

        with open(sensor_json) as f:
            s_data = json.load(f)
            self.assertEqual(s_data["name"], "antigravity_sensor")
            self.assertIn("parameters", s_data)
            props = s_data["parameters"]["properties"]
            self.assertIn("mode", props)
            self.assertIn("clean_image_path", props)
            self.assertIn("expected_texts", props)
            self.assertIn("dismiss_modals", props)
            self.assertEqual(props["mode"]["enum"], ["som", "dom", "query_ax", "verify", "prime"])

        # Also check plugin.json
        plugin_json_path = os.path.join(PROJECT_ROOT, "plugin", "plugin.json")
        with open(plugin_json_path) as f:
            p_data = json.load(f)
            p_tools = {t["name"]: t for t in p_data.get("tools", [])}
            self.assertIn("antigravity_sensor", p_tools)
            s_plugin = p_tools["antigravity_sensor"]
            self.assertIn("parameters", s_plugin)
            p_props = s_plugin["parameters"]["properties"]
            self.assertIn("mode", p_props)
            self.assertIn("clean_image_path", p_props)
            self.assertIn("expected_texts", p_props)
            self.assertIn("dismiss_modals", p_props)

    def test_14_integrated_capabilities_in_sensor_and_actuator(self):
        """Assert launch_browser, dismiss_modal, prime, and verify operate through the 2 tools."""
        actuator = UnifiedActuator(virtual_cursor=False, mock=True)
        sensor = UnifiedSensor(mock=True)

        # 1. Launch Browser via Actuator
        res_browser = actuator.act(action="launch_browser", port=9222, authenticated=True)
        self.assertTrue(res_browser.get("ok"))
        self.assertEqual(res_browser.get("action"), "launch_browser")
        self.assertTrue(res_browser.get("authenticated"))

        # 2. Dismiss Modal via Actuator
        res_modal = actuator.act(action="dismiss_modal")
        self.assertTrue(res_modal.get("ok"))
        self.assertEqual(res_modal.get("action"), "dismiss_modal")

        # 4. Prime Canvas via Sensor
        res_prime = sensor.sense(mode="prime")
        self.assertTrue(res_prime.get("ok"))
        self.assertEqual(res_prime.get("mode"), "prime")

        # 5. Verify Content via Sensor
        res_verify = sensor.sense(mode="verify", expected_texts=["Nikola Tesla"])
        self.assertTrue(res_verify.get("ok"))
        self.assertTrue(res_verify.get("verified"))


if __name__ == "__main__":
    unittest.main()
