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

# The app around the panel. It can be opened with a double-click, and macOS asks about it by name.
APP="$WORKSPACE_ROOT/bin/Mac Agent.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$WORKSPACE_ROOT/src/hud/Info.plist" "$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Add :AgentFolder string $WORKSPACE_ROOT" "$APP/Contents/Info.plist"  # so that it can be moved to Applications
cp "$OUTPUT_BIN" "$APP/Contents/MacOS/MacAgent"
ICONS="$(mktemp -d)/AppIcon.iconset"
mkdir -p "$ICONS"
if "$OUTPUT_BIN" --icon "$ICONS/large.png" && [ -s "$ICONS/large.png" ]; then
    for size in 16 32 128 256 512; do
        sips -z $size $size "$ICONS/large.png" --out "$ICONS/icon_${size}x${size}.png" >/dev/null
        sips -z $((size * 2)) $((size * 2)) "$ICONS/large.png" --out "$ICONS/icon_${size}x${size}@2x.png" >/dev/null
    done
    rm "$ICONS/large.png"
    iconutil -c icns "$ICONS" -o "$APP/Contents/Resources/AppIcon.icns"
fi
codesign --force --sign - "$APP" 2>/dev/null
rm -rf "$WORKSPACE_ROOT/bin/VoicePanel.app"  # its name before
echo "Open it with a double-click: $APP"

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
