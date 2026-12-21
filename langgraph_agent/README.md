# LangGraph agent

A small agent that reaches a goal in a web browser, one checked step at a time. LangGraph runs the steps, and the browser is driven through [this project's MCP server](../README.md).

The model only picks the next step. Code decides whether the step is allowed, runs it, and reads the page again to see whether it worked.

[![Animation: the agent clicks a button that does nothing, notices, tries another, asks a person before booking, then checks the page.](../docs/langgraph/how-it-works.svg)](https://404-geniusnotfound.github.io/computer-use-agent-macos/langgraph/)

**[Open the interactive version](https://404-geniusnotfound.github.io/computer-use-agent-macos/langgraph/)** to go through three runs one step at a time: booking a room, finding a book, and catching a false claim.

## The seven steps

| Node | What it does |
|---|---|
| observe | Opens the page and lists its controls |
| decide | Asks Gemini for one step that must fit a fixed schema |
| approve | Pauses the graph until a person allows a risky click, such as Pay or Send |
| act | Calls the MCP tool |
| verify | Reads the page again; the tool saying "done" is not proof |
| diagnose | Records whether the tool, the step or the claim failed, and allows three tries |
| finish | Accepts "done" only if the quoted proof is on the page |

## What it remembers

After each click, the agent stores what happened in a small knowledge graph: this button opens that page, or this button did nothing. On the next visit, it tells the model what it already knows.

- Facts are RDF, described by an OWL [ontology](src/mac_graph/ontology.ttl) of pages, links, buttons and fields.
- SPARQL finds the routes from a page, including pages several clicks away.
- SHACL rules check every fact before it is saved to `~/.mac-graph/knowledge.ttl`.
- Only facts the verify node saw are stored. Typed text and the query part of addresses are left out.

## Long runs with Temporal

The same agent can run as a [Temporal](https://temporal.io) workflow, for jobs that must survive a crash or wait a long time for a person.

- Trouble such as Chrome not starting is retried up to 3 times, with growing waits.
- A risky click waits up to a day for an answer.
- An approval covers one click on one page. The approved run is tried once only, because repeating it could pay or book twice.

```bash
uv run mac-graph-durable "Book a room" --url https://example.com
```

This starts a local Temporal server for the run, so there is nothing else to install.

## Safety

- Uses 2 of the server's 16 tools, in a separate headless Chrome with an empty profile. It never touches your own browser or mouse.
- Page text is passed to the model as information, not instructions.
- Stops after 3 failed tries in a row or 12 steps.

## Run it

You need macOS, Chrome, [uv](https://docs.astral.sh/uv/) and the Antigravity CLI (`agy`), signed in. There is no API key to set.

```bash
cd langgraph_agent
uv sync --extra dev
uv run mac-graph "Find the price of A Light in the Attic" --url https://books.toscrape.com
```

## Tests

```bash
uv run pytest -m "not live"    # graph rules, no browser
uv run pytest -m live          # real MCP server and Chrome, scripted model
uv run python evals/run.py     # 6 golden cases with real Gemini
```

The golden set covers finding facts, filling a search box, a missing answer, a page that tries to give the agent instructions, a booking that must wait for approval, and a goal that can't be met.

## Limits

- It reads the first 3,000 characters and the first 40 visible controls of a page, and can't scroll yet.
- Approval is decided from words on the button, so an unusual label could be missed.
- Each step takes several seconds, mostly waiting for the model.

## Golden regressions in CI

On changes to this agent or the MCP server, GitHub Actions replays six
scripted decision sequences against the HTML fixtures in fresh Chromium pages.
The graph, page observations, verification and grading are real. Playwright
replaces MCP transport and the scripts replace the model. The expected outcomes
and required evidence in `evals/golden.json` are the baseline. An unexpected
result fails the job. Inspect the Actions summary for changed cases and the
step log for the graph trace. An outage cannot satisfy the impossible case.

From this directory after installing dev dependencies:

```sh
uv run --with playwright==1.66.1 playwright install chromium --only-shell
uv run --with playwright==1.66.1 python evals/ci.py
```

For a model comparison after merge, configure the Actions secret
`GEMINI_API_KEY`, dispatch **langgraph agent** on main and enter a Gemini
API model ID. Repeat with the candidate version and compare the two summaries.
Live inference sends synthetic page observations to the provider and can cost
money. The secret is only passed to the manual step on main. This checks model
choices, including resistance to the injected page instruction, which scripted
decisions cannot measure. Use `evals/run.py` locally for full MCP integration.
