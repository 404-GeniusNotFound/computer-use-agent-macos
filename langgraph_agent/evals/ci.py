"""Run the golden set in isolated Chromium pages with scripted or live decisions."""
import argparse
import asyncio
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.async_api import async_playwright

from mac_graph.brain import build_prompt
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


async def main(use_model):
    cases = json.loads((HERE / "golden.json").read_text())
    if len(cases) != len(STEPS) or {c["id"] for c in cases} != set(STEPS):
        raise ValueError("Golden set and decision scripts disagree")
    if use_model and not (os.getenv("GEMINI_API_KEY") and os.getenv("EVAL_MODEL")):
        raise ValueError("Set GEMINI_API_KEY and EVAL_MODEL for live inference")
    report = ["## Golden cases: " + (os.environ["EVAL_MODEL"] if use_model else "scripted decisions")]
    failures = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for case in cases:
            key = case["id"]
            page = await browser.new_page()
            try:
                graph = build_graph(Browser(page), live if use_model else replay(key))
                url = (HERE / "pages" / case["start"]).as_uri()
                result = await graph.ainvoke({"goal": case["goal"], "url": url},
                                             {"configurable": {"thread_id": key}, "recursion_limit": 100})
                ok, outcome = grade(case, result)
                if not ok:
                    print(key, result.get("log", []), result.get("answer", "")[:200])
                    outcome += " / " + (result.get("diagnosis") or "check outcome or evidence")
            except Exception as exc:
                ok, outcome = False, type(exc).__name__
                print(key, str(exc)[:200])
            finally:
                await page.close()
            failures += int(not ok)
            report.append(f"- {'PASS' if ok else 'REGRESSION'} {key}: expected {case['expect']}, got {outcome}")
        await browser.close()
    report.append(f"\n{len(cases) - failures}/{len(cases)} passed")
    print("\n".join(report))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            print("\n".join(report), file=summary)
    return int(bool(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    raise SystemExit(asyncio.run(main(parser.parse_args().live)))
