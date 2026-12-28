"""The conversation so far, as in a chat: what the person asked, what came of it, and where the agent was then.

Antigravity keeps it as well, but starts anew after an error, a restart or many tasks. What is kept here is then given to it,
so nothing is forgotten until the person starts a new conversation. It stays on this Mac, with secrets left out.
"""
import json
import os
import re
import tempfile
import time
from pathlib import Path

import private

FILE = Path(os.environ.get("MAC_AGENT_LEARNED", Path.home() / ".antigravity/learned.json")).with_name("conversation.json")
MOST, IN_FULL = 40, 8  # so many turns are kept, and so many of them word for word
START_NEW = re.compile(r"(?:please )?(?:start|begin|open|make) (?:a |the )?(?:new|fresh) (?:chat|conversation|session)|new (?:chat|conversation|session)|"
                       r"(?:please )?(?:forget|clear|erase|delete) (?:this|the|our) (?:chat|conversation|session)", re.I)


def load():
    try:
        turns = json.loads(FILE.read_text())["turns"]
        return [{"when": float(t["when"]), "asked": str(t["asked"]), "came": str(t["came"]), "where": str(t.get("where", "")), "notes": [str(n) for n in t.get("notes", [])]} for t in turns][-MOST:]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def store(turns):
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=FILE.parent, delete=False) as new:  # only the owner can read it
            json.dump({"turns": turns[-MOST:]}, new, indent=1, ensure_ascii=False)
        os.replace(new.name, FILE)
    except OSError:
        pass  # the conversation goes on without it


def turn(asked, came, where="", notes=()):
    return {"when": time.time(), "asked": private.mask(asked)[:800], "came": private.mask(came)[:800], "where": private.mask(where)[:200], "notes": list(notes)[:12]}


def in_words(turns):
    """For a Gemini that was started anew."""
    if not turns:
        return ""
    older, latest = turns[:-IN_FULL], turns[-IN_FULL:]
    lines = [f"- They said: {t['asked'][:120]} / You answered: {t['came'][:120]}" for t in older]
    lines += [f"- They said: {t['asked']}\n  You answered: {t['came']}" + (f"\n  You were at: {t['where']}" if t["where"] else "") for t in latest]
    return "EARLIER IN THIS CONVERSATION, for context only. Don't do these again unless asked:\n" + "\n".join(lines) + "\n\n"
