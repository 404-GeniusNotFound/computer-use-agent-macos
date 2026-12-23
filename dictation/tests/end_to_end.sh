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
trap 'cat "$OUT/log.txt"; [ -n "$APP_PID" ] && kill "$APP_PID"; pkill -x TextEdit || true' EXIT
wait_for() { for _ in $(seq "$3"); do [ "$(grep -c "$1" "$OUT/log.txt")" -ge "$2" ] && return; sleep 1; done; echo "Never saw '$1'"; screencapture -x "$OUT/failed.png"; exit 1; }
document() { "$OUT/hold_key" 1 0.05 command; sleep 1.5; cat "$OUT/note.txt"; }  # Command-S, then read the file

: > "$OUT/log.txt"
OPEN_DICTATION_SOUND="$OUT/hello.wav" "$APP" 2>> "$OUT/log.txt" &
APP_PID=$!
wait_for "dictation: ready" 1 600

echo > "$OUT/note.txt"
open -a TextEdit "$OUT/note.txt"
sleep 5
screencapture -x "$OUT/before.png" || true
printf 'what I had copied' | pbcopy

echo "1. Hold the shortcut"
"$OUT/hold_key" 49 1.5 control shift & HELD=$!
sleep 0.8
screencapture -x "$OUT/listening.png" || true
wait "$HELD"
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
pkill -x TextEdit
open -a Finder
sleep 1
"$OUT/hold_key" 49 1 control shift
wait_for "dictation: notTaken" 1 30
sleep 0.5
screencapture -x "$OUT/not-pasted.png" || true
pbpaste | grep -qi "design team"
echo "All passed"
