#!/usr/bin/env bash
# The app with a real microphone session. The "microphone" is BlackHole, a virtual cable that carries what the Mac plays.
# Changes the Mac's sound devices, so it is meant for a test machine:
#   brew install blackhole-2ch switchaudio-osx && sudo killall coreaudiod
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-$(mktemp -d)}"
APP="$PWD/Open Dictation.app/Contents/MacOS/OpenDictation"
mkdir -p "$OUT"
[ -x "$OUT/hold_key" ] || swiftc -o "$OUT/hold_key" tests/hold_key.swift
say -o "$OUT/spoken.wav" --data-format=LEI16@44100 "Remember to water the plants before the weekend."
SwitchAudioSource -t input -s "BlackHole 2ch"
SwitchAudioSource -t output -s "BlackHole 2ch"

LOG="$OUT/microphone-log.txt"
: > "$LOG"
"$APP" 2>> "$LOG" &
APP_PID=$!
trap 'cat "$LOG"; screencapture -x "$OUT/microphone-end.png"; kill $APP_PID; pkill -x TextEdit || true' EXIT
wait_for() { for _ in $(seq "$2"); do grep -q "$1" "$LOG" && return; sleep 1; done; echo "Never saw '$1'"; exit 1; }
wait_for "dictation: ready" 300
echo > "$OUT/spoken.txt"
open -a TextEdit "$OUT/spoken.txt"
sleep 5

"$OUT/hold_key" 49 5 control shift & HELD=$!
sleep 1
screencapture -x "$OUT/microphone.png"
afplay "$OUT/spoken.wav"
wait "$HELD"
wait_for "dictation: pasted" 30
"$OUT/hold_key" 1 0.05 command
sleep 1.5
cat "$OUT/spoken.txt"
grep -qi "remember to water the plants before the weekend" "$OUT/spoken.txt"
