const { execSync, execFileSync } = require('child_process');
const path = require('path');
const fs = require('fs');
const os = require('os');

/**
 * 🎮 UniversalEngine: Master Desktop Perception & Actuation Coordinator
 * Antigravity-OS Central Controller
 * 
 * Coordinates:
 *   - Engine A: Native macOS Accessibility (AXUIElement) for desktop applications.
 *   - Engine B: Chrome DevTools Protocol (CDP) DOM Inspector for Google Chrome & web apps.
 *   - Fallback: Set-of-Mark (SoM) visual tagger for Canvas/Electron fallback.
 *   - Multimodal Dual-Engine: inspectDual() providing viewport screenshots + structured metadata.
 *   - Actuation: Sub-millisecond batch macro execution via native CoreGraphics.
 */
class UniversalEngine {
  /**
   * @param {Object} options Configuration overrides
   * @param {string} [options.pythonBin='python3'] Path to Python executable
   * @param {string} [options.actuatorPath] Path to fast_actuator.py
   * @param {string} [options.accessibilityPath] Path to accessibility.py
   * @param {string} [options.chromeCdpPath] Path to chrome_cdp.py
   * @param {string} [options.somTaggerPath] Path to som_tagger.py
   * @param {string} [options.tmpDir] Directory for viewport captures
   * @param {number} [options.axMinElements=1] Minimum elements before SoM fallback
   */
  constructor(options = {}) {
    this.pythonBin = options.pythonBin || 'python3';
    this.actuatorPath = options.actuatorPath || path.resolve(__dirname, '../actuation/fast_actuator.py');
    this.accessibilityPath = options.accessibilityPath || path.resolve(__dirname, '../perception/accessibility.py');
    this.chromeCdpPath = options.chromeCdpPath || path.resolve(__dirname, '../perception/chrome_cdp.py');
    this.somTaggerPath = options.somTaggerPath || path.resolve(__dirname, '../perception/som_tagger.py');
    this.tmpDir = options.tmpDir || os.tmpdir();
    this.axMinElements = options.axMinElements !== undefined ? options.axMinElements : 1;
  }

  /**
   * Get name of currently active frontmost application.
   * @returns {string}
   */
  getFrontmostAppName() {
    try {
      const script = 'tell application "System Events" to get name of first process whose frontmost is true';
      return execSync(`osascript -e '${script}'`, { encoding: 'utf-8', stdio: ['pipe', 'pipe', 'ignore'] }).trim();
    } catch {
      return '';
    }
  }

  /**
   * Get window coordinates for an application via AppleScript or System Events.
   * @param {string} appName Application name
   * @returns {{ x: number, y: number, w: number, h: number } | null}
   */
  getWindowBounds(appName) {
    if (!appName) return null;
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
      const out = execSync(`osascript -e '${script}'`, { encoding: 'utf-8', stdio: ['pipe', 'pipe', 'ignore'] }).trim();
      const parts = out.split(',').map(Number);
      if (parts.length === 4 && parts.every(n => !isNaN(n))) {
        return { x: parts[0], y: parts[1], w: parts[2], h: parts[3] };
      }
      return null;
    } catch {
      return null;
    }
  }

  /**
   * Capture a screenshot of the target application or primary viewport.
   * @param {string} [appName] Target application name
   * @param {string} [outPath] Optional target file path
   * @returns {{ ok: boolean, path: string, bounds: { x: number, y: number, w: number, h: number } | null }}
   */
  captureViewport(appName = null, outPath = null) {
    const targetPath = outPath || path.join(this.tmpDir, `ag_viewport_${Date.now()}.png`);
    const bounds = appName ? this.getWindowBounds(appName) : null;

    try {
      if (bounds && bounds.w > 0 && bounds.h > 0 && bounds.x >= 0 && bounds.y >= 0) {
        const rect = `${bounds.x},${bounds.y},${bounds.w},${bounds.h}`;
        execSync(`screencapture -x -R ${rect} "${targetPath}"`);
      } else {
        execSync(`screencapture -x "${targetPath}"`);
      }
    } catch (err) {
      execSync(`screencapture -x "${targetPath}"`);
    }

    return {
      ok: true,
      path: targetPath,
      bounds
    };
  }

  /**
   * Multi-Engine Desktop Perception Inspection.
   * Routing logic:
   *   - If target is 'Google Chrome' (or frontmost is Chrome), routes to Engine B (chrome_cdp.py).
   *   - Otherwise, queries Engine A: Native Accessibility (accessibility.py).
   *   - If elements < axMinElements or query fails, falls back to Visual Set-of-Mark (SoM).
   * 
   * @param {string} [appName] Target application name
   * @returns {{ ok: boolean, source: 'chrome_cdp'|'accessibility'|'som', appName: string, elements: any, count: number, [key: string]: any }}
   */
  inspect(appName = null) {
    const targetApp = appName || this.getFrontmostAppName();
    const isChrome = targetApp && (
      targetApp.toLowerCase() === 'google chrome' ||
      targetApp.toLowerCase() === 'chrome' ||
      targetApp.toLowerCase().includes('chrome')
    );

    // 1. Engine B: Google Chrome CDP & DOM Perception
    if (isChrome) {
      try {
        const cdpOutput = execFileSync(this.pythonBin, [this.chromeCdpPath, '--json'], { encoding: 'utf-8' });
        const elements = JSON.parse(cdpOutput.trim() || '[]');

        if (Array.isArray(elements) && elements.length >= this.axMinElements) {
          return {
            ok: true,
            source: 'chrome_cdp',
            appName: targetApp || 'Google Chrome',
            elements,
            count: elements.length
          };
        }
      } catch (cdpErr) {
        // Fall back to Accessibility or SoM if Chrome CDP script encounters error
      }
    }

    // 2. Engine A: Native macOS Accessibility (AXUIElement)
    try {
      const args = [this.accessibilityPath];
      if (appName) {
        args.push('--app', appName);
      } else {
        args.push('--frontmost');
      }

      const axOutput = execFileSync(this.pythonBin, args, { encoding: 'utf-8' });
      const elements = JSON.parse(axOutput.trim() || '[]');

      if (Array.isArray(elements) && elements.length >= this.axMinElements) {
        return {
          ok: true,
          source: 'accessibility',
          appName: appName || 'frontmost',
          elements,
          count: elements.length
        };
      }
    } catch (axErr) {
      // Accessibility query failed or denied permission; proceed to SoM fallback
    }

    // 3. Fallback: Visual Set-of-Mark (SoM) Perception
    const capture = this.captureViewport(appName);
    const taggedPath = capture.path.replace(/\.png$/, '_som.png');

    try {
      const somOutput = execFileSync(this.pythonBin, [
        this.somTaggerPath,
        '--input', capture.path,
        '--output', taggedPath,
        '--json'
      ], { encoding: 'utf-8' });

      const tagMap = JSON.parse(somOutput.trim() || '{}');
      return {
        ok: true,
        source: 'som',
        appName: appName || 'viewport',
        screenshotPath: capture.path,
        taggedScreenshotPath: taggedPath,
        elements: tagMap,
        count: Object.keys(tagMap).length,
        bounds: capture.bounds
      };
    } catch (somErr) {
      return {
        ok: false,
        error: `All perception engines (CDP, Accessibility, SoM) failed: ${somErr.message}`,
        screenshotPath: capture.path
      };
    }
  }

  /**
   * Dual-engine multimodal perception inspection for Gemini 3.8 Flash.
   * Captures the viewport screenshot and pairs it with structured element metadata
   * (from Chrome CDP, Accessibility, or SoM).
   * 
   * @param {string} [appName] Target application name
   * @param {string} [outPath] Optional custom output path for screenshot
   * @returns {{
   *   ok: boolean,
   *   source: 'chrome_cdp'|'accessibility'|'som',
   *   appName: string,
   *   screenshotPath: string,
   *   taggedScreenshotPath: string|null,
   *   elements: Array<Object>|Object,
   *   count: number,
   *   bounds: { x: number, y: number, w: number, h: number } | null,
   *   timestamp: string
   * }}
   */
  inspectDual(appName = null, outPath = null) {
    const capture = this.captureViewport(appName, outPath);
    const inspection = this.inspect(appName);

    return {
      ok: inspection.ok,
      source: inspection.source || 'unknown',
      appName: inspection.appName || appName || 'viewport',
      screenshotPath: capture.path,
      taggedScreenshotPath: inspection.taggedScreenshotPath || null,
      elements: inspection.elements || [],
      count: inspection.count || 0,
      bounds: capture.bounds || inspection.bounds || null,
      timestamp: new Date().toISOString()
    };
  }

  /**
   * Execute an in-memory batch of actions via native CoreGraphics fast_actuator.
   * @param {Array<Object>} actions Array of action descriptors
   * @returns {{ ok: boolean, count: number, elapsed_ms: number }}
   */
  executeBatch(actions) {
    if (!Array.isArray(actions)) {
      throw new TypeError('executeBatch requires an array of action objects');
    }

    const output = execFileSync(this.pythonBin, [this.actuatorPath, '--batch', '-'], {
      input: JSON.stringify(actions),
      encoding: 'utf-8'
    });

    return JSON.parse(output.trim());
  }

  /**
   * Convenience coordinator method to run an execution chunk and produce execution metadata.
   * @param {Array<Object>} actions Sequence of actions
   * @returns {{ ok: boolean, actionsCount: number, result: Object, timestamp: string }}
   */
  runTaskChunk(actions) {
    const result = this.executeBatch(actions);
    return {
      ok: result.ok,
      actionsCount: actions.length,
      result,
      timestamp: new Date().toISOString()
    };
  }
}

module.exports = { UniversalEngine };
