#!/usr/bin/env bash
# The app, opened as from Finder: it must start the agent, answer a typed request's port, and leave nothing behind when it quits.
# GitHub's Macs have no Antigravity, so a stand-in that only exists is enough to get past the check for it.
set -euo pipefail
cd "$(dirname "$0")/.."
LOG="$HOME/.antigravity/run-v2/panel.log"
if [ ! -x "$HOME/.local/bin/agy" ]; then
    mkdir -p "$HOME/.local/bin"
    printf '#!/bin/sh\nexit 1\n' > "$HOME/.local/bin/agy"
    chmod +x "$HOME/.local/bin/agy"
fi
bridge() { pgrep -f "$PWD/plugin/server/bridge_daemon.py" || true; }
for place in "bin/Mac Agent.app" "$(mktemp -d)/Mac Agent.app"; do  # where it was built, and moved elsewhere
    [ -d "$place" ] || ditto "bin/Mac Agent.app" "$place"
    open "$place"
    ready=""
    for _ in $(seq 60); do
        port="$(sed -n 's/.*"panel": \([0-9]*\).*/\1/p' "$LOG" 2>/dev/null | tail -1)"
        if [ -n "$port" ] && grep -q '"ready"' "$LOG" && curl -sf -m 1 "http://127.0.0.1:$port/status" >/dev/null; then ready=1; break; fi
        sleep 1
    done
    if [ -z "$ready" ]; then
        echo "The app is not ready"; cat "$LOG"
        ps -axo pid,ppid,command | grep -i "macagent\|start.py\|bridge_daemon"
        sample MacAgent 1 2>/dev/null | sed -n "/Call graph/,/Total number/p" | cut -c1-200 | head -120
        exit 1
    fi
    echo "Started by $place"
    open "$place"  # a second click must not start a second one
    sleep 2
    [ "$(pgrep -x MacAgent | wc -l | tr -d ' ')" = 1 ] || { echo "Two copies are running"; exit 1; }
    pkill -9 -x MacAgent  # even after a crash, the agent must end
    for _ in $(seq 15); do [ -z "$(bridge)" ] && break; sleep 1; done
    [ -z "$(bridge)" ] || { echo "The agent stayed behind"; exit 1; }
    echo "Ended with it"
done
