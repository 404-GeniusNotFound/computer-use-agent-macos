"""Starts a local Temporal server and worker, and runs one goal through them.

mac-graph-durable "Book room 2" --url https://example.com
"""

from __future__ import annotations

import argparse
import asyncio
import uuid

from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from .workflow import Activities, AgentWorkflow, Task

QUEUE = "mac-graph"


async def run() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("goal")
    parser.add_argument("--url", required=True)
    args = parser.parse_args()
    async with await WorkflowEnvironment.start_local() as env:
        async with Worker(env.client, task_queue=QUEUE, workflows=[AgentWorkflow], activities=[Activities().run_agent]):
            handle = await env.client.start_workflow(
                AgentWorkflow.run, Task(args.goal, args.url), id=f"agent-{uuid.uuid4()}", task_queue=QUEUE)
            result = asyncio.create_task(handle.result())
            while not result.done():
                asked = await handle.query(AgentWorkflow.waiting_for)
                if asked:
                    reply = await asyncio.to_thread(input, f"{asked.question} [y/N] ")
                    await handle.signal(AgentWorkflow.answer, reply.strip().lower() in ("y", "yes"))
                await asyncio.wait({result}, timeout=1)
            print(f"{result.result().status.upper()}: {result.result().answer}")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
