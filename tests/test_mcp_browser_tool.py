#!/usr/bin/env python3
"""
🧪 Test Suite: Antigravity-OS MCP Authenticated Browser Tools
"""

import os
import sys
import json
import unittest
from unittest.mock import patch

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SRC_DIR = os.path.join(PROJECT_ROOT, 'src')
PLUGIN_SERVER_DIR = os.path.join(PROJECT_ROOT, 'plugin', 'server')

for p in [PROJECT_ROOT, SRC_DIR, PLUGIN_SERVER_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

import plugin.server.mcp_server as plugin_mcp
from src.mcp import server as src_mcp


class TestMCPBrowserTool(unittest.TestCase):
    """Unit test suite for antigravity_launch_browser tool and verification that presentation tool is purged."""

    def test_01_tool_declaration_plugin_server(self):
        """Assert antigravity_launch_browser is registered and antigravity_create_presentation is absent in plugin server."""
        tools = plugin_mcp.list_tools()
        names = [t['name'] for t in tools]
        self.assertIn('antigravity_launch_browser', names)
        self.assertNotIn('antigravity_create_presentation', names)

        # Inspect antigravity_launch_browser schema
        launch_tool = next(t for t in tools if t['name'] == 'antigravity_launch_browser')
        launch_props = launch_tool.get('inputSchema', {}).get('properties', {})
        self.assertIn('authenticated', launch_props)
        self.assertEqual(launch_props['authenticated'].get('type'), 'boolean')
        self.assertIn('port', launch_props)
        self.assertIn('url', launch_props)

    def test_02_tool_declaration_src_server(self):
        """Assert antigravity_launch_browser is registered and antigravity_create_presentation is absent in src server."""
        tools = src_mcp.list_tools()
        names = [t['name'] for t in tools]
        self.assertIn('antigravity_launch_browser', names)
        self.assertNotIn('antigravity_create_presentation', names)

        launch_tool = next(t for t in tools if t['name'] == 'antigravity_launch_browser')
        launch_props = launch_tool.get('inputSchema', {}).get('properties', {})
        self.assertIn('authenticated', launch_props)
        self.assertEqual(launch_props['authenticated'].get('type'), 'boolean')
        self.assertIn('port', launch_props)
        self.assertIn('url', launch_props)

    @patch('apps.chrome_launcher.launch_authenticated_chrome')
    def test_03_authenticated_browser_launch_plugin(self, mock_lac):
        """Verify antigravity_launch_browser with authenticated=True routes to launch_authenticated_chrome in plugin server."""
        mock_lac.return_value = {
            'ok': True,
            'status': 'already_running',
            'port': 9222,
            'message': 'Chrome is already running with CDP on port 9222.'
        }

        res = plugin_mcp.handle_tool_call(
            'antigravity_launch_browser',
            {'authenticated': True, 'port': 9222}
        )
        self.assertIn('content', res)
        text = res['content'][0]['text']
        self.assertIn('🚀 [antigravity_launch_browser]', text)
        self.assertIn('already_running', text)
        mock_lac.assert_called_once_with(
            port=9222,
            restore_session=True,
            user_data_dir=None,
            url=None,
            headless=False
        )

    @patch('apps.chrome_launcher.launch_authenticated_chrome')
    def test_04_authenticated_browser_launch_src(self, mock_lac):
        """Verify antigravity_launch_browser with authenticated=True in src server."""
        mock_lac.return_value = {
            'ok': True,
            'status': 'launched',
            'port': 9222,
            'pid': 12345
        }

        res = src_mcp.handle_tool_call(
            'antigravity_launch_browser',
            {'authenticated': True, 'port': 9222, 'url': 'https://slides.new'}
        )
        self.assertIn('content', res)
        text = res['content'][0]['text']
        self.assertIn('🚀 [antigravity_launch_browser]', text)
        self.assertIn('launched', text)
        mock_lac.assert_called_once_with(
            port=9222,
            restore_session=True,
            user_data_dir=None,
            url='https://slides.new',
            headless=False
        )

    @patch('apps.chrome_launcher.ensure_browser')
    def test_05_unauthenticated_browser_launch_plugin(self, mock_eb):
        """Verify antigravity_launch_browser with authenticated=False routes to ensure_browser in plugin server."""
        mock_eb.return_value = {
            'ok': True,
            'status': 'launched',
            'port': 9222,
            'pid': 12346
        }

        res = plugin_mcp.handle_tool_call(
            'antigravity_launch_browser',
            {'authenticated': False, 'port': 9222, 'url': 'https://example.com'}
        )
        self.assertIn('content', res)
        text = res['content'][0]['text']
        self.assertIn('🚀 [antigravity_launch_browser]', text)
        mock_eb.assert_called_once_with(
            port=9222,
            url='https://example.com',
            user_data_dir=None,
            headless=False
        )

    def test_06_mcp_json_schema_files(self):
        """Verify ~/.gemini/antigravity/mcp/antigravity-os JSON schemas: browser exists, presentation removed."""
        mcp_dir = os.environ.get("ANTIGRAVITY_SCHEMA_DIR", os.path.expanduser(
            "~/.gemini/antigravity/mcp/antigravity-os"))
        if "ANTIGRAVITY_SCHEMA_DIR" not in os.environ:
            legacy = os.path.join(mcp_dir, ".legacy_schemas")
            if not os.path.isdir(mcp_dir):
                self.skipTest("Optional Antigravity client schema directory is not installed")
            if not os.path.exists(os.path.join(mcp_dir, "antigravity_launch_browser.json")) and os.path.isdir(legacy):
                mcp_dir = legacy
        create_path = os.path.join(mcp_dir, 'antigravity_create_presentation.json')
        launch_path = os.path.join(mcp_dir, 'antigravity_launch_browser.json')

        self.assertFalse(os.path.exists(create_path), f'{create_path} should not exist')
        self.assertTrue(os.path.exists(launch_path), f'{launch_path} does not exist')

        with open(launch_path, 'r', encoding='utf-8') as f:
            launch_data = json.load(f)
        self.assertEqual(launch_data.get('name'), 'antigravity_launch_browser')
        self.assertIn('authenticated', launch_data.get('parameters', {}).get('properties', {}))


if __name__ == '__main__':
    unittest.main()
