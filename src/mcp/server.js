const { MouseActuator } = require('../actuation/mouse');
const { KeyboardActuator } = require('../actuation/keyboard');
const { ScreenPerception } = require('../perception/screen');

/**
 * 🔌 Antigravity-OS Model Context Protocol (MCP) Server
 * 
 * Exposes macOS Computer-Use tools directly to Antigravity's internal agent:
 *   - screen_capture: Captures window or display
 *   - mouse_click: Clicks at physical or normalized coordinates
 *   - mouse_drag: Drags between coordinates
 *   - key_press: Presses keyboard shortcuts
 *   - type_text: Types text cleanly into active input
 */

const mouse = new MouseActuator();
const keyboard = new KeyboardActuator();
const screen = new ScreenPerception();

// Export MCP Tools Definition
const tools = [
  {
    name: "screen_capture",
    description: "Capture a screenshot of a target application or the entire screen.",
    inputSchema: {
      type: "object",
      properties: {
        appName: { type: "string", description: "Application name (e.g., 'Antigravity', 'Zen', 'Blender')" }
      }
    }
  },
  {
    name: "mouse_click",
    description: "Click at specified screen coordinates.",
    inputSchema: {
      type: "object",
      properties: {
        x: { type: "number", description: "X coordinate" },
        y: { type: "number", description: "Y coordinate" },
        type: { type: "string", enum: ["left", "right", "double"], default: "left" }
      },
      required: ["x", "y"]
    }
  },
  {
    name: "key_press",
    description: "Press a keyboard shortcut or navigation key (e.g., 'return', 'escape', 'tab', 'space').",
    inputSchema: {
      type: "object",
      properties: {
        key: { type: "string", description: "Key name" }
      },
      required: ["key"]
    }
  },
  {
    name: "type_text",
    description: "Type text into the currently active application field.",
    inputSchema: {
      type: "object",
      properties: {
        text: { type: "string", description: "Text string to type" }
      },
      required: ["text"]
    }
  }
];

// Tool Execution Dispatcher
async function handleToolCall(name, args) {
  switch (name) {
    case 'screen_capture': {
      const res = screen.captureWindow(args.appName || 'Antigravity');
      return { content: [{ type: "text", text: `Screenshot captured at ${res.path}` }] };
    }
    case 'mouse_click': {
      mouse.clickAt(args.x, args.y, args.type || 'left');
      return { content: [{ type: "text", text: `Clicked at (${args.x}, ${args.y})` }] };
    }
    case 'key_press': {
      keyboard.pressKey(args.key);
      return { content: [{ type: "text", text: `Pressed key: ${args.key}` }] };
    }
    case 'type_text': {
      keyboard.typeText(args.text);
      return { content: [{ type: "text", text: `Typed: "${args.text}"` }] };
    }
    default:
      throw new Error(`Unknown tool: ${name}`);
  }
}

module.exports = { tools, handleToolCall, mouse, keyboard, screen };

if (require.main === module) {
  console.log('🔌 Antigravity-OS Computer-Use MCP Server Ready');
  console.log(`Available tools: ${tools.map(t => t.name).join(', ')}`);
}
