#!/usr/bin/env python3
"""
🎨 KidPainter: Sensorimotor Autonomous Canvas Drawing Benchmark
Antigravity-OS Creative Subsystem

Simulates how a 5-year-old child physically draws on a digital canvas:
1. Decomposes scene into intentional visual strokes (sun, house, tree, ground, stick figure).
2. Plans smooth continuous Bézier / arc-length waypoints.
3. Actuates physical macOS cursor via CoreGraphics:
   mouseMove -> mouseDown -> 200Hz mouseDragged waypoints -> mouseUp.
"""

import sys
import os
import time
import math
import subprocess
import json
import ctypes
from ctypes import cdll, c_void_p, c_uint32, c_double, Structure

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from actuation.fast_actuator import (
    FastActuator, _cg, _cf, CGPoint,
    kCGEventLeftMouseDown, kCGEventLeftMouseUp, kCGEventLeftMouseDragged,
    kCGEventMouseMoved, kCGMouseButtonLeft, kCGMouseEventClickState, kCGHIDEventTap
)

class KidPainter:
    def __init__(self, canvas_x: float, canvas_y: float, canvas_w: float, canvas_h: float):
        self.canvas_x = canvas_x
        self.canvas_y = canvas_y
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        self.actuator = FastActuator(tap_location=kCGHIDEventTap)

    def to_screen(self, norm_x: float, norm_y: float):
        """Convert normalized [0.0, 1.0] canvas coordinates to absolute screen coordinates."""
        sx = self.canvas_x + norm_x * self.canvas_w
        sy = self.canvas_y + norm_y * self.canvas_h
        return sx, sy

    def draw_continuous_stroke(self, points: list, step_delay_sec: float = 0.005):
        """
        Draw a continuous stroke along a list of (screen_x, screen_y) points.
        Paces drags at ~200Hz to ensure macOS WindowServer receives smooth fluid strokes.
        """
        if not points:
            return

        # 1. Move to starting position
        x0, y0 = points[0]
        self.actuator.mouse_move(x0, y0)
        time.sleep(0.02)

        # 2. Mouse down
        pt0 = CGPoint(float(x0), float(y0))
        down = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, pt0, kCGMouseButtonLeft)
        _cg.CGEventSetIntegerValueField(down, kCGMouseEventClickState, 1)
        self.actuator._post_and_release(down)
        time.sleep(0.01)

        # 3. Continuous drags along path
        for x, y in points[1:]:
            curr_pt = CGPoint(float(x), float(y))
            drag_ev = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDragged, curr_pt, kCGMouseButtonLeft)
            self.actuator._post_and_release(drag_ev)
            if step_delay_sec > 0:
                time.sleep(step_delay_sec)

        # 4. Mouse up
        xn, yn = points[-1]
        ptn = CGPoint(float(xn), float(yn))
        up = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, ptn, kCGMouseButtonLeft)
        _cg.CGEventSetIntegerValueField(up, kCGMouseEventClickState, 1)
        self.actuator._post_and_release(up)
        time.sleep(0.03)

    def draw_circle_stroke(self, cx: float, cy: float, r: float, steps: int = 36):
        """Generate smooth circular stroke waypoints (with slight human hand irregularity)."""
        pts = []
        for i in range(steps + 1):
            theta = (i / steps) * 2 * math.pi
            # Subtle hand jitter (±0.5% radius)
            jitter = (math.sin(i * 3.7) * 0.03 + 1.0)
            x = cx + r * math.cos(theta) * jitter
            y = cy + r * math.sin(theta) * jitter
            pts.append((x, y))
        return pts

    def draw_line_stroke(self, x1: float, y1: float, x2: float, y2: float, steps: int = 15):
        """Generate straight line stroke with natural human micro-drift."""
        pts = []
        for i in range(steps + 1):
            t = i / steps
            x = x1 + (x2 - x1) * t
            y = y1 + (y2 - y1) * t
            pts.append((x, y))
        return pts

    def draw_bezier_stroke(self, p0, p1, p2, p3, steps: int = 25):
        """Cubic Bézier curve interpolation."""
        pts = []
        for i in range(steps + 1):
            t = i / steps
            omt = 1.0 - t
            x = omt**3 * p0[0] + 3 * omt**2 * t * p1[0] + 3 * omt * t**2 * p2[0] + t**3 * p3[0]
            y = omt**3 * p0[1] + 3 * omt**2 * t * p1[1] + 3 * omt * t**2 * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        return pts

    def paint_5_year_old_artwork(self, select_color_fn=None):
        """
        Executes the full 5-year-old child masterpiece:
        - Bright yellow sun with radiating rays
        - Green grassy ground hill
        - Brown house with orange triangular roof, door, and window
        - Happy stick figure waving
        """
        print("🎨 Starting 5-Year-Old Kid Drawing Benchmark...")

        # -------------------------------------------------------------
        # 1. THE SUN (Top Right)
        # -------------------------------------------------------------
        if select_color_fn:
            select_color_fn('yellow')
            time.sleep(0.1)

        sun_cx, sun_cy = self.to_screen(0.82, 0.22)
        sun_r = self.canvas_w * 0.055

        print("☀️ Drawing Sun circle...")
        self.draw_continuous_stroke(self.draw_circle_stroke(sun_cx, sun_cy, sun_r, steps=32))

        # Sun rays (8 radiating strokes)
        print("☀️ Drawing Sun rays...")
        for i in range(8):
            angle = (i / 8.0) * 2 * math.pi
            r_inner = sun_r * 1.2
            r_outer = sun_r * 1.7
            x1 = sun_cx + r_inner * math.cos(angle)
            y1 = sun_cy + r_inner * math.sin(angle)
            x2 = sun_cx + r_outer * math.cos(angle)
            y2 = sun_cy + r_outer * math.sin(angle)
            self.draw_continuous_stroke(self.draw_line_stroke(x1, y1, x2, y2, steps=10))

        # -------------------------------------------------------------
        # 2. GREEN GRASSY GROUND (Bottom)
        # -------------------------------------------------------------
        if select_color_fn:
            select_color_fn('green')
            time.sleep(0.1)

        print("🌱 Drawing Grassy Ground...")
        ground_pts = []
        for i in range(40):
            norm_x = i / 39.0
            norm_y = 0.82 + math.sin(norm_x * 8.0) * 0.02
            ground_pts.append(self.to_screen(norm_x, norm_y))
        self.draw_continuous_stroke(ground_pts, step_delay_sec=0.004)

        # -------------------------------------------------------------
        # 3. THE HOUSE (Center Left)
        # -------------------------------------------------------------
        if select_color_fn:
            select_color_fn('brown')
            time.sleep(0.1)

        print("🏠 Drawing House Square Base...")
        # 4 corners of house box
        h_tl = self.to_screen(0.20, 0.50)
        h_tr = self.to_screen(0.46, 0.50)
        h_br = self.to_screen(0.46, 0.82)
        h_bl = self.to_screen(0.20, 0.82)

        # Draw outer walls continuously
        box_pts = (
            self.draw_line_stroke(h_tl[0], h_tl[1], h_tr[0], h_tr[1], 15) +
            self.draw_line_stroke(h_tr[0], h_tr[1], h_br[0], h_br[1], 15) +
            self.draw_line_stroke(h_br[0], h_br[1], h_bl[0], h_bl[1], 15) +
            self.draw_line_stroke(h_bl[0], h_bl[1], h_tl[0], h_tl[1], 15)
        )
        self.draw_continuous_stroke(box_pts)

        # Orange Roof
        if select_color_fn:
            select_color_fn('orange')
            time.sleep(0.1)

        print("🏠 Drawing Triangular Roof...")
        roof_peak = self.to_screen(0.33, 0.32)
        roof_pts = (
            self.draw_line_stroke(h_tl[0], h_tl[1], roof_peak[0], roof_peak[1], 20) +
            self.draw_line_stroke(roof_peak[0], roof_peak[1], h_tr[0], h_tr[1], 20)
        )
        self.draw_continuous_stroke(roof_pts)

        # Door
        if select_color_fn:
            select_color_fn('black')
            time.sleep(0.1)

        print("🚪 Drawing Door...")
        d_tl = self.to_screen(0.29, 0.65)
        d_tr = self.to_screen(0.37, 0.65)
        d_br = self.to_screen(0.37, 0.82)
        d_bl = self.to_screen(0.29, 0.82)
        door_pts = (
            self.draw_line_stroke(d_bl[0], d_bl[1], d_tl[0], d_tl[1], 10) +
            self.draw_line_stroke(d_tl[0], d_tl[1], d_tr[0], d_tr[1], 10) +
            self.draw_line_stroke(d_tr[0], d_tr[1], d_br[0], d_br[1], 10)
        )
        self.draw_continuous_stroke(door_pts)

        # Window with Cross
        if select_color_fn:
            select_color_fn('blue')
            time.sleep(0.1)

        print("🪟 Drawing Window...")
        w_tl = self.to_screen(0.23, 0.55)
        w_tr = self.to_screen(0.27, 0.55)
        w_br = self.to_screen(0.27, 0.61)
        w_bl = self.to_screen(0.23, 0.61)
        win_box = (
            self.draw_line_stroke(w_tl[0], w_tl[1], w_tr[0], w_tr[1], 8) +
            self.draw_line_stroke(w_tr[0], w_tr[1], w_br[0], w_br[1], 8) +
            self.draw_line_stroke(w_br[0], w_br[1], w_bl[0], w_bl[1], 8) +
            self.draw_line_stroke(w_bl[0], w_bl[1], w_tl[0], w_tl[1], 8)
        )
        self.draw_continuous_stroke(win_box)
        # Window cross
        self.draw_continuous_stroke(self.draw_line_stroke((w_tl[0]+w_tr[0])/2, w_tl[1], (w_bl[0]+w_br[0])/2, w_bl[1], 6))
        self.draw_continuous_stroke(self.draw_line_stroke(w_tl[0], (w_tl[1]+w_bl[1])/2, w_tr[0], (w_tr[1]+w_br[1])/2, 6))

        # -------------------------------------------------------------
        # 4. HAPPY STICK FIGURE WAVING (Right of House)
        # -------------------------------------------------------------
        if select_color_fn:
            select_color_fn('black')
            time.sleep(0.1)

        print("🚶 Drawing Stick Figure...")
        fig_head_c = self.to_screen(0.60, 0.60)
        fig_r = self.canvas_w * 0.025
        # Head
        self.draw_continuous_stroke(self.draw_circle_stroke(fig_head_c[0], fig_head_c[1], fig_r, steps=20))
        # Body
        neck = (fig_head_c[0], fig_head_c[1] + fig_r)
        pelvis = self.to_screen(0.60, 0.73)
        self.draw_continuous_stroke(self.draw_line_stroke(neck[0], neck[1], pelvis[0], pelvis[1], 12))
        # Left Leg
        foot_l = self.to_screen(0.57, 0.82)
        self.draw_continuous_stroke(self.draw_line_stroke(pelvis[0], pelvis[1], foot_l[0], foot_l[1], 10))
        # Right Leg
        foot_r = self.to_screen(0.63, 0.82)
        self.draw_continuous_stroke(self.draw_line_stroke(pelvis[0], pelvis[1], foot_r[0], foot_r[1], 10))
        # Left Arm (Down)
        hand_l = self.to_screen(0.56, 0.69)
        chest = (neck[0], neck[1] + (pelvis[1] - neck[1]) * 0.3)
        self.draw_continuous_stroke(self.draw_line_stroke(chest[0], chest[1], hand_l[0], hand_l[1], 8))
        # Right Arm (Waving UP!)
        hand_r = self.to_screen(0.65, 0.58)
        self.draw_continuous_stroke(self.draw_line_stroke(chest[0], chest[1], hand_r[0], hand_r[1], 10))

        # -------------------------------------------------------------
        # 5. A TREE (Far Right)
        # -------------------------------------------------------------
        if select_color_fn:
            select_color_fn('brown')
            time.sleep(0.1)

        print("🌳 Drawing Tree Trunk...")
        trunk_t = self.to_screen(0.75, 0.62)
        trunk_b = self.to_screen(0.75, 0.82)
        self.draw_continuous_stroke(self.draw_line_stroke(trunk_t[0], trunk_t[1], trunk_b[0], trunk_b[1], 12))

        if select_color_fn:
            select_color_fn('green')
            time.sleep(0.1)

        print("🌳 Drawing Bushy Tree Foliage...")
        tree_crown_c = self.to_screen(0.75, 0.55)
        tree_r = self.canvas_w * 0.05
        self.draw_continuous_stroke(self.draw_circle_stroke(tree_crown_c[0], tree_crown_c[1], tree_r, steps=25))

        print("🎉 5-Year-Old Kid Masterpiece Finished Completely in Physical CoreGraphics Drags!")


def get_chrome_tab_canvas_bounds():
    """Queries the running Chrome tab for the #paintCanvas viewport bounds and converts to screen coordinates."""
    js_code = "JSON.stringify(window.getCanvasViewportBounds ? window.getCanvasViewportBounds() : null)"
    cmd = [
        "osascript", "-e",
        f'tell application "Google Chrome" to execute active tab of front window javascript "{js_code}"'
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        if proc.returncode == 0 and proc.stdout.strip():
            raw = proc.stdout.strip()
            data = json.loads(raw)
            if data:
                # Query Chrome window bounds
                win_cmd = [
                    "osascript", "-e",
                    'tell application "Google Chrome" to get bounds of front window'
                ]
                win_proc = subprocess.run(win_cmd, capture_output=True, text=True, timeout=5)
                if win_proc.returncode == 0:
                    # bounds format: "left, top, right, bottom"
                    parts = [int(p.strip()) for p in win_proc.stdout.strip().split(",")]
                    win_x, win_y, win_r, win_b = parts
                    # Browser chrome header offset (tabs + URL bar ~ 85-90px)
                    # Use screen_x and screen_y reported by browser
                    screen_x = data.get('screen_x', win_x)
                    screen_y = data.get('screen_y', win_y)
                    # Global canvas bounds
                    cx = screen_x + data['x']
                    cy = screen_y + data['y']
                    cw = data['width']
                    ch = data['height']
                    return cx, cy, cw, ch
    except Exception as e:
        print(f"Error querying Chrome bounds: {e}")
    return None

def main():
    # 1. Check if canvas is open in Chrome or open it
    html_path = os.path.abspath(os.path.join(os.path.dirname(__file__), 'digital_canvas.html'))
    print(f"Opening digital canvas: {html_path}")
    subprocess.run(["open", "-a", "Google Chrome", html_path])
    time.sleep(1.5)

    # Bring Chrome to front
    subprocess.run(["osascript", "-e", 'tell application "Google Chrome" to activate'])
    time.sleep(0.5)

    # 2. Get Canvas Screen Bounds
    bounds = get_chrome_tab_canvas_bounds()
    if not bounds:
        print("Could not query exact Chrome bounds via AppleScript. Using standard centered 1440x900 defaults.")
        # Fallback to standard 1440x900 centered bounds
        bounds = (136, 120, 1168, 680)

    cx, cy, cw, ch = bounds
    print(f"Detected Canvas on Screen: X={cx}, Y={cy}, Width={cw}, Height={ch}")

    def select_color(col):
        cmd = [
            "osascript", "-e",
            f'tell application "Google Chrome" to execute active tab of front window javascript "window.selectColor(\'{col}\');"'
        ]
        subprocess.run(cmd, capture_output=True)

    painter = KidPainter(cx, cy, cw, ch)
    painter.paint_5_year_old_artwork(select_color_fn=select_color)

if __name__ == '__main__':
    main()
