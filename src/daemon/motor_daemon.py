#!/usr/bin/env python3
"""
⚡ Antigravity-OS Resident Motor Daemon CLI Supervisor
Manages the resident high-performance macOS native motor daemon (/tmp/antigravity_motor.sock).

Provides CLI supervisor lifecycle commands:
  - start:  Start background or foreground motor daemon
  - stop:   Gracefully stop resident motor daemon
  - status: Query daemon health, uptime, commands executed, and cursor location
  - ping:   Ultra-fast sub-millisecond liveness probe
"""

import os
import sys
import time
import json
import signal
import socket
import argparse
import subprocess
from typing import Optional, Dict, Any

# Ensure project src is in sys.path
_CUR_DIR = os.path.abspath(os.path.dirname(__file__))
_SRC_DIR = os.path.abspath(os.path.join(_CUR_DIR, ".."))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from actuation.fast_actuator import (
    DEFAULT_MOTOR_SOCKET_PATH,
    FastActuatorDaemon,
    MotorSocketClient,
    ensure_motor_daemon_running
)

DEFAULT_PID_PATH = "/tmp/antigravity_motor.pid"


def ping_daemon(socket_path: str = DEFAULT_MOTOR_SOCKET_PATH, timeout: float = 2.0) -> Dict[str, Any]:
    """Pings the resident motor daemon on socket_path."""
    client = MotorSocketClient(socket_path=socket_path, fallback_to_ctypes=False)
    t0 = time.perf_counter()
    try:
        res = client.send_command("PING")
        res["roundtrip_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        client.close()


def get_daemon_status(socket_path: str = DEFAULT_MOTOR_SOCKET_PATH) -> Dict[str, Any]:
    """Queries the status of the resident motor daemon."""
    client = MotorSocketClient(socket_path=socket_path, fallback_to_ctypes=False)
    try:
        return client.status()
    except Exception as e:
        return {"ok": False, "status": "STOPPED", "error": str(e)}
    finally:
        client.close()


def stop_daemon(
    socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
    pid_path: str = DEFAULT_PID_PATH,
    timeout: float = 3.0
) -> Dict[str, Any]:
    """Gracefully terminates the resident motor daemon."""
    # First attempt: Send STOP command over socket
    stopped_via_socket = False
    client = MotorSocketClient(socket_path=socket_path, fallback_to_ctypes=False)
    try:
        res = client.stop_daemon()
        if res.get("ok"):
            stopped_via_socket = True
    except Exception:
        pass
    finally:
        client.close()

    # Second attempt: Check PID file if socket didn't finish it
    pid = None
    if os.path.exists(pid_path):
        try:
            with open(pid_path, 'r') as f:
                pid = int(f.read().strip())
        except Exception:
            pid = None

    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError:
            pass

    # Wait until socket is unlinked or timeout
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not os.path.exists(socket_path):
            break
        time.sleep(0.05)

    if os.path.exists(socket_path):
        try:
            os.unlink(socket_path)
        except OSError:
            pass

    if os.path.exists(pid_path):
        try:
            os.unlink(pid_path)
        except OSError:
            pass

    return {
        "ok": True,
        "status": "STOPPED",
        "stopped_via_socket": stopped_via_socket,
        "socket": socket_path
    }


def start_daemon_foreground(
    socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
    pid_path: str = DEFAULT_PID_PATH,
    mock: Optional[bool] = None
) -> None:
    """Starts the motor daemon synchronously in foreground."""
    # Write PID file
    try:
        with open(pid_path, 'w') as f:
            f.write(str(os.getpid()))
    except Exception:
        pass

    daemon = FastActuatorDaemon(socket_path=socket_path, mock=mock)

    def _sig_handler(signum, frame):
        sys.stderr.write(f"\n[motor_daemon] Caught signal {signum}, stopping...\n")
        daemon.stop()
        if os.path.exists(pid_path):
            try:
                os.unlink(pid_path)
            except OSError:
                pass
        sys.exit(0)

    signal.signal(signal.SIGINT, _sig_handler)
    signal.signal(signal.SIGTERM, _sig_handler)

    print(f"[motor_daemon] FastActuatorDaemon running on {socket_path} (PID: {os.getpid()})...")
    try:
        daemon.start(background=False)
    finally:
        if os.path.exists(pid_path):
            try:
                os.unlink(pid_path)
            except OSError:
                pass


def start_daemon(
    socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
    pid_path: str = DEFAULT_PID_PATH,
    foreground: bool = False,
    mock: Optional[bool] = None,
    timeout: float = 3.0
) -> Dict[str, Any]:
    """Starts the resident motor daemon either in foreground or as a background process."""
    # Check if already running and responsive
    ping_res = ping_daemon(socket_path=socket_path)
    if ping_res.get("ok") and ping_res.get("pong"):
        status_res = get_daemon_status(socket_path=socket_path)
        return {
            "ok": True,
            "already_running": True,
            "socket": socket_path,
            "status": "RUNNING",
            "pid": status_res.get("pid")
        }

    if foreground:
        start_daemon_foreground(socket_path=socket_path, pid_path=pid_path, mock=mock)
        return {"ok": True, "status": "STOPPED"}

    # Clean stale files
    if os.path.exists(socket_path):
        try:
            os.unlink(socket_path)
        except OSError:
            pass
    if os.path.exists(pid_path):
        try:
            os.unlink(pid_path)
        except OSError:
            pass

    # Spawn background daemon process
    cmd = [
        sys.executable,
        "-m", "src.daemon.motor_daemon",
        "start",
        "--foreground",
        "--socket-path", socket_path,
        "--pid-path", pid_path
    ]
    if mock:
        cmd.append("--mock")

    env = dict(os.environ)
    proc = subprocess.Popen(
        cmd,
        cwd=os.path.abspath(os.path.join(_SRC_DIR, "..")),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=env
    )

    # Wait for liveness
    deadline = time.time() + timeout
    alive = False
    while time.time() < deadline:
        res = ping_daemon(socket_path=socket_path)
        if res.get("ok") and res.get("pong"):
            alive = True
            break
        time.sleep(0.05)

    if alive:
        status_res = get_daemon_status(socket_path=socket_path)
        return {
            "ok": True,
            "status": "RUNNING",
            "socket": socket_path,
            "pid": status_res.get("pid", proc.pid),
            "elapsed_ms": round((time.time() - (deadline - timeout)) * 1000.0, 2)
        }
    else:
        return {
            "ok": False,
            "status": "START_FAILED",
            "error": f"Motor daemon failed to start within {timeout}s on {socket_path}"
        }


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Resident Motor Daemon Supervisor")
    subparsers = parser.add_subparsers(dest="command", help="Supervisor command")

    # start
    start_parser = subparsers.add_parser("start", help="Start resident motor daemon")
    start_parser.add_argument("--socket-path", type=str, default=DEFAULT_MOTOR_SOCKET_PATH, help="Socket path")
    start_parser.add_argument("--pid-path", type=str, default=DEFAULT_PID_PATH, help="PID file path")
    start_parser.add_argument("--foreground", action="store_true", help="Run in foreground")
    start_parser.add_argument("--mock", action="store_true", help="Run in mock mode")

    # stop
    stop_parser = subparsers.add_parser("stop", help="Stop resident motor daemon")
    stop_parser.add_argument("--socket-path", type=str, default=DEFAULT_MOTOR_SOCKET_PATH, help="Socket path")
    stop_parser.add_argument("--pid-path", type=str, default=DEFAULT_PID_PATH, help="PID file path")

    # status
    status_parser = subparsers.add_parser("status", help="Check daemon status")
    status_parser.add_argument("--socket-path", type=str, default=DEFAULT_MOTOR_SOCKET_PATH, help="Socket path")
    status_parser.add_argument("--json", action="store_true", help="Output as JSON")

    # ping
    ping_parser = subparsers.add_parser("ping", help="Ping daemon liveness")
    ping_parser.add_argument("--socket-path", type=str, default=DEFAULT_MOTOR_SOCKET_PATH, help="Socket path")
    ping_parser.add_argument("--json", action="store_true", help="Output as JSON")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "start":
        res = start_daemon(
            socket_path=args.socket_path,
            pid_path=args.pid_path,
            foreground=args.foreground,
            mock=args.mock
        )
        print(json.dumps(res, indent=2))
        sys.exit(0 if res.get("ok") else 1)

    elif args.command == "stop":
        res = stop_daemon(socket_path=args.socket_path, pid_path=args.pid_path)
        print(json.dumps(res, indent=2))
        sys.exit(0 if res.get("ok") else 1)

    elif args.command == "status":
        res = get_daemon_status(socket_path=args.socket_path)
        if getattr(args, 'json', False):
            print(json.dumps(res, indent=2))
        else:
            status_str = res.get('status', 'UNKNOWN')
            pid = res.get('pid', 'N/A')
            uptime = res.get('uptime_sec', 'N/A')
            cmds = res.get('commands_executed', 'N/A')
            cursor = res.get('cursor', {})
            print(f"[MotorDaemon] Status: {status_str} | PID: {pid} | Uptime: {uptime}s | Commands: {cmds} | Cursor: {cursor}")
        sys.exit(0 if res.get("ok") else 1)

    elif args.command == "ping":
        res = ping_daemon(socket_path=args.socket_path)
        if getattr(args, 'json', False):
            print(json.dumps(res, indent=2))
        else:
            if res.get("ok") and res.get("pong"):
                print(f"PONG (dispatch_latency_ms: {res.get('dispatch_latency_ms')} ms, roundtrip_ms: {res.get('roundtrip_ms')} ms)")
                sys.exit(0)
            else:
                print(f"PING FAILED: {res.get('error', 'No response')}")
                sys.exit(1)


if __name__ == '__main__':
    main()
