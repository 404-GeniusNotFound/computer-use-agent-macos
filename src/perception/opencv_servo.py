#!/usr/bin/env python3
"""
OpenCV Local Reflex Servo Engine
Antigravity-OS Universal Perception Subsystem

Provides:
1. OpenCVServoTracker: Converts frames to HSV, thresholds with cv2.inRange,
   finds contours with cv2.findContours, and computes exact centroid (M10/M00, M01/M00)
   via cv2.moments in <1.5ms on Apple Silicon.
2. ReflexServoController: Provides closed-loop servo feedback to VirtualCursorController.glide_to(cx, cy)
   to snap virtual cursor to target centroid.
"""

import os
import sys
import time
import json
import math
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional, Union, Any, Callable

import numpy as np
from PIL import Image

try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

from src.perception.som_highlighter import (
    HighlighterMode,
    ColorPaletteGenerator,
    MarkColor,
    DOMSoMInjector,
    ImageSoMStamper,
)
from src.hud.virtual_cursor import VirtualCursorController

logger = logging.getLogger("OpenCVServo")


@dataclass
class ServoTarget:
    """Represents a tracked visual target with centroid, bounds, and latency metrics."""
    found: bool
    mark_index: Optional[int] = None
    centroid: Optional[Tuple[float, float]] = None    # (cx, cy) sub-pixel precision
    area: float = 0.0
    bounding_box: Optional[Tuple[int, int, int, int]] = None  # (x, y, w, h)
    latency_ms: float = 0.0
    confidence: float = 0.0
    contour: Optional[np.ndarray] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "found": self.found,
            "mark_index": self.mark_index,
            "centroid": list(self.centroid) if self.centroid else None,
            "area": float(self.area),
            "bounding_box": list(self.bounding_box) if self.bounding_box else None,
            "latency_ms": float(self.latency_ms),
            "confidence": float(self.confidence),
        }


@dataclass
class ServoResult:
    """Result of closed-loop servo positioning loop."""
    converged: bool
    target_centroid: Optional[Tuple[float, float]]
    final_position: Tuple[float, float]
    error_distance: float
    iterations: int
    total_latency_ms: float
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "converged": self.converged,
            "target_centroid": list(self.target_centroid) if self.target_centroid else None,
            "final_position": list(self.final_position),
            "error_distance": float(self.error_distance),
            "iterations": self.iterations,
            "total_latency_ms": float(self.total_latency_ms),
            "details": self.details,
        }


class OpenCVServoTracker:
    """
    Real-time visual tracking engine utilizing OpenCV HSV thresholding, contour extraction,
    and spatial moments (M10/M00, M01/M00) for sub-1.5ms centroid computation on Apple Silicon.
    """

    def __init__(
        self,
        palette_generator: Optional[ColorPaletteGenerator] = None,
        min_contour_area: float = 8.0,
        max_contour_area_ratio: float = 0.95,
    ):
        if not _HAS_CV2:
            raise RuntimeError("OpenCV (cv2) is required for OpenCVServoTracker")
        self.palette = palette_generator or ColorPaletteGenerator()
        self.min_contour_area = float(min_contour_area)
        self.max_contour_area_ratio = float(max_contour_area_ratio)

    def track(
        self,
        frame: Union[np.ndarray, Image.Image],
        target: Union[int, MarkColor, Tuple[Tuple[int, int, int], Tuple[int, int, int]]],
        roi: Optional[Tuple[int, int, int, int]] = None,
        is_bgr: bool = True,
    ) -> ServoTarget:
        """
        Locates target mark color in frame using HSV color segmentation and spatial moments.
        Executes in <1.5ms on Apple Silicon M-series hardware.

        Args:
            frame: Input frame (OpenCV numpy array BGR/RGB or PIL Image)
            target: Mark index (int), MarkColor object, or ((h_low, s_low, v_low), (h_high, s_high, v_high))
            roi: Optional region of interest (x, y, w, h) to accelerate processing
            is_bgr: True if numpy array is BGR, False if RGB

        Returns:
            ServoTarget containing exact centroid (M10/M00, M01/M00) and timing
        """
        t0 = time.perf_counter()

        # Convert PIL to numpy if needed
        if isinstance(frame, Image.Image):
            frame_np = np.array(frame)
            is_bgr = False
        elif isinstance(frame, np.ndarray):
            frame_np = frame
        else:
            raise TypeError("Frame must be numpy.ndarray or PIL.Image")

        # Resolve target MarkColor
        mark_idx: Optional[int] = None
        if isinstance(target, int):
            mark_idx = target
            color_obj = self.palette.get_color(target)
            ranges = color_obj.hsv_ranges
        elif isinstance(target, MarkColor):
            mark_idx = target.index
            ranges = target.hsv_ranges
        elif isinstance(target, (tuple, list)) and len(target) == 2:
            ranges = [(target[0], target[1])]
        else:
            raise ValueError("Invalid target format")

        h_img, w_img = frame_np.shape[:2]
        total_area = float(w_img * h_img)

        # Region of Interest (ROI) slicing for microsecond latency
        rx, ry = 0, 0
        if roi is not None:
            rx, ry, rw, rh = roi
            rx = max(0, min(rx, w_img - 1))
            ry = max(0, min(ry, h_img - 1))
            rw = max(1, min(rw, w_img - rx))
            rh = max(1, min(rh, h_img - ry))
            sub_frame = frame_np[ry : ry + rh, rx : rx + rw]
        else:
            sub_frame = frame_np

        if sub_frame.size == 0:
            elapsed = (time.perf_counter() - t0) * 1000.0
            return ServoTarget(found=False, mark_index=mark_idx, latency_ms=elapsed)

        # 1. Convert frame to HSV
        if len(sub_frame.shape) == 2:
            sub_bgr = cv2.cvtColor(sub_frame, cv2.COLOR_GRAY2BGR)
            hsv = cv2.cvtColor(sub_bgr, cv2.COLOR_BGR2HSV)
        elif is_bgr:
            hsv = cv2.cvtColor(sub_frame, cv2.COLOR_BGR2HSV)
        else:
            hsv = cv2.cvtColor(sub_frame, cv2.COLOR_RGB2HSV)

        # 2. Threshold with cv2.inRange (handling hue wraparound)
        mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
        for lower_b, upper_b in ranges:
            sub_mask = cv2.inRange(
                hsv,
                np.array(lower_b, dtype=np.uint8),
                np.array(upper_b, dtype=np.uint8),
            )
            mask = cv2.bitwise_or(mask, sub_mask)

        # 3. Find contours
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if not contours:
            elapsed = (time.perf_counter() - t0) * 1000.0
            return ServoTarget(found=False, mark_index=mark_idx, latency_ms=elapsed)

        # 4. Filter contours and identify primary target
        valid_contours = []
        max_area_limit = total_area * self.max_contour_area_ratio

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area >= self.min_contour_area and area <= max_area_limit:
                valid_contours.append((cnt, area))

        if not valid_contours:
            elapsed = (time.perf_counter() - t0) * 1000.0
            return ServoTarget(found=False, mark_index=mark_idx, latency_ms=elapsed)

        # Select largest matching contour
        valid_contours.sort(key=lambda x: x[1], reverse=True)
        best_cnt, best_area = valid_contours[0]

        # 5. Compute exact centroid via cv2.moments (M10/M00, M01/M00)
        M = cv2.moments(best_cnt)
        if M["m00"] <= 0:
            elapsed = (time.perf_counter() - t0) * 1000.0
            return ServoTarget(found=False, mark_index=mark_idx, latency_ms=elapsed)

        local_cx = float(M["m10"] / M["m00"])
        local_cy = float(M["m01"] / M["m00"])

        global_cx = local_cx + float(rx)
        global_cy = local_cy + float(ry)

        bx, by, bw, bh = cv2.boundingRect(best_cnt)
        global_bbox = (bx + rx, by + ry, bw, bh)

        elapsed = (time.perf_counter() - t0) * 1000.0
        confidence = min(1.0, best_area / max(1.0, float(bw * bh)))

        return ServoTarget(
            found=True,
            mark_index=mark_idx,
            centroid=(global_cx, global_cy),
            area=float(best_area),
            bounding_box=global_bbox,
            latency_ms=elapsed,
            confidence=confidence,
            contour=best_cnt,
        )


class ReflexServoController:
    """
    Closed-loop reflex servo feedback controller.
    Couples OpenCVServoTracker visual perception with VirtualCursorController.glide_to(cx, cy)
    to snap the virtual reticle to target element centroids with closed-loop verification.
    """

    def __init__(
        self,
        cursor_controller: Optional[VirtualCursorController] = None,
        tracker: Optional[OpenCVServoTracker] = None,
        palette_generator: Optional[ColorPaletteGenerator] = None,
    ):
        self.cursor = cursor_controller or VirtualCursorController.get_instance()
        self.tracker = tracker or OpenCVServoTracker(palette_generator=palette_generator)
        self.palette = self.tracker.palette

    def snap_to_mark(
        self,
        frame_or_provider: Union[np.ndarray, Image.Image, Callable[[], Union[np.ndarray, Image.Image]]],
        mark_index: int,
        tolerance_px: float = 2.0,
        max_iterations: int = 3,
        duration_ms: float = 120.0,
        pulse_on_snap: bool = True,
        click_on_snap: bool = False,
        roi: Optional[Tuple[int, int, int, int]] = None,
    ) -> ServoResult:
        """
        Executes closed-loop visual servo loop:
        1. Tracks centroid (cx, cy) in current visual frame
        2. Computes error vector (dx, dy) relative to current cursor position
        3. Glides virtual reticle to target centroid
        4. Re-evaluates position in closed loop until error <= tolerance_px or iterations exhausted
        """
        t_start = time.perf_counter()
        is_dynamic = callable(frame_or_provider)

        current_roi = roi
        final_target: Optional[ServoTarget] = None
        iterations = 0
        error_dist = float("inf")

        for i in range(max_iterations):
            iterations += 1

            # Fetch fresh frame if provider is dynamic, else reuse static frame
            if is_dynamic:
                current_frame = frame_or_provider()
            else:
                current_frame = frame_or_provider

            target = self.tracker.track(
                current_frame,
                target=mark_index,
                roi=current_roi,
            )

            if not target.found or target.centroid is None:
                total_latency = (time.perf_counter() - t_start) * 1000.0
                return ServoResult(
                    converged=False,
                    target_centroid=None,
                    final_position=self.cursor.get_position(),
                    error_distance=error_dist,
                    iterations=iterations,
                    total_latency_ms=total_latency,
                    details={"error": f"Target mark [{mark_index}] not found in frame"},
                )

            final_target = target
            cx, cy = target.centroid

            # Narrow search ROI around discovered centroid for subsequent iterations
            if current_roi is None:
                roi_pad = 80
                current_roi = (
                    max(0, int(cx - roi_pad)),
                    max(0, int(cy - roi_pad)),
                    int(roi_pad * 2),
                    int(roi_pad * 2),
                )

            # Compute error relative to current cursor position
            cur_x, cur_y = self.cursor.get_position()
            dx = cx - cur_x
            dy = cy - cur_y
            error_dist = math.hypot(dx, dy)

            # Check convergence threshold
            if error_dist <= tolerance_px:
                break

            # Actuate minimum-jerk glide
            step_duration = duration_ms if i == 0 else max(40.0, duration_ms * 0.5)
            self.cursor.glide_to(cx, cy, duration_ms=step_duration, wait=True)
            cur_x, cur_y = self.cursor.get_position()
            error_dist = math.hypot(cx - cur_x, cy - cur_y)

            # If frame is static, reticle position was updated directly by glide_to
            if not is_dynamic:
                break

        # Trigger completion feedback if requested
        if pulse_on_snap:
            self.cursor.pulse(wait=False)
        if click_on_snap:
            self.cursor.click(glide=False, wait=False)

        total_latency = (time.perf_counter() - t_start) * 1000.0
        final_pos = self.cursor.get_position()
        if final_target and final_target.centroid:
            error_dist = math.hypot(final_target.centroid[0] - final_pos[0], final_target.centroid[1] - final_pos[1])
        converged = error_dist <= tolerance_px

        return ServoResult(
            converged=converged,
            target_centroid=final_target.centroid if final_target else None,
            final_position=final_pos,
            error_distance=error_dist,
            iterations=iterations,
            total_latency_ms=total_latency,
            details={
                "target_area": final_target.area if final_target else 0.0,
                "tracker_latency_ms": final_target.latency_ms if final_target else 0.0,
                "bounding_box": final_target.bounding_box if final_target else None,
            },
        )

    def execute_som_reflex(
        self,
        dom_injector: DOMSoMInjector,
        frame_provider: Callable[[], Union[np.ndarray, Image.Image]],
        target_mark_index: int,
        mode: Union[HighlighterMode, str] = HighlighterMode.EPHEMERAL_FLASH,
        flash_duration_ms: int = 400,
        evaluator_fn: Optional[Callable[[str], Any]] = None,
        tolerance_px: float = 2.0,
        duration_ms: float = 120.0,
        pulse_on_snap: bool = True,
        click_on_snap: bool = False,
    ) -> Dict[str, Any]:
        """
        Orchestrates an end-to-end Set-of-Marks reflex execution:
        1. Generates and injects DOM highlights according to HighlighterMode
        2. Acquires frame and tracks target centroid in <1.5ms via OpenCV moments
        3. Glides virtual cursor smoothly to target
        4. Cleans up highlights and returns telemetry
        """
        t0 = time.perf_counter()

        # 1. Mode-based DOM Injection
        injection_script = dom_injector.generate_injection_script(
            mode=mode,
            flash_duration_ms=flash_duration_ms,
        )

        injection_data = None
        if evaluator_fn is not None:
            try:
                raw_eval = evaluator_fn(injection_script)
                injection_data = dom_injector.parse_injection_result(raw_eval)
            except Exception as e:
                logger.warning(f"Evaluator execution error: {e}")

        # 2. Closed-loop visual servo glide
        servo_result = self.snap_to_mark(
            frame_or_provider=frame_provider,
            mark_index=target_mark_index,
            tolerance_px=tolerance_px,
            duration_ms=duration_ms,
            pulse_on_snap=pulse_on_snap,
            click_on_snap=click_on_snap,
        )

        # 3. Teardown / cleanup if not ephemeral (ephemeral auto-dismisses)
        if mode == HighlighterMode.VISIBLE_BOXES and evaluator_fn is not None:
            dom_injector.clear_highlights(runner_fn=evaluator_fn)

        total_elapsed = (time.perf_counter() - t0) * 1000.0

        return {
            "mode": mode.value if isinstance(mode, HighlighterMode) else str(mode),
            "target_mark_index": target_mark_index,
            "servo_result": servo_result.to_dict(),
            "injection_data": injection_data,
            "total_reflex_latency_ms": total_elapsed,
        }
