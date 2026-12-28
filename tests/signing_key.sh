#!/usr/bin/env bash
# Two different builds of an app, signed with the same key, must be the same app to macOS. Uses a key of its own and removes it.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
export MAC_AGENT_SIGNING_FOLDER="$WORK/key"
trap '"$ROOT/bin/signing_key.sh" remove >/dev/null; rm -rf "$WORK"' EXIT
LISTED="$(security list-keychains)"

build() {  # a small app whose program differs from build to build
    mkdir -p "$1/Contents/MacOS"
    cp "$ROOT/src/hud/Info.plist" "$1/Contents/Info.plist"
    echo "int main(void) { return $2; }" | cc -x c - -o "$1/Contents/MacOS/MacAgent"
    "$ROOT/bin/signing_key.sh" sign "$1"
}
known_as() { codesign -d -r- "$1" 2>/dev/null | sed -n 's/.*designated => //p'; }

build "$WORK/Without.app" 0
[[ "$(known_as "$WORK/Without.app")" == cdhash* ]] || { echo "FAIL: signed with a key that was not made"; exit 1; }
"$ROOT/bin/signing_key.sh" create
build "$WORK/One.app" 1
build "$WORK/Two.app" 2
for app in One Two; do codesign --verify --strict "$WORK/$app.app"; done
[ -n "$(known_as "$WORK/One.app")" ] && [ "$(known_as "$WORK/One.app")" = "$(known_as "$WORK/Two.app")" ] || { echo "FAIL: two builds are two apps"; exit 1; }
codesign --verify -R="$(known_as "$WORK/One.app")" "$WORK/Two.app"  # what macOS checks before it applies a permission
[ "$LISTED" = "$(security list-keychains)" ] || { echo "FAIL: the list of keychains was changed"; exit 1; }
echo "OK: $(known_as "$WORK/Two.app")"
