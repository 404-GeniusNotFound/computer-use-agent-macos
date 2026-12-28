#!/usr/bin/env bash
# Builds "Open Dictation.app" next to this script.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
swift build -c release --product OpenDictation
APP="Open Dictation.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp Info.plist "$APP/Contents/"
cp "$(swift build -c release --show-bin-path)/OpenDictation" "$APP/Contents/MacOS/"
codesign --force --sign - "$APP"
echo "Built dictation/$APP"
