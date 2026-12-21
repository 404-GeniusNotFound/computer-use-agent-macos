"""The agent as a graph.

    observe -> decide -> (approve) -> act -> verify -> decide ...
                  |                             |
                finish                      diagnose -> decide (retry) or stop

The model only chooses the next step. Code decides whether it is allowed,
runs it, and checks the page to see whether it worked.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any, Awaitable, Callable

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .knowledge import SiteKnowledge
from .state import AgentState, Decision, Observation
from .tools import Browser, ToolFailure

Brain = Callable[[AgentState], Awaitable[Decision]]

# The only project types a saved run may be rebuilt from.
SAFE_TYPES = JsonPlusSerializer(allowed_msgpack_modules=[("mac_graph.state", name) for name in ("Observation", "Decision", "Element")])

MAX_ATTEMPTS = 3
MAX_STEPS = 12
# "book" counts only as the first word: "Book room 2" is an action, "Find a book" is not.
RISKY = re.compile(r"^\s*book\b|\b(submit|send|pay|buy|order|delete|remove|confirm|publish|post|transfer|sign ?out|log ?out)\b", re.I)


def needs_approval(decision: Decision, seen: Observation) -> bool:
    target = seen.element(decision.element)
    return decision.action == "click" and bool(target and RISKY.search(target.label))


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def build_graph(browser: Browser, brain: Brain, checkpointer: Any | None = None, knowledge: SiteKnowledge | None = None):
    memory = knowledge or SiteKnowledge()

    async def observe(state: AgentState) -> dict:
        try:
            await browser.open(state["url"])
            seen = await browser.observe()
        except ToolFailure as exc:
            return {"status": "failed", "transient": True, "answer": str(exc), "log": [f"observe: failed, {exc}"]}
        return {"observation": seen, "status": "running", "attempts": 0, "steps": 0, "diagnosis": "",
                "known": memory.recall(seen), "transient": False,
                "log": [f"observe: {seen.title or seen.url}, {len(seen.elements)} controls"]}

    async def decide(state: AgentState) -> dict:
        if state["steps"] >= MAX_STEPS:
            return {"status": "failed", "answer": f"Stopped after {MAX_STEPS} steps.", "log": ["decide: step limit reached"]}
        try:
            choice = await brain(state)
        except Exception as exc:  # a bad model reply must not crash the run
            return {"status": "failed", "transient": True, "answer": f"The model did not give a usable step: {exc}", "log": ["decide: no usable reply"]}
        step = f"decide: {choice.action}"
        if choice.element is not None:
            step += f" {choice.element}"
        if choice.text:
            step += f" {choice.text!r}"
        return {"decision": choice, "steps": state["steps"] + 1, "log": [step]}

    async def approve(state: AgentState) -> dict:
        target = state["observation"].element(state["decision"].element)
        ok = interrupt({"question": f"Allow the agent to click '{target.label}'?", "page": state["observation"].url})
        if ok is True:
            return {"log": [f"approve: '{target.label}' allowed"]}
        return {"status": "declined", "answer": f"You declined '{target.label}'.", "log": [f"approve: '{target.label}' declined"]}

    async def act(state: AgentState) -> dict:
        choice, seen = state["decision"], state["observation"]
        target = seen.element(choice.element)
        if target is None:
            return {"before": seen, "tool_error": f"There is no element {choice.element} on this page."}
        try:
            await browser.click(target.x, target.y)
            if choice.action == "type":
                await browser.type(choice.text)
        except ToolFailure as exc:
            return {"before": seen, "tool_error": str(exc)}
        return {"before": seen, "tool_error": "", "log": [f"act: {choice.action} on '{target.label}'"]}

    async def verify(state: AgentState) -> dict:
        """Read the page again. The tool saying it worked is not proof."""
        before, choice = state["before"], state["decision"]
        # Navigation can destroy the old JS context. Retry the read only.
        for attempt in range(3):
            try:
                after = await browser.observe()
                break
            except ToolFailure as exc:
                if attempt == 2:
                    return {"status": "failed", "diagnosis": f"tool: {exc}",
                            "answer": "Could not verify the action. Stopped without repeating it.",
                            "log": ["verify: page unavailable after three reads"]}
                await asyncio.sleep(0.2 * (attempt + 1))
        if state["tool_error"]:
            problem = f"tool: {state['tool_error']}"
        elif choice.action == "type":
            target = before.element(choice.element)
            now = next((e for e in after.elements if e.label == target.label and e.tag == target.tag), None)
            problem = "" if now and choice.text in now.value else f"no effect: '{target.label}' does not contain the text"
        else:
            changed = (after.url, after.text, after.elements) != (before.url, before.text, before.elements)
            problem = "" if changed else "no effect: the page did not change after the click"
        used = before.element(choice.element)
        if used and choice.action == "click" and not state["tool_error"]:
            memory.learn(before, used, after)
        if problem:
            return {"observation": after, "known": memory.recall(after), "diagnosis": problem, "log": [f"verify: failed, {problem}"]}
        return {"observation": after, "known": memory.recall(after), "diagnosis": "", "attempts": 0, "log": ["verify: passed"]}

    async def diagnose(state: AgentState) -> dict:
        tries = state["attempts"] + 1
        if tries >= MAX_ATTEMPTS:
            return {"attempts": tries, "status": "failed", "answer": f"Stopped after {tries} failed tries. {state['diagnosis']}",
                    "log": ["diagnose: out of tries"]}
        return {"attempts": tries, "log": [f"diagnose: try {tries + 1} of {MAX_ATTEMPTS}"]}

    async def finish(state: AgentState) -> dict:
        choice, seen = state["decision"], state["observation"]
        if choice.action == "give_up":
            return {"status": "failed", "answer": choice.reason or "The agent gave up.", "log": ["finish: gave up"]}
        proof = _norm(choice.evidence)
        if proof and proof in _norm(seen.text):
            return {"status": "done", "answer": choice.evidence, "log": [f"finish: proof found, '{choice.evidence}'"]}
        return {"diagnosis": "claim: said the goal was done, but the quoted proof is not on the page",
                "log": ["finish: rejected, no proof on the page"]}

    def running(state: AgentState) -> bool:
        return state.get("status") == "running"

    def after_decide(state: AgentState) -> str:
        if not running(state):
            return END
        if state["decision"].action in ("done", "give_up"):
            return "finish"
        return "approve" if needs_approval(state["decision"], state["observation"]) else "act"

    graph = StateGraph(AgentState)
    for name, node in {"observe": observe, "decide": decide, "approve": approve, "act": act,
                       "verify": verify, "diagnose": diagnose, "finish": finish}.items():
        graph.add_node(name, node)
    graph.add_edge(START, "observe")
    graph.add_conditional_edges("observe", lambda s: "decide" if running(s) else END, ["decide", END])
    graph.add_conditional_edges("decide", after_decide, ["approve", "act", "finish", END])
    graph.add_conditional_edges("approve", lambda s: "act" if running(s) else END, ["act", END])
    graph.add_edge("act", "verify")
    graph.add_conditional_edges("verify", lambda s: END if not running(s) else (
        "diagnose" if s["diagnosis"] else "decide"), ["diagnose", "decide", END])
    graph.add_conditional_edges("diagnose", lambda s: "decide" if running(s) else END, ["decide", END])
    graph.add_conditional_edges("finish", lambda s: "diagnose" if running(s) else END, ["diagnose", END])
    return graph.compile(checkpointer=checkpointer or InMemorySaver(serde=SAFE_TYPES))
