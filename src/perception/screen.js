const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');

/**
 * 👁️ Antigravity-OS Screen Perception Engine
 * 
 * Captures display frames or application windows via macOS screencapture / CoreGraphics,
 * extracts window geometries, and converts between normalized coordinates (0-1000)
 * and physical display pixels.
 */

class ScreenPerception {
  /**
   * Get application window bounds (x, y, w, h)
   * @param {string} appName Application name (e.g., 'Antigravity', 'Zen', 'Blender')
   */
  getWindowBounds(appName) {
    try {
      const script = `
        tell application "System Events"
          tell process "${appName}"
            set win to front window
            set {x, y} to position of win
            set {w, h} to size of win
            return (x as text) & "," & (y as text) & "," & (w as text) & "," & (h as text)
          end tell
        end tell
      `;
      const out = execSync(`osascript -e '${script}'`).toString().trim();
      const [x, y, w, h] = out.split(',').map(Number);
      return { x, y, w, h };
    } catch (e) {
      return null;
    }
  }

  /**
   * Capture a cropped screenshot of an application window
   * @param {string} appName Target application name
   * @param {string} outPath Output file path
   */
  captureWindow(appName, outPath = '/tmp/ag_window.png') {
    const bounds = this.getWindowBounds(appName);
    if (bounds) {
      const rect = `${bounds.x},${bounds.y},${bounds.w},${bounds.h}`;
      execSync(`screencapture -R ${rect} ${outPath}`);
      return { ok: true, path: outPath, bounds };
    } else {
      execSync(`screencapture -x ${outPath}`);
      return { ok: true, path: outPath, bounds: null };
    }
  }

  /**
   * Convert normalized coordinate (0-1000 scale) to physical window pixel
   */
  normalizedToPixel(normX, normY, bounds) {
    const px = bounds.x + Math.round((normX / 1000) * bounds.w);
    const py = bounds.y + Math.round((normY / 1000) * bounds.h);
    return { x: px, y: py };
  }

  /**
   * Convert physical pixel to normalized (0-1000 scale)
   */
  pixelToNormalized(px, py, bounds) {
    const normX = Math.round(((px - bounds.x) / bounds.w) * 1000);
    const normY = Math.round(((py - bounds.y) / bounds.h) * 1000);
    return { normX, normY };
  }
}

module.exports = { ScreenPerception };
