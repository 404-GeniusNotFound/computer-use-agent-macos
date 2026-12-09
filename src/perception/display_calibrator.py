#!/usr/bin/env python3
"""
🖥️ Display Calibrator: Multi-Monitor Topology & Coordinate Transformer
Antigravity-OS Universal Perception Subsystem

Inspects connected displays via macOS AppKit/Quartz, detects active focus,
resolves primary/secondary monitor boundaries, and normalizes window geometry.
"""

import os
import sys
from typing import Dict, Any, List, Optional

try:
    import AppKit
except ImportError:
    AppKit = None

try:
    import Quartz
except ImportError:
    Quartz = None


class DisplayCalibrator:
    """High-speed native multi-monitor topology resolver."""

    @staticmethod
    def calibrate(target_app: Optional[str] = None, preferred_screen: Optional[int] = None) -> Dict[str, Any]:
        """
        Probes display topology, active cursor location, and target application window.
        Returns unified coordinate metadata and recommended safe bounds.
        """
        screens: List[Dict[str, Any]] = []
        primary_screen_height = 1080.0

        if AppKit is not None:
            all_screens = AppKit.NSScreen.screens()
            if all_screens:
                primary_screen_height = float(all_screens[0].frame().size.height)

            for i, s in enumerate(all_screens):
                f = s.frame()
                vf = s.visibleFrame()
                scale = float(s.backingScaleFactor())
                is_primary = (i == 0)
                screens.append({
                    "index": i,
                    "is_primary": is_primary,
                    "frame": [float(f.origin.x), float(f.origin.y), float(f.size.width), float(f.size.height)],
                    "visible_frame": [float(vf.origin.x), float(vf.origin.y), float(vf.size.width), float(vf.size.height)],
                    "scale_factor": scale
                })

        # Mouse location
        mouse_appkit = [0.0, 0.0]
        mouse_cg = [0.0, 0.0]
        if Quartz is not None:
            m_loc = Quartz.NSEvent.mouseLocation()
            mouse_appkit = [float(m_loc.x), float(m_loc.y)]
            ev = Quartz.CGEventCreate(None)
            if ev:
                pt = Quartz.CGEventGetLocation(ev)
                mouse_cg = [float(pt.x), float(pt.y)]

        # Target app window inspection
        target_window = None
        if target_app and Quartz is not None:
            wins = Quartz.CGWindowListCopyWindowInfo(
                Quartz.kCGWindowListOptionAll | Quartz.kCGWindowListExcludeDesktopElements,
                Quartz.kCGNullWindowID
            )
            for w in wins:
                owner = str(w.get(Quartz.kCGWindowOwnerName, ""))
                layer = w.get(Quartz.kCGWindowLayer, 0)
                bounds = w.get(Quartz.kCGWindowBounds)
                name = str(w.get(Quartz.kCGWindowName, ""))
                if target_app.lower() in owner.lower() and layer == 0 and bounds:
                    bw = float(bounds.get("Width", 0))
                    bh = float(bounds.get("Height", 0))
                    if bw >= 300 and bh >= 200:
                        target_window = {
                            "owner": owner,
                            "title": name,
                            "bounds": [
                                float(bounds.get("X", 0)),
                                float(bounds.get("Y", 0)),
                                bw,
                                bh
                            ],
                            "window_id": int(w.get(Quartz.kCGWindowNumber, 0))
                        }
                        break

        # Determine active screen (where mouse or target window is)
        active_screen_idx = preferred_screen if preferred_screen is not None else 0
        if target_window and screens:
            wx, wy = target_window["bounds"][0], target_window["bounds"][1]
            for s in screens:
                sf = s["frame"]
                cg_y = primary_screen_height - (sf[1] + sf[3])
                if sf[0] <= wx < sf[0] + sf[2] and cg_y <= wy < cg_y + sf[3]:
                    active_screen_idx = s["index"]
                    break
        elif screens and len(screens) > 1:
            mx, my = mouse_appkit[0], mouse_appkit[1]
            for s in screens:
                sf = s["frame"]
                if sf[0] <= mx < sf[0] + sf[2] and sf[1] <= my < sf[1] + sf[3]:
                    active_screen_idx = s["index"]
                    break

        active_screen = screens[active_screen_idx] if screens and active_screen_idx < len(screens) else {
            "index": 0, "is_primary": True, "frame": [0, 0, 1920, 1080], "visible_frame": [0, 75, 1920, 975], "scale_factor": 1.0
        }

        # Safe actuation bounds
        vf = active_screen.get("visible_frame", [0, 0, 1920, 1080])
        safe_bounds = {
            "x": vf[0] + 50,
            "y": 50,
            "w": max(800.0, vf[2] - 100),
            "h": max(600.0, vf[3] - 100)
        }

        return {
            "ok": True,
            "screen_count": len(screens),
            "screens": screens,
            "active_screen": active_screen,
            "active_screen_index": active_screen_idx,
            "is_multi_monitor": len(screens) > 1,
            "mouse_position_cg": mouse_cg,
            "mouse_position_appkit": mouse_appkit,
            "target_window": target_window,
            "safe_bounds": safe_bounds,
            "virtual_cursor_ready": True
        }


if __name__ == "__main__":
    import json
    res = DisplayCalibrator.calibrate(target_app="Google Chrome")
    print(json.dumps(res, indent=2))
