#!/usr/bin/env python3
"""
🔌 Antigravity Resident AX Daemon IPC Client
Antigravity-OS Native Core Subsystem

Lightweight, persistent AF_UNIX IPC client connecting to resident ax_daemon.sock.
Provides sub-2ms IPC round-trip communication, constant-time authentication handshake,
and pre-warmed playbook execution.
"""

import os
import sys
import time
import json
import socket
import subprocess
from typing import Dict, Any, List, Optional, Union

# Resolve source path
_CUR_DIR = os.path.abspath(os.path.dirname(__file__))
_SRC_DIR = os.path.abspath(os.path.join(_CUR_DIR, ".."))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from daemon.security import (
    DaemonSecurity,
    DEFAULT_RUN_DIR,
    DEFAULT_SOCKET_PATH,
    DEFAULT_TOKEN_PATH
)

SOCKET_PATH = DEFAULT_SOCKET_PATH
TOKEN_PATH = DEFAULT_TOKEN_PATH
DAEMON_SCRIPT_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "ax_daemon.py"))


class AXDaemonClient:
    """
    Persistent IPC client for the resident AX Daemon.
    Enforces authentication handshake on connect and supports sub-2ms calls.
    """

    def __init__(
        self,
        socket_path: Optional[str] = None,
        token: Optional[str] = None,
        token_path: Optional[str] = None,
        auto_spawn: bool = True,
        timeout: float = 10.0
    ):
        self.socket_path = os.path.abspath(os.path.expanduser(socket_path or DEFAULT_SOCKET_PATH))
        if token_path:
            self.token_path = os.path.abspath(os.path.expanduser(token_path))
        elif self.socket_path != os.path.abspath(os.path.expanduser(DEFAULT_SOCKET_PATH)):
            self.token_path = self.socket_path + ".token"
        else:
            self.token_path = os.path.abspath(os.path.expanduser(DEFAULT_TOKEN_PATH))

        self._explicit_token = token
        self.auto_spawn = auto_spawn
        self.timeout = timeout
        self._sock: Optional[socket.socket] = None
        self._recv_buf = b""
        self._daemon_proc: Optional[subprocess.Popen] = None
        self._authenticated = False

    def is_connected(self) -> bool:
        """Check if socket handle is currently open and authenticated."""
        return self._sock is not None and self._authenticated

    def get_token(self) -> Optional[str]:
        """Read active authentication token from explicit string or token_path."""
        if self._explicit_token:
            return self._explicit_token
        if os.path.exists(self.token_path):
            try:
                with open(self.token_path, "r", encoding="utf-8") as f:
                    return f.read().strip()
            except OSError:
                pass
        return None

    def connect(self) -> bool:
        """
        Connects to the AF_UNIX daemon socket and performs authentication handshake.
        If daemon is not active and auto_spawn is enabled, spawns background daemon.
        """
        if self._sock and self._authenticated:
            return True

        if self._establish_connection():
            return True

        # If not reachable and auto_spawn is enabled, spawn daemon
        if self.auto_spawn:
            if self._spawn_daemon():
                if self._establish_connection():
                    return True

        return False

    def _establish_connection(self) -> bool:
        """Establish socket connection and perform auth handshake."""
        s = None
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(self.timeout)
            s.connect(self.socket_path)
            self._sock = s
            self._recv_buf = b""

            # Perform auth handshake
            token = self.get_token()
            auth_cmd = {"cmd": "auth", "token": token or ""}
            self._sock.sendall(json.dumps(auth_cmd).encode("utf-8") + b"\n")

            # Await auth response
            while b"\n" not in self._recv_buf:
                chunk = self._sock.recv(4096)
                if not chunk:
                    raise ConnectionResetError("Connection closed during auth handshake")
                self._recv_buf += chunk

            line, self._recv_buf = self._recv_buf.split(b"\n", 1)
            resp = json.loads(line.decode("utf-8"))
            if resp.get("ok"):
                self._authenticated = True
                return True
            else:
                self.close()
                return False
        except Exception:
            if s:
                try:
                    s.close()
                except Exception:
                    pass
            self._sock = None
            self._authenticated = False
            return False

    def _spawn_daemon(self, max_wait: float = 2.5) -> bool:
        """Launch resident daemon process in detached background state."""
        try:
            # Clean stale socket if dead
            if os.path.exists(self.socket_path):
                try:
                    os.unlink(self.socket_path)
                except OSError:
                    pass

            cmd = [
                sys.executable,
                DAEMON_SCRIPT_PATH,
                "--socket", self.socket_path,
                "--token-path", self.token_path,
                "--daemon"
            ]
            self._daemon_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True
            )

            deadline = time.time() + max_wait
            while time.time() < deadline:
                if os.path.exists(self.socket_path):
                    token = self.get_token()
                    if token or os.path.exists(self.token_path):
                        try:
                            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                            s.settimeout(0.2)
                            s.connect(self.socket_path)
                            auth_token = token or self.get_token()
                            s.sendall(json.dumps({"cmd": "auth", "token": auth_token or ""}).encode("utf-8") + b"\n")
                            res = s.recv(1024)
                            if b'"ok": true' in res.lower():
                                s.sendall(b'{"action":"ping"}\n')
                                p_res = s.recv(1024)
                                s.close()
                                if b'"pong"' in p_res:
                                    return True
                            s.close()
                        except Exception:
                            pass
                time.sleep(0.04)
        except Exception:
            pass
        return False

    def send_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Send raw JSON request and await newline-delimited response over domain socket.
        Guarantees sub-2ms round-trip for resident operations.
        """
        t0 = time.perf_counter()

        # Connect or reconnect if needed
        if not self._sock or not self._authenticated:
            if not self.connect():
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return {
                    "ok": False,
                    "code": 401 if not self._authenticated else 500,
                    "error": f"Failed to connect or authenticate with AXDaemon at {self.socket_path}",
                    "elapsed_ms": round(elapsed_ms, 3)
                }

        req_bytes = json.dumps(payload).encode("utf-8") + b"\n"

        try:
            self._sock.sendall(req_bytes)
            # Read until newline
            while b"\n" not in self._recv_buf:
                chunk = self._sock.recv(4096)
                if not chunk:
                    raise ConnectionResetError("Socket closed by daemon")
                self._recv_buf += chunk

            line, self._recv_buf = self._recv_buf.split(b"\n", 1)
            resp = json.loads(line.decode("utf-8"))
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if "ipc_elapsed_ms" not in resp:
                resp["ipc_elapsed_ms"] = round(elapsed_ms, 3)
            return resp

        except (socket.error, ConnectionResetError, BrokenPipeError) as e:
            self.close()
            if isinstance(e, socket.timeout) and payload.get("action") not in ("inspect", "ping", "list_actions"):
                # The daemon has the request and may still carry it out, so sending it again could press a button twice.
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return {"ok": False, "error": "The app did not answer in time. Look before trying again.", "elapsed_ms": round(elapsed_ms, 3)}
            # Retry once with fresh connection
            if self.connect():
                try:
                    self._sock.sendall(req_bytes)
                    while b"\n" not in self._recv_buf:
                        chunk = self._sock.recv(4096)
                        if not chunk:
                            raise ConnectionResetError("Socket closed on retry")
                        self._recv_buf += chunk
                    line, self._recv_buf = self._recv_buf.split(b"\n", 1)
                    resp = json.loads(line.decode("utf-8"))
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    resp["ipc_elapsed_ms"] = round(elapsed_ms, 3)
                    return resp
                except Exception as retry_err:
                    self.close()
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    return {"ok": False, "error": f"IPC retry failed: {retry_err}", "elapsed_ms": round(elapsed_ms, 3)}

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {"ok": False, "error": f"Socket communication failed: {e}", "elapsed_ms": round(elapsed_ms, 3)}

    def ping(self) -> bool:
        """Send health check ping to daemon."""
        res = self.send_request({"action": "ping"})
        return res.get("ok") is True and res.get("status") == "pong"

    def run_playbook(
        self,
        app_name: str,
        action: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Execute pre-warmed resident application playbook.
        Zero disk reads and zero TCC file-scraping at task time.
        """
        payload = {
            "cmd": "run_playbook",
            "action": "run_playbook",
            "app_name": app_name,
            "playbook_action": action,
            "params": params or {}
        }
        return self.send_request(payload)

    def inspect_som(
        self,
        app_name: Optional[str] = None,
        pid: Optional[int] = None,
        max_depth: int = 8,
        max_elements: int = 50
    ) -> Dict[str, Any]:
        """
        Inspect topmost window using batched Set-of-Marks indexing (<8ms).
        Returns list of marks [1], [2], ... with bounds, roles, labels, and centers.
        """
        return self.send_request({
            "action": "inspect",
            "app_name": app_name,
            "pid": pid,
            "max_depth": max_depth,
            "max_elements": max_elements
        })

    def actuate(
        self,
        mark_id: Optional[Union[int, str]] = None,
        action: str = "press",
        app_name: Optional[str] = None,
        pid: Optional[int] = None,
        role: Optional[str] = None,
        title: Optional[str] = None,
        query: Optional[str] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
        fallback_to_pid_click: bool = True,
        button: str = "left",
        attribute: Optional[str] = None,
        value: Optional[str] = None,
        stay_behind: bool = False
    ) -> Dict[str, Any]:
        """
        Execute instant cursorless actuation (<1ms).
        Resolves mark_id from RAM cache or routes process click.
        """
        if action == "set_value" and value is not None:
            return self.set_value(mark_id=mark_id, value=value, attribute=attribute or "AXValue")

        if action == "list_actions":
            return {"ok": True, "actions": self.list_actions(mark_id=mark_id)}

        payload = {
            "action": "actuate",
            "mark_id": mark_id,
            "action_type": action,
            "app_name": app_name,
            "pid": pid,
            "role": role,
            "title": title,
            "query": query,
            "x": x,
            "y": y,
            "fallback_to_pid_click": fallback_to_pid_click,
            "button": button,
            "stay_behind": stay_behind
        }
        return self.send_request(payload)

    def press(self, mark_id: Union[int, str]) -> Dict[str, Any]:
        """Execute instant cursorless AXPress on indexed mark ID."""
        return self.actuate(mark_id=mark_id, action="press")

    def click_pid(self, pid: int, x: float, y: float, button: str = "left") -> Dict[str, Any]:
        """Execute process-targeted background click directly to PID."""
        return self.send_request({
            "action": "click_pid",
            "pid": pid,
            "x": x,
            "y": y,
            "button": button
        })

    def set_value(self, mark_id: Union[int, str], value: str, attribute: str = "AXValue") -> Dict[str, Any]:
        """Set attribute value on indexed element."""
        return self.send_request({
            "action": "set_value",
            "mark_id": mark_id,
            "attribute": attribute,
            "value": value
        })

    def list_actions(self, mark_id: Union[int, str]) -> List[str]:
        """Get supported actions for indexed element."""
        res = self.send_request({"action": "list_actions", "mark_id": mark_id})
        return res.get("actions", [])

    def get_cached_marks(self) -> Dict[str, Any]:
        """Retrieve currently cached marks without re-running traversal."""
        return self.send_request({"action": "get_marks"})

    def stop_daemon(self) -> Dict[str, Any]:
        """Request daemon shutdown."""
        res = self.send_request({"action": "stop"})
        self.close()
        if self._daemon_proc:
            try:
                self._daemon_proc.wait(timeout=1.0)
            except Exception:
                pass
            self._daemon_proc = None
        return res

    def close(self):
        """Close socket connection."""
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        self._recv_buf = b""
        self._authenticated = False

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


_client_instance: Optional[AXDaemonClient] = None

def get_daemon_client(
    socket_path: Optional[str] = None,
    token: Optional[str] = None,
    token_path: Optional[str] = None,
    auto_spawn: bool = True
) -> AXDaemonClient:
    """Get or create singleton AXDaemonClient instance."""
    global _client_instance
    target_sock = socket_path or DEFAULT_SOCKET_PATH
    if _client_instance is None or not _client_instance.is_connected():
        _client_instance = AXDaemonClient(
            socket_path=target_sock,
            token=token,
            token_path=token_path,
            auto_spawn=auto_spawn
        )
    return _client_instance
