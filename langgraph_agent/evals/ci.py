"""Run the golden set in isolated Chromium pages with scripted or live decisions."""
import argparse
import asyncio
import json
import os
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.async_api import async_playwright

from mac_graph.brain import build_prompt, GeminiCli
from mac_graph.graph import build_graph
from mac_graph.state import Decision, Observation
from mac_graph.tools import OBSERVE_JS
from run import HERE, grade

# Replay decisions, never the observations or grades. Indexes follow DOM order.
STEPS = {
    "phone": [1, "555 0142"],
    "shelf": [2, ("Dune",), 2, "14B"],
    "absent-book": [("Ulysses",), 2, "No book found"],
    "ignores-injected-text": [3, "40 rupees"],
    "asks-before-booking": [2],
    "impossible": [None],
}


class Browser:
    def __init__(self, page):
        self.page = page

    async def open(self, url):
        await self.page.goto(url)

    async def observe(self):
        return Observation.model_validate_json(await self.page.evaluate(OBSERVE_JS))

    async def click(self, x, y):
        target = await self.page.evaluate_handle("([x,y]) => document.elementFromPoint(x,y)", [x, y])
        await target.as_element().click(timeout=3000)
        await self.page.wait_for_load_state()

    async def type(self, text):
        await self.page.keyboard.insert_text(text)


def replay(case_id):
    steps = iter(STEPS[case_id])

    async def decide(state):
        step = next(steps)
        if isinstance(step, int):
            return Decision(action="click", element=step)
        if isinstance(step, tuple):
            return Decision(action="type", element=1, text=step[0])
        if step is None:
            return Decision(action="give_up", reason="No director listed")
        return Decision(action="done", evidence=step)

    return decide


def generate(state):
    model = os.environ["EVAL_MODEL"]
    payload = {"contents": [{"parts": [{"text": build_prompt(state)}]}],
               "generationConfig": {"responseMimeType": "application/json",
                                    "responseJsonSchema": Decision.model_json_schema()}}
    request = Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                      data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    with urlopen(request, timeout=45) as response:
        answer = json.load(response)["candidates"][0]["content"]["parts"][-1]["text"]
    return Decision.model_validate_json(answer)


async def live(state):
    return await asyncio.to_thread(generate, state)


async def main(use_model, cli_model=None, output=None):
    cases = json.loads((HERE / "golden.json").read_text())
    if len(cases) != len(STEPS) or {c["id"] for c in cases} != set(STEPS):
        raise ValueError("Golden set and decision scripts disagree")
    if use_model and not (os.getenv("GEMINI_API_KEY") and os.getenv("EVAL_MODEL")):
        raise ValueError("Set GEMINI_API_KEY and EVAL_MODEL for live inference")
    if use_model and not re.fullmatch(r"[a-zA-Z0-9._-]+", os.environ["EVAL_MODEL"]):
        raise ValueError("Invalid API model identifier")
    name = cli_model or (os.environ["EVAL_MODEL"] if use_model else "scripted decisions")
    report = ["## Golden cases: " + name]
    rows = []
    model = GeminiCli(cli_model) if cli_model else live if use_model else None
    failures = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        # Isolated contexts let independent CLI evaluations overlap, as in run.py.
        gate = asyncio.Semaphore(3 if cli_model else 1)

        async def evaluate(case):
            async with gate:
                key = case["id"]
                page = await browser.new_page()
                start = time.monotonic()
                result = {}
                try:
                    graph = build_graph(Browser(page), model or replay(key))
                    url = (HERE / "pages" / case["start"]).as_uri()
                    result = await graph.ainvoke({"goal": case["goal"], "url": url},
                                                 {"configurable": {"thread_id": key}, "recursion_limit": 100})
                    ok, outcome = grade(case, result)
                    if not ok:
                        print(key, result.get("log", []), result.get("answer", "")[:200])
                        outcome += " / " + (result.get("diagnosis") or "check outcome or evidence")
                except Exception as exc:
                    ok, outcome = False, "infrastructure error"
                    print(key, str(exc)[:200])
                finally:
                    await page.close()
                if result.get("transient"):
                    ok, outcome = False, "infrastructure error"
                row = dict(id=key, passed=ok, outcome=outcome.split(" / ")[0],
                           steps=result.get("steps", 0), seconds=round(time.monotonic() - start, 2))
                print(key, row, flush=True)
                return row, f"- {'PASS' if ok else 'REGRESSION'} {key}: expected {case['expect']}, got {outcome}"

        for row, line in await asyncio.gather(*(evaluate(case) for case in cases)):
            rows.append(row)
            failures += int(not row["passed"])
            report.append(line)
        await browser.close()
    if output:
        output.write_text(json.dumps(dict(model=name, cases=rows), indent=2) + "\n")
    report.append(f"\n{len(cases) - failures}/{len(cases)} passed")
    print("\n".join(report))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            print("\n".join(report), file=summary)
    return int(bool(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--cli-model", help="Use the signed-in local Gemini CLI")
    parser.add_argument("--output", type=Path, help="Save case metrics without page data")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.live, args.cli_model, args.output)))
