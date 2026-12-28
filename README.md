# Computer-use agent for macOS

Tell your Mac what to do in plain words, and it does it: it opens the app, moves the mouse, clicks, types, and checks the screen to see that it worked.

![Animation: on a Mac, the agent plays a song in Spotify, records a video, sends a WhatsApp message, and opens a hotel booking in Chrome.](docs/media/demo.svg)

*Drawn from tasks the agent has done, with made-up names. Say a task to the voice panel, or type it in any AI app that supports MCP.*

## Things you can ask

Say these to **Mac Agent**, the app in this project (`src/hud/`), or type them in any AI app that supports MCP. Spoken tasks go to Gemini through [`src/agent/agent_v2.py`](src/agent/agent_v2.py): Antigravity reads the screen and picks the steps, and this project checks each one before running it. Before anything that sends, books, pays or deletes, it asks you out loud and waits for a spoken yes; say "stop" or press Escape at any time. You can also talk to it while it works ("no, the second one"), and a follow-up remembers the last task. The panel talks back with [Phonon](https://github.com/gradium-ai/xn-ptts), a small open voice model that runs on your Mac.

| Say this | What it does |
|---|---|
| "Open Spotify and play this song" | Opens Spotify, searches for the song and presses play |
| "Record a video of me" | Opens Photo Booth and presses record |
| "Text Asha on WhatsApp: I'll reach by 6" | Opens the right chat, types the message and sends it |
| "Book a hotel for Saturday" | Searches in Chrome, picks a hotel and opens the booking |

Photo Booth has a saved shortcut. For the rest, the AI model reads the screen and works out the clicks with the same 16 tools, so results can vary with the model you connect and the app you use.

## Runs on a Gemini subscription

I built and ran this on my Google AI Pro subscription, through Google Antigravity. There was no separate API key and no extra cost per task. The voice panel listens and speaks with open models that run on your Mac.

Version 2 lets Antigravity run the whole task with this project's tools, which is the use Google's terms allow. [What changed, how to test it, and how to go back](docs/V2.md).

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

## The LangGraph agent

[`langgraph_agent/`](langgraph_agent/README.md) has two graphs. `mac-graph-v2` hands a whole task to Antigravity and retries only when that is safe. The first version, shown below, runs browser tasks as seven checked steps.

[![Animation: the agent clicks a button that does nothing, notices, tries another, asks a person before booking, then checks the page.](docs/langgraph/how-it-works.svg)](https://404-geniusnotfound.github.io/computer-use-agent-macos/langgraph/)

- **Asks first:** it pauses before risky clicks such as Pay, Send or Book.
- **Remembers:** a knowledge graph (RDF and OWL) stores which button leads where.
- **Survives trouble:** Temporal workflows retry failures and can wait a day for your approval.

**[Go through a run step by step](https://404-geniusnotfound.github.io/computer-use-agent-macos/langgraph/)**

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
| `src/agent/` | The voice agent: `agent_v2.py` (current) and `voice_agent.py` (version 1, also holds the shared rules) |
| [`dictation/`](dictation/README.md) | Open Dictation, a separate menu bar app: hold a key, speak, and the text goes into any app |
| `langgraph_agent/` | The LangGraph agent, with its own tests and test cases |
| `tests/` | Test suite, mostly for the pieces that do not need a screen |

## Try it

You need a Mac with Python 3.10 or later (`./bin/start` brings its own). Grant your terminal or editor **Accessibility** and **Screen Recording** permission in System Settings, because the agent cannot see or control anything without them. From macOS 27.3, the first one is called **System & App Protection Override**, and [the version 2 guide](docs/V2.md#permission-to-use-your-apps) says what to choose there.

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

### Mac Agent, the app

Needs the Swift compiler (`xcode-select --install`) and the Antigravity CLI (`agy`), signed in with your Google account: that is how Gemini runs without an API key.

```bash
./bin/start --app
```

This builds **Mac Agent**, puts it in the Applications folder and opens it. After that, open it like any other app. Type a task, or press Control + Option + Space and say it, for example "what is 12 times 7 in Calculator?". Websites open in a new tab of your own Chrome, so your sign-ins are there. [The guide](docs/V2.md#mac-agent-the-app) covers connecting Chrome once, notes about you, working in the background, and the settings.

The panel listens with [Parakeet Ultra](https://huggingface.co/moondream/parakeet-ultra) (about 760 MB, downloaded once). Until it is ready, and if it fails, Apple's recognizer is used. If you used the panel before, choose **Open** under Speech Engine in its settings.

macOS asks for the microphone and speech recognition the first time, and Mac Agent needs Accessibility access to press buttons in apps. The Phonon 31M voice (about 200 MB) downloads once and then runs on the CPU. Pick Juniper, Russell or an Apple voice in the panel's settings. If Phonon is not available, the panel uses an Apple voice.

## Safety and security

This software can click and type on your computer, so treat it like one.

- Run it only on a machine you control, and watch the first runs.
- The local control socket is owner-only (mode 600).
- The Chrome bridge listens on `127.0.0.1` only and rejects requests from web pages: it accepts only local tools and your own browser extension, and sends no permissive CORS header.
- Task runners that execute commands are meant for tasks you wrote. Do not point them at untrusted input.

Found a problem? Open an issue.

## Credits

Speech to text: Parakeet by NVIDIA, trained further by Moondream (CC BY 4.0), [converted to ONNX](https://huggingface.co/maaaaat/parakeet-ultra-onnx) by maaaaat and run by [onnx-asr](https://github.com/istupakov/onnx-asr) (MIT). Voice: Phonon by Gradium (Apache 2.0).

## Licence

MIT. See [LICENSE](LICENSE).
