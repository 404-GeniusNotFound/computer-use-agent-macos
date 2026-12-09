const { execSync } = require('child_process');

/**
 * ⌨️ Antigravity-OS Native Keyboard Actuator
 * 
 * Supports text typing, keycodes, and complex hotkeys (e.g. Cmd+Shift+P, Return, Tab, Escape).
 */

class KeyboardActuator {
  /**
   * Type a string cleanly using pbcopy / Cmd+V for fast, accurate entry,
   * or keystroke for interactive input.
   */
  typeText(text, useClipboard = true) {
    if (useClipboard) {
      execSync('pbcopy', { input: text });
      const script = `
        tell application "System Events"
          keystroke "v" using command down
        end tell
      `;
      execSync(`osascript -e '${script}'`);
    } else {
      const escaped = text.replace(/\\/g, '\\\\').replace(/"/g, '\\"');
      execSync(`osascript -e 'tell application "System Events" to keystroke "${escaped}"'`);
    }
  }

  /**
   * Send a specific keycode (e.g., Return = 36, Escape = 53, Space = 49, Tab = 48)
   */
  sendKeyCode(code, modifiers = []) {
    let modStr = '';
    if (modifiers.length > 0) {
      modStr = ' using {' + modifiers.map(m => `${m} down`).join(', ') + '}';
    }
    const script = `
      tell application "System Events"
        key code ${code}${modStr}
      end tell
    `;
    execSync(`osascript -e '${script}'`);
  }

  /**
   * Press a shortcut (e.g., 'Return', 'Escape', 'Tab')
   */
  pressKey(key) {
    const keyMap = {
      'return': 36,
      'enter': 36,
      'escape': 53,
      'tab': 48,
      'space': 49,
      'up': 126,
      'down': 125,
      'left': 123,
      'right': 124,
      'delete': 51,
      'backspace': 51
    };

    const code = keyMap[key.toLowerCase()];
    if (code !== undefined) {
      this.sendKeyCode(code);
    } else {
      // Default to keystroke
      this.typeText(key, false);
    }
  }
}

module.exports = { KeyboardActuator };
