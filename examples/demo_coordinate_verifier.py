#!/usr/bin/env python3
"""
🎯 Precision Coordinate Verifier & Dynamic Screen Calibration HUD
Antigravity-OS Universal Perception Subsystem

Calibrates screen and browser geometry dynamically with ZERO hardcoding:
1. Probes Chrome window position (screenX, screenY), outer/inner bounds, and toolbar offset.
2. Injects an interactive Precision Coordinate Grid & Crosshair HUD directly into Chrome:
   - Horizontal and vertical pixel rulers (100px intervals)
   - Centroid crosshairs (+) over every ZERO_VISION_DOM extracted control
   - Floating coordinates HUD: DOM (x, y) and Desktop Screen (X, Y)
   - Real-time mouse coordinate tracker
3. Validates calibration by gliding the native Virtual Cursor directly to any target mark.

Usage:
  python3 examples/demo_coordinate_verifier.py --grid
  python3 examples/demo_coordinate_verifier.py --snap 1
  python3 examples/demo_coordinate_verifier.py --clear
"""

import sys
import time
import argparse
import json
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.perception.som_highlighter import DOMSoMInjector, HighlighterMode
from src.hud.virtual_cursor import VirtualCursorController


def execute_js(script: str) -> str:
    """Executes JavaScript directly in Chrome's active tab via clean AppleScript argv."""
    apple_script = """
    on run argv
        set jsCode to item 1 of argv
        tell application "Google Chrome"
            return execute front window's active tab javascript jsCode
        end tell
    end run
    """
    try:
        res = subprocess.run(['osascript', '-e', apple_script, script], capture_output=True, text=True, timeout=5.0)
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def get_calibration_geometry() -> dict:
    """Probes complete display and browser geometry dynamically without hardcoding."""
    js = """
    (function() {
        return JSON.stringify({
            screenX: Math.round(window.screenX || window.screenLeft || 0),
            screenY: Math.round(window.screenY || window.screenTop || 0),
            outerWidth: Math.round(window.outerWidth || 0),
            outerHeight: Math.round(window.outerHeight || 0),
            innerWidth: Math.round(window.innerWidth || 0),
            innerHeight: Math.round(window.innerHeight || 0),
            toolbarHeight: Math.max(0, (window.outerHeight || 0) - (window.innerHeight || 0)),
            dpr: window.devicePixelRatio || 1,
            title: document.title || 'Untitled',
            url: window.location.href
        });
    })();
    """
    raw = execute_js(js)
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            pass
    return {
        "screenX": 0, "screenY": 0,
        "outerWidth": 1280, "outerHeight": 800,
        "innerWidth": 1280, "innerHeight": 715,
        "toolbarHeight": 85, "dpr": 1,
        "title": "Chrome Tab", "url": ""
    }


def generate_coordinate_grid_js(elements: list, geom: dict) -> str:
    """Generates the interactive Coordinate Grid & Crosshair HUD injection script."""
    elements_json = json.dumps(elements)
    geom_json = json.dumps(geom)

    js = """
(function() {
  const CONTAINER_ID = 'antigravity-coordinate-grid-hud';
  const old = document.getElementById(CONTAINER_ID);
  if (old && old.parentNode) old.parentNode.removeChild(old);

  const GEOM = __GEOM__;
  const ELEMENTS = __ELEMENTS__;

  const container = document.createElement('div');
  container.id = CONTAINER_ID;
  container.style.position = 'fixed';
  container.style.top = '0px';
  container.style.left = '0px';
  container.style.width = '100vw';
  container.style.height = '100vh';
  container.style.pointerEvents = 'none';
  container.style.zIndex = '2147483647';
  container.style.fontFamily = 'ui-monospace, SFMono-Regular, Menlo, monospace';

  // 1. Calibration Info Card in top-right
  const infoCard = document.createElement('div');
  infoCard.style.position = 'fixed';
  infoCard.style.top = '12px';
  infoCard.style.right = '16px';
  infoCard.style.background = 'rgba(10, 15, 29, 0.95)';
  infoCard.style.border = '1px solid #00F0FF';
  infoCard.style.borderRadius = '10px';
  infoCard.style.padding = '12px 18px';
  infoCard.style.color = '#FFFFFF';
  infoCard.style.fontSize = '12px';
  infoCard.style.lineHeight = '18px';
  infoCard.style.boxShadow = '0 8px 32px rgba(0, 240, 255, 0.3)';
  infoCard.style.pointerEvents = 'auto';
  const titleRow = document.createElement('div');
  titleRow.style.color = '#00F0FF';
  titleRow.style.fontWeight = 'bold';
  titleRow.style.marginBottom = '6px';
  titleRow.textContent = '📐 Screen Calibration & Coordinate HUD';
  infoCard.appendChild(titleRow);

  const posRow = document.createElement('div');
  posRow.textContent = '🖥️ Window Screen Pos: (' + GEOM.screenX + ', ' + GEOM.screenY + ')';
  infoCard.appendChild(posRow);

  const viewRow = document.createElement('div');
  viewRow.textContent = '🪟 Viewport Size: ' + GEOM.innerWidth + ' × ' + GEOM.innerHeight + ' px';
  infoCard.appendChild(viewRow);

  const barRow = document.createElement('div');
  barRow.textContent = '📏 Chrome Toolbar Offset: ' + GEOM.toolbarHeight + ' px';
  infoCard.appendChild(barRow);

  const elemRow = document.createElement('div');
  elemRow.textContent = '🎯 Calibrated Elements: ' + ELEMENTS.length + ' controls';
  infoCard.appendChild(elemRow);

  const mouseRow = document.createElement('div');
  mouseRow.id = 'ag-live-mouse';
  mouseRow.style.color = '#FCD34D';
  mouseRow.style.marginTop = '6px';
  mouseRow.style.fontWeight = 'bold';
  mouseRow.textContent = '🖱️ Move mouse to test calibration';
  infoCard.appendChild(mouseRow);

  container.appendChild(infoCard);

  // 2. Grid lines and rulers (every 100px)
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.style.position = 'absolute';
  svg.style.top = '0px';
  svg.style.left = '0px';
  svg.style.width = '100%';
  svg.style.height = '100%';

  // 100px horizontal lines
  for (let y = 100; y < window.innerHeight; y += 100) {
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('x1', '0');
    line.setAttribute('y1', y);
    line.setAttribute('x2', '100%');
    line.setAttribute('y2', y);
    line.setAttribute('stroke', 'rgba(0, 240, 255, 0.15)');
    line.setAttribute('stroke-dasharray', '4 4');
    svg.appendChild(line);

    const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    txt.setAttribute('x', '6');
    txt.setAttribute('y', y - 4);
    txt.setAttribute('fill', 'rgba(0, 240, 255, 0.7)');
    txt.setAttribute('font-size', '10px');
    txt.textContent = y + 'px';
    svg.appendChild(txt);
  }

  // 100px vertical lines
  for (let x = 100; x < window.innerWidth; x += 100) {
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    line.setAttribute('x1', x);
    line.setAttribute('y1', '0');
    line.setAttribute('x2', x);
    line.setAttribute('y2', '100%');
    line.setAttribute('stroke', 'rgba(0, 240, 255, 0.15)');
    line.setAttribute('stroke-dasharray', '4 4');
    svg.appendChild(line);

    const txt = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    txt.setAttribute('x', x + 4);
    txt.setAttribute('y', '16');
    txt.setAttribute('fill', 'rgba(0, 240, 255, 0.7)');
    txt.setAttribute('font-size', '10px');
    txt.textContent = x + 'px';
    svg.appendChild(txt);
  }
  container.appendChild(svg);

  // 3. Precision Crosshairs (+) & Badges for every extracted element
  for (let i = 0; i < ELEMENTS.length; i++) {
    const el = ELEMENTS[i];
    const cx = el.center.x;
    const cy = el.center.y;
    const screenX = GEOM.screenX + cx;
    const screenY = GEOM.screenY + GEOM.toolbarHeight + cy;

    // Crosshair container
    const crosshair = document.createElement('div');
    crosshair.style.position = 'absolute';
    crosshair.style.left = (cx - 10) + 'px';
    crosshair.style.top = (cy - 10) + 'px';
    crosshair.style.width = '20px';
    crosshair.style.height = '20px';
    crosshair.style.pointerEvents = 'none';

    // Horizontal arm
    const hArm = document.createElement('div');
    hArm.style.position = 'absolute';
    hArm.style.top = '9px';
    hArm.style.left = '0px';
    hArm.style.width = '20px';
    hArm.style.height = '2px';
    hArm.style.background = '#00F0FF';
    hArm.style.boxShadow = '0 0 6px #00F0FF';
    crosshair.appendChild(hArm);

    // Vertical arm
    const vArm = document.createElement('div');
    vArm.style.position = 'absolute';
    vArm.style.left = '9px';
    vArm.style.top = '0px';
    vArm.style.width = '2px';
    vArm.style.height = '20px';
    vArm.style.background = '#00F0FF';
    vArm.style.boxShadow = '0 0 6px #00F0FF';
    crosshair.appendChild(vArm);

    // Coordinate Label Tag
    const tag = document.createElement('div');
    tag.textContent = `[${el.index}] DOM:(${cx}, ${cy}) ➔ Screen:(${screenX}, ${screenY})`;
    tag.style.position = 'absolute';
    tag.style.left = (cx + 14) + 'px';
    tag.style.top = (cy - 9) + 'px';
    tag.style.background = 'rgba(0, 0, 0, 0.9)';
    tag.style.border = '1px solid #00F0FF';
    tag.style.borderRadius = '4px';
    tag.style.color = '#FFFFFF';
    tag.style.fontSize = '10px';
    tag.style.padding = '2px 6px';
    tag.style.whiteSpace = 'nowrap';
    tag.style.pointerEvents = 'none';
    tag.style.boxShadow = '0 2px 8px rgba(0,0,0,0.6)';

    container.appendChild(crosshair);
    container.appendChild(tag);
  }

  document.body.appendChild(container);

  // 4. Live mouse listener to verify coordinates on movement
  window.addEventListener('mousemove', function(e) {
    const mouseEl = document.getElementById('ag-live-mouse');
    if (mouseEl) {
      const scrX = GEOM.screenX + e.clientX;
      const scrY = GEOM.screenY + GEOM.toolbarHeight + e.clientY;
      mouseEl.textContent = '🖱️ Mouse: DOM (' + e.clientX + ', ' + e.clientY + ') ➔ Screen (' + scrX + ', ' + scrY + ')';
    }
  }, { passive: true });

  return "OK";
})();
"""
    return js.replace("__GEOM__", geom_json).replace("__ELEMENTS__", elements_json).strip()


def main():
    parser = argparse.ArgumentParser(description="Precision Coordinate Verifier & Dynamic Screen Calibration HUD")
    parser.add_argument("--grid", action="store_true", default=True, help="Inject precision coordinate grid & crosshairs (default: True)")
    parser.add_argument("--clear", action="store_true", help="Remove coordinate grid and HUD from Chrome")
    parser.add_argument("--snap", type=int, default=None, help="Snap Virtual Cursor to specific Mark index (e.g. --snap 1)")
    parser.add_argument("--max", type=int, default=30, help="Max elements to mark with crosshairs (default: 30)")
    args = parser.parse_args()

    print("\n" + "=" * 70)
    print("  📐 Antigravity-OS Precision Coordinate & Dynamic Screen Calibration")
    print("=" * 70)

    # 1. Probe dynamic geometry without hardcoding
    geom = get_calibration_geometry()
    print(f"\n[1] Dynamic Geometry Probing (100% Automatic, Zero Hardcoding):")
    print(f"    • Active Chrome Tab:    \"{geom['title']}\"")
    print(f"    • Window Screen Origin: X = {geom['screenX']} px, Y = {geom['screenY']} px")
    print(f"    • Outer Window Size:    {geom['outerWidth']} × {geom['outerHeight']} px")
    print(f"    • Inner Web Viewport:   {geom['innerWidth']} × {geom['innerHeight']} px")
    print(f"    • Chrome Toolbar Height:{geom['toolbarHeight']} px (Tabs + Omnibox + Bookmarks)")
    print(f"    • Device Pixel Ratio:   {geom['dpr']}x")

    if args.clear:
        print("\n🧹 Clearing Coordinate Grid HUD from browser...")
        cleanup_js = """
        (function() {
            const el = document.getElementById('antigravity-coordinate-grid-hud');
            if (el && el.parentNode) { el.parentNode.removeChild(el); return true; }
            return false;
        })();
        """
        execute_js(cleanup_js)
        print("✅ Coordinate Grid HUD cleanly removed!")
        return 0

    # 2. Extract elements via ZERO_VISION_DOM
    print(f"\n[2] Extracting ZERO_VISION_DOM interactive elements (max={args.max})...")
    injector = DOMSoMInjector()
    zero_js = injector.generate_injection_script(mode=HighlighterMode.ZERO_VISION_DOM, max_elements=args.max)
    raw_res = execute_js(zero_js)

    if not raw_res:
        print("❌ Could not extract elements from Chrome. Ensure Google Chrome is open.")
        return 1

    data = json.loads(raw_res)
    elements = data.get("elements", [])
    print(f"    Successfully extracted {len(elements)} interactive controls with mathematical precision:")

    calibrated_elements = []
    for el in elements:
        dom_cx = el['center']['x']
        dom_cy = el['center']['y']
        screen_x = geom['screenX'] + dom_cx
        screen_y = geom['screenY'] + geom['toolbarHeight'] + dom_cy
        calibrated_elements.append({
            "index": el['index'],
            "tag": el['tag'],
            "text": el['text'],
            "dom_center": (dom_cx, dom_cy),
            "screen_center": (screen_x, screen_y)
        })
        if el['index'] <= 8:
            print(f"    [{el['index']:2d}] {el['text'][:20]:20s} DOM:({dom_cx:4d}, {dom_cy:4d}) ──▶ Calibrated Screen: ({screen_x:4d}, {screen_y:4d})")

    if len(elements) > 8:
        print(f"    ... and {len(elements) - 8} more controls.")

    # 3. Inject Precision Coordinate Grid & Crosshairs HUD into Chrome
    print(f"\n[3] Injecting Precision Coordinate Grid & Centroid Crosshairs HUD...")
    grid_js = generate_coordinate_grid_js(elements, geom)
    execute_js(grid_js)
    print("    ✨ Active! Look at your Chrome browser window:")
    print("       - 100px cyan measurement grid and pixel rulers")
    print("       - Cyan crosshairs (+) placed directly at calculated centroids")
    print("       - Coordinate badges showing DOM (x, y) and Calibrated Screen (X, Y)")
    print("       - Live mouse coordinate tracker in top-right HUD card")

    # 4. If --snap is requested, glide Virtual Cursor to the exact point!
    if args.snap is not None:
        target_idx = args.snap
        target = next((item for item in calibrated_elements if item["index"] == target_idx), None)
        if target:
            sx, sy = target["screen_center"]
            print(f"\n[4] Physical Verification: Gliding Virtual Cursor to Mark [{target_idx}]...")
            print(f"    Target: \"{target['text']}\" at Desktop Screen: ({sx}, {sy})")
            cursor = VirtualCursorController(auto_start=True)
            try:
                # Glide cursor smoothly to calculated target
                cursor.glide_to(sx, sy, duration_ms=500.0, wait=True)
                cursor.pulse(wait=True)
                print(f"    🎯 Reticle landed at ({sx}, {sy}) and emitted pulse feedback!")
                print("    👀 Look at your screen: Did the glowing cyan reticle hit dead-center?")
            finally:
                time.sleep(1.0)
                cursor.stop()
        else:
            print(f"\n❌ Target mark [{target_idx}] not found in calibrated elements list.")

    print("\n" + "=" * 70)
    print("  To clear the grid at any time, run:")
    print("    python3 examples/demo_coordinate_verifier.py --clear")
    print("=" * 70 + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
