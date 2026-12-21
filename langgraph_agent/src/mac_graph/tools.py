"""Connects to the computer-use MCP server and exposes only what the graph needs.

The server has 16 tools. This agent is given two of them, both limited to a
separate headless Chrome with its own empty profile, so it can never touch the
user's own browser, mouse or files.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Protocol

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

from .state import Observation

ALLOWED = ("antigravity_launch_browser", "antigravity_browser_actuate")
DEFAULT_SERVER = Path(__file__).resolve().parents[3] / "src/mcp/server.py"  # the server in this repo

# Reads the page the way a person would: visible controls, their labels and values.
OBSERVE_JS = r"""
JSON.stringify((() => {
  const seen = [];
  for (const el of document.querySelectorAll('a[href],button,input,select,textarea,[role=button]')) {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (r.width < 2 || r.height < 2 || s.visibility === 'hidden' || s.display === 'none' || el.disabled) continue;
    if (r.top >= innerHeight || r.bottom <= 0) continue;
    const lab = el.labels && el.labels[0] ? el.labels[0].innerText : '';
    seen.push({index: seen.length + 1, tag: el.tagName.toLowerCase(),
      label: (lab || el.getAttribute('aria-label') || el.innerText || el.placeholder || el.name || '').trim().slice(0, 80),
      value: el.type === 'password' ? '' : String(el.value || '').slice(0, 200),
      x: r.left + r.width / 2, y: r.top + r.height / 2});
  }
  return {url: location.href, title: document.title, text: document.body.innerText.slice(0, 3000), elements: seen.slice(0, 40)};
})())
"""


class ToolFailure(RuntimeError):
    """An MCP tool said no, or answered with something that can't be used."""


class Browser(Protocol):
    async def open(self, url: str) -> None: ...
    async def observe(self) -> Observation: ...
    async def click(self, x: float, y: float) -> None: ...
    async def type(self, text: str) -> None: ...


def _text(result: Any) -> str:
    if isinstance(result, str):
        return result
    if isinstance(result, list):
        return "\n".join(b if isinstance(b, str) else b.get("text", "") for b in result)
    return str(result)


class McpBrowser:
    def __init__(self, tools: dict[str, Any], port: int, profile: str):
        self._tools, self._port, self._profile = tools, port, profile

    async def _call(self, name: str, **args: Any) -> str:
        try:
            text = _text(await self._tools[name].ainvoke(args))
        except Exception as exc:
            raise ToolFailure(str(exc)) from exc
        if text.lstrip().startswith(("❌", "🛑")):
            raise ToolFailure(text)
        return text

    async def _act(self, action: str, **args: Any) -> str:
        # mock=False: never let the server pretend an action worked when Chrome is missing.
        return await self._call("antigravity_browser_actuate", action=action, port=self._port, mock=False, **args)

    async def open(self, url: str) -> None:
        await self._call("antigravity_launch_browser", action="launch", url=url, port=self._port,
                         user_data_dir=self._profile, headless=True)
        for _ in range(40):
            try:
                seen = await self.observe()
                # Sites redirect, so the address may differ. Chrome's own error page is not http.
                if seen.url.startswith("http") and (seen.text or seen.elements):
                    return
            except ToolFailure:
                pass
            await asyncio.sleep(0.25)
        raise ToolFailure(f"The page did not open: {url}")

    async def observe(self) -> Observation:
        raw = await self._act("eval_js", code=OBSERVE_JS)
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0:
            raise ToolFailure(f"Could not read the page: {raw[:200]}")
        body = raw[start : end + 1]
        try:
            return Observation.model_validate(json.loads(body))
        except ValueError as exc:
            raise ToolFailure(f"Could not read the page: {exc}") from exc

    async def click(self, x: float, y: float) -> None:
        # Always pass coordinates. Given a selector it can't find, the server clicks (100, 100) and reports success.
        await self._act("click", x=x, y=y)

    async def type(self, text: str) -> None:
        await self._act("type", text=text)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _stop_chrome(profile: str) -> None:
    """Stop only the Chrome processes started with this run's own profile folder."""
    found = subprocess.run(["pgrep", "-f", "--", f"--user-data-dir={profile}"], capture_output=True, text=True).stdout.split()
    for pid in found:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            pass


@asynccontextmanager
async def mcp_browser(server: Path | None = None, port: int | None = None) -> AsyncIterator[McpBrowser]:
    path = Path(server or os.environ.get("MAC_AGENT_SERVER", DEFAULT_SERVER)).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"MCP server not found at {path}. Set MAC_AGENT_SERVER to its server.py.")
    client = MultiServerMCPClient({"mac": {
        "transport": "stdio", "command": os.environ.get("MAC_AGENT_PYTHON", sys.executable),
        "args": [str(path)], "cwd": str(path.parents[2])}})
    with tempfile.TemporaryDirectory(prefix="mac-graph-", ignore_cleanup_errors=True) as profile:
        async with client.session("mac") as session:
            tools = {t.name: t for t in await load_mcp_tools(session) if t.name in ALLOWED}
            missing = set(ALLOWED) - set(tools)
            if missing:
                raise ToolFailure(f"The MCP server is missing: {', '.join(sorted(missing))}")
            try:
                # A fresh port every time, so a Chrome that is already open is never picked up.
                yield McpBrowser(tools, port or _free_port(), profile)
            finally:
                _stop_chrome(profile)
