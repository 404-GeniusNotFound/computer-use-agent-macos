#!/usr/bin/env python3
"""A Chrome with a private tab open, as a person has it. The agent must get a tab of its own there and never touch the private one.

    python3 tests/own_chrome.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

os.environ["MAC_AGENT_LEARNED"] = os.path.join(tempfile.mkdtemp(), "learned.json")  # not what it has really learned here
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
import agent_v2  # noqa: E402
import web  # noqa: E402

CHROME = shutil.which("google-chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def page(title):
    return f"data:text/html,<title>{title}</title><h1>{title}</h1><button>Go</button>"


def stop_while_it_waits():
    """Chrome says nothing until the person clicks Allow. A stop must not wait for that."""
    with socket.create_server(("127.0.0.1", 0)) as silent:
        tab, answers = web.OwnTab(), []
        tab.running = lambda: f"ws://127.0.0.1:{silent.getsockname()[1]}/"
        asking = threading.Thread(target=lambda: answers.append(tab.ask()), daemon=True)
        asking.start()
        link, _ = silent.accept()  # kept, because Python closes a connection that nobody holds, and then the wait is over
        link.recv(4096)
        assert asking.is_alive() and not answers, "it did not wait for the click"
        tab.stop_asking()
        asking.join(3)
        link.close()
        assert answers == [False] and tab.asking is None, answers


def main():
    stop_while_it_waits()
    folder = tempfile.mkdtemp()
    chrome = subprocess.Popen([CHROME, "--headless=new", "--no-first-run", "--remote-debugging-port=0", f"--user-data-dir={folder}", page("Private")]
                              + (["--no-sandbox"] if os.name == "posix" and os.geteuid() == 0 else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tools = agent_v2.Tools()
    try:
        web.OwnTab.FILE = Path(folder, "nothing")
        try:
            tools.open_url("https://slides.new")
            raise AssertionError("it opened something without being allowed to")
        except agent_v2.NotAllowed as error:
            assert "chrome://inspect" in str(error), error
        web.OwnTab.FILE = Path(folder, "DevToolsActivePort")
        for _ in range(100):
            if web.OwnTab.FILE.exists() and tools.own_tab.running():
                break
            time.sleep(0.1)
        found = tools.own_tab.listener()  # the one to show when it asks, and not the agent's own Chrome
        assert found and "remote-debugging-port=0" in subprocess.run(["ps", "-o", "command=", "-p", str(found)], capture_output=True, text=True).stdout, found
        asked = []
        tools.waiting = asked.append
        agent_v2.OWN_CHROME = agent_v2.re.compile("data:|about:")
        for title in ("First", "Second"):  # the second one in the same tab
            tools.open_url(page(title))
            time.sleep(0.5)
            seen = tools.look()
            assert title in seen["text"] and "Private" not in json.dumps(seen), seen
        assert asked == ["Click Allow in Chrome"], asked
        assert tools.own_tab.process() == chrome.pid, "the wrong Chrome would come forward"
        assert [p.target for p in tools.own_tab.pages.values()] == [tools.own_tab.page.target], "it is connected to more than its own tab"
        port = web.OwnTab.FILE.read_text().split()[0]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list") as reply:
            tabs = [tab["title"] for tab in json.load(reply) if tab["type"] == "page"]
        assert sorted(tabs) == ["Private", "Second"], tabs
        agent_v2.OWN_CHROME = agent_v2.re.compile("https://docs")
        tools.own_tab.look = lambda: {"url": "https://mail.example/", "marks": [], "text": "secret", "title": ""}
        try:
            tools.look_at_page()
            raise AssertionError("it read another site there")
        except agent_v2.ToolError as error:
            assert "secret" not in str(error)
        print("OK: it has a tab of its own, and left the private one alone")
    finally:
        tools.close()
        chrome.terminate()


main()
