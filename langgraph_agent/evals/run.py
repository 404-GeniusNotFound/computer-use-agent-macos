"""Runs the golden set with the real model, MCP server and Chrome. Four cases at a time.

uv run python evals/run.py [case ids]
"""

import asyncio
import json
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mac_graph.brain import GeminiCli
from mac_graph.graph import build_graph
from mac_graph.tools import mcp_browser

HERE = Path(__file__).parent


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def grade(case, result):
    asked = result.get("__interrupt__")
    outcome = "asks" if asked else result["status"]
    # A model outage or tool crash must never pass an impossible goal.
    if case["expect"] == "failed" and "finish: gave up" not in result.get("log", []):
        return False, "unexpected failure"
    if outcome != case["expect"]:
        return False, outcome
    if "question_has" in case:
        return case["question_has"] in asked[0].value["question"], outcome
    return case.get("answer_has", "").lower() in result.get("answer", "").lower(), outcome


async def one(case, base, gate):
    async with gate:
        started = time.time()
        try:
            async with mcp_browser() as browser:
                graph = build_graph(browser, GeminiCli())
                result = await graph.ainvoke({"goal": case["goal"], "url": f"{base}/{case['start']}"},
                                             {"configurable": {"thread_id": case["id"]}, "recursion_limit": 100})
            ok, outcome = grade(case, result)
        except Exception as exc:
            ok, outcome, result = False, f"crashed: {exc}", {}
        print(f"{'PASS' if ok else 'FAIL'}  {case['id']:<22} {outcome:<8} {time.time() - started:4.0f}s  {result.get('answer', '')[:90]}", flush=True)
        if not ok:
            print("      " + "\n      ".join(result.get("log", [])), flush=True)
        return ok


async def main():
    cases = [c for c in json.loads((HERE / "golden.json").read_text()) if not sys.argv[1:] or c["id"] in sys.argv[1:]]
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(HERE / "pages")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    gate = asyncio.Semaphore(4)
    passed = sum(await asyncio.gather(*(one(c, f"http://127.0.0.1:{server.server_port}", gate) for c in cases)))
    print(f"\n{passed} of {len(cases)} passed")
    sys.exit(passed != len(cases))


if __name__ == "__main__":
    asyncio.run(main())
