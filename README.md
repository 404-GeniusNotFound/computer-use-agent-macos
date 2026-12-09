# Computer-use agent for macOS

An MCP server that lets an AI agent use a Mac the way a person does: it looks at the screen, works out what is on it, then moves the mouse, clicks and types, and checks that the screen changed the way it expected.

It is a personal project. It was built and tested on macOS with Chrome, Google Slides, and native apps. It is not affiliated with Google or any AI lab; "Antigravity" in the code and file names is the name this project started under.

## What it can do

- **See the screen three ways:** the macOS accessibility tree (`AXUIElement`), the browser DOM over the Chrome DevTools Protocol, and screenshots.
- **Act:** clicks, typing and drags through native macOS events, with human-paced mouse movement.
- **Work in the background:** it can drive Chrome over the DevTools Protocol without moving your cursor. It built a three-slide Google Slides deck in under five minutes this way.
- **Check its own work:** after an action it looks at the screen again to see whether the action worked, before moving on.
- **Stay in bounds:** clicks are kept inside the target window, and a task can be aborted part-way through.
- **Remember layouts:** a small spatial memory of where things were on a screen.

The server exposes 16 tools, for example `antigravity_sensor`, `antigravity_actuator`, `antigravity_ground_and_click`, `antigravity_browser_actuate`, `antigravity_native_app_actuate`, `antigravity_capture_screen`, `antigravity_inspect_ui` and `antigravity_run_playbook`. The full list with schemas is in `src/mcp/server.py`.

## How it fits together

```
AI agent  ──MCP (stdio)──▶  mcp_server.py
                               ├─ perception   screen capture, accessibility tree, Chrome DOM, annotated screenshots
                               ├─ grounding    turns "click Compose" into screen coordinates
                               ├─ actuation    native mouse and keyboard events, Chrome DevTools Protocol
                               ├─ governor     keeps actions inside the target window, can stop a running task
                               └─ bridge       WebSocket link to a Chrome extension (localhost only)
```

More detail is in [ARCHITECTURE.md](ARCHITECTURE.md) and `docs/`.

## Layout

| Folder | What is in it |
|---|---|
| `src/` | The agent: perception, actuation, grounding, memory, governor, a small status HUD (Swift) |
| `plugin/` | The packaged version: MCP server, Chrome extension, skills |
| `examples/` | Small demos: drawing on a canvas, browser tasks, perception benchmarks |
| `tests/` | Test suite, mostly for the pieces that do not need a screen |

## Try it

You need a Mac with Python 3. Grant your terminal or editor **Accessibility** and **Screen Recording** permission in System Settings, because the agent cannot see or control anything without them.

Add the server to an MCP client:

```json
{
  "mcpServers": {
    "computer-use": {
      "command": "python3",
      "args": ["/path/to/this/repo/plugin/server/mcp_server.py"]
    }
  }
}
```

Some tests need a live desktop and Chrome and will skip or fail on a machine without them.

## Safety and security

This software can click and type on your computer, so treat it like one.

- Run it only on a machine you control, and watch the first runs.
- The local control socket is owner-only (mode 600).
- The Chrome bridge listens on `127.0.0.1` only and rejects requests from web pages: it accepts only local tools and your own browser extension, and sends no permissive CORS header.
- Task runners that execute commands are meant for tasks you wrote. Do not point them at untrusted input.

Found a problem? Open an issue.

## Licence

MIT. See [LICENSE](LICENSE).
