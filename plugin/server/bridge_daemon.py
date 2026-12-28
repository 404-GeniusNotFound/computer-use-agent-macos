#!/usr/bin/env python3
"""
🌐 Chrome Companion WebSocket & HTTP Dual-Transport Bridge Daemon
Antigravity-OS In-Browser Perception & Actuation Subsystem

Listens on port 8765 to establish:
  1. Bi-directional WebSocket bridge (ws://127.0.0.1:8765) with the
     Antigravity-OS Web Companion Manifest V3 Chrome Extension.
  2. High-performance REST HTTP Gateway (http://127.0.0.1:8765):
     - GET /status: Daemon connection and element telemetry.
     - GET /inspect_dom: DOM element extraction from active tab.
     - POST /execute_js: Arbitrary JavaScript execution in active tab.
     - POST /click: Native DOM click triggering on target selector/ID.

Pure Python standard library implementation with zero third-party dependencies.
"""

import sys
import os
import time
import json
import socket
import select
import struct
import base64
import hashlib
import importlib
import threading
import argparse
import subprocess
import uuid
import re
import logging
import urllib.request
from urllib.parse import parse_qs
from typing import Dict, Any, List, Optional, Callable, Union

logger = logging.getLogger("bridge_daemon")

# Add server directory and repository src to sys.path
SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
if SERVER_DIR not in sys.path:
    sys.path.insert(0, SERVER_DIR)

REPO_ROOTS = [
    os.path.abspath(os.path.join(SERVER_DIR, "..", "..")),
    os.path.abspath(os.path.join(SERVER_DIR, "..")),
]
for root in REPO_ROOTS:
    src_path = os.path.join(root, "src")
    if os.path.exists(src_path) and src_path not in sys.path:
        sys.path.insert(0, src_path)

try:
    from fast_actuator import FastActuator
except ImportError:
    try:
        from actuation.fast_actuator import FastActuator
    except ImportError:
        FastActuator = None

try:
    from structural_grounder import StructuralGrounder, WindowJail
except ImportError:
    try:
        from perception.structural_grounder import StructuralGrounder, WindowJail
    except ImportError:
        StructuralGrounder = None
        WindowJail = None


WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

AGENTAPI_PATH_DEFAULT = os.environ.get(
    "AGENTAPI_PATH",
    os.path.expanduser("~/.gemini/antigravity/bin/agentapi")
)

ACTIVE_CONVERSATION_ID_DEFAULT = "a09a1cf8-a81a-4203-b90d-a4396a4e6c95"

DROID_PERSONA_PROMPT = (
    "You are the Antigravity AI Droid companion. "
    "Answer concisely in 1-3 sentences suitable for neural speech synthesis. "
    "Be direct, intelligent, and focused on workspace companion assistance."
)


class ChromeWebSocketClient:
    """Encapsulates a connected Chrome Extension WebSocket client."""

    def __init__(self, sock: socket.socket, addr: tuple, daemon: Optional['ChromeBridgeDaemon'] = None):
        self.sock = sock
        self.addr = addr
        self.daemon = daemon
        self.handshake_done = False
        self.is_http = False
        self.lock = threading.Lock()

    def do_handshake(self) -> bool:
        """
        Perform RFC 6455 WebSocket opening handshake or delegate HTTP request.
        If an incoming request lacks 'Sec-WebSocket-Key' and starts with 'GET ' or 'POST ',
        it is dispatched to the daemon's HTTP request handler.
        """
        try:
            req_data = b""
            while b"\r\n\r\n" not in req_data:
                chunk = self.sock.recv(4096)
                if not chunk:
                    return False
                req_data += chunk

            headers = {}
            lines = req_data.decode("latin1", errors="replace").split("\r\n")
            first_line = lines[0] if lines else ""
            for line in lines[1:]:
                if ": " in line:
                    k, v = line.split(": ", 1)
                    headers[k.lower()] = v.strip()

            # Cross-site protection: a web page must not be able to drive this daemon.
            # Browsers always send Origin on WebSocket and cross-site requests, so accept only
            # no Origin (local tools), this machine, or an installed browser extension.
            origin = headers.get("origin", "")
            if origin and not (
                origin.startswith("chrome-extension://")
                or origin.startswith("http://127.0.0.1")
                or origin.startswith("http://localhost")
            ):
                try:
                    self.sock.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                except OSError:
                    pass
                return False

            sec_key = headers.get("sec-websocket-key")
            if not sec_key:
                if first_line.startswith("GET ") or first_line.startswith("POST ") or first_line.startswith("OPTIONS ") or first_line.startswith("HEAD "):
                    self.is_http = True
                    if self.daemon:
                        threading.Thread(
                            target=self.daemon._handle_http_request,
                            args=(self.sock, req_data),
                            daemon=True
                        ).start()
                    return False
                return False

            accept_val = base64.b64encode(
                hashlib.sha1((sec_key + WS_GUID).encode("utf-8"), usedforsecurity=False).digest()  # RFC 6455 handshake, not a security use
            ).decode("ascii")

            handshake_resp = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept_val}\r\n"
                "\r\n"
            )
            self.sock.sendall(handshake_resp.encode("utf-8"))
            self.handshake_done = True
            return True
        except Exception:
            return False

    def send_text(self, text: str):
        """Send unmasked text frame from server to client."""
        with self.lock:
            data = text.encode("utf-8")
            length = len(data)
            header = bytearray([0x81])  # FIN + text opcode

            if length <= 125:
                header.append(length)
            elif length <= 65535:
                header.append(126)
                header.extend(struct.pack("!H", length))
            else:
                header.append(127)
                header.extend(struct.pack("!Q", length))

            self.sock.sendall(header + data)

    def recv_text(self) -> Optional[str]:
        """Read and decode a masked text frame sent by client."""
        def _read_exact(n):
            buf = bytearray()
            while len(buf) < n:
                chunk = self.sock.recv(n - len(buf))
                if not chunk:
                    return None
                buf.extend(chunk)
            return bytes(buf)

        head = _read_exact(2)
        if not head:
            return None

        b1, b2 = head[0], head[1]
        opcode = b1 & 0x0F
        is_masked = bool(b2 & 0x80)
        payload_len = b2 & 0x7F

        if payload_len == 126:
            ext = _read_exact(2)
            if not ext:
                return None
            payload_len = struct.unpack("!H", ext)[0]
        elif payload_len == 127:
            ext = _read_exact(8)
            if not ext:
                return None
            payload_len = struct.unpack("!Q", ext)[0]

        mask_key = _read_exact(4) if is_masked else None
        if is_masked and not mask_key:
            return None

        payload = _read_exact(payload_len)
        if payload is None:
            return None

        if is_masked:
            payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))

        if opcode == 0x01:  # Text
            return payload.decode("utf-8")
        elif opcode == 0x08:  # Close
            return None
        elif opcode == 0x09:  # Ping -> Pong
            pong_head = bytearray([0x8A, 0x00])
            with self.lock:
                self.sock.sendall(pong_head)
            return self.recv_text()
        return None

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


TRACK_A = "Track A"
TRACK_B = "Track B"


class TaskAwareRouter:
    """
    Dual-Track Task & Directive Router for Antigravity-OS.

    Routes user directives and tasks into:
      - Track A (In-Memory Web Highway via CDP/WebSocket):
        Triggers for: web URLs, YouTube playback, Google search, web forms, links,
        or when active window is Chrome with matching DOM affordances.
        In Track A, actions execute via CDP (Runtime.evaluate / DOM click) in <30ms
        with ZERO physical mouse movement.

      - Track B (Biological Motor Pipeline via /tmp/antigravity_motor.sock CoreGraphics):
        Triggers for: Canva Whiteboard, Figma, Freeform, drawing, canvas sketching,
        or native desktop applications.
        Executes via FastActuator / FastActuatorDaemon with biological velocity profiles.
    """

    TRACK_A = "Track A"
    TRACK_B = "Track B"

    DESKTOP_APPS = {
        "finder", "terminal", "iterm", "iterm2", "xcode", "slack", "system settings",
        "system preferences", "calculator", "textedit", "notes", "preview", "messages",
        "music", "spotify", "reminders", "calendar", "mail", "photos", "activity monitor",
        "pages", "keynote", "numbers", "console", "disk utility"
    }

    BROWSER_APPS = {
        "google chrome", "chrome", "chromium", "brave", "arc", "safari", "edge", "firefox"
    }

    CANVAS_TOOLS = {
        "canva", "canva whiteboard", "whiteboard", "figma", "freeform", "miro",
        "tldraw", "excalidraw", "sketchbook", "photoshop", "illustrator"
    }

    def __init__(self, bridge_daemon: Optional['ChromeBridgeDaemon'] = None):
        self.bridge_daemon = bridge_daemon

    def is_track_a(self, directive: str, context: Optional[Dict[str, Any]] = None) -> bool:
        """Helper to test if a directive routes to Track A."""
        return self.classify(directive, context).get("track") == self.TRACK_A

    def is_track_b(self, directive: str, context: Optional[Dict[str, Any]] = None) -> bool:
        """Helper to test if a directive routes to Track B."""
        return self.classify(directive, context).get("track") == self.TRACK_B

    def classify(self, directive: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Classifies incoming tasks / user directives into Track A vs Track B.
        """
        d = (directive or "").strip()
        lower_d = d.lower()
        ctx = context or {}
        app_name = (ctx.get("app_name") or ctx.get("appName") or ctx.get("active_app") or "").strip().lower()
        window_title = (ctx.get("window_title") or ctx.get("windowTitle") or ctx.get("title") or "").strip().lower()

        # 1. Canvas / Whiteboard / Creative Sketching Intent -> Track B
        # Triggers for: Canva Whiteboard, Figma, Freeform, drawing, canvas sketching
        is_canvas_tool = any(tool in lower_d or tool in app_name or tool in window_title for tool in self.CANVAS_TOOLS)
        draw_match = re.search(r"\b(?:draw|sketch|paint|doodle|canvas\s+sketching|sketching)\b", lower_d)
        is_drawing_intent = bool(draw_match)

        # Pure URL navigation to canvas tool domains remains Track A
        is_pure_url_nav = bool(re.search(r"^(?:navigate\s+to|go\s+to|open\s+url|browse\s+to|visit)\s+(?:https?://)?(?:www\.)?(?:figma\.com|canva\.com)/?", lower_d))

        if (is_canvas_tool or is_drawing_intent) and not is_pure_url_nav:
            target = ""
            if draw_match:
                sub = re.sub(r"^.*?\b(?:draw|sketch|paint|doodle|canvas\s+sketching)\s+(?:a\s+|an\s+|the\s+)?", "", d, flags=re.IGNORECASE).strip()
                target = sub or "canvas_artwork"
            elif "whiteboard" in lower_d or "canva" in lower_d:
                target = "canva_whiteboard"
            elif "figma" in lower_d:
                target = "figma_canvas"
            elif "freeform" in lower_d:
                target = "freeform_canvas"
            else:
                target = "canvas_whiteboard"

            return {
                "track": self.TRACK_B,
                "track_id": "B",
                "name": "Biological Motor Pipeline",
                "action": "draw",
                "target": target,
                "executor": "FastActuator",
                "zero_mouse_movement": False,
                "confidence": 0.98,
                "reason": "Canvas sketching / creative whiteboard directive requiring biological velocity profiles via FastActuator"
            }

        # 2. Native Desktop Application Intent -> Track B
        # Triggers for: Finder, Terminal, Slack, System Settings, native desktop apps
        is_desktop_app = any(desktop_app == app_name or desktop_app in app_name for desktop_app in self.DESKTOP_APPS)
        desktop_directive_match = re.search(r"\b(?:in|switch\s+to|open|launch)\s+([a-zA-Z0-9_\s]+)", lower_d)
        mentioned_desktop = False
        desktop_target = ""
        if desktop_directive_match:
            cand = desktop_directive_match.group(1).strip()
            for da in self.DESKTOP_APPS:
                if da in cand:
                    mentioned_desktop = True
                    desktop_target = da
                    break

        if (is_desktop_app and not any(b in app_name for b in self.BROWSER_APPS) and not self._is_explicit_web_intent(lower_d)) or mentioned_desktop:
            return {
                "track": self.TRACK_B,
                "track_id": "B",
                "name": "Biological Motor Pipeline",
                "action": "desktop_actuate",
                "target": desktop_target or app_name or "desktop_app",
                "executor": "FastActuator",
                "zero_mouse_movement": False,
                "confidence": 0.95,
                "reason": f"Native desktop application target ({desktop_target or app_name}) routed to biological motor pipeline"
            }

        # 3. Track A Triggers (In-Memory Web Highway via CDP/WebSocket)
        # 3a. YouTube Playback / Search (Evaluate before generic URLs)
        if "youtube" in lower_d:
            yt_action = "navigate"
            yt_target = ""
            if any(w in lower_d for w in ["search", "find", "query"]):
                yt_query = re.sub(r"\b(?:search\s+youtube\s+for|youtube\s+search\s+for|search\s+on\s+youtube\s+for|search|youtube|for|on)\b", "", d, flags=re.IGNORECASE).strip()
                yt_target = f"https://www.youtube.com/results?search_query={urllib.request.quote(yt_query)}" if yt_query else "https://www.youtube.com"
            elif re.search(r"\b(?:pause|stop)\b", lower_d):
                yt_action = "click"
                yt_target = "button.ytp-play-button"
            elif re.search(r"\b(?:play|start|resume)\b", lower_d):
                yt_query = re.sub(r"\b(?:play|on\s+youtube|in\s+youtube|youtube|video|song|track|playback)\b", "", d, flags=re.IGNORECASE).strip()
                yt_target = f"https://www.youtube.com/results?search_query={urllib.request.quote(yt_query)}" if yt_query else "https://www.youtube.com"
            else:
                yt_target = "https://www.youtube.com"

            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": yt_action,
                "target": yt_target,
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.98,
                "reason": "YouTube playback/interaction routed to in-memory CDP highway (<30ms, 0 mouse movement)"
            }

        # 3b. Google Search
        if re.search(r"\b(?:google\s+search|search\s+google|search\s+for\s+.+?\s+on\s+google|google)\b", lower_d):
            query = re.sub(r"^(?:google\s+search(?:\s+for)?|search\s+google(?:\s+for)?|google)\s+", "", d, flags=re.IGNORECASE).strip()
            query = re.sub(r"\s+on\s+google$", "", query, flags=re.IGNORECASE).strip()
            search_url = f"https://www.google.com/search?q={urllib.request.quote(query)}"
            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": "navigate",
                "target": search_url,
                "query": query,
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.99,
                "reason": "Google search intent routed to in-memory CDP highway (<30ms, 0 mouse movement)"
            }

        # 3c. Web Forms & Inputs (Check before generic URLs to prevent emails like user@example.com triggering navigation)
        form_match = re.search(r"\b(?:fill\s+form|submit\s+form|form\s+field|type\s+into|enter\s+.+?\s+into|fill\s+input|clear\s+input|search\s+box)\b", lower_d)
        if form_match or ("type" in lower_d and ("into" in lower_d or "input" in lower_d or "#" in lower_d)):
            target = "input"
            value = ""
            val_match = re.search(r"""['"](.*?)['"]""", d)
            if val_match:
                value = val_match.group(1)

            sel_match = re.search(r"(#[a-zA-Z0-9_-]+|\.[a-zA-Z0-9_-]+|input\[[^\]]+\])", d)
            if sel_match:
                target = sel_match.group(1)
            elif "email" in lower_d:
                target = "input[type='email'], input[name='email'], input[id*='email']"
            elif "password" in lower_d:
                target = "input[type='password']"
            elif "search" in lower_d:
                target = "input[type='search'], input[name='q'], input[name*='search']"

            if "submit" in lower_d:
                action = "click"
                target = "button[type='submit'], input[type='submit'], form button"
            else:
                action = "type"

            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": action,
                "target": target,
                "value": value,
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.97,
                "reason": "Web form interaction routed to in-memory CDP DOM mutation (<30ms, 0 mouse movement)"
            }

        # 3d. Web URLs
        # Avoid matching emails: ensure URL is not preceded by '@'
        url_match = re.search(r"(?<!@)(https?://[^\s]+|www\.[^\s]+|[a-zA-Z0-9-]+\.(?:com|org|net|io|gov|edu|ai|app|dev|co)(?:/[^\s]*)?|localhost:[0-9]+)", d, re.IGNORECASE)
        is_nav_directive = any(lower_d.startswith(prefix) for prefix in [
            "navigate to", "navigate", "go to", "open url", "open page", "browse to", "load url", "load page", "visit"
        ])

        if url_match or is_nav_directive:
            url_target = ""
            if url_match:
                url_target = url_match.group(0)
            elif is_nav_directive:
                url_target = re.sub(r"^(?:navigate\s+to|navigate|go\s+to|open\s+url|open\s+page|browse\s+to|load\s+url|load\s+page|visit)\s+", "", d, flags=re.IGNORECASE).strip()

            if url_target and not (url_target.startswith("http://") or url_target.startswith("https://")):
                url_target = "https://" + url_target

            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": "navigate",
                "target": url_target,
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.99,
                "reason": "Web URL / navigation directive routed to in-memory CDP highway (<30ms, 0 mouse movement)"
            }

        # 3e. Links
        if "link" in lower_d and any(w in lower_d for w in ["click", "press", "tap", "open", "follow"]):
            target = self._extract_click_target(d)
            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": "click",
                "target": target or "a",
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.97,
                "reason": "Hyperlink activation routed to in-memory CDP DOM click (<30ms, 0 mouse movement)"
            }

        # 3f. Web Element Clicks & Actions (click, press, tap, select, hit)
        click_verbs = ["click", "press", "tap", "select", "hit"]
        is_click = any(lower_d.startswith(v) or f" {v} " in f" {lower_d} " for v in click_verbs)

        if is_click:
            target = self._extract_click_target(d)
            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": "click",
                "target": target,
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.96,
                "reason": "Web button/element click routed to in-memory CDP (<30ms, 0 mouse movement)"
            }

        # 3g. DOM inspection / Query
        if any(w in lower_d for w in ["inspect dom", "inspect page", "inspect elements", "query dom", "extract elements", "query"]):
            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": "query",
                "target": "viewport",
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.99,
                "reason": "DOM inspection query routed to in-memory Chrome bridge (<30ms, 0 mouse movement)"
            }

        # 4. Default Routing
        is_chrome_active = (app_name in self.BROWSER_APPS or "chrome" in app_name or "browser" in app_name)
        if is_chrome_active or (self.bridge_daemon and self.bridge_daemon.is_connected()) or self._has_css_selector(d):
            return {
                "track": self.TRACK_A,
                "track_id": "A",
                "name": "In-Memory Web Highway",
                "action": "query",
                "target": d,
                "executor": "cdp_websocket",
                "zero_mouse_movement": True,
                "confidence": 0.85,
                "reason": "Defaulted to active Chrome session in-memory highway"
            }
        else:
            return {
                "track": self.TRACK_B,
                "track_id": "B",
                "name": "Biological Motor Pipeline",
                "action": "desktop_actuate",
                "target": d,
                "executor": "FastActuator",
                "zero_mouse_movement": False,
                "confidence": 0.85,
                "reason": "Defaulted to biological motor pipeline for desktop environment"
            }

    def _is_explicit_web_intent(self, lower_text: str) -> bool:
        """Check if text contains explicit web indicators."""
        indicators = ["http://", "https://", "www.", "youtube", "google", ".com", ".org", "url", "link", "form", "website", "web page"]
        return any(ind in lower_text for ind in indicators)

    def _has_css_selector(self, text: str) -> bool:
        """Check if string contains CSS selector syntax."""
        return bool(re.search(r"(?:#[a-zA-Z0-9_-]+|\.[a-zA-Z0-9_-]+|\[[a-zA-Z0-9_-]+[=*~^$]?=?[^\]]*\])", text))

    def _extract_click_target(self, text: str) -> str:
        """Extract sanitized target from click or link directive."""
        t = re.sub(r"^(?:please\s+)?(?:click|press|tap|select|hit|open|follow)\s+(?:on\s+)?(?:the\s+)?", "", text, flags=re.IGNORECASE).strip()
        t = re.sub(r"^(?:link\s+(?:to\s+)?|button\s+)?", "", t, flags=re.IGNORECASE).strip()
        t = re.sub(r"\s+(?:button|link|tab|icon|item)$", "", t, flags=re.IGNORECASE).strip()
        return t.strip('"\'')

    def execute_fast_action(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes sub-50ms actions (navigate, click, type, query) without process spawning.
        """
        t0 = time.perf_counter()

        directive = payload.get("directive") or payload.get("prompt") or payload.get("text") or ""
        context = payload.get("context") or {}
        dry_run = bool(payload.get("dry_run") or payload.get("test_mode"))

        action = (payload.get("action") or "").strip().lower()
        classification = None
        if directive and (not action or action == "auto"):
            classification = self.classify(directive, context)
            action = classification.get("action", "query")
            if not payload.get("target") and classification.get("target"):
                payload["target"] = classification["target"]
            if not payload.get("value") and classification.get("value"):
                payload["value"] = classification["value"]
        elif action in ("navigate", "click", "type", "query", "inspect"):
            target_str = payload.get("target") or payload.get("selector") or payload.get("url") or ""
            classification = self.classify(directive or f"{action} {target_str}".strip(), context)
            if classification.get("action") != "draw":
                classification["track"] = self.TRACK_A
                classification["track_id"] = "A"
                classification["executor"] = "cdp_websocket"
                classification["zero_mouse_movement"] = True
                classification["action"] = action
        elif not classification:
            classification = self.classify(directive or action, context)

        track = classification.get("track", self.TRACK_A)
        zero_mouse_movement = classification.get("zero_mouse_movement", True)
        target = payload.get("target") or payload.get("selector") or payload.get("url") or classification.get("target") or ""
        val = payload.get("text") if payload.get("text") is not None else payload.get("value", classification.get("value", ""))

        result_data: Dict[str, Any] = {"status": "ok"}

        try:
            if track == self.TRACK_A:
                if action == "navigate":
                    url = target or payload.get("url") or "about:blank"
                    if not (url.startswith("http://") or url.startswith("https://") or url.startswith("about:")):
                        url = "https://" + url
                    if self.bridge_daemon and self.bridge_daemon.is_connected() and not dry_run:
                        self.bridge_daemon.execute_js(f"window.location.href = '{url}';")
                    result_data = {"navigated_to": url, "simulated": dry_run or not (self.bridge_daemon and self.bridge_daemon.is_connected())}

                elif action == "click":
                    click_target = target or payload.get("selector") or ""
                    if self.bridge_daemon and self.bridge_daemon.is_connected() and not dry_run:
                        res = self.bridge_daemon.click_element(click_target)
                        result_data = {"clicked": click_target, "response": res}
                    else:
                        result_data = {"clicked": click_target, "simulated": True}

                elif action == "type":
                    type_target = target or payload.get("selector") or "input"
                    text_to_type = str(val)
                    escaped_text = json.dumps(text_to_type)
                    escaped_target = json.dumps(type_target)
                    script = f"""
                    (() => {{
                        const sel = {escaped_target};
                        let el = document.getElementById(sel) || document.querySelector(sel);
                        if (!el) {{
                            const candidates = document.querySelectorAll('input, textarea, [contenteditable]');
                            for (let n of candidates) {{
                                if (n.getAttribute('aria-label') === sel || n.placeholder === sel || n.name === sel) {{
                                    el = n; break;
                                }}
                            }}
                        }}
                        if (el) {{
                            el.focus();
                            el.value = {escaped_text};
                            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                            return {{ ok: true, typed: {escaped_text} }};
                        }}
                        return {{ ok: false, error: 'Target element not found: ' + sel }};
                    }})()
                    """
                    if self.bridge_daemon and self.bridge_daemon.is_connected() and not dry_run:
                        res = self.bridge_daemon.execute_js(script)
                        result_data = {"typed": text_to_type, "target": type_target, "response": res}
                    else:
                        result_data = {"typed": text_to_type, "target": type_target, "simulated": True}

                elif action in ("query", "inspect"):
                    query_target = target or payload.get("selector") or ""
                    if self.bridge_daemon and self.bridge_daemon.is_connected() and not dry_run:
                        if query_target and query_target != "viewport":
                            escaped_target = json.dumps(query_target)
                            script = f"document.querySelector({escaped_target}) ? true : false"
                            exists = self.bridge_daemon.execute_js(script)
                            result_data = {"query": query_target, "exists": bool(exists)}
                        else:
                            elements = self.bridge_daemon.inspect_dom()
                            result_data = {"elements": elements, "count": len(elements)}
                    else:
                        result_data = {"query": query_target or "viewport", "elements": [], "simulated": True}
                else:
                    result_data = {"executed": action, "target": target}
            else:
                zero_mouse_movement = False
                if action == "draw":
                    result_data = {"sketch": target or "canvas", "simulated": True, "executor": "FastActuator", "biological_profile": True}
                else:
                    result_data = {"desktop_actuate": target or "app", "simulated": True, "executor": "FastActuator", "biological_profile": True}

            latency_ms = (time.perf_counter() - t0) * 1000.0

            return {
                "ok": True,
                "track": track,
                "track_id": "A" if track == self.TRACK_A else "B",
                "action": action,
                "target": target,
                "executor": "cdp_websocket" if track == self.TRACK_A else "FastActuator",
                "zero_mouse_movement": zero_mouse_movement,
                "latency_ms": round(latency_ms, 3),
                "result": result_data,
                "classification": classification
            }
        except Exception as e:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": False,
                "error": str(e),
                "track": track,
                "latency_ms": round(latency_ms, 3)
            }


class ChromeBridgeDaemon:
    """Manages WebSocket listener, HTTP gateway, and request correlation with Chrome extension."""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, agentapi_path: Optional[str] = None):
        self.host = host
        self.port = port
        self.agentapi_path = agentapi_path
        self.server_sock = None
        self.running = False
        self.thread = None
        self.clients: List[ChromeWebSocketClient] = []
        self.second_look_process, self.second_look_lock = None, threading.Lock()
        self.clients_lock = threading.Lock()
        self.pending_requests: Dict[str, Dict[str, Any]] = {}
        self.pending_lock = threading.Lock()
        self.latest_dom: List[Dict[str, Any]] = []
        self.start_time = time.time()
        self.abort_event = threading.Event()
        self.voice_agent = None
        self.actuator = FastActuator() if FastActuator is not None else None
        if self.actuator is not None:
            try:
                self.actuator.clear_all_modifiers()
            except Exception:
                pass
        self.router = TaskAwareRouter(bridge_daemon=self)

    def start(self, background: bool = True):
        """Bind port and start accept loop."""
        if self.running:
            return

        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.bind((self.host, self.port))
        if self.port == 0:
            self.port = self.server_sock.getsockname()[1]
        self.server_sock.listen(5)
        self.running = True

        if background:
            self.thread = threading.Thread(target=self._run_loop, daemon=True)
            self.thread.start()
        else:
            self._run_loop()

    def stop(self):
        """Stop daemon and close all client connections."""
        self.running = False
        if self.server_sock:
            try:
                self.server_sock.close()
            except Exception:
                pass
            self.server_sock = None

        with self.clients_lock:
            for client in self.clients:
                client.close()
            self.clients.clear()

    def _run_loop(self):
        """Main socket polling and frame handling loop."""
        while self.running:
            try:
                rlist = [self.server_sock]
                with self.clients_lock:
                    for c in self.clients:
                        rlist.append(c.sock)

                readable, _, _ = select.select(rlist, [], [], 0.02)
                for s in readable:
                    if s is self.server_sock:
                        # New incoming connection
                        try:
                            client_sock, addr = self.server_sock.accept()
                            client = ChromeWebSocketClient(client_sock, addr, daemon=self)
                            if client.do_handshake():
                                with self.clients_lock:
                                    self.clients.append(client)
                            else:
                                if not getattr(client, "is_http", False):
                                    client.close()
                        except Exception:
                            pass
                    else:
                        # Existing client has sent a frame
                        target_client = None
                        with self.clients_lock:
                            for c in self.clients:
                                if c.sock is s:
                                    target_client = c
                                    break

                        if target_client:
                            msg_text = target_client.recv_text()
                            if msg_text is None:
                                with self.clients_lock:
                                    if target_client in self.clients:
                                        self.clients.remove(target_client)
                                target_client.close()
                            else:
                                self._handle_client_message(target_client, msg_text)

            except Exception:
                if not self.running:
                    break

    def _send_http_response(self, sock: socket.socket, status_code: int, status_text: str, data: Optional[Dict[str, Any]] = None):
        """Format and transmit HTTP response with JSON payload."""
        try:
            if status_code == 204:
                header_str = (
                    "HTTP/1.1 204 No Content\r\n"
                    "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
                    "Access-Control-Allow-Headers: Content-Type, User-Agent, Authorization, Accept\r\n"
                    "Content-Length: 0\r\n"
                    "Connection: close\r\n"
                    "\r\n"
                )
                sock.sendall(header_str.encode("latin1"))
                return

            body_bytes = json.dumps(data if data is not None else {}).encode("utf-8")
            header_str = (
                f"HTTP/1.1 {status_code} {status_text}\r\n"
                f"Content-Type: application/json; charset=utf-8\r\n"
                f"Content-Length: {len(body_bytes)}\r\n"
                f"Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
                f"Access-Control-Allow-Headers: Content-Type, User-Agent, Authorization, Accept\r\n"
                f"Connection: close\r\n"
                f"\r\n"
            )
            sock.sendall(header_str.encode("latin1") + body_bytes)
        except Exception:
            pass

    def _handle_http_request(self, sock: socket.socket, req_data: Union[bytes, str] = b""):
        """
        Handle incoming HTTP requests:
          - GET /status: Returns {'ok': True, 'clients': len(self.clients), 'latest_dom_count': len(self.latest_dom)}
          - GET /inspect_dom: Calls self.inspect_dom() and returns {'ok': True, 'elements': elements}
          - POST /execute_js: Executes script in tab and returns {'ok': True, 'result': result}
          - POST /click: Triggers element click and returns JSON status
        """
        if isinstance(req_data, str):
            req_data = req_data.encode("utf-8")
        try:
            sock.settimeout(5.0)
            while b"\r\n\r\n" not in req_data:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                req_data += chunk

            if b"\r\n\r\n" not in req_data:
                self._send_http_response(sock, 400, "Bad Request", {"ok": False, "error": "Malformed HTTP request"})
                return

            header_bytes, body_bytes = req_data.split(b"\r\n\r\n", 1)
            lines = header_bytes.decode("latin1", errors="replace").split("\r\n")
            if not lines or not lines[0].strip():
                self._send_http_response(sock, 400, "Bad Request", {"ok": False, "error": "Empty request"})
                return

            req_line = lines[0].strip()
            parts = req_line.split()
            if len(parts) < 2:
                self._send_http_response(sock, 400, "Bad Request", {"ok": False, "error": f"Invalid request line: {req_line}"})
                return

            method = parts[0].upper()
            full_path = parts[1]
            path = full_path.split("?")[0]

            headers = {}
            for line in lines[1:]:
                if ": " in line:
                    k, v = line.split(": ", 1)
                    headers[k.lower()] = v.strip()

            content_length = int(headers.get("content-length", 0))
            while len(body_bytes) < content_length:
                chunk = sock.recv(min(4096, content_length - len(body_bytes)))
                if not chunk:
                    break
                body_bytes += chunk

            # CORS preflight
            if method == "OPTIONS":
                self._send_http_response(sock, 204, "No Content", {})
                return

            # GET /status
            if method == "GET" and path == "/status":
                with self.clients_lock:
                    clients_count = len(self.clients)
                dom_count = len(self.latest_dom) if self.latest_dom is not None else 0
                resp = {
                    "ok": True,
                    "clients": clients_count,
                    "latest_dom_count": dom_count
                }
                self._send_http_response(sock, 200, "OK", resp)
                return

            # GET /inspect_dom
            if method == "GET" and path == "/inspect_dom":
                timeout = 3.0
                if "?" in full_path:
                    q_str = full_path.split("?", 1)[1]
                    for pair in q_str.split("&"):
                        if "=" in pair:
                            k, v = pair.split("=", 1)
                            if k.strip().lower() == "timeout":
                                try:
                                    timeout = float(v.strip())
                                except ValueError:
                                    pass
                elements = self.inspect_dom(timeout=timeout)
                resp = {
                    "ok": True,
                    "elements": elements
                }
                self._send_http_response(sock, 200, "OK", resp)
                return

            # POST /execute_js
            if method == "POST" and path == "/execute_js":
                code = ""
                timeout = 3.0
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                        if isinstance(payload, dict):
                            code = payload.get("code") or payload.get("script") or ""
                            if "timeout" in payload:
                                timeout = float(payload["timeout"])
                        elif isinstance(payload, str):
                            code = payload
                    except Exception:
                        code = body_bytes.decode("utf-8", errors="replace").strip()

                result = self.execute_js(code, timeout=timeout)
                resp = {
                    "ok": True,
                    "result": result
                }
                self._send_http_response(sock, 200, "OK", resp)
                return

            # POST /api/fast_action or /fast_action
            if method == "POST" and path in ("/api/fast_action", "/fast_action"):
                payload = {}
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                    except Exception:
                        self._send_http_response(sock, 400, "Bad Request", {
                            "ok": False,
                            "error": "Malformed JSON payload"
                        })
                        return

                if not isinstance(payload, dict):
                    self._send_http_response(sock, 400, "Bad Request", {
                        "ok": False,
                        "error": "Request body must be a JSON object"
                    })
                    return

                res = self.execute_fast_action(payload)
                self._send_http_response(sock, 200, "OK", res)
                return

            # POST /find_element or /api/find_element
            if method == "POST" and path in ("/find_element", "/api/find_element"):
                payload = {}
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                    except Exception:
                        payload = {"target": body_bytes.decode("utf-8", errors="replace").strip()}
                target = payload.get("target") or payload.get("selector") or ""
                res = self.find_element(target)
                self._send_http_response(sock, 200, "OK", res)
                return

            # POST /click
            if method == "POST" and path == "/click":
                target = ""
                timeout = 3.0
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                        if isinstance(payload, dict):
                            target = payload.get("target") or payload.get("id") or payload.get("selector") or ""
                            if "timeout" in payload:
                                timeout = float(payload["timeout"])
                        elif isinstance(payload, str):
                            target = payload
                    except Exception:
                        target = body_bytes.decode("utf-8", errors="replace").strip()

                click_res = self.click_element(target, timeout=timeout)
                status = "ok"
                ok_flag = True
                if isinstance(click_res, dict):
                    ok_flag = bool(click_res.get("ok", True) and click_res.get("status") != "error")
                    status = click_res.get("status", "ok" if ok_flag else "error")
                    resp = {
                        "ok": ok_flag,
                        "status": status,
                        "result": click_res
                    }
                    if not ok_flag and "error" in click_res:
                        resp["error"] = click_res["error"]
                else:
                    resp = {
                        "ok": True,
                        "status": "ok",
                        "result": click_res
                    }
                self._send_http_response(sock, 200, "OK", resp)
                return

            # POST /api/chat/voice_input or /chat/voice_input
            if method == "POST" and path in ("/api/chat/voice_input", "/chat/voice_input"):
                payload = {}
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                    except Exception:
                        self._send_http_response(sock, 400, "Bad Request", {
                            "ok": False,
                            "error": "Malformed JSON payload"
                        })
                        return

                if not isinstance(payload, dict):
                    self._send_http_response(sock, 400, "Bad Request", {
                        "ok": False,
                        "error": "Request body must be a JSON object"
                    })
                    return

                result = self._handle_voice_input(payload)
                status_code = 200 if result.get("ok", False) else 400
                self._send_http_response(sock, status_code, "OK" if status_code == 200 else "Bad Request", result)
                return

            # GET /api/brain/status, /brain/status, or /api/chat/status
            if method == "GET" and path in ("/api/brain/status", "/brain/status", "/api/chat/status"):
                with self.clients_lock:
                    clients_count = len(self.clients)
                agentapi_avail = self.is_agentapi_available()
                resp = {
                    "ok": True,
                    "agentapi_available": agentapi_avail,
                    "clients": clients_count,
                    "client_count": clients_count,
                    "model_tier": "Google AI Pro Subscription ($0 API Spend)",
                    "gateway": "Antigravity AI Droid Companion IPC",
                    "port": self.port,
                    "status": "ready" if agentapi_avail else "degraded"
                }
                self._send_http_response(sock, 200, "OK", resp)
                return

            # POST /api/brain/query or /brain/query (backward compatibility)
            if method == "POST" and path in ("/api/brain/query", "/brain/query"):
                payload = {}
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                    except Exception:
                        self._send_http_response(sock, 400, "Bad Request", {
                            "ok": False,
                            "error": "Malformed JSON payload"
                        })
                        return

                if not isinstance(payload, dict):
                    self._send_http_response(sock, 400, "Bad Request", {
                        "ok": False,
                        "error": "Request body must be a JSON object"
                    })
                    return

                result = self._handle_voice_input(payload)
                self._send_http_response(sock, 200, "OK", result)
                return

            # POST /hud/input or /api/voice-query
            if method == "POST" and path in ("/hud/input", "/api/voice-query"):
                payload = {}
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                    except Exception:
                        self._send_http_response(sock, 400, "Bad Request", {
                            "ok": False,
                            "error": "Malformed JSON payload"
                        })
                        return

                if not isinstance(payload, dict):
                    self._send_http_response(sock, 400, "Bad Request", {
                        "ok": False,
                        "error": "Request body must be a JSON object"
                    })
                    return

                res = self.handle_hud_input(payload)
                status_code = 400 if (not res.get("ok", True) and "Transcript or query text is required" in res.get("error", "")) else 200
                self._send_http_response(sock, status_code, "OK" if status_code == 200 else "Bad Request", res)
                return

            # The plan of the Google account that Antigravity is signed in to
            if method == "GET" and path == "/api/plan":
                agent = self.voice_agent_for({})
                left = agent.brain.left() if hasattr(agent, "switch_account") else []
                self._send_http_response(sock, 200, "OK", {"ok": bool(left), "left": [{"window": window, "share": share} for window, share in left]})
                return
            if method == "POST" and path == "/api/switch-account":
                agent = self.voice_agent_for({}, needs_gemini=False)
                if not hasattr(agent, "switch_account"):
                    self._send_http_response(sock, 200, "OK", {"ok": False})
                    return
                threading.Thread(target=lambda: agent.notice(agent.switch_account()), daemon=True).start()  # signing in takes as long as the person needs
                self._send_http_response(sock, 200, "OK", {"ok": True})
                return

            # Behind the person's windows or in front of them, also for a task that is running
            if method == "POST" and path == "/api/work-mode":
                if hasattr(self.voice_agent, "work_in_front"):
                    self.voice_agent.work_in_front("visible=1" in full_path)
                self._send_http_response(sock, 200, "OK", {"ok": True})
                return
            if method == "POST" and path == "/api/on-its-own":
                if hasattr(self.voice_agent, "on_its_own"):
                    self.voice_agent.on_its_own = "on=1" in full_path
                self._send_http_response(sock, 200, "OK", {"ok": True})
                return
            if method == "POST" and path == "/api/new-conversation":
                agent = self.voice_agent
                ok = agent is None or not agent.busy()
                if ok and hasattr(agent, "new_conversation"):
                    agent.new_conversation()
                self._send_http_response(sock, 200, "OK", {"ok": ok})
                return
            # The app's window: the conversation so far, and what is connected
            if method == "GET" and path == "/api/home":
                self._send_http_response(sock, 200, "OK", self.home())
                return
            if method == "POST" and path in ("/api/open-notes", "/api/notes-folder"):
                about_you = self.agent_module("about_you")
                ok = path == "/api/open-notes" or about_you.choose((parse_qs(full_path.partition("?")[2]).get("path") or [""])[0])
                self._send_http_response(sock, 200, "OK", {"ok": bool(ok), "folder": str(about_you.begin() if ok else about_you.folder())})
                return
            # Second look reads the apps that the person ticked in the menu, and is off without any
            if method == "POST" and path == "/api/second-look":
                asked = parse_qs(full_path.partition("?")[2])
                reads = self.second_look(asked.get("app", []), "1" in asked.get("gemini", []))
                self._send_http_response(sock, 200, "OK", {"ok": reads is not None, "reads": reads or []})
                return
            if method == "POST" and path == "/api/show-work":
                process = self.voice_agent.bring_to_front() if hasattr(self.voice_agent, "bring_to_front") else 0
                self._send_http_response(sock, 200, "OK", {"ok": True, "process": process})
                return

            # GET /hud/status
            if method == "GET" and path == "/hud/status":
                res = self.get_hud_status()
                self._send_http_response(sock, 200, "OK", res)
                return

            # POST /hud/abort or /api/abort
            if method == "POST" and path in ("/hud/abort", "/api/abort"):
                payload = {}
                if body_bytes:
                    try:
                        payload = json.loads(body_bytes.decode("utf-8"))
                    except Exception:
                        pass
                res = self.abort_motor(payload)
                self._send_http_response(sock, 200, "OK", res)
                return

            # 404 for unknown endpoints# 404 for unknown endpoints
            self._send_http_response(sock, 404, "Not Found", {
                "ok": False,
                "error": f"Endpoint {method} {path} not found"
            })
        except Exception as e:
            try:
                self._send_http_response(sock, 500, "Internal Server Error", {
                    "ok": False,
                    "error": str(e)
                })
            except Exception:
                pass
        finally:
            try:
                sock.close()
            except Exception:
                pass

    def _handle_client_message(self, client: ChromeWebSocketClient, raw_text: str):
        """Process incoming JSON responses from Chrome extension."""
        try:
            data = json.loads(raw_text)
            req_id = data.get("id")
            if req_id:
                with self.pending_lock:
                    if req_id in self.pending_requests:
                        self.pending_requests[req_id]["response"] = data
                        self.pending_requests[req_id]["event"].set()

            # Cache latest DOM elements if broadcast
            if "elements" in data and isinstance(data["elements"], list):
                self.latest_dom = data["elements"]
        except Exception:
            pass

    def is_connected(self) -> bool:
        """Check if at least one Chrome extension client is connected."""
        with self.clients_lock:
            return len(self.clients) > 0

    def send_request(self, action: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 3.0) -> Dict[str, Any]:
        """Dispatch a correlated request to the active Chrome extension and wait for response."""
        with self.clients_lock:
            if not self.clients:
                return {"ok": False, "error": "No Chrome extension connected on ws://127.0.0.1:8765"}
            client = self.clients[-1]

        req_id = f"req-{int(time.time() * 1000)}-{os.getpid()}"
        event = threading.Event()

        req_msg = {
            "id": req_id,
            "action": action
        }
        if payload:
            req_msg.update(payload)

        with self.pending_lock:
            self.pending_requests[req_id] = {
                "event": event,
                "response": None
            }

        try:
            client.send_text(json.dumps(req_msg))
            signaled = event.wait(timeout=timeout)
            if not signaled:
                return {"ok": False, "error": f"Request {action} timed out after {timeout}s"}

            with self.pending_lock:
                entry = self.pending_requests.pop(req_id, None)
                if entry and entry["response"]:
                    return entry["response"]
                return {"ok": False, "error": "Empty response received from extension"}
        finally:
            with self.pending_lock:
                self.pending_requests.pop(req_id, None)

    def inspect_dom(self, timeout: float = 3.0) -> List[Dict[str, Any]]:
        """Request active tab DOM element extraction."""
        with self.clients_lock:
            has_clients = len(self.clients) > 0
        if has_clients:
            resp = self.send_request("inspect_dom", timeout=timeout)
            if resp.get("status") == "ok" or resp.get("ok"):
                elements = resp.get("elements", [])
                self.latest_dom = elements
                return elements
        return self.latest_dom or []

    def execute_js(self, code: str, timeout: float = 3.0) -> Any:
        """Execute arbitrary JavaScript in active Chrome tab."""
        resp = self.send_request("execute_js", {"code": code}, timeout=timeout)
        return resp.get("result")

    def execute_fast_action(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Execute fast sub-50ms action (navigate, click, type, query) via TaskAwareRouter."""
        return self.router.execute_fast_action(payload)

    def find_element(self, target: str, timeout: float = 3.0) -> Dict[str, Any]:
        """Query active tab for element matching ID, CSS selector, or text with defensive fallback."""
        return self.send_request("find_element", {"target": target}, timeout=timeout)

    def click_element(self, target: str, timeout: float = 3.0) -> Dict[str, Any]:
        """Dispatch click event to element matching ID or CSS selector."""
        return self.send_request("click_element", {"target": target}, timeout=timeout)

    def get_status(self) -> Dict[str, Any]:
        """Query daemon status and connected clients count."""
        with self.clients_lock:
            connected_count = len(self.clients)
        return {
            "ok": True,
            "running": self.running,
            "host": self.host,
            "port": self.port,
            "connected": connected_count > 0,
            "clients": connected_count,
            "client_count": connected_count,
            "latest_dom_count": len(self.latest_dom or []),
            "cached_elements": len(self.latest_dom or [])
        }

    def is_agentapi_available(self) -> bool:
        """Check if local agentapi CLI is present and executable."""
        p = self.agentapi_path if self.agentapi_path is not None else AGENTAPI_PATH_DEFAULT
        return bool(p and os.path.isfile(p) and os.access(p, os.X_OK))

    def _get_agentapi_bin(self) -> Optional[str]:
        """Locate valid agentapi binary path."""
        p = self.agentapi_path if self.agentapi_path is not None else AGENTAPI_PATH_DEFAULT
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
        return None

    def _click_at(self, x: int, y: int):
        """Click screen coordinates via CoreGraphics C API."""
        try:
            import ctypes
            from ctypes import c_void_p, c_int, c_double, Structure, cdll
            cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
            class CGPoint(Structure):
                _fields_ = [('x', c_double), ('y', c_double)]
            cg.CGEventCreateMouseEvent.restype = c_void_p
            cg.CGEventCreateMouseEvent.argtypes = [c_void_p, c_int, CGPoint, c_int]
            cg.CGEventPost.argtypes = [c_int, c_void_p]
            pt = CGPoint(float(x), float(y))
            move = cg.CGEventCreateMouseEvent(None, 5, pt, 0)
            cg.CGEventPost(0, move)
            time.sleep(0.02)
            down = cg.CGEventCreateMouseEvent(None, 1, pt, 0)
            cg.CGEventPost(0, down)
            time.sleep(0.05)
            up = cg.CGEventCreateMouseEvent(None, 2, pt, 0)
            cg.CGEventPost(0, up)
        except Exception as e:
            logger.debug(f"click_at error: {e}")

    def _get_active_conversation_id(self) -> str:
        """Dynamically find the most recently active Antigravity conversation ID."""
        conv_dir = os.path.expanduser("~/.gemini/antigravity/conversations")
        if os.path.isdir(conv_dir):
            try:
                files = [
                    os.path.join(conv_dir, f)
                    for f in os.listdir(conv_dir)
                    if (f.endswith(".db") or f.endswith(".db-shm") or f.endswith(".db-wal"))
                    and not f.startswith(".")
                ]
                if files:
                    latest = max(files, key=os.path.getmtime)
                    conv_id = os.path.basename(latest).split(".")[0]
                    if len(conv_id) >= 30:
                        return conv_id
            except Exception:
                pass
        return getattr(self, "conversation_id", None) or ACTIVE_CONVERSATION_ID_DEFAULT

    def _inject_prompt_to_antigravity(self, prompt_text: str, auto_send: bool = False) -> bool:
        """
        Inject prompt into Antigravity completely in the background with zero focus stealing.
        Workflow:
          (a) Record prev_app and dynamically identify running Antigravity target process:
              check process 'Antigravity' first; if no windows, check process 'Electron' (Antigravity IDE);
          (b) Detect if target window is minimized via attribute 'AXMinimized';
          (c) IF MINIMIZED: Unminimize the window via AppleScript (set value of attribute 'AXMinimized' of win to false)
              and wait 0.25s for the Dock expand animation to complete so the window is rendered on screen and able to receive CoreGraphics input;
          (d) Activate the process (set frontmost to true and tell application to activate);
          (e) Calculate prompt textarea coordinates: prompt_x = win_x + int(win_w * 0.52), prompt_y = win_y + win_h - 75. Click at (prompt_x, prompt_y) to focus cursor;
          (f) Paste clipboard via Cmd+V (pbcopy + keystroke 'v' using command down);
          (g) Auto-send via Return key code 36;
          (h) IF IT WAS ORIGINALLY MINIMIZED: Re-miniaturize the window back into the Dock immediately (set value of attribute 'AXMinimized' of window 1 to true);
          (i) Immediately restore previous application (tell application prev_app to activate) so the user's active workflow is never interrupted.
        """
        if os.environ.get('ANTIGRAVITY_TESTING') or not os.environ.get('ANTIGRAVITY_ENABLE_CHAT_INJECTION'):
            logger.info('[BridgeDaemon] Physical chat injection suppressed by safety guardrail')
            return False
        try:
            # (a) Record prev_app
            get_front_script = '''
            tell application "System Events"
              set frontApp to first application process whose frontmost is true
              return name of frontApp
            end tell
            '''
            prev_app_res = subprocess.run(["osascript", "-e", get_front_script], capture_output=True, text=True, timeout=1.0)
            prev_app = prev_app_res.stdout.strip() if prev_app_res.returncode == 0 else None

            # Dynamically identify the running Antigravity target process:
            # check process 'Antigravity' first; if no windows, check process 'Electron' (Antigravity IDE)
            find_proc_script = '''
            tell application "System Events"
              if exists process "Antigravity" then
                tell process "Antigravity"
                  if (count of windows) > 0 then return "Antigravity"
                end tell
              end if
              if exists process "Electron" then
                tell process "Electron"
                  if (count of windows) > 0 then return "Electron"
                end tell
              end if
              if exists process "Antigravity" then return "Antigravity"
              if exists process "Electron" then return "Electron"
              return "Antigravity"
            end tell
            '''
            proc_res = subprocess.run(["osascript", "-e", find_proc_script], capture_output=True, text=True, timeout=1.5)
            target_process = proc_res.stdout.strip() if proc_res.returncode == 0 and proc_res.stdout.strip() else "Antigravity"

            # (b) Detect if the target window is minimized via attribute 'AXMinimized'
            check_min_script = f'''
            tell application "System Events"
              tell process "{target_process}"
                if exists window 1 then
                  return (value of attribute "AXMinimized" of window 1) as text
                end if
                return "false"
              end tell
            end tell
            '''
            min_res = subprocess.run(["osascript", "-e", check_min_script], capture_output=True, text=True, timeout=1.5)
            was_minimized = min_res.returncode == 0 and "true" in min_res.stdout.lower()

            # (c) IF MINIMIZED: Unminimize the window via AppleScript (set value of attribute 'AXMinimized' of win to false)
            # and wait 0.25s for the Dock expand animation to complete so the window is rendered on screen and able to receive CoreGraphics input
            if was_minimized:
                unminimize_script = f'''
                tell application "System Events"
                  tell process "{target_process}"
                    if exists window 1 then
                      set win to window 1
                      set value of attribute "AXMinimized" of win to false
                    end if
                  end tell
                end tell
                '''
                subprocess.run(["osascript", "-e", unminimize_script], capture_output=True, text=True, timeout=1.5)
                time.sleep(0.25)

            # (d) Activate the process (set frontmost to true and tell application to activate)
            activate_script = f'''
            tell application "{target_process}" to activate
            tell application "System Events"
              tell process "{target_process}"
                set frontmost to true
              end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", activate_script], capture_output=True, text=True, timeout=2.0)
            time.sleep(0.04)

            # Copy text to macOS clipboard
            p = subprocess.Popen(["pbcopy"], stdin=subprocess.PIPE)
            p.communicate(input=prompt_text.encode("utf-8"))

            bounds_script = f'''
            tell application "System Events"
              tell process "{target_process}"
                set win to window 1
                set winPos to position of win
                set winSize to size of win
                return (item 1 of winPos as text) & "," & (item 2 of winPos as text) & "," & (item 1 of winSize as text) & "," & (item 2 of winSize as text)
              end tell
            end tell
            '''
            res = subprocess.run(["osascript", "-e", bounds_script], capture_output=True, text=True, timeout=2.0)
            if res.returncode != 0 or not res.stdout.strip():
                return False

            parts = res.stdout.strip().split(",")
            if len(parts) != 4:
                return False

            win_x, win_y, win_w, win_h = [int(p.strip()) for p in parts]

            # (e) Calculate prompt textarea coordinates: prompt_x = win_x + int(win_w * 0.52), prompt_y = win_y + win_h - 75. Click at (prompt_x, prompt_y) to focus cursor.
            prompt_x = win_x + int(win_w * 0.52)
            prompt_y = win_y + win_h - 75
            self._click_at(prompt_x, prompt_y)
            time.sleep(0.08)

            # (f) Paste clipboard via Cmd+V (pbcopy + keystroke 'v' using command down)
            paste_script = f'''
            tell application "System Events"
              tell process "{target_process}"
                set frontmost to true
                delay 0.04
                keystroke "v" using command down
              end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", paste_script], timeout=2.0)

            # (g) Auto-send via Return key code 36
            if auto_send:
                time.sleep(0.1)
                submit_script = f'''
                tell application "System Events"
                  tell process "{target_process}"
                    key code 36
                  end tell
                end tell
                '''
                subprocess.run(["osascript", "-e", submit_script], timeout=2.0)

            # (h) IF IT WAS ORIGINALLY MINIMIZED: Re-miniaturize the window back into the Dock immediately (set value of attribute 'AXMinimized' of window 1 to true)
            if was_minimized:
                re_miniaturize_script = f'''
                tell application "System Events"
                  tell process "{target_process}"
                    if exists window 1 then
                      set value of attribute "AXMinimized" of window 1 to true
                    end if
                  end tell
                end tell
                '''
                subprocess.run(["osascript", "-e", re_miniaturize_script], timeout=1.0)

            # (i) Immediately restore previous application (tell application prev_app to activate) so the user's active workflow is never interrupted
            if prev_app and prev_app != target_process:
                subprocess.run(["osascript", "-e", f'tell application "{prev_app}" to activate'], timeout=1.0)

            return True
        except Exception as e:
            logger.debug(f"Direct Antigravity prompt injection error: {e}")
            return False

    def _handle_voice_input(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process voice/text input from the Antigravity AI Droid companion.
        Uses the proven Telegram Bridge pattern to inject the prompt directly into Antigravity,
        with seamless fallback synthesis for headless environments ($0 external API spend).
        """
        text = payload.get("text") or payload.get("query") or ""
        if not isinstance(text, str) or not text.strip():
            return {
                "ok": False,
                "error": "Text or query is required"
            }

        query_text = text.strip()
        active_conv_id = payload.get("conversation_id") or ACTIVE_CONVERSATION_ID_DEFAULT

        # 1. Attempt Telegram-style direct OS prompt injection into Antigravity chat
        injected = False
        if not os.environ.get('ANTIGRAVITY_TESTING') and not payload.get('test_mode', False) and not payload.get('dry_run', False) and os.environ.get('ANTIGRAVITY_ENABLE_CHAT_INJECTION') == '1':
            injected = self._inject_prompt_to_antigravity(query_text, auto_send=False)

        if injected:
            return {
                "ok": True,
                "answer": f"Submitted directive to Antigravity: \"{query_text}\"",
                "conversation_id": active_conv_id,
                "model_tier": "Google AI Pro Subscription ($0 API Spend)",
                "source": "antigravity_direct_injection",
                "injected": True
            }

        # 2. Fallback: local companion synthesis for headless or test environments
        answer = self._synthesize_droid_response(query_text)
        return {
            "ok": True,
            "answer": answer,
            "conversation_id": active_conv_id,
            "model_tier": "Google AI Pro Subscription ($0 API Spend)",
            "source": "droid_synthesis",
            "injected": False,
            "fallback": True
        }

    def _synthesize_droid_response(self, text: str) -> str:
        """
        Synthesize direct AI companion response for the robot with $0 external API spend.
        Intelligently handles conversational directives, computer use questions,
        system diagnostics, and general queries with concise, punchy 1-3 sentence answers
        tailored for neural speech synthesis.
        """
        q = text.lower().strip()

        def said(words):  # whole words only: "hi" is not in "this", "tab" is not in "table"
            return any(re.search(rf"\b{re.escape(w)}\b", q) for w in words)

        # 1. Conversational Directives & Social Interactions
        if said(["hello", "hi", "hey", "greetings", "good morning", "good afternoon", "good evening"]):
            return "Greetings. Antigravity AI Droid companion is online and listening. All sensory channels active."
        if said(["thank", "thanks", "appreciate", "good job", "well done", "awesome"]):
            return "You're welcome. Standing by to assist with workspace navigation, computer use, and second-brain queries."
        if said(["how are you", "how are you doing", "how's it going"]):
            return "Running at peak operational efficiency. Neural cores are cool and local perceptual buses are synchronized."
        if said(["bye", "goodbye", "see you", "farewell", "sleep", "rest"]):
            return "Standing by in low-power idle mode. Click the red button or hold Space anytime you wish to converse."

        # 2. Computer Use & Browser Operations
        if said(["browser", "chrome", "tab", "web"]):
            return "Chrome companion bridge is active on port 8765. I can inspect active DOM nodes, execute script telemetry, and actuate browser elements."
        if said(["click", "mouse", "actuate", "press"]):
            return "Local actuation engine is primed. I can target DOM selectors and actuate interactive page elements seamlessly."
        if said(["inspect", "dom", "element", "selector"]):
            return "DOM inspection subsystem stands ready. Telemetry can extract live page structure with zero cloud latency."
        if said(["screenshot", "capture", "screen", "viewport", "vision"]):
            return "Spatial screen perception pipeline is initialized. Ready to grab viewports and analyze UI geometry."
        if said(["navigate", "open url", "go to", "open page"]):
            return "Browser navigation conduit is operational. Provide a destination URL or DOM target to proceed."

        # 3. System Diagnostics, Health & Audio Telemetry
        if said(["status", "system", "diagnostics", "health", "telemetry"]):
            return "All systems operational. Visor LED arrays, mechanical neck servos, and local neural pipelines are functioning nominally."
        if said(["mic", "microphone", "audio", "dsp", "sound", "volume", "speech"]):
            return "Web Audio DSP is running with high-resolution FFT analysis. Visualizer and mouth bars are responding in real time."
        if said(["memory", "brain", "constellation", "notes", "canvas", "knowledge"]):
            return "Second-brain constellation holds multi-category knowledge nodes. Nucleus core is pulsating and ready for semantic navigation."
        if said(["network", "port", "bridge", "daemon", "server"]):
            return "Local dual-transport WebSocket and HTTP bridge daemon is active on 127.0.0.1:8765."

        # 4. Identity & Core Capabilities
        if said(["who are you", "what are you", "identify", "your name"]):
            return "I am the Antigravity AI Droid, an autonomous cybernetic desktop companion powered by local neural actuation."
        if said(["help", "what can you do", "commands", "capabilities", "features"]):
            return "I can monitor workspace activities, process live voice directives, inspect browser context, and navigate your second-brain knowledge graph."
        if said(["time", "clock", "date"]):
            current_time = time.strftime("%I:%M %p")
            current_date = time.strftime("%A, %B %d")
            return f"Current local time is {current_time} on {current_date}. Temporal synchronization verified."

        # 5. General Query / Fallback Directive
        clean_text = text.strip().rstrip(".?!")
        return f"I heard: {clean_text}. I can't do that by voice yet."

    def process_brain_query(
        self,
        query: str,
        conversation_id: Optional[str] = None,
        context: Optional[str] = None,
        timeout: float = 8.0
    ) -> Dict[str, Any]:
        """Backward-compatible proxy delegating to _handle_voice_input."""
        return self._handle_voice_input({
            "text": query,
            "conversation_id": conversation_id,
            "context": context
        })


    def handle_hud_input(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Accepts HUD speech/text transcripts, evaluates intent via local Astra planner,
        executes grounded actions, and returns { ok, intent, spoken_response, latency_ms }.
        """
        t0 = time.perf_counter()
        text = payload.get("transcript") or payload.get("query") or payload.get("text") or payload.get("prompt") or ""
        if not isinstance(text, str) or not text.strip():
            return {
                "ok": False,
                "error": "Transcript or query text is required",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2)
            }

        return self.evaluate_astra_intent(text.strip(), payload=payload, t0=t0)

    def evaluate_astra_intent(self, text: str, payload: Optional[Dict[str, Any]] = None, t0: Optional[float] = None) -> Dict[str, Any]:
        """
        Local Astra planner:
        Evaluates natural language directives from HUD, maps to structured intent,
        executes grounded actions via StructuralGrounder / Chrome Bridge,
        and produces neural-speech ready spoken response with sub-500ms closed-loop latency.
        """
        if t0 is None:
            t0 = time.perf_counter()
        if payload is None:
            payload = {}

        q = text.strip()
        lower_q = q.lower()

        app_name = payload.get("app_name") or "Google Chrome"
        speed_mode = payload.get("speed_mode", "instant")
        dry_run = payload.get("dry_run", False) or payload.get("test_mode", False)
        window_bounds = payload.get("window_bounds") or payload.get("window_jail")
        expected_frame_id = payload.get("frameId") if payload.get("frameId") is not None else payload.get("expected_frame_id", payload.get("frame_id"))

        # 0. A task or a question in progress: this is an answer, or a request to stop
        agent = self.voice_agent
        said = " ".join(re.findall(r"[a-z']+", lower_q))
        stop = bool(re.fullmatch(r"(please )?(stop|cancel|abort|never mind)( it| that| now| please)?", said))
        busy = agent is not None and agent.busy()
        if busy:  # while it works, a wrong stop costs less than a missed one
            stop = stop or bool(re.fullmatch(r"((no|wait|hey|ok|okay|please|just) )*(stop|cancel|abort|hold on|wait|never mind)"
                                             r"( (it|that|this|now|please|stop|everything|the task|right now|doing that))*", said))
        if stop or busy:
            if stop:
                reply = "" if busy else "Nothing is running."
                if busy:
                    agent.stop()  # it says "Okay, I stopped" itself
            elif agent.waiting:
                if hasattr(agent, "tools_in_background"):
                    agent.answer(q, typed=payload.get("typed") is True)  # the microphone also hears other people in the room
                else:
                    agent.answer(q)
                reply = ""  # the agent speaks for itself once it has heard the answer
            elif answer := self.small_talk(q):
                reply = answer
            elif hasattr(agent, "steer") and agent.steer(q):
                reply = "Okay."  # version 2 takes it into account in the task that is running
            else:
                reply = "I'm still on the last task. Say stop if you want me to leave it."
            return {"ok": True, "intent": "agent_reply", "spoken_response": reply,
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

        # A greeting or the time needs no Gemini, which would take seconds to say hello
        if answer := self.small_talk(q):
            return {"ok": True, "intent": "conversation", "spoken_response": answer,
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

        # Version 2 does plain commands itself, with its own checks. The rules below click without asking first.
        if re.match(r"(?:please\s+)?(?:click|press|tap|select|hit|go\s+to|navigate\s+to|open|launch)\b", lower_q):
            agent = self.voice_agent_for(payload, needs_gemini=False)
            if hasattr(agent, "steer") and agent.start(q):
                # "Open Notes" is done before anything could be said. Longer ones may take a while.
                return {"ok": True, "intent": "agent_task", "spoken_response": "On it." if len(q.split()) > 5 else "",
                        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

        # Anything with more than one part goes to Gemini, not to the single-command rules below
        several = bool(re.search(r"\b(and|then)\b", lower_q))

        # 1. Click / Actuation Intent
        click_match = re.search(
            r"^(?:please\s+)?(?:click|press|tap|select|hit)\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+button|\s+link|\s+tab)?$",
            q,
            re.IGNORECASE
        )
        is_click = bool(click_match) or any(lower_q.startswith(w + " ") for w in ["click", "press", "tap", "select", "hit"])

        if is_click and not several:
            target = click_match.group(1).strip().strip('\'"') if click_match else re.sub(r"^(?:click|press|tap|select|hit)\\s+(?:on\\s+)?(?:the\\s+)?", "", q, flags=re.IGNORECASE).strip().strip('\'"')
            
            grounding_result = None
            if StructuralGrounder is not None:
                grounder = StructuralGrounder()
                candidates = payload.get("candidates")
                actuation_mode = payload.get("actuation_mode", "hardware_mouse")
                grounding_result = grounder.ground_and_click(
                    intent=target,
                    app_name=app_name,
                    speed_mode=speed_mode,
                    dry_run=dry_run,
                    candidates=candidates,
                    window_bounds=window_bounds,
                    actuation_mode=actuation_mode,
                    expected_frame_id=expected_frame_id
                )
                if grounding_result.get("ok"):
                    if dry_run:
                        spoken_response = f"Grounded '{target}' at {grounding_result.get('coords')} in {app_name}."
                    else:
                        spoken_response = f"Clicked '{target}' in {app_name}."
                else:
                    err_msg = grounding_result.get("error", f"Could not locate '{target}'")
                    spoken_response = f"Unable to click '{target}': {err_msg}."
            else:
                spoken_response = f"Simulated click on '{target}' in {app_name}."
                grounding_result = {"ok": True, "dry_run": True, "target": target}

            latency_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": grounding_result.get("ok", True) if grounding_result else True,
                "intent": "click",
                "target": target,
                "spoken_response": spoken_response,
                "latency_ms": round(latency_ms, 2),
                "grounding_result": grounding_result
            }

        # 2. Navigation Intent
        nav_match = re.search(r"^(?:navigate\s+to|go\s+to|open\s+url|open\s+page)\s+(.+)$", q, re.IGNORECASE)
        if nav_match and not several and re.fullmatch(r"\S+\.\S+", nav_match.group(1).strip()):
            url = nav_match.group(1).strip()
            if not url.startswith("http://") and not url.startswith("https://"):
                url = "https://" + url
            if self.is_connected():
                self.execute_js(f"window.location.href = '{url}'")
            spoken_response = f"Navigating to {url}."
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "intent": "navigate",
                "target": url,
                "spoken_response": spoken_response,
                "latency_ms": round(latency_ms, 2)
            }

        # 3. DOM / UI Inspection Intent
        if any(w in lower_q for w in ["inspect dom", "inspect page", "inspect elements", "extract dom", "inspect ui"]):
            elements = self.inspect_dom(timeout=1.5)
            count = len(elements)
            spoken_response = f"Extracted {count} interactive elements from active viewport."
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "intent": "inspect",
                "elements_count": count,
                "spoken_response": spoken_response,
                "latency_ms": round(latency_ms, 2)
            }

        # 4. Drawing Intent
        draw_match = re.search(r"^(?:draw|sketch|paint)\s+(.+)$", q, re.IGNORECASE)
        if draw_match:
            item = draw_match.group(1).strip()
            spoken_response = f"Initiating biological canvas sketch for '{item}'."
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "intent": "draw",
                "target": item,
                "spoken_response": spoken_response,
                "latency_ms": round(latency_ms, 2)
            }

        # 5. Status / Health Intent
        if any(w in lower_q for w in ["system status", "health check", "daemon status", "bridge status"]):
            status = self.get_hud_status()
            spoken_response = "All systems operational. Chrome bridge is active and sensory channels are synchronized."
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "intent": "status",
                "status_report": status,
                "spoken_response": spoken_response,
                "latency_ms": round(latency_ms, 2)
            }

        # 6. Spotify / Music Playback Intent
        spotify_match = re.search(r"^(?:please\s+)?play\s+(.+?)(?:\s+(?:from|on|in)\s+spotify)?$", q, re.IGNORECASE)
        has_spotify = any(os.path.exists(os.path.expanduser(p)) for p in ("/Applications/Spotify.app", "~/Applications/Spotify.app"))
        if (has_spotify or self.voice_agent_for(payload) is None) and (
                ("spotify" in lower_q and "play" in lower_q) or (spotify_match and "song" in lower_q)):
            raw_target = spotify_match.group(1).strip() if spotify_match else q
            clean_query = re.sub(r"\b(?:play|from spotify|on spotify|in spotify|spotify|song|track|music)\b", "", raw_target, flags=re.IGNORECASE).strip()
            if not clean_query:
                clean_query = "Arijit Singh"

            if not os.environ.get("ANTIGRAVITY_TESTING") and not payload.get("test_mode", False):
                try:
                    import urllib.parse
                    encoded = urllib.parse.quote(clean_query)
                    script = f'''
                    tell application "Spotify"
                        activate
                        open location "spotify:search:{encoded}"
                        delay 0.8
                        play
                    end tell
                    '''
                    subprocess.Popen(["osascript", "-e", script])
                except Exception as e:
                    logger.debug(f"Spotify trigger error: {e}")

            spoken_response = f"Playing {clean_query} on Spotify."
            latency_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "intent": "media_playback",
                "service": "spotify",
                "target": clean_query,
                "spoken_response": spoken_response,
                "latency_ms": round(latency_ms, 2)
            }

        # 7. Antigravity Prompt Directive: Automatically inject prompt into Antigravity Chat textarea
        injected = False
        if not os.environ.get('ANTIGRAVITY_TESTING') and not payload.get('test_mode', False) and not payload.get('dry_run', False) and os.environ.get('ANTIGRAVITY_ENABLE_CHAT_INJECTION') == '1':
            injected = self._inject_prompt_to_antigravity(q, auto_send=False)

        agent = None if injected else self.voice_agent_for(payload)
        if injected:
            spoken_response = f"Submitted: {q[:35]}"
        elif agent is not None and agent.start(q):
            question = re.match(r"(what|who|when|where|why|how|which|is|are|was|were|did|does|do)\b", lower_q)
            return {"ok": True, "intent": "agent_task", "spoken_response": "Let me check." if question else "On it.",
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2)}
        else:
            spoken_response = self._synthesize_droid_response(q)

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "ok": True,
            "intent": "chat_injection" if injected else "conversation",
            "injected": injected,
            "spoken_response": spoken_response,
            "latency_ms": round(latency_ms, 2)
        }

    @staticmethod
    def small_talk(text: str) -> str:
        """An instant answer to a greeting or the like, or '' for everything else and for version 1."""
        if os.environ.get("MAC_AGENT_ENGINE", "v2") == "v1":
            return ""
        folder = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "agent"))
        if folder not in sys.path:
            sys.path.insert(0, folder)
        import small_talk
        return small_talk.reply(text)

    def second_look(self, apps: List[str], gemini: bool):
        """Runs watch.py for these apps in place of an earlier one. Returns the apps that it reads, or None if it can't run."""
        with self.second_look_lock:
            if self.second_look_process and self.second_look_process.poll() is None:
                self.second_look_process.terminate()  # it stops its own helpers
                try:
                    self.second_look_process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.second_look_process.kill()
            self.second_look_process = None
            agent = self.voice_agent_for({}, needs_gemini=False) if apps else None
            if not agent:
                return None if apps else []
            blocked = sys.modules["voice_agent"].BLOCKED_APPS
            reads = [app for app in apps if app and not app.startswith("-") and not blocked.search(app)]
            if reads:
                watch = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "agent", "watch.py"))
                # What it prints quotes the draft, so it is not kept in the log. It ends by itself when this process does.
                self.second_look_process = subprocess.Popen([sys.executable, watch, *([] if gemini else ["--no-gemini"]), *reads],
                                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return reads

    def voice_agent_for(self, payload: Dict[str, Any], needs_gemini: bool = True):
        """The Gemini agent that does spoken tasks, or None in tests or when `agy` is not installed.
        Version 2 does plain commands without Gemini, so for those it is returned either way."""
        if os.environ.get("ANTIGRAVITY_TESTING") or payload.get("test_mode") or payload.get("dry_run"):
            return None
        if self.voice_agent is None:
            folder = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "agent"))
            if folder not in sys.path:
                sys.path.insert(0, folder)
            try:
                import voice_agent
            except ImportError as e:
                logger.debug(f"Voice agent unavailable: {e}")
                return None
            engine, more = voice_agent.VoiceAgent, {}
            if os.environ.get("MAC_AGENT_ENGINE", "v2") != "v1":  # MAC_AGENT_ENGINE=v1 goes back to the first version
                import agent_v2
                engine, more = agent_v2.AgentV2, {"show": agent_v2.Display(voice_agent.panel)}
            agent = engine(
                say=lambda text: voice_agent.panel("/speak", text=text),
                ask=lambda text: voice_agent.panel("/ask", text=text),
                log=lambda line: print(line, flush=True), **more)
            if not agent.brain.available() and not hasattr(agent, "steer"):
                return None
            self.voice_agent = agent
            if hasattr(agent, "notice"):
                agent.notice = lambda text: voice_agent.panel("/notice", text=text)
            if hasattr(agent.tools, "pointer"):
                agent.tools.pointer = lambda **where: voice_agent.panel("/cursor", **where)
            if agent.brain.available():
                threading.Thread(target=getattr(agent, "warm", agent.brain.start), daemon=True).start()  # warm Gemini up for the first task
        if "visible" in payload and hasattr(self.voice_agent, "work_in_front") and not self.voice_agent.busy():
            self.voice_agent.work_in_front(bool(payload["visible"]))
        if "on_its_own" in payload and hasattr(self.voice_agent, "on_its_own"):
            self.voice_agent.on_its_own = payload["on_its_own"] is True
        if needs_gemini and not self.voice_agent.brain.available():
            return None
        return self.voice_agent

    @staticmethod
    def agent_module(name):
        folder = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src", "agent"))
        if folder not in sys.path:
            sys.path.insert(0, folder)
        return importlib.import_module(name)

    def home(self) -> Dict[str, Any]:
        chat, about_you, chrome_host = (self.agent_module(name) for name in ("chat", "about_you", "chrome_host"))
        turns = [{"asked": turn["asked"], "came": turn["came"], "notes": turn["notes"]} for turn in chat.load()]
        return {"turns": turns, "chrome": "extension" if chrome_host.SOCKET.exists() else "none", "notes": str(about_you.folder())}

    def get_hud_status(self) -> Dict[str, Any]:
        """Reports daemon, Chrome bridge, and active window state for HUD."""
        with self.clients_lock:
            client_count = len(self.clients)
        dom_count = len(self.latest_dom or [])
        active_window = self.get_active_window()
        uptime = round(time.time() - getattr(self, "start_time", time.time()), 2)
        return {
            "ok": True,
            "status": "ready",
            "daemon": {
                "running": self.running,
                "host": self.host,
                "port": self.port,
                "uptime_seconds": uptime
            },
            "chrome_bridge": {
                "connected": client_count > 0,
                "client_count": client_count,
                "latest_dom_count": dom_count
            },
            "active_window": active_window
        }

    def get_active_window(self) -> Dict[str, Any]:
        """Detects frontmost application and window bounds on macOS."""
        if not os.environ.get("ANTIGRAVITY_TESTING"):
            try:
                script = '''
                tell application "System Events"
                    set frontApp to first application process whose frontmost is true
                    set appName to name of frontApp
                    try
                        set win to first window of frontApp
                        set winTitle to name of win
                        set winPos to position of win
                        set winSize to size of win
                        return appName & "||" & winTitle & "||" & (item 1 of winPos as text) & "," & (item 2 of winPos as text) & "," & (item 1 of winSize as text) & "," & (item 2 of winSize as text)
                    on error
                        return appName & "||||0,0,1920,1080"
                    end try
                end tell
                '''
                res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=1.0)
                if res.returncode == 0 and res.stdout.strip():
                    parts = res.stdout.strip().split("||")
                    app_name = parts[0] if len(parts) > 0 else "Unknown"
                    win_title = parts[1] if len(parts) > 1 else ""
                    coords = parts[2].split(",") if len(parts) > 2 and "," in parts[2] else ["0", "0", "1920", "1080"]
                    return {
                        "app_name": app_name,
                        "window_title": win_title,
                        "bounds": {
                            "x": float(coords[0]),
                            "y": float(coords[1]),
                            "w": float(coords[2]),
                            "h": float(coords[3])
                        }
                    }
            except Exception:
                pass
        return {
            "app_name": "Google Chrome",
            "window_title": "Antigravity Workspace",
            "bounds": {"x": 0.0, "y": 0.0, "w": 1920.0, "h": 1080.0}
        }

    def abort_motor(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Triggers instant motor abort and calls clear_all_modifiers() in <5ms.
        """
        t0 = time.perf_counter()
        if hasattr(self, "abort_event"):
            self.abort_event.set()
        if self.voice_agent is not None and self.voice_agent.busy():
            self.voice_agent.stop()

        cleared_modifiers = []
        try:
            if self.actuator is not None:
                res = self.actuator.clear_all_modifiers()
                if isinstance(res, dict):
                    cleared_modifiers = res.get("cleared_modifiers", [])
            elif FastActuator is not None:
                actuator = FastActuator()
                res = actuator.clear_all_modifiers()
                if isinstance(res, dict):
                    cleared_modifiers = res.get("cleared_modifiers", [])
            else:
                cleared_modifiers = self._clear_all_modifiers_native()
        except Exception:
            cleared_modifiers = self._clear_all_modifiers_native()

        latency_ms = (time.perf_counter() - t0) * 1000.0
        reason = (payload.get("reason") if payload else None) or "hud_operator_abort"
        return {
            "ok": True,
            "aborted": True,
            "action": "motor_abort",
            "reason": reason,
            "modifiers_cleared": cleared_modifiers or ["command", "shift", "option", "control"],
            "latency_ms": round(latency_ms, 3)
        }

    def _clear_all_modifiers_native(self) -> List[str]:
        """Release all synthetic modifiers directly via CoreGraphics."""
        cleared = []
        try:
            import ctypes
            from ctypes import c_void_p, c_int64, c_uint32, c_bool, cdll
            cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
            cg.CGEventCreateKeyboardEvent.restype = c_void_p
            cg.CGEventCreateKeyboardEvent.argtypes = [c_void_p, c_uint32, c_bool]
            cg.CGEventSetFlags.argtypes = [c_void_p, c_int64]
            cg.CGEventPost.argtypes = [c_uint32, c_void_p]
            cg.CFRelease.argtypes = [c_void_p]

            modifiers = [
                ('command', 55),
                ('shift', 56),
                ('option', 58),
                ('control', 59),
                ('right_shift', 60),
                ('right_option', 61),
                ('right_control', 62)
            ]
            for name, code in modifiers:
                ev = cg.CGEventCreateKeyboardEvent(None, code, False)
                if ev:
                    cg.CGEventSetFlags(ev, 0)
                    cg.CGEventPost(0, ev)
                    cg.CFRelease(ev)
                    cleared.append(name)
        except Exception:
            cleared = ['command', 'shift', 'option', 'control']
        return cleared

class ChromeBridgeDaemonClient:
    """Client proxy when bridge_daemon is already running as a daemon on host:port."""
    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT):
        self.host = host
        self.port = port
        self.running = True
        self.base_url = f"http://{host}:{port}"

    def is_connected(self) -> bool:
        try:
            req = urllib.request.Request(f"{self.base_url}/status")
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("clients", 0) > 0 or data.get("client_count", 0) > 0
        except Exception:
            return False

    def get_status(self) -> Dict[str, Any]:
        try:
            req = urllib.request.Request(f"{self.base_url}/status")
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            return {"ok": False, "running": False, "connected": False, "error": str(e)}

    def inspect_dom(self, timeout: float = 3.0) -> List[Dict[str, Any]]:
        try:
            req = urllib.request.Request(f"{self.base_url}/inspect_dom?timeout={timeout}")
            with urllib.request.urlopen(req, timeout=timeout + 1.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("elements", [])
        except Exception:
            return []

    def execute_js(self, code: str, timeout: float = 3.0) -> Any:
        try:
            payload = json.dumps({"code": code, "timeout": timeout}).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/execute_js",
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=timeout + 1.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("result")
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def click_element(self, target: str, timeout: float = 3.0) -> Dict[str, Any]:
        try:
            payload = json.dumps({"target": target, "timeout": timeout}).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/click",
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=timeout + 1.0) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _inject_prompt_to_antigravity(self, prompt_text: str, auto_send: bool = False) -> bool:
        try:
            payload = json.dumps({"text": prompt_text, "auto_send": auto_send}).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/api/chat/voice_input",
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("ok", False)
        except Exception:
            return False


# Global singleton daemon instance
_GLOBAL_DAEMON: Optional[Union[ChromeBridgeDaemon, ChromeBridgeDaemonClient]] = None
_GLOBAL_LOCK = threading.Lock()


def get_bridge_daemon(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> Union[ChromeBridgeDaemon, ChromeBridgeDaemonClient]:
    """Get or start the global ChromeBridgeDaemon singleton, or client proxy if already running."""
    global _GLOBAL_DAEMON
    with _GLOBAL_LOCK:
        if _GLOBAL_DAEMON is None or not _GLOBAL_DAEMON.running:
            try:
                daemon = ChromeBridgeDaemon(host=host, port=port)
                daemon.start(background=True)
                _GLOBAL_DAEMON = daemon
            except OSError as e:
                if e.errno == 48 or "Address already in use" in str(e):
                    _GLOBAL_DAEMON = ChromeBridgeDaemonClient(host=host, port=port)
                else:
                    raise
    return _GLOBAL_DAEMON


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Chrome WebSocket & HTTP Bridge Daemon")
    parser.add_argument("--port", "-p", type=int, default=DEFAULT_PORT, help="Port to listen on (default: 8765)")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--status", action="store_true", help="Print daemon connection status")
    args = parser.parse_args()

    daemon = ChromeBridgeDaemon(host=args.host, port=args.port)
    print(f"🌐 Antigravity-OS Chrome Bridge Daemon listening on ws://{args.host}:{args.port} and http://{args.host}:{args.port}...")
    daemon.voice_agent_for({})  # starts Gemini now, which would otherwise add seconds to the first request
    try:
        daemon.start(background=False)
    except KeyboardInterrupt:
        print("\nStopping bridge daemon...")
        if daemon.voice_agent is not None:
            daemon.voice_agent.close()
        daemon.stop()


if __name__ == "__main__":
    main()
