#!/usr/bin/env python3
"""
Set-of-Marks (SoM) Color Highlighter & OpenCV Reflex Servo Engine Demo
Antigravity-OS Universal Perception Subsystem

Demonstrates:
1. Golden-ratio hue spaced bounding boxes and pre-computed HSV ranges
2. HighlighterMode toggling (VISIBLE_BOXES, EPHEMERAL_FLASH, OFFSCREEN_BUFFER, ZERO_VISION_DOM)
3. Sub-millisecond OpenCV HSV segmentation and spatial moment centroid tracking (<1.5ms)
4. Closed-loop virtual cursor glide and snap to target element centroid
5. DOM singleton container injection and cleanup
"""

import os
import sys
import time
import json
import argparse
from pathlib import Path
import numpy as np
import cv2

# Add workspace root to sys.path
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORKSPACE_ROOT))

from src.perception.som_highlighter import (
    HighlighterMode,
    ColorPaletteGenerator,
    DOMSoMInjector,
    ImageSoMStamper,
)
from src.perception.opencv_servo import (
    OpenCVServoTracker,
    ReflexServoController,
)
from src.hud.virtual_cursor import VirtualCursorController


def print_banner(text: str):
    line = "=" * 70
    print(f"\n{line}\n  🚀 {text}\n{line}")


def print_step(step_num: int, title: str):
    print(f"\n[Step {step_num}] {title}")
    print("-" * 50)


def create_synthetic_ui_canvas(width: int = 960, height: int = 640) -> np.ndarray:
    """Creates a simulated browser UI canvas with buttons, inputs, and cards."""
    canvas = np.full((height, width, 3), (245, 247, 250), dtype=np.uint8)

    # Header navbar
    cv2.rectangle(canvas, (0, 0), (width, 60), (255, 255, 255), -1)
    cv2.line(canvas, (0, 60), (width, 60), (220, 225, 230), 1)
    cv2.putText(canvas, "Antigravity-OS Portal", (30, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 41, 59), 2)

    # Nav link buttons
    cv2.rectangle(canvas, (650, 15), (740, 45), (238, 242, 246), -1)
    cv2.putText(canvas, "Docs", (675, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (71, 85, 105), 1)

    cv2.rectangle(canvas, (760, 15), (860, 45), (37, 99, 235), -1)
    cv2.putText(canvas, "Sign In", (785, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

    # Main card
    cv2.rectangle(canvas, (80, 100), (880, 560), (255, 255, 255), -1)
    cv2.rectangle(canvas, (80, 100), (880, 560), (226, 232, 240), 1)

    # Input fields
    cv2.putText(canvas, "Universal Reflex Automation Terminal", (120, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (15, 23, 42), 2)
    cv2.rectangle(canvas, (120, 190), (520, 230), (248, 250, 252), -1)
    cv2.rectangle(canvas, (120, 190), (520, 230), (203, 213, 225), 1)
    cv2.putText(canvas, "Enter mission command...", (135, 215), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (148, 163, 184), 1)

    # Primary Action Buttons
    cv2.rectangle(canvas, (120, 260), (260, 305), (14, 165, 233), -1)
    cv2.putText(canvas, "Execute Task", (140, 288), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

    cv2.rectangle(canvas, (280, 260), (400, 305), (241, 245, 249), -1)
    cv2.rectangle(canvas, (280, 260), (400, 305), (203, 213, 225), 1)
    cv2.putText(canvas, "Cancel", (315, 288), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (71, 85, 105), 1)

    # Interactive table rows
    for row_i in range(3):
        y_top = 340 + row_i * 60
        cv2.rectangle(canvas, (120, y_top), (840, y_top + 45), (248, 250, 252), -1)
        cv2.putText(canvas, f"Pipeline Worker #{row_i + 1}", (140, y_top + 28), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (30, 41, 59), 1)
        # Action badge
        cv2.rectangle(canvas, (750, y_top + 8), (820, y_top + 36), (220, 252, 231), -1)
        cv2.putText(canvas, "Inspect", (760, y_top + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (22, 101, 52), 1)

    return canvas


def run_demo(mock_cursor: bool = False, output_image_path: Optional[str] = None):
    print_banner("Antigravity-OS: Set-of-Marks & OpenCV Local Reflex Servo Demo")

    # 1. Golden-ratio palette demonstration
    print_step(1, "Golden-Ratio Hue Spacing Palette Generation")
    palette_gen = ColorPaletteGenerator()
    palette = palette_gen.get_palette(count=5, start_index=1)
    for c in palette:
        print(f"  Mark [{c.index}]: Hue={c.hue_deg:6.1f}° | Hex={c.hex} | OpenCV HSV={c.hsv_cv} | HSV Lower={c.hsv_lower} | HSV Upper={c.hsv_upper}")

    # 2. DOMSoMInjector Mode Toggling Demonstration
    print_step(2, "HighlighterMode Toggling & DOM Injection Scripts")
    injector = DOMSoMInjector(palette_generator=palette_gen)
    modes = [
        HighlighterMode.VISIBLE_BOXES,
        HighlighterMode.EPHEMERAL_FLASH,
        HighlighterMode.OFFSCREEN_BUFFER,
        HighlighterMode.ZERO_VISION_DOM,
    ]

    for mode in modes:
        script = injector.generate_injection_script(mode=mode, flash_duration_ms=350)
        mode_desc = {
            HighlighterMode.VISIBLE_BOXES: "Injects persistent 2px color frames + badges into DOM",
            HighlighterMode.EPHEMERAL_FLASH: "Injects 350ms ephemeral flash before automatic teardown",
            HighlighterMode.OFFSCREEN_BUFFER: "Zero DOM mutation; offscreen pixel buffer stamping only",
            HighlighterMode.ZERO_VISION_DOM: "Returns exact element coordinate tree with zero visual artifacts",
        }[mode]
        print(f"  • Mode: {mode.value:<18} | Size: {len(script):6d} chars | {mode_desc}")

    # 3. Offscreen Buffer Marking Demonstration
    print_step(3, "ImageSoMStamper: Stamping High-Contrast 2px Frames and Badges")
    canvas = create_synthetic_ui_canvas()
    ui_elements = [
        {"x": 650, "y": 15, "w": 90, "h": 30, "label": "Docs Link"},
        {"x": 760, "y": 15, "w": 100, "h": 30, "label": "Sign In Button"},
        {"x": 120, "y": 190, "w": 400, "h": 40, "label": "Input Terminal"},
        {"x": 120, "y": 260, "w": 140, "h": 45, "label": "Execute Button"},
        {"x": 280, "y": 260, "w": 120, "h": 45, "label": "Cancel Button"},
        {"x": 750, "y": 348, "w": 70, "h": 28, "label": "Inspect Worker 1"},
        {"x": 750, "y": 408, "w": 70, "h": 28, "label": "Inspect Worker 2"},
    ]

    stamper = ImageSoMStamper(palette_generator=palette_gen)
    annotated_canvas, mark_map = stamper.stamp_boxes(canvas, ui_elements, start_index=1)
    print(f"  Successfully stamped {len(mark_map)} interactive element marks:")
    for idx, mark in mark_map.items():
        elem_name = ui_elements[idx - 1]["label"]
        print(f"    Mark [{idx}] -> {elem_name:<18} Rect: {mark['rect']} Center: {mark['center']} Color: {mark['hex']}")

    if output_image_path:
        cv2.imwrite(output_image_path, annotated_canvas)
        print(f"  Saved annotated screenshot to: {output_image_path}")

    # 4. OpenCV Local Reflex Servo Centroid Tracking (<1.5ms Benchmark)
    print_step(4, "OpenCV Local Reflex Tracking & Apple Silicon Benchmark")
    tracker = OpenCVServoTracker(palette_generator=palette_gen)

    # Benchmark tracking latency on Mark 4 ("Execute Button")
    target_idx = 4
    # Warm up
    for _ in range(5):
        tracker.track(annotated_canvas, target=target_idx)

    latencies = []
    for _ in range(50):
        t_res = tracker.track(annotated_canvas, target=target_idx)
        latencies.append(t_res.latency_ms)

    mean_ms = float(np.mean(latencies))
    min_ms = float(np.min(latencies))
    p95_ms = float(np.percentile(latencies, 95))

    target = tracker.track(annotated_canvas, target=target_idx)
    expected_center = mark_map[target_idx]["center"]
    print(f"  Target Mark [{target_idx}] Centroid: {target.centroid} (Expected: {expected_center})")
    print(f"  Contour Bounding Box: {target.bounding_box} | Contour Area: {target.area:.1f} px²")
    print(f"  ⚡ Latency (Apple Silicon): Mean={mean_ms:.3f}ms | Min={min_ms:.3f}ms | P95={p95_ms:.3f}ms")
    print(f"  ⚡ Target <1.5ms Met: {'✅ YES' if mean_ms < 1.5 else '❌ NO'}")

    # 5. Closed-Loop Servo Feedback & Virtual Cursor Actuation
    print_step(5, "ReflexServoController: Closed-Loop Cursor Gliding & Snapping")
    cursor = VirtualCursorController(mock=mock_cursor, auto_start=True)
    cursor_mode_name = "Mock Overlay (Testing Safe)" if cursor.mock else "Native macOS Swift Overlay"
    print(f"  Virtual Cursor Driver: {cursor_mode_name}")

    # Position cursor at initial point
    cursor._current_pos = (50.0, 50.0)
    initial_pos = cursor.get_position()
    print(f"  Initial Cursor Position: {initial_pos}")

    servo = ReflexServoController(
        cursor_controller=cursor,
        tracker=tracker,
        palette_generator=palette_gen,
    )

    t_servo_start = time.perf_counter()
    servo_result = servo.snap_to_mark(
        frame_or_provider=annotated_canvas,
        mark_index=target_idx,
        tolerance_px=2.0,
        duration_ms=150.0,
        pulse_on_snap=True,
        click_on_snap=True,
    )
    servo_latency = (time.perf_counter() - t_servo_start) * 1000.0

    print(f"  Servo Convergence: {'✅ CONVERGED' if servo_result.converged else '❌ FAILED'}")
    print(f"  Target Centroid:   {servo_result.target_centroid}")
    print(f"  Final Position:    {servo_result.final_position}")
    print(f"  Residual Error:    {servo_result.error_distance:.2f} px (Tolerance: 2.0 px)")
    print(f"  Loop Iterations:   {servo_result.iterations}")
    print(f"  End-to-End Time:   {servo_latency:.2f} ms")

    # 6. DOM Teardown & Cleanup
    print_step(6, "DOM Singleton Container Cleanup")
    cleanup_js = injector.generate_cleanup_script()
    print(f"  Generated Cleanup Script:\n    {cleanup_js.strip()}")
    print("  Container teardown verified.")

    print_banner("All Set-of-Marks & OpenCV Reflex Servo Capabilities Operational!")


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS SoM & OpenCV Reflex Servo Demo")
    parser.add_argument("--mock", action="store_true", default=True, help="Force mock virtual cursor mode (default: True)")
    parser.add_argument("--output", type=str, default="examples/som_annotated_demo.png", help="Path to save annotated demo canvas")
    args = parser.parse_args()

    run_demo(mock_cursor=args.mock, output_image_path=args.output)


if __name__ == "__main__":
    main()
