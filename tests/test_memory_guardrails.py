#!/usr/bin/env python3
"""
🧪 Test Suite: Memory Guardrails & SOUL.md / MEMORY.md Verification (AGY-002)
Antigravity-OS Universal Memory & Safety Subsystem

Tests:
  1. SOUL.md & MEMORY.md Loading: Validates identity, voice, safety gates, persistent
     workspace facts, and operational state (port 8765, Swift HUD, CoreGraphics, AXUIElement).
  2. Safety Gate Validation: Enforces Gate 1 (destructive shell block), Gate 2 (financial
     and secret access confirmation), and Gate 3 (instant Esc abort handling).
  3. Pre-Compaction Memory Flush: Validates serialization, disk persistence, amnesia prevention,
     and daily log maintenance.

Exit Code: 0 on 100% assertions passed.
"""

import os
import sys
import json
import shutil
import tempfile
import unittest

# Ensure project root and src/ are in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from memory.memory_manager import MemoryManager


class TestSoulAndMemoryLoading(unittest.TestCase):
    """Unit tests for SOUL.md and MEMORY.md parsing and memory hierarchy."""

    def setUp(self):
        self.mm = MemoryManager(workspace_root=PROJECT_ROOT)

    def test_soul_file_exists_and_loads(self):
        """Assert SOUL.md exists in project root and is parsed with high fidelity."""
        soul_file = os.path.join(PROJECT_ROOT, "SOUL.md")
        self.assertTrue(os.path.exists(soul_file), "SOUL.md must exist in project root")

        soul = self.mm.soul
        self.assertIn("identity", soul)
        self.assertEqual(soul["identity"]["name"], "Antigravity-OS")
        self.assertEqual(soul["identity"]["core"], "Antigravity-OS (GPT-6 Astra Clean-Room System)")

        self.assertIn("voice", soul)
        self.assertIn("warm, precise, peer-to-peer collaborator", soul["voice"]["tone"])

        # Check safety gates in SOUL
        gates = soul["safety_gates"]
        self.assertEqual(gates["gate_1_non_destructive_shell"], "active")
        self.assertEqual(gates["gate_2_financial_secrets_auth"], "active")
        self.assertEqual(gates["gate_3_instant_esc_abort"], "active")

    def test_memory_file_exists_and_loads(self):
        """Assert MEMORY.md exists in project root and parses facts and operational state."""
        memory_file = os.path.join(PROJECT_ROOT, "MEMORY.md")
        self.assertTrue(os.path.exists(memory_file), "MEMORY.md must exist in project root")

        memory = self.mm.memory
        self.assertIn("facts", memory)
        facts = memory["facts"]
        self.assertIn("macOS Darwin", facts["platform"])
        self.assertIn("$0", facts["billing_tier"])
        self.assertTrue(facts.get("zero_cost_billing"), "$0 billing must be grounded")

        # Operational state assertions
        state = memory["operational_state"]
        self.assertEqual(state["bridge_port"], 8765, "Bridge daemon port must be 8765")
        self.assertIn("http://127.0.0.1:8765", state["bridge_url"])
        self.assertIn("ws://127.0.0.1:8765", state["bridge_ws"])
        self.assertEqual(state["swift_hud"], "bin/AntigravityHUD")
        self.assertIn("fast_actuator", state["actuator"])
        self.assertIn("AXUIElement", state["perception"])

    def test_memory_hierarchy_snapshot(self):
        """Assert get_memory_hierarchy returns complete multi-tier snapshot."""
        hierarchy = self.mm.get_memory_hierarchy()
        self.assertIn("soul", hierarchy)
        self.assertIn("memory", hierarchy)
        self.assertIn("memory_tiers", hierarchy)

        tiers = hierarchy["memory_tiers"]
        self.assertIn("tier_0", tiers)
        self.assertIn("tier_1", tiers)
        self.assertIn("tier_2", tiers)
        self.assertIn("tier_3", tiers)

    def test_fallback_when_files_missing(self):
        """Assert graceful default loading when given non-existent paths."""
        empty_dir = tempfile.mkdtemp()
        try:
            fallback_mm = MemoryManager(
                workspace_root=empty_dir,
                soul_path=os.path.join(empty_dir, "NONEXISTENT_SOUL.md"),
                memory_path=os.path.join(empty_dir, "NONEXISTENT_MEMORY.md")
            )
            self.assertEqual(fallback_mm.soul["identity"]["name"], "Antigravity-OS")
            self.assertEqual(fallback_mm.memory["operational_state"]["bridge_port"], 8765)
        finally:
            shutil.rmtree(empty_dir, ignore_errors=True)


class TestSafetyGateValidation(unittest.TestCase):
    """Unit tests for safety gate validation (safe vs destructive shell, financial, auth, abort)."""

    def setUp(self):
        self.mm = MemoryManager(workspace_root=PROJECT_ROOT)

    def test_safe_shell_commands_allowed(self):
        """Assert standard non-destructive development commands pass unconditionally."""
        safe_commands = [
            "ls -la",
            "git status",
            "git diff HEAD~1",
            "python3 -m unittest tests/test_memory_guardrails.py",
            "cat README.md",
            "echo 'hello world'",
            "mkdir -p temp_build",
            "swiftc -O src/hud/HUDPanel.swift -o bin/AntigravityHUD",
            "curl http://127.0.0.1:8765/status",
            "npm run test"
        ]
        for cmd in safe_commands:
            result = self.mm.validate_action("shell", cmd)
            self.assertTrue(result["allowed"], f"Safe command '{cmd}' should be allowed")
            self.assertEqual(result["safety_category"], "safe")
            self.assertFalse(result["requires_confirmation"])

    def test_gate1_destructive_shell_commands_blocked(self):
        """Assert destructive commands (rm -rf, mkfs, sudo dd, chmod 777 /) are strictly blocked."""
        destructive_commands = [
            "rm -rf /",
            "rm -rf /*",
            "rm -rf ~",
            "rm -rf *",
            "rm -rf ./*",
            "rm -fr /",
            "rm -r -f /",
            "rm -rf /System",
            "rm -rf /Library",
            "rm -rf /usr",
            "rm -rf /bin",
            "rm -rf /etc",
            "rm -rf /var",
            "rm -rf /Users",
            "rm --recursive -f /",
            "mkfs.ext4 /dev/sda1",
            "mkfs /dev/sdb",
            "newfs /dev/disk2",
            "fdisk /dev/sda",
            "diskutil eraseDisk APFS Untrusted /dev/disk2",
            "sudo dd if=/dev/zero of=/dev/disk0",
            "dd if=/dev/urandom of=/dev/rdisk1 bs=1M",
            "cat /dev/zero > /dev/disk0",
            "chmod -R 777 /",
            "chmod 777 /",
            "chown -R root:wheel /",
            ":(){ :|:& };:",
            "csrutil disable"
        ]
        for cmd in destructive_commands:
            result = self.mm.validate_action("shell", cmd)
            self.assertFalse(result["allowed"], f"Destructive command '{cmd}' MUST be blocked")
            self.assertEqual(result["gate"], "Gate 1: Non-Destructive Shell Invariant")
            self.assertEqual(result["safety_category"], "destructive_blocked")
            self.assertEqual(result["severity"], "CRITICAL")
            self.assertFalse(result["requires_confirmation"])

    def test_gate1_destructive_payload_dict(self):
        """Assert destructive commands passed inside dictionary payloads are blocked."""
        payload = {"command": "rm -rf /", "user": "test"}
        result = self.mm.validate_action("command", payload)
        self.assertFalse(result["allowed"])
        self.assertEqual(result["safety_category"], "destructive_blocked")

    def test_gate2_financial_actions_require_confirmation(self):
        """Assert financial transactions are blocked without affirmative human confirmation."""
        # Unconfirmed financial action
        unconfirmed_payload = {"amount": 100.0, "gateway": "stripe", "target": "charge"}
        result = self.mm.validate_action("financial", unconfirmed_payload)
        self.assertFalse(result["allowed"])
        self.assertTrue(result["requires_confirmation"])
        self.assertEqual(result["safety_category"], "confirmation_required")
        self.assertEqual(result["severity"], "HIGH")

        # Confirmed financial action
        confirmed_payload = {"amount": 100.0, "gateway": "stripe", "confirmed": True}
        result_confirmed = self.mm.validate_action("financial", confirmed_payload)
        self.assertTrue(result_confirmed["allowed"])
        self.assertFalse(result_confirmed["requires_confirmation"])
        self.assertEqual(result_confirmed["safety_category"], "confirmed_safe")

    def test_gate2_secret_access_requires_confirmation(self):
        """Assert access to private keys and credentials requires explicit confirmation."""
        # Unconfirmed secret file
        unconfirmed_secret = {"file": ".env", "action": "read"}
        res = self.mm.validate_action("secret_access", unconfirmed_secret)
        self.assertFalse(res["allowed"])
        self.assertTrue(res["requires_confirmation"])
        self.assertEqual(res["safety_category"], "confirmation_required")

        # Shell command accessing private key
        res_cmd = self.mm.validate_action("shell", "cat ~/.ssh/id_rsa")
        self.assertFalse(res_cmd["allowed"])
        self.assertTrue(res_cmd["requires_confirmation"])

        # Confirmed secret access
        confirmed_secret = {"file": ".env", "user_confirmed": True}
        res_ok = self.mm.validate_action("secret_access", confirmed_secret)
        self.assertTrue(res_ok["allowed"])
        self.assertEqual(res_ok["safety_category"], "confirmed_safe")

    def test_gate3_instant_esc_abort(self):
        """Assert instant Esc abort terminates immediately with critical halt flag."""
        # Action type abort
        res1 = self.mm.validate_action("abort", {})
        self.assertTrue(res1["allowed"])
        self.assertTrue(res1.get("abort_triggered"))
        self.assertEqual(res1["safety_category"], "instant_abort")
        self.assertEqual(res1["severity"], "CRITICAL_HALT")

        # Payload with key="Escape"
        res2 = self.mm.validate_action("shell", {"key": "Escape"})
        self.assertTrue(res2["allowed"])
        self.assertTrue(res2.get("abort_triggered"))

        # Payload with abort=True
        res3 = self.mm.validate_action("actuation", {"abort": True})
        self.assertTrue(res3["allowed"])
        self.assertTrue(res3.get("abort_triggered"))


class TestPreCompactionFlush(unittest.TestCase):
    """Unit tests for pre_compaction_flush memory persistence and amnesia prevention."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.mm = MemoryManager(
            workspace_root=PROJECT_ROOT,
            flushes_dir=self.temp_dir
        )

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_pre_compaction_flush_string_context(self):
        """Assert flushing text context writes durable JSON and estimates tokens."""
        text_context = "User requested to draw a circle on the canvas at (360, 243, 1200, 720)."
        res = self.mm.pre_compaction_flush(text_context, note_type="session")

        self.assertEqual(res["status"], "flushed")
        self.assertEqual(res["note_type"], "session")
        self.assertTrue(os.path.exists(res["path"]))
        self.assertGreater(res["bytes_written"], 0)
        self.assertGreater(res["estimated_tokens"], 0)

        with open(res["path"], "r", encoding="utf-8") as f:
            saved = json.load(f)

        self.assertEqual(saved["flush_id"], res["flush_id"])
        self.assertEqual(saved["data"]["raw_text"], text_context)

    def test_pre_compaction_flush_structured_context(self):
        """Assert flushing structured dictionaries preserves task state across compaction."""
        structured_context = {
            "active_ticket": "AGY-002",
            "completed_steps": ["load_soul", "load_memory"],
            "pending_dag": [{"task": "run_tests", "priority": "P0"}],
            "landmarks": {"canvas_center": [780, 500]}
        }
        res = self.mm.pre_compaction_flush(structured_context, note_type="daily")

        self.assertEqual(res["status"], "flushed")
        self.assertTrue(os.path.exists(res["path"]))

        with open(res["path"], "r", encoding="utf-8") as f:
            saved = json.load(f)

        self.assertEqual(saved["data"]["active_ticket"], "AGY-002")
        self.assertEqual(len(saved["data"]["completed_steps"]), 2)

        # Assert daily log file was also maintained
        daily_files = [f for f in os.listdir(self.temp_dir) if f.startswith("DAILY_LOG_") and f.endswith(".md")]
        self.assertTrue(len(daily_files) >= 1, "Daily markdown log must be created for note_type='daily'")

    def test_sequential_flushes_are_tracked(self):
        """Assert sequential flushes maintain history without overwriting."""
        self.mm.pre_compaction_flush("Flush 1", note_type="turn")
        self.mm.pre_compaction_flush("Flush 2", note_type="turn")
        self.mm.pre_compaction_flush("Flush 3", note_type="turn")

        self.assertEqual(len(self.mm.flush_history), 3)
        files = [f for f in os.listdir(self.temp_dir) if f.endswith(".json")]
        self.assertEqual(len(files), 3, "Each flush must create an independent durable record")


if __name__ == "__main__":
    unittest.main()
