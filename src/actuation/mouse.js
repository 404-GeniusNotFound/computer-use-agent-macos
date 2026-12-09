const { execSync } = require('child_process');

/**
 * 🖱️ Antigravity-OS Native CoreGraphics Mouse Actuator
 * 
 * Directly talks to macOS CoreGraphics framework (/System/Library/Frameworks/CoreGraphics.framework)
 * via Python ctypes for sub-millisecond, low-latency cursor movement, clicks, and drags.
 * 
 * Safety Invariant:
 *   - "Window Jail": Rejects any coordinates outside the allowed bounding box.
 */

class MouseActuator {
  constructor(windowJail = null) {
    this.windowJail = windowJail; // { x, y, w, h }
  }

  setJail(jail) {
    this.windowJail = jail;
  }

  isSafe(x, y) {
    if (!this.windowJail) return true;
    const { x: jx, y: jy, w: jw, h: jh } = this.windowJail;
    return x >= jx && x <= jx + jw && y >= jy && y <= jy + jh;
  }

  /**
   * Click at physical screen coordinates (x, y)
   * @param {number} x Screen X
   * @param {number} y Screen Y
   * @param {'left'|'right'|'double'} type Click type
   */
  clickAt(x, y, type = 'left') {
    if (!this.isSafe(x, y)) {
      throw new Error(`[WindowJail] Click at (${x}, ${y}) is outside the safety jail: ${JSON.stringify(this.windowJail)}`);
    }

    const pyScript = `
import ctypes, time
from ctypes import c_void_p, c_int, c_double, Structure, cdll
cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')

class CGPoint(Structure):
    _fields_ = [('x', c_double), ('y', c_double)]

cg.CGEventCreateMouseEvent.restype = c_void_p
cg.CGEventCreateMouseEvent.argtypes = [c_void_p, c_int, CGPoint, c_int]
cg.CGEventPost.argtypes = [c_int, c_void_p]

pt = CGPoint(${x}, ${y})

# 1. Move cursor
move = cg.CGEventCreateMouseEvent(None, 5, pt, 0)
cg.CGEventPost(0, move)
time.sleep(0.02)

click_type = "${type}"

if click_type == "right":
    down = cg.CGEventCreateMouseEvent(None, 3, pt, 0)
    cg.CGEventPost(0, down)
    time.sleep(0.04)
    up = cg.CGEventCreateMouseEvent(None, 4, pt, 0)
    cg.CGEventPost(0, up)
elif click_type == "double":
    for _ in range(2):
        down = cg.CGEventCreateMouseEvent(None, 1, pt, 0)
        cg.CGEventPost(0, down)
        time.sleep(0.03)
        up = cg.CGEventCreateMouseEvent(None, 2, pt, 0)
        cg.CGEventPost(0, up)
        time.sleep(0.05)
else: # left click
    down = cg.CGEventCreateMouseEvent(None, 1, pt, 0)
    cg.CGEventPost(0, down)
    time.sleep(0.04)
    up = cg.CGEventCreateMouseEvent(None, 2, pt, 0)
    cg.CGEventPost(0, up)
`;
    execSync(`python3 -c "${pyScript.replace(/"/g, '\\"')}"`);
  }

  /**
   * Drag from (x1, y1) to (x2, y2)
   */
  drag(x1, y1, x2, y2, steps = 15) {
    if (!this.isSafe(x1, y1) || !this.isSafe(x2, y2)) {
      throw new Error(`[WindowJail] Drag coordinates outside safety jail`);
    }

    const pyScript = `
import ctypes, time
from ctypes import c_void_p, c_int, c_double, Structure, cdll
cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')

class CGPoint(Structure):
    _fields_ = [('x', c_double), ('y', c_double)]

cg.CGEventCreateMouseEvent.restype = c_void_p
cg.CGEventCreateMouseEvent.argtypes = [c_void_p, c_int, CGPoint, c_int]
cg.CGEventPost.argtypes = [c_int, c_void_p]

# Start position
start_pt = CGPoint(${x1}, ${y1})
cg.CGEventPost(0, cg.CGEventCreateMouseEvent(None, 5, start_pt, 0))
time.sleep(0.05)

# Mouse down
cg.CGEventPost(0, cg.CGEventCreateMouseEvent(None, 1, start_pt, 0))
time.sleep(0.05)

# Interpolate movement
steps = ${steps}
for i in range(1, steps + 1):
    curr_x = ${x1} + (${x2} - ${x1}) * (i / steps)
    curr_y = ${y1} + (${y2} - ${y1}) * (i / steps)
    pt = CGPoint(curr_x, curr_y)
    cg.CGEventPost(0, cg.CGEventCreateMouseEvent(None, 6, pt, 0)) # 6 = LeftMouseDragged
    time.sleep(0.01)

# Mouse up at destination
end_pt = CGPoint(${x2}, ${y2})
cg.CGEventPost(0, cg.CGEventCreateMouseEvent(None, 2, end_pt, 0))
`;
    execSync(`python3 -c "${pyScript.replace(/"/g, '\\"')}"`);
  }
}

module.exports = { MouseActuator };
