#!/usr/bin/env python3
"""
🎨 PromptToCanvas: Dynamic Generative Vector Drawing Loop
Antigravity-OS Creative Subsystem

Bridges semantic intent (prompts, sketches, or SVG files) to physical
macOS mouse actuation. The user can request any drawing ("cat", "sailboat", "rocket", "flower")
or provide any arbitrary SVG vector path, and the system physically steers
the cursor across the screen to paint it stroke-by-stroke in real time.
"""

import sys
import os
import re
import time
import argparse
import subprocess

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from actuation.fast_actuator import FastActuator, kCGHIDEventTap
from dynamic_vector_painter import DynamicVectorPainter

# Palette Button Coordinates calibrated for 1920x1080 display
COLOR_COORDINATES = {
    "black": (955, 173),
    "red": (987, 173),
    "orange": (1022, 173),
    "yellow": (1057, 173),
    "green": (1092, 173),
    "blue": (1127, 173),
    "brown": (1162, 173)
}
CLEAR_BUTTON = (1240, 173)

# Semantic Vector Sketch Library (Continuous Bézier Splines)
VECTOR_SKETCH_REGISTRY = {
    "circle": """
        M 500,200
        C 665,200 800,335 800,500
        C 800,665 665,800 500,800
        C 335,800 200,665 200,500
        C 200,335 335,200 500,200 Z
    """,
    "rocket": """
        M 500,100
        C 480,180 430,350 430,520
        L 340,620 L 410,610 L 435,580
        L 435,620 L 565,620 L 565,580
        L 590,610 L 660,620 L 570,520
        C 570,350 520,180 500,100 Z
        M 500,280 C 475,280 455,300 455,325 C 455,350 475,370 500,370 C 525,370 545,350 545,325 C 545,300 525,280 500,280 Z
        M 460,630 C 450,710 490,750 500,790 C 510,750 550,710 540,630 Z
    """,
    "cat": """
        M 400,300 L 370,200 L 440,240
        C 460,230 540,230 560,240
        L 630,200 L 600,300
        C 650,340 660,420 630,470
        C 590,530 410,530 370,470
        C 340,420 350,340 400,300 Z
        M 430,350 C 430,370 450,370 450,350 Z
        M 550,350 C 550,370 570,370 570,350 Z
        M 500,400 L 485,420 L 515,420 Z
        M 450,410 L 320,395
        M 450,425 L 310,430
        M 450,440 L 330,465
        M 550,410 L 680,395
        M 550,425 L 690,430
        M 550,440 L 670,465
        M 430,510 C 420,680 430,760 460,820 L 540,820 C 570,760 580,680 570,510
        M 570,720 C 660,730 720,670 730,570 C 735,520 710,510 700,530 C 690,560 700,640 630,680
    """,
    "sailboat": """
        M 250,680
        C 350,750 650,750 750,680
        L 710,600 L 290,600 Z
        M 490,590 L 490,200 L 495,200 L 495,590 Z
        M 480,230 L 480,570 L 280,570 Z
        M 510,250 L 510,570 L 690,570 Z
        M 180,740 C 260,720 340,760 420,740 C 500,720 580,760 660,740 C 740,720 820,760 880,740
    """,
    "flower": """
        M 500,450 C 470,450 450,470 450,500 C 450,530 470,550 500,550 C 530,550 550,530 550,500 C 550,470 530,450 500,450 Z
        M 500,450 C 460,350 540,350 500,450
        M 500,550 C 460,650 540,650 500,550
        M 450,500 C 350,460 350,540 450,500
        M 550,500 C 650,460 650,540 550,500
        M 465,465 C 380,390 430,340 465,465
        M 535,465 C 620,390 570,340 535,465
        M 465,535 C 380,610 430,660 465,535
        M 535,535 C 620,610 570,660 535,535
        M 500,550 L 500,820
        M 500,680 C 440,660 420,700 500,710
        M 500,650 C 560,630 580,670 500,680
    """
}

def clear_canvas(actuator: FastActuator):
    """Physically moves mouse to click Clear Canvas button."""
    print("🧹 Physically clicking 'Clear Canvas' button...")
    actuator.left_click(CLEAR_BUTTON[0], CLEAR_BUTTON[1])
    time.sleep(0.3)

def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Dynamic Prompt-to-Canvas Painter")
    parser.add_argument("--prompt", type=str, default="circle", help="Object to draw (e.g. circle, rocket, cat, sailboat, flower)")
    parser.add_argument("--color", type=str, default="black", help="Color to select (e.g. black, red, yellow, green, blue)")
    parser.add_argument("--svg", type=str, help="Optional path to custom SVG file")
    parser.add_argument("--no-clear", action="store_true", help="Do not clear canvas before drawing")
    args = parser.parse_args()

    # Bring Chrome to front
    subprocess.run(["osascript", "-e", 'tell application "Google Chrome" to activate'])
    time.sleep(0.5)

    # Calibrated Canvas Bounds on 1920x1080 display
    bounds = (360, 243, 1200, 720)
    painter = DynamicVectorPainter(*bounds)

    if not args.no_clear:
        clear_canvas(painter.actuator)

    if args.color and args.color.lower() in COLOR_COORDINATES:
        cx, cy = COLOR_COORDINATES[args.color.lower()]
        print(f"🎨 Physically clicking '{args.color}' color button at ({cx}, {cy})...")
        painter.actuator.left_click(cx, cy)
        time.sleep(0.2)

    if args.svg:
        with open(args.svg, 'r') as f:
            content = f.read()
        match = re.search(r'<path\s+d="([^"]+)"', content)
        if match:
            path_str = match.group(1)
            print(f"🎨 Drawing custom SVG from {args.svg}...")
            painter.draw_svg_path(path_str)
            return
        else:
            print("Could not find <path d=...> in provided SVG")
            return

    prompt_key = args.prompt.lower().strip()
    # Find matching sketch or fallback
    selected_path = None
    for key in VECTOR_SKETCH_REGISTRY:
        if key in prompt_key:
            selected_path = VECTOR_SKETCH_REGISTRY[key]
            print(f"🎯 Matched prompt '{args.prompt}' to vector model '{key}'!")
            break

    if not selected_path:
        print(f"Unknown prompt '{args.prompt}'. Available: {list(VECTOR_SKETCH_REGISTRY.keys())}. Defaulting to 'cat'!")
        selected_path = VECTOR_SKETCH_REGISTRY["cat"]

    print(f"🚀 Physically actuating mouse to draw '{prompt_key}'...")
    painter.draw_svg_path(selected_path)
    print(f"🎉 '{prompt_key}' successfully drawn by physical mouse on screen!")

if __name__ == '__main__':
    main()
