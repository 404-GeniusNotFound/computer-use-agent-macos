"""Second look: the comparison, the watching, and what Gemini may and may not report. No screen and no Gemini."""
import datetime
import sys
import time
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src/agent"), str(Path(__file__).resolve().parent / "second_look")]
import cases  # noqa: E402
import closing_cases  # noqa: E402
import final_cases  # noqa: E402
import fresh_cases  # noqa: E402
import last_cases  # noqa: E402
import second_look  # noqa: E402
import watch  # noqa: E402
from score import score  # noqa: E402

TODAY = datetime.date(2026, 12, 24)
MAIL, CALENDAR = "Mail", "Calendar"


def test_no_wrong_warning_in_two_hundred_drafts():
    scores = [score(given) for given in (cases, fresh_cases, final_cases, last_cases, closing_cases)]
    assert sum(caught for caught, *_ in scores) >= 35 and sum(false for _, _, false, _ in scores) == 0
    assert max(longest for *_, longest in scores) < 0.2


def test_a_whole_number_with_a_comma():
    fact, = second_look.facts("Output 26,400 units", TODAY)
    assert fact.said == "26,400 units" and fact.values == [("unit", 26400)]


class Screens:
    allowed = [MAIL, CALENDAR]

    def __init__(self):
        self.text, self.read_apps, self.now_front = "", [], MAIL

    def front(self):
        return self.now_front

    def read(self, app):
        self.read_apps.append(app)
        if app == MAIL:
            return [("AXStaticText", "To: Omar"), ("AXTextArea", self.text)]
        return [("AXStaticText", line) for line in cases.CALENDAR.splitlines()]


def write(watcher, screens, text, start=100.0):
    watcher.look(start)
    screens.text = text
    watcher.look(start + 1)
    watcher.look(start + 1.5)  # still too soon
    watcher.look(start + 2.1)


def test_it_warns_once_after_a_pause():
    screens, shown = Screens(), []
    watcher = watch.Watcher(screens, shown.append, today=TODAY)
    watcher.look(0)
    screens.text = "Hi Omar, see you at the budget planning on Friday at 4:30 pm."
    watcher.look(1)
    watcher.look(1.5)
    assert shown == [] and CALENDAR not in screens.read_apps  # nothing else is read while you type
    watcher.look(2.1)
    assert [(c.window, c.theirs) for c in shown] == [(CALENDAR, "15:00 – 16:00 Budget planning with Omar")]
    write(watcher, screens, screens.text + " Bye!")
    assert len(shown) == 1


def test_other_apps_are_not_read():
    screens, shown = Screens(), []
    watcher = watch.Watcher(screens, shown.append, today=TODAY)
    screens.now_front = "Notes"
    write(watcher, screens, "Hi Omar, see you at the budget planning on Friday at 4:30 pm.")
    assert screens.read_apps == [] and shown == []


class Brain:
    """Reads the evidence and then reports what it was told to."""

    def __init__(self, *reports):
        self.reports, self.sent = reports, []

    def send(self, text):
        self.sent.append(self.judge.call("read_evidence", {})[0])
        self.answers = [self.judge.call("report_conflict", report) for report in self.reports]

    def next(self, timeout):
        return {"event": "result"}

    def close(self):
        pass


def test_gemini_must_quote_both_sides_exactly():
    draft = "Please refund the fare I paid, ₹8,750."
    right = {"draft_quote": draft, "window": MAIL, "window_quote": "Fare paid ₹7,850"}
    brain = Brain({**right, "window_quote": "Fare paid ₹7,000"}, {**right, "window": CALENDAR}, {**right, "draft_quote": ""}, right)
    judge = brain.judge = watch.Judge(brain)
    shown, screens = [], Screens()
    windows = {MAIL: cases.FLIGHT, CALENDAR: cases.CALENDAR}
    unclear = [c for c in second_look.compare(draft, windows, TODAY) if not c.sure]
    watcher = watch.Watcher(screens, shown.append, judge, TODAY)
    watcher.draft = (MAIL, draft)
    watcher.questions.put((draft, windows, unclear))
    deadline = time.time() + 3
    while not shown and time.time() < deadline:
        time.sleep(0.01)
    assert [wrong for _, wrong in brain.answers] == [True, True, True, False]
    assert [c.theirs for c in shown] == ["Fare paid ₹7,850"]
    assert "Fare paid" in brain.sent[0] and "Dentist" not in brain.sent[0]  # only the lines that matter are sent


def test_an_attachment_that_is_there():
    draft = "Hi, I've attached the signed contract."
    assert [c.kind for c in second_look.compare(draft, {}, TODAY)] == ["attachment"]
    assert second_look.compare(draft, {}, TODAY, around="contract.pdf 212 KB") == []


def test_an_app_that_hangs_is_left_alone_for_a_while(monkeypatch):
    windows, clock = watch.Windows([MAIL, "Preview"]), [1000.0]
    asked = []

    def inspect(app_name, **_):
        asked.append(app_name)
        clock[0] += 9 if app_name == "Preview" else 0.1
        return {"marks": [{"role": "AXStaticText", "title": "Hi", "value": ""}, {"role": "AXTextField", "subrole": "AXSecureTextField", "title": "", "value": "hunter2"}]}
    windows.client.inspect_som = inspect
    monkeypatch.setattr(watch.time, "time", lambda: clock[0])
    monkeypatch.setattr(watch.subprocess, "run", lambda *a, **k: type("Done", (), {"returncode": 0})())
    assert windows.read(MAIL) == [("AXStaticText", "Hi")]  # and never the password
    for _ in range(3):
        windows.read("Preview")
    assert asked == [MAIL, "Preview"]
    clock[0] += 61
    windows.read("Preview")
    assert asked[-1] == "Preview" and len(asked) == 3
    took = [4, 0.1, 4, 4]  # once slow is not stuck, or the very app that is being written in would be left out for a minute
    monkeypatch.setattr(windows.client, "inspect_som", lambda **_: clock.__setitem__(0, clock[0] + took.pop(0)) or {"marks": []})
    for _ in range(5):
        windows.read(MAIL)
    assert not took and MAIL in windows.stuck


def test_the_menu_starts_changes_and_stops_it(monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugin/server"))
    import json
    import types
    import urllib.error
    import urllib.request

    if sys.platform != "darwin":  # these load Apple's libraries
        monkeypatch.setitem(sys.modules, "fast_actuator", types.SimpleNamespace(FastActuator=None))
        monkeypatch.setitem(sys.modules, "structural_grounder", types.SimpleNamespace(StructuralGrounder=None, WindowJail=None))
    import bridge_daemon
    started = []

    class Process:
        ended = False

        def __init__(self, command, **_):
            self.command = command[2:]
            started.append(self)

        def poll(self):
            return 0 if self.ended else None

        def terminate(self):
            self.ended = True

        def wait(self, timeout):
            return 0
    monkeypatch.setattr(bridge_daemon.subprocess, "Popen", Process)
    bridge = bridge_daemon.ChromeBridgeDaemon(host="127.0.0.1", port=0)
    monkeypatch.setattr(bridge, "voice_agent_for", lambda *a, **k: object())
    bridge.start(background=True)
    time.sleep(0.05)

    def ask(given, **headers):
        request = urllib.request.Request(f"http://127.0.0.1:{bridge.port}/api/second-look?{given}", method="POST", headers=headers)
        with urllib.request.urlopen(request, timeout=5) as answer:
            return json.load(answer)
    try:
        assert ask("gemini=0&app=TextEdit&app=Google%20Chrome&app=Terminal") == {"ok": True, "reads": ["TextEdit", "Google Chrome"]}
        assert started[0].command == ["--no-gemini", "TextEdit", "Google Chrome"]
        assert ask("gemini=1&app=TextEdit")["reads"] == ["TextEdit"] and started[0].ended and started[1].command == ["TextEdit"]
        assert ask("gemini=1") == {"ok": True, "reads": []} and started[1].ended and len(started) == 2
        with pytest.raises(urllib.error.HTTPError):  # a web page may not start it
            ask("gemini=1&app=Mail", Origin="https://example.com")
        assert len(started) == 2
        modes = []
        bridge.voice_agent = types.SimpleNamespace(work_in_front=modes.append)
        for visible in (1, 0):
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{bridge.port}/api/work-mode?visible={visible}", method="POST"), timeout=5).close()
        assert modes == [True, False]
    finally:
        bridge.stop()
