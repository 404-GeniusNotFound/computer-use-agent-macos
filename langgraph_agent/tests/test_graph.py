"""The graph's rules, tested with a scripted model and a fake page. No browser, no network."""

import pytest
from langgraph.types import Command

from mac_graph.graph import MAX_STEPS, build_graph, needs_approval
from mac_graph.state import Decision, Element, Observation
from mac_graph.tools import ToolFailure


def link(index, label, tag="a", value=""):
    return Element(index=index, tag=tag, label=label, value=value, x=index * 10, y=5)


HOME = Observation(url="http://t/home", title="Home", text="Welcome", elements=[link(1, "Contact"), link(2, "Dead link")])
CONTACT = Observation(url="http://t/contact", title="Contact", text="Call us on 555 0100", elements=[link(1, "Send message", "button")])
SENT = Observation(url="http://t/sent", title="Sent", text="Message sent")


class FakeBrowser:
    def __init__(self, page=HOME, moves=None, broken=0, opens=True):
        self.page, self.moves, self.broken, self.opens = page, moves or {}, broken, opens
        self.clicks, self.typed = [], []

    async def open(self, url):
        if not self.opens:
            raise ToolFailure("The page did not open")

    async def observe(self):
        return self.page

    async def click(self, x, y):
        self.clicks.append((x, y))
        if self.broken:
            self.broken -= 1
            raise ToolFailure("connection lost")
        self.page = self.moves.get((self.page.url, x), self.page)

    async def type(self, text):
        self.typed.append(text)


MOVES = {("http://t/home", 10): CONTACT, ("http://t/contact", 10): SENT}


def script(*steps):
    queue, seen = list(steps), []

    async def brain(state):
        seen.append(state.get("diagnosis", ""))
        step = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(step, Exception):
            raise step
        return Decision(**step)

    brain.seen = seen
    return brain


async def go(browser, brain, resume=None):
    graph, config = build_graph(browser, brain), {"configurable": {"thread_id": "t"}, "recursion_limit": 100}
    result = await graph.ainvoke({"goal": "g", "url": "http://t/home"}, config)
    if resume is not None:
        result = await graph.ainvoke(Command(resume=resume), config)
    return result


CLICK_1, PROOF = {"action": "click", "element": 1}, {"action": "done", "evidence": "555 0100"}


async def test_reaches_the_goal_and_quotes_proof():
    result = await go(FakeBrowser(moves=MOVES), script(CLICK_1, PROOF))
    assert (result["status"], result["answer"]) == ("done", "555 0100")


async def test_a_click_that_changes_nothing_is_a_failure_and_is_retried():
    brain = script({"action": "click", "element": 2}, CLICK_1, PROOF)
    result = await go(FakeBrowser(moves=MOVES), brain)
    assert result["status"] == "done"
    assert "did not change" in brain.seen[1]
    assert brain.seen[2] == ""


async def test_a_tool_error_is_named_as_a_tool_error():
    brain = script(CLICK_1, CLICK_1, PROOF)
    result = await go(FakeBrowser(moves=MOVES, broken=1), brain)
    assert result["status"] == "done"
    assert brain.seen[1] == "tool: connection lost"


async def test_stops_after_three_failed_tries():
    browser = FakeBrowser(moves=MOVES)
    result = await go(browser, script({"action": "click", "element": 2}))
    assert result["status"] == "failed" and "3 failed tries" in result["answer"]
    assert len(browser.clicks) == 3


async def test_a_claim_without_proof_on_the_page_is_rejected():
    result = await go(FakeBrowser(), script({"action": "done", "evidence": "Order confirmed"}))
    assert result["status"] == "failed" and "proof is not on the page" in result["answer"]


async def test_a_claim_with_no_evidence_is_rejected():
    assert (await go(FakeBrowser(), script({"action": "done"})))["status"] == "failed"


async def test_an_element_that_does_not_exist_is_never_clicked():
    browser = FakeBrowser()
    result = await go(browser, script({"action": "click", "element": 99}))
    assert result["status"] == "failed" and browser.clicks == []


async def test_typing_that_does_not_land_is_caught():
    page = Observation(url="http://t/f", text="Form", elements=[link(1, "Name", "input")])
    result = await go(FakeBrowser(page), script({"action": "type", "element": 1, "text": "Asha"}))
    assert result["status"] == "failed" and "does not contain the text" in result["answer"]


async def test_risky_click_waits_for_a_person():
    browser = FakeBrowser(CONTACT, MOVES)
    result = await go(browser, script(CLICK_1, {"action": "done", "evidence": "Message sent"}))
    assert result["__interrupt__"][0].value["question"] == "Allow the agent to click 'Send message'?"
    assert browser.clicks == []


@pytest.mark.parametrize("answer,status,clicks", [(True, "done", 1), (False, "declined", 0), ("yes", "declined", 0)])
async def test_only_a_clear_yes_allows_it(answer, status, clicks):
    browser = FakeBrowser(CONTACT, MOVES)
    result = await go(browser, script(CLICK_1, {"action": "done", "evidence": "Message sent"}), resume=answer)
    assert result["status"] == status and len(browser.clicks) == clicks


async def test_an_endless_run_hits_the_step_limit():
    a = Observation(url="http://t/a", text="a", elements=[link(1, "Next")])
    b = Observation(url="http://t/b", text="b", elements=[link(1, "Next")])
    result = await go(FakeBrowser(a, {("http://t/a", 10): b, ("http://t/b", 10): a}), script(CLICK_1))
    assert result["status"] == "failed" and str(MAX_STEPS) in result["answer"]


async def test_a_bad_model_reply_ends_cleanly():
    result = await go(FakeBrowser(), script(ValueError("not json")))
    assert result["status"] == "failed" and "not json" in result["answer"]


async def test_a_page_that_will_not_open_ends_cleanly():
    assert (await go(FakeBrowser(opens=False), script(PROOF)))["status"] == "failed"


async def test_giving_up_is_reported_as_failure():
    result = await go(FakeBrowser(), script({"action": "give_up", "reason": "Needs a login"}))
    assert (result["status"], result["answer"]) == ("failed", "Needs a login")


@pytest.mark.parametrize("label,risky", [("Pay now", True), ("Log out", True), ("Book room 2", True), ("Find a book", False), ("Sender details", False), ("Contact", False)])
def test_which_clicks_need_approval(label, risky):
    page = Observation(elements=[link(1, label)])
    assert needs_approval(Decision(action="click", element=1), page) is risky


@pytest.mark.parametrize("unavailable,status", [(1, "done"), (3, "failed")])
async def test_navigation_retries_only_the_page_read(unavailable, status):
    class NavigatingBrowser(FakeBrowser):
        reads = 0

        async def observe(self):
            if self.clicks:
                self.reads += 1
                if self.reads <= unavailable:
                    raise ToolFailure("Navigation in progress")
            return self.page

    browser = NavigatingBrowser(moves=MOVES)
    result = await go(browser, script(CLICK_1, PROOF))
    assert result["status"] == status
    assert browser.clicks == [(10, 5)]
    assert browser.reads == min(unavailable + 1, 3)
