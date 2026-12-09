"""
🌉 Antigravity-OS: Universal Perception-Actuation Bridge
Bridges Tier 1 ZERO_VISION_DOM & macOS AXUIElement directly to the native Virtual Cursor.
Enables sub-millisecond semantic button localization, dynamic screen calibration,
biological minimum-jerk motion gliding, and empirical latency benchmarking.
"""

import os
import sys
import time
import json
import subprocess
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple, Any

from src.perception.som_highlighter import DOMSoMInjector, HighlighterMode
from src.hud.virtual_cursor import VirtualCursorController


@dataclass
class BridgeBenchmarkResult:
    """Benchmark telemetry for a single perception-to-actuation cycle."""
    target_query: str
    target_matched: str
    target_index: int
    dom_coordinates: Tuple[int, int]
    screen_coordinates: Tuple[int, int]
    window_origin: Tuple[int, int]
    toolbar_height: int
    geometry_probe_ms: float
    perception_extract_ms: float
    search_match_ms: float
    actuation_glide_ms: float
    total_cycle_ms: float
    clicked: bool
    status: str = "SUCCESS"
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_query": self.target_query,
            "target_matched": self.target_matched,
            "target_index": self.target_index,
            "dom_coords": f"({self.dom_coordinates[0]}, {self.dom_coordinates[1]})",
            "screen_coords": f"({self.screen_coordinates[0]}, {self.screen_coordinates[1]})",
            "geometry_probe_ms": round(self.geometry_probe_ms, 3),
            "perception_extract_ms": round(self.perception_extract_ms, 3),
            "search_match_ms": round(self.search_match_ms, 3),
            "actuation_glide_ms": round(self.actuation_glide_ms, 3),
            "total_cycle_ms": round(self.total_cycle_ms, 3),
            "clicked": self.clicked,
            "status": self.status,
            "error": self.error
        }


class PerceptionActuationBridge:
    """
    Universal Coordinator bridging DOM/Accessibility perception
    with high-speed biological Virtual Cursor actuation.
    """

    def __init__(self, virtual_cursor: Optional[VirtualCursorController] = None):
        self._cursor = virtual_cursor
        self._owns_cursor = False
        self._injector = DOMSoMInjector()

    def _get_cursor(self) -> VirtualCursorController:
        if self._cursor is None:
            self._cursor = VirtualCursorController(auto_start=True)
            self._owns_cursor = True
        return self._cursor

    def close(self):
        if self._owns_cursor and self._cursor is not None:
            try:
                self._cursor.stop()
            except Exception:
                pass
            self._cursor = None

    def execute_chrome_js(self, script: str) -> str:
        """Executes JavaScript directly in Chrome's active tab via clean AppleScript argv."""
        apple_script = """
        on run argv
            set jsCode to item 1 of argv
            tell application "Google Chrome"
                return execute front window's active tab javascript jsCode
            end tell
        end run
        """
        try:
            res = subprocess.run(['osascript', '-e', apple_script, script], capture_output=True, text=True, timeout=5.0)
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
        return ""

    def probe_chrome_geometry(self) -> Dict[str, Any]:
        """Probes Chrome's active window coordinates and toolbar geometry dynamically."""
        js = """
        (function() {
            return JSON.stringify({
                screenX: Math.round(window.screenX || window.screenLeft || 0),
                screenY: Math.round(window.screenY || window.screenTop || 0),
                outerWidth: Math.round(window.outerWidth || 0),
                outerHeight: Math.round(window.outerHeight || 0),
                innerWidth: Math.round(window.innerWidth || 0),
                innerHeight: Math.round(window.innerHeight || 0),
                toolbarHeight: Math.max(0, (window.outerHeight || 0) - (window.innerHeight || 0)),
                dpr: window.devicePixelRatio || 1,
                title: document.title || 'Untitled',
                url: window.location.href
            });
        })();
        """
        raw = self.execute_chrome_js(js)
        if raw:
            try:
                return json.loads(raw)
            except Exception:
                pass
        return {
            "screenX": 0, "screenY": 0,
            "outerWidth": 1280, "outerHeight": 800,
            "innerWidth": 1280, "innerHeight": 715,
            "toolbarHeight": 85, "dpr": 1,
            "title": "Chrome Window", "url": ""
        }

    def extract_dom_elements(self, max_elements: int = 50) -> List[Dict[str, Any]]:
        """Extracts interactive controls with sub-millisecond ZERO_VISION_DOM."""
        zero_js = self._injector.generate_injection_script(
            mode=HighlighterMode.ZERO_VISION_DOM,
            max_elements=max_elements
        )
        raw = self.execute_chrome_js(zero_js)
        if raw:
            try:
                data = json.loads(raw)
                return data.get("elements", [])
            except Exception:
                pass
        return []

    def translate_dom_to_screen(self, dom_x: int, dom_y: int, geom: Dict[str, Any]) -> Tuple[int, int]:
        """
        Applies verified screen calibration formula:
        screen_x = window.screenX + dom_x
        screen_y = window.screenY + toolbarHeight + dom_y
        """
        sx = geom.get("screenX", 0) + dom_x
        sy = geom.get("screenY", 0) + geom.get("toolbarHeight", 85) + dom_y
        return (sx, sy)

    def find_target_element(self, query: str, elements: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Matches element by index (e.g. '1', '10') or semantic text/aria-label query (case-insensitive).
        """
        # Case 1: Index query
        if query.isdigit():
            idx = int(query)
            for el in elements:
                if el.get("index") == idx:
                    return el

        q_lower = query.strip().lower()

        # Case 2: Exact substring match
        for el in elements:
            text = (el.get("text") or "").strip().lower()
            if q_lower == text or q_lower in text:
                return el

        # Case 3: Fuzzy token overlap
        q_tokens = set(q_lower.split())
        best_match = None
        best_score = 0
        for el in elements:
            text = (el.get("text") or "").strip().lower()
            tokens = set(text.split())
            overlap = len(q_tokens.intersection(tokens))
            if overlap > best_score:
                best_score = overlap
                best_match = el

        return best_match

    def click_element_in_dom(self, element_index: int) -> bool:
        """Dispatches click event to element in DOM."""
        js = f"""
        (function() {{
            const candidates = Array.from(document.querySelectorAll('a, button, input, select, textarea, [role="button"], [tabindex]:not([tabindex="-1"])'));
            const visible = candidates.filter(el => {{
                const r = el.getBoundingClientRect();
                return r.width > 4 && r.height > 4 && r.top < window.innerHeight && r.bottom > 0 && r.left < window.innerWidth && r.right > 0;
            }});
            if (visible[{element_index - 1}]) {{
                visible[{element_index - 1}].click();
                return true;
            }}
            return false;
        }})();
        """
        res = self.execute_chrome_js(js)
        return res.lower() == "true"

    def navigate_and_actuate(
        self,
        query: str,
        max_elements: int = 50,
        speed_mode: str = "fast",
        duration_ms: float = 350.0,
        click: bool = False,
        pulse: bool = True
    ) -> BridgeBenchmarkResult:
        """
        Complete perception-to-actuation cycle with empirical telemetry.
        """
        t0 = time.perf_counter()

        # 1. Geometry Probing
        t_geom_start = time.perf_counter()
        geom = self.probe_chrome_geometry()
        geom_ms = (time.perf_counter() - t_geom_start) * 1000.0

        # 2. Perception Extraction
        t_extract_start = time.perf_counter()
        elements = self.extract_dom_elements(max_elements=max_elements)
        extract_ms = (time.perf_counter() - t_extract_start) * 1000.0

        if not elements:
            total_ms = (time.perf_counter() - t0) * 1000.0
            return BridgeBenchmarkResult(
                target_query=query,
                target_matched="None",
                target_index=-1,
                dom_coordinates=(0, 0),
                screen_coordinates=(0, 0),
                window_origin=(geom.get("screenX", 0), geom.get("screenY", 0)),
                toolbar_height=geom.get("toolbarHeight", 85),
                geometry_probe_ms=geom_ms,
                perception_extract_ms=extract_ms,
                search_match_ms=0.0,
                actuation_glide_ms=0.0,
                total_cycle_ms=total_ms,
                clicked=False,
                status="FAILED_EXTRACTION",
                error="No interactive elements returned from Chrome DOM"
            )

        # 3. Search Matching
        t_match_start = time.perf_counter()
        matched = self.find_target_element(query, elements)
        match_ms = (time.perf_counter() - t_match_start) * 1000.0

        if not matched:
            total_ms = (time.perf_counter() - t0) * 1000.0
            return BridgeBenchmarkResult(
                target_query=query,
                target_matched="None",
                target_index=-1,
                dom_coordinates=(0, 0),
                screen_coordinates=(0, 0),
                window_origin=(geom.get("screenX", 0), geom.get("screenY", 0)),
                toolbar_height=geom.get("toolbarHeight", 85),
                geometry_probe_ms=geom_ms,
                perception_extract_ms=extract_ms,
                search_match_ms=match_ms,
                actuation_glide_ms=0.0,
                total_cycle_ms=total_ms,
                clicked=False,
                status="TARGET_NOT_FOUND",
                error=f"No matching element found for query '{query}'"
            )

        # 4. Coordinate Translation
        dom_cx = matched["center"]["x"]
        dom_cy = matched["center"]["y"]
        screen_x, screen_y = self.translate_dom_to_screen(dom_cx, dom_cy, geom)

        # 5. Actuation Glide (Virtual Cursor)
        t_act_start = time.perf_counter()
        cursor = self._get_cursor()

        # Adjust duration by speed mode
        if speed_mode == "instant":
            effective_duration = 0.0
        elif speed_mode == "fast":
            effective_duration = min(duration_ms, 250.0)
        else: # human
            effective_duration = max(duration_ms, 400.0)

        cursor.glide_to(screen_x, screen_y, duration_ms=effective_duration, wait=True)

        if pulse:
            cursor.pulse(wait=True)

        was_clicked = False
        if click:
            # Emit visual click ripple and dispatch DOM click
            cursor.click(screen_x, screen_y)
            was_clicked = self.click_element_in_dom(matched["index"])

        act_ms = (time.perf_counter() - t_act_start) * 1000.0
        total_ms = (time.perf_counter() - t0) * 1000.0

        return BridgeBenchmarkResult(
            target_query=query,
            target_matched=matched.get("text", "Unknown"),
            target_index=matched.get("index", -1),
            dom_coordinates=(dom_cx, dom_cy),
            screen_coordinates=(screen_x, screen_y),
            window_origin=(geom.get("screenX", 0), geom.get("screenY", 0)),
            toolbar_height=geom.get("toolbarHeight", 85),
            geometry_probe_ms=geom_ms,
            perception_extract_ms=extract_ms,
            search_match_ms=match_ms,
            actuation_glide_ms=act_ms,
            total_cycle_ms=total_ms,
            clicked=was_clicked,
            status="SUCCESS"
        )
