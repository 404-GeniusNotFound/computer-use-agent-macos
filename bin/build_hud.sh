#!/usr/bin/env bash
#
# build_hud.sh - Compile Native Swift/AppKit Floating HUD Pill & Menu Bar Item
# Antigravity OS / Architectural Tier: Presentation Layer
#

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

OUTPUT_BIN="$WORKSPACE_ROOT/bin/AntigravityHUD"

SWIFTC_BIN="${SWIFTC_BIN:-/usr/bin/swiftc}"

if [ ! -x "$SWIFTC_BIN" ]; then
    SWIFTC_BIN="$(which swiftc || true)"
fi

if [ -z "$SWIFTC_BIN" ] || [ ! -x "$SWIFTC_BIN" ]; then
    echo "ERROR: swiftc compiler not found." >&2
    exit 1
fi

echo "=================================================="
echo " Antigravity OS — Native HUD Builder"
echo "=================================================="
echo "Compiler: $SWIFTC_BIN"

# Collect swift source files for HUD (excluding VirtualCursorPanel)
SWIFT_SOURCES=()
while IFS= read -r file; do
    if [[ "$(basename "$file")" != "VirtualCursorPanel.swift" ]]; then
        SWIFT_SOURCES+=("$file")
    fi
done < <(find "$WORKSPACE_ROOT/src/hud" -maxdepth 1 -name "*.swift" | sort)

echo "HUD Sources: ${SWIFT_SOURCES[*]}"
echo "HUD Target:  $OUTPUT_BIN"
echo ""

mkdir -p "$WORKSPACE_ROOT/bin"

# Compile AntigravityHUD
"$SWIFTC_BIN" -O \
    "${SWIFT_SOURCES[@]}" \
    -o "$OUTPUT_BIN" \
    -framework Cocoa \
    -framework AppKit \
    -framework Speech \
    -framework AVFoundation \
    -framework Carbon \
    -framework Network \
    -framework Security

chmod +x "$OUTPUT_BIN"

# A small app around the panel, so macOS can ask for the microphone and speech recognition
APP="$WORKSPACE_ROOT/bin/VoicePanel.app"
mkdir -p "$APP/Contents/MacOS"
cp "$WORKSPACE_ROOT/src/hud/Info.plist" "$APP/Contents/Info.plist"
cp "$OUTPUT_BIN" "$APP/Contents/MacOS/VoicePanel"
codesign --force --sign - "$APP" 2>/dev/null
echo "Open it with: open bin/VoicePanel.app"

echo "=================================================="
echo " BUILD SUCCEEDED: $OUTPUT_BIN"
echo "=================================================="

# Compile VirtualCursorPanel.swift -> bin/antigravity_cursor
CURSOR_SRC="$WORKSPACE_ROOT/src/hud/VirtualCursorPanel.swift"
CURSOR_BIN="$WORKSPACE_ROOT/bin/antigravity_cursor"

echo ""
echo "=================================================="
echo " Antigravity OS — Virtual Cursor Builder"
echo "=================================================="
echo "Source: $CURSOR_SRC"
echo "Target: $CURSOR_BIN"
echo ""

"$SWIFTC_BIN" -O \
    -parse-as-library \
    "$CURSOR_SRC" \
    -o "$CURSOR_BIN" \
    -framework Cocoa \
    -framework AppKit \
    -framework QuartzCore

chmod +x "$CURSOR_BIN"

echo "=================================================="
echo " BUILD SUCCEEDED: $CURSOR_BIN"
echo "=================================================="
