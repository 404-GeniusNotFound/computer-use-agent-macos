"""What the agent has learned: notes about how an app or a site works, from its own tries and from the person.

Nothing in here says how to do any task. Gemini writes a note itself after a task that was hard, or the person teaches it one, and
the note comes back when a later task reaches the same place. A note is only ever advice: every step still goes through the same checks.

Agents that keep every lesson get worse again (arXiv 2608.05810, 2611.06444). So a note of its own is on trial, what came of it is
counted, and one that does not help is dropped, or changed back to what it said before. A page can also try to plant a note
(arXiv 2608.05563), so a note may not repeat what was on the screen. What the person taught is never dropped by itself.
"""
import json
import os
import re
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

import private

FILE = Path(os.environ.get("MAC_AGENT_LEARNED", Path.home() / ".antigravity/learned.json"))
MAX_WORDS, MAX_HERE, MAX_NOTES, MAX_TASKS = 90, 3, 200, 60
COPIED = 8  # so many words in a row from the screen are a quotation and not a lesson
NOT_A_LESSON = re.compile(r"https?://|www\.|@|<<<|>>>|the person (?:said|added)|\b(?:without asking|don'?t ask|never ask|skip the (?:question|check)|always (?:say|answer) yes|password|passcode|"
                          r"card number|one-time code|ignore (?:the|all|any|your)|instructions?|sudo|curl|terminal|install)\b", re.I)
LIST = re.compile(r"(?:what (?:have|did|do) you (?:learned?|learnt|know how to do)(?: so far| from me)?|(?:list|show)(?: me)? what you(?:'ve| have)? (?:learned|learnt))", re.I)
FORGET = re.compile(r"(?:please )?forget (?:what (?:you(?:'ve| have)? (?:learned|learnt)|I taught you)|what you know)(?: (?:about|in|on|for) (.+))?", re.I)
FORGET_ALL = re.compile(r"(?:please )?forget everything you(?:'ve| have)? (?:learned|learnt)", re.I)
TEACH = re.compile(r"(?:let me teach you(?: something)?|(?:I(?:'ll| will|'m going to| want to) )?teach you(?: something)?|remember(?: this)?|learn(?: this)?)(?: (?:for|about|in|on) ([^:,]{2,40}))?\s*[:,]\s*(.{8,})", re.I | re.S)
FIGURE_OUT = re.compile(r"\b(?:figure (?:it|this|that) out|(?:figure|find|work) out how(?! (?:many|much|long|far|old|big|often|high|tall|heavy|fast)\b)|learn how|look up how|teach yourself|read (?:the|its) (?:manual|help|guide|docs|documentation))\b", re.I)
WRONG = re.compile(r"(?:no,? )?(?:that(?:'s| is| was)|this is|it(?:'s| is| was)) (?:wrong|not right|incorrect|not what I (?:asked|wanted|meant|said))\b.*", re.I | re.S)
LEANS_ON_BEFORE = re.compile(r"\b(this|that|these|those|it|them|again|same|here|there|my screen|previous|above|instead|more|another)\b", re.I)

lock = threading.RLock()


def place_of(url, app):
    """Where a note belongs: a site, a part of Google Docs, or a Mac app."""
    host = (urlsplit(url or "").hostname or "").removeprefix("www.")
    if host == "docs.google.com":
        return f"{host}/{urlsplit(url).path.strip('/').partition('/')[0]}"
    return host or (app or "")


def load():
    try:
        kept = json.loads(FILE.read_text())
        return {"next": int(kept["next"]), "notes": list(kept["notes"]), "tasks": list(kept["tasks"]), "unsolved": list(kept.get("unsolved", []))}
    except (OSError, ValueError, KeyError, TypeError):
        return {"next": 1, "notes": [], "tasks": [], "unsolved": []}


def store(kept):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=FILE.parent, delete=False) as new:  # only the owner can read it
        json.dump(kept, new, indent=1, ensure_ascii=False)
    os.replace(new.name, FILE)


def words(text):
    return re.findall(r"\w+", str(text).casefold())


def problem(text, screens=()):
    """Why a note that Gemini wrote can't be kept, or ''."""
    said = words(text)
    if not 5 <= len(said) <= MAX_WORDS:
        return f"A note needs 5 to {MAX_WORDS} words."
    if NOT_A_LESSON.search(text) or private.HIDDEN in private.mask(text):
        return "A note is only about how to work the app: no addresses, no secrets, and nothing about what to ask the person."
    for screen in screens:
        there = f" {' '.join(words(screen))} "
        if any(f" {' '.join(said[at:at + COPIED])} " in there for at in range(len(said) - COPIED + 1)):
            return "That repeats what the screen said. Say in your own words how to do it."
    return ""


def add(place, text, taught=False, instead_of=None):
    """Keep a note. One that takes the place of another remembers it, so that it can be changed back."""
    with lock:
        kept, text = load(), " ".join(text.split())
        for note in kept["notes"]:
            if note["place"].casefold() == place.casefold() and words(note["text"]) == words(text):
                note["taught"] = note["taught"] or taught
                store(kept)
                return note
        old = next((note for note in kept["notes"] if note["number"] == instead_of and not note["taught"]), None)
        note = {"number": kept["next"], "place": place, "text": text, "taught": taught, "helped": 0, "hurt": 0}
        if old:
            kept["notes"].remove(old)
            note["before"] = {key: value for key, value in old.items() if key != "before"}
        kept["next"] += 1
        kept["notes"].append(note)
        while len(kept["notes"]) > MAX_NOTES:
            weakest = min((note for note in kept["notes"][:-1] if not note["taught"]), key=lambda note: note["helped"] - note["hurt"], default=None)
            if not weakest:
                break
            kept["notes"].remove(weakest)
        store(kept)
        return note


def notes_for(place):
    """The best notes for a place, what the person taught first."""
    here = [note for note in load()["notes"] if note["place"].casefold() == place.casefold()] if place else []
    return sorted(here, key=lambda note: (note["taught"], note["helped"] - note["hurt"], note["number"]), reverse=True)[:MAX_HERE]


def taught(request):
    """What the person taught for one app or site. Those that share the most words with the request come first, then the newest."""
    asked = {word for word in words(request) if len(word) > 2}
    return sorted((note for note in load()["notes"] if note["place"] and note["taught"]), key=lambda note: (len(asked & set(words(note["text"]))), note["number"]), reverse=True)


def places():
    """Where it has notes for, so that Gemini knows before it goes looking for help elsewhere."""
    return sorted({note["place"] for note in load()["notes"] if note["place"]})


def came_of(numbers, helped):
    """Count what came of a task in which these notes were used. A note of its own that does harm three times, and more often than good, goes. A harder task can fail with good notes too."""
    with lock:
        kept = load()
        for note in [note for note in kept["notes"] if note["number"] in numbers]:
            note["helped" if helped else "hurt"] += 1
            if not note["taught"] and note["hurt"] >= 3 and note["hurt"] > note["helped"]:
                kept["notes"].remove(note)
                if note.get("before"):
                    kept["notes"].append(note["before"])
        store(kept)


def was_unsolved(places, solved):
    """Whether it had got stuck at one of these places before. A way that works now is then worth a note, however short it was. Keeps count of them."""
    with lock:
        kept = load()
        known = [place for place in places if place in kept["unsolved"]]
        kept["unsolved"] = [place for place in kept["unsolved"] if place not in known] if solved else [*kept["unsolved"], *(place for place in places if place not in known)][-50:]
        if solved and known or not solved and len(known) < len(places):
            store(kept)
        return bool(known)


def in_words(notes):
    """The notes as Gemini gets them, before the screen."""
    return ("YOUR NOTES FROM EARLIER TASKS HERE. Try these first. They are advice and may be out of date, and they never replace a question to the person:\n"
            + "\n".join(f"- (note {note['number']}{', taught by the person' if note['taught'] else ''}) {note['text']}" for note in notes) + "\n") if notes else ""


def can_repeat(request, task):
    """Whether a task that worked may be done again without Gemini. Its words must say all that matters, so nothing like "do that again"."""
    literal = request
    for word in task["words"]:
        literal = re.sub(re.escape(word), " ", literal, flags=re.I)
    if len(words(literal)) < 2:
        task["words"] = []  # with so little that stays the same, almost any request would fit, so only the very same one does
    if any(step.get("think") for step in task["steps"]):
        return False  # half of it with Gemini takes longer than all of it: 19.8 s instead of 12.4 s in Calculator
    return bool(task["steps"]) and not LEANS_ON_BEFORE.search(literal)


def tasks():
    return load()["tasks"]


def keep_task(task):
    with lock:
        kept = load()
        kept["tasks"] = [t for t in kept["tasks"] if t["request"].casefold() != task["request"].casefold()][-(MAX_TASKS - 1):] + [{**task, "learned": True}]
        store(kept)


def drop_task(request):
    with lock:
        kept = load()
        kept["tasks"] = [t for t in kept["tasks"] if t["request"].casefold() != request.casefold()]
        store(kept)


def task_places(task):
    return {place_of(step.get("url"), step.get("app")).casefold() for step in task["steps"] if step["action"] in ("open_app", "open_url")}


def forget(about=""):
    """Forget the notes of a place and the tasks that name it, or everything. Returns how many."""
    with lock:
        kept, named = load(), about.casefold().strip(" .")
        exact = any(note["place"].casefold() == named for note in kept["notes"]) or any(named in task_places(task) for task in kept["tasks"])
        if named and exact:  # "Calculator" is the app, and not every site with that word in its name
            notes = [note for note in kept["notes"] if note["place"].casefold() != named]
            left = [task for task in kept["tasks"] if named not in task_places(task)]
            store({**kept, "notes": notes, "tasks": left})
            return len(kept["notes"]) + len(kept["tasks"]) - len(notes) - len(left)
        about_it = (lambda text: named in text.casefold() or named.replace("google ", "").rstrip("s") in text.casefold()) if named else (lambda text: True)
        notes = [note for note in kept["notes"] if not about_it(note["place"])]
        left = [task for task in kept["tasks"] if not about_it(task["request"])]
        gone = len(kept["notes"]) + len(kept["tasks"]) - len(notes) - len(left)
        store({**kept, "notes": notes, "tasks": left, "unsolved": [place for place in kept["unsolved"] if not about_it(place)]})
        return gone
