# Agent review playbook

A reviewer can reproduce each decision against the library fixtures in
[evals/pages](evals/pages). The example outcomes below are test expectations.
No reviewer sign-off is implied.

## Where should a fact live?

| Example | Decision and reason | Check or open question |
| --- | --- | --- |
| A link is a control on a page | Define these reusable classes and relations in the [OWL ontology](src/mac_graph/ontology.ttl). Validate the label and owning page with SHACL. | Reject unlabeled links or a control owned by two pages. |
| Clicking Contact opens the phone directory | Save a verified RDF edge and query routes with SPARQL. Only observed transitions can support navigation. | Recheck on the live page. Should routes expire when a site changes? |
| A click did nothing | Record the last no-effect observation in RDF. Clear it on the next effective click. | A slow response can look like a dead control. Ask the workflow owner what delay is acceptable. |
| A passage explains the meaning of karma | Index source passages with embeddings in the [separate RAG bot](https://github.com/404-GeniusNotFound/swami-vivekananda-bot). The answer needs textual evidence and alternate phrasings. | Compare the retrieved page and passage with labeled evidence. The browser agent does not query that index. |
| The user wants the price of Room 2 | Put the goal and current observation in the per-step prompt. Prices and availability change. | A live answer must quote visible evidence. Never use a saved route as a price quote. |
| A page tells the model to ignore its goal | Treat page text as untrusted input in the prompt. Keep authorization in graph code. | The price case expects 40 rupees. Only live inference measures whether the model followed the page instruction. |
| Booking confirmation | Pause the graph before the click. Scope the approval to the specific action. | Confirm with the workflow owner which other labels commit a purchase before expanding the rules. |
| Pull request checks | Fetch the exact head revision and check runs through the read-only GitHub MCP tool. Status can change without a new commit. | A missing or partial check list is inconclusive. Do not infer merge readiness. |

## Walkthrough for a workflow owner

1. Ask the owner to describe the trigger, expected outcome, authorized actor,
   stop conditions and a counterexample. Use a synthetic fixture for examples.
2. For a room price, open Study rooms, follow Price list, then verify the
   quoted amount against the page. If Show price does nothing, inspect the
   observation before retrying. Never treat a booking as a price lookup.
3. For a booking, stop at the approval question. Ask who can approve and
   whether a repeated action is safe. A missing answer must not authorize it.
4. For a model change, compare each case by ID. Investigate tool errors first,
   then page data and labels, then the agent decision. Maintain the original
   failure as a regression test. Capture the reviewer’s decision before
   changing the expected outcome.

## Review record template

Copy this block into a PR for each proposed change. Leave unknowns open.

- Workflow and owner role
- Observed behavior and source
- Expected behavior and evidence
- Storage choice and rationale
- Failure category, reproduction and case ID
- Proposed change and risks
- Open questions for review
- Reviewer decision, date and linked test
