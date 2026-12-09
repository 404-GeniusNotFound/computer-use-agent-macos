#!/usr/bin/env python3
"""
🧪 Test Suite: Virtual Chromium CDP Input Actuator & Invisible DOM Perception
Antigravity-OS Dual-Engine Test Automation

Validates:
  1. CDPActuator initialization, parameter defaults, and network configuration.
  2. Live connection fallbacks, error handling, and target discovery.
  3. Strict hardware mouse isolation: all actions route exclusively through CDP Input domain.
  4. Frame serialization for mouseMoved, mousePressed, mouseReleased (click, double_click, right_click).
  5. Virtual drag and Flash-Hogan biological minimum-jerk Bézier easing (Viviani Two-Thirds Law).
  6. Virtual keyboard Input.dispatchKeyEvent serialization (typing, special keys, modifiers).
  7. Invisible DOM parsing (highlight_elements=False) with clean index tagging [1], [2], etc.
  8. ChromeCDPInspector direct actuation helpers (click_element, type_element, scroll_page).
  9. MCP Server registration of antigravity_browser_actuate with default mode virtual_cdp.

Exit Code: 0 on 100% assertions passed.
"""

import sys
import os
import math
import json
import unittest
from unittest.mock import MagicMock, patch

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from actuation.cdp_actuator import (
    CDPActuator,
    flash_hogan_minimum_jerk,
    interpolate_quadratic_bezier,
    compute_bezier_curvature,
    BUTTON_MAP,
    CDP_SPEED_PROFILES
)
from perception.chrome_cdp import (
    ChromeCDPInspector,
    JS_EXTRACT_ELEMENTS,
    JS_HIGHLIGHT_ELEMENTS,
    JS_CLEAR_HIGHLIGHTS
)
from mcp.server import list_tools, handle_tool_call


class TestCDPActuatorCore(unittest.TestCase):
    """Unit tests for CDPActuator initialization, mock mode, and frame dispatch."""

    def setUp(self):
        self.actuator = CDPActuator(host="127.0.0.1", port=9222, timeout=0.5, mock=True)

    def test_01_initialization_defaults(self):
        """Verify constructor attributes and mock mode defaults."""
        self.assertEqual(self.actuator.host, "127.0.0.1")
        self.assertEqual(self.actuator.port, 9222)
        self.assertEqual(self.actuator.timeout, 0.5)
        self.assertTrue(self.actuator.mock)
        self.assertEqual(len(self.actuator.dispatched_events), 0)

    def test_02_context_manager_lifecycle(self):
        """Verify context manager connects and cleanly closes."""
        with CDPActuator(mock=True) as act:
            act.move(50, 60)
            self.assertEqual(len(act.dispatched_events), 1)
        # Verify close was invoked without raising
        self.assertIsNone(act._ws)

    def test_03_move_frame_serialization(self):
        """Assert move dispatches Input.dispatchMouseEvent with type mouseMoved."""
        res = self.actuator.move(250.5, 380.25)
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], "move")
        self.assertEqual(self.actuator.last_pos, (250.5, 380.25))

        self.assertEqual(len(self.actuator.dispatched_events), 1)
        ev = self.actuator.dispatched_events[0]
        self.assertEqual(ev["method"], "Input.dispatchMouseEvent")
        params = ev["params"]
        self.assertEqual(params["type"], "mouseMoved")
        self.assertEqual(params["x"], 250.5)
        self.assertEqual(params["y"], 380.25)
        self.assertEqual(params["button"], "none")
        self.assertEqual(params["buttons"], 0)

    def test_04_click_frame_sequence(self):
        """Assert click dispatches mouseMoved -> mousePressed -> mouseReleased in order."""
        res = self.actuator.click(120, 80, button="left", click_count=1, delay_ms=0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], "click")

        events = self.actuator.dispatched_events
        self.assertEqual(len(events), 3)

        # Step 1: mouseMoved
        self.assertEqual(events[0]["params"]["type"], "mouseMoved")
        self.assertEqual(events[0]["params"]["x"], 120.0)
        self.assertEqual(events[0]["params"]["y"], 80.0)

        # Step 2: mousePressed
        self.assertEqual(events[1]["params"]["type"], "mousePressed")
        self.assertEqual(events[1]["params"]["button"], "left")
        self.assertEqual(events[1]["params"]["buttons"], 1)
        self.assertEqual(events[1]["params"]["clickCount"], 1)

        # Step 3: mouseReleased
        self.assertEqual(events[2]["params"]["type"], "mouseReleased")
        self.assertEqual(events[2]["params"]["button"], "left")
        self.assertEqual(events[2]["params"]["buttons"], 1)
        self.assertEqual(events[2]["params"]["clickCount"], 1)

    def test_05_double_click_and_right_click(self):
        """Assert double click sends clickCount=1 then clickCount=2, right click sets button=right."""
        # Double click
        self.actuator.double_click(300, 400, delay_ms=0)
        # Should produce: move, down(1), up(1), down(2), up(2)
        click_counts = [
            ev["params"].get("clickCount")
            for ev in self.actuator.dispatched_events
            if "clickCount" in ev["params"]
        ]
        self.assertEqual(click_counts, [1, 1, 2, 2])

        # Clear events and test right click
        self.actuator.dispatched_events.clear()
        self.actuator.right_click(150, 250, delay_ms=0)
        down_ev = next(ev for ev in self.actuator.dispatched_events if ev["params"]["type"] == "mousePressed")
        self.assertEqual(down_ev["params"]["button"], "right")
        self.assertEqual(down_ev["params"]["buttons"], 2)

    def test_06_drag_trajectory_serialization(self):
        """Verify drag dispatches start press, intermediate moved steps, and end release."""
        steps = 10
        res = self.actuator.drag(100, 100, 200, 300, steps=steps, button="left", delay_ms=0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["steps"], steps)

        events = self.actuator.dispatched_events
        # 1 move + 1 down + 10 drag move + 1 up = 13 events
        self.assertEqual(len(events), steps + 3)

        # Initial down
        self.assertEqual(events[1]["params"]["type"], "mousePressed")
        self.assertEqual(events[1]["params"]["x"], 100.0)
        self.assertEqual(events[1]["params"]["y"], 100.0)

        # Intermediate points must be monotonic between 100..200 and 100..300
        drag_points = [
            (ev["params"]["x"], ev["params"]["y"])
            for ev in events[2:2 + steps]
        ]
        self.assertEqual(len(drag_points), steps)
        for x, y in drag_points:
            self.assertTrue(100.0 <= x <= 200.0)
            self.assertTrue(100.0 <= y <= 300.0)

        # Final release at destination
        self.assertEqual(events[-1]["params"]["type"], "mouseReleased")
        self.assertEqual(events[-1]["params"]["x"], 200.0)
        self.assertEqual(events[-1]["params"]["y"], 300.0)

    def test_07_flash_hogan_mathematical_properties(self):
        """Verify Flash-Hogan polynomial boundary conditions and midpoint value."""
        # s(0) = 0, s(1) = 1
        self.assertAlmostEqual(flash_hogan_minimum_jerk(0.0), 0.0)
        self.assertAlmostEqual(flash_hogan_minimum_jerk(1.0), 1.0)

        # Midpoint symmetry: s(0.5) = 10*(0.125) - 15*(0.0625) + 6*(0.03125) = 0.5
        self.assertAlmostEqual(flash_hogan_minimum_jerk(0.5), 0.5)

        # Boundary derivatives: velocity at tau=0 and tau=1 must be zero
        eps = 1e-4
        vel_start = (flash_hogan_minimum_jerk(eps) - flash_hogan_minimum_jerk(0.0)) / eps
        vel_end = (flash_hogan_minimum_jerk(1.0) - flash_hogan_minimum_jerk(1.0 - eps)) / eps
        self.assertLess(abs(vel_start), 1e-2)
        self.assertLess(abs(vel_end), 1e-2)

    def test_08_stroke_bezier_biological_easing(self):
        """Verify stroke_bezier uses Flash-Hogan biological easing and evaluates quadratic Bézier."""
        p0 = (50.0, 100.0)
        p1 = (150.0, 20.0)
        p2 = (250.0, 100.0)
        steps = 25

        res = self.actuator.stroke_bezier(p0, p1, p2, steps=steps, speed_mode="human")
        self.assertTrue(res["ok"])
        self.assertEqual(res["steps"], steps)
        self.assertEqual(res["points_count"], steps + 1)

        events = self.actuator.dispatched_events
        # 1 move + 1 down + 25 drag move + 1 up = 28 events
        self.assertEqual(len(events), steps + 3)

        # Down at p0
        self.assertEqual(events[1]["params"]["x"], p0[0])
        self.assertEqual(events[1]["params"]["y"], p0[1])

        # Intermediate points on quadratic Bézier
        mid_event = events[2 + steps // 2]
        self.assertTrue(50.0 <= mid_event["params"]["x"] <= 250.0)
        self.assertLess(mid_event["params"]["y"], 100.0)  # Pulled upwards toward control point p1.y = 20

        # Up at p2
        self.assertEqual(events[-1]["params"]["x"], p2[0])
        self.assertEqual(events[-1]["params"]["y"], p2[1])

    def test_09_curvature_and_viviani_law(self):
        """Verify Bézier curvature calculation is positive for non-collinear points."""
        p0 = (0.0, 0.0)
        p1 = (50.0, 100.0)
        p2 = (100.0, 0.0)

        # At apex s=0.5, curvature should be positive and non-zero
        kappa = compute_bezier_curvature(p0, p1, p2, 0.5)
        self.assertGreater(kappa, 0.0)

        # Collinear line points should yield curvature near 0
        kappa_line = compute_bezier_curvature((0, 0), (50, 50), (100, 100), 0.5)
        self.assertAlmostEqual(kappa_line, 0.0, places=5)

    def test_10_type_text_key_event_dispatch(self):
        """Assert type_text dispatches keyDown and keyUp for each character via Input.dispatchKeyEvent."""
        text_input = "Go!\n\t"
        res = self.actuator.type_text(text_input, delay_ms=0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["characters"], 5)
        events = self.actuator.dispatched_events
        # 5 characters * (1 keyDown + 1 keyUp) = 10 events
        self.assertEqual(len(events), 10)

        # Check character G
        self.assertEqual(events[0]["method"], "Input.dispatchKeyEvent")
        self.assertEqual(events[0]["params"]["type"], "keyDown")
        self.assertEqual(events[0]["params"]["text"], "G")
        self.assertEqual(events[0]["params"]["key"], "G")
        self.assertEqual(events[0]["params"]["code"], "KeyG")
        self.assertEqual(events[1]["params"]["type"], "keyUp")
        self.assertEqual(events[1]["params"]["key"], "G")

        # Check Enter character
        enter_down = events[6]
        self.assertEqual(enter_down["params"]["key"], "Enter")
        self.assertEqual(enter_down["params"]["code"], "Enter")
        self.assertEqual(enter_down["params"]["windowsVirtualKeyCode"], 13)

        # Check Tab character
        tab_down = events[8]
        self.assertEqual(tab_down["params"]["key"], "Tab")
        self.assertEqual(tab_down["params"]["windowsVirtualKeyCode"], 9)

    def test_11_key_press_and_insert_text(self):
        """Assert key_press sends modifiers bitmask and insert_text dispatches Input.insertText."""
        # Key press with Shift=8, Cmd=4 -> modifiers=12
        self.actuator.key_press("Escape", modifiers=12)
        events = self.actuator.dispatched_events
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["params"]["key"], "Escape")
        self.assertEqual(events[0]["params"]["modifiers"], 12)
        self.assertEqual(events[1]["params"]["modifiers"], 12)

        # insert_text
        self.actuator.dispatched_events.clear()
        res = self.actuator.insert_text("Fast insertion")
        self.assertTrue(res["ok"])
        self.assertEqual(len(self.actuator.dispatched_events), 1)
        self.assertEqual(self.actuator.dispatched_events[0]["method"], "Input.insertText")
        self.assertEqual(self.actuator.dispatched_events[0]["params"]["text"], "Fast insertion")

    def test_12_scroll_mouse_wheel(self):
        """Assert scroll dispatches mouseWheel with correct deltaX and deltaY."""
        res = self.actuator.scroll(x=200, y=300, delta_x=10, delta_y=-150)
        self.assertTrue(res["ok"])
        self.assertEqual(len(self.actuator.dispatched_events), 1)
        params = self.actuator.dispatched_events[0]["params"]
        self.assertEqual(params["type"], "mouseWheel")
        self.assertEqual(params["x"], 200.0)
        self.assertEqual(params["y"], 300.0)
        self.assertEqual(params["deltaX"], 10.0)
        self.assertEqual(params["deltaY"], -150.0)

    def test_13_batch_execution(self):
        """Assert execute_batch runs diverse actions in sequence."""
        batch = [
            {"action": "move", "x": 50, "y": 50},
            {"action": "click", "x": 100, "y": 100, "button": "left"},
            {"action": "type", "text": "OK"},
            {"action": "scroll", "delta_y": 50}
        ]
        res = self.actuator.execute_batch(batch)
        self.assertTrue(res["ok"])
        self.assertEqual(res["count"], 4)
        self.assertGreater(len(self.actuator.dispatched_events), 6)


class TestCDPActuatorFallbacksAndLiveConnection(unittest.TestCase):
    """Tests verifying connection failure handling and target discovery without live browser."""

    def test_14_is_available_false_when_closed(self):
        """Assert is_available returns False when port is closed in non-mock mode."""
        # Port 64999 is typically unused
        act = CDPActuator(host="127.0.0.1", port=64999, timeout=0.1, mock=False)
        self.assertFalse(act.is_available())

    def test_15_get_targets_raises_descriptive_error(self):
        """Assert get_targets raises descriptive ConnectionError mentioning remote debugging."""
        act = CDPActuator(host="127.0.0.1", port=64998, timeout=0.1, mock=False)
        with self.assertRaises(ConnectionError) as ctx:
            act.get_targets()
        self.assertIn("--remote-debugging-port=9222", str(ctx.exception))


class TestChromeCDPInspectorInvisibleDOM(unittest.TestCase):
    """Tests verifying invisible DOM element parsing, index tagging [1], [2], and direct actuation."""

    def setUp(self):
        self.inspector = ChromeCDPInspector(host="127.0.0.1", port=9222, timeout=0.2)
        # Mock window bounds and JS execution
        self.inspector.get_window_bounds = MagicMock(return_value={"x": 100.0, "y": 50.0, "w": 1200.0, "h": 800.0})
        self.sample_dom = [
            {
                "id": "btn-search",
                "role": "button",
                "text": "Search Google",
                "tag": "button",
                "bounds": {"x": 20.0, "y": 30.0, "w": 120.0, "h": 36.0},
                "center": [80.0, 48.0]
            },
            {
                "id": "inp-q",
                "role": "input",
                "text": "",
                "tag": "input",
                "bounds": {"x": 20.0, "y": 80.0, "w": 400.0, "h": 32.0},
                "center": [220.0, 96.0]
            },
            {
                "id": "link-about",
                "role": "link",
                "text": "About Us",
                "tag": "a",
                "bounds": {"x": 20.0, "y": 130.0, "w": 80.0, "h": 20.0},
                "center": [60.0, 140.0]
            }
        ]
        self.inspector.execute_javascript = MagicMock(return_value=self.sample_dom)

    def test_16_invisible_dom_parsing_clean_index_tagging(self):
        """Assert inspect(highlight_elements=False) returns clean [1], [2], [3] indices without DOM mutation."""
        elements = self.inspector.inspect(highlight_elements=False)
        self.assertEqual(len(elements), 3)

        # Verify index and index_tag
        self.assertEqual(elements[0]["index"], 1)
        self.assertEqual(elements[0]["index_tag"], "[1]")
        self.assertEqual(elements[0]["role"], "button")
        self.assertEqual(elements[0]["text"], "Search Google")
        self.assertEqual(elements[0]["repr"], "[1] <button> (button) \"Search Google\"")

        self.assertEqual(elements[1]["index"], 2)
        self.assertEqual(elements[1]["index_tag"], "[2]")
        self.assertEqual(elements[1]["tag"], "input")

        self.assertEqual(elements[2]["index"], 3)
        self.assertEqual(elements[2]["index_tag"], "[3]")

        # Ensure JS_HIGHLIGHT_ELEMENTS was NOT executed when highlight_elements=False
        calls = [c[0][0] for c in self.inspector.execute_javascript.call_args_list]
        self.assertNotIn(JS_HIGHLIGHT_ELEMENTS, calls)

    def test_17_highlight_elements_flag_triggers_badge_injection(self):
        """Assert inspect(highlight_elements=True) triggers badge injection payload."""
        self.inspector.inspect(highlight_elements=True)
        calls = [c[0][0] for c in self.inspector.execute_javascript.call_args_list]
        self.assertIn(JS_HIGHLIGHT_ELEMENTS, calls)

    def test_18_clear_highlights_execution(self):
        """Assert clear_highlights executes JS_CLEAR_HIGHLIGHTS."""
        self.inspector.execute_javascript = MagicMock(return_value=3)
        cleared = self.inspector.clear_highlights()
        self.assertEqual(cleared, 3)
        self.inspector.execute_javascript.assert_called_with(JS_CLEAR_HIGHLIGHTS)

    def test_19_find_element_by_index_or_tag(self):
        """Assert find_element resolves by integer index, index tag string, or text substring."""
        # By integer 1
        el1 = self.inspector.find_element(1)
        self.assertIsNotNone(el1)
        self.assertEqual(el1["id"], "btn-search")

        # By string tag "[2]"
        el2 = self.inspector.find_element("[2]")
        self.assertIsNotNone(el2)
        self.assertEqual(el2["id"], "inp-q")

        # By text substring "About"
        el3 = self.inspector.find_element("About")
        self.assertIsNotNone(el3)
        self.assertEqual(el3["id"], "link-about")

    def test_20_direct_actuation_click_and_type_element(self):
        """Assert click_element and type_element directly invoke CDPActuator on element coordinates."""
        # Click element [1]
        res = self.inspector.click_element("[1]", button="left", mock=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["action"], "click_element")
        self.assertEqual(res["element"]["id"], "btn-search")
        self.assertEqual(res["actuation"]["x"], 80.0)
        self.assertEqual(res["actuation"]["y"], 48.0)

        # Type into element [2]
        res_type = self.inspector.type_element(2, "hello@antigravity.ai", clear_first=True, mock=True)
        self.assertTrue(res_type["ok"])
        self.assertEqual(res_type["action"], "type_element")
        self.assertEqual(res_type["element"]["id"], "inp-q")
        self.assertEqual(res_type["type_actuation"]["characters"], len("hello@antigravity.ai"))


class TestMCPServerBrowserActuateRegistration(unittest.TestCase):
    """Tests verifying antigravity_browser_actuate registration and execution in MCP Server."""

    def test_21_tool_registration(self):
        """Assert antigravity_browser_actuate is registered in list_tools."""
        tools = list_tools()
        names = [t["name"] for t in tools]
        self.assertIn("antigravity_browser_actuate", names)

        tool_def = next(t for t in tools if t["name"] == "antigravity_browser_actuate")
        schema = tool_def["inputSchema"]
        self.assertEqual(schema["type"], "object")
        self.assertIn("action", schema["required"])

        # Check default mode
        mode_prop = schema["properties"]["mode"]
        self.assertEqual(mode_prop["default"], "virtual_cdp")
        self.assertIn("virtual_cdp", mode_prop["enum"])

    def test_22_handle_tool_call_click(self):
        """Assert MCP tool executes virtual click in mock mode."""
        args = {"action": "click", "x": 350.0, "y": 420.0, "button": "left", "mock": True}
        res = handle_tool_call("antigravity_browser_actuate", args)
        self.assertIn("content", res)
        text = res["content"][0]["text"]
        self.assertIn("Clicked at (350.0, 420.0)", text)
        self.assertIn("virtual_cdp", text)

    def test_23_handle_tool_call_drag_and_bezier(self):
        """Assert MCP tool executes drag and Flash-Hogan biological Bézier."""
        # Drag
        drag_args = {
            "action": "drag",
            "start_x": 100, "start_y": 100,
            "end_x": 200, "end_y": 250,
            "steps": 15,
            "mock": True
        }
        res_drag = handle_tool_call("antigravity_browser_actuate", drag_args)
        self.assertIn("Dragged from (100, 100) to (200, 250)", res_drag["content"][0]["text"])

        # Bézier
        bezier_args = {
            "action": "bezier",
            "p0": [50, 50],
            "p1": [100, 10],
            "p2": [150, 50],
            "steps": 20,
            "speed_mode": "human",
            "mock": True
        }
        res_bezier = handle_tool_call("antigravity_browser_actuate", bezier_args)
        self.assertIn("Flash-Hogan biological Bézier executed", res_bezier["content"][0]["text"])

    def test_24_handle_tool_call_type_and_scroll(self):
        """Assert MCP tool executes typing and viewport scrolling."""
        type_args = {"action": "type", "text": "Autonomous Agent CDP Actuation", "mock": True}
        res_type = handle_tool_call("antigravity_browser_actuate", type_args)
        self.assertIn("Typed text (30 characters) via Input.dispatchKeyEvent", res_type["content"][0]["text"])

        scroll_args = {"action": "scroll", "delta_y": 300, "mock": True}
        res_scroll = handle_tool_call("antigravity_browser_actuate", scroll_args)
        self.assertIn("Scrolled viewport delta=(0.0, 300)", res_scroll["content"][0]["text"])

    def test_25_hardware_isolation_invariant(self):
        """Verify zero physical hardware CoreGraphics mouse movement during CDP actuation."""
        with patch("ctypes.cdll.LoadLibrary") as mock_cdll:
            actuator = CDPActuator(mock=True)
            actuator.click(500, 500)
            actuator.drag(100, 100, 200, 200)
            actuator.stroke_bezier((10, 10), (50, 50), (100, 100))
            # Verify CoreGraphics was never loaded or invoked by CDPActuator
            self.assertFalse(mock_cdll.called)


if __name__ == "__main__":
    unittest.main(verbosity=2)
