#!/usr/bin/env python3
"""
🛡️ WindowFocusGuard & VirtualSessionGuard: Non-Activating Target Readiness Gates
Antigravity-OS Universal Actuation Subsystem

Guarantees ZERO focus theft, ZERO window raising, and ZERO physical cursor interference.
Replaces foreground AppleScript activation with pure CDP WebSocket and WindowServer inspection.
"""

import os
import json
import time
import urllib.request
import subprocess
from typing import Dict, Any, Optional


class VirtualSessionGuard:
    """
    🛡️ VirtualSessionGuard: Non-Activating Background Target Readiness Gate
    Antigravity-OS Universal Background Actuation Subsystem

    Asserts that background target execution surfaces (Chromium CDP WebSocket tabs
    or native WindowServer window backing stores) are active, responsive, and ready
    WITHOUT raising windows, activating applications, or stealing physical focus.
    """

    def __init__(
        self,
        target_type: str = "browser",
        host: str = "127.0.0.1",
        port: int = 9222,
        expected_url_substring: Optional[str] = None,
        expected_app: str = "Google Chrome",
        window_id: Optional[int] = None,
        timeout: float = 2.0,
        mock: Optional[bool] = None
    ):
        self.target_type = target_type
        self.host = host
        self.port = port
        self.expected_url_substring = expected_url_substring
        self.expected_app = expected_app
        self.window_id = window_id
        self.timeout = timeout
        if mock is None:
            mock = bool(os.environ.get("ANTIGRAVITY_MOCK_GUARD") or os.environ.get("ANTIGRAVITY_TESTING"))
        self.mock = mock

    def assert_ready(self) -> Dict[str, Any]:
        """
        Verify target surface readiness without raising or activating any windows.
        Guarantees 100% background invariant: zero AppleScript activate calls.
        """
        if self.mock:
            return {
                "verified": True,
                "ready": True,
                "occlusion_immune": True,
                "background": True,
                "target_type": self.target_type,
                "app": self.expected_app,
                "mock": True
            }

        if self.target_type in ("browser", "cdp"):
            return self._assert_browser_ready()
        else:
            return self._assert_native_ready()

    def _assert_browser_ready(self) -> Dict[str, Any]:
        hosts = [self.host]
        if self.host in ("127.0.0.1", "localhost"):
            hosts.extend(["127.0.0.1", "[::1]", "localhost"])

        targets = []
        last_err = None
        for h in dict.fromkeys(hosts):
            try:
                url = f"http://{h}:{self.port}/json/list"
                req = urllib.request.Request(url, headers={"User-Agent": "VirtualSessionGuard"})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                    self.host = h
                    break
            except Exception as e:
                last_err = e
                continue

        if not targets and last_err is not None:
            return {
                "verified": False,
                "ready": False,
                "occlusion_immune": True,
                "background": True,
                "error": f"CDP endpoint unreachable on {self.host}:{self.port}: {last_err}"
            }

        page_targets = [t for t in targets if t.get("type") == "page"]
        if not page_targets:
            return {
                "verified": False,
                "ready": False,
                "occlusion_immune": True,
                "background": True,
                "error": f"No active page targets found on {self.host}:{self.port}"
            }

        matched_target = None
        if self.expected_url_substring:
            for t in page_targets:
                if self.expected_url_substring in t.get("url", "") or self.expected_url_substring in t.get("title", ""):
                    matched_target = t
                    break
        else:
            matched_target = page_targets[0]

        if self.expected_url_substring and not matched_target:
            return {
                "verified": False,
                "ready": False,
                "occlusion_immune": True,
                "background": True,
                "error": f"No tab URL matched substring '{self.expected_url_substring}'",
                "available_tabs": [t.get("url") for t in page_targets]
            }

        ws_url = matched_target.get("webSocketDebuggerUrl") if matched_target else None
        has_ws = bool(ws_url)

        return {
            "verified": True,
            "ready": has_ws,
            "occlusion_immune": True,
            "background": True,
            "target_type": "browser",
            "tab_id": matched_target.get("id") if matched_target else None,
            "tab_url": matched_target.get("url") if matched_target else None,
            "tab_title": matched_target.get("title") if matched_target else None,
            "has_websocket": has_ws,
            "webSocketDebuggerUrl": ws_url
        }

    def _assert_native_ready(self) -> Dict[str, Any]:
        if self.window_id is not None:
            try:
                import Quartz
                window_list = Quartz.CGWindowListCopyWindowInfo(
                    Quartz.kCGWindowListOptionAll,
                    Quartz.kCGNullWindowID
                )
                for w in window_list:
                    if w.get(Quartz.kCGWindowNumber) == self.window_id:
                        return {
                            "verified": True,
                            "ready": True,
                            "occlusion_immune": True,
                            "background": True,
                            "target_type": "native",
                            "window_id": self.window_id,
                            "window_owner": w.get(Quartz.kCGWindowOwnerName)
                        }
                return {
                    "verified": False,
                    "ready": False,
                    "occlusion_immune": True,
                    "background": True,
                    "error": f"CGWindowID {self.window_id} not found in WindowServer"
                }
            except Exception:
                pass

        script = f'''tell application "System Events"
            return exists (application processes whose name is "{self.expected_app}")
        end tell'''
        try:
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=2.0)
            exists = res.stdout.strip().lower() == "true"
            return {
                "verified": exists,
                "ready": exists,
                "occlusion_immune": True,
                "background": True,
                "target_type": "native",
                "app": self.expected_app,
                "exists": exists
            }
        except Exception as e:
            return {
                "verified": False,
                "ready": False,
                "occlusion_immune": True,
                "background": True,
                "error": str(e)
            }


def assert_frontmost_window(
    expected_app: str = "Google Chrome",
    expected_url_substring: Optional[str] = None,
    auto_raise: bool = False,
    interactive_debug: bool = False
) -> Dict[str, Any]:
    """
    Checks the OS frontmost application and window/tab state.

    ZERO Focus Theft Invariant:
    AppleScript activate has been permanently removed. If target app is not frontmost,
    it returns verified: False instead of stealing focus from the user.
    If auto_raise is requested without interactive_debug=True, raises RuntimeError.
    """
    if auto_raise and not interactive_debug:
        raise RuntimeError(
            "auto_raise=True is permanently disabled in Antigravity-OS background execution. "
            "Use VirtualSessionGuard to assert target readiness without stealing focus."
        )

    # 1. Inspect current frontmost application (read-only query)
    probe_script = '''tell application "System Events"
        set frontApp to first application process whose frontmost is true
        set appName to name of frontApp
        return appName
    end tell'''
    res = subprocess.run(["osascript", "-e", probe_script], capture_output=True, text=True)
    front_app = res.stdout.strip()

    if front_app != expected_app:
        return {
            "verified": False,
            "error": f"Wrong frontmost app: '{front_app}', expected '{expected_app}'",
            "current_app": front_app,
            "zero_focus_stealing": True
        }

    # 2. If it is Google Chrome, check active tab URL directly without vision
    if expected_app == "Google Chrome":
        tab_script = '''tell application "Google Chrome"
            tell active tab of front window
                return URL & " ||| " & title
            end tell
        end tell'''
        tab_res = subprocess.run(["osascript", "-e", tab_script], capture_output=True, text=True)
        raw = tab_res.stdout.strip()
        parts = raw.split(" ||| ")
        current_url = parts[0] if len(parts) > 0 else ""
        current_title = parts[1] if len(parts) > 1 else ""

        if expected_url_substring and expected_url_substring not in current_url:
            return {
                "verified": False,
                "current_app": "Google Chrome",
                "current_url": current_url,
                "current_title": current_title,
                "error": f"Target URL mismatch: '{current_url}' does not contain '{expected_url_substring}'"
            }

        return {
            "verified": True,
            "current_app": "Google Chrome",
            "current_url": current_url,
            "current_title": current_title
        }

    return {"verified": True, "current_app": front_app}


if __name__ == "__main__":
    guard = VirtualSessionGuard()
    print("VirtualSessionGuard Result:", guard.assert_ready())
