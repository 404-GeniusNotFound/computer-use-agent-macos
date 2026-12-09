#!/usr/bin/env python3
"""
Unit and negative security boundary tests for the antigravity_view_playbook MCP tool.
Ensures:
  1. Sandboxed reading of pre-warmed operational playbooks in ~/.antigravity/playbooks/
  2. Automatic extension normalization (.md optional)
  3. Strict physical path traversal blocks (rejects ../, absolute paths, and tilde traversal)
  4. Explicit [EXPECTED SECURITY REJECTION] formatting adhering to Invariant 12
  5. 100% lockstep parity between src/mcp/server.py and plugin/server/mcp_server.py
"""

import os
import sys
import unittest
from pathlib import Path

# Add source roots
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
PLUGIN_DIR = os.path.join(PROJECT_ROOT, "plugin", "server")
for p in [SRC_DIR, PROJECT_ROOT, PLUGIN_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

import mcp.server as src_mcp
import plugin.server.mcp_server as plugin_mcp


class TestPlaybookTool(unittest.TestCase):
    """Test suite for antigravity_view_playbook tool security and functionality."""

    @classmethod
    def setUpClass(cls):
        # Ensure test playbook exists in ~/.antigravity/playbooks/
        cls.playbook_dir = Path(os.path.expanduser("~/.antigravity/playbooks"))
        cls.playbook_dir.mkdir(parents=True, exist_ok=True)
        cls.test_playbook_file = cls.playbook_dir / "test_sandbox_playbook.md"
        cls.test_playbook_content = (
            "---\n"
            "title: Test Sandbox Playbook\n"
            "version: 1.0.0\n"
            "---\n"
            "# Test Sandbox Playbook\n"
            "Steps to verify sandboxing.\n"
        )
        with open(cls.test_playbook_file, "w", encoding="utf-8") as f:
            f.write(cls.test_playbook_content)

    @classmethod
    def tearDownClass(cls):
        if cls.test_playbook_file.exists():
            try:
                cls.test_playbook_file.unlink()
            except OSError:
                pass

    def test_01_tool_declaration_in_list_tools(self):
        """Verify antigravity_view_playbook is declared in list_tools()."""
        tools = src_mcp.list_tools()
        tool_names = [t["name"] for t in tools]
        self.assertIn("antigravity_view_playbook", tool_names)

        playbook_tool = next(t for t in tools if t["name"] == "antigravity_view_playbook")
        self.assertIn("playbook_name", playbook_tool["inputSchema"]["properties"])
        self.assertEqual(playbook_tool["inputSchema"]["required"], ["playbook_name"])

    def test_02_read_valid_playbook_with_extension(self):
        """Verify reading a valid playbook file with explicit .md extension."""
        res = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "test_sandbox_playbook.md"})
        self.assertFalse(res.get("isError", False))
        text = res["content"][0]["text"]
        self.assertIn("📖 [antigravity_view_playbook] 'test_sandbox_playbook.md':", text)
        self.assertIn("Test Sandbox Playbook", text)

    def test_03_read_valid_playbook_without_extension(self):
        """Verify reading a valid playbook file without .md extension (automatic normalization)."""
        res = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "test_sandbox_playbook"})
        self.assertFalse(res.get("isError", False))
        text = res["content"][0]["text"]
        self.assertIn("📖 [antigravity_view_playbook] 'test_sandbox_playbook.md':", text)
        self.assertIn("Test Sandbox Playbook", text)

    def test_04_read_nonexistent_playbook_returns_available_list(self):
        """Verify querying a non-existent playbook fails gracefully with available list."""
        res = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "non_existent_playbook_999"})
        self.assertTrue(res.get("isError", False))
        text = res["content"][0]["text"]
        self.assertIn("Playbook 'non_existent_playbook_999' not found", text)
        self.assertIn("Available playbooks:", text)

    def test_05_missing_parameter_fails_closed(self):
        """Verify missing or empty playbook_name returns isError=True."""
        res1 = src_mcp.handle_tool_call("antigravity_view_playbook", {})
        self.assertTrue(res1.get("isError", False))
        self.assertIn("Missing required parameter", res1["content"][0]["text"])

        res2 = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "   "})
        self.assertTrue(res2.get("isError", False))
        self.assertIn("Missing required parameter", res2["content"][0]["text"])

    def test_06_security_rejection_path_traversal_parent_dir(self):
        """Verify parent directory traversal (..) triggers [EXPECTED SECURITY REJECTION]."""
        res = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "../../src/apps/chrome_launcher.py"})
        self.assertTrue(res.get("isError", False))
        text = res["content"][0]["text"]
        print(f"\n  [Security Audit] {text}")
        self.assertIn("[EXPECTED SECURITY REJECTION]", text)
        self.assertIn("Path traversal or absolute path", text)

    def test_07_security_rejection_absolute_path(self):
        """Verify absolute path attempts (/etc/passwd) trigger [EXPECTED SECURITY REJECTION]."""
        res = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "/etc/passwd"})
        self.assertTrue(res.get("isError", False))
        text = res["content"][0]["text"]
        print(f"\n  [Security Audit] {text}")
        self.assertIn("[EXPECTED SECURITY REJECTION]", text)

    def test_08_security_rejection_tilde_path(self):
        """Verify tilde path expansion attempts (~/...) trigger [EXPECTED SECURITY REJECTION]."""
        res = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "~/.bashrc"})
        self.assertTrue(res.get("isError", False))
        text = res["content"][0]["text"]
        print(f"\n  [Security Audit] {text}")
        self.assertIn("[EXPECTED SECURITY REJECTION]", text)

    def test_09_lockstep_parity_with_plugin_server(self):
        """Verify identical behavior between src/mcp/server.py and plugin/server/mcp_server.py."""
        res_src = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "test_sandbox_playbook"})
        res_plugin = plugin_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "test_sandbox_playbook"})
        self.assertEqual(res_src, res_plugin)

        sec_src = src_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "../../etc/shadow"})
        sec_plugin = plugin_mcp.handle_tool_call("antigravity_view_playbook", {"playbook_name": "../../etc/shadow"})
        self.assertEqual(sec_src, sec_plugin)


if __name__ == "__main__":
    unittest.main()
