#!/usr/bin/env python3
"""
🧪 Test Suite: CDP JavaScript Evaluation Method Aliases
Validates API compatibility and aliases across ChromeCDPInspector and CDPActuator:
- ChromeCDPInspector: evaluate_js, eval_js, evaluate -> execute_cdp_js
- CDPActuator: evaluate_javascript, evaluate_js, eval_js, execute_javascript -> evaluate
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Ensure src is in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from perception.chrome_cdp import ChromeCDPInspector
from actuation.cdp_actuator import CDPActuator


class TestChromeCDPEvalAliases(unittest.TestCase):
    """Tests for JavaScript evaluation method aliases on ChromeCDPInspector."""

    def setUp(self):
        self.inspector = ChromeCDPInspector()

    def test_01_methods_exist(self):
        """Verify that evaluate_js, eval_js, evaluate exist on ChromeCDPInspector."""
        self.assertTrue(callable(getattr(self.inspector, "evaluate_js", None)))
        self.assertTrue(callable(getattr(self.inspector, "eval_js", None)))
        self.assertTrue(callable(getattr(self.inspector, "evaluate", None)))
        self.assertTrue(callable(getattr(self.inspector, "execute_cdp_js", None)))

    def test_02_evaluate_js_delegation(self):
        """Verify evaluate_js delegates to execute_cdp_js."""
        with patch.object(self.inspector, "execute_cdp_js", return_value="title_result") as mock_exec:
            res = self.inspector.evaluate_js("document.title", tab_id="tab-42")
            self.assertEqual(res, "title_result")
            mock_exec.assert_called_once_with("document.title", tab_id="tab-42")

    def test_03_eval_js_delegation(self):
        """Verify eval_js delegates to execute_cdp_js."""
        with patch.object(self.inspector, "execute_cdp_js", return_value=42) as mock_exec:
            res = self.inspector.eval_js("40 + 2", tab_id="tab-99")
            self.assertEqual(res, 42)
            mock_exec.assert_called_once_with("40 + 2", tab_id="tab-99")

    def test_04_evaluate_delegation(self):
        """Verify evaluate delegates to execute_cdp_js."""
        with patch.object(self.inspector, "execute_cdp_js", return_value={"ok": True}) as mock_exec:
            res = self.inspector.evaluate("window.location.href", tab_id=None)
            self.assertEqual(res, {"ok": True})
            mock_exec.assert_called_once_with("window.location.href", tab_id=None)

    def test_05_execute_cdp_js_mock_flow(self):
        """Verify full execute_cdp_js execution with patched send_cdp_command."""
        with patch.object(self.inspector, "send_cdp_command") as mock_send:
            mock_send.return_value = {"result": {"value": "https://example.com"}}
            val = self.inspector.evaluate_js("window.location.href", tab_id="target-1")
            self.assertEqual(val, "https://example.com")
            mock_send.assert_called_once_with(
                "Runtime.evaluate",
                {
                    "expression": "window.location.href",
                    "returnByValue": True,
                    "awaitPromise": True
                },
                tab_id="target-1"
            )

    def test_06_exception_propagation(self):
        """Verify runtime exceptions are raised if CDP returns exceptionDetails."""
        with patch.object(self.inspector, "send_cdp_command") as mock_send:
            mock_send.return_value = {"exceptionDetails": {"text": "SyntaxError"}}
            with self.assertRaises(RuntimeError) as ctx:
                self.inspector.eval_js("invalid(syntax{")
            self.assertIn("CDP JS Exception", str(ctx.exception))


class TestCDPActuatorEvalAliases(unittest.TestCase):
    """Tests for JavaScript evaluation method aliases on CDPActuator."""

    def setUp(self):
        self.actuator = CDPActuator(mock=True, tab_id="initial-tab")

    def test_01_methods_exist(self):
        """Verify that evaluate_javascript, evaluate_js, eval_js, execute_javascript exist."""
        self.assertTrue(callable(getattr(self.actuator, "evaluate", None)))
        self.assertTrue(callable(getattr(self.actuator, "evaluate_javascript", None)))
        self.assertTrue(callable(getattr(self.actuator, "evaluate_js", None)))
        self.assertTrue(callable(getattr(self.actuator, "eval_js", None)))
        self.assertTrue(callable(getattr(self.actuator, "execute_javascript", None)))

    def test_02_evaluate_mock_mode(self):
        """Verify evaluate returns mock string and logs event in mock mode."""
        res = self.actuator.evaluate("2 + 2")
        self.assertEqual(res, "mock_eval(2 + 2)")
        self.assertEqual(len(self.actuator.dispatched_events), 1)
        ev = self.actuator.dispatched_events[0]
        self.assertEqual(ev["method"], "Runtime.evaluate")
        self.assertEqual(ev["params"]["expression"], "2 + 2")
        self.assertTrue(ev["params"]["returnByValue"])

    def test_03_evaluate_javascript_delegation(self):
        """Verify evaluate_javascript delegates to evaluate."""
        with patch.object(self.actuator, "evaluate", return_value="custom_val") as mock_eval:
            res = self.actuator.evaluate_javascript("document.cookie", return_by_value=False)
            self.assertEqual(res, "custom_val")
            mock_eval.assert_called_once_with("document.cookie", return_by_value=False)

    def test_04_target_id_reconnection_when_specified(self):
        """Verify target_id updates tab_id and reconnects when websocket is present."""
        fake_ws = MagicMock()
        self.actuator._ws = fake_ws
        self.actuator.mock = False

        with patch.object(self.actuator, "connect") as mock_connect,              patch.object(self.actuator, "close") as mock_close,              patch.object(self.actuator, "evaluate", return_value="connected_val") as mock_eval:
            
            res = self.actuator.evaluate_javascript("1 + 1", target_id="new-tab-id")
            self.assertEqual(self.actuator.tab_id, "new-tab-id")
            mock_close.assert_called_once()
            mock_connect.assert_called_once_with(force=True)
            mock_eval.assert_called_once_with("1 + 1", return_by_value=True)
            self.assertEqual(res, "connected_val")

    def test_05_target_id_no_reconnect_if_same(self):
        """Verify target_id matching current tab_id does not force reconnection."""
        fake_ws = MagicMock()
        self.actuator._ws = fake_ws
        self.actuator.mock = False
        self.actuator.tab_id = "same-tab-id"

        with patch.object(self.actuator, "connect") as mock_connect,              patch.object(self.actuator, "close") as mock_close,              patch.object(self.actuator, "evaluate", return_value="val") as mock_eval:
            
            res = self.actuator.evaluate_javascript("1 + 1", target_id="same-tab-id")
            mock_close.assert_not_called()
            mock_connect.assert_not_called()
            mock_eval.assert_called_once_with("1 + 1", return_by_value=True)

    def test_06_evaluate_js_alias(self):
        """Verify evaluate_js delegates to evaluate_javascript."""
        with patch.object(self.actuator, "evaluate_javascript", return_value="eval_js_val") as mock_eval_js:
            res = self.actuator.evaluate_js("navigator.userAgent", target_id="t1", return_by_value=True)
            self.assertEqual(res, "eval_js_val")
            mock_eval_js.assert_called_once_with("navigator.userAgent", target_id="t1", return_by_value=True)

    def test_07_eval_js_alias(self):
        """Verify eval_js delegates to evaluate_javascript."""
        with patch.object(self.actuator, "evaluate_javascript", return_value="eval_res") as mock_eval_js:
            res = self.actuator.eval_js("window.innerWidth", target_id=None, return_by_value=False)
            self.assertEqual(res, "eval_res")
            mock_eval_js.assert_called_once_with("window.innerWidth", target_id=None, return_by_value=False)

    def test_08_execute_javascript_alias(self):
        """Verify execute_javascript delegates to evaluate_javascript."""
        with patch.object(self.actuator, "evaluate_javascript", return_value="exec_res") as mock_eval_js:
            res = self.actuator.execute_javascript("console.log('hi')", target_id="t2", return_by_value=True)
            self.assertEqual(res, "exec_res")
            mock_eval_js.assert_called_once_with("console.log('hi')", target_id="t2", return_by_value=True)

    def test_09_real_context_simulation_with_mocked_socket(self):
        """Simulate real (non-mock) dispatch and verify Runtime.evaluate payload parsing."""
        actuator = CDPActuator(mock=False, host="127.0.0.1", port=9222)
        mock_ws = MagicMock()
        mock_ws.recv_text.return_value = '{"id": 1001, "result": {"result": {"type": "number", "value": 12345}}}'
        actuator._ws = mock_ws

        val = actuator.evaluate_javascript("12300 + 45")
        self.assertEqual(val, 12345)
        mock_ws.send_text.assert_called_once()
        sent_payload = mock_ws.send_text.call_args[0][0]
        self.assertIn('"method": "Runtime.evaluate"', sent_payload)
        self.assertIn('"expression": "12300 + 45"', sent_payload)


if __name__ == "__main__":
    unittest.main()
