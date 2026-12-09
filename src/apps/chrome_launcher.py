#!/usr/bin/env python3
"""
🌐 Chrome Launcher: GPT-6 Astra Instrumented Browser Launcher
Antigravity-OS Computer-Use Subsystem

Reliably launches and orchestrates Google Chrome on macOS with:
  1. Remote debugging port enabled (--remote-debugging-port=9222)
  2. DevTools debugging restrictions disabled (--disable-features=DevToolsDebuggingRestrictions)
  3. Antigravity-OS Web Companion extension preloaded (--load-extension)
  4. Isolated user profile directory (--user-data-dir)
  5. Liveness probing and auto-ensure readiness
"""

import os
import sys
import time
import shutil
import socket
import subprocess
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional

# Resolve repository paths
APPS_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(APPS_DIR)
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DEFAULT_CDP_PORT = 9222
DEFAULT_PROFILE_DIR = os.path.expanduser("~/.antigravity/chrome_profile")
DEFAULT_AUTHENTICATED_PROFILE_DIR = os.environ.get(
    "ANTIGRAVITY_CHROME_AUTH_USER_DATA_DIR",
    os.path.expanduser("~/Library/Application Support/Google/Chrome")
)

# Candidate macOS paths for Chrome binary
CHROME_CANDIDATE_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
]


def find_chrome_binary() -> str:
    """Finds the path to Google Chrome or a Chromium-based browser on macOS."""
    for path in CHROME_CANDIDATE_PATHS:
        if os.path.exists(path) and os.access(path, os.X_OK):
            return path

    for name in ["google-chrome", "chromium", "chrome", "google-chrome-stable"]:
        which_path = shutil.which(name)
        if which_path:
            return which_path

    raise FileNotFoundError(
        "Could not locate Google Chrome binary. Please install Google Chrome in /Applications "
        "or set CHROME_PATH environment variable."
    )


def get_default_extension_path() -> str:
    """Resolves the absolute path to the Antigravity-OS Web Companion extension."""
    candidates = [
        os.path.join(PROJECT_ROOT, "plugin", "extension"),
        "/Users/USER/Projects/antigravity-os/plugin/extension",
        os.path.abspath(os.path.join(APPS_DIR, "..", "..", "plugin", "extension"))
    ]
    for c in candidates:
        if os.path.isdir(c) and os.path.exists(os.path.join(c, "manifest.json")):
            return c
    return candidates[0]


def get_default_user_data_dir() -> str:
    """Returns the isolated profile directory for instrumented Chrome instances (~/.antigravity/chrome_profile)."""
    raw = os.environ.get("ANTIGRAVITY_CHROME_USER_DATA_DIR", DEFAULT_PROFILE_DIR)
    return os.path.abspath(os.path.expanduser(raw))


def cleanup_stale_profile_locks(user_data_dir: str) -> bool:
    """
    Cleans up stale Chrome singleton lockfiles (SingletonLock, SingletonSocket, SingletonCookie)
    in the specified user data directory if the process holding the lock is no longer running.
    This prevents silent hangs and profile contention when restarting isolated instances.
    """
    data_dir = os.path.abspath(os.path.expanduser(user_data_dir))
    if not os.path.isdir(data_dir):
        return False

    lock_file = os.path.join(data_dir, "SingletonLock")
    if not os.path.exists(lock_file) and not os.path.islink(lock_file):
        return False

    is_stale = False
    try:
        if os.path.islink(lock_file):
            target = os.readlink(lock_file)
            parts = target.split("-")
            if len(parts) >= 2:
                try:
                    pid = int(parts[-1])
                    try:
                        os.kill(pid, 0)
                        is_stale = False
                    except OSError:
                        is_stale = True
                except ValueError:
                    is_stale = True
            else:
                is_stale = True
        elif os.path.isfile(lock_file):
            with open(lock_file, "r") as f:
                content = f.read().strip()
            parts = content.split("-")
            pid_cand = parts[-1] if parts else content
            try:
                pid = int(pid_cand)
                try:
                    os.kill(pid, 0)
                    is_stale = False
                except OSError:
                    is_stale = True
            except ValueError:
                is_stale = True
        else:
            is_stale = True
    except Exception:
        is_stale = False

    if is_stale:
        for fname in ["SingletonLock", "SingletonSocket", "SingletonCookie"]:
            fpath = os.path.join(data_dir, fname)
            try:
                if os.path.islink(fpath) or os.path.exists(fpath):
                    if os.path.isdir(fpath) and not os.path.islink(fpath):
                        shutil.rmtree(fpath, ignore_errors=True)
                    else:
                        os.unlink(fpath)
            except Exception:
                pass
        return True
    return False


def build_chrome_args(
    port: int = DEFAULT_CDP_PORT,
    extension_path: Optional[str] = None,
    user_data_dir: Optional[str] = None,
    url: Optional[str] = None,
    headless: bool = False,
    extra_args: Optional[List[str]] = None
) -> List[str]:
    """
    Constructs CLI arguments adhering to the GPT-6 Astra Chrome specification.
    Includes --remote-debugging-port, --disable-features=DevToolsDebuggingRestrictions,
    --load-extension, and isolated --user-data-dir.
    """
    ext_path = extension_path if extension_path is not None else get_default_extension_path()
    data_dir = os.path.abspath(os.path.expanduser(user_data_dir)) if user_data_dir is not None else get_default_user_data_dir()

    args = [
        f"--remote-debugging-port={port}",
        "--disable-features=DevToolsDebuggingRestrictions",
        f"--user-data-dir={data_dir}",
        "--no-first-run",
        "--no-default-browser-check"
    ]

    if ext_path:
        args.append(f"--load-extension={ext_path}")

    if headless:
        args.append("--headless=new")

    if extra_args:
        args.extend(extra_args)

    if url:
        args.append(url)

    return args


def is_chrome_running_with_cdp(port: int = DEFAULT_CDP_PORT, host: Optional[str] = None, timeout: float = 1.0) -> bool:
    """Checks if a browser instance is responding to CDP HTTP queries on the given port."""
    hosts = [host] if host else ["[::1]", "localhost", "127.0.0.1"]
    for h in hosts:
        url = f"http://{h}:{port}/json/version"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AntigravityChromeLauncher"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            continue
    return False


def probe_socket(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    """
    Performs a raw TCP socket connection probe to determine if a port is listening.
    """
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (ConnectionRefusedError, TimeoutError, OSError):
        return False


def probe_cdp_port(port: int = DEFAULT_CDP_PORT, timeout: float = 1.0) -> Dict[str, Any]:
    """
    Probes port with socket and HTTP checks, returning full diagnostic details.
    """
    if is_chrome_running_with_cdp(port=port, timeout=timeout):
        version_data = None
        for h in ["127.0.0.1", "localhost", "[::1]"]:
            try:
                req = urllib.request.Request(
                    f"http://{h}:{port}/json/version",
                    headers={"User-Agent": "AntigravityChromeLauncher"}
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    if resp.status == 200:
                        import json
                        version_data = json.loads(resp.read().decode("utf-8"))
                        break
            except Exception:
                pass
        return {
            "reachable": True,
            "socket_open": True,
            "port": port,
            "version": version_data,
            "diagnostic": f"CDP is active and reachable on port {port}."
        }

    socket_open = False
    for h in ["127.0.0.1", "localhost", "::1"]:
        if probe_socket(port, host=h, timeout=min(timeout, 0.5)):
            socket_open = True
            break

    if socket_open:
        diag = (
            f"Port {port} is open at the TCP socket layer, but does not respond with valid CDP JSON on /json/version. "
            f"Another process or conflicting service may be occupying port {port}."
        )
    else:
        diag = (
            f"Port {port} is closed (no TCP socket connection could be established). "
            f"Chrome process either failed to bind --remote-debugging-port={port} or exited prematurely."
        )

    return {
        "reachable": False,
        "socket_open": socket_open,
        "port": port,
        "version": None,
        "diagnostic": diag
    }


def launch_chrome(
    port: int = DEFAULT_CDP_PORT,
    extension_path: Optional[str] = None,
    user_data_dir: Optional[str] = None,
    url: Optional[str] = None,
    headless: bool = True,
    extra_args: Optional[List[str]] = None,
    chrome_binary: Optional[str] = None,
    detached: bool = True
) -> subprocess.Popen:
    """
    Launches Google Chrome with remote debugging and extension bridge configured.
    Defaults to headless=True for true background execution without window popping or focus theft.
    """
    binary = chrome_binary or os.environ.get("CHROME_PATH") or find_chrome_binary()
    args = build_chrome_args(
        port=port,
        extension_path=extension_path,
        user_data_dir=user_data_dir,
        url=url,
        headless=headless,
        extra_args=extra_args
    )

    cmd = [binary] + args
    data_dir = os.path.abspath(os.path.expanduser(user_data_dir)) if user_data_dir is not None else get_default_user_data_dir()
    os.makedirs(data_dir, exist_ok=True)
    cleanup_stale_profile_locks(data_dir)

    kwargs: Dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL
    }
    if detached and sys.platform != "win32":
        kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **kwargs)
    return proc


def ensure_browser(
    port: int = DEFAULT_CDP_PORT,
    extension_path: Optional[str] = None,
    user_data_dir: Optional[str] = None,
    url: Optional[str] = None,
    headless: bool = True,
    wait_timeout: float = 10.0,
    chrome_binary: Optional[str] = None
) -> Dict[str, Any]:
    """
    Ensures Chrome is active with CDP enabled on the target port.
    Defaults to headless=True for true background execution without window popping or focus theft.
    If already running, returns status immediately. Otherwise, launches Chrome
    and polls until CDP responds or timeout elapses.
    """
    if is_chrome_running_with_cdp(port=port):
        opened_tab = None
        if url:
            try:
                from src.perception.chrome_cdp import ChromeCDPInspector
                inspector = ChromeCDPInspector(port=port)
                opened_tab = inspector.open_tab(url)
            except Exception:
                try:
                    req = urllib.request.Request(f"http://127.0.0.1:{port}/json/new?{url}", headers={'User-Agent': 'AntigravityChromeLauncher'}, method="PUT")
                    with urllib.request.urlopen(req, timeout=3.0) as resp:
                        import json
                        opened_tab = json.loads(resp.read().decode('utf-8'))
                except Exception:
                    pass
        return {
            "ok": True,
            "status": "already_running",
            "port": port,
            "tab": opened_tab,
            "message": f"Chrome is already running with CDP on port {port}." + (f" Opened {url} in background tab." if url else "")
        }

    try:
        proc = launch_chrome(
            port=port,
            extension_path=extension_path,
            user_data_dir=user_data_dir,
            url=url,
            headless=headless,
            chrome_binary=chrome_binary
        )
    except Exception as e:
        return {
            "ok": False,
            "status": "launch_failed",
            "port": port,
            "error": str(e)
        }

    resolved_profile = os.path.abspath(os.path.expanduser(user_data_dir)) if user_data_dir is not None else get_default_user_data_dir()
    deadline = time.time() + wait_timeout
    while time.time() < deadline:
        if is_chrome_running_with_cdp(port=port):
            return {
                "ok": True,
                "status": "launched",
                "port": port,
                "pid": proc.pid,
                "user_data_dir": resolved_profile,
                "message": f"Chrome successfully launched with CDP on port {port}."
            }

        poll_res = proc.poll() if hasattr(proc, "poll") else None
        if isinstance(poll_res, int):
            time.sleep(0.2)
            if is_chrome_running_with_cdp(port=port):
                return {
                    "ok": True,
                    "status": "launched",
                    "port": port,
                    "pid": proc.pid,
                    "user_data_dir": resolved_profile,
                    "message": f"Chrome successfully launched with CDP on port {port}."
                }
            probe = probe_cdp_port(port=port, timeout=0.5)
            diag_reason = (
                f"Chrome process (PID {proc.pid}) exited immediately with returncode {poll_res}. "
                f"If an existing Chrome instance is running on the default profile without remote debugging, Chrome may have forwarded the launch request to it. "
                f"Ensure user_data_dir is an isolated profile path (current: {resolved_profile})."
                if poll_res == 0 else
                f"Chrome process (PID {proc.pid}) exited with error code {poll_res} before CDP endpoint could be reached."
            )
            return {
                "ok": False,
                "status": "launch_exited",
                "port": port,
                "pid": proc.pid,
                "exit_code": poll_res,
                "user_data_dir": resolved_profile,
                "diagnostic": diag_reason,
                "probe": probe,
                "error": f"Chrome launched with PID {proc.pid}, but process exited with code {poll_res} before port {port} became reachable. {diag_reason}"
            }

        time.sleep(0.2)

    probe = probe_cdp_port(port=port, timeout=0.5)
    return {
        "ok": False,
        "status": "cdp_timeout",
        "port": port,
        "pid": proc.pid,
        "user_data_dir": resolved_profile,
        "probe": probe,
        "diagnostic": probe.get("diagnostic", ""),
        "error": f"Chrome launched with PID {proc.pid}, but CDP port {port} was not reachable within {wait_timeout}s. {probe.get('diagnostic', '')}"
    }


def is_chrome_process_running() -> bool:
    """Checks whether any Google Chrome process is currently running on macOS."""
    try:
        res = subprocess.run(["pgrep", "-x", "Google Chrome"], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip():
            return True
        res = subprocess.run(["pgrep", "-f", "Google Chrome.app/Contents/MacOS/Google Chrome"], capture_output=True, text=True)
        if res.returncode == 0 and res.stdout.strip():
            return True
    except Exception:
        pass
    try:
        script = 'tell application "System Events" to return (exists process "Google Chrome")'
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if res.returncode == 0 and "true" in res.stdout.strip().lower():
            return True
    except Exception:
        pass
    return False


def terminate_chrome(timeout: float = 5.0) -> bool:
    """
    Gracefully terminates running Google Chrome instances on macOS.
    Sends graceful quit request via AppleScript, waits up to timeout,
    and falls back to SIGTERM if process persists.
    """
    try:
        subprocess.run(["osascript", "-e", 'tell application "Google Chrome" to quit'], capture_output=True, timeout=2.0)
    except Exception:
        pass

    deadline = time.time() + timeout
    while time.time() < deadline:
        if not is_chrome_process_running():
            return True
        time.sleep(0.25)

    try:
        subprocess.run(["pkill", "-TERM", "-x", "Google Chrome"], capture_output=True)
    except Exception:
        pass
    time.sleep(0.5)
    return not is_chrome_process_running()


def launch_authenticated_chrome(
    port: int = DEFAULT_CDP_PORT,
    restore_session: bool = True,
    user_data_dir: Optional[str] = None,
    url: Optional[str] = None,
    headless: bool = False,
    wait_timeout: float = 10.0,
    chrome_binary: Optional[str] = None,
    extra_args: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Launches Google Chrome using the authentic user profile with remote debugging enabled on port 9222.
    
    1. If Chrome is already running with CDP on port 9222, verifies connectivity to
       http://127.0.0.1:9222/json/version and returns cleanly.
    2. If Chrome is running without port 9222, gracefully terminates Chrome and relaunches
       it pointing to user_data_dir with --remote-debugging-port=9222 and --restore-last-session.
    3. If Chrome is not running, directly launches it with the specified CDP port and profile.
    """
    # 1. Check if Chrome is already running with CDP on the target port
    if is_chrome_running_with_cdp(port=port):
        version_info = None
        for host in ["127.0.0.1", "localhost", "[::1]"]:
            try:
                req = urllib.request.Request(
                    f"http://{host}:{port}/json/version",
                    headers={"User-Agent": "AntigravityChromeLauncher"}
                )
                with urllib.request.urlopen(req, timeout=2.0) as resp:
                    if resp.status == 200:
                        import json
                        version_info = json.loads(resp.read().decode("utf-8"))
                        break
            except Exception:
                continue

        return {
            "ok": True,
            "status": "already_running",
            "port": port,
            "version": version_info,
            "message": f"Chrome is already running with CDP on port {port}."
        }

    # 2. Detect if Chrome is running without port 9222
    terminated_existing = False
    if is_chrome_process_running():
        terminated_existing = True
        terminate_chrome(timeout=5.0)

    # 3. Build launch arguments with authentic profile
    binary = chrome_binary or os.environ.get("CHROME_PATH") or find_chrome_binary()
    data_dir = user_data_dir if user_data_dir is not None else DEFAULT_AUTHENTICATED_PROFILE_DIR
    resolved_dir = os.path.abspath(os.path.expanduser(data_dir))
    cleanup_stale_profile_locks(resolved_dir)

    args = [
        f"--remote-debugging-port={port}",
        f"--user-data-dir={data_dir}",
        "--disable-features=DevToolsDebuggingRestrictions",
        "--no-first-run",
        "--no-default-browser-check"
    ]
    if restore_session:
        args.append("--restore-last-session")
    if headless:
        args.append("--headless=new")
    if extra_args:
        args.extend(extra_args)
    if url:
        args.append(url)

    cmd = [binary] + args

    kwargs: Dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL
    }
    if sys.platform != "win32":
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen(cmd, **kwargs)
    except Exception as e:
        return {
            "ok": False,
            "status": "launch_failed",
            "port": port,
            "error": str(e)
        }

    # 4. Wait for CDP endpoint to respond
    deadline = time.time() + wait_timeout
    while time.time() < deadline:
        if is_chrome_running_with_cdp(port=port):
            version_info = None
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/json/version",
                    headers={"User-Agent": "AntigravityChromeLauncher"}
                )
                with urllib.request.urlopen(req, timeout=2.0) as resp:
                    if resp.status == 200:
                        import json
                        version_info = json.loads(resp.read().decode("utf-8"))
            except Exception:
                pass

            return {
                "ok": True,
                "status": "restarted" if terminated_existing else "launched",
                "port": port,
                "pid": proc.pid,
                "version": version_info,
                "user_data_dir": data_dir,
                "message": f"Authenticated Chrome successfully {'restarted' if terminated_existing else 'launched'} with CDP on port {port}."
            }

        poll_res = proc.poll() if hasattr(proc, "poll") else None
        if isinstance(poll_res, int):
            time.sleep(0.2)
            if is_chrome_running_with_cdp(port=port):
                version_info = None
                try:
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/json/version",
                        headers={"User-Agent": "AntigravityChromeLauncher"}
                    )
                    with urllib.request.urlopen(req, timeout=2.0) as resp:
                        if resp.status == 200:
                            import json
                            version_info = json.loads(resp.read().decode("utf-8"))
                except Exception:
                    pass

                return {
                    "ok": True,
                    "status": "restarted" if terminated_existing else "launched",
                    "port": port,
                    "pid": proc.pid,
                    "version": version_info,
                    "user_data_dir": data_dir,
                    "message": f"Authenticated Chrome successfully {'restarted' if terminated_existing else 'launched'} with CDP on port {port}."
                }

            probe = probe_cdp_port(port=port, timeout=0.5)
            diag_reason = (
                f"Chrome process (PID {proc.pid}) exited immediately with returncode {poll_res}."
            )
            return {
                "ok": False,
                "status": "cdp_timeout",
                "port": port,
                "pid": proc.pid,
                "exit_code": poll_res,
                "user_data_dir": data_dir,
                "diagnostic": diag_reason,
                "probe": probe,
                "error": f"Chrome launched with PID {proc.pid}, but CDP port {port} was not reachable within {wait_timeout}s. {diag_reason}"
            }

        time.sleep(0.25)

    probe = probe_cdp_port(port=port, timeout=0.5)
    return {
        "ok": False,
        "status": "cdp_timeout",
        "port": port,
        "pid": proc.pid,
        "user_data_dir": data_dir,
        "probe": probe,
        "diagnostic": probe.get("diagnostic", ""),
        "error": f"Chrome launched with PID {proc.pid}, but CDP port {port} was not reachable within {wait_timeout}s. {probe.get('diagnostic', '')}"
    }


def open_personal_tab(url: str, hide: bool = True, reuse_existing: bool = True) -> Dict[str, Any]:
    """
    Opens a URL in the user's real, personal Google Chrome in the background.
    Uses native macOS AppleScript and Cocoa NSRunningApplication to ensure:
    1. Tab deduplication: If a tab matching the URL or domain is already open,
       it reuses and focuses that tab instead of creating clutter.
    2. The tab opens in window 1 of personal Chrome (preserving existing logins).
    3. Chrome stays 100% hidden/backgrounded (zero screen occupancy, zero focus theft).
    4. Antigravity remains the active frontmost application.
    """
    import subprocess
    from urllib.parse import urlparse
    try:
        from AppKit import NSWorkspace, NSApplicationActivateIgnoringOtherApps
        ws = NSWorkspace.sharedWorkspace()
    except ImportError:
        ws = None

    antigravity_app = None
    if ws:
        for app in ws.runningApplications():
            if "antigravity" in app.localizedName().lower():
                antigravity_app = app
                break

    parsed = urlparse(url)
    domain_key = parsed.netloc.lower()
    if domain_key.startswith("www."):
        domain_key = domain_key[4:]
    path_key = parsed.path.lower() if len(parsed.path) > 1 else ""
    target_needle = domain_key + (path_key if path_key and len(path_key) > 5 else "")

    script = f'''tell application "Google Chrome"
        if (count of windows) = 0 then
            make new window
        end if
        tell window 1
            set foundIdx to 0
            if {str(reuse_existing).lower()} then
                repeat with i from 1 to count of tabs
                    set tURL to URL of tab i
                    if tURL contains "{target_needle}" or tURL is "{url}" then
                        set foundIdx to i
                        exit repeat
                    end if
                end repeat
            end if
            if foundIdx > 0 then
                set active tab index to foundIdx
                return "reused:" & (foundIdx as text)
            else
                make new tab with properties {{URL:"{url}"}}
                return "created:" & (count of tabs as text)
            end if
        end tell
    end tell'''
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)

    if hide and ws and antigravity_app:
        antigravity_app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)

    output = proc.stdout.strip()
    reused = output.startswith("reused:")
    tab_idx = int(output.split(":", 1)[1]) if ":" in output else None

    return {
        "ok": proc.returncode == 0,
        "url": url,
        "reused": reused,
        "tab_index": tab_idx,
        "hidden": hide,
        "error": proc.stderr.strip() if proc.returncode != 0 else None
    }


def list_personal_tabs(window_index: int = 1) -> List[Dict[str, Any]]:
    """
    Returns a list of all open tabs in the specified window of the user's personal Google Chrome.
    Each tab dictionary contains: 'index', 'title', and 'url'.
    """
    import subprocess
    script = f'''tell application "Google Chrome"
        if (count of windows) < {window_index} then
            return ""
        end if
        tell window {window_index}
            set tabList to ""
            repeat with i from 1 to count of tabs
                set tURL to URL of tab i
                set tTitle to title of tab i
                set tabList to tabList & (i as text) & "\\t" & tTitle & "\\t" & tURL & "\\n"
            end repeat
            return tabList
        end tell
    end tell'''
    proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    
    tabs = []
    for line in proc.stdout.strip().split("\n"):
        parts = line.split("\t")
        if len(parts) >= 3:
            tabs.append({
                "index": int(parts[0]),
                "title": parts[1],
                "url": parts[2]
            })
    return tabs


def get_active_app() -> str:
    """Returns the name of the current frontmost application on macOS."""
    try:
        from AppKit import NSWorkspace
        ws = NSWorkspace.sharedWorkspace()
        front = ws.frontmostApplication()
        return front.localizedName() if front else "Unknown"
    except Exception:
        import subprocess
        script = 'tell application "System Events" to return name of first application process whose frontmost is true'
        proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        return proc.stdout.strip() if proc.returncode == 0 else "Unknown"



if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Antigravity-OS Chrome Launcher")
    parser.add_argument("--port", type=int, default=DEFAULT_CDP_PORT, help="CDP remote debugging port")
    parser.add_argument("--url", type=str, default=None, help="Initial URL to open")
    parser.add_argument("--headless", action="store_true", default=True, help="Launch in headless mode (default: True)")
    parser.add_argument("--headed", dest="headless", action="store_false", help="Launch in visible GUI mode")
    parser.add_argument("--check", action="store_true", help="Check if CDP is responding")
    parser.add_argument("--auth", action="store_true", help="Launch authenticated user Chrome profile on port 9222")
    parser.add_argument("--restore-session", action="store_true", default=True, help="Restore last session tabs")
    args = parser.parse_args()

    if args.check:
        running = is_chrome_running_with_cdp(port=args.port)
        print(f"CDP on port {args.port} running: {running}")
        sys.exit(0 if running else 1)

    if args.auth:
        res = launch_authenticated_chrome(port=args.port, restore_session=args.restore_session, url=args.url, headless=args.headless)
    else:
        res = ensure_browser(port=args.port, url=args.url, headless=args.headless)
    print(res)
