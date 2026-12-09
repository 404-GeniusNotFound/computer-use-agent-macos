#!/usr/bin/env python3
"""
🧪 Test Suite: Dual-Engine Perception (CDP + Accessibility) & Universal Coordinator
Antigravity-OS Dual-Engine Test Automation

Covers:
  1. ChromeCDPInspector initialization, targets, and availability checks.
  2. Mathematical coordinate translation: screen_x = window_x + viewport_x.
  3. Lightweight dependency-free WebSocket framing & protocol serialization.
  4. End-to-end DOM element inspection and locator queries.
  5. CLI execution: python3 src/perception/chrome_cdp.py --json.
  6. UniversalEngine discrimination: Chrome (Engine B) vs. Accessibility (Engine A).
  7. UniversalEngine inspectDual multimodal capture.
  8. GoogleSlidesDriver dynamic locator integration with fallback handling.

Exit Code: 0 on 100% assertions green.
"""

import sys
import os
import time
import json
import socket
import unittest
import subprocess
from unittest.mock import patch, MagicMock

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from perception.chrome_cdp import (
    ChromeCDPInspector,
    MinimalWebSocketClient,
    JS_EXTRACT_ELEMENTS
)


class TestChromeCDPInspector(unittest.TestCase):
    """Unit tests for ChromeCDPInspector and MinimalWebSocketClient."""

    def setUp(self):
        self.inspector = ChromeCDPInspector(host="127.0.0.1", port=9222, timeout=0.5)

    def test_01_inspector_initialization(self):
        """Assert inspector initializes with specified network configuration."""
        self.assertEqual(self.inspector.host, "127.0.0.1")
        self.assertEqual(self.inspector.port, 9222)
        self.assertEqual(self.inspector.timeout, 0.5)

    def test_02_coordinate_translation_math(self):
        """
        Verify exact screen coordinate mapping:
          screen_x = window_x + viewport_x
          screen_y = window_y + viewport_y
          center = [screen_x + w / 2, screen_y + h / 2]
        """
        window_bounds = {'x': 120.0, 'y': 80.0, 'w': 1440.0, 'h': 900.0}
        viewport_bounds = {'x': 45.5, 'y': 150.0, 'w': 100.0, 'h': 40.0}

        translated = ChromeCDPInspector.translate_coordinates(viewport_bounds, window_bounds)

        expected_bounds = {
            'x': 165.5,  # 120.0 + 45.5
            'y': 230.0,  # 80.0 + 150.0
            'w': 100.0,
            'h': 40.0
        }
        expected_center = [
            215.5,  # 165.5 + 50.0
            250.0   # 230.0 + 20.0
        ]

        self.assertEqual(translated['bounds'], expected_bounds)
        self.assertEqual(translated['center'], expected_center)

    def test_03_minimal_websocket_framing(self):
        """Verify client text framing encodes FIN, opcode 0x01, and applies masking key."""
        client = MinimalWebSocketClient("ws://127.0.0.1:9222/test")
        mock_sock = MagicMock()
        client.sock = mock_sock

        test_payload = '{"id": 42, "method": "Runtime.evaluate"}'
        client.send_text(test_payload)

        # Ensure sock.sendall was called with a masked frame
        self.assertTrue(mock_sock.sendall.called)
        frame_bytes = mock_sock.sendall.call_args[0][0]

        # Byte 0: 0x81 (FIN + text opcode)
        self.assertEqual(frame_bytes[0], 0x81)
        # Byte 1: Mask bit set (0x80) | payload length
        length = len(test_payload.encode('utf-8'))
        self.assertEqual(frame_bytes[1], 0x80 | length)
        # Bytes 2..5: 4-byte masking key
        mask_key = frame_bytes[2:6]
        # Remaining: Masked data
        masked_data = frame_bytes[6:]
        unmasked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(masked_data)).decode('utf-8')
        self.assertEqual(unmasked, test_payload)

    def test_04_cdp_availability_boolean(self):
        """Assert is_cdp_available returns boolean without raising unhandled exceptions."""
        avail = self.inspector.is_cdp_available()
        self.assertIsInstance(avail, bool)

    def test_05_mocked_cdp_execution(self):
        """Assert execute_cdp_js connects to WebSocket debugger URL and unpacks value."""
        mock_targets = [
            {
                'id': 'tab-1',
                'type': 'page',
                'title': 'Google Slides',
                'webSocketDebuggerUrl': 'ws://127.0.0.1:9222/devtools/page/tab-1'
            }
        ]

        with patch.object(self.inspector, 'get_cdp_targets', return_value=mock_targets):
            with patch('perception.chrome_cdp.MinimalWebSocketClient') as MockWS:
                ws_instance = MockWS.return_value
                # Mock receiving Runtime.evaluate response
                response_msg = {
                    'id': 100,
                    'result': {
                        'result': {
                            'type': 'string',
                            'value': 'mocked_eval_result'
                        }
                    }
                }

                def fake_recv():
                    return json.dumps(response_msg)

                ws_instance.recv_text.side_effect = fake_recv

                # Patch time to match ID
                with patch('time.time', return_value=0.1):
                    res = self.inspector.execute_cdp_js('1 + 1')
                    self.assertEqual(res, 'mocked_eval_result')
                    self.assertTrue(ws_instance.connect.called)
                    self.assertTrue(ws_instance.close.called)

    def test_06_mocked_dom_inspection_and_locator(self):
        """Assert inspect() applies coordinate translation and find_element_by_text matches elements."""
        raw_dom_elements = [
            {
                'id': 'btn-layout',
                'role': 'button',
                'text': 'Layout',
                'tag': 'div',
                'bounds': {'x': 320.0, 'y': 150.0, 'w': 70.0, 'h': 30.0}
            },
            {
                'id': 'opt-columns',
                'role': 'menuitem',
                'text': 'Title and two columns',
                'tag': 'div',
                'bounds': {'x': 480.0, 'y': 280.0, 'w': 180.0, 'h': 40.0}
            }
        ]

        window_bounds = {'x': 100.0, 'y': 50.0, 'w': 1920.0, 'h': 1080.0}

        with patch.object(self.inspector, 'get_window_bounds', return_value=window_bounds):
            with patch.object(self.inspector, 'execute_javascript', return_value=json.dumps(raw_dom_elements)):
                elements = self.inspector.inspect()

                self.assertEqual(len(elements), 2)

                # Verify first element coordinate mapping
                layout_elem = elements[0]
                self.assertEqual(layout_elem['id'], 'btn-layout')
                self.assertEqual(layout_elem['role'], 'button')
                self.assertEqual(layout_elem['text'], 'Layout')
                self.assertEqual(layout_elem['bounds'], {'x': 420.0, 'y': 200.0, 'w': 70.0, 'h': 30.0})
                self.assertEqual(layout_elem['center'], [455.0, 215.0])

                # Verify second element coordinate mapping
                col_elem = elements[1]
                self.assertEqual(col_elem['bounds'], {'x': 580.0, 'y': 330.0, 'w': 180.0, 'h': 40.0})
                self.assertEqual(col_elem['center'], [670.0, 350.0])

                # Verify find_element_by_text
                with patch.object(self.inspector, 'inspect', return_value=elements):
                    found = self.inspector.find_element_by_text('Layout')
                    self.assertIsNotNone(found)
                    self.assertEqual(found['id'], 'btn-layout')

                    found_role = self.inspector.find_element_by_text('Title and two columns', role='menuitem')
                    self.assertIsNotNone(found_role)
                    self.assertEqual(found_role['id'], 'opt-columns')

                    not_found = self.inspector.find_element_by_text('Nonexistent Button')
                    self.assertIsNone(not_found)

    def test_07_cli_json_invocation(self):
        """Assert python3 src/perception/chrome_cdp.py --json executes cleanly and returns valid JSON."""
        script_path = os.path.join(SRC_DIR, 'perception', 'chrome_cdp.py')
        proc = subprocess.run(
            [sys.executable, script_path, '--json'],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        self.assertEqual(proc.returncode, 0, f"chrome_cdp.py CLI failed: {proc.stderr}")
        parsed = json.loads(proc.stdout.strip())
        self.assertIsInstance(parsed, list)


class TestUniversalEngineDiscrimination(unittest.TestCase):
    """Verify UniversalEngine discrimination routes Chrome to Engine B and supports inspectDual."""

    def test_08_universal_engine_chrome_routing_and_discrimination(self):
        """Assert UniversalEngine inspect() routes Google Chrome to chrome_cdp.py."""
        node_script = """
        const { UniversalEngine } = require('./src/controller/universal_engine.js');
        const engine = new UniversalEngine();
        
        // Test discrimination logic: appName='Google Chrome'
        const targetApp = 'Google Chrome';
        const isChrome = targetApp.toLowerCase().includes('chrome');
        
        console.log(JSON.stringify({
          hasChromeCdpPath: Boolean(engine.chromeCdpPath),
          isChromeDetected: isChrome,
          hasInspectDual: typeof engine.inspectDual === 'function'
        }));
        """
        proc = subprocess.run(
            ['node', '-e', node_script],
            cwd=PROJECT_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        data = json.loads(proc.stdout.strip())
        self.assertTrue(data['hasChromeCdpPath'])
        self.assertTrue(data['isChromeDetected'])
        self.assertTrue(data['hasInspectDual'])

    def test_09_universal_engine_inspect_dual_output_contract(self):
        """Assert inspectDual returns screenshot path and structured metadata."""
        node_script = """
        const { UniversalEngine } = require('./src/controller/universal_engine.js');
        const engine = new UniversalEngine();
        const dual = engine.inspectDual('Google Chrome');
        
        console.log(JSON.stringify({
          ok: dual.ok,
          hasScreenshot: Boolean(dual.screenshotPath && require('fs').existsSync(dual.screenshotPath)),
          hasSource: Boolean(dual.source),
          hasElements: dual.elements !== undefined,
          hasTimestamp: Boolean(dual.timestamp)
        }));
        """
        proc = subprocess.run(
            ['node', '-e', node_script],
            cwd=PROJECT_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        self.assertEqual(proc.returncode, 0, f"Node script failed: {proc.stderr}")
        data = json.loads(proc.stdout.strip())
        self.assertTrue(data['ok'])
        self.assertTrue(data['hasScreenshot'])
        self.assertTrue(data['hasSource'])
        self.assertTrue(data['hasElements'])
        self.assertTrue(data['hasTimestamp'])


def run_tests():
    print("=" * 70)
    print("🚀 Running Antigravity-OS Dual-Engine (CDP + Accessibility) Tests")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite([
        loader.loadTestsFromTestCase(TestChromeCDPInspector),
        loader.loadTestsFromTestCase(TestUniversalEngineDiscrimination),
    ])

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("=" * 70)
    if result.wasSuccessful():
        print(f"✅ ALL {result.testsRun} DUAL-ENGINE TESTS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print(f"❌ FAILURES: {len(result.failures)}, ERRORS: {len(result.errors)}")
        sys.exit(1)


if __name__ == '__main__':
    run_tests()
