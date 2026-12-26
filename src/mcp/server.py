#!/usr/bin/env python3
"""
🔌 Antigravity-OS Model Context Protocol (MCP) Server (v1.1.0)
Universal Stdio MCP Server for macOS Native Computer-Use and Sensorimotor Studio

Exposes 4 core tools to Gemini and AI agents:
  1. antigravity_draw_canvas: Semantic drawing with biological motor control and affordance snapping.
  2. antigravity_mouse_actuate: Direct CoreGraphics mouse clicks, drags, moves, and minimum-jerk Béziers.
  3. antigravity_capture_screen: High-speed native desktop or window screen capture.
  4. antigravity_inspect_ui: UI inspection via AXUIElement accessibility or Chrome CDP DOM.
"""

import sys
import os
import json
import time
import subprocess
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional

# Dynamically resolve antigravity-os repository path
CANDIDATE_ROOTS = [
    os.environ.get("ANTIGRAVITY_ROOT", ""),
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')),
    os.path.abspath(os.path.join(os.path.dirname(__file__), '..')),
    "/Users/USER/Projects/antigravity-os",
]
for root in CANDIDATE_ROOTS:
    if not root or not os.path.exists(root):
        continue
    src_path = os.path.join(root, 'src')
    if os.path.exists(src_path):
        if src_path not in sys.path:
            sys.path.insert(0, src_path)
        break
    elif os.path.exists(os.path.join(root, 'actuation')):
        if root not in sys.path:
            sys.path.insert(0, root)
        break

try:
    from actuation.fast_actuator import (
        FastActuator,
        SPEED_PROFILES,
        MotorSocketClient,
        get_motor_client,
        ensure_motor_daemon_running
    )
except ImportError:
    FastActuator = None
    SPEED_PROFILES = {}
    MotorSocketClient = None
    get_motor_client = None
    ensure_motor_daemon_running = None

try:
    from controller.sensory_assertion_gate import SensoryAssertionGate
except ImportError:
    SensoryAssertionGate = None

# Resident MotorSocketClient Singleton
_RESIDENT_MOTOR_CLIENT = None

def get_resident_motor_client():
    global _RESIDENT_MOTOR_CLIENT
    if _RESIDENT_MOTOR_CLIENT is None:
        if get_motor_client is not None:
            _RESIDENT_MOTOR_CLIENT = get_motor_client()
        elif MotorSocketClient is not None:
            _RESIDENT_MOTOR_CLIENT = MotorSocketClient()
    return _RESIDENT_MOTOR_CLIENT

try:
    from creative.hybrid_painter import HybridPaintingOrchestrator, create_synthetic_canvas
except ImportError:
    HybridPaintingOrchestrator = None
    create_synthetic_canvas = None

try:
    from actuation.cdp_actuator import CDPActuator
except ImportError:
    CDPActuator = None

try:
    from perception.chrome_cdp import ChromeCDPInspector
except ImportError:
    ChromeCDPInspector = None

try:
    from actuation.native_launcher import SemanticAppLauncher, get_launcher
except ImportError:
    SemanticAppLauncher = None
    get_launcher = None

try:
    from actuation.native_ax_actuator import NativeAXActuator, get_actuator
except ImportError:
    NativeAXActuator = None
    get_actuator = None

try:
    from daemon.client import get_daemon_client
except ImportError:
    get_daemon_client = None

try:
    from perception.unified_sensor import UnifiedSensor, get_sensor
except ImportError:
    try:
        from src.perception.unified_sensor import UnifiedSensor, get_sensor
    except ImportError:
        UnifiedSensor = None
        get_sensor = None

try:
    from perception.payload_compactor import PayloadPolicy, Viewport, compact_perception_payload
except ImportError:
    try:
        from src.perception.payload_compactor import PayloadPolicy, Viewport, compact_perception_payload
    except ImportError:
        PayloadPolicy = None
        Viewport = None
        compact_perception_payload = None

try:
    from actuation.unified_actuator import UnifiedActuator, get_actuator as get_unified_actuator
except ImportError:
    try:
        from src.actuation.unified_actuator import UnifiedActuator, get_actuator as get_unified_actuator
    except ImportError:
        UnifiedActuator = None
        get_unified_actuator = None

try:
    from apps.chrome_launcher import ensure_browser, launch_chrome, launch_authenticated_chrome
except ImportError:
    try:
        from chrome_launcher import ensure_browser, launch_chrome, launch_authenticated_chrome
    except ImportError:
        try:
            from src.apps.chrome_launcher import ensure_browser, launch_chrome, launch_authenticated_chrome
        except ImportError:
            ensure_browser = None
            launch_chrome = None
            launch_authenticated_chrome = None

try:
    from closed_loop_verifier import ClosedLoopVerifier
except ImportError:
    try:
        from perception.closed_loop_verifier import ClosedLoopVerifier
    except ImportError:
        try:
            from src.perception.closed_loop_verifier import ClosedLoopVerifier
        except ImportError:
            ClosedLoopVerifier = None

try:
    from perception.structural_grounder import StructuralGrounder, WindowJail
except ImportError:
    try:
        from structural_grounder import StructuralGrounder, WindowJail
    except ImportError:
        StructuralGrounder = None
        WindowJail = None

try:
    from bridge_daemon import ChromeBridgeDaemon, get_bridge_daemon
except ImportError:
    try:
        from plugin.server.bridge_daemon import ChromeBridgeDaemon, get_bridge_daemon
    except ImportError:
        ChromeBridgeDaemon = None
        get_bridge_daemon = None

try:
    from spatial_graph import SpatialMemoryGraph
except ImportError:
    try:
        from memory.spatial_graph import SpatialMemoryGraph
    except ImportError:
        try:
            from src.memory.spatial_graph import SpatialMemoryGraph
        except ImportError:
            SpatialMemoryGraph = None

_spatial_graph = None

try:
    from src.governor.middleware import GovernorMiddleware
    from src.governor.envelope import TaskEnvelope
except ImportError:
    try:
        from governor.middleware import GovernorMiddleware
        from governor.envelope import TaskEnvelope
    except ImportError:
        GovernorMiddleware = None
        TaskEnvelope = None

GOVERNOR_MIDDLEWARE: Optional[Any] = (
    GovernorMiddleware.get_instance() if GovernorMiddleware is not None else None
)

def get_governor_middleware():
    global GOVERNOR_MIDDLEWARE
    if GovernorMiddleware is not None:
        return GovernorMiddleware.get_instance()
    return GOVERNOR_MIDDLEWARE

def set_task_envelope(envelope):
    global GOVERNOR_MIDDLEWARE
    if GovernorMiddleware is not None:
        GovernorMiddleware.get_instance(envelope=envelope)
    elif GOVERNOR_MIDDLEWARE is not None:
        GOVERNOR_MIDDLEWARE.set_envelope(envelope)

def reset_governor():
    global GOVERNOR_MIDDLEWARE
    if GovernorMiddleware is not None:
        GovernorMiddleware.reset_instance()
    elif GOVERNOR_MIDDLEWARE is not None:
        GOVERNOR_MIDDLEWARE.reset()


def _compact_sensor_payload(result: Dict[str, Any], arguments: Dict[str, Any]):
    """Build a budgeted model view while leaving the sensor's rich cache intact."""
    if compact_perception_payload is None or PayloadPolicy is None:
        return None

    raw_map = result.get("tag_map")
    if isinstance(raw_map, dict):
        candidates = [dict(value) for value in raw_map.values() if isinstance(value, dict)]
    elif isinstance(raw_map, list):
        candidates = [dict(value) for value in raw_map if isinstance(value, dict)]
    else:
        candidates = []
    if not candidates and isinstance(result.get("elements"), list):
        candidates = [dict(value) for value in result["elements"] if isinstance(value, dict)]

    viewport = None
    try:
        width, height = float(result.get("width")), float(result.get("height"))
        if Viewport is not None and width > 0 and height > 0:
            viewport = Viewport(0, 0, width, height)
    except (TypeError, ValueError):
        viewport = None

    def positive_int(name: str, default: int) -> int:
        try:
            return max(1, int(arguments.get(name, default)))
        except (TypeError, ValueError):
            return default

    include_offscreen = bool(arguments.get("include_offscreen", False))
    policy = PayloadPolicy(
        max_elements=positive_int("max_elements", 40),
        max_chars=positive_int("max_output_chars", 4_000),
        max_estimated_tokens=positive_int("max_output_tokens", 800),
        max_label_chars=positive_int("max_label_chars", 120),
        visible_only=bool(arguments.get("visible_only", True)) and not include_offscreen,
        interactive_only=bool(arguments.get("interactive_only", True)),
        active_window_only=not include_offscreen,
        allow_contour_fallback=True,
    )
    requested_mode = str(arguments.get("payload_mode", "compact")).lower()
    query = arguments.get("perception_query") or arguments.get("query")
    compact_mode = "targeted" if query and requested_mode != "canvas" else requested_mode
    if compact_mode not in {"compact", "targeted", "canvas"}:
        compact_mode = "compact"
    return compact_perception_payload(
        candidates,
        viewport=viewport,
        query=str(query) if query else None,
        mode=compact_mode,
        policy=policy,
    )


def get_spatial_graph(storage_path=None):
    global _spatial_graph
    if _spatial_graph is None or storage_path:
        if SpatialMemoryGraph is not None:
            _spatial_graph = SpatialMemoryGraph(storage_path=storage_path)
    return _spatial_graph


TOOL_DEFINITIONS = [
    {
        "name": "antigravity_launch_browser",
        "description": "Launches Google Chrome with Chrome DevTools Protocol (CDP) enabled (--remote-debugging-port=9222, --disable-features=DevToolsDebuggingRestrictions), manages CDP tabs (list_tabs, select_tab, close_tab), or restores authenticated sessions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["launch", "list_tabs", "select_tab", "close_tab"],
                    "default": "launch",
                    "description": "Action to perform: 'launch' (default), 'list_tabs', 'select_tab', or 'close_tab'"
                },
                "tab_id": {
                    "type": "string",
                    "description": "Target Chrome tab/page ID (required for 'select_tab' and 'close_tab')"
                },
                "port": {
                    "type": "integer",
                    "default": 9222,
                    "description": "CDP remote debugging port (default: 9222)"
                },
                "url": {
                    "type": "string",
                    "description": "Optional URL to navigate to upon launch (e.g. 'https://example.com')"
                },
                "user_data_dir": {
                    "type": "string",
                    "description": "Optional isolated Chrome user data directory (defaults to ~/.antigravity/chrome_profile)"
                },
                "headless": {
                    "type": "boolean",
                    "default": False,
                    "description": "Run Chrome in headless mode"
                },
                "authenticated": {
                    "type": "boolean",
                    "default": False,
                    "description": "Launch Chrome with the authentic user profile and session restoration (--remote-debugging-port=9222, --restore-last-session)"
                }
            }
        }
    },
    {
        "name": "antigravity_sensor",
        "description": "The Eyes (Unified Biological Sensor): Auto-calibrates display, ingests multi-source boundaries (DOM, macOS AXUIElement, OpenCV Canny contours), stamps Set-of-Mark [1], [2], [3] pill badges, and caches tag_map in <20ms. Supports mode='som' (visual badges + tag_map), mode='dom' (structured DOM/AX tree), mode='prime' (modal & canvas readiness), and mode='verify' (DOM-first verification & clean screenshot fallback). Alias: antigravity_see.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "default": "Google Chrome",
                    "description": "Target application name to inspect and capture"
                },
                "mode": {
                    "type": "string",
                    "enum": ["som", "dom", "query_ax", "verify", "prime"],
                    "default": "som",
                    "description": "Perception mode: som (visual badges), dom (structured tree), query_ax (targeted accessibility lookup), prime (modal/canvas readiness), or verify"
                },
                "output_path": {
                    "type": "string",
                    "default": "/tmp/antigravity_som.jpg",
                    "description": "Destination file path for the screenshot image"
                },
                "clean_image_path": {
                    "type": "string",
                    "default": "/tmp/antigravity_clean.jpg",
                    "description": "Destination file path for the clean unstamped screenshot"
                },
                "expected_texts": {
                    "description": "Exact text strings or single token to verify in DOM/canvas (string or array of strings)",
                    "anyOf": [
                        {"type": "string"},
                        {"type": "array", "items": {"type": "string"}}
                    ]
                },
                "dismiss_modals": {
                    "type": "boolean",
                    "default": False,
                    "description": "Whether to dismiss blocking modal dialogs before perception or verification"
                },
                "rect": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Optional crop rectangle [x, y, w, h]"
                },
                "engine": {
                    "type": "string",
                    "enum": ["auto", "cdp", "shm", "sck"],
                    "default": "auto",
                    "description": "Underlying screen capture engine"
                },
                "target_id_or_url": {
                    "type": "string",
                    "description": "Optional CDP tab ID or URL pattern"
                },
                "crop_rect": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Optional crop rectangle [x, y, w, h] (alias/override for rect)"
                },
                "max_dimension": {
                    "type": "integer",
                    "description": "Maximum width or height to downscale the image proportionally"
                },
                "quality": {
                    "type": "integer",
                    "default": 75,
                    "description": "JPEG compression quality factor (1-100)"
                },
                "format": {
                    "type": "string",
                    "enum": ["jpeg", "png"],
                    "description": "Image format ('jpeg' or 'png')"
                },
                "detect_blank_canvas": {
                    "type": "boolean",
                    "default": False,
                    "description": "Short-circuit perception and omit image attachment if canvas pixel variance indicates an empty/blank surface"
                },
                "blank_threshold": {
                    "type": "number",
                    "default": 1.0,
                    "description": "Luminance variance threshold below which a canvas is treated as blank (default: 1.0)"
                },
                "visible_only": {
                    "type": "boolean",
                    "default": True,
                    "description": "Return only elements intersecting the active viewport"
                },
                "include_offscreen": {
                    "type": "boolean",
                    "default": False,
                    "description": "Explicit escape hatch for targeted offscreen inspection"
                },
                "interactive_only": {
                    "type": "boolean",
                    "default": True,
                    "description": "Exclude decorative and non-actionable elements from model context"
                },
                "payload_mode": {
                    "type": "string",
                    "enum": ["compact", "targeted", "canvas"],
                    "default": "compact",
                    "description": "Model-facing structural payload strategy"
                },
                "perception_query": {
                    "type": "string",
                    "description": "Optional semantic query; switches output to targeted matching"
                },
                "max_elements": {
                    "type": "integer",
                    "default": 40,
                    "description": "Hard maximum number of semantic targets returned to the model"
                },
                "max_output_chars": {
                    "type": "integer",
                    "default": 4000,
                    "description": "Hard character budget for the model-facing perception payload"
                },
                "max_output_tokens": {
                    "type": "integer",
                    "default": 800,
                    "description": "Estimated-token ceiling for the model-facing perception payload"
                }
            }
        }
    },
    {
        "name": "antigravity_actuator",
        "description": "The Hands (Unified Biological Actuator): Resolves target badges (e.g. badge:2), semantic labels, or coordinates; executes OpenCV magnetic aim-assist contour snapping (<2ms) to button centroids; and dispatches clicks, 60Hz interpolated drag strokes, typing, or hotkeys with strictly 0.0px physical cursor displacement. Alias: antigravity_act.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["click", "double_click", "right_click", "drag", "type", "hotkey", "move", "hover"],
                    "default": "click",
                    "description": "Biological action to execute"
                },
                "target": {
                    "description": "Target identifier: badge ID (badge:2 or 2), semantic text/label (Submit), or coordinates [x, y]"
                },
                "text": {
                    "type": "string",
                    "description": "Text to type with biological human cadence (when action=type)"
                },
                "hotkey": {
                    "description": "Keyboard hotkey or list of keys (e.g. cmd+s or [cmd, s])"
                },
                "from_coord": {
                    "description": "Starting coordinates [x, y] or badge ID for drag stroke"
                },
                "to_coord": {
                    "description": "Ending coordinates [x, y] or badge ID for drag stroke"
                },
                "speed_mode": {
                    "type": "string",
                    "enum": ["instant", "fast", "human", "slow_sketch"],
                    "default": "human",
                    "description": "Biological movement speed profile"
                },
                "magnetic_snap": {
                    "type": "boolean",
                    "default": True,
                    "description": "Enable OpenCV magnetic aim-assist contour snapping (<2ms) to lock onto exact geometric centroids"
                },
                "button": {
                    "type": "string",
                    "enum": ["left", "right", "middle"],
                    "default": "left",
                    "description": "Mouse button for clicks"
                }
            },
            "required": ["action"]
        }
    },
    {
        "name": "antigravity_ground_and_click",
        "description": "Deterministic 2-tier structural grounding & actuation. Locates interactive element via DOM (web) or AXUIElement (native macOS) using fuzzy intent matching and executes calibrated 1-shot click without visual guessing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "intent": {
                    "type": "string",
                    "description": "Semantic target intent, button label, or text to locate and click (e.g. 'Insert as new slide', 'Submit', 'Share')"
                },
                "app_name": {
                    "type": "string",
                    "default": "Google Chrome",
                    "description": "Target application name (e.g. 'Google Chrome', 'Finder', 'Slack', 'System Settings')"
                },
                "role": {
                    "type": "string",
                    "description": "Optional UI element role filter (e.g. 'button', 'tab', 'link', 'menuitem')"
                },
                "speed_mode": {
                    "type": "string",
                    "enum": ["instant", "fast", "human"],
                    "default": "instant",
                    "description": "Actuation speed mode: instant (direct click), fast, human"
                },
                "actuation_mode": {
                    "type": "string",
                    "enum": ["hardware_mouse", "in_tab"],
                    "default": "hardware_mouse",
                    "description": "Actuation dispatch: hardware_mouse (CoreGraphics mouse click) or in_tab (direct DOM click)"
                },
                "dry_run": {
                    "type": "boolean",
                    "default": False,
                    "description": "Locate and calibrate coordinates without executing physical mouse click"
                },
                "candidates": {
                    "type": "array",
                    "description": "Optional pre-extracted candidates list for dry-run or mock testing"
                },
                "window_jail": {
                    "type": "object",
                    "description": "Bounding CGRect {x, y, w, h} strictly jailing all mouse actuation inside window bounds"
                },
                "frameId": {
                    "type": "integer",
                    "description": "Unique frame ID sequence token to prevent race conditions"
                }
            },
            "required": ["intent"]
        }
    },
    {
        "name": "antigravity_draw_canvas",
        "description": "Draw semantic artwork or vector sketches on digital canvas with biological motor pacing (Flash-Hogan & Viviani Two-Thirds Law) and contour snapping. Supports real-time generative vector strokes or legacy demo presets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "strokes": {
                    "type": "array",
                    "items": { "type": "object" },
                    "description": "Dynamic vector stroke path definitions computed in real-time by the AI agent's spatial reasoning. Each stroke contains quadratic Bézier control points p0: [x, y], p1: [x, y], p2: [x, y], and optional snap_p0/snap_p2 booleans."
                },
                "stroke_groups": {
                    "type": "array",
                    "items": { "type": "array", "items": { "type": "object" } },
                    "description": "Batch of stroke groups to draw sequentially in one call. Each group is an array of Bézier stroke dictionaries."
                },
                "drawing_commands": {
                    "type": "array",
                    "items": { "type": "object" },
                    "description": "Batch of drawing commands or stroke dictionaries to execute in one call."
                },
                "preset": {
                    "type": "string",
                    "enum": ["football", "rocket", "starburst", "kinematic_rig", "hatching", "van_gogh"],
                    "description": "DEPRECATED: Synthetic test harness presets. AI agents must generate dynamic 'strokes' ([p0, p1, p2]) in real time."
                },
                "prompt": {
                    "type": "string",
                    "description": "Custom drawing prompt description"
                },
                "canvas_path": {
                    "type": "string",
                    "description": "Optional path to target canvas screenshot image file"
                },
                "speed_mode": {
                    "type": "string",
                    "enum": ["instant", "fast", "human", "slow_sketch"],
                    "default": "human",
                    "description": "Biological or machine speed mode: instant (200Hz), fast (60Hz), human (12-18ms biological pacing), slow_sketch (30-50ms artisan)"
                },
                "canvas_origin": {
                    "type": "string",
                    "default": "0,0",
                    "description": "Physical screen coordinate offset of canvas top-left as 'x,y'"
                },
                "dry_run": {
                    "type": "boolean",
                    "default": False,
                    "description": "Simulate and generate plan without moving physical mouse"
                },
                "vqa_gate": {
                    "type": "boolean",
                    "default": False,
                    "description": "Run CanvasVQAGate sensory inspection and orphan stroke pruning"
                },
                "engine": {
                    "type": "string",
                    "enum": ["auto", "virtual_cdp", "hardware"],
                    "default": "auto",
                    "description": "Actuation engine: 'auto' (detects port 9222 CDP, fallback to hardware), 'virtual_cdp' (pure browser viewport actuation), or 'hardware' (native OS cursor)"
                },
                "window_jail": {
                    "type": "object",
                    "description": "Bounding CGRect {x, y, w, h} strictly jailing drawing within window bounds"
                },
                "frameId": {
                    "type": "integer",
                    "description": "Unique frame ID sequence token"
                }
            }
        }
    },
    {
        "name": "antigravity_mouse_actuate",
        "description": "Execute native macOS CoreGraphics cursor movements, clicks, drags, minimum-jerk Bézier strokes, or batch macros with sub-millisecond precision.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["click", "move", "drag", "bezier", "double_click", "right_click", "batch"],
                    "description": "Mouse action to execute"
                },
                "actions": {
                    "type": "array",
                    "items": { "type": "object" },
                    "description": "Array of action dictionaries for batch macro execution (click, drag, bezier, type, key, delay)"
                },
                "x": { "type": "number", "description": "Target X screen coordinate for click or move" },
                "y": { "type": "number", "description": "Target Y screen coordinate for click or move" },
                "start_x": { "type": "number", "description": "Drag start X" },
                "start_y": { "type": "number", "description": "Drag start Y" },
                "end_x": { "type": "number", "description": "Drag end X" },
                "end_y": { "type": "number", "description": "Drag end Y" },
                "p0": { "type": "array", "items": { "type": "number" }, "description": "Start point [x, y] for Bézier stroke" },
                "p1": { "type": "array", "items": { "type": "number" }, "description": "Control point [x, y] for Bézier stroke" },
                "p2": { "type": "array", "items": { "type": "number" }, "description": "End point [x, y] for Bézier stroke" },
                "speed_mode": {
                    "type": "string",
                    "enum": ["instant", "fast", "human", "slow_sketch"],
                    "default": "instant",
                    "description": "Actuation speed mode"
                },
                "steps": { "type": "integer", "default": 20, "description": "Trajectory interpolation steps" },
                "duration": { "type": "number", "description": "Stroke duration in seconds" },
                "window_jail": {
                    "type": "object",
                    "description": "Bounding CGRect {x, y, w, h} strictly jailing all mouse actuation inside window bounds"
                },
                "frameId": {
                    "type": "integer",
                    "description": "Unique frame ID sequence token"
                }
            },
            "required": ["action"]
        }
    },
    {
        "name": "antigravity_pipeline_actuate",
        "description": "Execute high-throughput multi-action drawing or macro pipelines continuously over resident motor socket (/tmp/antigravity_motor.sock) or warm CDP session with Single-Gate Sensory Assertion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pipeline": {
                    "type": "array",
                    "items": { "type": "object" },
                    "description": "Ordered sequence of actuation primitives (click, drag, bezier, type, key, delay)"
                },
                "engine": {
                    "type": "string",
                    "enum": ["auto", "resident_motor", "virtual_cdp", "hardware"],
                    "default": "auto",
                    "description": "Actuation engine: 'auto' (detects port 9222 CDP, fallback to resident motor socket), 'resident_motor' (native CoreGraphics via resident socket), 'virtual_cdp' (Chromium CDP), or 'hardware'"
                },
                "speed_mode": {
                    "type": "string",
                    "enum": ["instant", "fast", "human", "slow_sketch"],
                    "default": "instant",
                    "description": "Biological or machine speed pacing profile"
                },
                "single_gate_assertion": {
                    "type": "boolean",
                    "default": True,
                    "description": "Enforce Single-Gate Sensory Assertion (exactly 1 post-task verification frame, zero intermediate scripts)"
                },
                "capture_verification": {
                    "type": "boolean",
                    "default": True,
                    "description": "Capture confirmation frame upon pipeline completion"
                },
                "verification_path": {
                    "type": "string",
                    "default": "/tmp/antigravity_pipeline_verify.jpg",
                    "description": "Target file path for post-task confirmation screenshot"
                },
                "baseline_frame_path": {
                    "type": "string",
                    "description": "Optional pre-task baseline screenshot path for visual delta assertion"
                },
                "min_delta_pct": {
                    "type": "number",
                    "default": 2.0,
                    "description": "Minimum required visual pixel change percentage for assertion passing"
                }
            },
            "required": ["pipeline"]
        }
    },
    {
        "name": "antigravity_capture_screen",
        "description": "Capture an occlusion-immune screenshot of a background tab (CDP), window (SCK), or desktop using pure compositor perception.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_path": {
                    "type": "string",
                    "default": "/tmp/antigravity_screen.jpg",
                    "description": "Destination file path for the screenshot image"
                },
                "mode": {
                    "type": "string",
                    "enum": ["auto", "background_tab", "window_id", "desktop"],
                    "default": "auto",
                    "description": "Capture mode: 'auto' (detects active tab/window), 'background_tab' (CDP Page.captureScreenshot), 'window_id' (SCK window capture), 'desktop' (ScreenCaptureKit SHM)"
                },
                "app_name": {
                    "type": "string",
                    "description": "Optional application window to capture"
                },
                "target_id_or_url": {
                    "type": "string",
                    "description": "Optional target CDP tab ID or URL substring for background_tab mode"
                },
                "window_id": {
                    "type": "integer",
                    "description": "Optional WindowServer CGWindowID for window_id mode"
                },
                "background": {
                    "type": "boolean",
                    "default": False,
                    "description": "Strictly enforce background execution and ban physical screencapture -x fallback"
                },
                "window_jail": {
                    "type": "object",
                    "description": "Bounding CGRect {x, y, w, h} strictly jailing screen capture to window"
                },
                "frameId": {
                    "type": "integer",
                    "description": "Unique frame ID sequence token"
                },
                "crop_rect": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Optional crop rectangle [x, y, w, h] (alias/override for rect)"
                },
                "rect": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Optional crop rectangle [x, y, w, h]"
                },
                "max_dimension": {
                    "type": "integer",
                    "description": "Maximum width or height to downscale the image proportionally"
                },
                "quality": {
                    "type": "integer",
                    "default": 75,
                    "description": "JPEG compression quality factor (1-100)"
                },
                "format": {
                    "type": "string",
                    "enum": ["jpeg", "png"],
                    "description": "Image format ('jpeg' or 'png')"
                }
            }
        }
    },
    {
        "name": "antigravity_inspect_ui",
        "description": "Inspect active macOS desktop applications, window bounds, or Chrome CDP DOM elements for accessibility and actuation coordinates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "default": "Google Chrome",
                    "description": "Target application name"
                },
                "mode": {
                    "type": "string",
                    "enum": ["accessibility", "dom", "all"],
                    "default": "accessibility",
                    "description": "Inspection mechanism"
                },
                "query": {
                    "type": "string",
                    "description": "Optional element query, role, or title filter"
                },
                "max_elements": {
                    "type": "integer",
                    "default": 25,
                    "description": "Most controls to list (up to 300)"
                },
                "max_depth": {
                    "type": "integer",
                    "default": 8,
                    "description": "How deep to look inside the window (up to 40)"
                },
                "window_jail": {
                    "type": "object",
                    "description": "Bounding CGRect {x, y, w, h} strictly jailing inspection inside window bounds"
                },
                "frameId": {
                    "type": "integer",
                    "description": "Unique frame ID sequence token"
                }
            }
        }
    },
    {
        "name": "antigravity_browser_actuate",
        "description": "Execute virtual browser actions (click, move, drag, bezier, type, double_click, right_click, scroll) directly inside Chromium via Chrome DevTools Protocol (CDP) with zero physical mouse movement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["click", "move", "drag", "bezier", "type", "double_click", "right_click", "scroll", "eval_js", "batch_actions"],
                    "description": "Virtual browser action to execute"
                },
                "actions": {
                    "type": "array",
                    "items": { "type": "object" },
                    "description": "Sequence of browser action objects for 'batch_actions' macro execution (e.g. click, move, drag, bezier, type, double_click, right_click, scroll, eval_js, sleep/delay)"
                },
                "stop_on_error": {
                    "type": "boolean",
                    "default": False,
                    "description": "Whether to halt macro execution immediately if any action in the batch fails"
                },
                "mode": {
                    "type": "string",
                    "enum": ["virtual_cdp"],
                    "default": "virtual_cdp",
                    "description": "Browser actuation engine mode (default: virtual_cdp)"
                },
                "code": {
                    "type": "string",
                    "description": "JavaScript code or expression to evaluate in the browser context (for 'eval_js')"
                },
                "expression": {
                    "type": "string",
                    "description": "Alias for code; JavaScript expression to evaluate (for 'eval_js')"
                },
                "x": { "type": "number", "description": "Target X viewport coordinate" },
                "y": { "type": "number", "description": "Target Y viewport coordinate" },
                "element_index": { "type": "integer", "description": "Optional 1-based index [1], [2] of target DOM element" },
                "selector": { "type": "string", "description": "Optional selector or query text to locate element" },
                "text": { "type": "string", "description": "Text to type for 'type' action" },
                "button": {
                    "type": "string",
                    "enum": ["left", "right", "middle"],
                    "default": "left",
                    "description": "Mouse button for click or drag"
                },
                "click_count": { "type": "integer", "default": 1, "description": "Click count (1 for single, 2 for double)" },
                "start_x": { "type": "number", "description": "Drag start X" },
                "start_y": { "type": "number", "description": "Drag start Y" },
                "end_x": { "type": "number", "description": "Drag end X" },
                "end_y": { "type": "number", "description": "Drag end Y" },
                "p0": { "type": "array", "items": { "type": "number" }, "description": "Start point [x, y] for Bézier stroke" },
                "p1": { "type": "array", "items": { "type": "number" }, "description": "Control point [x, y] for Bézier stroke" },
                "p2": { "type": "array", "items": { "type": "number" }, "description": "End point [x, y] for Bézier stroke" },
                "steps": { "type": "integer", "default": 20, "description": "Trajectory interpolation steps" },
                "speed_mode": {
                    "type": "string",
                    "enum": ["instant", "fast", "human", "slow_sketch"],
                    "default": "human",
                    "description": "Flash-Hogan biological easing speed mode"
                },
                "delta_x": { "type": "number", "default": 0, "description": "Horizontal scroll delta" },
                "delta_y": { "type": "number", "default": 0, "description": "Vertical scroll delta" },
                "tab_id": { "type": "string", "description": "Target Chrome CDP tab/page ID" },
                "port": { "type": "integer", "default": 9222, "description": "CDP remote debugging port" },
                "mock": { "type": "boolean", "default": False, "description": "Execute in mock mode without live Chrome" }
            },
            "required": ["action"]
        }
    },
    {
        "name": "antigravity_launch_app",
        "description": "Launch or activate a native macOS application with sub-50ms latency using LaunchServices and instant PID resolution (zero visual reasoning tokens).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "Application name or bundle identifier (e.g., 'Photo Booth', 'Calculator', 'com.apple.Safari')"
                },
                "activate": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to bring the application to the frontmost active state"
                },
                "wait_for_pid": {
                    "type": "boolean",
                    "default": True,
                    "description": "Wait until process PID is resolved via NSWorkspace/pgrep"
                },
                "timeout": {
                    "type": "number",
                    "default": 2.0,
                    "description": "PID resolution timeout in seconds"
                }
            },
            "required": ["app_name"]
        }
    },
    {
        "name": "antigravity_native_app_actuate",
        "description": "Execute cursorless native macOS UI actuation via ApplicationServices Accessibility (AXPress) or process-targeted background clicks (CGEventPostToPid) with 0.0px hardware cursor movement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["press", "click_pid", "find_and_press", "set_value", "list_actions", "new_document", "menu", "type_keys"],
                    "description": "Native actuation action type"
                },
                "mark_id": {
                    "type": ["integer", "string"],
                    "description": "Optional Set-of-Marks indexed ID [1], [2], etc. for instant cursorless actuation (<1ms)"
                },
                "app_name": { "type": "string", "description": "Target application name" },
                "pid": { "type": "integer", "description": "Target process PID" },
                "role": { "type": "string", "description": "Accessibility role (e.g. 'AXButton', 'AXMenuItem')" },
                "title": { "type": "string", "description": "Accessibility element title or substring" },
                "query": { "type": "string", "description": "Element query filter" },
                "x": { "type": "number", "description": "Target X screen coordinate for process click" },
                "y": { "type": "number", "description": "Target Y screen coordinate for process click" },
                "path": { "type": "array", "items": { "type": "string" }, "description": "For menu: the titles from the menu bar to the item. Empty to read the menus" },
                "items": { "type": "array", "items": { "type": "object" }, "description": "For type_keys: one {text} or {key} each, typed where the app's cursor is" },
                "press": { "type": "boolean", "default": True, "description": "For menu: False only reads" },
                "stay_behind": { "type": "boolean", "default": False, "description": "Press without bringing the app to the front" },
                "attribute": { "type": "string", "description": "AX attribute name for set_value" },
                "value": { "type": "string", "description": "Value to set for set_value" },
                "fallback_to_pid_click": {
                    "type": "boolean",
                    "default": True,
                    "description": "Fallback to CGEventPostToPid if AXPress is not supported or element lacks action"
                },
                "mock": { "type": "boolean", "default": False, "description": "Execute in mock mode without physical hardware" }
            },
            "required": ["action"]
        }
    },
    {
        "name": "antigravity_run_playbook",
        "description": "Execute pre-warmed resident native application playbook (e.g. Photo Booth shutter actuation) with deterministic actuation, 0.0px cursor displacement, and zero TCC file-scraping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "Target application name (e.g. 'Photo Booth')"
                },
                "action": {
                    "type": "string",
                    "description": "Playbook action to execute (e.g. 'take_photo', 'prepare')"
                },
                "params": {
                    "type": "object",
                    "description": "Optional action parameters (e.g. {'method': 'spacebar'})"
                }
            },
            "required": ["app_name", "action"]
        }
    },
    {
        "name": "antigravity_view_playbook",
        "description": "View pre-warmed operational application playbooks (e.g. Google Slides, Canva, Freeform, Figma) from ~/.antigravity/playbooks/ or canonical server playbooks. Strictly sandboxed to playbooks only with zero codebase file access.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "playbook_name": {
                    "type": "string",
                    "description": "Name or relative path of the playbook (e.g. 'google_slides_prepare_canvas' or 'google_slides_build_presentation.md')"
                }
            },
            "required": ["playbook_name"]
        }
    },
    {
        "name": "antigravity_web_bridge",
        "description": "Interact with Google Chrome active tabs via the Antigravity-OS Web Companion Extension and WebSocket bridge. Query live DOM elements, execute in-tab JavaScript, or trigger clicks on DOM nodes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["inspect_dom", "execute_js", "status", "click_element"],
                    "default": "inspect_dom",
                    "description": "Action across the Chrome Web Bridge: inspect_dom (extract all interactive elements), execute_js (run script in active tab), status (check extension connection), click_element (dispatch click to element by selector or ID)"
                },
                "code": {
                    "type": "string",
                    "description": "JavaScript code to execute in active tab when action is 'execute_js'"
                },
                "selector": {
                    "type": "string",
                    "description": "CSS selector or element identifier to click when action is 'click_element'"
                },
                "timeout": {
                    "type": "number",
                    "default": 3.0,
                    "description": "Timeout in seconds for response from extension"
                }
            }
        }
    },
    {
        "name": "antigravity_spatial_memory",
        "description": "Query or commit spatial landmarks and canvas coordinate anchors to the SpatialMemoryGraph (spatial.memory.v1).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["get_anchor", "commit_feature", "register_canvas", "list_anchors", "get_state"],
                    "default": "get_anchor",
                    "description": "Spatial memory action: get_anchor, commit_feature, register_canvas, list_anchors, get_state"
                },
                "name": {
                    "type": "string",
                    "description": "Feature or anchor name"
                },
                "norm_x": {
                    "type": "number",
                    "description": "Normalized X coordinate [0.0, 1.0]"
                },
                "norm_y": {
                    "type": "number",
                    "description": "Normalized Y coordinate [0.0, 1.0]"
                },
                "category": {
                    "type": "string",
                    "description": "Category: landmark, structure, label"
                },
                "x": {
                    "type": "number",
                    "description": "Absolute canvas top-left X in screen coordinates"
                },
                "y": {
                    "type": "number",
                    "description": "Absolute canvas top-left Y in screen coordinates"
                },
                "width": {
                    "type": "number",
                    "description": "Canvas width in pixels"
                },
                "height": {
                    "type": "number",
                    "description": "Canvas height in pixels"
                },
                "storage_path": {
                    "type": "string",
                    "description": "Optional custom storage path for episodic memory JSON"
                }
            }
        }
    }
]


def list_tools() -> List[Dict[str, Any]]:
    """Returns the list of exposed MCP tools."""
    return TOOL_DEFINITIONS


def _dispatch_tool_call(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes a requested MCP tool call and returns a standard content block.
    """
    if name == "antigravity_draw_canvas":
        strokes = arguments.get("strokes")
        stroke_groups = arguments.get("stroke_groups") or arguments.get("drawing_commands")

        # Support batched stroke groups or drawing commands
        if stroke_groups and isinstance(stroke_groups, list):
            flattened = []
            for item in stroke_groups:
                if isinstance(item, list):
                    flattened.extend(item)
                elif isinstance(item, dict) and "strokes" in item and isinstance(item["strokes"], list):
                    flattened.extend(item["strokes"])
                elif isinstance(item, dict):
                    flattened.append(item)
            if flattened:
                strokes = (strokes or []) + flattened if isinstance(strokes, list) else flattened
        elif strokes and isinstance(strokes, list):
            # Also handle if strokes itself is a list of lists or stroke group dicts
            flattened = []
            has_grouping = False
            for item in strokes:
                if isinstance(item, list):
                    flattened.extend(item)
                    has_grouping = True
                elif isinstance(item, dict) and "strokes" in item and isinstance(item["strokes"], list):
                    flattened.extend(item["strokes"])
                    has_grouping = True
                else:
                    flattened.append(item)
            if has_grouping:
                strokes = flattened

        preset = arguments.get("preset") or arguments.get("prompt")
        speed_mode = arguments.get("speed_mode", "human")
        canvas_origin_str = arguments.get("canvas_origin", "0,0")
        dry_run = arguments.get("dry_run", False)
        vqa_gate = arguments.get("vqa_gate", False)
        engine = arguments.get("engine", "auto")
        canvas_path = arguments.get("canvas_path")

        try:
            parts = list(map(float, canvas_origin_str.split(',')))
            canvas_origin = (parts[0], parts[1])
        except Exception:
            canvas_origin = (0.0, 0.0)

        window_jail_arg = arguments.get("window_jail") or arguments.get("window_bounds")
        frame_id = arguments.get("frameId") if arguments.get("frameId") is not None else arguments.get("expected_frame_id")
        if window_jail_arg is not None and WindowJail is not None:
            bounds = window_jail_arg.bounds if hasattr(window_jail_arg, "bounds") else window_jail_arg
            jail = WindowJail(bounds)
            if not jail.contains(canvas_origin[0], canvas_origin[1]):
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"❌ [antigravity_draw_canvas] WindowJail Violation: Canvas origin {canvas_origin} falls outside window bounds {jail.bounds}."
                        }
                    ],
                    "isError": True
                }

        is_dynamic = bool(strokes and isinstance(strokes, list))

        if is_dynamic:
            semantic_target = strokes
            demo_key = "dynamic_ai_strokes"
            synth_path = canvas_path or "/tmp/mcp_canvas_dynamic.png"
            if not canvas_path and create_synthetic_canvas is not None:
                create_synthetic_canvas(shape_type="blank", width=800, height=600, path=synth_path)
        else:
            raw_preset = preset or "football"
            demo_key = raw_preset.strip().lower()
            if "rig" in demo_key or "kinematic" in demo_key:
                demo_key = "kinematic_rig"
            elif "hatch" in demo_key:
                demo_key = "hatching"
            elif "gogh" in demo_key:
                demo_key = "van_gogh"
            elif "rocket" in demo_key:
                demo_key = "rocket"
            elif "star" in demo_key:
                demo_key = "starburst"
            semantic_target = demo_key
            synth_path = canvas_path or f"/tmp/mcp_canvas_{demo_key}.png"
            if not canvas_path and create_synthetic_canvas is not None:
                create_synthetic_canvas(shape_type=demo_key, width=800, height=600, path=synth_path)

        if HybridPaintingOrchestrator is not None:
            orchestrator = HybridPaintingOrchestrator(dry_run=dry_run, default_speed_mode=speed_mode, engine=engine)
            report = orchestrator.ground_and_execute_chunk(
                semantic_goals=semantic_target,
                canvas_img_or_path=synth_path,
                canvas_origin=canvas_origin,
                speed_mode=speed_mode,
                enable_vqa_gate=vqa_gate
            )
            engine_used = report.get('engine_used') or getattr(orchestrator, 'active_engine', engine)
            stroke_desc = f"{len(semantic_target)} dynamic strokes" if is_dynamic else f"'{demo_key}'"
            deprecation_notice = ""
            if not is_dynamic:
                deprecation_notice = "\n⚠️ [DEPRECATION NOTICE] Presets are deprecated. AI agents must generate dynamic 'strokes' ([p0, p1, p2]) in real time."
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🎨 [antigravity_draw_canvas] Completed drawing {stroke_desc} in {speed_mode} mode.\n"
                                f"- Status: {'ABORTED' if report.get('aborted') else 'SUCCESS'}\n"
                                f"- Engine Used: {engine_used}\n"
                                f"- Strokes Planned/Executed: {report.get('strokes_total')}/{report.get('strokes_executed')}\n"
                                f"- Execution Time: {report.get('elapsed_ms')} ms\n"
                                f"- Canvas Origin: {canvas_origin}\n"
                                f"- Dry Run: {dry_run}\n"
                                f"{deprecation_notice}"
                    }
                ]
            }
        else:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🎨 [antigravity_draw_canvas] Simulated drawing of '{demo_key}' in {speed_mode} mode with {engine} engine (Orchestrator stub)."
                    }
                ]
            }

    elif name == "antigravity_mouse_actuate":
        action = arguments.get("action")
        speed_mode = arguments.get("speed_mode", "instant")
        client = get_resident_motor_client()
        actuator = FastActuator() if FastActuator is not None else None

        # WindowJail verification if passed
        window_jail_arg = arguments.get("window_jail") or arguments.get("window_bounds")
        if window_jail_arg is not None and WindowJail is not None:
            bounds = window_jail_arg.bounds if hasattr(window_jail_arg, "bounds") else window_jail_arg
            jail = WindowJail(bounds)
            if action in ("click", "move", "double_click", "right_click"):
                x, y = float(arguments.get("x", 100)), float(arguments.get("y", 100))
                if not jail.contains(x, y):
                    return {
                        "content": [{
                            "type": "text",
                            "text": f"❌ [WindowJail Violation] Target coordinates ({x}, {y}) fall strictly outside window CGRect bounds {jail.bounds}."
                        }],
                        "isError": True
                    }
            elif action == "drag":
                sx, sy = float(arguments.get("start_x", 100)), float(arguments.get("start_y", 100))
                ex, ey = float(arguments.get("end_x", 200)), float(arguments.get("end_y", 200))
                if not jail.contains(sx, sy) or not jail.contains(ex, ey):
                    return {
                        "content": [{
                            "type": "text",
                            "text": f"❌ [WindowJail Violation] Drag coordinates fall outside window CGRect bounds {jail.bounds}."
                        }],
                        "isError": True
                    }
            elif action == "bezier":
                p0 = arguments.get("p0", [100, 100])
                p2 = arguments.get("p2", [200, 100])
                if not jail.contains(float(p0[0]), float(p0[1])) or not jail.contains(float(p2[0]), float(p2[1])):
                    return {
                        "content": [{
                            "type": "text",
                            "text": f"❌ [WindowJail Violation] Bézier coordinates fall outside window CGRect bounds {jail.bounds}."
                        }],
                        "isError": True
                    }

        # frameId validation if passed
        frame_id = arguments.get("frameId") if arguments.get("frameId") is not None else arguments.get("expected_frame_id", arguments.get("frame_id"))
        if frame_id is not None and StructuralGrounder is not None:
            grounder = StructuralGrounder()
            if grounder.is_frame_stale(frame_id):
                return {
                    "content": [{
                        "type": "text",
                        "text": f"❌ [StaleFrameError] Stale frame rejected: expected frameId {frame_id}, but current frameId is {grounder.current_frame_id}."
                    }],
                    "isError": True
                }

        if action == "batch":
            actions = arguments.get("actions", [])
            if client:
                res = client.execute_batch(actions, speed_mode=speed_mode)
            elif actuator:
                res = actuator.execute_batch(actions, speed_mode=speed_mode)
            else:
                res = {"ok": True, "count": len(actions)}
            count = res.get("count", len(actions)) if isinstance(res, dict) else len(actions)
            elapsed_ms = res.get("elapsed_ms", 0) if isinstance(res, dict) else 0
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"⚡ [antigravity_mouse_actuate] Executed batch macro ({count} actions) in-memory [speed_mode={speed_mode}, elapsed_ms={elapsed_ms}]."
                    }
                ]
            }

        elif action == "click":
            x, y = arguments.get("x"), arguments.get("y")
            if client:
                client.click(x, y)
            elif actuator:
                actuator.left_click(x, y)
            loc_str = f"({x}, {y})" if x is not None and y is not None else "current position"
            return {"content": [{"type": "text", "text": f"🖱️ Clicked at {loc_str}"}]}

        elif action == "move":
            x, y = arguments.get("x"), arguments.get("y")
            if x is None or y is None:
                return {"isError": True, "content": [{"type": "text", "text": "Error: 'x' and 'y' coordinates are required for 'move' action."}]}
            if client:
                client.send_command('MOUSE_MOVE', x=x, y=y)
            elif actuator:
                actuator.mouse_move(x, y)
            return {"content": [{"type": "text", "text": f"🖱️ Moved cursor to ({x}, {y})"}]}

        elif action == "double_click":
            x, y = arguments.get("x"), arguments.get("y")
            if client:
                client.double_click(x, y)
            elif actuator:
                actuator.double_click(x, y)
            loc_str = f"({x}, {y})" if x is not None and y is not None else "current position"
            return {"content": [{"type": "text", "text": f"🖱️ Double clicked at {loc_str}"}]}

        elif action == "right_click":
            x, y = arguments.get("x"), arguments.get("y")
            if client:
                client.click(x, y, button='right')
            elif actuator:
                actuator.right_click(x, y)
            loc_str = f"({x}, {y})" if x is not None and y is not None else "current position"
            return {"content": [{"type": "text", "text": f"🖱️ Right clicked at {loc_str}"}]}

        elif action == "drag":
            sx = arguments.get("start_x", 100)
            sy = arguments.get("start_y", 100)
            ex = arguments.get("end_x", 200)
            ey = arguments.get("end_y", 200)
            steps = arguments.get("steps", 10)
            res = {}
            if client:
                res = client.drag(sx, sy, ex, ey, steps=steps, speed_mode=speed_mode)
            elif actuator:
                res = actuator.drag(sx, sy, ex, ey, steps=steps, speed_mode=speed_mode)
            return {"content": [{"type": "text", "text": f"🖱️ Dragged from ({sx}, {sy}) to ({ex}, {ey}) [speed_mode={speed_mode}, res={res}]"}]}

        elif action == "bezier":
            p0 = arguments.get("p0", [100, 100])
            p1 = arguments.get("p1", [150, 50])
            p2 = arguments.get("p2", [200, 100])
            steps = arguments.get("steps", 20)
            duration = arguments.get("duration")
            res = {}
            if client:
                res = client.execute_bezier(p0, p1, p2, steps=steps, duration=duration, speed_mode=speed_mode)
            elif actuator:
                res = actuator.execute_bezier_stroke(p0, p1, p2, steps=steps, duration=duration, speed_mode=speed_mode)
            return {"content": [{"type": "text", "text": f"🖱️ Minimum-jerk Bézier executed: {p0} -> {p1} -> {p2} [speed_mode={speed_mode}, elapsed_ms={res.get('elapsed_ms', 0)}]"}]}

        else:
            raise ValueError(f"Unknown mouse action: {action}")

    elif name == "antigravity_pipeline_actuate":
        pipeline = arguments.get("pipeline", [])
        engine = arguments.get("engine", "auto")
        speed_mode = arguments.get("speed_mode", "instant")
        capture_verification = arguments.get("capture_verification", True)
        verification_path = arguments.get("verification_path", "/tmp/antigravity_pipeline_verify.jpg")
        baseline_frame_path = arguments.get("baseline_frame_path")
        min_delta_pct = float(arguments.get("min_delta_pct", 2.0))

        if SensoryAssertionGate is not None:
            gate = SensoryAssertionGate(default_engine=engine)
            receipt = gate.execute_pipeline(
                pipeline=pipeline,
                engine=engine,
                speed_mode=speed_mode,
                capture_verification=capture_verification,
                verification_path=verification_path,
                baseline_frame_path=baseline_frame_path,
                min_delta_pct=min_delta_pct
            )
            evidence = receipt.get("evidence", {})
            status_str = receipt.get("status", "COMPLETED")
            return {
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"""🚀 [antigravity_pipeline_actuate] Status: {status_str}
- Task ID: {receipt.get('task_id')}
- Engine Used: {evidence.get('engine_used')}
- Pipeline Length / Executed: {evidence.get('pipeline_length')} / {evidence.get('actions_executed')}
- Execution Time: {evidence.get('elapsed_ms')} ms
- Single-Gate Enforced: {evidence.get('single_gate_enforced')} (sensory gates invoked: {evidence.get('sensory_gates_invoked')})
- Verification Frame: {evidence.get('verification_path')} (visual delta: {evidence.get('visual_delta_pct')}%)
- Assertion Passed: {evidence.get('assertion_passed')}"""
                        )
                    }
                ],
                "isError": status_str == "FAILED"
            }
        else:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": "❌ [antigravity_pipeline_actuate] SensoryAssertionGate module unavailable."
                    }
                ],
                "isError": True
            }

    elif name == "antigravity_capture_screen":
        output_path = arguments.get("output_path", "/tmp/antigravity_screen.jpg")
        mode = arguments.get("mode", "auto")
        app_name = arguments.get("app_name")
        target_id_or_url = arguments.get("target_id_or_url")
        window_id = arguments.get("window_id")
        background = arguments.get("background", False)
        rect = arguments.get("rect")
        crop_rect_arg = arguments.get("crop_rect")
        max_dimension = arguments.get("max_dimension")
        quality = arguments.get("quality", 75)
        format_arg = arguments.get("format")
        window_jail_arg = arguments.get("window_jail") or arguments.get("window_bounds")
        frame_id = arguments.get("frameId") if arguments.get("frameId") is not None else arguments.get("expected_frame_id", arguments.get("frame_id"))

        if window_jail_arg and not rect and not crop_rect_arg and WindowJail is not None:
            bounds = window_jail_arg.bounds if hasattr(window_jail_arg, "bounds") else window_jail_arg
            jail = WindowJail(bounds)
            rect = [jail.bounds['x'], jail.bounds['y'], jail.bounds['w'], jail.bounds['h']]

        effective_crop = crop_rect_arg if crop_rect_arg is not None else rect
        crop_rect = tuple(effective_crop) if effective_crop and len(effective_crop) == 4 else None

        engine_to_use = arguments.get("engine", "auto")
        if mode == "background_tab":
            engine_to_use = "cdp"
        elif mode == "window_id":
            engine_to_use = "sck"

        try:
            from perception.screencap import capture_screen
        except ImportError:
            try:
                from screencap import capture_screen
            except ImportError:
                capture_screen = None

        if capture_screen is not None:
            res = capture_screen(
                output_path=output_path,
                app_name=app_name,
                rect=crop_rect,
                crop_rect=crop_rect,
                max_dimension=max_dimension,
                quality=quality,
                format=format_arg,
                engine=engine_to_use,
                target_id_or_url=target_id_or_url,
                window_id=window_id,
                background=background
            )
            file_size = res.get("size_bytes") or (os.path.getsize(output_path) if os.path.exists(output_path) else 0)
            engine_reported = res.get("engine", engine_to_use)
            bounds_reported = res.get("bounds", crop_rect)
        else:
            if background:
                raise RuntimeError("screencap engine unavailable and screencapture -x is banned in background mode.")
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            cmd = ["/usr/sbin/screencapture", "-x", "-C", output_path]
            subprocess.run(cmd, check=True)
            file_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            engine_reported = "screencapture_legacy"
            bounds_reported = crop_rect

        grounder = StructuralGrounder() if StructuralGrounder is not None else None
        effective_frame_id = frame_id if frame_id is not None else (grounder.generate_frame_id() if grounder else 1)
        frame_suffix = f", frameId: {effective_frame_id}" if effective_frame_id is not None else ""

        return {
            "content": [
                {
                    "type": "text",
                    "text": f"📸 Screen captured successfully via {engine_reported} to '{output_path}' ({file_size} bytes){frame_suffix}."
                }
            ],
            "width": res.get("width") if isinstance(res, dict) else None,
            "height": res.get("height") if isinstance(res, dict) else None,
        }

    elif name == "antigravity_inspect_ui":
        app_name = arguments.get("app_name", "Google Chrome")
        mode = arguments.get("mode", "accessibility")
        query = arguments.get("query", "")

        # Fast path via resident AX daemon for zero-file-read, sub-2ms execution
        if mode in ("accessibility", "all") and get_daemon_client is not None:
            try:
                client = get_daemon_client()
                limit = max(1, min(300, int(arguments.get("max_elements", 25))))
                depth = max(1, min(40, int(arguments.get("max_depth", 8))))
                som_res = client.inspect_som(app_name=app_name, max_depth=depth, max_elements=limit)
                if som_res.get("silent"):  # asking it again in another way would only take longer
                    return {"content": [{"type": "text", "text": f"❌ [antigravity_inspect_ui] {som_res.get('error')}"}], "isError": True}
                if som_res.get("ok"):
                    marks = som_res.get("marks", [])
                    if query:
                        q_low = query.lower()
                        marks = [m for m in marks if q_low in m.get("title", "").lower() or q_low in m.get("role", "").lower()]
                    marks_lines = [
                        f"  {m['mark']} {m['role']} '{m['title']}' bounds={m['bounds']} center={m['center']}"
                        for m in marks[:limit]
                    ]
                    marks_formatted = "\n".join(marks_lines) if marks_lines else "  (no marks matched query)"
                    return {
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    f"🔍 [antigravity_inspect_ui] App: {som_res.get('app_name')} (PID {som_res.get('pid')}), Window: '{som_res.get('window_title')}'\n"
                                    f"- Window Bounds: {som_res.get('bounds')}\n"
                                    f"- Set-of-Marks Indexed: {len(marks)}\n"
                                    f"- Inspection Latency: {som_res.get('elapsed_ms')} ms (Resident AX Daemon)\n"
                                    f"- Marks:\n{marks_formatted}"
                                )
                            }
                        ],
                        "structuredContent": {"window_title": som_res.get("window_title") or "", "program": som_res.get("program") or "", "marks": marks}
                    }
            except Exception:
                pass

        # Quick macOS AppleScript window bounds query
        script = f'''
        tell application "System Events"
            set appProc to first process whose name is "{app_name}" or name contains "{app_name}"
            set win to first window of appProc
            set winPos to position of win
            set winSize to size of win
            return winPos & winSize
        end tell
        '''
        try:
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2.0)
            bounds = res.stdout.strip() if res.returncode == 0 else "N/A"
        except Exception:
            bounds = "Unavailable"

        return {
            "content": [
                {
                    "type": "text",
                    "text": f"🔍 [antigravity_inspect_ui] App: {app_name}, Mode: {mode}, Query: '{query}', Window Bounds: [{bounds}]"
                }
            ]
        }

    elif name == "antigravity_launch_browser":
        action = arguments.get("action", "launch")
        port = arguments.get("port", 9222)
        url = arguments.get("url")
        user_data_dir = arguments.get("user_data_dir")
        headless = arguments.get("headless", False)
        personal = arguments.get("personal", False if headless else False)
        reuse_existing = arguments.get("reuse_existing", True)
        authenticated = arguments.get("authenticated", False)
        tab_id = arguments.get("tab_id")
        mock = arguments.get("mock", False) or bool(os.environ.get("ANTIGRAVITY_MOCK_CDP"))

        if action == "list_tabs":
            if mock:
                tabs = [
                    {
                        "id": "mock-page-01",
                        "type": "page",
                        "title": "Mock Target",
                        "url": "https://example.com",
                        "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/mock-page-01"
                    }
                ]
            else:
                tabs = None
                last_err = None
                for h in ("127.0.0.1", "localhost", "[::1]"):
                    try:
                        req_url = f"http://{h}:{port}/json/list"
                        req = urllib.request.Request(req_url, headers={"User-Agent": "AntigravityLauncher"})
                        with urllib.request.urlopen(req, timeout=1.5) as resp:
                            tabs = json.loads(resp.read().decode("utf-8"))
                            break
                    except Exception as e:
                        last_err = e
                        continue

                if tabs is None:
                    return {
                        "isError": True,
                        "content": [
                            {
                                "type": "text",
                                "text": f"❌ [antigravity_launch_browser] Failed to query CDP /json/list on port {port}: {last_err or 'Connection refused'}"
                            }
                        ]
                    }

            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"📋 [antigravity_launch_browser] Active Chrome tabs ({len(tabs)}):\n" + json.dumps(tabs, indent=2)
                    }
                ]
            }

        elif action == "select_tab":
            if not tab_id:
                return {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": "❌ [antigravity_launch_browser] 'tab_id' is required for action 'select_tab'."
                        }
                    ]
                }
            if mock:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🚀 [antigravity_launch_browser] Selected/activated tab {tab_id} on port {port} (mock)."
                        }
                    ]
                }
            success = False
            res_msg = ""
            for h in ("127.0.0.1", "localhost", "[::1]"):
                try:
                    req_url = f"http://{h}:{port}/json/activate/{tab_id}"
                    req = urllib.request.Request(req_url, headers={"User-Agent": "AntigravityLauncher"})
                    with urllib.request.urlopen(req, timeout=1.5) as resp:
                        res_msg = resp.read().decode("utf-8")
                        success = True
                        break
                except Exception as e:
                    res_msg = str(e)
                    continue

            if not success:
                return {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": f"❌ [antigravity_launch_browser] Failed to activate tab {tab_id} on port {port}: {res_msg}"
                        }
                    ]
                }

            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🚀 [antigravity_launch_browser] Selected/activated tab {tab_id} on port {port}: {res_msg or 'Target activated'}"
                    }
                ]
            }

        elif action == "close_tab":
            if not tab_id:
                return {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": "❌ [antigravity_launch_browser] 'tab_id' is required for action 'close_tab'."
                        }
                    ]
                }
            if mock:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🚀 [antigravity_launch_browser] Closed tab {tab_id} on port {port} (mock)."
                        }
                    ]
                }
            success = False
            res_msg = ""
            for h in ("127.0.0.1", "localhost", "[::1]"):
                try:
                    req_url = f"http://{h}:{port}/json/close/{tab_id}"
                    req = urllib.request.Request(req_url, headers={"User-Agent": "AntigravityLauncher"})
                    with urllib.request.urlopen(req, timeout=1.5) as resp:
                        res_msg = resp.read().decode("utf-8")
                        success = True
                        break
                except Exception as e:
                    res_msg = str(e)
                    continue

            if not success:
                return {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": f"❌ [antigravity_launch_browser] Failed to close tab {tab_id} on port {port}: {res_msg}"
                        }
                    ]
                }

            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🚀 [antigravity_launch_browser] Closed tab {tab_id} on port {port}: {res_msg or 'Target is closing'}"
                    }
                ]
            }

        elif action != "launch":
            return {
                "isError": True,
                "content": [
                    {
                        "type": "text",
                        "text": f"❌ [antigravity_launch_browser] Unknown action: '{action}'. Must be one of: 'launch', 'list_tabs', 'select_tab', 'close_tab'."
                    }
                ]
            }

        if authenticated:
            fn = None
            try:
                import apps.chrome_launcher as _acl
                fn = _acl.launch_authenticated_chrome
            except ImportError:
                try:
                    import chrome_launcher as _cl
                    fn = _cl.launch_authenticated_chrome
                except ImportError:
                    try:
                        import src.apps.chrome_launcher as _sacl
                        fn = _sacl.launch_authenticated_chrome
                    except ImportError:
                        fn = globals().get("launch_authenticated_chrome")
            if fn is None:
                return {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": "❌ [antigravity_launch_browser] chrome_launcher module is unavailable for authenticated launch."
                        }
                    ]
                }
            res = fn(port=port, restore_session=True, user_data_dir=user_data_dir, url=url, headless=headless)
            is_ok = bool(res and res.get("ok", False))
            if not is_ok:
                err_msg = (res.get("error") if isinstance(res, dict) else None) or (res.get("diagnostic") if isinstance(res, dict) else None) or f"Port {port} failed to bind or browser launch failed."
                return {
                    "isError": True,
                    "content": [
                        {
                            "type": "text",
                            "text": f"❌ [antigravity_launch_browser] Authenticated Chrome launch failed on port {port}: {err_msg}\n" +
                                    (json.dumps(res, indent=2) if isinstance(res, dict) else str(res))
                        }
                    ]
                }
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🚀 [antigravity_launch_browser] Authenticated Chrome result for port {port}:\n" +
                                json.dumps(res, indent=2)
                    }
                ]
            }

        g_fn = globals().get("ensure_browser")
        if hasattr(g_fn, "assert_called") or hasattr(g_fn, "return_value"):
            fn = g_fn
        else:
            try:
                import apps.chrome_launcher as _acl
                fn = _acl.ensure_browser
            except ImportError:
                try:
                    import chrome_launcher as _cl
                    fn = _cl.ensure_browser
                except ImportError:
                    try:
                        import src.apps.chrome_launcher as _sacl
                        fn = _sacl.ensure_browser
                    except ImportError:
                        fn = g_fn
        if fn is None:
            fn = g_fn

        if fn is None:
            return {
                "isError": True,
                "content": [
                    {
                        "type": "text",
                        "text": "❌ [antigravity_launch_browser] chrome_launcher module is unavailable."
                    }
                ]
            }

        res = fn(port=port, url=url, user_data_dir=user_data_dir, headless=headless)
        is_ok = bool(res and res.get("ok", False))
        if not is_ok:
            err_msg = (res.get("error") if isinstance(res, dict) else None) or (res.get("diagnostic") if isinstance(res, dict) else None) or f"Port {port} failed to bind or browser launch failed."
            return {
                "isError": True,
                "content": [
                    {
                        "type": "text",
                        "text": f"❌ [antigravity_launch_browser] Failed to launch Chrome on port {port}: {err_msg}\n" +
                                (json.dumps(res, indent=2) if isinstance(res, dict) else str(res))
                    }
                ]
            }

        return {
            "content": [
                {
                    "type": "text",
                    "text": f"🚀 [antigravity_launch_browser] Result for port {port}:\n" +
                            json.dumps(res, indent=2)
                }
            ]
        }


    elif name == "antigravity_browser_actuate":
        action = arguments.get("action")
        mode = arguments.get("mode", "virtual_cdp")
        port = arguments.get("port", 9222)
        tab_id = arguments.get("tab_id")
        mock = arguments.get("mock", None)
        speed_mode = arguments.get("speed_mode", "human")
        button = arguments.get("button", "left")

        if CDPActuator is None:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": "❌ [antigravity_browser_actuate] CDPActuator module is unavailable."
                    }
                ],
                "isError": True
            }

        actuator = CDPActuator(port=port, tab_id=tab_id, mock=mock)

        # Resolve element_index or selector to coordinates if x, y are not provided
        target_x = arguments.get("x")
        target_y = arguments.get("y")
        element_index = arguments.get("element_index")
        selector = arguments.get("selector")

        if (target_x is None or target_y is None) and (element_index is not None or selector is not None):
            if ChromeCDPInspector is not None:
                try:
                    inspector = ChromeCDPInspector(port=port)
                    query = element_index if element_index is not None else selector
                    el = inspector.find_element(query, tab_id=tab_id)
                    if el:
                        c = el.get("viewport_center") or el.get("center")
                        if c:
                            target_x, target_y = c[0], c[1]
                except Exception:
                    pass

        try:
            actions_arg = arguments.get("actions")
            if action in ("batch_actions", "batch") or (actions_arg is not None and isinstance(actions_arg, list)):
                actions = actions_arg or []
                stop_on_error = arguments.get("stop_on_error", False)
                batch_res = actuator.batch_actions(actions, stop_on_error=stop_on_error)
                count = batch_res.get("count", len(actions))
                succeeded = batch_res.get("succeeded", 0)
                failed = batch_res.get("failed", 0)
                elapsed_ms = batch_res.get("elapsed_ms", 0)
                is_error = not batch_res.get("ok", True)
                err_msg = ""
                if failed > 0:
                    err_msg = f"\nErrors: {json.dumps(batch_res.get('errors', []))}"
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (batch_actions) Executed macro with {count} actions ({succeeded} succeeded, {failed} failed) in {elapsed_ms}ms.{err_msg}"
                        }
                    ],
                    "isError": is_error
                }

            elif action == "click":
                x = 100.0 if target_x is None else float(target_x)
                y = 100.0 if target_y is None else float(target_y)
                click_count = arguments.get("click_count", 1)
                res = actuator.click(x, y, button=button, click_count=click_count)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Clicked at ({x}, {y}) [button={button}, click_count={click_count}, elapsed={res.get('elapsed_ms')}ms]"
                        }
                    ]
                }

            elif action == "move":
                x = 100.0 if target_x is None else float(target_x)
                y = 100.0 if target_y is None else float(target_y)
                res = actuator.move(x, y)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Moved virtual cursor to ({x}, {y})"
                        }
                    ]
                }

            elif action == "double_click":
                x = 100.0 if target_x is None else float(target_x)
                y = 100.0 if target_y is None else float(target_y)
                res = actuator.double_click(x, y, button=button)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Double-clicked at ({x}, {y}) [button={button}]"
                        }
                    ]
                }

            elif action == "right_click":
                x = 100.0 if target_x is None else float(target_x)
                y = 100.0 if target_y is None else float(target_y)
                res = actuator.right_click(x, y)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Right-clicked at ({x}, {y})"
                        }
                    ]
                }

            elif action == "drag":
                sx = arguments.get("start_x", 100.0)
                sy = arguments.get("start_y", 100.0)
                ex = arguments.get("end_x", 200.0)
                ey = arguments.get("end_y", 200.0)
                steps = arguments.get("steps", 20)
                res = actuator.drag(sx, sy, ex, ey, steps=steps, button=button, speed_mode=speed_mode)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Dragged from ({sx}, {sy}) to ({ex}, {ey}) [steps={steps}, speed_mode={speed_mode}, elapsed={res.get('elapsed_ms')}ms]"
                        }
                    ]
                }

            elif action == "bezier":
                p0 = arguments.get("p0", [100.0, 100.0])
                p1 = arguments.get("p1", [150.0, 50.0])
                p2 = arguments.get("p2", [200.0, 100.0])
                steps = arguments.get("steps", 30)
                res = actuator.stroke_bezier(p0, p1, p2, steps=steps, speed_mode=speed_mode)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Flash-Hogan biological Bézier executed: {p0} -> {p1} -> {p2} [steps={steps}, speed_mode={speed_mode}, elapsed={res.get('elapsed_ms')}ms]"
                        }
                    ]
                }

            elif action == "type":
                text = arguments.get("text", "")
                res = actuator.type_text(text)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Typed text ({res.get('characters')} characters) via Input.dispatchKeyEvent"
                        }
                    ]
                }

            elif action == "scroll":
                dx = arguments.get("delta_x", 0.0)
                dy = arguments.get("delta_y", 0.0)
                x = target_x or 0.0
                y = target_y or 0.0
                res = actuator.scroll(x=x, y=y, delta_x=dx, delta_y=dy)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (virtual_cdp) Scrolled viewport delta=({dx}, {dy}) at ({x}, {y})"
                        }
                    ]
                }

            elif action == "eval_js":
                code = arguments.get("code") or arguments.get("expression")
                if not code:
                    raise ValueError("Parameter 'code' or 'expression' is required for action 'eval_js'")
                res = actuator.evaluate(code)
                res_str = json.dumps(res, indent=2) if isinstance(res, (dict, list)) else str(res)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_browser_actuate] (eval_js) Result:\n{res_str}"
                        }
                    ]
                }

            else:
                raise ValueError(f"Unknown browser action: {action}")

        except Exception as e:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"❌ [antigravity_browser_actuate] Actuation failed: {e}"
                    }
                ],
                "isError": True
            }

    elif name == "antigravity_launch_app":
        app_name = arguments.get("app_name")
        activate = arguments.get("activate", True)
        wait_for_pid = arguments.get("wait_for_pid", True)
        timeout = arguments.get("timeout", 2.0)

        if not app_name:
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_launch_app] Missing required parameter: 'app_name'"}],
                "isError": True
            }

        launcher = get_launcher() if get_launcher else (SemanticAppLauncher() if SemanticAppLauncher else None)
        if not launcher:
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_launch_app] SemanticAppLauncher module unavailable"}],
                "isError": True
            }

        res = launcher.launch_app(app_name=app_name, activate=activate, wait_for_pid=wait_for_pid, timeout=timeout)
        status_str = "SUCCESS" if res.get("ok") else "FAILED"
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"🚀 [antigravity_launch_app] {status_str}: '{res.get('app_name')}'\n"
                            f"- PID: {res.get('pid')}\n"
                            f"- Already Running: {res.get('already_running')}\n"
                            f"- Launch Latency: {res.get('elapsed_ms')} ms\n"
                            f"- Error: {res.get('error')}"
                }
            ]
        }

    elif name == "antigravity_native_app_actuate":
        action = arguments.get("action")
        app_name = arguments.get("app_name")
        pid = arguments.get("pid")
        role = arguments.get("role")
        title = arguments.get("title")
        query = arguments.get("query")
        x = arguments.get("x")
        y = arguments.get("y")
        attribute = arguments.get("attribute")
        value = arguments.get("value")
        fallback = arguments.get("fallback_to_pid_click", True)
        mock = arguments.get("mock", False)
        mark_id = arguments.get("mark_id") or arguments.get("index")

        # Fast path via resident AX daemon for zero-file-read, sub-2ms execution
        if not mock and get_daemon_client is not None:
            try:
                client = get_daemon_client()
                if action == "new_document":
                    res = client.send_request({"action": action, "app_name": app_name, "pid": pid})
                    return {"content": [{"type": "text", "text": f"New document: {res}" if res.get("ok") else f"❌ New document: {res.get('error')}"}],
                            "isError": not res.get("ok")}
                if action == "type_keys":
                    res = client.send_request({"action": action, "app_name": app_name, "items": arguments.get("items")})
                    return {"content": [{"type": "text", "text": "Typed" if res.get("ok") else f"❌ {res.get('error')}"}], "structuredContent": res, "isError": not res.get("ok")}
                if action == "menu":
                    res = client.send_request({"action": action, "app_name": app_name, "path": arguments.get("path"), "press": arguments.get("press", True)})
                    return {"content": [{"type": "text", "text": "Menu" if res.get("ok") else f"❌ Menu: {res.get('error')}"}],
                            "structuredContent": res, "isError": not res.get("ok")}
                res = client.actuate(
                    mark_id=mark_id,
                    action=action,
                    app_name=app_name,
                    pid=pid,
                    role=role,
                    title=title,
                    query=query,
                    x=x,
                    y=y,
                    fallback_to_pid_click=fallback,
                    attribute=attribute,
                    value=value,
                    stay_behind=arguments.get("stay_behind", False)
                )
                if mark_id is not None and not res.get("ok") and action in ("press", "set_value"):
                    # Without the daemon the mark means nothing, and a search by app alone could press something else.
                    return {
                        "content": [{"type": "text", "text": f"❌ [antigravity_native_app_actuate] {action.upper()}: FAILED\n- {res.get('error')}"}],
                        "isError": True
                    }
                if res.get("ok"):
                    mark_str = f"- Mark ID: {res.get('mark_id')}\n" if res.get('mark_id') is not None else ""
                    return {
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    f"🎯 [antigravity_native_app_actuate] {action.upper()}: SUCCESS\n"
                                    f"- Method: {res.get('method')}\n"
                                    f"{mark_str}"
                                    f"- PID: {res.get('pid')}\n"
                                    f"- Cursor Displacement: {res.get('cursor_displacement_px')} px (0.0px invariant)\n"
                                    f"- Elapsed: {res.get('elapsed_ms')} ms (Resident AX Daemon)\n"
                                    f"- Details: {res}"
                                )
                            }
                        ]
                    }
            except Exception:
                pass

        if action == "type_keys":
            return {"content": [{"type": "text", "text": "❌ The resident daemon did not answer"}], "isError": True}
        if action == "menu":
            return {"content": [{"type": "text", "text": "❌ Menu: the resident daemon did not answer"}], "isError": True}
        if action == "new_document":
            return {"content": [{"type": "text", "text": "❌ New document: the resident daemon did not answer"}], "isError": True}
        actuator = get_actuator(mock=mock) if get_actuator else (NativeAXActuator(mock=mock) if NativeAXActuator else None)
        if not actuator:
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_native_app_actuate] NativeAXActuator module unavailable"}],
                "isError": True
            }

        try:
            if action in ("press", "find_and_press"):
                coords = (x, y) if (x is not None and y is not None) else None
                res = actuator.press_or_click(
                    app_name=app_name,
                    pid=pid,
                    role=role,
                    title=title,
                    query=query,
                    coords=coords,
                    fallback_to_pid_click=fallback
                )
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🎯 [antigravity_native_app_actuate] {action.upper()}: {'SUCCESS' if res.get('ok') else 'FAILED'}\n"
                                    f"- Method: {res.get('method')}\n"
                                    f"- PID: {res.get('pid')}\n"
                                    f"- Cursor Displacement: {res.get('cursor_displacement_px')} px (0.0px invariant)\n"
                                    f"- Elapsed: {res.get('elapsed_ms')} ms\n"
                                    f"- Details: {res}"
                        }
                    ]
                }
            elif action == "click_pid":
                target_pid = pid
                if not target_pid and app_name:
                    target_pid = SemanticAppLauncher().find_pid(app_name) if SemanticAppLauncher else None
                if not target_pid:
                    return {
                        "content": [{"type": "text", "text": "❌ [antigravity_native_app_actuate] Target PID required for 'click_pid'"}],
                        "isError": True
                    }
                click_x = float(x if x is not None else 100.0)
                click_y = float(y if y is not None else 100.0)
                res = actuator.click_pid(pid=target_pid, x=click_x, y=click_y)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🎯 [antigravity_native_app_actuate] CLICK_PID: {'SUCCESS' if res.get('ok') else 'FAILED'}\n"
                                    f"- Target PID: {target_pid}\n"
                                    f"- Coordinates: ({click_x}, {click_y})\n"
                                    f"- Cursor Displacement: {res.get('cursor_displacement_px')} px (0.0px invariant)\n"
                                    f"- Elapsed: {res.get('elapsed_ms')} ms"
                        }
                    ]
                }
            elif action == "set_value":
                from perception.accessibility import AccessibilityInspector
                inspector = AccessibilityInspector()
                target_pid = pid or (SemanticAppLauncher().find_pid(app_name) if (SemanticAppLauncher and app_name) else None)
                elem = inspector.find_element(target_pid=target_pid, role=role, title=title, query=query, return_ref=True)
                if not elem or not elem.get("ref"):
                    return {
                        "content": [{"type": "text", "text": f"❌ [antigravity_native_app_actuate] Element not found to set value"}],
                        "isError": True
                    }
                ref = elem["ref"]
                try:
                    res = actuator.set_element_attribute(ref, attribute or "AXValue", value or "")
                    return {
                        "content": [
                            {
                                "type": "text",
                                "text": f"🎯 [antigravity_native_app_actuate] SET_VALUE: {'SUCCESS' if res.get('ok') else 'FAILED'}\n"
                                        f"- Attribute: {attribute or 'AXValue'}\n"
                                        f"- Value: '{value}'\n"
                                        f"- Cursor Displacement: {res.get('cursor_displacement_px')} px"
                            }
                        ]
                    }
                finally:
                    import ctypes
                    ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation").CFRelease(ref)
            elif action == "list_actions":
                from perception.accessibility import AccessibilityInspector
                inspector = AccessibilityInspector()
                target_pid = pid or (SemanticAppLauncher().find_pid(app_name) if (SemanticAppLauncher and app_name) else None)
                elem = inspector.find_element(target_pid=target_pid, role=role, title=title, query=query, return_ref=True)
                if not elem or not elem.get("ref"):
                    return {
                        "content": [{"type": "text", "text": f"❌ [antigravity_native_app_actuate] Element not found"}],
                        "isError": True
                    }
                ref = elem["ref"]
                try:
                    actions = actuator.get_supported_actions(ref)
                    return {
                        "content": [
                            {
                                "type": "text",
                                "text": f"🎯 [antigravity_native_app_actuate] Supported Actions: {actions}"
                            }
                        ]
                    }
                finally:
                    import ctypes
                    ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation").CFRelease(ref)
            else:
                raise ValueError(f"Unknown native app action: {action}")
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"❌ [antigravity_native_app_actuate] Actuation failed: {e}"}],
                "isError": True
            }

    elif name == "antigravity_run_playbook":
        app_name = arguments.get("app_name")
        action = arguments.get("action")
        params = arguments.get("params") or {}

        if not app_name or not action:
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_run_playbook] Missing required parameters 'app_name' and/or 'action'"}],
                "isError": True
            }

        client = get_daemon_client() if get_daemon_client else None
        if not client:
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_run_playbook] AXDaemonClient unavailable"}],
                "isError": True
            }

        try:
            res = client.run_playbook(app_name=app_name, action=action, params=params)
            status_str = "SUCCESS" if res.get("ok") else "FAILED"
            return {
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"🎬 [antigravity_run_playbook] {status_str}: '{app_name}' -> '{action}'\n"
                            f"- Method: {res.get('method', 'native_playbook')}\n"
                            f"- Cursor Displacement: {res.get('cursor_displacement_px', 0.0)} px (0.0px invariant)\n"
                            f"- Elapsed: {res.get('elapsed_ms', 0.0)} ms (Resident AX Daemon)\n"
                            f"- Details: {res}"
                        )
                    }
                ],
                "isError": not res.get("ok", False)
            }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"❌ [antigravity_run_playbook] Execution failed: {e}"}],
                "isError": True
            }

    elif name == "antigravity_view_playbook":
        playbook_name = arguments.get("playbook_name", "")
        if not isinstance(playbook_name, str) or not playbook_name.strip():
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_view_playbook] Missing required parameter 'playbook_name'"}],
                "isError": True
            }
        playbook_name = playbook_name.strip()

        # Strict security check: disallow absolute paths or parent directory traversal attempts
        if os.path.isabs(playbook_name) or ".." in playbook_name or playbook_name.startswith("/") or playbook_name.startswith("~"):
            return {
                "content": [{
                    "type": "text",
                    "text": f"❌ [EXPECTED SECURITY REJECTION] Path traversal or absolute path '{playbook_name}' is strictly forbidden. You may only specify relative playbook names."
                }],
                "isError": True
            }

        # Normalize playbook filename
        playbook_filename = playbook_name if playbook_name.endswith(".md") else f"{playbook_name}.md"

        base_dirs = [
            os.path.expanduser("~/.antigravity/playbooks"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "daemon", "canonical_playbooks"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "canonical_playbooks")
        ]

        matched_path = None
        for b_dir in base_dirs:
            if not os.path.exists(b_dir):
                continue
            try:
                from pathlib import Path
                b_path = Path(b_dir).resolve()
                candidate_path = (b_path / playbook_filename).resolve()
                if candidate_path.is_relative_to(b_path) and candidate_path.is_file():
                    matched_path = str(candidate_path)
                    break
            except Exception:
                continue

        def _list_available_playbooks() -> List[str]:
            avail = []
            p_dir = os.path.expanduser("~/.antigravity/playbooks")
            if os.path.exists(p_dir):
                for root, _, files in os.walk(p_dir):
                    for f in files:
                        if f.endswith(".md"):
                            avail.append(os.path.relpath(os.path.join(root, f), p_dir))
            return sorted(avail)

        if not matched_path or not os.path.isfile(matched_path):
            available = _list_available_playbooks()
            avail_str = ", ".join([f"'{p}'" for p in available]) if available else "None found"
            return {
                "content": [{
                    "type": "text",
                    "text": (
                        f"❌ [antigravity_view_playbook] Playbook '{playbook_name}' not found in ~/.antigravity/playbooks/.\n"
                        f"Available playbooks: {avail_str}"
                    )
                }],
                "isError": True
            }

        try:
            with open(matched_path, "r", encoding="utf-8") as f:
                content = f.read()
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"📖 [antigravity_view_playbook] '{os.path.basename(matched_path)}':\n\n{content}"
                    }
                ],
                "isError": False
            }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"❌ [antigravity_view_playbook] Failed to read playbook: {e}"}],
                "isError": True
            }

    elif name in ("antigravity_sensor", "antigravity_see"):
        sensor = get_sensor() if get_sensor is not None else (UnifiedSensor() if UnifiedSensor is not None else None)
        if sensor is None:
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_sensor] UnifiedSensor module unavailable"}],
                "isError": True
            }
        try:
            crop_rect = arguments.get("crop_rect")
            max_dimension = arguments.get("max_dimension")
            quality = arguments.get("quality", 75)
            format_arg = arguments.get("format")
            res = sensor.sense(**arguments)
            is_ok = bool(res.get("ok", True) and res.get("verified", True))
            status_str = "SUCCESS" if is_ok else "FAILED"

            if res.get("canvas_state") == "blank":
                output_lines = [
                    "👁️ [antigravity_sensor] Perception completed (" + str(res.get("mode", "som")) + " mode).",
                    "- Status: " + status_str,
                    "- Target App: " + str(arguments.get("app_name", "Google Chrome")),
                    "- Canvas State: blank",
                    "- Variance: " + str(res.get("variance", 0.0)),
                    "- Tagged Image: None (blank canvas detected, image attachment omitted)",
                ]
                if res.get("clean_image_path"):
                    output_lines.append("- Clean Image Path: " + str(res.get("clean_image_path")))
                output_lines.extend([
                    "- Marked Elements: 0 elements tagged (canvas is blank)",
                    "- Elapsed: " + str(res.get("elapsed_ms")) + " ms"
                ])
                return {
                    "content": [{"type": "text", "text": "\n".join(output_lines)}],
                    "isError": False,
                    "width": res.get("width") if isinstance(res, dict) else None,
                    "height": res.get("height") if isinstance(res, dict) else None,
                }

            compact_payload = _compact_sensor_payload(res, arguments)
            exposed_count = len(compact_payload.marks) if compact_payload is not None else 0
            raw_count = int(res.get("count", 0) or 0)
            tag_summary = f"{exposed_count} compact targets"
            if raw_count > exposed_count:
                tag_summary += f" ({raw_count - exposed_count} raw candidates omitted)"
            is_ok = bool(res.get("ok", True) and res.get("verified", True))
            status_str = "SUCCESS" if is_ok else "FAILED"
            output_lines = [
                "👁️ [antigravity_sensor] Perception completed (" + str(res.get("mode", "som")) + " mode).",
                "- Status: " + status_str,
                "- Target App: " + str(arguments.get("app_name", "Google Chrome")),
                "- Tagged Image: " + str(res.get("image_path")),
            ]
            if res.get("canvas_state"):
                output_lines.append("- Canvas State: " + str(res.get("canvas_state")))
            if res.get("clean_image_path"):
                output_lines.append("- Clean Image Path: " + str(res.get("clean_image_path")))
            output_lines.extend([
                "- Marked Elements: " + tag_summary,
                "- Elapsed: " + str(res.get("elapsed_ms")) + " ms"
            ])
            if res.get("modal_context"):
                mc = res.get("modal_context") or {}
                m_count = mc.get("modal_count", mc.get("dialog_count", len(mc.get("modals", []))))
                m_unobstructed = mc.get("unobstructed", True)
                m_useful = mc.get("has_useful_choice", False)
                output_lines.append(f"- Modals: {m_count}, Unobstructed: {m_unobstructed}, Useful Choice: {m_useful}")
            if res.get("mode") == "verify" or "verification" in res or "expected_texts" in res or "expected_texts" in arguments:
                output_lines.append("- Verified: " + ("YES" if res.get("verified") else "NO"))
                found_texts = res.get("found_texts")
                if found_texts is None and isinstance(res.get("verification"), dict):
                    found_texts = res["verification"].get("found_texts")
                f_str = ", ".join(map(str, found_texts)) if isinstance(found_texts, (list, tuple)) else str(found_texts or "")
                output_lines.append(f"- Found Texts: {f_str}")
                missing_texts = res.get("missing_texts")
                if missing_texts is None and isinstance(res.get("verification"), dict):
                    missing_texts = res["verification"].get("missing_texts")
                m_str = ", ".join(map(str, missing_texts)) if isinstance(missing_texts, (list, tuple)) else str(missing_texts or "")
                output_lines.append(f"- Missing Texts: {m_str}")
                if not is_ok:
                    reason = res.get("verification", {}).get("reason") or f"Missing expected text tokens: {res.get('missing_texts', [])}"
                    output_lines.append(f"- Verification Failure Reason: {reason}")
            if res.get("mode") in ("som", "dom", "query_ax"):
                if compact_payload is not None:
                    output_lines.append("- Visible Targets:\n" + compact_payload.text)
                    output_lines.append(
                        f"- Structural Payload: ~{compact_payload.estimated_tokens} tokens"
                        + (f", {compact_payload.omitted} omitted" if compact_payload.omitted else "")
                    )
                else:
                    output_lines.append("- Visible Targets: compact serializer unavailable")
            return {
                "content": [{"type": "text", "text": "\n".join(output_lines)}],
                "isError": not is_ok,
                "width": res.get("width") if isinstance(res, dict) else None,
                "height": res.get("height") if isinstance(res, dict) else None,
            }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"❌ [antigravity_sensor] Perception failed: {e}"}],
                "isError": True
            }

    elif name in ("antigravity_actuator", "antigravity_act"):
        actuator = get_unified_actuator() if get_unified_actuator is not None else (UnifiedActuator() if UnifiedActuator is not None else None)
        if actuator is None:
            return {
                "content": [{"type": "text", "text": "❌ [antigravity_actuator] UnifiedActuator module unavailable"}],
                "isError": True
            }
        try:
            res = actuator.act(**arguments)
            coords_str = (" -> " + str(res.get("resolved_coords"))) if res.get("resolved_coords") else ""
            snap_str = " (OpenCV Magnetic Snap: ACTIVE)" if res.get("magnetic_snapped") else ""
            output_lines = [
                "✋ [antigravity_actuator] Actuation completed.",
                "- Action: " + str(res.get("action")),
                "- Target: " + str(arguments.get("target")) + coords_str + snap_str,
                "- Hardware Displacement: " + str(res.get("displacement_px", 0.0)) + " px (0.0px invariant)",
                "- Speed Mode: " + str(res.get("speed_mode", "human")),
                "- Elapsed: " + str(res.get("elapsed_ms")) + " ms"
            ]
            return {
                "content": [{"type": "text", "text": "\n".join(output_lines)}],
                "isError": not res.get("ok", True)
            }
        except Exception as e:
            return {
                "content": [{"type": "text", "text": f"❌ [antigravity_actuator] Actuation failed: {e}"}],
                "isError": True
            }

    elif name == "antigravity_ground_and_click":
        intent = arguments.get("intent", "")
        app_name = arguments.get("app_name", "Google Chrome")
        role = arguments.get("role")
        speed_mode = arguments.get("speed_mode", "instant")
        actuation_mode = arguments.get("actuation_mode", "hardware_mouse")
        dry_run = arguments.get("dry_run", False)
        candidates = arguments.get("candidates")

        if StructuralGrounder is None:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🎯 [antigravity_ground_and_click] Simulated match for intent '{intent}' in '{app_name}' (StructuralGrounder unavailable, dry_run={dry_run})."
                    }
                ]
            }

        grounder = StructuralGrounder()
        actuator = FastActuator() if FastActuator is not None else None
        
        # Extract WindowJail / window_bounds
        window_jail_arg = arguments.get("window_jail") or arguments.get("window_bounds")
        if window_jail_arg is not None and hasattr(window_jail_arg, "bounds"):
            window_bounds = window_jail_arg.bounds
        elif isinstance(window_jail_arg, dict):
            window_bounds = window_jail_arg
        else:
            window_bounds = None

        # Extract frameId / expected_frame_id
        expected_frame_id = arguments.get("frameId")
        if expected_frame_id is None:
            expected_frame_id = arguments.get("expected_frame_id", arguments.get("frame_id"))

        res = grounder.ground_and_click(
            intent=intent,
            app_name=app_name,
            role=role,
            speed_mode=speed_mode,
            dry_run=dry_run,
            actuator=actuator,
            candidates=candidates,
            actuation_mode=actuation_mode,
            window_bounds=window_bounds,
            expected_frame_id=expected_frame_id
        )

        status_emoji = "🎯" if res.get("ok") else "⚠️"
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"{status_emoji} [antigravity_ground_and_click] Result for intent '{intent}' in '{app_name}':\n" +
                            json.dumps(res, indent=2)
                }
            ]
        }

    elif name == "antigravity_web_bridge":
        action = arguments.get("action", "inspect_dom")
        code = arguments.get("code", "")
        selector = arguments.get("selector", "")
        timeout = float(arguments.get("timeout", 3.0))

        daemon = get_bridge_daemon() if get_bridge_daemon is not None else None

        if action == "status":
            status = daemon.get_status() if daemon else {"running": False, "connected": False}
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🌐 [antigravity_web_bridge] Status:\n{json.dumps(status, indent=2)}"
                    }
                ]
            }

        elif action == "inspect_dom":
            if daemon and daemon.is_connected():
                elements = daemon.inspect_dom(timeout=timeout)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_web_bridge] Extracted {len(elements)} DOM elements via Chrome Extension:\n" +
                                    json.dumps(elements[:30], indent=2)
                        }
                    ]
                }
            elif ChromeCDPInspector is not None:
                inspector = ChromeCDPInspector()
                elements = inspector.inspect()
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_web_bridge] Extension not connected to ws://127.0.0.1:8765. Fallback CDP extracted {len(elements)} elements:\n" +
                                    json.dumps(elements[:30], indent=2)
                        }
                    ]
                }
            else:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": "🌐 [antigravity_web_bridge] WebSocket bridge daemon listening on ws://127.0.0.1:8765. Please ensure the Antigravity-OS Web Companion extension is loaded in Chrome."
                        }
                    ]
                }

        elif action == "execute_js":
            if daemon and daemon.is_connected():
                result = daemon.execute_js(code, timeout=timeout)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_web_bridge] In-tab JavaScript executed successfully:\n{json.dumps(result, indent=2)}"
                        }
                    ]
                }
            else:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_web_bridge] Cannot execute script: Chrome Companion Extension is not connected on ws://127.0.0.1:8765."
                        }
                    ]
                }

        elif action == "click_element":
            target = selector or arguments.get("target", "")
            if daemon and daemon.is_connected():
                res = daemon.click_element(target, timeout=timeout)
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_web_bridge] Click dispatched to '{target}': {json.dumps(res)}"
                        }
                    ]
                }
            else:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🌐 [antigravity_web_bridge] Cannot click element '{target}': Extension not connected on ws://127.0.0.1:8765."
                        }
                    ]
                }

        else:
            raise ValueError(f"Unknown web bridge action: {action}")

    elif name == "antigravity_spatial_memory":
        storage_path = arguments.get("storage_path")
        graph = get_spatial_graph(storage_path)
        if graph is None:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": "❌ [antigravity_spatial_memory] SpatialMemoryGraph engine is unavailable."
                    }
                ]
            }

        action = arguments.get("action", "get_anchor")

        if action == "register_canvas":
            x = float(arguments.get("x", 0.0))
            y = float(arguments.get("y", 0.0))
            width = float(arguments.get("width", 800.0))
            height = float(arguments.get("height", 600.0))
            metadata = arguments.get("metadata")
            canvas = graph.register_canvas(x, y, width, height, metadata)
            graph.serialize()
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🧠 [antigravity_spatial_memory] Canvas registered:\n{json.dumps(canvas, indent=2)}"
                    }
                ]
            }

        elif action == "commit_feature":
            feat_name = arguments.get("name")
            if not feat_name:
                raise ValueError("Missing 'name' for commit_feature")
            norm_x = float(arguments.get("norm_x", 0.0))
            norm_y = float(arguments.get("norm_y", 0.0))
            category = arguments.get("category", "landmark")
            properties = arguments.get("properties")
            node = graph.commit_feature(feat_name, norm_x, norm_y, category, properties)
            graph.serialize()
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🧠 [antigravity_spatial_memory] Feature committed '{feat_name}':\n{json.dumps(node, indent=2)}"
                    }
                ]
            }

        elif action == "get_anchor":
            anchor_name = arguments.get("name") or arguments.get("anchor_name")
            if not anchor_name:
                raise ValueError("Missing 'name' for get_anchor")
            t0 = time.perf_counter()
            anchor = graph.get_anchor(anchor_name)
            query_time_ms = (time.perf_counter() - t0) * 1000.0
            if anchor:
                res_data = {
                    "found": True,
                    "name": anchor_name,
                    "anchor": anchor,
                    "query_time_ms": round(query_time_ms, 5)
                }
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"🧠 [antigravity_spatial_memory] Anchor found ({query_time_ms:.4f}ms):\n{json.dumps(res_data, indent=2)}"
                        }
                    ]
                }
            else:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"⚠️ [antigravity_spatial_memory] Anchor '{anchor_name}' not found."
                        }
                    ]
                }

        elif action == "list_anchors":
            anchors_list = list(graph.nodes.keys())
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🧠 [antigravity_spatial_memory] Known anchors ({len(anchors_list)} total):\n{json.dumps(anchors_list, indent=2)}"
                    }
                ]
            }

        elif action == "get_state":
            state = graph.to_dict()
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"🧠 [antigravity_spatial_memory] Graph state:\n{json.dumps(state, indent=2)}"
                    }
                ]
            }

        else:
            raise ValueError(f"Unknown spatial memory action: {action}")

    else:
        raise ValueError(f"Unknown tool: {name}")


def handle_tool_call(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """
    Executes a requested MCP tool call intercepted and managed by GovernorMiddleware.
    """
    global GOVERNOR_MIDDLEWARE
    middleware = GOVERNOR_MIDDLEWARE

    if middleware is not None:
        approved, modified_args, reason = middleware.before_tool_call(name, arguments)
        if not approved:
            res = {
                "content": [
                    {
                        "type": "text",
                        "text": f"🛑 [Governor] Tool call '{name}' rejected: {reason}",
                    }
                ],
                "isError": True,
                "odometer": middleware.governor.odometer.to_compact_dict(),
            }
            return res

        raw_result = _dispatch_tool_call(name, modified_args)
        return middleware.after_tool_call(name, modified_args, raw_result)

    return _dispatch_tool_call(name, arguments)

# Alias for MCP execution
execute_tool_call = handle_tool_call



def run_stdio_server():
    """Main stdio JSON-RPC loop for MCP."""
    sys.stderr.write("🔌 Antigravity-OS MCP Server v1.2.0 starting on stdio...\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method")
            params = req.get("params", {})

            if method == "initialize":
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {
                            "tools": {}
                        },
                        "serverInfo": {
                            "name": "antigravity-os",
                            "version": "1.2.0"
                        }
                    }
                }
            elif method == "notifications/initialized":
                continue
            elif method == "ping":
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {}
                }
            elif method == "tools/list":
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "tools": list_tools()
                    }
                }
            elif method == "tools/call":
                tool_name = params.get("name")
                tool_args = params.get("arguments", {})
                res = handle_tool_call(tool_name, tool_args)
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": res
                }
            else:
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32601,
                        "message": f"Method not found: {method}"
                    }
                }

            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()

        except Exception as err:
            err_resp = {
                "jsonrpc": "2.0",
                "id": req.get("id") if 'req' in locals() else None,
                "error": {
                    "code": -32603,
                    "message": str(err)
                }
            }
            sys.stdout.write(json.dumps(err_resp) + "\n")
            sys.stdout.flush()


if __name__ == '__main__':
    if '--test-tools' in sys.argv or '--list-tools' in sys.argv:
        print(json.dumps({"ok": True, "tools": [t["name"] for t in list_tools()]}))
        sys.exit(0)
    run_stdio_server()
