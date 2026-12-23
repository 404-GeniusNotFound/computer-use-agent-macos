#!/usr/bin/env bash
# The whole app on a real Mac, with a sound file in place of the microphone:
# press the shortcut, let go, and look for the words in TextEdit. Needs permission to press keys.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-$(mktemp -d)}"
APP="$PWD/Open Dictation.app/Contents/MacOS/OpenDictation"
mkdir -p "$OUT"
swiftc -o "$OUT/hold_key" tests/hold_key.swift
say -o "$OUT/hello.wav" --data-format=LEI16@22050 "Please send the report to the design team by Friday."

APP_PID=""
trap '[ -n "$APP_PID" ] && kill "$APP_PID"; pkill -x TextEdit || true' EXIT
wait_for() { for _ in $(seq "$3"); do [ "$(grep -c "$1" "$OUT/log.txt")" -ge "$2" ] && return; sleep 1; done; echo "Never saw '$1'"; cat "$OUT/log.txt"; exit 1; }
document() { osascript -e 'tell application "TextEdit" to get text of document 1'; }

: > "$OUT/log.txt"
OPEN_DICTATION_SOUND="$OUT/hello.wav" "$APP" 2>> "$OUT/log.txt" &
APP_PID=$!
wait_for "dictation: ready" 1 600

osascript -e 'tell application "TextEdit" to activate' -e 'tell application "TextEdit" to make new document'
sleep 2
printf 'what I had copied' | pbcopy

echo "1. Hold the shortcut"
"$OUT/hold_key" 49 1.5 control shift & sleep 0.8
screencapture -x "$OUT/listening.png" || true
wait
wait_for "dictation: pasted" 1 60
document | tee "$OUT/held.txt"
grep -qi "send the report to the design team by Friday" "$OUT/held.txt"

echo "2. The clipboard is back"
sleep 1
[ "$(pbpaste)" = "what I had copied" ]

echo "3. Tap to talk hands-free, tap again to finish"
"$OUT/hold_key" 49 0.05 control shift; sleep 1.5
screencapture -x "$OUT/hands-free.png" || true
"$OUT/hold_key" 49 0.05 control shift
wait_for "dictation: pasted" 2 60
[ "$(document | grep -oi "design team" | wc -l)" -eq 2 ]

echo "4. Escape cancels"
"$OUT/hold_key" 49 0.05 control shift; sleep 0.5
"$OUT/hold_key" 53 0.05
wait_for "dictation: cancelled" 1 10
sleep 2
[ "$(document | grep -oi "design team" | wc -l)" -eq 2 ]

echo "5. Nothing takes the text: it is left on the clipboard"
osascript -e 'tell application "TextEdit" to close every document saving no' -e 'tell application "Finder" to activate'
sleep 1
"$OUT/hold_key" 49 1 control shift; sleep 4
screencapture -x "$OUT/not-pasted.png" || true
cat "$OUT/log.txt"
pbpaste | grep -qi "design team"
echo "All passed"
