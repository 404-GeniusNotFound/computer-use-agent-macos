#!/usr/bin/env python3
"""Version 2 working real web pages through its own checks, the real tools and a real Chrome. The steps are scripted, so Gemini is not needed.
It prints how long each step took.

    MAC_AGENT_HEADLESS=1 MAC_AGENT_CHROME_PROFILE=$(mktemp -d) MAC_AGENT_CHROME_PORT=9444 python3 tests/mac_web.py
"""
import os
import re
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
import saved  # noqa: E402

saved.FILE = Path(tempfile.mkdtemp()) / "saved.json"
START = "<!doctype html><meta charset=utf-8><title>Test</title>"
PAGES = {
    "/slow": START + """<button onclick="s.textContent='Loading';s.setAttribute('aria-busy','true');
        setTimeout(()=>{s.textContent='Price: 40';s.removeAttribute('aria-busy')},900)">Show price</button><p id=s></p>""",
    "/long": START + "<a href=/slow>Next page</a>" + "".join(f"<p>Paragraph number {n} of a very long page.</p>" for n in range(400)),
    "/slower": START + "<p>Here at last</p>",
    "/shelf": START + """<a href=/slower title="The Road to Little Dribbling: More Notes">The Road to Little ...</a><p style="height:3000px">£23.21</p>""",
    "/chat": START + "<h1>Chat</h1><div style='height:300px;overflow-y:auto'>" + "".join(f"<button style='display:block'>Message {n}</button>" for n in range(60)) + "</div>",
    # A code editor: what is seen is drawn, and the keys go to a field too small to see
    "/drawn": START + """<div style="position:relative;width:400px;height:120px;cursor:text" onclick="k.focus()"><textarea id=k aria-label="Diagram code"
        style="position:absolute;width:1px;height:1px;border:0;padding:0;resize:none;overflow:hidden"></textarea><pre id=v>graph TD</pre></div><p id=r></p><script>
        const show=t=>{v.textContent=t;r.textContent='Lines '+t.split('\\n').map(l=>'<'+l.replace(/ /g,'_')+'>').join('')};let all=false;
        k.onkeydown=e=>{if(e.key==='a'&&(e.ctrlKey||e.metaKey))all=true};k.onpaste=e=>{e.preventDefault();const t=e.clipboardData.getData('text/plain');show(all?t:v.textContent+t);all=false}</script>""",
    "/short": START + """<input aria-label=Code maxlength=3><button onclick="void 0">Dead</button>""",
    # What makes real websites hard: new tabs, questions from the page, frames, web components, lists of choices and dates
    "/hard": START + """<h1>Order</h1><a href=/long target=_blank>Terms</a>
        <button onclick="r.textContent=confirm('Delete all orders?')?'Deleted':'Kept'">Clean up</button>
        <button onclick="alert('Saved for later');r.textContent='Noted'">Save</button>
        <select aria-label=Size onchange="r.textContent='Size '+value"><option value=s>Small<option value=l>Large</select>
        <input type=date aria-label=Day onchange="r.textContent='Day '+value">
        <iframe src=/inner width=400 height=80></iframe><iframe src=OTHER/inner2 width=400 height=80></iframe>
        <x-card></x-card><p id=r></p><script>customElements.define('x-card',class extends HTMLElement{connectedCallback(){
        this.attachShadow({mode:'open'}).innerHTML='<button>Add gift card</button>';
        this.shadowRoot.querySelector('button').onclick=()=>r.textContent='Gift card added'}})</script>""",
    # An editor that draws its own page: it only hears keys and text, as Google Slides does
    "/editor": START + """<div id=e contenteditable style="opacity:.01;height:1px"></div><p id=r>Empty</p><div role=dialog id=d hidden>Share<button onclick="d.hidden=true">Close</button></div>
        <script>const log=[],add=t=>{log.push(t);r.textContent=log.join(' ')};e.focus();
        e.addEventListener('beforeinput',ev=>{ev.preventDefault();if(ev.inputType=='insertText')add('['+ev.data+']')});
        addEventListener('keydown',ev=>{ev.preventDefault();add((ev.ctrlKey?'Ctrl+':'')+(ev.shiftKey?'Shift+':'')+ev.key);if(ev.key=='End')d.hidden=false})</script>""",
    "/specs": "<!doctype html><style>body{overflow-y:auto}</style><title>Specs</title>" + "".join(f"<p>Line {n} of many.</p>" for n in range(200))
              + "<table><tr><th>Weight</th><td><b>204</b> g</td></tr></table><details><summary>More</summary><p>Water resistance IP68</p></details><button>Buy</button>",
    "/cells": START + """<input id=a aria-label=First><input aria-label="Card number"><button onclick="r.textContent='Pressed'">Go</button><p id=r>Nothing yet</p>
        <script>a.focus();document.onkeydown=e=>{if(document.activeElement===document.body)r.textContent='Shortcut '+e.key};oninput=()=>r.textContent='Now '+a.value</script>""",
    "/inner": "<input aria-label=Coupon oninput=\"parent.r.textContent='Coupon '+value\">",
    "/inner2": "<button onclick=\"textContent='Agreed to cookies'\">Agree</button>",
}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/slow", "/slower"):
            time.sleep(1.2 if self.path == "/slow" else 6)  # the old page stays up meanwhile, and must not be taken for the new one
        self.path = self.path.partition("?")[0]
        self.send_response(200 if self.path in PAGES else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(PAGES.get(self.path, "").replace("OTHER", f"http://localhost:{self.server.server_port}").encode())

    def log_message(self, *_):
        pass


class NoBrain:
    def start(self):
        pass

    close = start
    trouble = ""

    def send(self, text):
        raise RuntimeError(f"Gemini was needed: {text[:600]}")


def main():
    site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{site.server_port}"
    agent = agent_v2.AgentV2(say=print, ask=lambda question: agent.answer("yes"), brain=NoBrain(), log=lambda line: None)
    problems = []

    def step(name, expected, wrong=False, **given):
        began = time.time()
        text, failed = task.call(name, given)
        good = expected in text and failed == wrong
        print(f"{'ok ' if good else 'BAD'} {time.time() - began:5.2f} s  {name} {given}")
        if not good:
            problems.append(name)
            print(text[:1500])

    def number(label):
        return next(m["mark"] for m in task.seen["marks"] if m["label"] == label)

    try:
        began = time.time()
        agent.warm()
        print(f"    {time.time() - began:5.2f} s  getting ready")
        agent_v2.MAX_CALLS = 80  # this is one long tour, not one task
        task = agent_v2.Task(agent)
        step("open_url", "Paragraph number 0", url=f"{base}/long")
        step("scroll", "Paragraph number 399", direction="bottom")
        step("scroll", "Paragraph number 0 ", direction="top")
        step("press", "Show price", screen=task.number, marks=[number("Next page")])
        step("press", "Price: 40", screen=task.number, marks=[number("Show price")])
        step("back", "Paragraph number")
        step("open_url", "Message 0", url=f"{base}/chat")
        step("scroll", "Message 59", direction="bottom")
        step("open_url", "TEXT:\nThe Road to Little Dribbling: More Notes", url=f"{base}/shelf")
        step("press", "Here at last", screen=task.number, marks=[number("The Road to Little Dribbling: More Notes")])
        step("open_url", "Dead", url=f"{base}/short")
        step("type", "does not show that text", screen=task.number, mark=number("Code"), text="12345")
        step("press", "Nothing changed", wrong=True, screen=task.number, marks=[number("Dead")])
        step("press", "This is the newest", wrong=True, screen=1, marks=[1])
        step("open_url", "Order", url=f"{base}/hard")
        step("press", "Coupon", screen=task.number, marks=[number("Add gift card")])
        step("type", "Size l", screen=task.number, mark=number("Size"), text="Large")
        step("type", "no such choice", wrong=True, screen=task.number, mark=number("Size"), text="Huge")
        step("type", "Day 2027-01-31", screen=task.number, mark=number("Day"), text="2027-01-31")
        step("type", "Coupon SAVE5", screen=task.number, mark=number("Coupon"), text="SAVE5")
        step("press", "Agreed to cookies", screen=task.number, marks=[number("Agree")])
        step("press", "Saved for later", screen=task.number, marks=[number("Save")])
        step("press", "Noted", screen=task.number, marks=[number("OK")])
        step("press", "Paragraph number 0", screen=task.number, marks=[number("Terms")])
        step("press", "Order", screen=task.number, marks=[next(m["mark"] for m in task.seen["marks"] if m.get("tab"))])
        step("press", "Delete all orders?", screen=task.number, marks=[number("Clean up")])
        step("press", "Kept", screen=task.number, marks=[number("Cancel")])
        step("open_url", "Line 0 ", url=f"{base}/specs")
        step("scroll", "Weight", direction="bottom")  # the overflow of the body belongs to the whole page
        step("open_url", "Weight: Weight 204 g\nwater resistance: MoreWater resistance IP68 (in a part that is folded up now)\nprice: not on this page", url=f"{base}/specs?2", find=["Weight", "water resistance", "price"])
        step("find", "price: not on this page", words=["price", "water resistance"])
        step("find", "(in a part that is folded up now)", words=["water resistance"])
        step("open_url", "Diagram code", url=f"{base}/drawn")
        step("type", "Lines <A><__B>", screen=task.number, mark=number("Diagram code"), text="A\n  B")
        step("open_url", "Empty", url=f"{base}/editor")
        step("editor", "Return could send", wrong=True, items=[{"key": "Enter"}])
        step("editor", "7 ArrowRight", items=[{"text": "7"}, {"key": "ArrowRight"}])
        step("open_url", "Nothing yet", url=f"{base}/cells")
        step("editor", "Now 12", wrong=True, items=[{"text": "12"}, {"key": "Tab"}, {"text": "34"}])  # the second is for a card
        step("open_url", "Nothing yet", url=f"{base}/cells?2")
        step("editor", "Nothing yet", wrong=True, items=[{"key": "Tab"}, {"key": "Tab"}, {"text": " "}])  # a space would press the button
        step("open_url", "Empty", url=f"{base}/editor")
        real, agent_v2.EDITOR = agent_v2.EDITOR, re.compile(re.escape(f"{base}/editor"))
        step("editor", "Tab Enter [Our plan] Escape Ctrl+m Shift+Tab", items=[{"key": "Tab"}, {"key": "Enter"}, {"text": "Our plan"}, {"key": "Escape"}, {"key": "Ctrl+M"}, {"key": "Shift+Tab"}])
        step("editor", "A window is open on the page", wrong=True, items=[{"key": "End"}, {"key": "Enter"}])
        agent_v2.EDITOR = real
        step("open_url", "Order", url=f"{base}/hard")
        step("press", "Delete all orders?", screen=task.number, marks=[number("Clean up")])
        step("press", "Kept", screen=task.number, marks=[number("Cancel")])
        step("finish", "ended", say="Done.", evidence="Kept")

        chrome = agent.tools.chrome  # someone closes every tab, and the next page still opens
        for tab in list(chrome.tabs()):
            chrome.send("Target.closeTarget", targetId=tab.target)
        chrome.current = None
        task = agent_v2.Task(agent)  # now something short, to save and repeat
        step("open_url", "Order", url=f"{base}/hard")
        step("type", "Coupon SAVE5", screen=task.number, mark=number("Coupon"), text="SAVE5")
        step("press", "Saved for later", screen=task.number, marks=[number("Save")])
        step("press", "Noted", screen=task.number, marks=[number("OK")])
        step("finish", "ended", say="Coupon SAVE5 is in.", evidence="Coupon")
        agent.last = "put in the coupon SAVE5", task
        print(agent.run("save this as coupon")[1])
        for request, wanted in (("coupon", "SAVE5"), ("put in the coupon XMAS", "XMAS")):
            began = time.time()
            worked, said = agent.run(request)  # there is no Gemini here, so this fails if it needs one
            print(f"{'ok ' if worked and wanted in said else 'BAD'} {time.time() - began:5.2f} s  repeated without Gemini: {request} -> {said}")
            if not worked or wanted not in said:
                problems.append(request)
    finally:
        agent.close()
        subprocess.run(["pkill", "-f", "--", f"--user-data-dir={agent_v2.v1.CHROME_PROFILE}"], check=False)
    sys.exit(f"Failed: {problems}" if problems else 0)


if __name__ == "__main__":
    main()
