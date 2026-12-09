#!/usr/bin/env bash
#
# build_streamer.sh - Compile Native Swift ScreenCaptureKit Zero-Copy Streaming Daemon
# Antigravity OS / Architectural Tier: Perception Layer
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

OUTPUT_BIN="$WORKSPACE_ROOT/bin/screencap_stream"
SWIFT_SOURCE="$WORKSPACE_ROOT/src/perception/screen_stream.swift"

SWIFTC_BIN="${SWIFTC_BIN:-/usr/bin/swiftc}"

if [ ! -x "$SWIFTC_BIN" ]; then
    SWIFTC_BIN="$(which swiftc || true)"
fi

if [ -z "$SWIFTC_BIN" ] || [ ! -x "$SWIFTC_BIN" ]; then
    echo "ERROR: swiftc compiler not found." >&2
    exit 1
fi

echo "=================================================="
echo " Antigravity OS — Native ScreenCap Stream Builder"
echo "=================================================="
echo "Compiler: $SWIFTC_BIN"
echo "Source:   $SWIFT_SOURCE"
echo "Target:   $OUTPUT_BIN"
echo ""

mkdir -p "$WORKSPACE_ROOT/bin"

"$SWIFTC_BIN" -parse-as-library -O \
    "$SWIFT_SOURCE" \
    -o "$OUTPUT_BIN" \
    -framework ScreenCaptureKit \
    -framework CoreMedia \
    -framework CoreGraphics \
    -framework ImageIO \
    -framework UniformTypeIdentifiers \
    -framework Metal \
    -framework IOSurface \
    -framework Foundation

chmod +x "$OUTPUT_BIN"

echo "=================================================="
echo " BUILD SUCCEEDED: $OUTPUT_BIN"
echo "=================================================="
