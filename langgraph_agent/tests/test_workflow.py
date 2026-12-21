"""The real workflow on Temporal's test server, which skips ahead through waits. The browser is fake."""

import asyncio
import uuid

import pytest
import pytest_asyncio
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from mac_graph.graph import build_graph
from mac_graph.workflow import Activities, AgentWorkflow, Approval, Outcome, Task, drive

from test_graph import CLICK_1, CONTACT, MOVES, SENT, FakeBrowser, link, script

ASK = Approval("Allow the agent to click 'Pay'?", "http://t/pay")
WANTS = Outcome("needs_approval", approval=ASK)


@pytest_asyncio.fixture
async def env():
    async with await WorkflowEnvironment.start_time_skipping() as e:
        yield e


class Runs:
    def __init__(self, *outcomes):
        self.outcomes, self.approvals = list(outcomes), []

    async def __call__(self, task, approved):
        self.approvals.append(approved)
        return self.outcomes.pop(0)


async def play(env, runs, answer=None):
    queue = str(uuid.uuid4())
    async with Worker(env.client, task_queue=queue, workflows=[AgentWorkflow], activities=[Activities(runs).run_agent]):
        handle = await env.client.start_workflow(AgentWorkflow.run, Task("g", "u"), id=queue, task_queue=queue)
        if answer is not None:
            while not await handle.query(AgentWorkflow.waiting_for):
                await asyncio.sleep(0.05)
            await handle.signal(AgentWorkflow.answer, answer)
        return await handle.result()


async def test_retries_trouble_then_succeeds(env):
    bad = Outcome("failed", "Chrome did not start", transient=True)
    runs = Runs(bad, bad, Outcome("done", "ok"))
    assert (await play(env, runs)).status == "done"
    assert len(runs.approvals) == 3


async def test_a_real_failure_is_not_retried(env):
    runs = Runs(Outcome("failed", "No such page"))
    assert (await play(env, runs)).answer == "No such page"


async def test_approval_is_passed_on_for_that_click_only(env):
    runs = Runs(WANTS, Outcome("done", "Paid"))
    assert (await play(env, runs, answer=True)).status == "done"
    assert runs.approvals == [None, ASK]


async def test_no_means_nothing_runs_again(env):
    runs = Runs(WANTS)
    assert (await play(env, runs, answer=False)).status == "declined"
    assert len(runs.approvals) == 1


async def test_silence_for_a_day_expires(env):
    assert (await play(env, Runs(WANTS))).status == "expired"


async def test_an_approved_run_is_never_repeated(env):
    runs = Runs(WANTS, Outcome("failed", "lost connection", transient=True), Outcome("done"))
    with pytest.raises(WorkflowFailureError):
        await play(env, runs, answer=True)
    assert len(runs.approvals) == 2


PAGE = Approval("Allow the agent to click 'Send message'?", CONTACT.url)


async def test_approval_for_another_page_does_not_count():
    browser = FakeBrowser(CONTACT, MOVES)
    outcome = await drive(build_graph(browser, script(CLICK_1)), Task("g", CONTACT.url),
                          Approval(PAGE.question, "http://t/other"))
    assert outcome.status == "needs_approval" and browser.clicks == []


async def test_one_approval_covers_one_click():
    again = SENT.model_copy(update={"elements": [link(1, "Send message", "button")]})
    browser = FakeBrowser(CONTACT, {(CONTACT.url, 10): again})
    outcome = await drive(build_graph(browser, script(CLICK_1)), Task("g", CONTACT.url), PAGE)
    assert outcome.status == "failed" and len(browser.clicks) == 1
