"""
🔄 Antigravity-OS: Autonomous Multi-Tab Browser Action Loop
Chains semantic entity resolution, multi-tab orchestration, ZERO_VISION_DOM perception,
dynamic screen calibration, and biological Virtual Cursor actuation into an end-to-end
autonomous browser agent.

Capabilities:
  - Multi-tab orchestration (e.g. "open 3 tabs: google flights, makemytrip, isro")
  - Semantic entity resolution (e.g. "make mynd" -> makemytrip.com, "isro" -> isro.gov.in)
  - In-page input field localization, virtual cursor gliding, typing, and submitting
  - In-page content and headline extraction
  - Live empirical latency and execution telemetry
"""

import os
import sys
import time
import json
import re
import subprocess
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple, Any

from src.bridge.perception_actuation_bridge import PerceptionActuationBridge, BridgeBenchmarkResult
from src.actuation.fast_actuator import FastActuator


@dataclass
class ActionStepRecord:
    """Telemetry record for a single atomic action in the multi-step plan."""
    step_index: int
    action_type: str
    target: str
    parameter: Optional[str]
    status: str
    latency_ms: float
    detail: str


class BrowserActionLoop:
    """
    Autonomous multi-tab browser execution engine.
    Orchestrates tab management, navigation, element finding,
    virtual cursor gliding, physical typing, clicking, and page scraping.
    Conforms strictly to Invariant 10: Zero URL Parameter Injection & Embodied Execution.
    """

    def __init__(self, speed_mode: str = "fast", hold_time: float = 0.8):
        self.bridge = PerceptionActuationBridge()
        self.cursor = self.bridge._get_cursor()
        self.fast_actuator = FastActuator(virtual_cursor=True, virtual_cursor_controller=self.cursor)
        self.speed_mode = speed_mode
        self.hold_time = hold_time
        self.history: List[ActionStepRecord] = []
        self.extracted_findings: Dict[str, Any] = {}

    def close(self):
        self.bridge.close()

    def execute_chrome_js(self, script: str) -> str:
        return self.bridge.execute_chrome_js(script)

    def open_new_tab(self, url: str) -> bool:
        """Opens a new tab in Chrome with target URL via clean AppleScript."""
        apple_script = f'''
        tell application "Google Chrome"
            if (count of windows) is 0 then
                make new window
            end if
            set newTab to make new tab at end of tabs of front window with properties {{URL:"{url}"}}
            set active tab index of front window to (count of tabs of front window)
            return true
        end tell
        '''
        try:
            res = subprocess.run(['osascript', '-e', apple_script], capture_output=True, text=True, timeout=5.0)
            return res.returncode == 0
        except Exception:
            return False

    def navigate_active_tab(self, url: str) -> bool:
        """Navigates the currently active Chrome tab to target URL."""
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
        js = f"window.location.href = '{url}'; true;"
        res = self.execute_chrome_js(js)
        return res.lower() == "true"

    def switch_to_tab(self, tab_index: int) -> bool:
        """Switches active tab to 1-indexed tab number."""
        apple_script = f'''
        tell application "Google Chrome"
            set active tab index of front window to {tab_index}
            return true
        end tell
        '''
        try:
            res = subprocess.run(['osascript', '-e', apple_script], capture_output=True, text=True, timeout=3.0)
            return res.returncode == 0
        except Exception:
            return False

    def wait_for_load(self, timeout: float = 8.0, check_interval: float = 0.25) -> bool:
        """Polls document.readyState until 'complete' or timeout."""
        start_time = time.time()
        while time.time() - start_time < timeout:
            js = "document.readyState"
            state = self.execute_chrome_js(js)
            if state.lower() == "complete":
                time.sleep(0.4)  # Settling delay for dynamic rendering
                return True
            time.sleep(check_interval)
        return False

    def click(self, target_query: str) -> BridgeBenchmarkResult:
        """Locates target element via ZERO_VISION_DOM, glides virtual cursor, and clicks."""
        res = self.bridge.navigate_and_actuate(
            query=target_query,
            speed_mode=self.speed_mode,
            click=True,
            pulse=True
        )
        if self.hold_time > 0:
            time.sleep(self.hold_time)
        return res

    def type_into(self, target_query: str, text: str, press_enter: bool = True) -> Dict[str, Any]:
        """
        Locates target input field, glides virtual cursor to it,
        focuses the input, injects the text, and optionally submits/presses Enter.
        """
        t0 = time.perf_counter()

        # 1. Locate the input field using ZERO_VISION_DOM
        elements = self.bridge.extract_dom_elements(max_elements=40)
        matched = self.bridge.find_target_element(target_query, elements)

        if not matched:
            for el in elements:
                if el.get("tag") in ("input", "textarea") or "search" in (el.get("text") or "").lower():
                    matched = el
                    break

        if not matched:
            total_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "status": "NOT_FOUND",
                "error": f"Could not find input target matching '{target_query}'",
                "latency_ms": total_ms
            }

        # 2. Glide cursor to the field and pulse
        geom = self.bridge.probe_chrome_geometry()
        dom_cx = matched["center"]["x"]
        dom_cy = matched["center"]["y"]
        screen_x, screen_y = self.bridge.translate_dom_to_screen(dom_cx, dom_cy, geom)

        cursor = self.bridge._get_cursor()
        effective_duration = 0.0 if self.speed_mode == "instant" else (220.0 if self.speed_mode == "fast" else 400.0)
        cursor.glide_to(screen_x, screen_y, duration_ms=effective_duration, wait=True)
        cursor.pulse(wait=True)

        # 3. Physically focus field via native CoreGraphics click through overlay
        cursor.click(screen_x, screen_y)
        self.fast_actuator.left_click(screen_x, screen_y)
        time.sleep(0.15)

        # 4. Physically type text using native CoreGraphics Unicode keyboard events
        inter_char_delay = 0.08 if self.speed_mode == "human" else (0.02 if self.speed_mode == "fast" else 0.0)
        for ch in text:
            self.fast_actuator.type_text(ch)
            if inter_char_delay > 0:
                time.sleep(inter_char_delay)

        if press_enter:
            time.sleep(0.15)
            self.fast_actuator.key_press('return')

        total_ms = (time.perf_counter() - t0) * 1000.0

        if self.hold_time > 0:
            time.sleep(self.hold_time)

        return {
            "status": "SUCCESS",
            "target": matched.get("text", "Input"),
            "index": matched["index"],
            "screen_coords": (screen_x, screen_y),
            "text": text,
            "press_enter": press_enter,
            "latency_ms": total_ms
        }

    def extract_page_insights(self) -> Dict[str, Any]:
        """Extracts title, top headings, and recent updates from active tab DOM."""
        js = """
        (function() {
            const title = document.title || '';
            const headings = Array.from(document.querySelectorAll('h1, h2, h3, .news-title, .card-title, .update, [role="heading"]'))
                .map(el => (el.innerText || '').trim())
                .filter(t => t.length > 8 && t.length < 150)
                .slice(0, 5);

            const paragraphs = Array.from(document.querySelectorAll('p, .desc, .content, .article-body'))
                .map(el => (el.innerText || '').trim())
                .filter(t => t.length > 20 && t.length < 250)
                .slice(0, 3);

            return JSON.stringify({
                title: title,
                headlines: headings,
                summary_snippets: paragraphs
            });
        })();
        """
        raw = self.execute_chrome_js(js)
        if raw:
            try:
                return json.loads(raw)
            except Exception:
                pass
        return {"title": "", "headlines": [], "summary_snippets": []}

    def parse_task_intent(self, prompt: str) -> List[Dict[str, Any]]:
        """
        Deconstructs task prompts into embodied UI actions adhering to Invariant 10:
        - Base URLs only (no URL search query parameters ?q=...)
        - In-page typing via FastActuator physical keyboard events
        - Physical clicking via Virtual Cursor
        """
        steps = []
        p_lower = prompt.lower().strip()

        # Standard fallback parser for single-goal tasks
        urls = re.findall(r'(?:https?://)?(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(?:/[^\s,]*)?', prompt)
        is_new_tab = bool(re.search(r'\b(new tab|another tab|open tab)\b', prompt, re.I))

        if urls:
            target_url = urls[0]
            if not target_url.startswith("http"):
                target_url = "https://" + target_url
            if is_new_tab:
                steps.append({"action": "open_tab", "url": target_url})
            else:
                steps.append({"action": "navigate", "url": target_url})
            steps.append({"action": "wait_for_load", "timeout": 8.0})

        search_match = re.search(r'(?:search for|search|query|lookup)\s+["\']?([^"\',;.]+)["\']?', prompt, re.I)
        if search_match:
            query_term = search_match.group(1).strip()
            if not any(u in query_term for u in urls):
                steps.append({"action": "type_into", "target": "search", "text": query_term, "press_enter": True})
                steps.append({"action": "wait_for_load", "timeout": 6.0})

        click_matches = re.findall(r'click\s+(?:on\s+)?(?:the\s+)?["\']?([^"\',;.]+)["\']?', prompt, re.I)
        for c in click_matches:
            c_term = c.strip()
            if c_term.lower() in ("first link", "1st link", "first result", "1"):
                steps.append({"action": "click", "target": "1"})
            elif c_term.lower() not in ("it", "button", "link"):
                steps.append({"action": "click", "target": c_term})

        return steps

    def run_autonomous_task(self, task_input: Any) -> List[ActionStepRecord]:
        """
        Main Autonomous Driver Loop:
        Executes mission, controls Virtual Cursor with biological kinematics,
        types natively via FastActuator, and extracts key findings.
        Accepts either a natural language prompt or pre-compiled plan steps from Gemini.
        """
        if isinstance(task_input, list):
            steps = task_input
            prompt = f"Plan with {len(steps)} steps"
        else:
            prompt = str(task_input)
            steps = self.parse_task_intent(prompt)

        print("\n" + "=" * 76)
        print("  🤖 Antigravity-OS: Autonomous Browser Action Agent")
        print("=" * 76)
        print(f"🎯 Task: \"{prompt}\"")
        print(f"⚡ Kinematic Speed: {self.speed_mode.upper()} | Hold: {self.hold_time}s")

        if not steps:
            steps = [{"action": "click", "target": prompt}]

        print(f"\n📋 Action Plan ({len(steps)} steps):")
        for i, s in enumerate(steps, 1):
            act = s.get("action")
            desc = s.get("label") or s.get("url") or s.get("text") or s.get("target") or ""
            print(f"   [{i}] {act.upper():<18} : {desc}")

        print("\n🚀 Executing Plan Live in Google Chrome...")
        print("-" * 76)

        results = []
        for i, s in enumerate(steps, 1):
            action_type = s["action"]
            t_step_start = time.perf_counter()
            status = "SUCCESS"
            detail = ""

            try:
                if action_type == "open_tab":
                    url = s["url"]
                    label = s.get("label", url)
                    print(f"  [{i}/{len(steps)}] Opening Chrome Tab ➔ {label}...")
                    ok = self.open_new_tab(url)
                    status = "SUCCESS" if ok else "FAILED"
                    detail = f"Opened: {url}"

                elif action_type == "navigate":
                    url = s["url"]
                    print(f"  [{i}/{len(steps)}] Navigating Active Tab ➔ {url}...")
                    ok = self.navigate_active_tab(url)
                    status = "SUCCESS" if ok else "FAILED"
                    detail = f"Navigated to: {url}"

                elif action_type == "wait_for_load":
                    timeout = s.get("timeout", 8.0)
                    print(f"  [{i}/{len(steps)}] Waiting for DOM render complete...")
                    ok = self.wait_for_load(timeout=timeout)
                    status = "SUCCESS" if ok else "TIMEOUT"
                    detail = "DOM ready"

                elif action_type == "type_into":
                    target = s["target"]
                    text = s["text"]
                    press_enter = s.get("press_enter", True)
                    print(f"  [{i}/{len(steps)}] Locating '{target}', gliding cursor, typing \"{text}\"...")
                    res = self.type_into(target, text, press_enter=press_enter)
                    status = res.get("status", "FAILED")
                    detail = f"Typed '{text}' at Screen {res.get('screen_coords', '')}"

                elif action_type == "click":
                    target = s["target"]
                    print(f"  [{i}/{len(steps)}] Locating target '{target}', gliding cursor & clicking...")
                    b_res = self.click(target)
                    status = b_res.status
                    detail = f"Clicked '{b_res.target_matched}' at Screen {b_res.screen_coordinates}"

                elif action_type == "extract_insights":
                    target_name = s.get("target", "active_tab")
                    print(f"  [{i}/{len(steps)}] Extracting key headlines and mission info from {target_name.upper()}...")
                    insights = self.extract_page_insights()
                    self.extracted_findings[target_name] = insights
                    status = "SUCCESS"
                    detail = f"Extracted {len(insights.get('headlines', []))} headlines: {insights.get('title', '')}"

            except Exception as e:
                status = "EXCEPTION"
                detail = str(e)

            step_latency = (time.perf_counter() - t_step_start) * 1000.0
            record = ActionStepRecord(
                step_index=i,
                action_type=action_type,
                target=s.get("target") or s.get("url") or "",
                parameter=s.get("text"),
                status=status,
                latency_ms=step_latency,
                detail=detail
            )
            results.append(record)
            self.history.append(record)

            icon = "✓" if status == "SUCCESS" else "✗"
            print(f"     {icon} {status:<8} | {step_latency:6.1f} ms | {detail}")

        print("-" * 76)
        total_time = sum(r.latency_ms for r in results)
        print(f"🏁 Mission Completed in {total_time:6.1f} ms! All {len(results)} steps executed.")

        # Print extracted findings if any exist
        if self.extracted_findings:
            print("\n" + "=" * 76)
            print("  🛰️ EXTRACTED INTELLIGENCE & MISSION FINDINGS")
            print("=" * 76)
            for src, data in self.extracted_findings.items():
                print(f"\n📡 Source: {src.upper()} — \"{data.get('title', '')}\"")
                print("   Headlines & Active Updates:")
                for h in data.get("headlines", []):
                    print(f"    • {h}")
                if data.get("summary_snippets"):
                    print("   Snippets:")
                    for snip in data.get("summary_snippets", []):
                        print(f"    > {snip[:120]}...")
            print("=" * 76)

        print("\n")
        return results
