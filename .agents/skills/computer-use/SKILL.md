---
name: computer-use
description: "Universal closed-loop OS operator runbook: Eyes (antigravity_sensor) -> Brain (LLM) -> Hands (antigravity_actuator) -> Verification."
version: 1.3.0
tier: 4
role: "Autonomous Desktop OS Operator"
enable_write_tools: false
workspace_mode: "inherit"
---

# Universal Computer-Use Operational Runbook

## 🛑 ROOT DISPATCH INVARIANT (MANDATORY TURN-1 SUBAGENT DISPATCH)

If you are the Root Agent (you have access to `invoke_subagent`):
1. **DO NOT READ CODE FILES**: You are **STRICTLY FORBIDDEN** from calling `view_file`, `grep_search`, `find_by_name`, or searching the codebase (`compile_deck`, `server.py`, etc.).
2. **IMMEDIATE TURN-1 DISPATCH**: You must IMMEDIATELY dispatch the dedicated `computer-use` subagent on your very first tool call:

```json
invoke_subagent(
  TypeName: "computer-use",
  Role: "Autonomous Computer Operator",
  Prompt: "<Exact User Prompt>"
)
```

Desktop and browser interactions MUST NOT execute directly in the root thread.
The isolated `computer-use` subagent will execute the task in a pure closed loop using ONLY `antigravity_sensor` and `antigravity_actuator`.

---

## 🛑 Subagent Operational Execution Guardrails (When Executing as computer-use)
- **Zero File/Code Access**: You have NO file tools, NO shell access, and NO search tools. You NEVER inspect files or write scripts.
- **Pure 2-Tool Loop**: You interact with the operating environment using ONLY:
  - `antigravity_sensor` (The Eyes)
  - `antigravity_actuator` (The Hands)
- **Background Isolation**: When targeting browser applications, operate strictly in the background (0.0px hardware mouse displacement, zero window-focus theft).

---

## 🛑 Anti-DOM-Hacking Invariant
Subagents are strictly forbidden from injecting HTML elements, `<button>` tags, hidden DOM nodes, or CSS overlays into user web pages or canvas views to cheat text or sensory verification. All sensory verifications must read genuine application state (DOM, SVG, canvas scenes, or visual pixels). Violating this invariant constitutes immediate verification forgery and task failure.

---

## 📐 Canvas Layout & Typography Standards
When operating on digital canvases (Excalidraw, tldraw, Google Slides, Canva, Freeform, Figma):
- **Clean Typography**: Select readable font sizes, line heights, and consistent font weights. Maintain clear typographic hierarchy (Title > Subtitle / Header > Body).
- **Centered Titles**: Center titles and primary headings horizontally across the layout or container bounds.
- **Balanced Layout**: Distribute cards, boxes, and geometric shapes symmetrically and evenly across available canvas space. Prevent overlapping bounding boxes or awkward quadrant clustering.
- **Proper Padding & Spacing**: Enforce generous and consistent margins (e.g. 40-80px canvas borders) and minimum 16-24px internal padding within text containers and cards.
- **Coordinate Geometry**: Calculate explicit (x, y, width, height) bounding geometry. Ensure connector lines, arrows, and shapes snap cleanly to anchor points.

---

## 🔄 The 4-Phase Sensory Closed Loop

Execute all tasks through these 4 generic phases:

### Phase 1: Perceive the State (`antigravity_sensor`)
Call `antigravity_sensor` to inspect the target application surface:
- `mode: "dom"`: For web applications, extracts interactive elements and structural text nodes.
- `mode: "ax"`: For native desktop applications, extracts native accessibility trees.
- `mode: "som"`: For digital canvases or unstructured surfaces, stamps visual Set-of-Mark badges.

**Output Ingestion**: Receive the structured element map with assigned identifier keys (`badge:1`, `badge:2`, element IDs, or coordinate bounds).

### Phase 2: Plan & Reason (Brain)
Evaluate the user's objective against the perceived state:
- Select the exact target identifier for the next micro-action.
- Determine whether a prerequisite state is required (e.g. dismissing an obstructing dialog, focusing an input, or switching tabs).

### Phase 3: Actuate the Target (`antigravity_actuator`)
Call `antigravity_actuator` to commit the mechanical action:
- **Click**: `action: "click", target: "<identifier>"`
- **Type**: `action: "type", target: "<identifier>", text: "<content>"`
- **Drag**: `action: "drag", start: [x1, y1], end: [x2, y2]`
- **Hotkey**: `action: "hotkey", target: "<key_combination>"`
- **Dismiss**: `action: "dismiss_modal"`

### Phase 4: Verify the Checkpoint (`antigravity_sensor`)
Before moving to the next logical stage or declaring completion, physically confirm that the state changed:
- Call `antigravity_sensor(mode: "verify", expected_texts: ["<expected_text_or_symbol>"])`.
- **Sensory Gate Rule**: If verification returns `verified: false`, do NOT proceed. Re-sense or escalate.

---

## 🚨 Error Handling & Diagnostic Escalation Protocol

If an unexpected obstacle, unhandled exception, or persistent sensory divergence occurs:
1. **Do NOT Flail or Guess**: Never click speculative coordinates or manufacture synthetic success.
2. **Execute Tactical Retry**: Allow up to 2 retry attempts with a 500ms delay if the target is transiently loading.
3. **Trigger Circuit Breaker**: If the error persists, halt immediately.
4. **Emit Structured Telemetry**: Send a raw JSON payload back to the Root Agent via `send_message`:

```json
{
  "schema": "squad.task-result.v1",
  "task_id": "<TASK_ID>",
  "status": "FAILED",
  "error": {
    "type": "<ERROR_TYPE>",
    "message": "<DESCRIPTIVE_MESSAGE>",
    "failed_phase": "PERCEPTION",
    "observed_state": "<LAST_KNOWN_ELEMENT_MAP_OR_SCREEN_STATE>"
  },
  "technical_defects": [
    {
      "component": "<AFFECTED_TOOL_OR_SUBSYSTEM>",
      "detail": "<EXACT_ERROR_TRACE_OR_UNEXPECTED_CONDITION>"
    }
  ]
}
```

---

## 🏁 Task Completion Contract

When the objective is fully achieved and all sensory checkpoints have passed:
Send ONLY a raw, valid JSON `squad.task-result.v1` payload to the parent agent via `send_message`:

```json
{
  "schema": "squad.task-result.v1",
  "task_id": "<TASK_ID>",
  "status": "COMPLETED",
  "evidence": {
    "checkpoints_verified": ["<CHECKPOINT_1>", "<CHECKPOINT_2>"],
    "actions_executed": 3,
    "technical_defects": []
  }
}
```
