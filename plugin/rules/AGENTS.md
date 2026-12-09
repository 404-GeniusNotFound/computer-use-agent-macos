# Antigravity-OS Global Agent Invariants

The following machine-wide architectural invariants govern all AI agents operating under the `antigravity-os` plugin and computer-use subsystem.

---

## Invariant 1: Zero Per-Task Script Generation (In-Situ Dynamic Agency)

- **Strict Prohibition on Bespoke Script Files**: Agents are **STRICTLY FORBIDDEN** from generating ephemeral Python or Node.js scripts on disk (e.g. `slides.py`, `draw_circle.py`, `click_target.py`) to execute user desktop interactions, browser navigation, or creative tasks.
- **Architectural Boundary**:
  - *Engineering Mode*: Authoring persistent repository features, test suites, or database schemas legitimately creates and edits code files.
  - *Desktop Actuation & Navigation*: Interacting with user desktop applications (Google Slides, Canva, Figma, Chrome, Freeform) must execute **dynamically in-memory** through the resident perception-actuation loop via exposed MCP tools (`antigravity_mouse_actuate`, `antigravity_inspect_ui`, `antigravity_web_bridge`, `antigravity_capture_screen`).
- **Rationale**: Creating temporary scripts on disk introduces file clutter, security risks, latency, and circumvents the calibrated velocity profiles and coordinate translation engines of the resident runtime.

---

## Invariant 2: Chrome Extension DOM Bridge Priority

- **Structural DOM Priority Over Pixel Vision**: When interacting with web applications inside Google Chrome, agents **MUST strictly prioritize DOM structural inspection** via the Web Companion Extension (`ws://127.0.0.1:8765`) or CDP over heuristic visual mark detection or slow OCR scanning.
- **Perception Hierarchy**:
  1. **Tier 1 (Sub-millisecond)**: Live Chrome Extension DOM Bridge (`antigravity_web_bridge` over `ws://127.0.0.1:8765`).
  2. **Tier 2 (Fallback CDP)**: Chrome DevTools Protocol port 9222 / AppleScript DOM evaluation (`ChromeCDPInspector`).
  3. **Tier 3 (Desktop Apps)**: Native macOS Accessibility (`AXUIElement` / `antigravity_inspect_ui`).
  4. **Tier 4 (Visual Fallback)**: ScreenCaptureKit high-speed screenshot + Set-of-Mark (SoM) visual tagger (`antigravity_capture_screen`).
- **Coordinate Translation Invariant**: Viewport coordinates from DOM elements must always be translated to global macOS screen coordinates before actuation:
  $$\text{screen\_x} = \text{window\_x} + \text{viewport\_x}$$
  $$\text{screen\_y} = \text{window\_y} + \text{viewport\_y}$$

---

## Invariant 3: CoreGraphics Trusted HID Invariant

- **Native C Event Tap Dispatch**: All mouse moves, clicks, drags, and keyboard events must route through macOS CoreGraphics C API (`CGEventCreateMouseEvent`, `CGEventPost` to `kCGHIDEventTap`) via `fast_actuator`.
- **Calibrated Biological Motor Kinematics**: Synthetic mouse actions must adhere to physiological human velocity profiles:
  - `instant`: 0ms delay, 200 Hz machine burst (benchmarks and programmatic transfers).
  - `fast`: 2-4ms inter-step delay (~60 Hz) for rapid UI manipulation.
  - `human`: 12-18ms inter-step delay, Flash-Hogan minimum-jerk polynomial acceleration, Viviani Two-Thirds Power Law curvature deceleration, micro-pauses at sharp inflection points, and 60-120ms natural transit between strokes.
  - `slow_sketch`: 30-50ms inter-step delay with contemplation pauses.
- **Event Integrity**: Synthetic modifier keys must be cleared post-actuation to prevent stuck modifier state in the operating system.

---

## Invariant 4: Computer-Use Subagent Dispatch & Multi-Turn Session Continuity

- **Mandatory Subagent Delegation**: The root agent acts exclusively as **Buddy** (Master Architecture Coach & Central Dispatcher). All desktop application interactions, browser canvas operations, and mouse/keyboard actuation must be delegated to the specialized `computer-use` subagent.
- **Multi-Turn Session Reuse**:
  - For a new application or task, Root spawns a clean-room `computer-use` subagent.
  - For follow-ups on the same canvas/window (e.g. "Add Nobita next to Doraemon"), Root **MUST NOT kill the subagent or create a blind zero-context replacement**.
  - Root routes follow-ups directly to the existing active `computer-use` session using `send_message`, retaining the active window geometry, canvas zoom, and spatial landmark anchors.
- **Spatial Landmark Registration**: The `computer-use` subagent must register bounding boxes of completed canvas entities (e.g. `{"landmark": "doraemon", "bounds": [x1, y1, x2, y2]}`) in `SpatialMemoryGraph` so follow-up entities can be positioned relative to them without coordinate collision.

---

## Invariant 5: Broad-Niche Playbook Scope (Zero Micro-Drawing Bloat)

- **Prohibition on Micro-Drawing Playbooks**: Agents are **STRICTLY FORBIDDEN from saving playbooks for individual drawings or character sketches** (e.g. `draw_doraemon.md`, `draw_nobita.md`).
- **Broad Workflow Scope**: Playbooks stored in `~/.antigravity/playbooks/` are strictly reserved for **App Harness & Canvas Priming Workflows** (e.g. `canva_prepare_draw_canvas`, `apple_freeform_prepare_canvas`, `figma_prepare_drawing_canvas`, `google_slides_prepare_canvas`).
- **Dynamic In-Memory Rendering**: Once an app canvas is primed via a broad playbook, semantic figures (Doraemon, Nobita, diagrams) are generated dynamically in-memory using Bézier vector kinematics.

---

## Invariant 6: Physical Ink Sensory Gate (Visual Delta Verification)

- **Canvas Delta Invariant**: Before declaring a drawing action complete, agents must physically verify that dark or colored ink strokes actually rendered on the canvas via `antigravity_capture_screen` ($>2.0\%$ pixel delta on canvas region).
- **Prohibition on Premature Success**: Simply posting CoreGraphics cursor coordinates without visible ink persisting on the canvas is treated as a fatal verification failure and must be escalated via `HypothesisEscalator`.

---

## Invariant 7: Strict Immediate Source Intercept & Diagnostic Radiator Invariant

- **Immediate Source Intercept (Next Tool Call Constraint)**:
  - If any tool output returns an exception, error, traceback, or activity failure, the very next tool call is **STRICTLY FORBIDDEN from editing or modifying the caller, runner, or test script** (e.g. adding `try/except` blocks, tweaking caller arguments, or mocking dependencies to bypass the issue).
  - The very next tool call **MUST be directed at the root source file in `src/`** targeting the underlying class, function, or method definition as the entry point.
- **Mandatory Diagnostic Radiator Chain of Thought**:
  - On any turn immediately following an error or exception, the agent MUST articulate a structured 5-point Diagnostic Radiator before issuing the fix:
    1. **Impact & Observed Evidence**: Exact exception type, error message, and failing stack frame.
    2. **Source Entry Point**: Exact root file path in `src/` and the target AST symbol (`class` / `def`) responsible.
    3. **First-Principles Root Cause**: Why the source code failed under these inputs.
    4. **Immediate Source Intercept**: Concrete code modification to be executed directly in `src/`.
    5. **Zero-Workaround Attestation**: Explicit negative assertion stating that no runner script, test harness, or caller is being modified to circumvent the defect.
- **Machine-Wide Scope**: This invariant is universally binding across all Antigravity chats, subagents, and projects without exception.

---

## Invariant 8: Hey Buddy (Architect/Diagnostician) vs. Computer-Use (Zero-Read Execution)

- **Hey Buddy (Root Agent Boundary)**: The root agent acts exclusively as Buddy—the System Architecture Mentor, Diagnostic Lead, and Master Dispatcher. Hey Buddy legitimately reads codebase files to plan, diagnose errors, and make system-level code modifications.
- **Fast Computer-Use Subagent Dispatch**: Whenever the user provides ANY physical task outside Antigravity (opening a Chrome tab, interacting with web apps, macOS native apps, Google Slides, Google Docs, Canva, Figma, Freeform, Blender, terminal GUI, system settings), Hey Buddy must automatically classify the task as `DESKTOP_OR_BROWSER_COMPUTER_USE` and dispatch the dedicated execution subagent (`computer-use`) immediately ($\le 1$ second) with a pre-compiled structured task envelope (`squad.task-envelope.v2`).
- **Zero Engine-Read Invariant for Operational Execution**: The operational subagent (`computer-use`) is **STRICTLY FORBIDDEN from re-reading engine implementation files (`fast_actuator.py`, `cdp_actuator.py`, `server.py`, etc.), inspecting codebase files, or calling generic `view_file` during operational execution**. All operational parameters are ingested via the task envelope, and playbook lookups must route strictly through the sandboxed `antigravity_view_playbook` tool. Execution routes directly over the resident daemon highway (`/tmp/antigravity_motor.sock` or warm CDP) in a single continuous batch.

---

## Invariant 9: Strict Ban on Focus-Theft Scripting & Browser-First Isolation

- **Absolute Prohibition on Window Raising & AppleScript `activate`**: Agents and subagents are **STRICTLY FORBIDDEN from executing AppleScript (`osascript`) commands with `activate`** or invoking `NSRunningApplication.activate()` to force Google Chrome or any target window to the front.
- **Prohibition on `System Events` Keystroke Injections**: Agents are **STRICTLY FORBIDDEN from using `tell application "System Events"` keystrokes** for background web or desktop automation, as this hijacks the user's active keyboard buffer.
- **100% Browser-First CDP Isolation**: All web, canvas, and browser automation (Google Slides, Canva, Figma, coding platforms, social media, web forms) must execute **in the background over Chrome DevTools Protocol (CDP port 9222)** via `antigravity_browser_actuate` or `universal_dom.py`.
- **Physical Mouse & Focus Invariant**: Background browser tasks must maintain strictly **0.0 px physical hardware cursor displacement** and **zero window-focus theft**. The user's active typing and mouse control in Antigravity or code editors must remain 100% undisturbed throughout execution.

