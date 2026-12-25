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
    for _ in $(seq 60); do [ -n "$(bridge)" ] && grep -q "listening on" "$LOG" 2>/dev/null && break; sleep 1; done
    [ -n "$(bridge)" ] || { echo "The agent did not start"; cat "$LOG"; ps -axo pid,ppid,command | grep -i "macagent\|start.py\|bridge_daemon" ; exit 1; }
    echo "Started by $place"
    open "$place"  # a second click must not start a second one
    sleep 2
    [ "$(pgrep -x MacAgent | wc -l | tr -d ' ')" = 1 ] || { echo "Two copies are running"; exit 1; }
    pkill -9 -x MacAgent  # even after a crash, the agent must end
    for _ in $(seq 15); do [ -z "$(bridge)" ] && break; sleep 1; done
    [ -z "$(bridge)" ] || { echo "The agent stayed behind"; exit 1; }
    echo "Ended with it"
done
