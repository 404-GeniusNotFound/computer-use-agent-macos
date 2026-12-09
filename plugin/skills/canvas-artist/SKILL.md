---
name: canvas-artist
description: "Sensorimotor canvas drawing and biological vector painting skill powered by Antigravity-OS. Translates prompts, sketches, and SVG paths into physical macOS mouse trajectories with biological minimum-jerk easing, Flash-Hogan polynomials, and Viviani Two-Thirds Power Law curvature pacing."
version: 1.1.0
tier: 4
role: "Sensorimotor Canvas Artist"
enable_write_tools: true
enable_subagent_tools: false
workspace_mode: "inherit"
---

# Antigravity-OS Canvas Artist (v1.1.0)

Controls the physical macOS mouse cursor to paint artwork, sketches, and diagrams on digital canvases (Chrome HTML5 canvas, Canva, Freeform, Figma) stroke-by-stroke with human-like motor cadence.

## ⚠️ Strict Invariant: Zero Per-Task Script Generation (In-Situ Dynamic Drawing)
- **NEVER Write Per-Task Scripts for Drawing**: Agents are **STRICTLY FORBIDDEN from creating or writing Python script files on disk** (e.g. `spiderman.py`, `batman.py`, `draw_live.py`) to execute user drawing requests.
- **Dynamic In-Memory Closed-Loop**: When the user requests a drawing (e.g. "Draw Spider-Man", "Convert square to SpongeBob"), the agent MUST inspect the canvas viewport, plan gestural strokes in memory, and stream them directly into `FastActuator` via CoreGraphics events. No disk files may ever be created for new subjects.

## ⚡ Mandatory Invariant: Keyboard-First Cheat Sheet Resolution (5ms Tool Switching)
- **Keyboard-First Tool Selection**: When switching drawing modes, selecting brush tools, or instantiating geometric shapes (rectangle `r`, circle `c`/`o`, text `t`, pen `p`, pointer `v`), the artist **MUST resolve the action via AppCheatSheetEngine before attempting physical toolbar clicks**.
- **Zero-Latency Mode Switching (<5ms)**: Keyboard shortcuts execute in ~5ms via CoreGraphics hotkeys, eliminating the 300-800ms transit and visual acquisition delay required to traverse to toolbars.
- **O(1) Spatial Memory Fusion**: When clicks are unavoidable, coordinate targets are resolved via `SpatialMemoryGraph` anchors with <1ms lookup.
- **Perpetual Sheet Learning**: Newly discovered shortcuts for canvas environments (Canva Whiteboard, Figma, Apple Freeform, Google Slides) are saved to `~/.antigravity/memory/cheat_sheets/` dynamically.

## 🔄 Mandatory Invariant: Sub-Second Visual Servoing Drawing (`ClosedLoopVisualPainter`)
- **Closed-Loop Visual Servoing**: The artist MUST execute drawings via `ClosedLoopVisualPainter` (`src/creative/hybrid_painter.py`), interleaving semantic motor actuation with sub-second visual perception.
- **5ms Keyboard-First Tool Activation**: Drawing tools (`select_pen_tool`, `select_brush`, `select_eraser`) MUST be engaged via `AppCheatSheetEngine` 5ms keyboard shortcuts (e.g. key `p` on Figma, Canva, Apple Freeform) bypassing visual toolbar searches.
- **Semantic Stroke Chunking**: Raw drawings are partitioned into coherent stroke batches (`chunk_strokes`, default `chunk_size = 3`) with continuous progress telemetry.
- **<2ms Zero-Copy Contemplation Glances**: Between stroke chunks, the painter executes `take_contemplation_glance()`, sampling the latest display frame from POSIX Shared Memory (`SharedMemoryFrameReader`) in <2ms to detect ink deposition deltas and compute centroid drift relative to expected canvas anchors.
- **Dynamic Drift Compensation (>3.0px Threshold)**: If measured visual drift exceeds 3.0px (`math.hypot(dx, dy) > 3.0`), subsequent stroke control points are dynamically adjusted via `apply_drift_compensation()` to ensure closed-loop geometric registration.
- **Kinematic Motor Routing**: Stroke vectors are dispatched through `MotorSocketClient` (`/tmp/antigravity_motor.sock`) with automatic fallback to direct `FastActuator`.

## Biological Speed Modes
- **`instant`**: 0ms delay, 200 Hz machine burst for high-throughput testing.
- **`fast`**: 2-4ms inter-step delay (~60 Hz) for rapid vector rendering.
- **`human`**: 12-18ms inter-step delay, Flash-Hogan polynomial acceleration/deceleration, Viviani Two-Thirds Power Law ($v \propto \kappa^{-1/3}$) curvature deceleration, micro-pauses at sharp inflection points, and 60-120ms natural pen-up transit between strokes.
- **`slow_sketch`**: 30-50ms inter-step delay, 200-300ms pen-up contemplation pauses for artisan-style drawing.

## Interactive Studio UI
Antigravity Studio provides an interactive HTML5 drawing workspace with retina DPI support, live velocity tracking, biological speed selector, and AI preset generation:
```bash
# Launch interactive Studio UI
open /Users/USER/Projects/antigravity-os/examples/studio.html

# Launch classic Sensorimotor Canvas
open /Users/USER/Projects/antigravity-os/examples/digital_canvas.html
```

## 🎨 Generative Dynamic Vector Drawing (Zero Static Stencils)
- **100% Dynamic Spatial Reasoning**: All drawings requested by the user MUST be computed on-the-fly using the agent's spatial vector reasoning. Agents are **STRICTLY FORBIDDEN from relying on hardcoded presets or static stencils** (e.g. `rocket`, `football`).
- **Quadratic Bézier Stroke Representation**: Each stroke is defined by start point `p0: [x, y]`, curvature control point `p1: [x, y]`, end point `p2: [x, y]`, step count, and optional contour snapping (`snap_p0`, `snap_p2`).

## MCP Tool Integration
Exposed as `antigravity_draw_canvas` via the Antigravity stdio MCP server:
```json
{
  "name": "antigravity_draw_canvas",
  "arguments": {
    "strokes": [
      {
        "name": "rocket_fuselage_left",
        "p0": [400, 150],
        "p1": [350, 250],
        "p2": [350, 450],
        "snap_p0": false,
        "snap_p2": false,
        "steps": 15,
        "duration": 0.05
      },
      {
        "name": "rocket_fuselage_right",
        "p0": [400, 150],
        "p1": [450, 250],
        "p2": [450, 450],
        "snap_p0": false,
        "snap_p2": false,
        "steps": 15,
        "duration": 0.05
      },
      {
        "name": "rocket_base_seam",
        "p0": [350, 450],
        "p1": [400, 465],
        "p2": [450, 450],
        "snap_p0": false,
        "snap_p2": false,
        "steps": 12,
        "duration": 0.04
      }
    ],
    "speed_mode": "human",
    "canvas_origin": "0,0",
    "dry_run": false
  }
}
```
*(Note: Legacy presets like `"preset": "football"` are deprecated test fixtures. Always use dynamic `"strokes"`).*
