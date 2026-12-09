#!/usr/bin/env python3
"""
🌐 ChromeCDPInspector: Dual-Engine DOM & Accessibility Perception
Antigravity-OS Perception Subsystem (Engine B)

Inspects interactive elements of web applications running inside Google Chrome
via Chrome DevTools Protocol (CDP) WebSocket evaluation on port 9222.
Gracefully falls back to AppleScript Chrome JavaScript execution if CDP is not enabled.
Translates browser viewport coordinates to global macOS screen coordinates:
    screen_x = window_x + viewport_x
    screen_y = window_y + viewport_y
"""

import sys
import os
import json
import socket
import ssl
import time
import base64
import struct
import argparse
import subprocess
from urllib.parse import urlparse
import urllib.request
import urllib.error
from typing import Optional, Dict, Any, List, Tuple

def build_interactive_elements_js(include_offscreen: bool = False, visible_only: bool = True) -> str:
    """
    Build JavaScript evaluation payload for extracting interactive DOM elements.
    When visible_only=True and include_offscreen=False, filters elements outside the viewport:
    rect.bottom < 0, rect.top > window.innerHeight, rect.right < 0, rect.left > window.innerWidth,
    or zero area (rect.width <= 0 || rect.height <= 0).
    When include_offscreen=True, retains offscreen elements as an escape hatch.
    """
    filter_offscreen = visible_only and not include_offscreen
    viewport_filter_js = """
    // Viewport-only extraction filter (Phase 4)
    if (rect.bottom < 0 || rect.top > window.innerHeight || rect.right < 0 || rect.left > window.innerWidth) {
      return;
    }
    """ if filter_offscreen else ""

    return f"""(() => {{
  const elements = [];
  const selector = [
    'button',
    'a[href]',
    'input',
    'textarea',
    'select',
    '[role="button"]',
    '[role="menuitem"]',
    '[role="tab"]',
    '[role="option"]',
    '[role="link"]',
    '.goog-menuitem',
    '.goog-toolbar-button',
    '[data-tooltip]',
    '[aria-label]'
  ].join(',');

  const seen = new Set();
  const nodes = document.querySelectorAll(selector);

  nodes.forEach((el, idx) => {{
    if (seen.has(el)) return;
    seen.add(el);

    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {{
      return;
    }}

    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0 || (rect.width * rect.height) <= 0) {{
      return;
    }}
{viewport_filter_js}
    const tag = el.tagName.toLowerCase();
    const role = el.getAttribute('role') || 
      (tag === 'button' ? 'button' : 
       tag === 'a' ? 'link' : 
       (tag === 'input' || tag === 'textarea' || tag === 'select') ? 'input' : 
       (el.classList.contains('goog-menuitem') ? 'menuitem' : 
        el.classList.contains('goog-toolbar-button') ? 'button' : 'element'));

    let text = (
      el.getAttribute('aria-label') ||
      el.getAttribute('title') ||
      el.getAttribute('data-tooltip') ||
      (el.value !== undefined ? el.value : '') ||
      el.placeholder ||
      el.innerText ||
      el.textContent ||
      ''
    ).trim();

    // Clean up excessive whitespace
    text = text.replace(/\\s+/g, ' ');

    const elId = el.id || el.getAttribute('aria-label') || `${{tag}}-${{idx}}`;

    elements.push({{
      id: elId,
      role: role,
      text: text,
      tag: tag,
      bounds: {{
        x: Math.round(rect.left * 10) / 10,
        y: Math.round(rect.top * 10) / 10,
        w: Math.round(rect.width * 10) / 10,
        h: Math.round(rect.height * 10) / 10
      }},
      center: [
        Math.round((rect.left + rect.width / 2) * 10) / 10,
        Math.round((rect.top + rect.height / 2) * 10) / 10
      ]
    }});
  }});

  return elements;
}})()"""

# Export default interactive elements extraction payload
JS_GET_INTERACTIVE_ELEMENTS = build_interactive_elements_js(include_offscreen=False, visible_only=True)
JS_EXTRACT_ELEMENTS = JS_GET_INTERACTIVE_ELEMENTS

# JavaScript payload to inject visible index badges [1], [2] next to elements
JS_HIGHLIGHT_ELEMENTS = r"""(() => {
  document.querySelectorAll(".__antigravity_badge__").forEach(b => b.remove());
  const selector = [
    "button", "a[href]", "input", "textarea", "select",
    "[role=\"button\"]", "[role=\"menuitem\"]", "[role=\"tab\"]",
    "[role=\"option\"]", "[role=\"link\"]", ".goog-menuitem",
    ".goog-toolbar-button", "[data-tooltip]", "[aria-label]"
  ].join(",");
  const nodes = document.querySelectorAll(selector);
  let count = 0;
  nodes.forEach(el => {
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") return;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    count++;
    const badge = document.createElement("div");
    badge.className = "__antigravity_badge__";
    badge.textContent = `[${count}]`;
    badge.style.position = "absolute";
    badge.style.left = `${rect.left + window.scrollX}px`;
    badge.style.top = `${rect.top + window.scrollY}px`;
    badge.style.backgroundColor = "rgba(255, 230, 0, 0.9)";
    badge.style.color = "#000";
    badge.style.fontSize = "10px";
    badge.style.fontWeight = "bold";
    badge.style.fontFamily = "monospace";
    badge.style.padding = "1px 3px";
    badge.style.borderRadius = "3px";
    badge.style.border = "1px solid #333";
    badge.style.zIndex = "2147483647";
    badge.style.pointerEvents = "none";
    document.body.appendChild(badge);
  });
  return count;
})()"""

# JavaScript payload to clear visible badges
JS_CLEAR_HIGHLIGHTS = r"""(() => {
  const badges = document.querySelectorAll(".__antigravity_badge__");
  const count = badges.length;
  badges.forEach(b => b.remove());
  return count;
})()"""



class MinimalWebSocketClient:
    """Lightweight RFC 6455 WebSocket client using standard library socket."""

    def __init__(self, ws_url: str, timeout: float = 3.0):
        self.url = ws_url
        self.timeout = timeout
        parsed = urlparse(ws_url)
        self.host = parsed.hostname or '127.0.0.1'
        self.port = parsed.port or (443 if parsed.scheme == 'wss' else 80)
        self.path = parsed.path or '/'
        if parsed.query:
            self.path += f"?{parsed.query}"
        self.is_ssl = parsed.scheme == 'wss'
        self.sock = None

    def connect(self):
        raw_sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        if self.is_ssl:
            ctx = ssl.create_default_context()
            self.sock = ctx.wrap_socket(raw_sock, server_hostname=self.host)
        else:
            self.sock = raw_sock

        host_header = f"[{self.host}]:{self.port}" if (":" in self.host and not self.host.startswith("[")) else f"{self.host}:{self.port}"
        sec_key = base64.b64encode(os.urandom(16)).decode('ascii')
        headers = [
            f"GET {self.path} HTTP/1.1",
            f"Host: {host_header}",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {sec_key}",
            "Sec-WebSocket-Version: 13",
            "\r\n"
        ]
        self.sock.sendall("\r\n".join(headers).encode('utf-8'))

        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket handshake connection closed unexpectedly")
            resp += chunk

        status_line = resp.split(b"\r\n")[0]
        if b"101" not in status_line:
            raise ConnectionError(f"WebSocket handshake failed: {status_line.decode('latin1', errors='replace')}")

    def send_text(self, payload: str):
        data = payload.encode('utf-8')
        length = len(data)
        mask_key = os.urandom(4)

        header = bytearray([0x81])  # FIN + text opcode
        if length <= 125:
            header.append(0x80 | length)
        elif length <= 65535:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))

        header.extend(mask_key)
        masked = bytearray(b ^ mask_key[i % 4] for i, b in enumerate(data))
        self.sock.sendall(header + masked)

    def recv_text(self) -> str:
        def _read_exact(n):
            buf = bytearray()
            while len(buf) < n:
                chunk = self.sock.recv(n - len(buf))
                if not chunk:
                    raise ConnectionError("Socket closed while reading frame")
                buf.extend(chunk)
            return bytes(buf)

        while True:
            head = _read_exact(2)
            b1, b2 = head[0], head[1]
            opcode = b1 & 0x0F
            is_masked = bool(b2 & 0x80)
            payload_len = b2 & 0x7F

            if payload_len == 126:
                payload_len = struct.unpack("!H", _read_exact(2))[0]
            elif payload_len == 127:
                payload_len = struct.unpack("!Q", _read_exact(8))[0]

            mask_key = _read_exact(4) if is_masked else None
            payload = _read_exact(payload_len)

            if is_masked:
                payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))

            if opcode == 0x01:  # Text
                return payload.decode('utf-8')
            elif opcode == 0x08:  # Close
                self.close()
                raise ConnectionError("WebSocket closed by server")
            elif opcode == 0x09:  # Ping -> Pong
                pong = bytearray([0x8A, 0x80]) + os.urandom(4)
                self.sock.sendall(pong)
                continue

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None


class ChromeCDPInspector:
    """
    Dual-Engine Chrome DOM and Accessibility Perception Inspector.
    Extracts structured element trees with mapped macOS screen coordinates.
    """

    def __init__(self, host: str = "localhost", port: int = 9222, timeout: float = 1.0):
        self.host = host
        self.port = port
        self.timeout = timeout

    def is_cdp_available(self) -> bool:
        """Check if Chrome DevTools Protocol is reachable on configured port."""
        hosts = [self.host] if self.host not in ("localhost", "127.0.0.1") else ["localhost", "127.0.0.1"]
        for h in hosts:
            try:
                url = f"http://{h}:{self.port}/json/version"
                req = urllib.request.Request(url, headers={'User-Agent': 'ChromeCDPInspector'})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    if resp.status == 200:
                        self.host = h
                        return True
            except Exception:
                continue
        return False

    def get_cdp_targets(self) -> list:
        """Fetch list of active tabs/pages from CDP endpoint."""
        hosts = [self.host] if self.host not in ("localhost", "127.0.0.1") else ["localhost", "127.0.0.1"]
        for h in hosts:
            try:
                url = f"http://{h}:{self.port}/json/list"
                req = urllib.request.Request(url, headers={'User-Agent': 'ChromeCDPInspector'})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    self.host = h
                    pages = [t for t in data if t.get('type') == 'page']
                    if not pages and is_chrome_running_with_cdp(port=self.port):
                        try:
                            new_tab = self.open_tab("about:blank")
                            if new_tab and new_tab.get('type') == 'page':
                                pages.append(new_tab)
                        except Exception:
                            pass
                    return pages
            except Exception:
                continue
        return []

    def list_tabs(self) -> list:
        """Fetch list of active tabs/pages from CDP endpoint (standard universal API)."""
        return self.get_cdp_targets()

    def open_tab(self, url: str = "about:blank") -> dict:
        """Opens a new tab with url via CDP HTTP /json/new without raising windows."""
        try:
            req_url = f"http://{self.host}:{self.port}/json/new?{url}"
            req = urllib.request.Request(req_url, headers={'User-Agent': 'ChromeCDPInspector'}, method='PUT')
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            raise RuntimeError(f"Failed to open CDP tab via /json/new: {e}")

    def navigate(self, url: str, tab_id: str = None) -> dict:
        """Navigates target tab to url via CDP Page.navigate without raising windows."""
        return self.send_cdp_command("Page.navigate", {"url": url}, tab_id=tab_id)

    def send_cdp_command(self, method: str, params: dict = None, tab_id: str = None) -> any:
        """Execute an arbitrary CDP method on target tab via WebSocket."""
        targets = self.get_cdp_targets()
        if not targets:
            raise RuntimeError("No active CDP page targets available")

        target = None
        if tab_id:
            for t in targets:
                if t.get('id') == tab_id:
                    target = t
                    break
        if not target:
            target = targets[0]

        ws_url = target.get('webSocketDebuggerUrl')
        if not ws_url:
            raise RuntimeError("Selected target has no webSocketDebuggerUrl")

        ws = MinimalWebSocketClient(ws_url, timeout=self.timeout + 1.0)
        ws.connect()
        try:
            call_id = int(time.time() * 1000) % 1000000
            cmd = {
                "id": call_id,
                "method": method,
                "params": params or {}
            }
            ws.send_text(json.dumps(cmd))
            start_t = time.time()
            while time.time() - start_t < self.timeout + 2.0:
                raw_msg = ws.recv_text()
                msg = json.loads(raw_msg)
                if msg.get("id") == call_id:
                    if "error" in msg:
                        raise RuntimeError(f"CDP Error ({method}): {msg['error']}")
                    return msg.get("result", {})
            raise TimeoutError(f"Timed out waiting for CDP {method} response")
        finally:
            ws.close()

    def execute_cdp_js(self, js_code: str, tab_id: Optional[str] = None) -> any:
        """Execute JavaScript inside target tab via CDP WebSocket Runtime.evaluate."""
        res = self.send_cdp_command("Runtime.evaluate", {
            "expression": js_code,
            "returnByValue": True,
            "awaitPromise": True
        }, tab_id=tab_id)
        if "exceptionDetails" in res:
            raise RuntimeError(f"CDP JS Exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def evaluate_js(self, js_code: str, tab_id: Optional[str] = None) -> any:
        """Alias for execute_cdp_js: evaluates JavaScript via CDP Runtime.evaluate."""
        return self.execute_cdp_js(js_code, tab_id=tab_id)

    def eval_js(self, js_code: str, tab_id: Optional[str] = None) -> any:
        """Alias for execute_cdp_js: evaluates JavaScript via CDP Runtime.evaluate."""
        return self.execute_cdp_js(js_code, tab_id=tab_id)

    def evaluate(self, js_code: str, tab_id: Optional[str] = None) -> any:
        """Alias for execute_cdp_js: evaluates JavaScript via CDP Runtime.evaluate."""
        return self.execute_cdp_js(js_code, tab_id=tab_id)

    def get_full_ax_tree(self, tab_id: str = None) -> any:
        """Fetch complete accessibility tree via Accessibility.getFullAXTree."""
        return self.send_cdp_command("Accessibility.getFullAXTree", {}, tab_id=tab_id)

    def get_box_model(self, backend_node_id: int = None, node_id: int = None, tab_id: str = None) -> any:
        """Fetch element box model geometry via DOM.getBoxModel."""
        params = {}
        if backend_node_id is not None:
            params["backendNodeId"] = backend_node_id
        if node_id is not None:
            params["nodeId"] = node_id
        return self.send_cdp_command("DOM.getBoxModel", params, tab_id=tab_id)

    def execute_applescript_js(self, js_code: str) -> any:
        """Execute JavaScript inside active tab via AppleScript fallback."""
        escaped_js = js_code.replace('\\', '\\\\').replace('"', '\\"')
        script = f'''tell application "Google Chrome"
            if (count of windows) > 0 then
                tell active tab of front window
                    return execute javascript "{escaped_js}"
                end tell
            else
                return "[]"
            end if
        end tell'''
        proc = subprocess.run(
            ['osascript', '-e', script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        if proc.returncode != 0:
            raise RuntimeError(f"AppleScript JS execution failed: {proc.stderr.strip()}")

        raw = proc.stdout.strip()
        try:
            return json.loads(raw)
        except Exception:
            return raw

    def execute_javascript(self, js_code: str, tab_id: Optional[str] = None) -> any:
        """
        Execute JavaScript in Chrome, preferring CDP on port 9222 and
        falling back to AppleScript.
        """
        if self.is_cdp_available():
            try:
                return self.execute_cdp_js(js_code, tab_id=tab_id)
            except Exception:
                pass

        return self.execute_applescript_js(js_code)

    def get_window_bounds(self) -> dict:
        """
        Query Chrome front window frame via AppleScript.
        Returns {'x': int, 'y': int, 'w': int, 'h': int}.
        """
        script = '''tell application "System Events"
            if exists process "Google Chrome" then
                tell process "Google Chrome"
                    if (count of windows) > 0 then
                        set win to front window
                        set {x, y} to position of win
                        set {w, h} to size of win
                        return (x as text) & "," & (y as text) & "," & (w as text) & "," & (h as text)
                    end if
                end tell
            end if
            return "0,0,0,0"
        end tell'''
        try:
            out = subprocess.check_output(
                ['osascript', '-e', script],
                stderr=subprocess.PIPE,
                text=True
            ).strip()
            parts = [float(p.strip()) for p in out.split(',') if p.strip()]
            if len(parts) == 4:
                return {'x': parts[0], 'y': parts[1], 'w': parts[2], 'h': parts[3]}
        except Exception:
            pass
        return {'x': 0.0, 'y': 0.0, 'w': 0.0, 'h': 0.0}

    @staticmethod
    def translate_coordinates(viewport_bounds: dict, window_bounds: dict) -> dict:
        """
        Map viewport coordinates to global macOS screen coordinates:
            screen_x = window_x + viewport_x
            screen_y = window_y + viewport_y
        """
        vx = viewport_bounds.get('x', 0.0)
        vy = viewport_bounds.get('y', 0.0)
        vw = viewport_bounds.get('w', 0.0)
        vh = viewport_bounds.get('h', 0.0)

        wx = window_bounds.get('x', 0.0)
        wy = window_bounds.get('y', 0.0)

        sx = round(wx + vx, 1)
        sy = round(wy + vy, 1)
        sw = round(vw, 1)
        sh = round(vh, 1)

        return {
            'bounds': {'x': sx, 'y': sy, 'w': sw, 'h': sh},
            'center': [round(sx + sw / 2.0, 1), round(sy + sh / 2.0, 1)]
        }

    def extract_interactive_elements(
        self,
        tab_id: Optional[str] = None,
        include_offscreen: bool = False,
        visible_only: bool = True,
        highlight_elements: bool = False,
        tab_url_pattern: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Extract interactive DOM elements from active Chrome tab and map
        to global macOS screen coordinates and local viewport coordinates.
        Defaults to visible_only=True with include_offscreen=False escape hatch.
        """
        window_bounds = self.get_window_bounds()
        raw_elements = []

        # If tab_url_pattern provided, resolve target tab_id
        if tab_url_pattern and not tab_id and self.is_cdp_available():
            targets = self.get_cdp_targets()
            for t in targets:
                url_title = (t.get("url", "") + " " + t.get("title", "")).lower()
                if tab_url_pattern.lower() in url_title:
                    tab_id = t.get("id")
                    break

        try:
            js_code = build_interactive_elements_js(include_offscreen=include_offscreen, visible_only=visible_only)
            wrapped_js = f"JSON.stringify({js_code})"
            val = self.execute_javascript(wrapped_js, tab_id=tab_id)

            if isinstance(val, str):
                raw_elements = json.loads(val)
            elif isinstance(val, list):
                raw_elements = val
        except Exception:
            return []

        elements = []
        for idx, el in enumerate(raw_elements):
            if not isinstance(el, dict):
                continue
            v_bounds = el.get('bounds', {})
            vx = float(v_bounds.get('x', 0.0))
            vy = float(v_bounds.get('y', 0.0))
            vw = float(v_bounds.get('w', 0.0))
            vh = float(v_bounds.get('h', 0.0))

            # Zero-dimension filtering
            if vw <= 0 or vh <= 0 or (vw * vh) <= 0:
                continue

            # Python-side viewport boundary verification (safeguard for mock environments)
            if visible_only and not include_offscreen:
                if (vy + vh < 0) or (vx + vw < 0):
                    continue

            v_center = el.get('center', [
                round(vx + vw / 2.0, 1),
                round(vy + vh / 2.0, 1)
            ])
            translated = self.translate_coordinates(v_bounds, window_bounds)

            idx_num = idx + 1
            idx_tag = f"[{idx_num}]"
            tag_name = el.get('tag', '')
            role_name = el.get('role', 'element')
            text_val = el.get('text', '')

            elements.append({
                'index': idx_num,
                'index_tag': idx_tag,
                'id': el.get('id', ''),
                'role': role_name,
                'text': text_val,
                'tag': tag_name,
                'viewport_bounds': v_bounds,
                'viewport_center': v_center,
                'screen_bounds': translated['bounds'],
                'screen_center': translated['center'],
                'bounds': translated['bounds'],
                'center': translated['center'],
                'repr': f"{idx_tag} <{tag_name}> ({role_name}) \"{text_val}\""
            })

        if highlight_elements:
            try:
                self.execute_javascript(JS_HIGHLIGHT_ELEMENTS)
            except Exception:
                pass

        return elements

    def inspect(
        self,
        highlight_elements: bool = False,
        tab_id: str = None,
        tab_url_pattern: str = None,
        include_offscreen: bool = False,
        visible_only: bool = True
    ) -> list:
        """
        Extract interactive DOM elements from active Chrome tab and map
        to global macOS screen coordinates and local viewport coordinates.
        Defaults to visible_only=True with include_offscreen=False escape hatch.
        """
        return self.extract_interactive_elements(
            tab_id=tab_id,
            include_offscreen=include_offscreen,
            visible_only=visible_only,
            highlight_elements=highlight_elements,
            tab_url_pattern=tab_url_pattern
        )

    def clear_highlights(self) -> int:
        """Removes any DOM highlight badges injected by highlight_elements=True."""
        try:
            res = self.execute_javascript(JS_CLEAR_HIGHLIGHTS)
            return int(res) if res is not None else 0
        except Exception:
            return 0

    def get_actuator(self, mock: bool = None, tab_id: str = None):
        """Returns a connected or mock CDPActuator instance for direct virtual actuation."""
        try:
            from actuation.cdp_actuator import CDPActuator
        except ImportError:
            try:
                import sys, os
                sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
                from actuation.cdp_actuator import CDPActuator
            except ImportError as e:
                raise ImportError(f"Could not import CDPActuator: {e}") from e
        return CDPActuator(host=self.host, port=self.port, tab_id=tab_id, timeout=self.timeout, mock=mock)

    def find_element(self, query_or_index: any, role: str = None, tab_id: str = None, include_offscreen: bool = False, visible_only: bool = True) -> dict:
        """Finds element by 1-based index (e.g. 1 or "[1]"), id, or text substring."""
        if isinstance(query_or_index, dict):
            return query_or_index
        elements = self.extract_interactive_elements(highlight_elements=False, tab_id=tab_id, include_offscreen=include_offscreen, visible_only=visible_only)
        if isinstance(query_or_index, int):
            for el in elements:
                if el.get('index') == query_or_index:
                    return el
            return None
        q_str = str(query_or_index).strip()
        if q_str.startswith('[') and q_str.endswith(']'):
            inside = q_str[1:-1].strip()
            if inside.isdigit():
                idx_target = int(inside)
                for el in elements:
                    if el.get('index') == idx_target:
                        return el
        target_lower = q_str.lower()
        for el in elements:
            if role and el.get('role') != role:
                continue
            if target_lower in el.get('text', '').lower() or target_lower in el.get('id', '').lower():
                return el
        return None

    def click_element(self, query_or_index: any, button: str = 'left', mock: bool = None, tab_id: str = None) -> dict:
        """Direct actuation helper: Finds target element and clicks its viewport center."""
        el = self.find_element(query_or_index, tab_id=tab_id)
        if not el:
            raise ValueError(f"Element not found for query/index: {query_or_index}")
        center = el.get('viewport_center') or el.get('center')
        actuator = self.get_actuator(mock=mock, tab_id=tab_id)
        res = actuator.click(center[0], center[1], button=button)
        return {"ok": True, "action": "click_element", "element": el, "actuation": res}

    def type_element(self, query_or_index: any, text: str, button: str = 'left', clear_first: bool = False, mock: bool = None, tab_id: str = None) -> dict:
        """Direct actuation helper: Focuses target element and types text."""
        el = self.find_element(query_or_index, tab_id=tab_id)
        if not el:
            raise ValueError(f"Element not found for query/index: {query_or_index}")
        center = el.get('viewport_center') or el.get('center')
        actuator = self.get_actuator(mock=mock, tab_id=tab_id)
        click_res = actuator.click(center[0], center[1], button=button)
        if clear_first:
            actuator.key_press("a", modifiers=4)  # Cmd+A
            actuator.key_press("Backspace")
        type_res = actuator.type_text(text)
        return {
            "ok": True,
            "action": "type_element",
            "element": el,
            "text": text,
            "click_actuation": click_res,
            "type_actuation": type_res
        }

    def scroll_page(self, delta_x: float = 0.0, delta_y: float = 300.0, mock: bool = None, tab_id: str = None) -> dict:
        """Direct actuation helper: Scrolls page vertically/horizontally via CDP."""
        actuator = self.get_actuator(mock=mock, tab_id=tab_id)
        return actuator.scroll(0, 0, delta_x=delta_x, delta_y=delta_y)

    def find_element_by_text(self, text: str, role: str = None, include_offscreen: bool = False, visible_only: bool = True) -> dict:
        """Find first element matching text (case-insensitive substring) and optional role."""
        elements = self.extract_interactive_elements(include_offscreen=include_offscreen, visible_only=visible_only)
        target_text = text.lower().strip()
        for el in elements:
            if role and el.get('role') != role:
                continue
            if target_text in el.get('text', '').lower():
                return el
        return None


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Chrome CDP & DOM Perception")
    parser.add_argument('--json', action='store_true', help="Output raw JSON array of elements")
    parser.add_argument('--pretty', action='store_true', help="Output pretty formatted JSON with metrics")
    parser.add_argument('--port', type=int, default=9222, help="CDP port (default: 9222)")
    args = parser.parse_args()

    inspector = ChromeCDPInspector(port=args.port)
    t0 = time.perf_counter()
    elements = inspector.inspect()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if args.pretty:
        print(json.dumps({
            'count': len(elements),
            'elapsed_ms': round(elapsed_ms, 2),
            'cdp_available': inspector.is_cdp_available(),
            'window_bounds': inspector.get_window_bounds(),
            'elements': elements
        }, indent=2))
    elif args.json or not sys.stdout.isatty():
        print(json.dumps(elements))
    else:
        print(f"Discovered {len(elements)} interactive DOM elements in {elapsed_ms:.2f}ms (CDP: {inspector.is_cdp_available()}):")
        for el in elements[:10]:
            print(f" - [{el['role']}] \"{el['text']}\" -> bounds={el['bounds']} center={el['center']}")
        if len(elements) > 10:
            print(f" ... and {len(elements) - 10} more elements.")


if __name__ == '__main__':
    main()
