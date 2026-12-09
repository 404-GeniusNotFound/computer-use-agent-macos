#!/usr/bin/env python3
"""
🎨 HybridPaintingOrchestrator: Master 3-Tier Painting Engine
Antigravity-OS Universal Creative Subsystem

Seamlessly orchestrates:
  - Tier 1: Semantic Action Goals (e.g. football seams, rocket window, star burst).
  - Tier 2: CanvasAffordanceDetector (sub-millisecond tactical contour snapping & residual heatmaps).
  - Tier 3: FastActuator (Flash-Hogan minimum-jerk biological trajectories with <5ms visual abort).
"""

import sys
import os
import time
import json
import argparse
from typing import Union, Tuple, List, Dict, Any, Optional
import numpy as np
import cv2

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import math
from perception.affordance_detector import CanvasAffordanceDetector
try:
    from actuation.cdp_actuator import CDPActuator
except ImportError:
    try:
        from plugin.server.cdp_actuator import CDPActuator
    except ImportError:
        CDPActuator = None

from actuation.fast_actuator import (
    FastActuator,
    MotorSocketClient,
    DEFAULT_MOTOR_SOCKET_PATH,
    SPEED_PROFILES,
)

try:
    from memory.cheat_sheet_engine import AppCheatSheetEngine
except ImportError:
    try:
        from plugin.server.cheat_sheet_engine import AppCheatSheetEngine
    except ImportError:
        AppCheatSheetEngine = None

try:
    from perception.screencap import SharedMemoryFrameReader, MetalVisionServoing
except ImportError:
    try:
        from plugin.server.screencap import SharedMemoryFrameReader, MetalVisionServoing
    except ImportError:
        SharedMemoryFrameReader = None
        MetalVisionServoing = None

try:
    from creative.kinematic_rig import KinematicAnchorTree, KinematicNode, SE2Transform, create_cat_with_accessories_rig
except ImportError:
    KinematicAnchorTree = None
    KinematicNode = None
    SE2Transform = None
    create_cat_with_accessories_rig = None

try:
    from perception.canvas_vqa import CanvasVQAGate, CanvasVLMJudgement, PathDBSCAN
except ImportError:
    CanvasVQAGate = None
    CanvasVLMJudgement = None
    PathDBSCAN = None

try:
    from creative.hatching_engine import HatchingEngine, DirectionalField
except ImportError:
    HatchingEngine = None
    DirectionalField = None


def create_synthetic_canvas(
    shape_type: str = "football",
    width: int = 800,
    height: int = 600,
    wobbly: bool = False,
    path: Optional[str] = None
) -> np.ndarray:
    """
    Generates a clean or hand-drawn wobbly synthetic canvas frame for demonstrations and tests.
    """
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)
    cx, cy = width // 2, height // 2

    if shape_type in ("blank", "white", "empty"):
        pass
    elif shape_type == "football":
        r_major, r_minor = int(width * 0.28), int(height * 0.22)
        if not wobbly:
            # Clean prolate spheroid ellipse
            cv2.ellipse(canvas, (cx, cy), (r_major, r_minor), 0, 0, 360, (20, 20, 20), 4)
        else:
            # Organic hand-drawn wobbly contour
            angles = np.linspace(0, 2 * np.pi, 250, endpoint=False)
            pts = []
            for a in angles:
                r = (r_major * r_minor) / np.sqrt((r_minor * np.cos(a)) ** 2 + (r_major * np.sin(a)) ** 2)
                r += 8.0 * np.sin(7 * a) + 4.0 * np.cos(13 * a)
                px = int(cx + r * np.cos(a))
                py = int(cy + r * np.sin(a))
                pts.append([px, py])
            pts_arr = np.array(pts, dtype=np.int32).reshape((-1, 1, 2))
            cv2.polylines(canvas, [pts_arr], isClosed=True, color=(20, 20, 20), thickness=4)

    elif shape_type == "rocket":
        # Rocket body fuselage
        w_body = int(width * 0.16)
        h_body = int(height * 0.35)
        top_y = cy - h_body // 2
        bottom_y = cy + h_body // 2
        nose_y = top_y - int(height * 0.15)

        pts = [
            [cx, nose_y],  # Nose cone tip
            [cx + w_body, top_y],
            [cx + w_body, bottom_y - 20],
            [cx + w_body + 40, bottom_y + 30],  # Right fin
            [cx + w_body - 10, bottom_y],
            [cx - w_body + 10, bottom_y],
            [cx - w_body - 40, bottom_y + 30],  # Left fin
            [cx - w_body, bottom_y - 20],
            [cx - w_body, top_y]
        ]
        pts_arr = np.array(pts, dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(canvas, [pts_arr], isClosed=True, color=(20, 20, 20), thickness=4)

    elif shape_type == "starburst":
        r = int(min(width, height) * 0.32)
        cv2.circle(canvas, (cx, cy), r, (20, 20, 20), 4)
    elif shape_type in ("hatching", "van_gogh"):
        r = int(min(width, height) * 0.35)
        cv2.circle(canvas, (cx, cy), r, (20, 20, 20), 4)
    elif shape_type in ("kinematic_rig", "cat", "accessory_rig"):
        cv2.ellipse(canvas, (cx, cy + 40), (int(width * 0.12), int(height * 0.18)), 0, 0, 360, (20, 20, 20), 4)
        cv2.circle(canvas, (cx, cy - int(height * 0.16)), int(width * 0.09), (20, 20, 20), 4)
    else:
        cv2.circle(canvas, (cx, cy), int(min(width, height) * 0.3), (20, 20, 20), 4)

    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        cv2.imwrite(path, canvas)

    return canvas


class HybridPaintingOrchestrator:
    """
    Coordinates Tier 1 semantic goals, Tier 2 physical affordance snapping,
    and Tier 3 minimum-jerk motor actuation.
    """

    def __init__(
        self,
        actuator: Optional[FastActuator] = None,
        detector: Optional[CanvasAffordanceDetector] = None,
        dry_run: bool = False,
        default_speed_mode: str = 'instant',
        engine: str = 'auto',
        cdp_actuator: Optional[Any] = None
    ):
        self.detector = detector if detector is not None else CanvasAffordanceDetector()
        self.actuator = actuator if actuator is not None else FastActuator()
        self.dry_run = dry_run
        self.default_speed_mode = default_speed_mode
        self.engine = (engine or 'auto').lower().strip()
        self.cdp_actuator = None
        self.active_engine = 'hardware'

        if self.engine in ('auto', 'virtual_cdp'):
            candidate = cdp_actuator
            is_avail = False
            if candidate is not None:
                if hasattr(candidate, 'is_available'):
                    try:
                        is_avail = bool(candidate.is_available())
                    except Exception:
                        is_avail = False
                else:
                    is_avail = True
            elif CDPActuator is not None:
                try:
                    candidate = CDPActuator()
                    is_avail = candidate.is_available()
                except Exception:
                    is_avail = False

            if is_avail:
                self.active_engine = 'virtual_cdp'
                self.cdp_actuator = candidate if candidate is not None else (cdp_actuator or (CDPActuator() if CDPActuator else None))
            elif self.engine == 'virtual_cdp':
                self.active_engine = 'virtual_cdp'
                self.cdp_actuator = candidate if candidate is not None else (cdp_actuator or (CDPActuator() if CDPActuator else None))
            else:  # self.engine == 'auto' and port 9222 does not respond -> fallback to hardware
                self.active_engine = 'hardware'
                self.cdp_actuator = None
        elif self.engine == 'hardware':
            self.active_engine = 'hardware'
            self.cdp_actuator = None
        else:
            self.active_engine = 'hardware'
            self.cdp_actuator = None

    def generate_semantic_goals(self, demo_name: str, landmarks: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Synthesizes high-level Tier 1 semantic action goals relative to detected physical landmarks.

        Supported demos:
          - 'football': central longitudinal seam, transverse laces, perimeter tip stripes.
          - 'rocket': nosecone panel line, central circular viewport, left/right fin structural seams.
          - 'starburst': radiating minimum-jerk Bézier rays locked to boundary contour pixels.
        """
        name = demo_name.lower().strip()
        cardinals = landmarks['cardinal_vertices']
        center = landmarks['center']
        bx, by, bw, bh = landmarks['bounding_rect']

        north = cardinals['north']
        south = cardinals['south']
        west = cardinals['west']
        east = cardinals['east']

        goals = []

        if name == 'football':
            # 1. Longitudinal central seam from West tip to East tip
            goals.append({
                'name': 'central_longitudinal_seam',
                'p0': west,
                'p1': (center[0], center[1] - bh * 0.05),
                'p2': east,
                'snap_p0': True,
                'snap_p2': True,
                'max_snap_dist': 45.0,
                'steps': 30,
                'duration': 0.12
            })

            # 2. Transverse cross-laces across the central seam
            lace_span = bw * 0.28
            lace_count = 4
            x_start = center[0] - lace_span / 2.0
            x_step = lace_span / float(lace_count - 1)
            lace_half_h = bh * 0.08

            for k in range(lace_count):
                lx = x_start + k * x_step
                goals.append({
                    'name': f'cross_lace_{k + 1}',
                    'p0': (lx, center[1] - lace_half_h),
                    'p1': (lx, center[1]),
                    'p2': (lx, center[1] + lace_half_h),
                    'snap_p0': False,
                    'snap_p2': False,
                    'steps': 15,
                    'duration': 0.06
                })

            # 3. West tip decorative stripe (snapped to physical upper and lower contour)
            w_stripe_x = west[0] + bw * 0.18
            goals.append({
                'name': 'west_tip_stripe',
                'p0': (w_stripe_x, center[1] - bh * 0.35),
                'p1': (w_stripe_x + bw * 0.04, center[1]),
                'p2': (w_stripe_x, center[1] + bh * 0.35),
                'snap_p0': True,
                'snap_p2': True,
                'max_snap_dist': 45.0,
                'steps': 25,
                'duration': 0.09
            })

            # 4. East tip decorative stripe (snapped to physical upper and lower contour)
            e_stripe_x = east[0] - bw * 0.18
            goals.append({
                'name': 'east_tip_stripe',
                'p0': (e_stripe_x, center[1] - bh * 0.35),
                'p1': (e_stripe_x - bw * 0.04, center[1]),
                'p2': (e_stripe_x, center[1] + bh * 0.35),
                'snap_p0': True,
                'snap_p2': True,
                'max_snap_dist': 45.0,
                'steps': 25,
                'duration': 0.09
            })

        elif name == 'rocket':
            # 1. Nosecone separator curve
            goals.append({
                'name': 'nosecone_seam',
                'p0': (west[0] + bw * 0.15, north[1] + bh * 0.22),
                'p1': (center[0], north[1] + bh * 0.26),
                'p2': (east[0] - bw * 0.15, north[1] + bh * 0.22),
                'snap_p0': True,
                'snap_p2': True,
                'max_snap_dist': 40.0,
                'steps': 25,
                'duration': 0.1
            })

            # 2. Central viewport window (upper and lower semicircular Bézier arcs)
            vr = min(bw, bh) * 0.12
            goals.append({
                'name': 'window_upper_arc',
                'p0': (center[0] - vr, center[1]),
                'p1': (center[0], center[1] - vr * 1.35),
                'p2': (center[0] + vr, center[1]),
                'snap_p0': False,
                'snap_p2': False,
                'steps': 20,
                'duration': 0.08
            })
            goals.append({
                'name': 'window_lower_arc',
                'p0': (center[0] + vr, center[1]),
                'p1': (center[0], center[1] + vr * 1.35),
                'p2': (center[0] - vr, center[1]),
                'snap_p0': False,
                'snap_p2': False,
                'steps': 20,
                'duration': 0.08
            })

            # 3. Fin seams
            goals.append({
                'name': 'left_fin_seam',
                'p0': (center[0] - bw * 0.15, south[1] - bh * 0.15),
                'p1': (center[0] - bw * 0.3, south[1] - bh * 0.05),
                'p2': west,
                'snap_p0': False,
                'snap_p2': True,
                'max_snap_dist': 45.0,
                'steps': 20,
                'duration': 0.08
            })
            goals.append({
                'name': 'right_fin_seam',
                'p0': (center[0] + bw * 0.15, south[1] - bh * 0.15),
                'p1': (center[0] + bw * 0.3, south[1] - bh * 0.05),
                'p2': east,
                'snap_p0': False,
                'snap_p2': True,
                'max_snap_dist': 45.0,
                'steps': 20,
                'duration': 0.08
            })

        elif name == 'starburst':
            # Radiating starburst spokes from center to contour perimeter
            num_rays = 8
            ray_length = max(bw, bh) * 0.58
            for k in range(num_rays):
                angle = float(k) * (2.0 * np.pi / float(num_rays))
                target_x = center[0] + ray_length * np.cos(angle)
                target_y = center[1] + ray_length * np.sin(angle)
                mid_x = center[0] + 0.5 * ray_length * np.cos(angle + 0.08)
                mid_y = center[1] + 0.5 * ray_length * np.sin(angle + 0.08)

                goals.append({
                    'name': f'starburst_ray_{k + 1}',
                    'p0': center,
                    'p1': (mid_x, mid_y),
                    'p2': (target_x, target_y),
                    'snap_p0': False,
                    'snap_p2': True,
                    'max_snap_dist': 50.0,
                    'steps': 25,
                    'duration': 0.08
                })

        elif name in ('kinematic_rig', 'kinematic_cat', 'cat', 'accessory_rig'):
            rig = create_cat_with_accessories_rig(center=center, torso_width=bw * 0.7, torso_height=bh * 0.75) if create_cat_with_accessories_rig else None
            goals = rig.generate_all_strokes() if rig else []

        elif name in ('hatching', 'van_gogh', 'swirl'):
            if HatchingEngine is not None:
                engine = HatchingEngine(step_size=3.0, max_steps=35)
                contour = landmarks.get('contour')
                if contour is not None and len(contour) >= 3:
                    goals = engine.synthesize_hatching(contour, field_type='van_gogh', seed_spacing=24.0)
                else:
                    angles = np.linspace(0, 2 * math.pi, 48, endpoint=False)
                    r = min(bw, bh) * 0.4
                    poly = np.column_stack([center[0] + r * np.cos(angles), center[1] + r * np.sin(angles)])
                    goals = engine.synthesize_hatching(poly, field_type='van_gogh', seed_spacing=24.0)
            else:
                goals = []

        else:
            raise ValueError(f"Unknown demo goal generator: '{demo_name}'. Supported: football, rocket, starburst, kinematic_rig, hatching")

        return goals

    def apply_vqa_gate(
        self,
        strokes: List[Dict[str, Any]],
        prune_orphans: bool = True,
        max_orphan_tolerance: int = 0
    ) -> Tuple[List[Dict[str, Any]], Optional[Any]]:
        """Executes CanvasVQAGate to prune stray debris and generate structured inspection judgement."""
        if CanvasVQAGate is None:
            return strokes, None
        gate = CanvasVQAGate()
        cleaned, orphans, report = gate.prune_orphan_strokes(strokes)
        judgement = gate.evaluate_canvas(cleaned if prune_orphans else strokes, max_orphan_tolerance=max_orphan_tolerance)
        return (cleaned if prune_orphans else strokes), judgement

    def _execute_single_stroke(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        is_linear: bool = False,
        steps: int = 20,
        duration: float = 0.1,
        speed_mode: Optional[str] = None,
        abort_event=None
    ) -> Dict[str, Any]:
        """
        Dispatches a single stroke according to self.active_engine:
        - When self.active_engine == 'virtual_cdp':
            - Route Bézier curves to self.cdp_actuator.stroke_bezier(p0, p1, p2, speed_mode=speed_mode)
            - Route linear segments to self.cdp_actuator.drag(sx, sy, ex, ey, speed_mode=speed_mode)
            - Guarantees 0.0px physical hardware cursor displacement.
        - When self.active_engine == 'hardware':
            - Route through self.actuator.execute_bezier_stroke(...)
        """
        effective_speed = (speed_mode or self.default_speed_mode or 'instant').lower()
        if self.active_engine == 'virtual_cdp' and self.cdp_actuator is not None:
            if is_linear:
                sx, sy = float(p0[0]), float(p0[1])
                ex, ey = float(p2[0]), float(p2[1])
                act_res = self.cdp_actuator.drag(sx, sy, ex, ey, speed_mode=effective_speed)
            else:
                act_res = self.cdp_actuator.stroke_bezier(p0, p1, p2, speed_mode=effective_speed)
            if act_res is None:
                act_res = {'ok': True, 'engine': 'virtual_cdp'}
            elif isinstance(act_res, dict) and 'ok' not in act_res:
                act_res['ok'] = True
            return act_res
        else:
            return self.actuator.execute_bezier_stroke(
                p0=p0,
                p1=p1,
                p2=p2,
                steps=steps,
                duration=duration,
                speed_mode=effective_speed,
                abort_event=abort_event
            )

    def ground_and_execute_chunk(
        self,
        semantic_goals: Union[str, List[Dict[str, Any]]],
        canvas_img_or_path: Union[str, np.ndarray],
        canvas_origin: Tuple[float, float] = (0.0, 0.0),
        speed_mode: Optional[str] = None,
        abort_event=None,
        enable_vqa_gate: bool = False,
        prune_orphans: bool = False
    ) -> Dict[str, Any]:
        """
        Grounds high-level semantic action goals onto real physical canvas landmarks,
        snaps endpoints to true physical contours, scales stroke steps and duration dynamically
        according to the selected speed mode, and executes Flash-Hogan minimum-jerk
        strokes via FastActuator.

        Args:
            semantic_goals: Demo name ('football', 'rocket', 'starburst') or list of goal dicts.
            canvas_img_or_path: Canvas frame or image path.
            canvas_origin: Screen offset (origin_x, origin_y) of canvas top-left.
            speed_mode: Optional speed mode ('instant', 'fast', 'human', 'slow_sketch').
            abort_event: Optional threading.Event to signal cancellation.

        Returns:
            Comprehensive execution report.
        """
        t0 = time.perf_counter()
        ox, oy = float(canvas_origin[0]), float(canvas_origin[1])
        effective_speed = (speed_mode or self.default_speed_mode or '').lower() if (speed_mode or self.default_speed_mode) else None

        # 1. Tier 2 Perception: Extract physical ground-truth landmarks
        is_blank_canvas = False
        try:
            landmarks = self.detector.extract_landmarks(canvas_img_or_path)
            contour = landmarks['contour']
        except ValueError:
            # Pristine / blank canvas without pre-existing ink contours
            is_blank_canvas = True
            if isinstance(canvas_img_or_path, str):
                import cv2
                img = cv2.imread(canvas_img_or_path)
                h, w = img.shape[:2] if img is not None else (600, 800)
            elif hasattr(canvas_img_or_path, 'shape'):
                h, w = canvas_img_or_path.shape[:2]
            else:
                w, h = 800, 600
            contour = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.int32)
            landmarks = {
                'contour': contour,
                'bounding_rect': (0, 0, w, h),
                'center': (w / 2.0, h / 2.0),
                'centroid': (w / 2.0, h / 2.0),
                'orientation_angle': 0.0,
                'ellipse': None,
                'circle': None,
                'cardinal_vertices': {
                    'north': (w / 2.0, 0.0),
                    'south': (w / 2.0, float(h)),
                    'west': (0.0, h / 2.0),
                    'east': (float(w), h / 2.0)
                }
            }

        # 2. Resolve semantic goals
        if isinstance(semantic_goals, str):
            import warnings
            warnings.warn(
                f"Static preset '{semantic_goals}' is deprecated. Callers must provide dynamic list of stroke dictionaries.",
                DeprecationWarning,
                stacklevel=2
            )
            goals_list = self.generate_semantic_goals(semantic_goals, landmarks)
        elif isinstance(semantic_goals, list):
            goals_list = semantic_goals
        else:
            raise TypeError(f"Invalid semantic_goals type: {type(semantic_goals)}. Expected str or list.")

        vqa_report = None
        if enable_vqa_gate:
            goals_list, vqa_report = self.apply_vqa_gate(goals_list, prune_orphans=prune_orphans)

        grounded_strokes = []
        executed_count = 0
        aborted = False

        # 3. Grounding & Snapping Loop
        for idx, goal in enumerate(goals_list):
            if abort_event is not None and abort_event.is_set():
                aborted = True
                break

            # Pen-up transit pause between strokes in physical execution
            if idx > 0 and not self.dry_run and effective_speed:
                profile = SPEED_PROFILES.get(effective_speed)
                if profile:
                    tr_min, tr_max = profile['transit_range_ms']
                    if tr_max > 0:
                        transit_sec = profile['transit_delay_ms'] / 1000.0
                        if abort_event is not None:
                            if abort_event.wait(timeout=transit_sec):
                                aborted = True
                                break
                        else:
                            time.sleep(transit_sec)

            p0_raw = goal['p0']
            p1_raw = goal['p1']
            p2_raw = goal['p2']
            max_snap = goal.get('max_snap_dist', self.detector.default_snap_dist)

            # Snap p0 if requested (disabled on blank canvas)
            if goal.get('snap_p0', True) and not is_blank_canvas:
                snapped_p0, dist_0, is_snapped_0 = self.detector.snap_point_with_meta(p0_raw, contour, max_snap)
            else:
                snapped_p0, dist_0, is_snapped_0 = p0_raw, 0.0, False

            # Snap p2 if requested (disabled on blank canvas)
            if goal.get('snap_p2', True) and not is_blank_canvas:
                snapped_p2, dist_2, is_snapped_2 = self.detector.snap_point_with_meta(p2_raw, contour, max_snap)
            else:
                snapped_p2, dist_2, is_snapped_2 = p2_raw, 0.0, False

            control_p1 = p1_raw

            # Translate to physical screen coordinates
            screen_p0 = (snapped_p0[0] + ox, snapped_p0[1] + oy)
            screen_p1 = (control_p1[0] + ox, control_p1[1] + oy)
            screen_p2 = (snapped_p2[0] + ox, snapped_p2[1] + oy)

            raw_steps = goal.get('steps', 20)
            raw_duration = goal.get('duration', 0.1)

            # Scale stroke steps and duration dynamically based on selected speed mode
            if effective_speed == 'instant':
                steps = max(10, raw_steps)
                duration = 0.0
            elif effective_speed == 'fast':
                steps = max(15, raw_steps)
                duration = round(steps * 0.003, 4)
            elif effective_speed == 'human':
                steps = max(25, int(raw_steps * 1.5))
                duration = round(steps * 0.015, 4)
            elif effective_speed == 'slow_sketch':
                steps = max(35, int(raw_steps * 2.0))
                duration = round(steps * 0.040, 4)
            else:
                steps = raw_steps
                duration = raw_duration

            stroke_meta = {
                'index': idx,
                'name': goal.get('name', f'stroke_{idx}'),
                'canvas_p0': (round(snapped_p0[0], 2), round(snapped_p0[1], 2)),
                'canvas_p1': (round(control_p1[0], 2), round(control_p1[1], 2)),
                'canvas_p2': (round(snapped_p2[0], 2), round(snapped_p2[1], 2)),
                'screen_p0': (round(screen_p0[0], 2), round(screen_p0[1], 2)),
                'screen_p1': (round(screen_p1[0], 2), round(screen_p1[1], 2)),
                'screen_p2': (round(screen_p2[0], 2), round(screen_p2[1], 2)),
                'p0_snapped': is_snapped_0,
                'p0_snap_dist': round(dist_0, 2),
                'p2_snapped': is_snapped_2,
                'p2_snap_dist': round(dist_2, 2),
                'steps': steps,
                'duration': duration,
                'speed_mode': effective_speed or 'custom'
            }

            # 4. Tier 3 Actuation
            is_linear = (
                goal.get('is_linear', False)
                or goal.get('type') in ('linear', 'drag', 'line')
                or goal.get('linear', False)
                or (screen_p1 == screen_p0 or screen_p1 == screen_p2)
            )
            if not self.dry_run:
                act_res = self._execute_single_stroke(
                    p0=screen_p0,
                    p1=screen_p1,
                    p2=screen_p2,
                    is_linear=is_linear,
                    steps=steps,
                    duration=duration,
                    speed_mode=effective_speed,
                    abort_event=abort_event
                )
                stroke_meta['actuator_result'] = act_res
                if act_res.get('aborted'):
                    aborted = True
                    grounded_strokes.append(stroke_meta)
                    break
            else:
                stroke_meta['actuator_result'] = {
                    'ok': True,
                    'aborted': False,
                    'dry_run': True,
                    'engine': self.active_engine
                }

            grounded_strokes.append(stroke_meta)
            executed_count += 1

        t1 = time.perf_counter()
        elapsed_ms = (t1 - t0) * 1000.0

        return {
            'ok': not aborted,
            'aborted': aborted,
            'engine_used': self.active_engine,
            'active_engine': self.active_engine,
            'landmarks': {
                'center': landmarks['center'],
                'orientation_angle': landmarks['orientation_angle'],
                'bounding_rect': landmarks['bounding_rect'],
                'cardinal_vertices': landmarks['cardinal_vertices'],
                'contour_points': len(landmarks['contour'])
            },
            'strokes_total': len(goals_list),
            'strokes_executed': executed_count,
            'grounded_strokes': grounded_strokes,
            'elapsed_ms': round(elapsed_ms, 3),
            'speed_mode': effective_speed or 'custom',
            'vqa_judgement': vqa_report.to_dict() if vqa_report else None
        }


class ClosedLoopVisualPainter:
    """
    🎨 ClosedLoopVisualPainter: Sensorimotor Visual Servoing Drawing Engine
    Antigravity-OS Universal Creative Subsystem

    Seamlessly orchestrates:
      - Tool Activation: Instantaneous 5ms keyboard shortcut tool selection via AppCheatSheetEngine.
      - Semantic Stroke Chunking: chunk_strokes() into coherent batches with progress telemetry.
      - Closed-Loop Visual Servoing: take_contemplation_glance() reading POSIX SHM in <2ms.
      - Dynamic Drift Compensation: apply_drift_compensation() with 3.0px correction threshold.
      - Kinematic Motor Actuation: Routed through MotorSocketClient (/tmp/antigravity_motor.sock)
        with automatic fallback to direct FastActuator.
    """

    def __init__(
        self,
        socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
        motor_client: Optional[MotorSocketClient] = None,
        actuator: Optional[FastActuator] = None,
        frame_reader: Optional[Any] = None,
        cheat_engine: Optional[Any] = None,
        detector: Optional[CanvasAffordanceDetector] = None,
        servoing_engine: Optional[Any] = None,
        shm_name: str = "/antigravity_screencap_shm_v2",
        drift_threshold_px: float = 3.0,
        default_speed_mode: str = 'instant',
        dry_run: bool = False
    ):
        self.dry_run = dry_run
        self.default_speed_mode = default_speed_mode
        self.drift_threshold_px = drift_threshold_px
        self.socket_path = socket_path
        self.shm_name = shm_name

        # 1. Kinematic Motor Actuation: Route through MotorSocketClient with automatic fallback to FastActuator
        if motor_client is not None:
            self.motor_client = motor_client
        else:
            self.motor_client = MotorSocketClient(
                socket_path=socket_path,
                fallback_to_ctypes=True,
                actuator=actuator
            )
        self.actuator = actuator if actuator is not None else self.motor_client.in_process_actuator

        # 2. Tool Activation via AppCheatSheetEngine
        if cheat_engine is not None:
            self.cheat_engine = cheat_engine
        elif AppCheatSheetEngine is not None:
            self.cheat_engine = AppCheatSheetEngine()
        else:
            self.cheat_engine = None

        # 3. Closed-Loop Perception via SharedMemoryFrameReader & MetalVisionServoing
        if frame_reader is not None:
            self.frame_reader = frame_reader
        elif SharedMemoryFrameReader is not None:
            self.frame_reader = SharedMemoryFrameReader(shm_name=shm_name)
        else:
            self.frame_reader = None

        if servoing_engine is not None:
            self.servoing = servoing_engine
        elif MetalVisionServoing is not None:
            self.servoing = MetalVisionServoing(frame_reader=self.frame_reader, shm_name=shm_name)
        else:
            self.servoing = None

        # 4. Affordance Detector
        self.detector = detector if detector is not None else CanvasAffordanceDetector()

    def activate_tool(self, tool_name: str = "select_pen_tool", app_name: str = "canva") -> Dict[str, Any]:
        """
        Selects drawing tools via instantaneous 5ms keyboard shortcuts (e.g. key 'p' on Figma/Canva/Freeform)
        instead of slow toolbar OCR/clicks.
        Falls back to click coordinates only if no shortcut exists.
        """
        t0 = time.perf_counter()

        if self.cheat_engine is None:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                'ok': False,
                'tool': tool_name,
                'app_name': app_name,
                'strategy': 'unavailable',
                'error': 'AppCheatSheetEngine unavailable',
                'elapsed_ms': round(elapsed_ms, 3)
            }

        plan = self.cheat_engine.get_action_execution_plan(app_id=app_name, action=tool_name)
        strategy = plan.get('strategy', 'dynamic_discovery')
        executed_action = None

        if strategy == 'keyboard':
            keys = plan.get('keys', [])
            hotkey = plan.get('hotkey', '')
            if not self.dry_run and keys:
                if len(keys) == 1:
                    self.motor_client.key(keys[0])
                else:
                    self.motor_client.key(keys[-1], modifiers=keys[:-1])
            executed_action = hotkey or (keys[0] if keys else '')

        elif strategy == 'click':
            target = plan.get('target', {})
            norm_x = target.get('norm_x')
            norm_y = target.get('norm_y')
            if not self.dry_run:
                if norm_x is not None and norm_y is not None:
                    cx = int(norm_x * 1280)
                    cy = int(norm_y * 800)
                    self.motor_client.click(cx, cy)
                elif 'x' in target and 'y' in target:
                    self.motor_client.click(target['x'], target['y'])
            executed_action = target

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return {
            'ok': True,
            'tool': tool_name,
            'app_name': app_name,
            'app_id': plan.get('app_id', app_name),
            'strategy': strategy,
            'action_type': plan.get('action_type'),
            'keys': plan.get('keys'),
            'hotkey': plan.get('hotkey'),
            'target': plan.get('target'),
            'executed_action': executed_action,
            'elapsed_ms': round(elapsed_ms, 3),
            'dry_run': self.dry_run
        }

    @staticmethod
    def chunk_strokes(strokes: List[Dict[str, Any]], chunk_size: int = 3) -> List[List[Dict[str, Any]]]:
        """
        Semantic chunking of drawings into coherent stroke batches with progress tracking.
        """
        if chunk_size <= 0:
            chunk_size = 3

        total_strokes = len(strokes)
        chunks = []
        for i in range(0, total_strokes, chunk_size):
            chunk = strokes[i:i + chunk_size]
            chunk_idx = len(chunks)
            progress_pct = round(min(100.0, (i + len(chunk)) / max(1, total_strokes) * 100.0), 1)
            for s_in_chunk_idx, stroke in enumerate(chunk):
                stroke['chunk_index'] = chunk_idx
                stroke['stroke_index'] = i + s_in_chunk_idx
                stroke['total_strokes'] = total_strokes
                stroke['progress_pct'] = progress_pct
            chunks.append(chunk)

        return chunks

    def take_contemplation_glance(
        self,
        canvas_rect: Tuple[int, int, int, int],
        glance_delay_s: float = 0.15,
        expected_anchor: Optional[Tuple[float, float]] = None,
        frame: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """
        Between stroke chunks, execute take_contemplation_glance.
        Reads latest frame from POSIX SHM in <2ms, checks if dirty/updated,
        computes ink centroid or landmark drift relative to expected canvas anchors,
        and returns drift vector (dx, dy).
        """
        t0 = time.perf_counter()

        if glance_delay_s > 0 and not self.dry_run:
            time.sleep(glance_delay_s)

        read_t0 = time.perf_counter()
        img = None
        shm_active = False
        is_dirty = False
        frame_index = -1

        if frame is not None:
            img = frame
            is_dirty = True
            frame_index = 1
            shm_active = False
            if self.servoing is not None:
                self.servoing.set_mock_frame(frame)
        elif self.frame_reader is not None and self.frame_reader.is_available():
            try:
                latest = self.frame_reader.get_latest_frame()
                if latest is not None:
                    is_dirty = latest.get('is_dirty', False)
                    frame_index = latest.get('frame_index', 0)
                    raw = latest.get('raw_frame')
                    w = latest.get('width', 1280)
                    h = latest.get('height', 800)
                    bpr = latest.get('bytes_per_row', w * 4)
                    arr = np.frombuffer(raw, dtype=np.uint8)
                    if bpr == w * 4:
                        img = arr.reshape((h, w, 4))
                    else:
                        img = arr.reshape((h, bpr))[:, :w * 4].reshape((h, w, 4))
                    shm_active = True
            except Exception:
                img = None
                shm_active = False

        read_latency_ms = (time.perf_counter() - read_t0) * 1000.0

        rx, ry, rw, rh = canvas_rect
        exp_pt = expected_anchor if expected_anchor is not None else (rw / 2.0, rh / 2.0)
        ink_centroid = None
        drift = (0.0, 0.0)

        if img is not None:
            ih, iw = img.shape[:2]
            x0 = max(0, min(iw - 1, int(rx)))
            y0 = max(0, min(ih - 1, int(ry)))
            x1 = max(x0 + 1, min(iw, int(rx + rw)))
            y1 = max(y0 + 1, min(ih, int(ry + rh)))
            crop = img[y0:y1, x0:x1]

            if crop.size > 0:
                if len(crop.shape) == 3:
                    if crop.shape[2] == 4:
                        gray = cv2.cvtColor(crop, cv2.COLOR_BGRA2GRAY)
                    else:
                        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                else:
                    gray = crop

                # Ink detection: assuming light canvas background, ink pixels are darker (< 220)
                _, thresh = cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY_INV)
                M = cv2.moments(thresh)
                if M["m00"] > 10:
                    cx = float(M["m10"] / M["m00"])
                    cy = float(M["m01"] / M["m00"])
                    ink_centroid = (round(cx, 2), round(cy, 2))
                elif self.detector is not None:
                    try:
                        lmarks = self.detector.extract_landmarks(crop)
                        c = lmarks.get('center', (rw / 2.0, rh / 2.0))
                        ink_centroid = (round(float(c[0]), 2), round(float(c[1]), 2))
                    except Exception:
                        pass

                if ink_centroid is not None:
                    if self.servoing is not None:
                        drift = self.servoing.compute_visual_drift(exp_pt, ink_centroid)
                    else:
                        dx = round(ink_centroid[0] - exp_pt[0], 2)
                        dy = round(ink_centroid[1] - exp_pt[1], 2)
                        drift = (dx, dy)

        servoing_step = None
        if self.servoing is not None and ink_centroid is not None:
            servoing_step = self.servoing.execute_servoing_step(
                target_coords=exp_pt,
                tolerance=self.drift_threshold_px,
                detected_coords=ink_centroid
            )

        total_elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return {
            'ok': True,
            'servoing_step': servoing_step,
            'shm_active': shm_active,
            'is_dirty': is_dirty,
            'frame_index': frame_index,
            'read_latency_ms': round(read_latency_ms, 4),
            'glance_elapsed_ms': round(total_elapsed_ms, 3),
            'canvas_rect': canvas_rect,
            'ink_centroid': ink_centroid,
            'expected_anchor': exp_pt,
            'drift': drift,
            'dx': drift[0],
            'dy': drift[1],
            'drift_magnitude': round(math.hypot(drift[0], drift[1]), 3)
        }

    def apply_drift_compensation(
        self,
        stroke: Dict[str, Any],
        drift: Tuple[float, float],
        threshold: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Adjusts stroke points if drift exceeds 3.0px.
        """
        thresh = threshold if threshold is not None else self.drift_threshold_px
        dx, dy = float(drift[0]), float(drift[1])
        mag = math.hypot(dx, dy)

        compensated_stroke = dict(stroke)
        compensated_stroke['drift_magnitude'] = round(mag, 3)

        if mag <= thresh:
            compensated_stroke['compensated'] = False
            compensated_stroke['drift_applied'] = (0.0, 0.0)
            return compensated_stroke

        # Adjust Bézier control points (p0, p1, p2)
        for p_key in ('p0', 'p1', 'p2'):
            if p_key in stroke and stroke[p_key] is not None:
                pt = stroke[p_key]
                compensated_stroke[p_key] = (round(pt[0] - dx, 2), round(pt[1] - dy, 2))

        # Adjust canvas points if present
        for p_key in ('canvas_p0', 'canvas_p1', 'canvas_p2'):
            if p_key in stroke and stroke[p_key] is not None:
                pt = stroke[p_key]
                compensated_stroke[p_key] = (round(pt[0] - dx, 2), round(pt[1] - dy, 2))

        # Adjust screen points if present
        for p_key in ('screen_p0', 'screen_p1', 'screen_p2'):
            if p_key in stroke and stroke[p_key] is not None:
                pt = stroke[p_key]
                compensated_stroke[p_key] = (round(pt[0] - dx, 2), round(pt[1] - dy, 2))

        # Adjust polyline points if present
        if 'points' in stroke and isinstance(stroke['points'], list):
            compensated_stroke['points'] = [
                (round(pt[0] - dx, 2), round(pt[1] - dy, 2)) for pt in stroke['points']
            ]

        # Adjust drag coordinates if present
        if 'start_x' in stroke and 'start_y' in stroke:
            compensated_stroke['start_x'] = round(stroke['start_x'] - dx, 2)
            compensated_stroke['start_y'] = round(stroke['start_y'] - dy, 2)
        if 'end_x' in stroke and 'end_y' in stroke:
            compensated_stroke['end_x'] = round(stroke['end_x'] - dx, 2)
            compensated_stroke['end_y'] = round(stroke['end_y'] - dy, 2)

        compensated_stroke['compensated'] = True
        compensated_stroke['drift_applied'] = (dx, dy)
        return compensated_stroke

    def execute_closed_loop_drawing(
        self,
        strokes: Union[str, List[Dict[str, Any]]],
        app_name: str = "figma",
        canvas_origin: Tuple[float, float] = (0.0, 0.0),
        canvas_rect: Optional[Tuple[int, int, int, int]] = None,
        chunk_size: int = 3,
        tool_name: str = "select_pen_tool",
        speed_mode: Optional[str] = None,
        glance_delay_s: float = 0.15,
        abort_event=None,
        progress_callback=None
    ) -> Dict[str, Any]:
        """
        Executes closed-loop drawing with tool activation, semantic stroke chunking,
        contemplation glances via POSIX SHM, visual servoing drift compensation,
        and kinematic motor actuation.
        """
        t0 = time.perf_counter()
        ox, oy = float(canvas_origin[0]), float(canvas_origin[1])
        effective_speed = (speed_mode or self.default_speed_mode or 'instant').lower()

        if canvas_rect is None:
            canvas_rect = (int(ox), int(oy), 800, 600)

        # 1. Tool Activation (5ms Keyboard-First shortcut)
        tool_act = self.activate_tool(tool_name=tool_name, app_name=app_name)
        tool_activation_ms = tool_act.get('elapsed_ms', 0.0)

        # 2. Resolve semantic goals if string demo provided
        if isinstance(strokes, str):
            orchestrator = HybridPaintingOrchestrator(
                actuator=self.actuator,
                detector=self.detector,
                dry_run=self.dry_run
            )
            synthetic_img = create_synthetic_canvas(shape_type=strokes, width=canvas_rect[2], height=canvas_rect[3])
            landmarks = self.detector.extract_landmarks(synthetic_img)
            resolved_strokes = orchestrator.generate_semantic_goals(strokes, landmarks)
        elif isinstance(strokes, list):
            resolved_strokes = [dict(s) for s in strokes]
        else:
            raise TypeError(f"Invalid strokes type: {type(strokes)}. Expected str or list.")

        total_strokes = len(resolved_strokes)

        # 3. Semantic Stroke Chunking
        chunks = self.chunk_strokes(resolved_strokes, chunk_size=chunk_size)
        chunks_count = len(chunks)

        contemplation_glances = 0
        drift_corrections = 0
        current_drift = (0.0, 0.0)
        glance_history = []
        executed_strokes = []
        aborted = False

        # 4. Chunked Execution Loop with Closed-Loop Visual Servoing
        for chunk_idx, chunk in enumerate(chunks):
            if abort_event is not None and abort_event.is_set():
                aborted = True
                break

            # Contemplation glance between stroke chunks (from chunk 1 onwards)
            if chunk_idx > 0:
                prev_stroke = chunk[0]
                exp_anchor = prev_stroke.get('p0') or prev_stroke.get('canvas_p0')
                glance = self.take_contemplation_glance(
                    canvas_rect=canvas_rect,
                    glance_delay_s=glance_delay_s,
                    expected_anchor=exp_anchor
                )
                contemplation_glances += 1
                glance_history.append(glance)
                current_drift = glance.get('drift', (0.0, 0.0))

            for stroke in chunk:
                if abort_event is not None and abort_event.is_set():
                    aborted = True
                    break

                # Drift compensation if drift exceeds threshold
                if math.hypot(current_drift[0], current_drift[1]) > self.drift_threshold_px:
                    stroke_to_draw = self.apply_drift_compensation(stroke, current_drift)
                    drift_corrections += 1
                else:
                    stroke_to_draw = dict(stroke)
                    stroke_to_draw['compensated'] = False
                    stroke_to_draw['drift_applied'] = (0.0, 0.0)

                # Compute screen points
                p0 = stroke_to_draw.get('p0', (0.0, 0.0))
                p1 = stroke_to_draw.get('p1', p0)
                p2 = stroke_to_draw.get('p2', p1)

                screen_p0 = (p0[0] + ox, p0[1] + oy)
                screen_p1 = (p1[0] + ox, p1[1] + oy)
                screen_p2 = (p2[0] + ox, p2[1] + oy)
                stroke_to_draw['screen_p0'] = screen_p0
                stroke_to_draw['screen_p1'] = screen_p1
                stroke_to_draw['screen_p2'] = screen_p2

                steps = stroke_to_draw.get('steps', 20)
                duration = stroke_to_draw.get('duration', 0.0 if effective_speed == 'instant' else 0.1)

                # Actuate stroke via MotorSocketClient with automatic FastActuator fallback
                if not self.dry_run:
                    act_res = self.motor_client.bezier_stroke(
                        p0=screen_p0,
                        p1=screen_p1,
                        p2=screen_p2,
                        steps=steps,
                        duration=duration,
                        speed_mode=effective_speed
                    )
                    stroke_to_draw['actuator_result'] = act_res
                    if act_res.get('aborted'):
                        aborted = True
                        executed_strokes.append(stroke_to_draw)
                        break
                else:
                    stroke_to_draw['actuator_result'] = {'ok': True, 'aborted': False, 'dry_run': True}

                executed_strokes.append(stroke_to_draw)

            if progress_callback is not None:
                progress_callback({
                    'chunk_index': chunk_idx,
                    'chunks_count': chunks_count,
                    'executed_strokes': len(executed_strokes),
                    'total_strokes': total_strokes,
                    'current_drift': current_drift,
                    'progress_pct': round(len(executed_strokes) / max(1, total_strokes) * 100.0, 1)
                })

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return {
            'ok': not aborted,
            'aborted': aborted,
            'app_name': app_name,
            'tool_name': tool_name,
            'tool_activation_ms': round(tool_activation_ms, 3),
            'tool_activation': tool_act,
            'total_strokes': total_strokes,
            'chunks_count': chunks_count,
            'contemplation_glances': contemplation_glances,
            'drift_corrections': drift_corrections,
            'elapsed_ms': round(elapsed_ms, 3),
            'speed_mode': effective_speed,
            'current_drift': current_drift,
            'executed_strokes': executed_strokes,
            'glance_history': glance_history
        }


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS 3-Tier Hybrid Painting Orchestrator")
    parser.add_argument('--demo', type=str, default='football', choices=['football', 'rocket', 'starburst', 'kinematic_rig', 'hatching'],
                        help="Pre-configured semantic action goal demo")
    parser.add_argument('--canvas-origin', type=str, default='0,0',
                        help="Physical screen coordinate offset of canvas as 'x,y' (e.g. '360,243')")
    parser.add_argument('--image', type=str, default=None,
                        help="Optional path to canvas image. If omitted, generates synthetic canvas.")
    parser.add_argument('--dry-run', action='store_true',
                        help="Simulate grounding and planning without moving physical mouse")
    parser.add_argument('--speed-mode', type=str, default='instant',
                        choices=['instant', 'fast', 'human', 'slow_sketch'],
                        help="Execution speed mode: instant, fast, human (biological), or slow_sketch")
    parser.add_argument('--json', action='store_true',
                        help="Output full JSON execution report")
    parser.add_argument('--wobbly', action='store_true',
                        help="Use wobbly hand-drawn contour in synthetic canvas generation")
    parser.add_argument('--vqa-gate', action='store_true', help='Run CanvasVQAGate sensory inspection on strokes')
    parser.add_argument('--closed-loop', action='store_true',
                        help="Use ClosedLoopVisualPainter with real-time sensory servoing")
    parser.add_argument('--tool', type=str, default='select_pen_tool',
                        help="Drawing tool to activate via AppCheatSheetEngine (e.g. select_pen_tool, select_brush, select_eraser)")
    parser.add_argument('--app', type=str, default='figma',
                        help="Target app for cheat sheet resolution (figma, canva, apple_freeform)")
    args = parser.parse_args()

    origin_parts = list(map(float, args.canvas_origin.split(',')))
    canvas_origin = (origin_parts[0], origin_parts[1])

    # If no image provided, create synthetic canvas frame
    if args.image and os.path.exists(args.image):
        canvas_source = args.image
        print(f"🖼️ Using existing canvas frame: {args.image}")
    else:
        synthetic_path = "/tmp/hybrid_painter_canvas.png"
        create_synthetic_canvas(shape_type=args.demo, width=800, height=600, wobbly=args.wobbly, path=synthetic_path)
        canvas_source = synthetic_path
        print(f"🎨 Generated synthetic {args.demo} canvas frame at: {synthetic_path}")

    if args.closed_loop:
        painter = ClosedLoopVisualPainter(dry_run=args.dry_run, default_speed_mode=args.speed_mode)
        report = painter.execute_closed_loop_drawing(
            strokes=args.demo,
            app_name=args.app,
            canvas_origin=canvas_origin,
            speed_mode=args.speed_mode,
            tool_name=args.tool
        )
    else:
        orchestrator = HybridPaintingOrchestrator(dry_run=args.dry_run, default_speed_mode=args.speed_mode)
        report = orchestrator.ground_and_execute_chunk(
            semantic_goals=args.demo,
            canvas_img_or_path=canvas_source,
            canvas_origin=canvas_origin,
            speed_mode=args.speed_mode,
            enable_vqa_gate=args.vqa_gate
        )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("=" * 60)
        print("🎯 HYBRID PAINTER 3-TIER EXECUTION SUMMARY")
        print("=" * 60)
        print(f"  Demo Mode:        {args.demo.upper()}")
        print(f"  Speed Mode:       {report.get('speed_mode', 'instant').upper()}")
        print(f"  Canvas Origin:    {canvas_origin}")
        print(f"  Physical Center:  {report['landmarks']['center']}")
        print(f"  Bounding Rect:    {report['landmarks']['bounding_rect']}")
        print(f"  Strokes Planned:  {report['strokes_total']}")
        print(f"  Strokes Executed: {report['strokes_executed']}")
        print(f"  Status:           {'ABORTED' if report['aborted'] else 'COMPLETED'}")
        print(f"  Elapsed Time:     {report['elapsed_ms']} ms")
        print("\n  Grounded Seam Strokes:")
        for s in report['grounded_strokes']:
            p0_snap_str = f" [snapped: {s['p0_snap_dist']}px]" if s['p0_snapped'] else ""
            p2_snap_str = f" [snapped: {s['p2_snap_dist']}px]" if s['p2_snapped'] else ""
            print(f"    - {s['name']} (steps={s['steps']}, dur={s['duration']}s): {s['canvas_p0']}{p0_snap_str} -> {s['canvas_p2']}{p2_snap_str} (Screen: {s['screen_p0']} -> {s['screen_p2']})")
        print("=" * 60)


if __name__ == '__main__':
    main()
