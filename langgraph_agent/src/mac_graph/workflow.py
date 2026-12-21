"""Runs the agent as a Temporal workflow, so a run survives crashes and long waits for approval.

- Trouble such as Chrome not starting is retried with growing waits.
- A risky click pauses the workflow, for up to a day, until a person answers.
- After approval the run is tried once only. Retrying could pay or book twice.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Awaitable, Callable

from temporalio import activity, workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from langgraph.types import Command

    from .brain import GeminiCli
    from .graph import build_graph
    from .knowledge import SiteKnowledge
    from .tools import mcp_browser


@dataclass
class Task:
    goal: str
    url: str


@dataclass
class Approval:
    """One click, on one page. It covers nothing else."""

    question: str
    page: str


@dataclass
class Outcome:
    status: str  # done, failed, declined, expired or needs_approval
    answer: str = ""
    approval: Approval | None = None
    transient: bool = False


Runner = Callable[[Task, Approval | None], Awaitable[Outcome]]


async def drive(graph, task: Task, approved: Approval | None) -> Outcome:
    """Run the graph once, using the approval at most one time."""
    config = {"configurable": {"thread_id": "run"}, "recursion_limit": 100}
    result = await graph.ainvoke({"goal": task.goal, "url": task.url}, config)
    used = False
    while result.get("__interrupt__"):
        asked = Approval(**result["__interrupt__"][0].value)
        if used:
            return Outcome("failed", f"Stopped: a second approval is needed ({asked.question}). Start a new run for it.")
        if asked != approved:
            return Outcome("needs_approval", approval=asked)
        used = True
        result = await graph.ainvoke(Command(resume=True), config)
    # Once an approved click has gone through, nothing is safe to repeat.
    return Outcome(result["status"], result.get("answer", ""), transient=bool(result.get("transient")) and not used)


async def run_in_chrome(task: Task, approved: Approval | None) -> Outcome:
    knowledge = SiteKnowledge(Path.home() / ".mac-graph/knowledge.ttl")
    async with mcp_browser() as browser:
        outcome = await drive(build_graph(browser, GeminiCli(), knowledge=knowledge), task, approved)
    knowledge.save()
    return outcome


class Activities:
    def __init__(self, runner: Runner = run_in_chrome):
        self.runner = runner

    @activity.defn
    async def run_agent(self, task: Task, approved: Approval | None) -> Outcome:
        outcome = await self.runner(task, approved)
        if outcome.transient:
            raise ApplicationError(outcome.answer, type="Transient")
        return outcome


@workflow.defn
class AgentWorkflow:
    def __init__(self) -> None:
        self._waiting_for: Approval | None = None
        self._answer: bool | None = None

    @workflow.query
    def waiting_for(self) -> Approval | None:
        return self._waiting_for

    @workflow.signal
    def answer(self, allowed: bool) -> None:
        # Only a real True, and only while a question is open.
        if self._waiting_for is not None and self._answer is None:
            self._answer = allowed is True

    async def _run(self, task: Task, approved: Approval | None, attempts: int) -> Outcome:
        return await workflow.execute_activity_method(
            Activities.run_agent, args=[task, approved], start_to_close_timeout=timedelta(minutes=10),
            retry_policy=RetryPolicy(initial_interval=timedelta(seconds=2), backoff_coefficient=2, maximum_attempts=attempts))

    @workflow.run
    async def run(self, task: Task) -> Outcome:
        first = await self._run(task, None, attempts=3)
        if first.status != "needs_approval":
            return first
        self._waiting_for = first.approval
        try:
            await workflow.wait_condition(lambda: self._answer is not None, timeout=timedelta(days=1))
        except asyncio.TimeoutError:
            return Outcome("expired", "Nobody answered within a day, so nothing was clicked.")
        finally:
            self._waiting_for = None
        if not self._answer:
            return Outcome("declined", "You declined. Nothing was clicked.")
        second = await self._run(task, first.approval, attempts=1)
        if second.status == "needs_approval":
            return Outcome("failed", "The page asked for something different this time, so nothing was approved.")
        return second
