"""Between Mac Agent's extension in the person's Chrome and Mac Agent itself.

Chrome starts this program when the extension asks for it, and only for the extension with the number EXTENSION. It passes messages on
through a socket in a folder that only the person's own account can open. Nothing goes over the network, and nothing is kept.

    python3 chrome_host.py --register     tell Chrome about this program
    python3 chrome_host.py --remove       take that back
"""
import json
import os
import shlex
import socket
import struct
import sys
import threading
from pathlib import Path

NAME, EXTENSION = "io.github.geniusnotfound.mac_agent", "pdekenonklicgcnehjhfgkcehkkemfjj"
FOLDER = Path(os.environ.get("MAC_AGENT_CHROME_LINK", Path.home() / ".antigravity/run-v2"))
SOCKET = FOLDER / "chrome.sock"
BROWSER = Path.home() / "Library/Application Support/Google/Chrome"


def register(browser=BROWSER, python=sys.executable):
    """Two small files: one that Chrome looks for, and one that it starts. PermissionError if macOS keeps Chrome's folder closed."""
    if not browser.is_dir():
        return False
    FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    starter = FOLDER / "chrome-host"
    known = browser / "NativeMessagingHosts" / f"{NAME}.json"
    files = {starter: f"#!/bin/sh\nMAC_AGENT_CHROME_LINK={shlex.quote(str(FOLDER))} exec {shlex.quote(python)} {shlex.quote(str(Path(__file__).resolve()))}\n",
             known: json.dumps({"name": NAME, "description": "Mac Agent", "path": str(starter), "type": "stdio", "allowed_origins": [f"chrome-extension://{EXTENSION}/"]}, indent=1)}
    for file, text in files.items():
        file.parent.mkdir(exist_ok=True)
        if not file.exists() or file.read_text() != text:
            file.write_text(text)
    starter.chmod(0o700)
    return True


def remove(browser=BROWSER):
    (browser / "NativeMessagingHosts" / f"{NAME}.json").unlink(missing_ok=True)
    (FOLDER / "chrome-host").unlink(missing_ok=True)


class Link:
    """Mac Agent's end. It is used like the direct connection to Chrome."""

    def __init__(self, path=None):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(2)
        try:
            self.sock.connect(str(path or SOCKET))
            self.lines = self.sock.makefile("rb")
            self.process = json.loads(self.lines.readline())["chrome"]
        except (OSError, ValueError, KeyError):
            self.sock.close()
            raise OSError("The extension is not connected.") from None
        self.sock.settimeout(None)

    def send_text(self, text):
        self.sock.sendall(text.encode() + b"\n")

    def recv_text(self):
        line = self.lines.readline()
        if not line:
            raise ConnectionError("The extension has gone.")
        return line.decode()

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


def main():
    """Started by Chrome. It ends when Chrome closes its input."""
    FOLDER.mkdir(parents=True, exist_ok=True, mode=0o700)
    SOCKET.unlink(missing_ok=True)  # another one may have ended without tidying up
    door = socket.socket(socket.AF_UNIX)
    door.bind(str(SOCKET))
    SOCKET.chmod(0o600)
    here = SOCKET.stat().st_ino
    door.listen(1)
    to_chrome, writing, agent = sys.stdout.buffer, threading.Lock(), None

    def tell_chrome(text):
        with writing:
            to_chrome.write(struct.pack("=I", len(text)) + text)
            to_chrome.flush()

    def serve():
        nonlocal agent
        while True:
            visitor = door.accept()[0]
            if agent:
                visitor.close()  # one at a time
                continue
            visitor.sendall(json.dumps({"chrome": os.getppid()}).encode() + b"\n")
            agent = visitor
            threading.Thread(target=listen, args=(visitor,), daemon=True).start()

    def listen(visitor):
        nonlocal agent
        try:
            for line in visitor.makefile("rb"):
                tell_chrome(line.strip())
        except OSError:
            pass
        agent = None
        visitor.close()
        tell_chrome(b'{"method": "rest"}')
    threading.Thread(target=serve, daemon=True).start()
    from_chrome = sys.stdin.buffer
    while len(head := from_chrome.read(4)) == 4:
        text = from_chrome.read(struct.unpack("=I", head)[0])
        now = agent
        if now:
            try:
                now.sendall(text + b"\n")  # JSON has no line breaks of its own
            except OSError:
                pass
    if SOCKET.exists() and SOCKET.stat().st_ino == here:
        SOCKET.unlink()


if __name__ == "__main__":
    if "--register" in sys.argv:
        sys.exit(0 if register() else "Google Chrome has not been used on this Mac yet.")
    elif "--remove" in sys.argv:
        remove()
    else:
        main()
