#!/usr/bin/env python3
"""
🧪 Test Suite: DOM-First SVG Text Verification, Caret Introspection, and Modal Inspection
Antigravity-OS Perception Subsystem Unit Tests

Comprehensive unit tests for:
  1. verify_text_in_dom:
     - SVG text & tspan introspection
     - Caret / active selection introspection (window.getSelection().toString())
     - Contenteditable & input/textarea introspection
     - Sub-2ms latency target invariant
     - Zero hallucination on missing text
     - Flexible argument handling
     - Module-level function convenience helper
     - verify_dom_text backward compatibility
  2. inspect_modals:
     - Structured modal context (title, is_template, options, close_button, has_useful_choice)
     - Template picker vs noise overlay differentiation
     - ModalOption and ModalCloseButton ergonomic access
     - Zero-dialog edge cases
     - Module-level inspect_modals helper
  3. arbitrate_modals (Context-Aware Modal Arbitration):
     - Goal-advancing template interaction (5% rule)
     - Noise overlay dismissal (95% rule)
     - Canvas unobstructed assertion
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

# Ensure project root is on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.perception.closed_loop_verifier import (
    SemanticModalArbiter,
    ClosedLoopVerifier,
    ModalOption,
    ModalCloseButton,
    verify_text_in_dom,
    inspect_modals
)


class TestDOMTextIntrospection(unittest.TestCase):
    """Unit tests for DOM-first text verification, caret introspection, and latency invariants."""

    def setUp(self):
        self.mock_inspector = MagicMock()
        self.mock_actuator = MagicMock()
        self.verifier = ClosedLoopVerifier(
            host="localhost",
            port=9222,
            cdp_inspector=self.mock_inspector,
            cdp_actuator=self.mock_actuator,
            mock=False
        )

    def test_01_svg_text_and_tspan_introspection(self):
        """verify_text_in_dom finds text rendered in SVG text and tspan elements."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "svg_texts": [
                "Antigravity OS Architecture",
                "Sensory-Gated Closed Loop Execution"
            ],
            "editable_texts": [],
            "input_texts": [],
            "selection": "",
            "all_texts": [
                "Antigravity OS Architecture",
                "Sensory-Gated Closed Loop Execution"
            ],
            "joined": "Antigravity OS Architecture Sensory-Gated Closed Loop Execution",
            "elapsed_ms": 0.45
        }

        res = self.verifier.verify_text_in_dom(
            expected_texts=["Antigravity OS Architecture", "Closed Loop Execution"]
        )

        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("tier"), 1)
        self.assertEqual(res.get("tier_name"), "dom_svg_caret_readback")
        self.assertEqual(len(res.get("found_texts")), 2)
        self.assertEqual(len(res.get("missing_texts")), 0)
        self.assertIn("Antigravity OS Architecture", res.get("svg_texts"))
        self.assertLess(res.get("elapsed_ms"), 2.0)

    def test_02_caret_selection_introspection(self):
        """verify_text_in_dom inspects active caret selection via window.getSelection().toString()."""
        # When SVG has not yet rendered or text is in an active cursor selection
        self.mock_inspector.execute_cdp_js.return_value = {
            "svg_texts": [],
            "editable_texts": [],
            "input_texts": [],
            "selection": "Selected Active Text In Caret",
            "caret_selection": "Selected Active Text In Caret",
            "all_texts": ["Selected Active Text In Caret"],
            "joined": "Selected Active Text In Caret",
            "elapsed_ms": 0.32
        }

        res = self.verifier.verify_text_in_dom(
            expected_texts=["Selected Active Text"]
        )

        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("caret_selection"), "Selected Active Text In Caret")
        self.assertEqual(res.get("selection"), "Selected Active Text In Caret")
        self.assertIn("Selected Active Text", res.get("found_texts"))
        self.assertEqual(len(res.get("missing_texts")), 0)
        self.assertLess(res.get("elapsed_ms"), 2.0)

    def test_03_contenteditable_and_inputs_introspection(self):
        """verify_text_in_dom extracts content from contenteditable and input/textarea elements."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "svg_texts": [],
            "editable_texts": ["Title Heading in Contenteditable"],
            "input_texts": ["Subtitle in Slide Input"],
            "selection": "",
            "all_texts": [
                "Title Heading in Contenteditable",
                "Subtitle in Slide Input"
            ],
            "joined": "Title Heading in Contenteditable Subtitle in Slide Input",
            "elapsed_ms": 0.58
        }

        res = self.verifier.verify_text_in_dom(
            expected_texts=["Title Heading", "Subtitle in Slide"]
        )

        self.assertTrue(res.get("verified"))
        self.assertIn("Title Heading in Contenteditable", res.get("editable_texts"))
        self.assertIn("Subtitle in Slide Input", res.get("input_texts"))
        self.assertEqual(len(res.get("found_texts")), 2)
        self.assertLess(res.get("elapsed_ms"), 2.0)

    def test_04_latency_under_2ms_invariant(self):
        """verify_text_in_dom satisfies the <2ms execution latency invariant."""
        # Simulated fast CDP response
        self.mock_inspector.execute_cdp_js.return_value = {
            "svg_texts": ["Fast Probe Text"],
            "editable_texts": [],
            "input_texts": [],
            "selection": "",
            "all_texts": ["Fast Probe Text"],
            "joined": "Fast Probe Text",
            "elapsed_ms": 0.25
        }

        res = self.verifier.verify_text_in_dom(expected_texts=["Fast Probe Text"])
        self.assertTrue(res.get("verified"))
        self.assertLess(res.get("elapsed_ms"), 2.0)

        # In mock mode, also satisfies invariant
        mock_verifier = ClosedLoopVerifier(mock=True)
        mock_res = mock_verifier.verify_text_in_dom(expected_texts=["Mock Text"])
        self.assertTrue(mock_res.get("verified"))
        self.assertLess(mock_res.get("elapsed_ms"), 2.0)

    def test_05_missing_text_zero_hallucination(self):
        """verify_text_in_dom truthfully reports missing text when not present in DOM."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "svg_texts": ["Existing Title Only"],
            "editable_texts": [],
            "input_texts": [],
            "selection": "",
            "all_texts": ["Existing Title Only"],
            "joined": "Existing Title Only",
            "elapsed_ms": 0.40
        }

        res = self.verifier.verify_text_in_dom(
            expected_texts=["Existing Title Only", "NonExistent Subtitle"]
        )

        self.assertFalse(res.get("verified"))
        self.assertIn("Existing Title Only", res.get("found_texts"))
        self.assertIn("NonExistent Subtitle", res.get("missing_texts"))

    def test_06_flexible_argument_handling(self):
        """verify_text_in_dom cleanly handles various calling conventions."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "svg_texts": ["Hello World"],
            "all_texts": ["Hello World"],
            "joined": "Hello World",
            "elapsed_ms": 0.30
        }

        # Case A: tab_id as first argument, expected_texts as second argument
        res1 = self.verifier.verify_text_in_dom("tab-12345", ["Hello"])
        self.assertTrue(res1.get("verified"))

        # Case B: expected_texts passed as first positional argument
        res2 = self.verifier.verify_text_in_dom(["Hello"])
        self.assertTrue(res2.get("verified"))

        # Case C: expected_texts passed as keyword
        res3 = self.verifier.verify_text_in_dom(expected_texts="World")
        self.assertTrue(res3.get("verified"))

    def test_07_module_level_verify_text_in_dom(self):
        """verify_text_in_dom module-level function executes correctly."""
        with patch.object(ClosedLoopVerifier, "verify_text_in_dom", return_value={"verified": True, "elapsed_ms": 0.5}) as mock_method:
            res = verify_text_in_dom("tab-abc", ["Sample Text"])
            self.assertTrue(res.get("verified"))
            mock_method.assert_called_once()

    def test_08_verify_dom_text_backward_compatibility(self):
        """verify_dom_text delegates to verify_text_in_dom and preserves tier_name: dom_svg_readback."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "count": 1,
            "texts": ["Legacy Heading"],
            "joined": "Legacy Heading",
            "elapsed_ms": 0.40
        }

        res = self.verifier.verify_dom_text(expected_texts=["Legacy Heading"])
        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("tier"), 1)
        self.assertEqual(res.get("tier_name"), "dom_svg_readback")
        self.assertIn("Legacy Heading", res.get("found_texts"))


class TestSemanticModalInspection(unittest.TestCase):
    """Unit tests for structured modal inspection, option ergonomics, and close button handling."""

    def setUp(self):
        self.mock_inspector = MagicMock()
        self.mock_actuator = MagicMock()
        self.arbiter = SemanticModalArbiter(
            cdp_inspector=self.mock_inspector,
            cdp_actuator=self.mock_actuator,
            mock=False
        )

    def test_09_inspect_modals_structured_template_picker(self):
        """inspect_modals extracts structured context from a template picker dialog."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialog_count": 1,
            "modal_count": 1,
            "has_dialog": True,
            "has_modal": True,
            "modals": [
                {
                    "id": "insertabletemplates-dialog-notforstyling",
                    "className": "modal-dialog punch-start-page-dialog",
                    "role": "dialog",
                    "title": "Choose a template",
                    "is_template": True,
                    "options": [
                        {
                            "text": "Blank presentation",
                            "id": "button-21",
                            "is_blank": True,
                            "selector": "#button-21"
                        },
                        {
                            "text": "Photo Album",
                            "id": "button-22",
                            "is_blank": False,
                            "selector": "#button-22"
                        }
                    ],
                    "close_button": {
                        "exists": True,
                        "selector": ".modal-dialog-title-close",
                        "text": "Close"
                    },
                    "has_useful_choice": True,
                    "has_blank_button": True,
                    "has_close_button": True
                }
            ],
            "has_useful_choice": True,
            "has_theme_sidebar": False
        }

        info = self.arbiter.inspect_modals()
        self.assertTrue(info.get("has_modal"))
        self.assertEqual(info.get("modal_count"), 1)
        self.assertTrue(info.get("has_useful_choice"))

        modal = info["modals"][0]
        self.assertEqual(modal["title"], "Choose a template")
        self.assertTrue(modal["is_template"])
        self.assertTrue(modal["has_useful_choice"])

        # Ergonomic option checks
        self.assertIn("Blank presentation", modal["options"])
        self.assertTrue(modal["options"][0]["is_blank"])
        self.assertEqual(modal["options"][0].id, "button-21")
        self.assertEqual(modal["options"][0].selector, "#button-21")

        # Close button checks
        self.assertTrue(bool(modal["close_button"]))
        self.assertEqual(modal["close_button"]["selector"], ".modal-dialog-title-close")
        self.assertEqual(modal["close_button"]["text"], "Close")

    def test_10_inspect_modals_noise_overlay(self):
        """inspect_modals detects noise overlays (promotions, banners) without useful choices."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialog_count": 1,
            "modal_count": 1,
            "has_dialog": True,
            "has_modal": True,
            "modals": [
                {
                    "id": "promo-dialog-feature-announcement",
                    "className": "modal-dialog",
                    "role": "dialog",
                    "title": "What's new in Google Slides",
                    "is_template": False,
                    "options": [],
                    "close_button": {
                        "exists": True,
                        "selector": "[aria-label='Close']",
                        "text": "Close"
                    },
                    "has_useful_choice": False,
                    "has_blank_button": False,
                    "has_close_button": True
                }
            ],
            "has_useful_choice": False,
            "has_theme_sidebar": True
        }

        info = self.arbiter.inspect_modals()
        self.assertTrue(info.get("has_modal"))
        self.assertFalse(info.get("has_useful_choice"))
        self.assertTrue(info.get("has_theme_sidebar"))

        modal = info["modals"][0]
        self.assertEqual(modal["title"], "What's new in Google Slides")
        self.assertFalse(modal["is_template"])
        self.assertFalse(modal["has_useful_choice"])
        self.assertTrue(bool(modal["close_button"]))

    def test_11_modal_option_and_close_button_types(self):
        """ModalOption and ModalCloseButton exhibit expected behavioral semantics."""
        # ModalOption behaves as str, dict, and object
        opt = ModalOption("Blank slide", id="button-21", is_blank=True, selector="#button-21")
        self.assertEqual(opt, "Blank slide")
        self.assertIn("Blank", opt)
        self.assertTrue(opt.get("is_blank"))
        self.assertTrue(opt["is_blank"])
        self.assertEqual(opt.id, "button-21")
        self.assertEqual(opt.selector, "#button-21")

        # ModalCloseButton truthiness depends on 'exists'
        cb_present = ModalCloseButton(exists=True, selector=".close-btn", text="Close")
        self.assertTrue(bool(cb_present))
        self.assertEqual(cb_present["selector"], ".close-btn")

        cb_absent = ModalCloseButton(exists=False, selector=None, text=None)
        self.assertFalse(bool(cb_absent))

    def test_12_inspect_modals_when_empty(self):
        """inspect_modals returns zero counts and false flags when no dialogs exist."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialog_count": 0,
            "modal_count": 0,
            "has_dialog": False,
            "has_modal": False,
            "dialogs": [],
            "modals": [],
            "has_useful_choice": False,
            "has_theme_sidebar": False
        }

        info = self.arbiter.inspect_modals()
        self.assertFalse(info["has_modal"])
        self.assertFalse(info["has_dialog"])
        self.assertEqual(info["modal_count"], 0)
        self.assertFalse(info["has_useful_choice"])

    def test_13_module_level_inspect_modals(self):
        """inspect_modals module-level function delegates correctly."""
        with patch.object(SemanticModalArbiter, "inspect_modals", return_value={"modal_count": 0, "has_modal": False}) as mock_method:
            res = inspect_modals("tab-xyz")
            self.assertFalse(res.get("has_modal"))
            mock_method.assert_called_once()


class TestContextAwareModalArbitration(unittest.TestCase):
    """Unit tests for goal-advancing modal arbitration vs noise dismissal."""

    def setUp(self):
        self.mock_inspector = MagicMock()
        self.mock_actuator = MagicMock()
        self.arbiter = SemanticModalArbiter(
            cdp_inspector=self.mock_inspector,
            cdp_actuator=self.mock_actuator,
            mock=False
        )

    def test_14_arbitrate_advances_goal_on_template_picker(self):
        """arbitrate_modals selects Blank presentation on template picker to advance goal."""
        # 1. Initial inspect_modals returns template picker
        # 2. JS_RESOLVE_MODALS clicks blank template
        # 3. Post-resolve inspect_modals confirms 0 dialogs remain
        # 4. dismiss_themes_sidebar returns True
        # 5. Final inspect_modals confirms unobstructed
        self.mock_inspector.execute_cdp_js.side_effect = [
            # 1. inspect_modals
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_modal": True,
                "modals": [
                    {
                        "id": "insertabletemplates-dialog-notforstyling",
                        "title": "Choose a template",
                        "is_template": True,
                        "options": [{"text": "Blank presentation", "is_blank": True}],
                        "has_useful_choice": True,
                        "close_button": {"exists": True}
                    }
                ]
            },
            # 2. JS_RESOLVE_MODALS
            {
                "dialogs_found": 1,
                "blank_template_clicked": True,
                "closed_buttons_clicked": 0,
                "remaining_dialogs": 0
            },
            # 3. Post-resolve inspect_modals
            {"modal_count": 0, "modals": []},
            # 4. dismiss_themes_sidebar
            True,
            # 5. Final inspect_modals
            {"modal_count": 0, "modals": []}
        ]

        res = self.arbiter.arbitrate_modals(prefer_blank_template=True)
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("unobstructed"))
        self.assertTrue(res.get("blank_template_selected"))
        self.assertGreaterEqual(res.get("useful_modals_interacted"), 1)
        self.assertEqual(res.get("remaining_dialogs"), 0)

    def test_15_arbitrate_dismisses_noise_overlay(self):
        """arbitrate_modals dismisses noise overlay without goal-advancing choice."""
        self.mock_inspector.execute_cdp_js.side_effect = [
            # 1. inspect_modals
            {
                "dialog_count": 1,
                "modal_count": 1,
                "has_modal": True,
                "modals": [
                    {
                        "id": "cookie-consent-dialog",
                        "title": "We value your privacy",
                        "is_template": False,
                        "options": [],
                        "has_useful_choice": False,
                        "close_button": {"exists": True, "selector": ".cookie-close-btn"}
                    }
                ]
            },
            # 2. JS_RESOLVE_MODALS (clicks close button)
            {
                "dialogs_found": 1,
                "blank_template_clicked": False,
                "closed_buttons_clicked": 1,
                "remaining_dialogs": 0
            },
            # 3. Post-resolve inspect_modals
            {"modal_count": 0, "modals": []},
            # 4. dismiss_themes_sidebar
            True,
            # 5. Final inspect_modals
            {"modal_count": 0, "modals": []}
        ]

        res = self.arbiter.arbitrate_modals(prefer_blank_template=True)
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("unobstructed"))
        self.assertFalse(res.get("blank_template_selected"))
        self.assertGreaterEqual(res.get("noise_modals_dismissed"), 1)
        self.assertEqual(res.get("remaining_dialogs"), 0)

    def test_16_mock_arbitrate_modals(self):
        """In mock mode, arbitrate_modals returns clean simulated success."""
        mock_arbiter = SemanticModalArbiter(mock=True)
        res = mock_arbiter.arbitrate_modals(prefer_blank_template=True)
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("unobstructed"))
        self.assertTrue(res.get("blank_template_selected"))
        self.assertEqual(res.get("remaining_dialogs"), 0)

    def test_17_inspect_modals_gemini_sidebar_detection(self):
        """inspect_modals detects Google Workspace Gemini sidebar panel."""
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialog_count": 0,
            "modal_count": 0,
            "has_dialog": False,
            "has_modal": False,
            "dialogs": [],
            "modals": [],
            "has_useful_choice": False,
            "has_theme_sidebar": False,
            "has_gemini_sidebar": True
        }

        info = self.arbiter.inspect_modals()
        self.assertTrue(info.get("has_gemini_sidebar"), "Must report has_gemini_sidebar: True")
        self.assertFalse(info.get("has_dialog"))
        self.assertFalse(self.arbiter.is_canvas_unobstructed(), "Canvas must be obstructed when Gemini sidebar is open")

    def test_18_arbitrate_modals_dismisses_gemini_sidebar(self):
        """arbitrate_modals automatically dismisses Gemini sidebar to restore full 16:9 canvas."""
        self.mock_inspector.execute_cdp_js.side_effect = [
            # 1. inspect_modals: Gemini sidebar detected
            {
                "dialog_count": 0,
                "modal_count": 0,
                "has_dialog": False,
                "has_modal": False,
                "dialogs": [],
                "modals": [],
                "has_useful_choice": False,
                "has_theme_sidebar": False,
                "has_gemini_sidebar": True
            },
            # 2. JS_RESOLVE_MODALS: dismisses Gemini sidebar
            {
                "dialogs_found": 0,
                "action_taken": "none",
                "blank_template_clicked": False,
                "closed_buttons_clicked": 0,
                "themes_sidebar_closed": False,
                "gemini_sidebar_closed": True,
                "remaining_dialogs": 0
            },
            # 3. Post-resolve inspect_modals: cleared
            {"dialog_count": 0, "modal_count": 0, "has_dialog": False, "has_theme_sidebar": False, "has_gemini_sidebar": False},
            # 4. dismiss_themes_sidebar
            False,
            # 5. Final inspect_modals: clear
            {"dialog_count": 0, "modal_count": 0, "has_dialog": False, "has_theme_sidebar": False, "has_gemini_sidebar": False}
        ]

        res = self.arbiter.arbitrate_modals(prefer_blank_template=True)
        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("unobstructed"))
        self.assertIn("dismissed_gemini_sidebar", res.get("actions", []))
        self.assertTrue(res.get("gemini_sidebar_closed"))

    def test_19_dismiss_gemini_sidebar_via_close_button_and_escape(self):
        """dismiss_gemini_sidebar clicks close button or falls back to Escape hotkey."""
        # Case A: Close button click via JS succeeds
        self.mock_inspector.execute_cdp_js.return_value = True
        success = self.arbiter.dismiss_gemini_sidebar()
        self.assertTrue(success)

        # Case B: Close button fails, fallback to Escape key
        self.mock_inspector.execute_cdp_js.return_value = False
        fallback_success = self.arbiter.dismiss_gemini_sidebar()
        self.assertTrue(fallback_success)
        self.mock_actuator.key_press.assert_called_with("Escape")

        # Also verify ClosedLoopVerifier delegation
        verifier = ClosedLoopVerifier(cdp_inspector=self.mock_inspector, cdp_actuator=self.mock_actuator, mock=False)
        self.mock_inspector.execute_cdp_js.return_value = True
        self.assertTrue(verifier.dismiss_gemini_sidebar())

    def test_20_is_canvas_unobstructed_detects_gemini_sidebar(self):
        """is_canvas_unobstructed returns False when Gemini sidebar is open and True when dismissed."""
        # Obstructed by Gemini sidebar
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialog_count": 0,
            "has_dialog": False,
            "has_theme_sidebar": False,
            "has_gemini_sidebar": True
        }
        self.assertFalse(self.arbiter.is_canvas_unobstructed())

        # Unobstructed
        self.mock_inspector.execute_cdp_js.return_value = {
            "dialog_count": 0,
            "has_dialog": False,
            "has_theme_sidebar": False,
            "has_gemini_sidebar": False
        }
        self.assertTrue(self.arbiter.is_canvas_unobstructed())


if __name__ == "__main__":
    unittest.main()
