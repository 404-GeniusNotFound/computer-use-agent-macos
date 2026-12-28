#!/usr/bin/env python3
"""Stands in for the Antigravity CLI in tests. It follows the documented stream-json protocol, loads the agent file,
and starts the MCP server named there, but the "model" is a list of tool calls in FAKE_AGY_SCRIPT.

It proves that our side of the connection works. It does not prove that the real CLI behaves the same way.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


def emit(event, **body):
    print(json.dumps({"event": event, **body}), flush=True)


def option(name):
    return sys.argv[sys.argv.index(name) + 1]


if sys.argv[1:] == ["usage", "--json"]:
    bucket = {"id": "gemini-5h", "window": "5h", "remaining_fraction": 0.954, "reset_time": "2026-12-08T05:01:45Z"}
    print(json.dumps({"command": {"data": {"groups": [{"name": "Gemini Models", "buckets": [bucket]}]}}}))
    sys.exit()

script = json.loads(os.environ["FAKE_AGY_SCRIPT"])
if "record" in script:
    Path(script["record"]).write_text(json.dumps({
        "arguments": sys.argv[1:], "keys": [k for k in os.environ if k.endswith("_API_KEY")],
        "agent": Path(".agents/agents", option("--agent"), "agent.md").read_text()}))
if script.get("log"):
    Path(option("--log-file")).write_text(script["log"])
if script.get("signed_out"):
    sys.exit("authentication required")

front = Path(".agents/agents", option("--agent"), "agent.md").read_text().split("---")[1]
command = json.loads(re.search(r"command: (.+)", front).group(1))
arguments = json.loads(re.search(r"args: (.+)", front).group(1))
server = subprocess.Popen([command, *arguments], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
number = 0


def ask(method, **params):
    global number
    number += 1
    server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}) + "\n")
    server.stdin.flush()
    return json.loads(server.stdout.readline())["result"]


ask("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "fake-agy", "version": "0"})
server.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
offered = {t["name"] for t in ask("tools/list")["tools"]}
emit("init", init={"cwd": os.getcwd(), "tools": ["call_mcp_tool"], "permission_mode": "request-review"})

turns = script["turns"]
for line in sys.stdin:
    assert json.loads(line)["event"] == "user"
    for step in (turns.pop(0) if turns else []):
        if "say_nothing" in step:  # it hangs
            time.sleep(60)
        if "trouble" in step:  # an error that it goes on retrying
            emit("step_update", step_update={"step_type": "error_message", "state": "DONE", "error": step["trouble"]})
            continue
        if "fails" in step:
            emit("result", result={"status": "ERROR", "response": "", "error": step["fails"]})
            break
        if "native" in step:  # a built-in tool, which the agent must never be able to use
            emit("step_update", step_update={"step_type": "tool", "state": "ACTIVE", "tool_name": step["native"]})
            continue
        assert step["tool"] in offered or step.get("unknown"), step
        emit("step_update", step_update={"step_type": "tool", "state": "ACTIVE", "tool_name": "call_mcp_tool", "tool_info": {
            "name": "call_mcp_tool", "parameters": {"ServerName": "mac", "ToolName": step["tool"], "Arguments": step.get("with", {})}}})
        ask("tools/call", name=step["tool"], arguments=step.get("with", {}))
    else:
        emit("result", result={"status": "SUCCESS", "response": "ok"})
