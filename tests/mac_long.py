#!/usr/bin/env python3
"""One long task across a website, Calculator and TextEdit, with a half-filled web form that must survive the trip.
It uses the agent's own checks and the real tools. The steps are scripted, so Gemini is not needed.

    MAC_AGENT_CHROME_PROFILE=$(mktemp -d) MAC_AGENT_CHROME_PORT=9444 python3 tests/mac_long.py
"""
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault("MAC_AGENT_OWN_CHROME", "0")  # a Chrome for tests, and not the one that someone is signed in to
os.environ["MAC_AGENT_LEARNED"] = os.path.join(tempfile.mkdtemp(), "learned.json")  # not what it has really learned here
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
import agent_v2  # noqa: E402

FORM = b"""<!doctype html><meta charset=utf-8><title>Order</title><h1>Tickets cost 7 each</h1>
<form onsubmit="event.preventDefault();r.textContent='Thank you '+n.value+', total '+t.value">
<input id=n aria-label=Name><input id=t aria-label=Total><button>Place order</button></form><p id=r></p>"""
KEYS = [{"1", "one"}, {"2", "two"}, {"\u00d7", "multiply", "x", "*"}, {"7", "seven"}, {"=", "equals"}]


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(FORM)

    def log_message(self, *_):
        pass


def front():
    """The name of the app in front."""
    app = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True).stdout.strip()
    said = subprocess.run(["lsappinfo", "info", "-only", "name", app], capture_output=True, text=True).stdout
    return said.split('"')[-2] if said.count('"') > 1 else said.strip()


class NoBrain:
    def start(self):
        pass

    close = start


def main():
    site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    subprocess.run(["open", "-a", "Finder"], check=False)  # as if someone were working in it
    time.sleep(2)
    questions, in_front, before, over = [], [], front(), threading.Event()

    def watch():
        while not over.wait(0.15):  # an app that comes to the front only for a moment counts too
            now = front()
            if not in_front or in_front[-1] != now:
                in_front.append(now)
                print(f"      {time.time() - began:.1f} s: {now} is in front", flush=True)


    def ask(question):
        questions.append(question)
        agent.answer("yes")

    agent = agent_v2.AgentV2(say=print, ask=ask, brain=NoBrain(), log=lambda line: None)
    agent.work_in_front(False)
    task = agent_v2.Task(agent)
    began = time.time()
    threading.Thread(target=watch, daemon=True).start()

    def step(name, expected, **given):
        started = time.time()
        text, failed = task.call(name, given)
        good = expected in text and not failed
        print(f"{'ok ' if good else 'BAD'} {time.time() - started:5.2f} s  {name} {given}", flush=True)
        if not good:
            sys.exit(text[:3000])

    def number(*names, role=""):
        found = next((m["mark"] for m in task.seen["marks"] if agent_v2.v1.plain(m["label"]) in names and role in m["role"].lower()), None)
        return found or sys.exit(f"There is no {names} on this screen:\n{task.screen_now[:3000]}")

    try:
        step("open_url", "Tickets cost 7", url=f"http://127.0.0.1:{site.server_port}/")
        step("type", "Asha", screen=task.number, mark=number("name"), text="Asha")
        step("open_url", "Tickets cost 7", url=f"http://127.0.0.1:{site.server_port}/?again")  # away from a page that was typed in
        step("type", "Asha", screen=task.number, mark=number("name"), text="Asha")
        step("open_app", "Calculator", app="Calculator")
        step("press", "84", screen=task.number, marks=[number(*names) for names in KEYS])
        step("menu", "View > Scientific", app="Calculator")
        step("menu", "the screen changed", app="Calculator", path=["View", "Scientific"])
        step("menu", "the screen changed", app="Calculator", path=["View", "Basic"])
        step("open_app", "TextEdit", app="TextEdit")
        step("new_document", "Untitled", app="TextEdit")
        page = next((m["mark"] for m in task.seen["marks"] if "textarea" in m["role"].lower().replace(" ", "")), None) or sys.exit(task.screen_now[:3000])
        step("type", "12 tickets: 84", screen=task.number, mark=page, text="12 tickets: 84")
        step("open_app", "Asha", app="Google Chrome")
        step("type", "84", screen=task.number, mark=number("total"), text="84")
        step("press", "Thank you Asha, total 84", screen=task.number, marks=[number("place order")])
        step("finish", "ended", say="Ordered.", evidence="Thank you Asha")
        print(f"The whole task took {time.time() - began:.1f} s without Gemini. Asked: {questions}")
        over.set()
        print(f"In front, one after the other: {in_front}. Before: {before}")
        if {"Calculator", "TextEdit", "Google Chrome"} & set(in_front) - {before}:
            sys.exit("An app came to the front, which would disturb someone using the Mac.")
        asked = len(questions) == 3 and "Place order" in questions[2]  # the first two are about opening a page on this Mac itself
        sys.exit(0 if asked else "It should have asked before placing the order.")
    finally:
        over.set()
        agent.close()
        subprocess.run(["pkill", "-f", "--", f"--user-data-dir={agent_v2.v1.CHROME_PROFILE}"], check=False)


if __name__ == "__main__":
    main()
