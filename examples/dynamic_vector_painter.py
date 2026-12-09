#!/usr/bin/env python3
"""
🎨 DynamicVectorPainter: Arbitrary Vector & SVG Canvas Actuator
Antigravity-OS Creative Subsystem

Parses any SVG path or dynamic vector stroke list and drives the physical
macOS mouse cursor via CoreGraphics to sketch arbitrary artwork on screen.
Can draw ANY SVG, prompt-generated sketch, or vector outline dynamically.
"""

import sys
import os
import re
import time
import math
import subprocess
import json

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from actuation.fast_actuator import (
    FastActuator, _cg, CGPoint,
    kCGEventLeftMouseDown, kCGEventLeftMouseUp, kCGEventLeftMouseDragged,
    kCGMouseButtonLeft, kCGMouseEventClickState, kCGHIDEventTap
)

def evaluate_cubic_bezier(p0, p1, p2, p3, t):
    """Calculates (x, y) on a cubic Bézier curve for t in [0, 1]."""
    omt = 1.0 - t
    x = omt**3 * p0[0] + 3 * omt**2 * t * p1[0] + 3 * omt * t**2 * p2[0] + t**3 * p3[0]
    y = omt**3 * p0[1] + 3 * omt**2 * t * p1[1] + 3 * omt * t**2 * p2[1] + t**3 * p3[1]
    return x, y

def parse_svg_path_to_waypoints(path_str: str, steps_per_curve: int = 20):
    """
    Parses SVG path commands (M, C, L, Z) into ordered lists of stroke waypoints.
    Returns: list of strokes, where each stroke is a list of (x, y) coordinates.
    """
    tokens = re.findall(r'([MCLZz])|(-?\d+(?:\.\d+)?)', path_str)
    # Flatten tokens
    items = [t[0] if t[0] else float(t[1]) for t in tokens]

    strokes = []
    current_stroke = []
    cursor = [0.0, 0.0]
    start_subpath = [0.0, 0.0]
    idx = 0

    while idx < len(items):
        cmd = items[idx]
        if cmd in ('M', 'm'):
            if current_stroke:
                strokes.append(current_stroke)
                current_stroke = []
            x = float(items[idx+1])
            y = float(items[idx+2])
            cursor = [x, y]
            start_subpath = [x, y]
            current_stroke.append((x, y))
            idx += 3
        elif cmd in ('C', 'c'):
            # Cubic Bézier: x1, y1, x2, y2, x3, y3
            x1 = float(items[idx+1])
            y1 = float(items[idx+2])
            x2 = float(items[idx+3])
            y2 = float(items[idx+4])
            x3 = float(items[idx+5])
            y3 = float(items[idx+6])
            p0 = tuple(cursor)
            p1 = (x1, y1)
            p2 = (x2, y2)
            p3 = (x3, y3)
            for s in range(1, steps_per_curve + 1):
                t = s / steps_per_curve
                pt = evaluate_cubic_bezier(p0, p1, p2, p3, t)
                current_stroke.append(pt)
            cursor = [x3, y3]
            idx += 7
        elif cmd in ('L', 'l'):
            x = float(items[idx+1])
            y = float(items[idx+2])
            p0 = tuple(cursor)
            p1 = (x, y)
            steps = 10
            for s in range(1, steps + 1):
                t = s / steps
                lx = p0[0] + (p1[0] - p0[0]) * t
                ly = p0[1] + (p1[1] - p0[1]) * t
                current_stroke.append((lx, ly))
            cursor = [x, y]
            idx += 3
        elif cmd in ('Z', 'z'):
            # Close path back to start_subpath
            if current_stroke and cursor != start_subpath:
                current_stroke.append(tuple(start_subpath))
                cursor = list(start_subpath)
            idx += 1
        else:
            idx += 1

    if current_stroke:
        strokes.append(current_stroke)

    return strokes


class DynamicVectorPainter:
    def __init__(self, canvas_x: float, canvas_y: float, canvas_w: float, canvas_h: float):
        self.canvas_x = canvas_x
        self.canvas_y = canvas_y
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        self.actuator = FastActuator(tap_location=kCGHIDEventTap)

    def draw_stroke(self, points: list, step_delay_sec: float = 0.004):
        """Draws a continuous multi-point stroke on screen via CoreGraphics."""
        if not points or len(points) < 2:
            return

        x0, y0 = points[0]
        self.actuator.mouse_move(x0, y0)
        time.sleep(0.02)

        pt0 = CGPoint(float(x0), float(y0))
        down = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, pt0, kCGMouseButtonLeft)
        _cg.CGEventSetIntegerValueField(down, kCGMouseEventClickState, 1)
        self.actuator._post_and_release(down)
        time.sleep(0.01)

        for x, y in points[1:]:
            curr_pt = CGPoint(float(x), float(y))
            drag_ev = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDragged, curr_pt, kCGMouseButtonLeft)
            self.actuator._post_and_release(drag_ev)
            if step_delay_sec > 0:
                time.sleep(step_delay_sec)

        xn, yn = points[-1]
        ptn = CGPoint(float(xn), float(yn))
        up = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, ptn, kCGMouseButtonLeft)
        _cg.CGEventSetIntegerValueField(up, kCGMouseEventClickState, 1)
        self.actuator._post_and_release(up)
        time.sleep(0.02)

    def draw_svg_path(self, path_str: str, view_box=(0, 0, 1000, 1000), padding_pct=0.1):
        """Scales and centers any arbitrary SVG path string onto the canvas and draws it."""
        raw_strokes = parse_svg_path_to_waypoints(path_str, steps_per_curve=25)
        if not raw_strokes:
            print("No valid strokes found in path.")
            return

        # Calculate bounding box of raw strokes
        all_pts = [pt for stroke in raw_strokes for pt in stroke]
        min_x = min(p[0] for p in all_pts)
        max_x = max(p[0] for p in all_pts)
        min_y = min(p[1] for p in all_pts)
        max_y = max(p[1] for p in all_pts)

        raw_w = max_x - min_x or 1.0
        raw_h = max_y - min_y or 1.0

        # Available drawing area inside canvas
        target_w = self.canvas_w * (1.0 - 2 * padding_pct)
        target_h = self.canvas_h * (1.0 - 2 * padding_pct)

        # Uniform aspect ratio scaling
        scale = min(target_w / raw_w, target_h / raw_h)

        offset_x = self.canvas_x + (self.canvas_w - raw_w * scale) / 2.0 - min_x * scale
        offset_y = self.canvas_y + (self.canvas_h - raw_h * scale) / 2.0 - min_y * scale

        print(f"🚀 Drawing Dynamic SVG Path: {len(raw_strokes)} strokes, {len(all_pts)} waypoints...")
        for i, stroke in enumerate(raw_strokes):
            screen_stroke = [(p[0] * scale + offset_x, p[1] * scale + offset_y) for p in stroke]
            self.draw_stroke(screen_stroke, step_delay_sec=0.004)
        print("✅ Finished Dynamic Drawing!")

def main():
    # Example: Infinity Heart Monoline Path from SVG
    svg_path_file = os.path.abspath(os.path.join(os.path.dirname(__file__), 'gold_heart_infinity_logo.svg'))
    with open(svg_path_file, 'r') as f:
        content = f.read()

    match = re.search(r'<path\s+d="([^"]+)"', content)
    if not match:
        print("Could not find <path d=...> in SVG")
        return

    path_data = match.group(1)

    # Standard canvas bounds
    bounds = (136, 120, 1168, 680)
    painter = DynamicVectorPainter(*bounds)

    # Bring Chrome to front
    subprocess.run(["osascript", "-e", 'tell application "Google Chrome" to activate'])
    time.sleep(0.5)

    painter.draw_svg_path(path_data)

if __name__ == '__main__':
    main()
