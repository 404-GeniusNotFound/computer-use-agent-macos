"""Saved tasks: something the agent did once, done again without Gemini.

A saved task is only a list of steps. Each one goes through the same checks as a step from Gemini, so a step that sends or buys
something asks again every time. When a screen is not as it was, or a step depends on something that was read or worked out, the
task goes to Gemini from that point. Nothing is typed again that the person did not say.
"""
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, quote, quote_plus, urlsplit

FILE = Path(os.environ.get("MAC_AGENT_SAVED_TASKS", Path.home() / ".antigravity/saved-tasks.json"))
SAVE = re.compile(r"(?:please )?(?:save|remember) (?:this|that|it)(?: task)? as (?:a (?:task|skill) called )?(?:my )?(.{2,60})", re.I)
FORGET = re.compile(r"(?:please )?(?:forget|delete|remove) (?:the |my )?(?:saved )?(?:task|skill) (?:called )?(.+)", re.I)
LIST = re.compile(r"(?:what (?:are|did) (?:my|you) (?:saved tasks|skills|save)|(?:list|show)(?: me)? (?:my |the )?(?:saved tasks|skills))", re.I)
TIMELY = re.compile(r"\b(today|tonight|tomorrow|yesterday|now|current|latest|newest|new|next|last|recent|unread|this (week|month|morning|evening|year)|"
                    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)
CONTENT_ROLES = {"row", "listitem", "treeitem", "gridcell", "cell", "option", "statictext"}


def tidy(text):
    return " ".join(str(text).split()).strip(" .!?")


def said_in(text, request):
    """Whether the person said this, as whole words."""
    return bool(tidy(text)) and re.search(rf"(?<!\w){re.escape(tidy(text))}(?!\w)", tidy(request), re.I) is not None


def needs_thought(step, request):
    """Whether a step may have been chosen for what the screen said that day, so that it must not be repeated blindly."""
    if step["action"] == "type":
        return not said_in(step["text"], request)
    if step["action"] == "press":
        label, role = step["label"], step["role"].lower()
        if said_in(label, request):
            return False
        if re.search(r"\d", label):
            return not set(re.findall(r"\d", label)) <= set(re.findall(r"\d", request)) or len(label) > 2
        return role in CONTENT_ROLES or role in ("a", "link") and len(label.split()) > 3
    if step["action"] == "menu":
        return bool(re.search(r"\d", step["label"])) and not said_in(step["label"], request)
    if step["action"] == "open_url":  # an address may name the one thing that was right that day
        parts = urlsplit(step["url"])
        return bool(re.search(r"\d", parts.path)) or any(not said_in(value, request) for _, value in parse_qsl(parts.query))
    return False


def make(name, request, steps, say, evidence):
    """A saved task, with the words that may differ next time marked as such. "message Riya hello" also does "message Sam hi"."""
    request, words = tidy(request), []
    for step in steps:
        texts = [step.get("text") or "", *(value for _, value in parse_qsl(urlsplit(step.get("url") or "").query))]
        if step.get("role", "").lower() in CONTENT_ROLES | {"a", "link"}:
            texts.append(step["label"])
        for text in map(tidy, texts):
            if len(text) > 1 and said_in(text, request) and text.casefold() not in (word.casefold() for word in words):
                words.append(text)
    words = [word for word in words if not any(word != other and said_in(word, other) for other in words)]
    return {"name": tidy(name), "request": request, "words": words, "say": say, "evidence": evidence,
            "steps": [{**step, "think": True} if needs_thought(step, request) else step for step in steps]}


def swap(text, words, new):
    """Put the new words in the place of the old ones."""
    for old, now in zip(words, new):
        for way in (str, quote, quote_plus):
            text = re.sub(rf"(?<!\w){re.escape(way(old))}(?!\w)", lambda _: way(now), text, flags=re.I)
    return text


def match(request, tasks):
    """The saved task that this request asks for, with the new words in it: (task, changed copy)."""
    asked = tidy(re.sub(r"^(please|can you) ", "", tidy(request), flags=re.I))
    for task in tasks:
        if re.fullmatch(rf"(?:(?:do|run|start|repeat) )?(?:my |the )?(?:task |skill )?{re.escape(task['name'])}(?: task| skill)?", asked, re.I):
            return task, dict(task)
    for task in tasks:
        pattern, words = re.escape(task["request"]), task["words"]
        for number, word in enumerate(words):
            pattern = re.sub(re.escape(re.escape(word)), lambda _, n=number: f"(?P<w{n}>.{{1,300}}?)", pattern, count=1, flags=re.I)
        found = re.fullmatch(pattern, asked, re.I)
        if found:
            new = [found[f"w{n}"] for n in range(len(words))]
            same = [n.casefold() for n in new] == [w.casefold() for w in words]
            if not same and any(re.search(r"\b(and|then)\b", n) and not re.search(r"\b(and|then)\b", w) for n, w in zip(new, words)):
                continue  # more than the saved task does
            changed = {**task, "request": request, "say": swap(task["say"], words, new), "evidence": swap(task["evidence"], words, new), "steps": [
                {**step, **{key: swap(step[key], words, new) for key in ("text", "label", "url") if step.get(key)}} for step in task["steps"]]}
            return task, changed
    return None, None


def load():
    try:
        return json.loads(FILE.read_text())
    except (OSError, ValueError):
        return []


def store(tasks):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=FILE.parent, delete=False) as new:  # only the owner can read it
        json.dump(tasks, new, indent=1, ensure_ascii=False)
    os.replace(new.name, FILE)


def keep(task):
    store([t for t in load() if t["name"].casefold() != task["name"].casefold()] + [task])


def describe_rest(steps):
    """The steps that are left, for Gemini."""
    lines = []
    for step in steps:
        what = " > ".join(step.get("path", [])) or step.get("app") or step.get("url") or (f"{step['role']} \"{step['label']}\"" if step.get("label") else step.get("direction", ""))
        lines.append(f"- {step['action']} {what}" + (f": {step['text']}" if step.get("text") and not step.get("think") else "")
                     + (" (this depended on what the screen said, so work it out again)" if step.get("think") else ""))
    return "\n".join(lines) or "- check the result"
