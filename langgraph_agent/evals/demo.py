"""Terminal demo using the real MCP server and a fresh headless Chrome profile."""
import argparse
import asyncio
import json
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from mac_graph.brain import GeminiCli
from mac_graph.graph import build_graph
from mac_graph.state import Decision
from mac_graph.tools import DEFAULT_SERVER, mcp_browser
from run import HERE, Quiet, grade

CASES = {c["id"]: c for c in json.loads((HERE / "golden.json").read_text())}


def scripted(key):
    # Pick controls by label. Page content, evidence and approval still go through the graph.
    moves = iter({"shelf": [("click", "Find a book"), ("type", "Title"), ("click", "Search")],
                  "asks-before-booking": [("click", "Show price"), ("click", "Book room 2")]}[key])

    async def choose(state):
        seen = state["observation"]
        move = next(moves, None)
        if move is None:
            line = next(line for line in seen.text.splitlines() if "shelf" in line.lower())
            return Decision(action="done", evidence=line)
        action, label = move
        target = next(e for e in seen.elements if e.label == label)
        return Decision(action=action, element=target.index, text="Dune" if action == "type" else "")

    return choose


async def show(case, base, use_model):
    print(f"\nGoal: {case['goal']}")
    config = {"configurable": {"thread_id": case["id"]}, "recursion_limit": 100}
    async with mcp_browser(server=DEFAULT_SERVER) as browser:
        graph = build_graph(browser, GeminiCli() if use_model else scripted(case["id"]))
        task = {"goal": case["goal"], "url": base + case["start"]}
        async for update in graph.astream(task, config, stream_mode="updates"):
            for change in update.values():
                if isinstance(change, dict):
                    for line in change.get("log", []):
                        print("  " + line, flush=True)
        snapshot = await graph.aget_state(config)
        result = dict(snapshot.values, __interrupt__=snapshot.interrupts)
        ok, outcome = grade(case, result)
        if snapshot.interrupts:
            print("  Approval requested:", snapshot.interrupts[0].value["question"])
            print("  Stopped before booking.")
            ok = ok and "booked for you" not in (await browser.observe()).text
        else:
            print("  Answer:", result.get("answer", outcome))
        print("PASS" if ok else "FAIL")
        return ok


async def main(live):
    print("Local library demo | LangGraph + MCP + headless Chrome")
    print("Live Gemini decisions" if live else "Scripted decisions | no model calls")
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(HERE / "pages"))) as site:
        threading.Thread(target=site.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{site.server_port}/"
            keys = ["phone"] if live else ["shelf", "asks-before-booking"]
            results = [await show(CASES[key], base, live) for key in keys]
            return int(not all(results))
        finally:
            site.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Use your signed-in Gemini CLI for the phone task")
    raise SystemExit(asyncio.run(main(parser.parse_args().live)))
