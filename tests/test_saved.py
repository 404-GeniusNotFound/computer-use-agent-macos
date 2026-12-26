"""Saved tasks: done once, repeated without Gemini, and handed back to Gemini when a screen is not as it was."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_v2 as v2  # noqa: E402
import saved  # noqa: E402
from test_voice_agent import EMPTY, Screen, mark, screen  # noqa: E402

LIST = screen(mark(1, "Riya", "row"), mark(2, "Sam", "row"))
CHAT = screen(mark(1, "Type a message", "textbox"), mark(2, "Send"))
SENT = screen(text="Delivered")


def typed(text):
    return screen(mark(1, "Type a message", "textbox", text), mark(2, "Send"))


class Gemini:
    """Does the given tool calls when it is asked, by the names of the controls."""

    def __init__(self, *calls):
        self.calls, self.sent, self.trouble = list(calls), [], ""

    def start(self):
        pass

    close = start

    def send(self, text):
        self.sent.append(text)

    def next(self, timeout):
        name, given = self.calls.pop(0)
        given, task = dict(given), self.agent.task
        if label := given.pop("on", None):
            number = next(m["mark"] for m in task.seen["marks"] if m["label"] == label)
            given.update({"screen": task.number}, **({"mark": number} if name == "type" else {"marks": [number]}))
        task.call(name, given)
        return None


def agent_with(gemini, *screens, answer="yes"):
    asked = []

    def ask(question):
        asked.append(question)
        agent.answer(answer)
    agent = v2.AgentV2(say=lambda text: None, ask=ask, tools=Screen(EMPTY, *screens), brain=gemini, log=lambda line: None, settle=0)
    agent.brain.agent, agent.asked = agent, asked
    agent.continue_or_start_again = lambda: None
    return agent


OPEN = ("open_url", {"url": "https://chat.example.com"})
MESSAGE = [OPEN, ("press", {"on": "Riya"}), ("type", {"on": "Type a message", "text": "running late"}), ("press", {"on": "Send"}),
           ("finish", {"say": "I told Riya.", "evidence": "Delivered"})]


@pytest.fixture(autouse=True)
def file(tmp_path, monkeypatch):
    monkeypatch.setattr(saved, "FILE", tmp_path / "saved.json")
    monkeypatch.setattr(v2.v1, "installed_apps", lambda: "Calculator, Notes")


def learn(request="tell Riya running late"):
    agent = agent_with(Gemini(*MESSAGE), LIST, CHAT, typed("running late"), SENT)
    assert agent.run(request) == (True, "I told Riya.")
    assert agent.run("Save this as late message.") == (True, 'Saved. Say "late message" to do it again.')


def test_a_saved_task_runs_again_without_gemini_and_still_asks():
    learn()
    agent = agent_with(Gemini(), LIST, CHAT, typed("running late"), SENT)
    assert agent.run("late message") == (True, "I told Riya.")
    assert agent.brain.sent == [] and len(agent.asked) == 1 and "press Send" in agent.asked[0]
    assert saved.FILE.stat().st_mode & 0o077 == 0


def test_a_no_ends_it():
    learn()
    agent = agent_with(Gemini(), LIST, CHAT, typed("running late"), SENT, answer="no")
    assert agent.run("run my late message task") == (False, "Okay, I left it.")
    assert "press Send" not in agent.tools.done and agent.brain.sent == []


def test_the_same_request_with_other_words():
    learn()
    agent = agent_with(Gemini(), LIST, CHAT, typed("on my way"), SENT)
    assert agent.run("Tell Sam on my way") == (True, "I told Sam.")
    assert agent.tools.done[1:] == ["press Sam", "type on my way", "press Send"] and agent.brain.sent == []


def test_gemini_goes_on_where_the_screen_differs_and_the_new_way_is_kept():
    learn()
    new = screen(mark(1, "Type a message", "textbox", "running late"), mark(2, "Send now"))
    agent = agent_with(Gemini(("press", {"on": "Send now"}), MESSAGE[-1]), LIST, CHAT, new, SENT)
    assert agent.run("late message") == (True, "I told Riya.")
    assert '3 of its 4 steps are done' in agent.brain.sent[0] and 'press Button "Send"' in agent.brain.sent[0]
    assert saved.load()[0]["steps"][-1]["label"] == "Send now"


def test_what_was_worked_out_is_never_repeated_blindly():
    page = screen(mark(1, "Total", "textbox"), text="7 each")
    agent = agent_with(Gemini(OPEN, ("type", {"on": "Total", "text": "84"}), ("finish", {"say": "Filled in 84.", "evidence": "84"})),
                       page, screen(mark(1, "Total", "textbox", "84"), text="7 each"))
    assert agent.run("fill in the total of 12 tickets")[0]
    agent.run("save this as tickets")
    assert [step.get("think", False) for step in saved.load()[0]["steps"]] == [False, True]


def test_an_old_result_is_not_said_again():
    seen = screen(text="Weather in Pune: 31 degrees")
    agent = agent_with(Gemini(OPEN, ("finish", {"say": "It is 31 degrees in Pune.", "evidence": "Weather in Pune"})), seen)
    assert agent.run("check the weather in Pune")[0]
    agent.run("save this as weather")
    agent = agent_with(Gemini(("finish", {"say": "It is 24 degrees in Pune.", "evidence": "24 degrees"})), screen(text="Weather in Pune: 24 degrees"))
    assert agent.run("weather") == (True, "It is 24 degrees in Pune.")


def test_what_is_not_saved():
    agent = agent_with(Gemini(*MESSAGE), LIST, CHAT, typed("running late"), SENT)
    assert not agent.run("save this as x y")[0]
    assert agent.run("tell Riya running late today")[0]
    assert "each time" in agent.run("save that as late")[1]
    assert agent.run("list my saved tasks") == (True, 'Nothing is saved yet. After a task, say "save this as" and a name.')


def test_words_that_differ():
    steps = [{"action": "open_url", "url": "https://shop.example/find?q=red+shoes"}, {"action": "type", "text": "size 9", "role": "textbox", "label": "Size"}]
    task = saved.make("shoes", "find red shoes in size 9", steps, "Here are red shoes.", "red shoes")
    assert not any(step.get("think") for step in task["steps"])
    _, now = saved.match("find blue & green hats in size 11", [json.loads(json.dumps(task))])
    assert now["steps"][0]["url"].endswith("q=blue+%26+green+hats") and now["evidence"] == "blue & green hats"
    assert saved.match("find red shoes in size 9 and buy them", [task])[0] is None
    assert saved.match("find something", [task])[0] is None


def test_forget_and_list():
    learn()
    agent = agent_with(Gemini())
    assert agent.run("show my saved tasks") == (True, "I can repeat: late message.")
    assert agent.run("forget the task late message") == (True, "I forgot late message.")
    assert saved.load() == []
