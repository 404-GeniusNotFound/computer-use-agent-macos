"""Version 2 of the graph: Antigravity does the whole task, and the graph decides what happens around it.

    work -> judge -> work (try again) or stop

Version 1 (graph.py) asks Gemini for one step at a time and runs the loop itself. Google's terms do not allow
using the Antigravity CLI that way. They do allow another program to hand it a whole task, which is what "work" does.
The checks on each step, and the questions before risky ones, are in src/agent/agent_v2.py.

    mac-graph-v2 "Find the price of A Light in the Attic on books.toscrape.com"
"""

from __future__ import annotations

import asyncio
import operator
import sys
from pathlib import Path
from typing import Annotated, Any, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

MAX_TRIES = 2


class Worker(Protocol):
    acted: int

    def run(self, request: str) -> tuple[bool, str]: ...


class TaskState(TypedDict, total=False):
    goal: str
    tries: int
    acted: int
    crashed: bool
    status: str
    answer: str
    log: Annotated[list[str], operator.add]


def build_supervisor(worker: Worker, checkpointer: Any | None = None):
    async def work(state: TaskState) -> dict:
        tries = state.get("tries", 0) + 1
        try:
            worked, message = await asyncio.to_thread(worker.run, state["goal"])
            crashed = False
        except Exception as exc:  # Antigravity stopped, or was stopped
            worked, message, crashed = False, str(exc), getattr(exc, "retry", True)  # not when signed out or out of quota
        return {"tries": tries, "acted": worker.acted, "crashed": crashed, "status": "done" if worked else "failed", "answer": message,
                "log": [f"work: try {tries}, {worker.acted} steps, {message}"]}

    def judge(state: TaskState) -> str:
        """Try again only after a crash that came before the first step. Repeating a step could send or pay twice."""
        return "work" if state["crashed"] and state["acted"] == 0 and state["tries"] < MAX_TRIES else END

    graph = StateGraph(TaskState)
    graph.add_node("work", work)
    graph.add_edge(START, "work")
    graph.add_conditional_edges("work", judge, ["work", END])
    return graph.compile(checkpointer=checkpointer)


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src/agent"))
    from agent_v2 import AgentV2

    if not sys.argv[1:]:
        sys.exit(__doc__)
    agent = AgentV2(say=lambda text: None, ask=lambda question: agent.answer(input(f"{question} ")))
    try:
        final = asyncio.run(build_supervisor(agent).ainvoke({"goal": " ".join(sys.argv[1:])}))
    finally:
        agent.close()
    print(f"{final['status'].upper()}: {final['answer']}")
    sys.exit(0 if final["status"] == "done" else 1)


if __name__ == "__main__":
    main()
