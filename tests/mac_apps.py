#!/usr/bin/env python3
"""Version 2 working a real Mac app through its own checks and the real tools. The steps are scripted, so Gemini is not needed.

    python3 tests/mac_apps.py      opens Calculator and works out 12 times 7. Needs Accessibility permission.
"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["MAC_AGENT_LEARNED"] = os.path.join(tempfile.mkdtemp(), "learned.json")  # not what it has really learned here
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
import agent_v2  # noqa: E402

KEYS = [{"1", "one"}, {"2", "two"}, {"×", "multiply", "x", "*"}, {"7", "seven"}, {"=", "equals"}]


class NoBrain:
    def start(self):
        pass

    close = start


def main():
    agent = agent_v2.AgentV2(say=print, ask=print, brain=NoBrain())
    try:
        task = agent_v2.Task(agent)
        began = time.time()
        text, wrong = task.call("open_app", {"app": "Calculator"})
        opened = time.time()
        print(text)
        if wrong:
            sys.exit("Calculator could not be opened or read.")
        marks = []
        for names in KEYS:
            mark = next((m["mark"] for m in task.seen["marks"] if agent_v2.v1.plain(m["label"]) in names), None)
            if mark is None:
                sys.exit(f"There is no key called {names}.")
            marks.append(mark)
        pressing = time.time()
        text, wrong = task.call("press", {"screen": task.number, "marks": marks})
        print(text)
        print(f"Opening took {opened - began:.2f} s and five keys took {time.time() - pressing:.2f} s.")
        print(task.call("finish", {"say": "12 times 7 is 84.", "evidence": "84"}))
        print(task.result)
        sys.exit(0 if task.result and task.result[0] else 1)
    finally:
        agent.close()


if __name__ == "__main__":
    main()
