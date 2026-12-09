---
name: web-agent-bridge
description: "In-browser DOM perception and Chrome companion bridge skill powered by Antigravity-OS. Extracts interactive DOM nodes, layout geometries, bounding rects, and connects Chrome tab execution to the native desktop loop over WebSocket bridge."
version: 1.2.0
tier: 4
role: "Browser DOM & Chrome Companion Operator"
enable_write_tools: true
enable_subagent_tools: false
workspace_mode: "inherit"
---

# Antigravity-OS Web Agent Bridge (v1.2.0)

Enables real-time, bi-directional interaction between Antigravity AI agents and Google Chrome web applications via an unpacked Manifest V3 Chrome Companion Extension and local WebSocket bridge (`ws://127.0.0.1:8765`).

## ⚠️ Strict Invariant: Zero Per-Task Script Generation (In-Situ Dynamic Agency)

- **Do Not Author Bespoke Automation Scripts**: Agents are **STRICTLY FORBIDDEN from creating or writing Python/Node script files on disk** (e.g. `scrape_page.py`, `click_login.py`, `tab_runner.js`) to interact with browser pages.
- **In-Situ Execution**: All DOM inspection, element query, and script execution must occur in-memory through the `antigravity_web_bridge` MCP tool and the native CoreGraphics actuator (`antigravity_mouse_actuate`).

---

## Architectural Architecture

```
+---------------------------+          WebSocket          +-----------------------------+
|    Antigravity Agent      | <==== ws://127.0.0.1:8765 ===> |  Antigravity-OS Chrome Ext  |
|  (mcp_server / Daemon)    |                             | (Manifest V3 Background SW) |
+---------------------------+                             +-----------------------------+
             |                                                           |
             | Native HID                                                | getBoundingClientRect()
             v                                                           v
+---------------------------+                             +-----------------------------+
|    macOS CoreGraphics     | ==========================> |       Web Page DOM Tree     |
|   (FastActuator Click)    |                             | (Google Slides, Canva, etc) |
+---------------------------+                             +-----------------------------+
```

### 1. Element Extraction Contract
When `antigravity_web_bridge` is invoked with `action="inspect_dom"`, the content script traverses all interactive nodes and returns structured metadata:

```json
[
  {
    "id": "docs-title-input",
    "role": "input",
    "text": "Untitled presentation",
    "tag": "input",
    "bounds": { "x": 120.0, "y": 45.0, "w": 250.0, "h": 32.0 },
    "center": [245.0, 61.0]
  }
]
```

### 2. Global Screen Coordinate Translation
Viewport coordinates extracted from `getBoundingClientRect()` are relative to the browser content viewport. The bridge maps these to global macOS screen coordinates:

$$\text{screen\_x} = \text{window\_x} + \text{viewport\_x}$$
$$\text{screen\_y} = \text{window\_y} + \text{viewport\_y}$$

Physical mouse clicks dispatched via `antigravity_mouse_actuate` land precisely on the target element with biological kinematic profiles.

---

## Extension Installation & Setup

1. Open Google Chrome and navigate to `chrome://extensions`.
2. Enable **Developer mode** toggle in the top-right corner.
3. Click **Load unpacked**.
4. Select the extension directory:
   `/Users/USER/.gemini/config/plugins/antigravity-os/extension`
5. The extension will automatically connect to `ws://127.0.0.1:8765`.

---

## MCP Tools Reference

### `antigravity_web_bridge`
- `action="inspect_dom"`: Extracts all visible buttons, links, inputs, and custom interactive components.
- `action="execute_js"`: Executes arbitrary JavaScript in the context of the active tab (`code="document.title"`).
- `action="click_element"`: Dispatches a synthetic DOM click to a specific element selector or ID (`selector="#submit-btn"`).
- `action="status"`: Checks bridge connection and connected extension count.

### Example Workflow
1. Query DOM elements:
   `antigravity_web_bridge(action="inspect_dom")`
2. Locate target element (e.g. `center: [450, 210]`).
3. Actuate mouse click with biological human pacing:
   `antigravity_mouse_actuate(action="click", x=450, y=210, speed_mode="human")`
