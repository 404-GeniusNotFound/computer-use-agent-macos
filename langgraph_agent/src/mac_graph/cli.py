"""mac-graph "Open the contact page" --url https://example.com"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from langgraph.types import Command

from .brain import GeminiCli
from .graph import build_graph
from .knowledge import SiteKnowledge
from .tools import mcp_browser


async def run(goal: str, url: str, model: str | None, server: Path | None) -> int:
    knowledge = SiteKnowledge(Path.home() / ".mac-graph/knowledge.ttl")
    async with mcp_browser(server) as browser:
        graph = build_graph(browser, GeminiCli(model), knowledge=knowledge)
        config = {"configurable": {"thread_id": "cli"}, "recursion_limit": 100}
        step: object = {"goal": goal, "url": url}
        while True:
            async for update in graph.astream(step, config, stream_mode="updates"):
                for change in update.values():
                    if isinstance(change, dict):
                        for line in change.get("log", []):
                            print("  " + line)
            snapshot = await graph.aget_state(config)
            if not snapshot.interrupts:
                break
            question = snapshot.interrupts[0].value["question"]
            answer = await asyncio.to_thread(input, f"{question} [y/N] ")
            step = Command(resume=answer.strip().lower() in ("y", "yes"))
        knowledge.save()
        final = snapshot.values
        print(f"\n{final['status'].upper()}: {final.get('answer', '')}")
        return 0 if final["status"] == "done" else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="A LangGraph agent that uses a browser through MCP tools.")
    parser.add_argument("goal")
    parser.add_argument("--url", required=True, help="Page to start on")
    parser.add_argument("--model", help="Gemini model name, as listed by 'agy models'")
    parser.add_argument("--server", type=Path, help="Path to the MCP server.py")
    args = parser.parse_args()
    sys.exit(asyncio.run(run(args.goal, args.url, args.model, args.server)))


if __name__ == "__main__":
    main()
