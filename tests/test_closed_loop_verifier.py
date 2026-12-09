#!/usr/bin/env python3
"""
🧪 Test Suite: Closed-Loop Sensory-Gated Verifier & Semantic Modal Arbiter
Antigravity-OS Universal Subsystem Verification

Comprehensive tests for:
  1. SemanticModalArbiter:
     - 95% dismiss rule (Close button, Escape key, backdrop click)
     - 5% goal-advancing selection rule ('Blank slide' button-21)
     - Themes sidebar dismissal (.punch-theme-sidebar)
     - Canvas unobstructed assertion
  2. ClosedLoopVerifier:
     - 4 Staged Sensory Gates (Gate 0: Primed, Gate 1: Slide 1, Gate 2: Slide 2, Gate 3: Slide 3)
     - Multi-tier fallback cascade (Tier 1 DOM SVG -> Tier 2 OCR token match -> Tier 3 thumbnail delta)
     - Staged compositor checkpoint capture (Page.captureScreenshot fromSurface=true)
     - Slide addition verification (Ctrl+M modifiers: 2 and count increment)
"""

import os
import sys
import shutil
import tempfile
import unittest
from unittest.mock import patch, MagicMock

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.perception.closed_loop_verifier import (
    SemanticModalArbiter,
    ModalOption,
    ClosedLoopVerifier,
    tokenize_text,
    compute_token_overlap,
    compute_image_ink_delta
)


class TestSemanticModalArbiter(unittest.TestCase):
    """Unit test suite for SemanticModalArbiter modal resolution and focus guarding."""

    def setUp(self):
        self.mock_inspector = MagicMock()
        self.mock_actuator = MagicMock()
        self.arbiter = SemanticModalArbiter(
            cdp_inspector=self.mock_inspector,
            cdp_actuator=self.mock_actuator,
            mock=False
        )

    def test_01_inspect_dialogs_catalog(self):
        """inspect_dialogs returns structured catalog of open dialogs and Themes sidebar."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialog_count": 2,
            "has_dialog": True,
            "dialogs": [
                {
                    "id": "insertabletemplates-dialog-notforstyling",
                    "className": "modal-dialog",
                    "role": "dialog",
                    "is_template": True,
                    "has_blank_button": True,
                    "has_close_button": True,
                    "text_snippet": "Choose a template"
                },
                {
                    "id": "promo-dialog",
                    "className": "modal-dialog",
                    "role": "dialog",
                    "is_template": False,
                    "has_blank_button": False,
                    "has_close_button": True,
                    "text_snippet": "What's new in Google Slides"
                }
            ],
            "has_theme_sidebar": True
        }

        info = self.arbiter.inspect_dialogs()
        self.assertTrue(info.get("has_dialog"))
        self.assertEqual(info.get("dialog_count"), 2)
        self.assertTrue(info.get("has_theme_sidebar"))
        self.assertEqual(len(info.get("dialogs")), 2)

    def test_02_5_percent_rule_selects_blank_template(self):
        """When template picker dialog is open, arbiter selects 'Blank slide' to advance goal."""
        self.mock_inspector.execute_cdp_js.side_effect = [
            # 1. execute JS_RESOLVE_MODALS
            {
                "dialogs_found": 1,
                "action_taken": "selected_blank_template",
                "blank_template_clicked": True,
                "closed_buttons_clicked": 0,
                "themes_sidebar_closed": True,
                "remaining_dialogs": 0
            },
            # 2. dismiss_themes_sidebar
            True,
            # 3. is_canvas_unobstructed
            {"dialog_count": 0, "has_dialog": False, "dialogs": []}
        ]

        res = self.arbiter.resolve_modals(prefer_blank_template=True)
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("unobstructed"))
        self.assertTrue(res.get("blank_template_selected"))
        self.assertEqual(res.get("action_taken"), "selected_blank_template")
        self.assertEqual(res.get("remaining_dialogs"), 0)

    def test_03_95_percent_rule_dismissal_cascade(self):
        """Arbiter dismisses noise dialogs via Close button, Escape, and backdrop click."""
        # Setup inspect_dialogs calls during dismissal cascade
        self.arbiter.inspect_dialogs = MagicMock()
        self.arbiter.inspect_dialogs.side_effect = [
            # Check before cascade
            {"has_dialog": True, "dialog_count": 1, "has_theme_sidebar": False},
            # Check after escape
            {"has_dialog": False, "dialog_count": 0, "has_theme_sidebar": False},
            # Final check in dismiss_modals
            {"has_dialog": False, "dialog_count": 0, "has_theme_sidebar": False}
        ]

        # First JS click didn't fully dismiss (remaining_dialogs: 1), triggering Escape
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialogs_found": 1,
            "action_taken": "clicked_close_button",
            "blank_template_clicked": False,
            "remaining_dialogs": 1
        }

        dismiss_res = self.arbiter.dismiss_modals(max_attempts=2)
        self.assertTrue(dismiss_res.get("ok"))
        self.mock_actuator.key_press.assert_called_with("Escape")
        self.assertIn("dispatched_escape", dismiss_res.get("actions"))

    def test_04_themes_sidebar_dismissal(self):
        """Arbiter dismisses .punch-theme-sidebar panel."""
        self.mock_inspector.execute_cdp_js.return_value = True
        dismissed = self.arbiter.dismiss_themes_sidebar()
        self.assertTrue(dismissed)
        self.mock_inspector.execute_cdp_js.assert_called()

    def test_05_is_canvas_unobstructed_check(self):
        """is_canvas_unobstructed returns True when dialog count is 0."""
        self.arbiter.inspect_dialogs = MagicMock(return_value={"has_dialog": False, "dialog_count": 0})
        self.assertTrue(self.arbiter.is_canvas_unobstructed())

        self.arbiter.inspect_dialogs = MagicMock(return_value={"has_dialog": True, "dialog_count": 1})
        self.assertFalse(self.arbiter.is_canvas_unobstructed())


    def test_17_jev_modal_arbiter_dismisses_promotional_noise(self):
        """Verifies promo banner is classified as dismiss_noise and dismissed."""
        promo_modal = {
            "id": "gemini-promo-dialog",
            "className": "modal-dialog",
            "role": "dialog",
            "title": "Special Gemini Promo Modal: 50% discount on annual plan!",
            "text_snippet": "Try Gemini Advanced today and upgrade your workspace.",
            "is_template": False,
            "has_useful_choice": False,
            "has_blank_button": False,
            "has_close_button": True,
            "close_button": {"exists": True, "selector": "#promo-close-btn", "text": "No Thanks"},
            "options": []
        }

        self.mock_inspector.execute_cdp_js.side_effect = [
            # 1. inspect_modals in Step 1
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_dialog": True,
                "has_modal": True,
                "dialogs": [promo_modal],
                "modals": [promo_modal],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            },
            # 2. JS_RESOLVE_MODALS in Step 2 (fails to close, remaining_dialogs: 1)
            {
                "dialogs_found": 1,
                "blank_template_clicked": False,
                "closed_buttons_clicked": 0,
                "remaining_dialogs": 1
            },
            # 3. post_info inspect_modals in Step 3
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_dialog": True,
                "has_modal": True,
                "dialogs": [promo_modal],
                "modals": [promo_modal],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            },
            # 4. dismiss_js in Step 3 (clicking #promo-close-btn succeeds)
            True,
            # 5. dismiss_themes_sidebar in Step 4
            True,
            # 6. final_info inspect_modals in Step 5 (all cleared)
            {
                "dialog_count": 0,
                "modal_count": 0,
                "has_dialog": False,
                "has_modal": False,
                "dialogs": [],
                "modals": [],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            }
        ]

        res = self.arbiter.arbitrate_modals(prefer_blank_template=True)
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("unobstructed"))
        self.assertGreaterEqual(res.get("noise_modals_dismissed"), 1)
        self.assertIn("dismissed_noise_modal", res.get("actions"))
        self.assertEqual(res.get("remaining_dialogs"), 0)

    def test_18_jev_modal_arbiter_preserves_required_confirmation(self):
        """Verifies required confirmation dialog is preserved without blind Escape dismissal."""
        confirm_modal = {
            "id": "confirm-delete-dialog",
            "className": "modal-dialog",
            "role": "dialog",
            "title": "Unsaved Changes Confirmation",
            "text_snippet": "You have unsaved changes in tasks.md. Do you want to save before closing?",
            "is_template": False,
            "has_useful_choice": False,
            "has_blank_button": False,
            "has_close_button": False,
            "close_button": {"exists": False, "selector": None, "text": None},
            "options": [
                ModalOption("Save", id="save-btn"),
                ModalOption("Don't Save", id="dont-save-btn"),
                ModalOption("Cancel", id="cancel-btn")
            ]
        }

        self.mock_inspector.execute_cdp_js.side_effect = [
            # 1. inspect_modals in Step 1
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_dialog": True,
                "has_modal": True,
                "dialogs": [confirm_modal],
                "modals": [confirm_modal],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            },
            # 2. JS_RESOLVE_MODALS in Step 2 (remaining: 1)
            {
                "dialogs_found": 1,
                "blank_template_clicked": False,
                "closed_buttons_clicked": 0,
                "remaining_dialogs": 1
            },
            # 3. post_info inspect_modals in Step 3
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_dialog": True,
                "has_modal": True,
                "dialogs": [confirm_modal],
                "modals": [confirm_modal],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            },
            # 4. dismiss_themes_sidebar in Step 4
            True,
            # 5. final_info inspect_modals in Step 5 (modal still present)
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_dialog": True,
                "has_modal": True,
                "dialogs": [confirm_modal],
                "modals": [confirm_modal],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            }
        ]

        res = self.arbiter.arbitrate_modals(prefer_blank_template=True)
        self.assertEqual(res.get("action_taken"), "held_for_required_confirmation")
        self.assertIn("held_for_required_confirmation", res.get("actions"))
        self.assertTrue(res.get("held_for_confirmation"))
        self.assertTrue(res.get("requires_confirmation"))
        self.assertEqual(res.get("remaining_dialogs"), 1)
        # CRITICAL: Verify Escape key was NOT dispatched
        self.mock_actuator.key_press.assert_not_called()

    def test_19_jev_modal_arbiter_graceful_fallback_on_error(self):
        """Verifies that Jev error cascades cleanly to heuristic without raising unhandled exceptions."""
        generic_modal = {
            "id": "generic-error-dialog",
            "className": "modal-dialog",
            "role": "dialog",
            "title": "Random Warning",
            "text_snippet": "Just an unexpected overlay",
            "is_template": False,
            "has_useful_choice": False,
            "has_blank_button": False,
            "has_close_button": True,
            "close_button": {"exists": True, "selector": "#warning-close-btn", "text": "Close"},
            "options": []
        }

        # Force Jev engine to raise an unhandled runtime error
        mock_jev = MagicMock()
        mock_jev.arbitrate_dialog.side_effect = RuntimeError("Jev neural service connection failed")
        self.arbiter.jev_engine = mock_jev

        self.mock_inspector.execute_cdp_js.side_effect = [
            # 1. inspect_modals in Step 1
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_dialog": True,
                "has_modal": True,
                "dialogs": [generic_modal],
                "modals": [generic_modal],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            },
            # 2. JS_RESOLVE_MODALS in Step 2 (remaining: 1)
            {
                "dialogs_found": 1,
                "blank_template_clicked": False,
                "closed_buttons_clicked": 0,
                "remaining_dialogs": 1
            },
            # 3. post_info inspect_modals in Step 3
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_dialog": True,
                "has_modal": True,
                "dialogs": [generic_modal],
                "modals": [generic_modal],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            },
            # 4. dismiss_js in Step 3 fallback click
            True,
            # 5. dismiss_themes_sidebar in Step 4
            True,
            # 6. final_info inspect_modals in Step 5 (cleared)
            {
                "dialog_count": 0,
                "modal_count": 0,
                "has_dialog": False,
                "has_modal": False,
                "dialogs": [],
                "modals": [],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": False
            }
        ]

        # Must execute cleanly without raising RuntimeError
        res = self.arbiter.arbitrate_modals(prefer_blank_template=True)
        self.assertTrue(res.get("ok"))
        self.assertIn("dismissed_noise_modal", res.get("actions"))
        self.assertEqual(res.get("remaining_dialogs"), 0)

    def test_20_closed_loop_verifier_forwards_jev_parameters(self):
        """ClosedLoopVerifier forwards use_jev and jev_engine to SemanticModalArbiter."""
        mock_engine = MagicMock()
        clv = ClosedLoopVerifier(
            mock=True,
            use_jev=True,
            jev_engine=mock_engine
        )
        self.assertTrue(clv.use_jev)
        self.assertEqual(clv.jev_engine, mock_engine)
        self.assertTrue(clv.arbiter.use_jev)
        self.assertEqual(clv.arbiter.jev_engine, mock_engine)


class TestClosedLoopVerifier(unittest.TestCase):
    """Unit test suite for ClosedLoopVerifier sensory gates and fallback cascades."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="antigravity_test_clv_")
        self.mock_inspector = MagicMock()
        self.mock_actuator = MagicMock()
        self.verifier = ClosedLoopVerifier(
            host="localhost",
            port=9222,
            artifact_dir=self.test_dir,
            cdp_inspector=self.mock_inspector,
            cdp_actuator=self.mock_actuator,
            mock=False
        )

    def tearDown(self):
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_06_capture_compositor_checkpoint_surface(self):
        """capture_compositor_checkpoint issues Page.captureScreenshot with fromSurface=True and saves JPEG."""
        self.mock_inspector.is_cdp_available.return_value = True

        import base64
        fake_png = base64.b64encode(b"FAKE_GPU_COMPOSITOR_FRAME_DATA").decode("ascii")
        self.mock_inspector.send_cdp_command.return_value = {"data": fake_png}

        res = self.verifier.capture_compositor_checkpoint(filename="gate_0_primed.jpg")
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("surface_captured"))
        self.assertTrue(os.path.exists(res["path"]))
        self.mock_inspector.send_cdp_command.assert_called_with(
            "Page.captureScreenshot",
            {"format": "jpeg", "quality": 90, "fromSurface": True},
            tab_id=None
        )

    def test_07_gate_0_primed_verification(self):
        """Gate 0: Primed resolves modals, asserts 0 dialogs, and saves gate_0_primed.jpg."""
        self.verifier.arbiter.resolve_modals = MagicMock(return_value={
            "ok": True,
            "unobstructed": True,
            "blank_template_selected": True,
            "remaining_dialogs": 0
        })

        self.verifier.capture_compositor_checkpoint = MagicMock(return_value={
            "ok": True,
            "path": os.path.join(self.test_dir, "gate_0_primed.jpg")
        })

        res = self.verifier.verify_gate_0_primed()
        self.assertEqual(res.get("gate"), 0)
        self.assertEqual(res.get("status"), "PASS")
        self.assertTrue(res.get("verified"))
        self.assertIn("gate_0_primed.jpg", res.get("checkpoint"))

    def test_08_tier_1_dom_svg_readback_success(self):
        """Tier 1: Readback from DOM SVG confirms expected slide text."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "count": 2,
            "texts": ["The Core Teachings of Buddha", "Four Noble Truths & Eightfold Path"],
            "joined": "The Core Teachings of Buddha Four Noble Truths & Eightfold Path"
        }

        res = self.verifier.verify_dom_text(
            expected_texts=["Teachings of Buddha", "Four Noble Truths"]
        )
        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("tier"), 1)
        self.assertEqual(res.get("tier_name"), "dom_svg_readback")
        self.assertEqual(len(res.get("missing_texts")), 0)

    @patch("src.perception.closed_loop_verifier.run_apple_vision_ocr")
    def test_09_tier_1_fail_cascade_to_tier_2_ocr(self, mock_ocr):
        """When Tier 1 fails (opaque canvas/SVG empty), Tier 2 OCR token match verifies content."""
        # Tier 1 returns empty
        self.mock_inspector.execute_cdp_js.return_value = {
            "count": 0,
            "texts": [],
            "joined": ""
        }

        # Mock checkpoint screenshot capture
        temp_img = os.path.join(self.test_dir, "test_tier2_frame.jpg")
        with open(temp_img, "wb") as f:
            f.write(b"SIMULATED_FRAME")

        self.verifier.capture_compositor_checkpoint = MagicMock(return_value={
            "ok": True,
            "path": temp_img
        })

        # Tier 2 OCR returns tokens
        mock_ocr.return_value = ["The Buddha", "Four Noble Truths", "Dukkha", "Eightfold Path"]

        res = self.verifier.verify_text_multi_tier(
            expected_texts=["Buddha", "Four Noble Truths", "Dukkha"]
        )

        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("tier"), 2)
        self.assertEqual(res.get("tier_name"), "visual_ocr")
        self.assertGreaterEqual(res.get("overlap_ratio", 0.0), 0.8)

    @patch("src.perception.closed_loop_verifier.run_apple_vision_ocr")
    def test_10_tier_1_and_2_fail_cascade_to_tier_3_thumbnail_delta(self, mock_ocr):
        """When Tier 1 and Tier 2 fail, Tier 3 Filmstrip thumbnail delta (>2.0%) confirms ink rendered."""
        # Tier 1 fails
        self.mock_inspector.execute_cdp_js.side_effect = [
            {"count": 0, "texts": [], "joined": ""},  # Tier 1 JS
            # Tier 3 JS
            {"exists": True, "element_count": 8, "has_text": False, "ink_delta": 18.5}
        ]

        # Mock frame
        temp_img = os.path.join(self.test_dir, "test_tier3_frame.jpg")
        with open(temp_img, "wb") as f:
            f.write(b"SIMULATED_FRAME")
        self.verifier.capture_compositor_checkpoint = MagicMock(return_value={
            "ok": True,
            "path": temp_img
        })

        # Tier 2 fails (empty OCR)
        mock_ocr.return_value = []

        res = self.verifier.verify_text_multi_tier(
            expected_texts=["Abstract Complex Diagram"]
        )

        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("tier"), 3)
        self.assertEqual(res.get("tier_name"), "thumbnail_delta")
        self.assertGreaterEqual(res.get("delta_pct", 0.0), 2.0)

    @patch("src.perception.closed_loop_verifier.run_apple_vision_ocr")
    def test_11_all_tiers_fail_truthful_reporting(self, mock_ocr):
        """When all tiers fail, truthful failure is reported with zero hallucination."""
        # Tier 1 fails
        self.mock_inspector.execute_cdp_js.side_effect = [
            {"count": 0, "texts": [], "joined": ""},  # Tier 1
            {"exists": True, "element_count": 0, "has_text": False, "ink_delta": 0.0}  # Tier 3
        ]

        temp_img = os.path.join(self.test_dir, "test_fail_frame.jpg")
        with open(temp_img, "wb") as f:
            f.write(b"BLANK_FRAME")
        self.verifier.capture_compositor_checkpoint = MagicMock(return_value={
            "ok": True,
            "path": temp_img
        })

        # Tier 2 fails
        mock_ocr.return_value = []

        res = self.verifier.verify_text_multi_tier(
            expected_texts=["NonExistentTitle"]
        )

        self.assertFalse(res.get("verified"))
        self.assertIsNone(res.get("tier"))
        self.assertIn("All 3 verification tiers failed", res.get("reason", ""))

    def test_12_add_slide_ctrl_m_increment(self):
        """add_slide_and_verify dispatches Ctrl+M (modifiers: 2) and asserts thumbnail count increment."""
        # Return slide count 1 before Ctrl+M, then count 2 after
        self.mock_inspector.execute_cdp_js.side_effect = [1, 2]

        res = self.verifier.add_slide_and_verify(timeout=1.0)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("initial_count"), 1)
        self.assertEqual(res.get("new_count"), 2)
        self.assertEqual(res.get("method"), "ctrl_m")
        self.mock_actuator.key_press.assert_called_with("m", modifiers=2)

    def test_13_add_slide_fallback_to_toolbar_button(self):
        """When Ctrl+M does not increment count, falls back to toolbar '+' button click."""
        # 1. initial count = 1
        # 2. post Ctrl+M poll 1 = 1
        # 3. post Ctrl+M poll 2 = 1 (timeout)
        # 4. click toolbar button script = True
        # 5. post-click poll = 2 (incremented!)
        self.mock_inspector.execute_cdp_js.side_effect = [
            1, 1, 1, True, 2
        ]

        res = self.verifier.add_slide_and_verify(timeout=0.3)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("new_count"), 2)
        self.assertEqual(res.get("method"), "toolbar_plus_button")

    def test_14_gates_1_2_3_execution(self):
        """Verifies execution of Gate 1, Gate 2, and Gate 3."""
        # Gate 1
        self.verifier.verify_text_multi_tier = MagicMock(return_value={"verified": True, "tier": 1})
        self.verifier.capture_compositor_checkpoint = MagicMock(return_value={"ok": True, "path": "g1.jpg"})
        g1 = self.verifier.verify_gate_1_slide_1(expected_texts=["Slide 1 Title"])
        self.assertEqual(g1.get("gate"), 1)
        self.assertEqual(g1.get("status"), "PASS")

        # Gate 2 (slide count 2)
        self.verifier.get_slide_count = MagicMock(return_value=2)
        g2 = self.verifier.verify_gate_2_slide_2(expected_texts=["Slide 2 Content"])
        self.assertEqual(g2.get("gate"), 2)
        self.assertEqual(g2.get("status"), "PASS")
        self.assertTrue(g2.get("slide_count_verified"))

        # Gate 3 (slide count 3)
        self.verifier.get_slide_count = MagicMock(return_value=3)
        g3 = self.verifier.verify_gate_3_slide_3(expected_texts=["Slide 3 Content"])
        self.assertEqual(g3.get("gate"), 3)
        self.assertEqual(g3.get("status"), "PASS")
        self.assertTrue(g3.get("slide_count_verified"))

    def test_15_execute_gate_dispatcher(self):
        """execute_gate dispatches correctly to gates 0, 1, 2, 3 and raises ValueError on invalid gate."""
        self.verifier.verify_gate_0_primed = MagicMock(return_value={"gate": 0})
        self.verifier.verify_gate_1_slide_1 = MagicMock(return_value={"gate": 1})
        self.verifier.verify_gate_2_slide_2 = MagicMock(return_value={"gate": 2})
        self.verifier.verify_gate_3_slide_3 = MagicMock(return_value={"gate": 3})

        self.assertEqual(self.verifier.execute_gate(0)["gate"], 0)
        self.assertEqual(self.verifier.execute_gate(1)["gate"], 1)
        self.assertEqual(self.verifier.execute_gate(2)["gate"], 2)
        self.assertEqual(self.verifier.execute_gate(3)["gate"], 3)

        with self.assertRaises(ValueError):
            self.verifier.execute_gate(99)

    def test_16_utility_functions(self):
        """Tests tokenization and overlap computation helpers."""
        self.assertEqual(tokenize_text("Hello, World! 123"), ["hello", "world", "123"])
        self.assertEqual(compute_token_overlap(["Buddha", "Dukkha"], ["The Buddha said Dukkha exists"]), 1.0)
        self.assertEqual(compute_token_overlap(["Buddha", "Zen"], ["The Buddha said hello"]), 0.5)


if __name__ == "__main__":
    unittest.main()
