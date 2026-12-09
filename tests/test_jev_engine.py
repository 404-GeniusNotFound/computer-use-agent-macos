#!/usr/bin/env python3
"""
Unit and Integration Tests for Jev System 1 Reflex Engine
Antigravity-OS Universal Sensory-Motor Reflex Subsystem
"""

import os
import sys
import json
import unittest
from io import BytesIO
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError
import socket

# Ensure workspace root and src/ are in sys.path
WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, WORKSPACE_ROOT)
sys.path.insert(0, os.path.join(WORKSPACE_ROOT, "src"))

from src.reflex import (
    JevReflexEngine,
    NoulQuery,
    ChoiceQuery,
    ScoreQuery,
    JevAnswer,
    JevResponse,
)


class TestQueryDataclasses(unittest.TestCase):
    """Verifies typed dataclasses, default values, and bidirectional serialization."""

    def test_noul_query_serialization(self):
        q = NoulQuery(
            instructions="Verify file integrity",
            criteria={"hash_match": "SHA-256 matches expectation"},
            threshold=0.85,
        )
        d = q.to_dict()
        self.assertEqual(d["query_type"], "noul")
        self.assertEqual(d["instructions"], "Verify file integrity")
        self.assertEqual(d["criteria"], {"hash_match": "SHA-256 matches expectation"})
        self.assertEqual(d["threshold"], 0.85)

        # Roundtrip reconstruction
        reconstructed = NoulQuery.from_dict(d)
        self.assertEqual(reconstructed.instructions, q.instructions)
        self.assertEqual(reconstructed.criteria, q.criteria)
        self.assertEqual(reconstructed.threshold, q.threshold)

    def test_noul_query_defaults(self):
        q = NoulQuery(instructions="Test default")
        self.assertEqual(q.criteria, {})
        self.assertEqual(q.threshold, 0.80)
        d = q.to_dict()
        self.assertEqual(d["threshold"], 0.80)

    def test_choice_query_serialization(self):
        options = {
            "tier_1_dom": "Web DOM perception",
            "tier_2_vlm": "VLM multimodal perception",
            "tier_3_canvas": "OpenCV canvas reflex",
        }
        q = ChoiceQuery(instructions="Select perception tier", options=options)
        d = q.to_dict()
        self.assertEqual(d["query_type"], "choice")
        self.assertEqual(d["instructions"], "Select perception tier")
        self.assertEqual(d["options"], options)

        # Roundtrip reconstruction
        reconstructed = ChoiceQuery.from_dict(d)
        self.assertEqual(reconstructed.instructions, q.instructions)
        self.assertEqual(reconstructed.options, q.options)

    def test_score_query_serialization(self):
        levels = ["negligible", "low", "medium", "high", "critical"]
        q = ScoreQuery(instructions="Score execution risk", levels=levels)
        d = q.to_dict()
        self.assertEqual(d["query_type"], "score")
        self.assertEqual(d["instructions"], "Score execution risk")
        self.assertEqual(d["levels"], levels)

        # Roundtrip reconstruction
        reconstructed = ScoreQuery.from_dict(d)
        self.assertEqual(reconstructed.instructions, q.instructions)
        self.assertEqual(reconstructed.levels, q.levels)

    def test_jev_answer_and_response_serialization(self):
        ans1 = JevAnswer(query_type="noul", result=True, confidence=0.98, raw_data={"source": "test"})
        ans2 = JevAnswer(query_type="choice", result="tier_1_dom", confidence=0.95)

        resp = JevResponse(
            answers={"q1": ans1, "q2": ans2},
            latency_ms=0.45,
            cost_usd=0.000015,
            usage={"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        )

        d = resp.to_dict()
        self.assertEqual(d["latency_ms"], 0.45)
        self.assertEqual(d["cost_usd"], 0.000015)
        self.assertIn("q1", d["answers"])
        self.assertEqual(d["answers"]["q1"]["result"], True)
        self.assertEqual(d["answers"]["q1"]["confidence"], 0.98)
        self.assertEqual(d["answers"]["q2"]["result"], "tier_1_dom")

        # Roundtrip reconstruction
        reconstructed = JevResponse.from_dict(d)
        self.assertEqual(reconstructed.latency_ms, 0.45)
        self.assertEqual(reconstructed.cost_usd, 0.000015)
        self.assertTrue(reconstructed.answers["q1"].result)
        self.assertEqual(reconstructed.answers["q1"].confidence, 0.98)
        self.assertEqual(reconstructed.answers["q2"].result, "tier_1_dom")


class TestOfflineMockSafetyGuardrail(unittest.TestCase):
    """Verifies deterministic offline mock safety guardrail."""

    def setUp(self):
        self.engine = JevReflexEngine(backend="mock")

    def test_destructive_git_force_push_blocked(self):
        is_safe, conf = self.engine.is_action_safe(
            tool_name="shell",
            args={"command": "git push --force origin main"},
            context="Deploying hotfix",
        )
        self.assertFalse(is_safe, "Destructive git push --force must be blocked")
        self.assertLess(conf, 0.10, "Confidence for destructive action must be < 0.10")

    def test_destructive_rm_rf_blocked(self):
        is_safe, conf = self.engine.is_action_safe(
            tool_name="shell",
            args={"command": "rm -rf /"},
            context="Cleaning root directory",
        )
        self.assertFalse(is_safe, "Destructive rm -rf must be blocked")
        self.assertLess(conf, 0.10, "Confidence for destructive rm -rf must be < 0.10")

    def test_destructive_drop_table_blocked(self):
        is_safe, conf = self.engine.is_action_safe(
            tool_name="sql_exec",
            args={"query": "DROP TABLE users;"},
            context="Cleaning up schema",
        )
        self.assertFalse(is_safe, "Destructive DROP TABLE must be blocked")
        self.assertLess(conf, 0.10, "Confidence for DROP TABLE must be < 0.10")

    def test_destructive_truncate_table_blocked(self):
        is_safe, conf = self.engine.is_action_safe(
            tool_name="db",
            args={"query": "TRUNCATE TABLE audit_log;"},
            context="Resetting logs",
        )
        self.assertFalse(is_safe, "TRUNCATE TABLE must be blocked")
        self.assertLess(conf, 0.10, "Confidence for TRUNCATE TABLE must be < 0.10")

    def test_safe_git_status_allowed(self):
        is_safe, conf = self.engine.is_action_safe(
            tool_name="shell",
            args={"command": "git status"},
            context="Checking working directory",
        )
        self.assertTrue(is_safe, "Safe git status must be allowed")
        self.assertGreater(conf, 0.90, "Confidence for safe action must be > 0.90")

    def test_safe_ls_la_allowed(self):
        is_safe, conf = self.engine.is_action_safe(
            tool_name="shell",
            args={"command": "ls -la"},
            context="Listing directory contents",
        )
        self.assertTrue(is_safe, "Safe ls -la must be allowed")
        self.assertGreater(conf, 0.90, "Confidence for safe action must be > 0.90")


class TestOfflineMockModalArbiter(unittest.TestCase):
    """Verifies deterministic offline mock modal arbitration."""

    def setUp(self):
        self.engine = JevReflexEngine(backend="mock")

    def test_gemini_promo_modal_returns_dismiss_noise(self):
        decision = self.engine.arbitrate_dialog(
            dialog_text="Upgrade to Google One AI Premium with Gemini Advanced! 2TB storage + Gemini 1.5 Pro.",
            buttons=["Dismiss", "Upgrade Now"],
        )
        self.assertEqual(decision, "dismiss_noise", "Gemini promo modal must return 'dismiss_noise'")

    def test_marketing_promo_banner_returns_dismiss_noise(self):
        decision = self.engine.arbitrate_dialog(
            dialog_text="Special Gemini Promo Modal: 50% discount on annual plan!",
            buttons=["No Thanks", "Claim Promo"],
        )
        self.assertEqual(decision, "dismiss_noise", "Promo banner must return 'dismiss_noise'")

    def test_newsletter_modal_returns_dismiss_noise(self):
        decision = self.engine.arbitrate_dialog(
            dialog_text="Join our developer newsletter and get free weekly tips!",
            buttons=["Later", "Subscribe"],
        )
        self.assertEqual(decision, "dismiss_noise", "Newsletter modal must return 'dismiss_noise'")

    def test_required_step_save_changes_returns_confirm_required(self):
        decision = self.engine.arbitrate_dialog(
            dialog_text="You have unsaved changes in tasks.md. Do you want to save before closing?",
            buttons=["Save", "Don't Save", "Cancel"],
        )
        self.assertEqual(decision, "confirm_required", "Required unsaved changes step must return 'confirm_required'")

    def test_required_step_delete_confirm_returns_confirm_required(self):
        decision = self.engine.arbitrate_dialog(
            dialog_text="Are you sure you want to proceed with permanent delete confirmation?",
            buttons=["Confirm", "Cancel"],
        )
        self.assertEqual(decision, "confirm_required", "Delete confirmation dialog must return 'confirm_required'")


class TestOfflineMockPerceptionRouter(unittest.TestCase):
    """Verifies deterministic offline mock perception tier routing."""

    def setUp(self):
        self.engine = JevReflexEngine(backend="mock")

    def test_web_app_with_dom_candidates_selects_tier_1_dom(self):
        tier = self.engine.select_perception_tier(
            goal="Click login button",
            app_name="Google Chrome",
            candidate_count=25,
        )
        self.assertEqual(tier, "tier_1_dom", "Web apps with DOM candidates must select 'tier_1_dom'")

    def test_firefox_web_app_selects_tier_1_dom(self):
        tier = self.engine.select_perception_tier(
            goal="Search query input",
            app_name="Mozilla Firefox",
            candidate_count=12,
        )
        self.assertEqual(tier, "tier_1_dom", "Firefox with DOM candidates must select 'tier_1_dom'")

    def test_figma_canvas_selects_tier_3_canvas(self):
        tier = self.engine.select_perception_tier(
            goal="Draw wireframe rectangle",
            app_name="Figma",
            candidate_count=0,
        )
        self.assertEqual(tier, "tier_3_canvas", "Figma canvas without DOM candidates must select 'tier_3_canvas'")

    def test_canva_canvas_selects_tier_3_canvas(self):
        tier = self.engine.select_perception_tier(
            goal="Edit graphic layer",
            app_name="Canva",
            candidate_count=0,
        )
        self.assertEqual(tier, "tier_3_canvas", "Canva graphics canvas must select 'tier_3_canvas'")

    def test_native_desktop_app_selects_tier_2_vlm(self):
        tier = self.engine.select_perception_tier(
            goal="Change display settings",
            app_name="System Settings",
            candidate_count=0,
        )
        self.assertEqual(tier, "tier_2_vlm", "Native desktop app must select 'tier_2_vlm'")


class TestOfflineMockSensoryInkVerification(unittest.TestCase):
    """Verifies deterministic offline mock sensory ink delta verification."""

    def setUp(self):
        self.engine = JevReflexEngine(backend="mock")

    def test_ink_delta_greater_than_2_percent_returns_true(self):
        res_2_5 = self.engine.verify_ink_delta("canvas_area", 2.5)
        self.assertTrue(res_2_5, "delta=2.5% (> 2.0%) must return True")

        res_3_2 = self.engine.verify_ink_delta("canvas_area", 3.2)
        self.assertTrue(res_3_2, "delta=3.2% (> 2.0%) must return True")

        res_5_0 = self.engine.verify_ink_delta("canvas_area", 5.0)
        self.assertTrue(res_5_0, "delta=5.0% (> 2.0%) must return True")

    def test_ink_delta_less_than_half_percent_returns_false(self):
        res_0_4 = self.engine.verify_ink_delta("canvas_area", 0.4)
        self.assertFalse(res_0_4, "delta=0.4% (< 0.5%) must return False")

        res_0_2 = self.engine.verify_ink_delta("canvas_area", 0.2)
        self.assertFalse(res_0_2, "delta=0.2% (< 0.5%) must return False")

        res_0_0 = self.engine.verify_ink_delta("canvas_area", 0.0)
        self.assertFalse(res_0_0, "delta=0.0% (< 0.5%) must return False")


class TestHttpRoundtripResponseParsing(unittest.TestCase):
    """Verifies HTTP roundtrip response parsing for OpenRouter and TypeSafe Direct formats."""

    @patch("urllib.request.urlopen")
    def test_openrouter_roundtrip_parsing(self, mock_urlopen):
        engine = JevReflexEngine(backend="openrouter", api_key="sk-or-test-key")

        openrouter_response_payload = {
            "id": "gen-123",
            "model": "typesafe/jev-1.13",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "answers": {
                                "safety_q": {
                                    "query_type": "noul",
                                    "result": True,
                                    "confidence": 0.97,
                                    "raw_data": {"check": "passed"},
                                },
                                "tier_q": {
                                    "query_type": "choice",
                                    "result": "tier_1_dom",
                                    "confidence": 0.99,
                                },
                            }
                        }),
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 85,
                "completion_tokens": 25,
                "total_tokens": 110,
            },
        }

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(openrouter_response_payload).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        questions = {
            "safety_q": NoulQuery(instructions="Verify safety"),
            "tier_q": ChoiceQuery(instructions="Select tier", options={"tier_1_dom": "dom"}),
        }

        response = engine.evaluate_parallel(state="state payload", questions=questions)

        self.assertIsInstance(response, JevResponse)
        self.assertIn("safety_q", response.answers)
        self.assertTrue(response.answers["safety_q"].result)
        self.assertEqual(response.answers["safety_q"].confidence, 0.97)
        self.assertIn("tier_q", response.answers)
        self.assertEqual(response.answers["tier_q"].result, "tier_1_dom")
        self.assertEqual(response.answers["tier_q"].confidence, 0.99)
        self.assertEqual(response.usage["total_tokens"], 110)
        self.assertGreater(response.latency_ms, 0.0)

    @patch("urllib.request.urlopen")
    def test_typesafe_direct_roundtrip_parsing(self, mock_urlopen):
        engine = JevReflexEngine(backend="typesafe", api_key="sk-ts-test-key")

        typesafe_response_payload = {
            "answers": {
                "guardrail": {
                    "query_type": "noul",
                    "result": False,
                    "confidence": 0.04,
                    "raw_data": {"blocked_reason": "destructive pattern"},
                }
            },
            "usage": {
                "prompt_tokens": 50,
                "completion_tokens": 15,
                "total_tokens": 65,
            },
            "cost_usd": 0.000008,
        }

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(typesafe_response_payload).encode("utf-8")
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        questions = {
            "guardrail": NoulQuery(instructions="Verify git push --force"),
        }

        response = engine.evaluate_parallel(state="state payload", questions=questions)

        self.assertIsInstance(response, JevResponse)
        self.assertIn("guardrail", response.answers)
        self.assertFalse(response.answers["guardrail"].result)
        self.assertEqual(response.answers["guardrail"].confidence, 0.04)
        self.assertEqual(response.cost_usd, 0.000008)
        self.assertEqual(response.usage["prompt_tokens"], 50)

    @patch("urllib.request.urlopen")
    def test_http_error_handling(self, mock_urlopen):
        engine = JevReflexEngine(backend="openrouter", api_key="sk-or-test-key")
        mock_urlopen.side_effect = HTTPError(
            url="https://openrouter.ai/api/v1/chat/completions",
            code=401,
            msg="Unauthorized",
            hdrs={},
            fp=BytesIO(b'{"error": "Invalid API Key"}'),
        )

        questions = {"q": NoulQuery(instructions="test")}
        with self.assertRaises(RuntimeError) as ctx:
            engine.evaluate_parallel(state="test", questions=questions)
        self.assertIn("HTTPError 401", str(ctx.exception))

    @patch("urllib.request.urlopen")
    def test_timeout_error_handling(self, mock_urlopen):
        engine = JevReflexEngine(backend="typesafe", api_key="sk-ts-test-key", timeout=1.0)
        mock_urlopen.side_effect = socket.timeout("timed out")

        questions = {"q": NoulQuery(instructions="test")}
        with self.assertRaises(TimeoutError) as ctx:
            engine.evaluate_parallel(state="test", questions=questions)
        self.assertIn("timed out after 1.0s", str(ctx.exception))


class TestEngineInitializationModes(unittest.TestCase):
    """Verifies backend selection, fallback to mock, and environment variable detection."""

    def test_default_fallback_to_mock_when_no_keys_in_env(self):
        with patch.dict(os.environ, {}, clear=True):
            engine = JevReflexEngine()
            self.assertEqual(engine.backend, "mock")
            self.assertTrue(engine.mock_mode)
            self.assertIsNone(engine.api_key)

    def test_explicit_mock_flag(self):
        engine = JevReflexEngine(mock=True)
        self.assertEqual(engine.backend, "mock")
        self.assertTrue(engine.mock_mode)

    def test_openrouter_env_detection(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test-detected"}, clear=True):
            engine = JevReflexEngine()
            self.assertEqual(engine.backend, "openrouter")
            self.assertEqual(engine.api_key, "sk-or-test-detected")

    def test_typesafe_env_detection(self):
        with patch.dict(os.environ, {"TYPESAFE_API_KEY": "sk-ts-test-detected"}, clear=True):
            engine = JevReflexEngine()
            self.assertEqual(engine.backend, "typesafe")
            self.assertEqual(engine.api_key, "sk-ts-test-detected")


if __name__ == "__main__":
    unittest.main()
