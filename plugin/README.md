# ⚡ Antigravity-OS: Universal Autonomous Desktop Agent & Sensorimotor Creative Studio

**Antigravity-OS (v1.1.0)** is an autonomous macOS desktop computer-use operating system and sensorimotor creative studio. It bridges high-level semantic AI planning with direct macOS C API hardware actuation (`CoreGraphics`, `ScreenCaptureKit`, `AXUIElement`) and biological motor pacing.

---

## 🚀 1-Click Installation

### Option A: Gemini / Antigravity Plugin Config
Add the plugin directory to your Gemini plugin configuration:
```bash
# Plugin directory path
/Users/USER/.gemini/config/plugins/antigravity-os
```

### Option B: Model Context Protocol (MCP) Server Setup
Add `antigravity-os` to your `mcpServers` configuration (e.g. in `~/.gemini/antigravity/mcp_config.json` or cursor/claude settings):
```json
{
  "mcpServers": {
    "antigravity-os": {
      "command": "python3",
      "args": [
        "/Users/USER/.gemini/config/plugins/antigravity-os/server/mcp_server.py"
      ]
    }
  }
}
```

---

## 🎨 Sensorimotor Creative Studio UI

Launch the interactive dark-mode Antigravity Studio in any modern browser:
```bash
# Open interactive studio
open /Users/USER/Projects/antigravity-os/examples/studio.html

# Open classic canvas
open /Users/USER/Projects/antigravity-os/examples/digital_canvas.html
```

### Studio Features
- **Retina DPI Canvas**: Crystal-clear rendering scaling dynamically with `window.devicePixelRatio`.
- **Tool Selector**: Pencil and Eraser with smooth blending.
- **Color Palette**: 11 curated swatches + custom color picker.
- **Brush Size Slider**: 1px to 50px with real-time brush preview indicator.
- **Speed Mode Selector**: Switch on the fly between Instant, Fast, Human-Paced, and Slow Sketch.
- **AI Action Bar**: One-click biological vector presets:
  - 🧽 **SpongeBob Character**: Character portrait with buck teeth, tie, and eyes.
  - 🍍 **Bikini Bottom World**: Pineapple house, floating jellyfish, and bubbles.
  - 🏈 **Football Seams**: Ellipsoid contour with snapped longitudinal seam and laces.
  - 🚀 **Rocket Ship**: Sleek fuselage, porthole window, thruster flames, and fins.
- **Live Telemetry Bar**: Real-time velocity gauge (`px/sec`), stroke count, waypoint counter, and execution status.
- **Export**: 1-click PNG image export and JSON vector stroke coordinates export.

---

## 🧠 Biological Motor Control & Speed Modes

`FastActuator` and `HybridPaintingOrchestrator` implement biological human motor kinematics:

| Speed Mode | Inter-Step Delay | Transit Delay | Kinematics & Characteristics |
| :--- | :--- | :--- | :--- |
| **`instant`** | 0 ms | 0 ms | 200 Hz machine burst for instantaneous benchmark execution. |
| **`fast`** | 2–4 ms | 10–20 ms | ~60 Hz smooth animation cadence. |
| **`human`** | 12–18 ms | 60–120 ms | Flash-Hogan minimum-jerk polynomial ($s = 10\tau^3 - 15\tau^4 + 6\tau^5$), Viviani Two-Thirds Power Law ($v \propto \kappa^{-1/3}$) curvature deceleration, and micro-pauses at sharp inflections. |
| **`slow_sketch`** | 30–50 ms | 200–300 ms | Deliberate artisan pacing with contemplative pen-up transit pauses. |

---

## 🔌 Exposed MCP Tools

1. **`antigravity_draw_canvas`**
   - Draws semantic vector presets or natural language sketches directly onto digital canvases with tactical contour snapping and biological motor pacing.
   - Arguments: `preset` (`"football"`, `"rocket"`, `"spongebob"`, `"bikini_bottom"`), `speed_mode` (`"instant"`, `"fast"`, `"human"`, `"slow_sketch"`), `canvas_origin`, `dry_run`.

2. **`antigravity_mouse_actuate`**
   - Directly executes sub-millisecond CoreGraphics cursor movement, clicks, double-clicks, right-clicks, straight drags, and Flash-Hogan minimum-jerk Bézier strokes.
   - Arguments: `action`, `x`, `y`, `start_x`, `start_y`, `end_x`, `end_y`, `p0`, `p1`, `p2`, `speed_mode`, `steps`, `duration`.

3. **`antigravity_capture_screen`**
   - Captures full-resolution desktop display or target window screenshot via hardware-accelerated macOS APIs.
   - Arguments: `output_path`, `app_name`.

4. **`antigravity_inspect_ui`**
   - Discovers application window bounds, accessibility tree coordinates, or Chrome DOM elements.
   - Arguments: `app_name`, `mode` (`"accessibility"`, `"dom"`, `"all"`), `query`.

---

## 💻 CLI Usage Examples

```bash
# Execute hybrid painting demo with human biological speed mode
python3 src/creative/hybrid_painter.py --demo football --speed-mode human

# Dry-run planning with slow sketch artisan pacing
python3 src/creative/hybrid_painter.py --demo rocket --dry-run --speed-mode slow_sketch

# FastActuator straight drag with biological acceleration
python3 src/actuation/fast_actuator.py --drag 100,100,500,400 --speed-mode human

# Minimum-jerk Bézier stroke
python3 src/actuation/fast_actuator.py --bezier 100,100,250,50,400,200 --speed-mode fast

# Run comprehensive automated test suite
python3 tests/test_speed_control_and_studio.py
```

---

## 📄 License

MIT License. Copyright (c) 2026 Sathvik V.
