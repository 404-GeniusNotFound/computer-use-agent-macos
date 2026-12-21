# Computer-use agent for macOS

Tell your Mac what to do in plain words, and it does it: it opens the app, moves the mouse, clicks, types, and checks the screen to see that it worked.

![Animation: on a Mac, the agent plays a song in Spotify, records a video, sends a WhatsApp message, and opens a hotel booking in Chrome.](docs/media/demo.svg)

*Drawn from tasks the agent has done, with made-up names. You give it tasks from an AI app that supports MCP.*

## Things you can ask

| Say this | What it does |
|---|---|
| "Open Spotify and play this song" | Opens Spotify, searches for the song and presses play |
| "Record a video of me" | Opens Photo Booth and presses record |
| "Text Asha on WhatsApp: I'll reach by 6" | Opens the right chat, types the message and sends it |
| "Book a hotel for Saturday" | Searches in Chrome, picks a hotel and opens the booking |

Photo Booth has a saved shortcut. For the rest, the AI model reads the screen and works out the clicks with the same 16 tools, so results can vary with the model you connect and the app you use.

## How it works

1. **Look.** It reads the screen in up to three ways: the macOS accessibility tree, the page structure in Chrome, and screenshots.
2. **Mark.** It puts a numbered box on each button and field it finds, so the model can say "click 2" instead of guessing a position.
3. **Act.** It moves the mouse, clicks and types, or controls Chrome in the background without touching your cursor.
4. **Check.** It looks again after each action. If the screen did not change as expected, it tries another way.

Clicks stay inside the window it is working in, and you can stop a task part-way through. It also remembers where things were on a screen, to find them faster next time.

## The 16 tools

| Job | Tools (each starts with `antigravity_`) |
|---|---|
| Look | `sensor`, `capture_screen`, `inspect_ui` |
| Click and type | `actuator`, `ground_and_click`, `mouse_actuate`, `pipeline_actuate`, `native_app_actuate` |
| Open and use apps | `launch_app`, `launch_browser`, `browser_actuate`, `web_bridge` |
| Draw | `draw_canvas` |
| Remember | `spatial_memory`, `run_playbook`, `view_playbook` |

"Antigravity" is the name this project started under. It is a personal project and is not affiliated with Google or any AI lab.

## A LangGraph agent built on these tools

[langgraph-mac-agent](https://github.com/404-GeniusNotFound/langgraph-mac-agent) uses this server to run browser tasks as a graph of checked steps. It adds approval before risky clicks, a knowledge graph and Temporal workflows.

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
