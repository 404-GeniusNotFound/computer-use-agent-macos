#!/usr/bin/env bash
#
# signing_key.sh - One key of your own, so that macOS knows each new build of Mac Agent as the same app.
#
#   bin/signing_key.sh create    make the key. After that, bin/build_hud.sh signs with it
#   bin/signing_key.sh remove    delete the key again. Builds are then signed without one, as before
#   bin/signing_key.sh sign APP  used by bin/build_hud.sh
#
# Without a key, macOS sees a different app after every build, and the permission to control apps has to be given again.
# The key stays in a keychain of its own on this Mac. It is not trusted by macOS for anything, and your login keychain is not touched.
# Whoever can read it could sign another program as Mac Agent, so it is readable by your user only.

set -euo pipefail

FOLDER="${MAC_AGENT_SIGNING_FOLDER:-$HOME/.antigravity/mac-agent-signing}"
KEYCHAIN="$FOLDER/signing.keychain-db"
NAME="Mac Agent local signing"

case "${1:-}" in
create)
    if [ -e "$KEYCHAIN" ]; then
        echo "There is a key already: $FOLDER"
        exit 0
    fi
    umask 077
    mkdir -p "$FOLDER"
    WORK="$(mktemp -d)"
    trap 'rm -rf "$WORK"' EXIT
    /usr/bin/openssl rand -hex 24 > "$FOLDER/password"
    PASSWORD="$(cat "$FOLDER/password")"
    cat > "$WORK/request.cnf" <<CNF
[req]
distinguished_name = name
x509_extensions = signing
prompt = no
[name]
CN = $NAME
[signing]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
CNF
    /usr/bin/openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 3650 -config "$WORK/request.cnf" -keyout "$WORK/key.pem" -out "$WORK/cert.pem" 2>/dev/null
    /usr/bin/openssl pkcs12 -export -name "$NAME" -inkey "$WORK/key.pem" -in "$WORK/cert.pem" -out "$WORK/key.p12" -passout "file:$FOLDER/password"
    security create-keychain -p "$PASSWORD" "$KEYCHAIN"
    security unlock-keychain -p "$PASSWORD" "$KEYCHAIN"
    security import "$WORK/key.p12" -k "$KEYCHAIN" -P "$PASSWORD" -T /usr/bin/codesign >/dev/null
    security set-key-partition-list -S apple-tool:,apple: -s -k "$PASSWORD" "$KEYCHAIN" >/dev/null
    /usr/bin/openssl x509 -in "$WORK/cert.pem" -noout -fingerprint -sha1 | sed 's/.*=//; s/://g' > "$FOLDER/fingerprint"
    echo "Made the key in $FOLDER"
    ;;
remove)
    security delete-keychain "$KEYCHAIN" 2>/dev/null || true
    rm -f "$KEYCHAIN" "$FOLDER/password" "$FOLDER/fingerprint"
    rmdir "$FOLDER" 2>/dev/null || true
    echo "Removed the key."
    ;;
sign)
    APP="$2"
    if [ ! -e "$KEYCHAIN" ]; then
        codesign --force --sign - "$APP" 2>/dev/null
        exit 0
    fi
    MARK="$(cat "$FOLDER/fingerprint")"
    ID="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP/Contents/Info.plist")"
    security unlock-keychain -p "$(cat "$FOLDER/password")" "$KEYCHAIN"
    with_key() {
        codesign --force --sign "$MARK" --keychain "$KEYCHAIN" --timestamp=none -r="designated => identifier \"$ID\" and certificate leaf = H\"$MARK\"" "$APP"
    }
    if ! with_key 2>/dev/null; then  # some versions of macOS only look in the listed keychains, so list it for as long as this takes
        LISTED=()
        while IFS= read -r line; do LISTED+=("$line"); done < <(security list-keychains -d user | sed 's/^ *"//; s/"$//')
        trap 'security list-keychains -d user -s ${LISTED[@]+"${LISTED[@]}"}' EXIT
        security list-keychains -d user -s ${LISTED[@]+"${LISTED[@]}"} "$KEYCHAIN"
        with_key
    fi
    echo "Signed with your own key, so macOS knows it as the same app."
    ;;
*)
    sed -n '3,12p' "$0"
    exit 2
    ;;
esac
