#!/usr/bin/env python3
"""
🧪 Test Suite: Antigravity-OS Plugin Integrity & Standalone Packaging
Antigravity-OS Plugin Verification

Validates:
  1. plugin.json schema, version 1.2.0, server commands, and exposed tools/skills.
  2. mcp_config.json stdio server declaration.
  3. rules/AGENTS.md machine-wide invariants.
  4. All 3 skills (canvas-artist, computer-use, web-agent-bridge) YAML frontmatter & runbooks.
  5. extension/ Manifest V3 Chrome Extension integrity (manifest.json, background.js, content.js).
  6. Standalone importability of server/ modules (fast_actuator, screencap, bridge_daemon, mcp_server).
  7. mcp_server.py stdio JSON-RPC protocol compliance and tool execution.
  8. Parity between repository plugin/ directory and installed ~/.gemini/config/plugins/antigravity-os.

Exit Code: 0 on 100% assertions green.
"""

import sys
import os
import json
import time
import socket
import unittest
import subprocess
from typing import Dict, Any

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
REPO_PLUGIN_DIR = os.path.join(PROJECT_ROOT, 'plugin')
CONFIG_PLUGIN_DIR = os.path.expanduser('~/.gemini/config/plugins/antigravity-os')

# Required tool identifiers
EXPECTED_TOOLS = [
    "antigravity_draw_canvas",
    "antigravity_mouse_actuate",
    "antigravity_capture_screen",
    "antigravity_inspect_ui",
    "antigravity_web_bridge"
]

EXPECTED_SKILLS = [
    "canvas-artist",
    "computer-use",
    "web-agent-bridge"
]


class TestPluginPackagingAndManifests(unittest.TestCase):
    """Verifies plugin manifest, mcp configuration, rules, and skill definitions."""

    def test_01_plugin_json_schema(self):
        """Assert plugin.json contains valid Antigravity plugin manifest schema v1.2.0."""
        for target_dir in [REPO_PLUGIN_DIR, CONFIG_PLUGIN_DIR]:
            plugin_path = os.path.join(target_dir, 'plugin.json')
            self.assertTrue(os.path.exists(plugin_path), f"Missing plugin.json at {plugin_path}")

            with open(plugin_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self.assertEqual(data.get('name'), 'antigravity-os')
            self.assertEqual(data.get('version'), '1.2.0')
            self.assertIn('author', data)
            self.assertIn('description', data)
            self.assertEqual(data.get('server', {}).get('command'), 'python3')
            self.assertEqual(
                data.get('server', {}).get('args'),
                ['${pluginDir}/server/mcp_server.py']
            )

            # Assert all 5 tools are declared
            declared_tools = [t.get('name') for t in data.get('tools', [])]
            for tool in EXPECTED_TOOLS:
                self.assertIn(tool, declared_tools, f"Tool {tool} not declared in {plugin_path}")

            # Assert all 3 skills are declared
            declared_skills = data.get('skills', [])
            for skill in EXPECTED_SKILLS:
                self.assertIn(skill, declared_skills, f"Skill {skill} not declared in {plugin_path}")

    def test_02_mcp_config_json(self):
        """Assert mcp_config.json correctly declares stdio server for antigravity-os."""
        for target_dir in [REPO_PLUGIN_DIR, CONFIG_PLUGIN_DIR]:
            mcp_path = os.path.join(target_dir, 'mcp_config.json')
            self.assertTrue(os.path.exists(mcp_path), f"Missing mcp_config.json at {mcp_path}")

            with open(mcp_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self.assertIn('mcpServers', data)
            self.assertIn('antigravity-os', data['mcpServers'])
            server_entry = data['mcpServers']['antigravity-os']
            self.assertEqual(server_entry.get('command'), 'python3')
            self.assertEqual(server_entry.get('args'), ['${pluginDir}/server/mcp_server.py'])

    def test_03_rules_agents_md_invariants(self):
        """Assert rules/AGENTS.md exists and enforces all three machine-wide invariants."""
        for target_dir in [REPO_PLUGIN_DIR, CONFIG_PLUGIN_DIR]:
            agents_path = os.path.join(target_dir, 'rules', 'AGENTS.md')
            self.assertTrue(os.path.exists(agents_path), f"Missing rules/AGENTS.md at {agents_path}")

            with open(agents_path, 'r', encoding='utf-8') as f:
                content = f.read()

            self.assertIn("Zero Per-Task Script Generation", content)
            self.assertIn("Chrome Extension DOM Bridge Priority", content)
            self.assertTrue("CoreGraphics Trusted HID Invariant" in content or "Dual Actuation Pipeline" in content)

    def test_04_skills_frontmatter_and_runbooks(self):
        """Assert all 3 skills exist with valid YAML frontmatter and comprehensive runbooks."""
        for target_dir in [REPO_PLUGIN_DIR, CONFIG_PLUGIN_DIR]:
            skills_dir = os.path.join(target_dir, 'skills')
            self.assertTrue(os.path.exists(skills_dir), f"Missing skills dir at {skills_dir}")

            for skill_name in EXPECTED_SKILLS:
                skill_path = os.path.join(skills_dir, skill_name, 'SKILL.md')
                self.assertTrue(os.path.exists(skill_path), f"Missing SKILL.md for {skill_name} at {skill_path}")

                with open(skill_path, 'r', encoding='utf-8') as f:
                    text = f.read()

                # Verify YAML frontmatter presence
                self.assertTrue(text.startswith('---'), f"{skill_path} missing YAML frontmatter start")
                parts = text.split('---', 2)
                self.assertGreaterEqual(len(parts), 3, f"{skill_path} frontmatter closing delimiter missing")
                frontmatter_raw = parts[1]

                # Verify key frontmatter properties
                self.assertIn(f"name: {skill_name}", frontmatter_raw)
                self.assertIn("description:", frontmatter_raw)
                self.assertIn("tier:", frontmatter_raw)
                self.assertIn("role:", frontmatter_raw)
                self.assertIn("enable_write_tools:", frontmatter_raw)
                self.assertIn("workspace_mode:", frontmatter_raw)

    def test_05_chrome_extension_manifest_v3(self):
        """Assert unpacked Chrome Extension contains valid Manifest V3 and required assets."""
        for target_dir in [REPO_PLUGIN_DIR, CONFIG_PLUGIN_DIR]:
            ext_dir = os.path.join(target_dir, 'extension')
            self.assertTrue(os.path.exists(ext_dir), f"Missing extension dir at {ext_dir}")

            manifest_path = os.path.join(ext_dir, 'manifest.json')
            bg_path = os.path.join(ext_dir, 'background.js')
            content_path = os.path.join(ext_dir, 'content.js')

            self.assertTrue(os.path.exists(manifest_path), f"Missing extension manifest.json at {manifest_path}")
            self.assertTrue(os.path.exists(bg_path), f"Missing background.js at {bg_path}")
            self.assertTrue(os.path.exists(content_path), f"Missing content.js at {content_path}")

            with open(manifest_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self.assertEqual(data.get('manifest_version'), 3)
            self.assertEqual(data.get('name'), 'Antigravity-OS Web Companion')
            self.assertEqual(data.get('background', {}).get('service_worker'), 'background.js')

            # Verify content script registration
            scripts = data.get('content_scripts', [])
            self.assertTrue(len(scripts) > 0)
            self.assertIn('content.js', scripts[0].get('js', []))

            # Verify WebSocket endpoint in background.js
            with open(bg_path, 'r', encoding='utf-8') as f:
                bg_src = f.read()
            self.assertIn("8765", bg_src)

            # Verify getBoundingClientRect in content.js
            with open(content_path, 'r', encoding='utf-8') as f:
                content_src = f.read()
            self.assertIn("getBoundingClientRect", content_src)


class TestStandaloneServerModules(unittest.TestCase):
    """Verifies standalone execution, MCP tool listing, and JSON-RPC protocol compliance."""

    def setUp(self):
        self.server_dir = os.path.join(REPO_PLUGIN_DIR, 'server')
        if self.server_dir not in sys.path:
            sys.path.insert(0, self.server_dir)

    def test_06_server_module_importability(self):
        """Assert all 4 standalone server modules import cleanly."""
        import fast_actuator
        import screencap
        import bridge_daemon
        import mcp_server

        self.assertIsNotNone(fast_actuator.FastActuator)
        self.assertIsNotNone(screencap.capture_screen)
        self.assertIsNotNone(bridge_daemon.ChromeBridgeDaemon)
        self.assertIsNotNone(mcp_server.list_tools)
        self.assertIsNotNone(mcp_server.handle_tool_call)

    def test_07_mcp_server_cli_tool_listing(self):
        """Assert mcp_server.py --list-tools returns all 5 tools with exit code 0."""
        script_path = os.path.join(REPO_PLUGIN_DIR, 'server', 'mcp_server.py')
        proc = subprocess.run(
            [sys.executable, script_path, '--list-tools'],
            capture_output=True,
            text=True
        )

        self.assertEqual(proc.returncode, 0, f"mcp_server.py exited with {proc.returncode}: {proc.stderr}")
        out = json.loads(proc.stdout.strip())
        self.assertTrue(out.get('ok'))
        tools = out.get('tools', [])
        self.assertGreaterEqual(len(tools), 5)
        for expected in EXPECTED_TOOLS:
            self.assertIn(expected, tools)

    def test_08_mcp_server_json_rpc_handshake_and_tools_list(self):
        """Assert mcp_server.py handles stdio JSON-RPC initialize and tools/list requests."""
        script_path = os.path.join(REPO_PLUGIN_DIR, 'server', 'mcp_server.py')
        proc = subprocess.Popen(
            [sys.executable, script_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        try:
            # 1. initialize
            init_req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n"
            proc.stdin.write(init_req)
            proc.stdin.flush()
            init_line = proc.stdout.readline()
            init_resp = json.loads(init_line)
            self.assertEqual(init_resp.get('id'), 1)
            self.assertEqual(init_resp.get('result', {}).get('serverInfo', {}).get('name'), 'antigravity-os')
            self.assertEqual(init_resp.get('result', {}).get('serverInfo', {}).get('version'), '1.2.0')

            # 2. tools/list
            list_req = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n"
            proc.stdin.write(list_req)
            proc.stdin.flush()
            list_line = proc.stdout.readline()
            list_resp = json.loads(list_line)
            self.assertEqual(list_resp.get('id'), 2)
            tools = [t['name'] for t in list_resp.get('result', {}).get('tools', [])]
            self.assertGreaterEqual(len(tools), 5)
            for expected in EXPECTED_TOOLS:
                self.assertIn(expected, tools)

        finally:
            proc.stdin.close()
            proc.terminate()
            proc.wait()

    def test_09_mcp_tool_execution_handlers(self):
        """Assert handle_tool_call functions produce valid MCP content structures."""
        from mcp_server import handle_tool_call

        # Test antigravity_capture_screen
        res_cap = handle_tool_call("antigravity_capture_screen", {"output_path": "/tmp/test_integrity_cap.jpg"})
        self.assertIn("content", res_cap)
        self.assertEqual(res_cap["content"][0]["type"], "text")
        self.assertIn("Screen captured", res_cap["content"][0]["text"])

        # Test antigravity_inspect_ui
        res_ui = handle_tool_call("antigravity_inspect_ui", {"app_name": "Finder"})
        self.assertIn("content", res_ui)
        self.assertEqual(res_ui["content"][0]["type"], "text")
        self.assertIn("antigravity_inspect_ui", res_ui["content"][0]["text"])

        # Test antigravity_web_bridge status action
        from unittest.mock import patch, MagicMock
        mock_daemon = MagicMock()
        mock_daemon.get_status.return_value = {"running": True, "connected": False, "port": 8765}
        with patch("mcp_server.get_bridge_daemon", return_value=mock_daemon):
            res_bridge = handle_tool_call("antigravity_web_bridge", {"action": "status"})
            self.assertIn("content", res_bridge)
            self.assertEqual(res_bridge["content"][0]["type"], "text")
            self.assertIn("antigravity_web_bridge", res_bridge["content"][0]["text"])

    def test_10_bridge_daemon_instance(self):
        """Assert bridge_daemon instantiates with port 8765 and status reporting."""
        from bridge_daemon import ChromeBridgeDaemon
        daemon = ChromeBridgeDaemon(port=8765)
        self.assertEqual(daemon.port, 8765)
        self.assertFalse(daemon.is_connected())
        status = daemon.get_status()
        self.assertIn("running", status)
        self.assertIn("connected", status)
        self.assertEqual(status["port"], 8765)


def run_tests():
    print("=" * 70)
    print("🚀 Running Antigravity-OS Official Plugin Integrity Test Suite")
    print("=" * 70)

    loader = unittest.TestLoader()
    suite = unittest.TestSuite([
        loader.loadTestsFromTestCase(TestPluginPackagingAndManifests),
        loader.loadTestsFromTestCase(TestStandaloneServerModules)
    ])

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("=" * 70)
    if result.wasSuccessful():
        print(f"✅ ALL {result.testsRun} PLUGIN INTEGRITY TESTS PASSED (Exit Code: 0)")
        sys.exit(0)
    else:
        print(f"❌ FAILURES: {len(result.failures)}, ERRORS: {len(result.errors)}")
        sys.exit(1)


if __name__ == '__main__':
    run_tests()
