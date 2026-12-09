const { execSync } = require('child_process');
const { ScreenPerception } = require('../src/perception/screen');
const { MouseActuator } = require('../src/actuation/mouse');

async function runAutonomousComputerUseDemo() {
  console.log('🚀 [Antigravity-OS] Starting Autonomous Computer-Use Demo...');
  console.log('⚡ Powered by Google AI Pro internal credits ($0 extra)');

  const screen = new ScreenPerception();
  const mouse = new MouseActuator();

  // 1. Launch Lightweight 3D Studio in Zen Browser
  const htmlPath = '/Users/USER/Projects/antigravity-os/examples/threejs-cyberpunk.html';
  console.log(`🌐 Opening 3D Studio in Zen Browser: ${htmlPath}`);
  execSync(`open -a "Zen" "${htmlPath}"`);

  // Wait 1.5s for Zen window to focus and WebGL to initialize
  await new Promise(r => setTimeout(r, 1500));

  // 2. Locate Zen Browser Window
  const win = screen.getWindowBounds('zen') || screen.getWindowBounds('Zen');
  if (!win) {
    console.error('❌ Could not locate Zen Browser window!');
    return;
  }
  console.log(`✅ Located Zen Browser at:`, win);

  // Set safety jail to Zen window
  mouse.setJail(win);

  // 3. Capture Initial "Before" State
  const beforeImg = '/tmp/3d_before_drag.png';
  screen.captureWindow('zen', beforeImg);
  console.log(`📸 Captured initial 3D viewport state: ${beforeImg}`);

  // 4. Autonomous Computer Action: Drag to Rotate 3D Core
  const centerX = win.x + Math.round(win.w * 0.5);
  const centerY = win.y + Math.round(win.h * 0.5);
  const targetX = win.x + Math.round(win.w * 0.75);
  const targetY = win.y + Math.round(win.h * 0.35);

  console.log(`🖱️ [Astra Action] Autonomous Mouse Drag: (${centerX}, ${centerY}) -> (${targetX}, ${targetY})`);
  mouse.drag(centerX, centerY, targetX, targetY, 20);

  await new Promise(r => setTimeout(r, 400));

  // 5. Capture "After" State
  const afterImg = '/tmp/3d_after_drag.png';
  screen.captureWindow('zen', afterImg);
  console.log(`📸 Captured rotated 3D viewport state: ${afterImg}`);

  console.log('🎉 [Success] Autonomous Computer-Use task completed successfully!');
}

runAutonomousComputerUseDemo().catch(console.error);
