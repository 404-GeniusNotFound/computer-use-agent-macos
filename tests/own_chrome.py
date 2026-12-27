#!/usr/bin/env python3
"""A Chrome with a private tab open, as a person has it. The agent must get a tab of its own there and never touch the private one.

    python3 tests/own_chrome.py
"""
import faulthandler
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

os.environ["MAC_AGENT_OWN_CHROME"] = "1"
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


PAGES = {
    "/": b"<title>Links</title><a href=/paint target=_blank rel=noopener>Paint</a>",
    "/apply": b"""<title>Apply</title><label>Resume (PDF)<input type=file style='display:none'></label><div><button onclick="this.nextElementSibling.click()">Your photo</button><input type=file hidden></div><p></p><script>
      document.querySelector('input').onchange = async e => { const f = e.target.files[0], b = new Uint8Array(await f.arrayBuffer());
        document.querySelector('p').textContent = [f.name, f.size, f.type, b[255]].join(' '); };</script>""",
    "/paint": b"""<title>Paint</title><body style='margin:0'><button style='position:absolute;left:300px;top:100px'>Undo</button>
      <div title='Eraser' class='tool selected' style='position:absolute;left:620px;top:10px;width:24px;height:24px'></div>
      <div data-color='#d22' style='position:absolute;left:620px;top:50px;width:16px;height:16px;background:#d22'></div><div class='pen'></div><i style='position:absolute;width:12px;height:12px;background:#000;pointer-events:none;display:none'></i><canvas width=600 height=400></canvas><script>
      const c = document.querySelector('canvas'), g = c.getContext('2d'); let on = false;
      g.fillStyle = '#fff'; g.fillRect(0, 0, 600, 400); g.lineWidth = 6; g.strokeStyle = '#d22';
      c.onmousedown = e => { on = true; g.beginPath(); g.moveTo(e.offsetX, e.offsetY); };
      c.onmousemove = e => { if (on && e.buttons) { g.lineTo(e.offsetX, e.offsetY); g.stroke(); } };
      const i = document.querySelector('i');
      onmousemove = e => { i.style.display = e.target === c && g.lineWidth > 6 ? '' : 'none'; i.style.left = e.clientX - 6 + 'px'; i.style.top = e.clientY - 6 + 'px'; };
      onmouseup = () => on = false;
      document.querySelector('.pen').onclick = () => { g.strokeStyle = '#d22'; g.lineWidth = 6; };
      document.querySelector('.tool').onclick = () => { g.strokeStyle = '#fff'; g.lineWidth = 10; };</script>"""}


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGES.get(self.path, b""))

    def log_message(self, *_):
        pass


def site():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def behind_another_tab(tools, address):
    """A link opens a tab of its own, which it follows, and it draws there although nobody can see that tab."""
    tools.own_tab.quiet = True
    tools.open_url(address + "/")
    time.sleep(0.5)
    link = next(mark for mark in tools.look()["marks"] if mark["label"] == "Paint")
    tools.press(link)
    time.sleep(1)
    seen = tools.look()
    assert seen["url"] == address + "/paint" and "Private" not in json.dumps(seen), seen
    small = [(mark["label"], mark["value"]) for mark in seen["marks"]]
    assert ("Eraser", "selected") in small and ("colour #d22", "") in small, small
    tools.own_tab.draw([{"points": [[20, 20], [80, 80]]}, {"points": [[50, 55], [35, 75], [50, 95], [65, 75], [50, 55]], "curved": True}])
    rows = tools.own_tab.drawing()
    assert sum(row.count("r") for row in rows) > 30 and rows[0].startswith("...."), rows
    tools.own_tab.run("document.querySelector('.tool').click()", tools.own_tab.page)
    assert tools.own_tab.erase([[60, 60, 90, 90]])[0] == 0
    now = tools.own_tab.drawing()
    assert not re.search("[^.w]", "".join(row[39:57] for row in now[16:23])) and now[5:13] == rows[5:13], now
    drawn = tools.own_tab.drawn()  # two lines that cross: one goes, and the other is drawn again where it was cut
    drawn.update({1: {"points": [[5, 90], [35, 60]]}, 2: {"points": [[5, 60], [35, 90]]}})
    document = tools.own_tab.page
    tools.own_tab.run("document.querySelector('.pen').click()", document)
    tools.own_tab.draw(list(drawn.values()))
    tools.own_tab.run("document.querySelector('.tool').click()", document)
    assert tools.own_tab.rub_out([1]) == ([], [2]) and list(drawn) == [2], drawn
    tools.own_tab.run("document.querySelector('.pen').click()", document)
    tools.own_tab.draw([drawn[2]])
    assert web.rubbed_out(tools.own_tab.picture(), tools.own_tab.picture(), drawn, []) == ([], [])
    try:
        tools.own_tab.draw([{"points": [[53, 28], [90, 90]]}])
        raise AssertionError("it began to draw on a button")
    except web.ChromeError as error:
        assert "Undo" in str(error), error


def a_file(tools, address):
    """A file goes into a field that is hidden behind the site's own button, also a big one."""
    tools.open_url(address + "/apply")
    time.sleep(0.5)
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "Resume for Example.pdf")
        file.write_bytes(bytes(range(256)) * 4000)
        tools.press(next(mark for mark in tools.look()["marks"] if "photo" in mark["label"]))
        time.sleep(0.3)
        assert tools.own_tab.file_wanted() and not tools.own_tab.file_wanted()
        tools.own_tab.let_choose_files()
        fields = tools.own_tab.file_fields()
        assert [one["name"] for _, _, one in fields] == ["Resume (PDF)", "Your photo"], fields
        tools.own_tab.give_file(fields[0], file)
    time.sleep(0.5)
    assert "Resume for Example.pdf 1024000 application/pdf 255" in tools.look()["text"], tools.look()["text"]
    tools.own_tab.page.typed = False


def main():
    faulthandler.dump_traceback_later(100, exit=True)  # says where it hangs
    stop_while_it_waits()
    folder = tempfile.mkdtemp()
    chrome = subprocess.Popen([CHROME, "--headless=new", "--no-first-run", "--remote-debugging-port=0", f"--user-data-dir={folder}", page("Private")]
                              + (["--no-sandbox"] if os.name == "posix" and os.geteuid() == 0 else []), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tools = agent_v2.Tools()
    try:
        web.OwnTab.FILE = Path(folder, "nowhere", "nothing")  # with a folder there, it would open the Chrome that belongs to this Mac
        try:
            tools.open_url("https://slides.new")
            raise AssertionError("it opened something without being allowed to")
        except agent_v2.NotAllowed as error:
            assert "Connect Chrome for Good" in str(error), error
        web.OwnTab.FILE = Path(folder, "DevToolsActivePort")
        for _ in range(100):
            if web.OwnTab.FILE.exists() and tools.own_tab.running():
                break
            time.sleep(0.1)
        found = tools.own_tab.listener()  # the one to show when it asks, and not the agent's own Chrome
        assert found and "remote-debugging-port=0" in subprocess.run(["ps", "-o", "command=", "-p", str(found)], capture_output=True, text=True).stdout, found
        asked = []
        tools.waiting = asked.append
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
        for round_ in range(3):  # a page that never answers is left alone, and a new tab can be read at once
            old = tools.own_tab.current
            tools.own_tab.stuck.add(old)
            tools.open_url(page(f"Fresh {round_}"))
            tools.own_tab.send("Page.getFrameTree", tools.own_tab.current)
            time.sleep(0.5)
            assert tools.own_tab.current != old and f"Fresh {round_}" in tools.look()["text"]
        address = "http://127.0.0.1:%d" % site().server_port
        a_file(tools, address)
        behind_another_tab(tools, address)
        account = {"role": "a", "label": "Google Account: Asha Rao (asha.rao@example.com)", "value": ""}
        tools.own_tab.look = lambda: {"url": "https://mail.example/", "marks": [account], "text": "Hello Asha Rao, sent to asha.rao@example.com", "title": "Inbox"}
        seen = json.dumps(tools.look_at_page())
        assert "Asha" not in seen and "asha.rao" not in seen and "[you]" in seen, seen
        print("OK: it has a tab of its own, and left the private one alone")
    finally:
        tools.close()
        chrome.terminate()


if __name__ == "__main__":
    main()
