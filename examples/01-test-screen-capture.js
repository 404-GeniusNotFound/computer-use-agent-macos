const { ScreenPerception } = require('../src/perception/screen');
const { MouseActuator } = require('../src/actuation/mouse');

const screen = new ScreenPerception();
const mouse = new MouseActuator();

console.log('🔍 Testing Antigravity-OS Screen Perception...');

const bounds = screen.getWindowBounds('Antigravity');
if (bounds) {
  console.log(`✅ Located Antigravity Window:`, bounds);
  const capture = screen.captureWindow('Antigravity', '/tmp/ag_test_perception.png');
  console.log(`📸 Cropped window screenshot captured to: ${capture.path}`);
  
  // Test coordinate normalization
  const centerNorm = { normX: 500, normY: 500 };
  const centerPx = screen.normalizedToPixel(centerNorm.normX, centerNorm.normY, bounds);
  console.log(`🎯 Normalized Center (500, 500) maps to physical pixel: (${centerPx.x}, ${centerPx.y})`);
} else {
  console.warn('⚠️ Antigravity window not currently detected.');
}
