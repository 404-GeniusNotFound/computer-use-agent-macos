"""Writing in Google Slides. The page is one drawing without fields, so this presses the same keys as a person would, and reads the slide afterwards.

Found out on a real presentation: select all, then Backspace, then the text. Without Backspace the new text lands before the old one.
Select all and Backspace without the cursor in a box would delete every box on the slide, so that is checked each time."""
import re
import sys
import time

from web import ChromeError

READ = r"""
(() => {
  const seen = el => { const r = el?.getBoundingClientRect(); return r && r.width > 3 && r.height > 3 && el.checkVisibility(); };
  const all = [...document.querySelectorAll('#pages g[id^="editor-"]')].filter(g => !/-paragraph-/.test(g.id));
  const outer = g => { for (let n = g.parentElement; n; n = n.parentElement) if (n.id?.startsWith('editor-') && !/-paragraph-/.test(n.id)) return n; return null; };
  const slide = all.find(g => !outer(g) && seen(g));
  const mode = seen(document.querySelector('.docs-ruler-indent-start')) ? 'writing' : seen(document.querySelector('#slideLayoutMenuButton')) ? 'nothing' :
    seen(document.querySelector('#alignButton')) ? 'box' : '';
  if (!slide) return {mode, slide: null, numbers: [], boxes: []};
  const own = slide.id.slice('editor-'.length), numbers = [];
  let number = null;
  for (const el of document.querySelectorAll('[id^="filmstrip-slide-"]')) {
    const found = /^filmstrip-slide-(\d+)-(.+)$/.exec(el.id);
    if (!found) continue;
    numbers.push(+found[1]);
    if (found[2] === own) number = +found[1];
  }
  const boxes = all.filter(g => outer(g) === slide && g.querySelector('.sketchy-text-content-text')).map(g => {
    const r = g.getBoundingClientRect(), lines = [...g.querySelectorAll('[id*="-paragraph-"]')];
    const words = root => [...root.querySelectorAll('.sketchy-text-content-text text')].map(t => t.textContent).join(' ');
    return {id: g.id, text: (lines.length ? lines.map(words).join('\n') : words(g)).replace(/[^\S\n]+/g, ' ').trim(), x: r.left + r.width / 2, y: r.top + r.height / 2, top: r.top, left: r.left};
  }).sort((a, b) => Math.abs(a.top - b.top) > 8 ? a.top - b.top : a.left - b.left);
  return {mode, slide: own, number, numbers, boxes};
})()
"""
NAME = r"""
(() => { const field = document.querySelector('input.docs-title-input'); if (!field) return false; field.focus(); field.select(); return true; })()
"""
FOCUS = r"""
(() => { const keys = document.querySelector('iframe.docs-texteventtarget-iframe'); if (keys && document.activeElement !== keys) { document.activeElement?.blur(); keys.focus(); } })()
"""  # the page hears its keys through this frame
EMPTY = re.compile(r"click to add \w+", re.I)  # what an empty box says about itself
MAX_SLIDES = 20


def same(one, other):
    """The page draws each word by itself, so spaces and line ends say nothing."""
    return "".join(one.split()) == "".join(other.split())


def text_of(box):
    return "" if EMPTY.fullmatch(box["text"].strip()) else box["text"]


class Slides:
    def __init__(self, chrome, before_each=lambda: None, point=lambda x, y: None):
        """before_each() may raise to stop. point(x, y) shows the person where it writes."""
        self.chrome, self.before_each, self.point = chrome, before_each, point

    # The page

    def read(self):
        return self.chrome.run(READ, self.chrome.page)

    def wait(self, right, seconds=3):
        """The page once it is as it should be, or as it is after some seconds."""
        until = time.time() + seconds
        while True:
            seen = self.read()
            if right(seen) or time.time() > until:
                return seen
            time.sleep(0.05)

    def key(self, name, code, number, modifiers=0, text=""):
        page = self.chrome.page.session
        given = {"key": name, "code": code, "windowsVirtualKeyCode": number, "modifiers": modifiers}
        self.chrome.send("Input.dispatchKeyEvent", page, stop_at_dialog=True, type="keyDown" if text else "rawKeyDown", **given, **({"text": text} if text else {}))
        self.chrome.send("Input.dispatchKeyEvent", page, stop_at_dialog=True, type="keyUp", **given)
        time.sleep(0.1)

    def command(self, letter, number):
        """Command and a letter on a Mac, Control and a letter elsewhere."""
        name, code, held, bit = ("Meta", "MetaLeft", 91, 4) if sys.platform == "darwin" else ("Control", "ControlLeft", 17, 2)
        page = self.chrome.page.session
        self.chrome.send("Input.dispatchKeyEvent", page, stop_at_dialog=True, type="rawKeyDown", key=name, code=code, windowsVirtualKeyCode=held, modifiers=bit)
        try:
            self.key(letter, f"Key{letter.upper()}", number, bit)
        finally:
            self.chrome.send("Input.dispatchKeyEvent", page, stop_at_dialog=True, type="keyUp", key=name, code=code, windowsVirtualKeyCode=held)

    def let_go(self):
        """Nothing selected, so that keys go to the slides and not into a box."""
        self.chrome.run(FOCUS, self.chrome.page)
        for _ in range(4):
            if self.read()["mode"] == "nothing":
                return
            self.key("Escape", "Escape", 27)
        if self.wait(lambda seen: seen["mode"] == "nothing", 1)["mode"] != "nothing":
            raise ChromeError("The presentation does not react as expected. Is a window open on the page?")

    # Moving

    def go(self, number):
        """Show a slide, counted from 1. If there are fewer, slides are added at the end. Returns what the page shows."""
        self.let_go()
        self.key("Home", "Home", 36)
        first = self.wait(lambda seen: seen["number"] is not None and seen["number"] == min(seen["numbers"]))
        if first["number"] is None or first["number"] != min(first["numbers"]):
            raise ChromeError("I can't get to the first slide. Is a window open on the page?")
        base, now = first["number"], first
        while now["number"] - base + 1 < number:
            self.before_each()
            old = now
            self.key("PageDown", "PageDown", 34)
            now = self.wait(lambda seen: seen["number"] is not None and seen["slide"] != old["slide"], 1 if old["number"] < max(old["numbers"]) else 0.4)
            if now["slide"] == old["slide"]:  # that was the last one
                self.key("m", "KeyM", 77, 2)
                now = self.wait(lambda seen: seen["number"] is not None and seen["slide"] != old["slide"] and seen["boxes"])
                if now["slide"] == old["slide"]:
                    raise ChromeError("No slide could be added.")
                self.let_go()
            if now["number"] != old["number"] + 1:
                raise ChromeError("The slides moved in a way I didn't expect.")
        return self.wait(lambda seen: seen["boxes"], 1)

    # Writing

    def click(self, name):
        """Click a box where it is now, and go into it. Returns what the page shows then."""
        self.let_go()
        now = self.read()
        while True:  # until the slide holds still
            before = [(b["id"], b["x"], b["y"]) for b in now["boxes"]]
            time.sleep(0.1)
            now = self.read()
            if before == [(b["id"], b["x"], b["y"]) for b in now["boxes"]]:
                break
            self.before_each()
        box = next((b for b in now["boxes"] if b["id"] == name), None)
        if not box:
            raise ChromeError("That box is no longer on the slide.")
        self.point(box["x"], box["y"])
        for kind, buttons in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 0)):
            self.chrome.send("Input.dispatchMouseEvent", self.chrome.page.session, stop_at_dialog=True, type=kind, x=box["x"], y=box["y"],
                             button="none" if kind == "mouseMoved" else "left", buttons=buttons, clickCount=0 if kind == "mouseMoved" else 1)
        if self.wait(lambda seen: seen["mode"] in ("box", "writing"), 1.5)["mode"] == "box":
            time.sleep(0.1)
            if self.read()["mode"] == "box":
                self.key("Enter", "Enter", 13, text="\r")
        return self.wait(lambda seen: seen["mode"] == "writing", 1.5)

    def write(self, box, text):
        """Put a text in a box in place of what is there, and check it. Raises if it is not right afterwards."""
        self.before_each()
        slide = self.read()["slide"]
        for attempt in range(3):  # a side panel that opens just then moves the slide away under the pointer
            now = self.click(box["id"])
            if now["mode"] == "writing" and now["slide"] == slide:
                break
            if now["slide"] != slide or attempt == 2:
                raise ChromeError("The cursor did not get into the box, so nothing was written.")
        page = self.chrome.page.session
        others = {b["id"]: b["text"] for b in now["boxes"] if b["id"] != box["id"]}
        steps = 1
        if text_of(box):
            self.command("a", 65)
            self.key("Backspace", "Backspace", 8)
            steps = 2
        self.chrome.send("Input.insertText", page, stop_at_dialog=True, text=text)

        def right(seen):
            found = {b["id"]: b["text"] for b in seen["boxes"]}
            return same(found.get(box["id"], ""), text) and all(found.get(one) == old for one, old in others.items())
        after = self.wait(right, 2)
        if not right(after):
            for _ in range(steps):
                self.command("z", 90)
            self.let_go()
            raise ChromeError("The text did not arrive as it should, so I took it back.")
        self.key("Escape", "Escape", 27)

    def name(self, text):
        """The name of the presentation."""
        self.let_go()
        page = self.chrome.page
        if not self.chrome.run(NAME, page):
            raise ChromeError("The field for the name was not found.")
        self.chrome.send("Input.insertText", page.session, stop_at_dialog=True, text=text)
        self.key("Enter", "Enter", 13, text="\r")
        time.sleep(0.2)
