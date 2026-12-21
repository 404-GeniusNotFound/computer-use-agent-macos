"""The voice agent's rules, checked with a scripted model and a pretend screen. No Mac access and no Gemini."""
import json
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/agent"))
import voice_agent as va  # noqa: E402


def mark(number, label, role="Button", value=""):
    return {"mark": number, "label": label, "role": role, "value": value, "x": 1, "y": 1}


class Screen:
    """Each press or typed text moves on to the next of the given screens."""

    def __init__(self, *screens):
        self.screens, self.at, self.done, self.surface = list(screens), 0, [], None

    def look(self):
        return self.screens[self.at]

    def _move(self, what):
        self.done.append(what)
        self.at = min(self.at + 1, len(self.screens) - 1)

    def open_app(self, app):
        self.surface = "app"
        self._move(f"open {app}")

    def open_url(self, url):
        self.surface = "web"
        self._move(f"open {url}")

    def press(self, target):
        self._move(f"press {target['label']}")

    def type(self, target, text):
        self._move(f"type {text}")

    def enter(self):
        self._move("enter")


class Script:
    def __init__(self, *steps):
        self.steps, self.prompts = list(steps), []

    def ask(self, prompt):
        self.prompts.append(prompt)
        step = self.steps.pop(0)
        return step if isinstance(step, str) else json.dumps(step)

    def start(self):
        pass

    def close(self):
        pass


def screen(*marks, text="", title="Page"):
    return {"title": title, "url": "", "text": text, "marks": list(marks)}


EMPTY = screen(text="Nothing is open yet.")
OPEN = {"action": "open_url", "url": "https://example.com"}


def run(screens, steps, answer=None):
    asked = []
    tools, brain = Screen(EMPTY, *screens), Script(*steps)

    def ask(question):
        asked.append(question)
        if answer is not None:
            agent.answer(answer)
    agent = va.VoiceAgent(say=lambda text: None, ask=ask, tools=tools, brain=brain, log=lambda line: None, settle=0)
    ok, message = agent.run("the task")
    return ok, message, tools.done, asked, brain


class TestApproval(unittest.TestCase):
    chat = screen(mark(1, "Type a message", "textbox"), mark(2, "Send"))
    steps = [OPEN, {"action": "type", "mark": 1, "text": "I'll reach by 6"}, {"action": "press", "mark": 2},
             {"action": "done", "evidence": "Delivered", "say": "Sent."}]
    screens = [chat, screen(mark(1, "Type a message", "textbox", "I'll reach by 6"), mark(2, "Send")), screen(text="Delivered")]

    def test_yes_sends_and_the_question_reads_out_the_text(self):
        ok, message, done, asked, _ = run(self.screens, self.steps, "yes please")
        self.assertTrue(ok)
        self.assertEqual(message, "Sent.")
        self.assertEqual(done[-1], "press Send")
        self.assertEqual(asked, ["I'm about to press Send. The text is: I'll reach by 6. Shall I?"])

    def test_anything_but_yes_sends_nothing(self):
        for answer in ("no", "yes no wait", "what", "", "don't"):
            ok, _, done, _, _ = run(self.screens, self.steps, answer)
            self.assertFalse(ok)
            self.assertNotIn("press Send", done, answer)

    def test_risky_and_safe_labels(self):
        for label in ("Send", "Book now", "Reserve", "Pay ₹2,000", "Place order", "Delete chat", "Post", "Confirm booking", "Accept all", ""):
            self.assertTrue(va.question_for({"action": "press", "target": mark(1, label)}, None), label)
        for label in ("Play Morning Raga", "Search", "take photo", "video", "Lakeview Stay", "7", "Booking dates", "Facebook"):
            self.assertFalse(va.question_for({"action": "press", "target": mark(1, label)}, None), label)

    def test_return_is_free_only_in_a_search_field(self):
        step = {"action": "enter", "target": None}
        self.assertFalse(va.question_for(step, {"text": "raga", "label": "input Search"}))
        self.assertTrue(va.question_for(step, {"text": "hello", "label": "textbox Type a message"}))
        self.assertTrue(va.question_for(step, None))


class TestLimits(unittest.TestCase):
    def test_blocked_apps_and_card_numbers(self):
        for app in ("Terminal", "System Settings", "Passwords", "Keychain Access"):
            ok, _, done, _, _ = run([EMPTY], [{"action": "open_app", "app": app}])
            self.assertFalse(ok)
            self.assertEqual(done, [])
        page = screen(mark(1, "Card", "input"))
        self.assertFalse(run([page], [OPEN, {"action": "type", "mark": 1, "text": "4242 4242 4242 4242"}])[0])

    def test_done_needs_proof_on_the_screen(self):
        claim = {"action": "done", "evidence": "Booked!", "say": "Booked."}
        ok, message, *_ = run([screen(text="Search hotels")], [OPEN, claim, claim, claim])
        self.assertFalse(ok)
        self.assertIn("couldn't confirm", message)

    def test_made_up_actions_and_controls_are_refused(self):
        ok, _, done, _, _ = run([EMPTY], [{"action": "run_shell"}, "not json", {"action": "press", "mark": 99}])
        self.assertFalse(ok)
        self.assertEqual(done, [])

    def test_a_new_line_in_typed_text_cannot_press_return(self):
        step = va.parse_steps(json.dumps({"action": "type", "mark": 1, "text": "hi\nthere"}), screen(mark(1, "Box", "input")))[0]
        self.assertEqual(step["text"], "hi there")

    def test_a_list_still_asks_before_its_risky_step(self):
        steps = [{"action": "type", "mark": 1, "text": "hi"}, {"action": "press", "mark": 2}]
        ok, _, done, asked, _ = run(TestApproval.screens, [OPEN, json.dumps(steps)], "no")
        self.assertEqual((ok, len(asked), done[-1]), (False, 1, "type hi"))

    def test_a_list_stops_when_its_next_control_has_gone(self):
        first, second = screen(mark(1, "A"), mark(2, "B")), screen(mark(1, "Delete everything"))
        give_up = {"action": "give_up", "say": "No."}
        _, _, done, _, brain = run([first, second], [OPEN, json.dumps([{"action": "press", "mark": 1}, {"action": "press", "mark": 2}]), give_up])
        self.assertEqual(done[1:], ["press A"])
        self.assertIn("no longer there", brain.prompts[-1])

    def test_three_steps_without_effect_end_the_task(self):
        same = screen(mark(1, "Dead button"))
        press = {"action": "press", "mark": 1}
        ok, message, done, _, _ = run([same], [OPEN, press, press, press])
        self.assertFalse(ok)
        self.assertEqual(done.count("press Dead button"), 3)

    def test_stop_ends_a_waiting_question(self):
        said, asking = [], threading.Event()
        tools = Screen(EMPTY, screen(mark(1, "Send")))
        agent = va.VoiceAgent(say=said.append, ask=lambda q: asking.set(), tools=tools, log=lambda line: None, settle=0,
                              brain=Script(OPEN, {"action": "press", "mark": 1}))
        agent.start("send it")
        self.assertTrue(asking.wait(3))
        self.assertFalse(agent.start("another task"))
        agent.stop()
        agent.thread.join(3)
        self.assertEqual(said, ["Okay, I stopped."])
        self.assertNotIn("press Send", tools.done)


if __name__ == "__main__":
    unittest.main()
