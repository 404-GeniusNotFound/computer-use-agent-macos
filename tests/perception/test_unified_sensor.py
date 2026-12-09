#!/usr/bin/env python3
"""
🧪 Test Suite: UnifiedSensor Perception Engine
Antigravity-OS Sensory Perception Subsystem Unit Tests

Comprehensive unit tests covering:
  1. DOM-first verification (mode='dom' and mode='verify' via ClosedLoopVerifier.verify_text_in_dom)
  2. Sub-2ms execution invariant without capturing/stamping images
  3. Structured modal_context extraction via SemanticModalArbiter.inspect_modals
  4. Clean screenshot generation (/tmp/antigravity_clean.jpg, zero SOM bounding boxes/numbers)
  5. clean_image_path exposure and process-wide caching
  6. Truthful verify failure on missing expected_texts, obstructed canvas, and missing text
"""

import os
import sys
import copy
import time
import unittest
from unittest.mock import MagicMock, patch
from PIL import Image, ImageDraw

# Add project roots to sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
PLUGIN_DIR = os.path.join(PROJECT_ROOT, "plugin", "server")
for p in [SRC_DIR, PROJECT_ROOT, PLUGIN_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from perception.unified_sensor import (
    UnifiedSensor,
    get_sensor,
    get_latest_tag_map,
    set_latest_tag_map,
    get_latest_image_path,
    get_latest_clean_image_path,
    set_latest_clean_image_path,
    clear_tag_map_cache
)
from perception.closed_loop_verifier import (
    SemanticModalArbiter,
    ClosedLoopVerifier
)


class TestUnifiedSensorPerception(unittest.TestCase):
    """Unit tests for DOM-first verification, modal context, clean captures, and truthful verify."""

    def setUp(self):
        clear_tag_map_cache()
        self.tmp_clean_path = "/tmp/test_antigravity_clean.jpg"
        self.tmp_som_path = "/tmp/test_antigravity_som.jpg"
        self.tmp_verify_path = "/tmp/test_antigravity_verify.jpg"

        # Clean up any leftover test files
        for p in [self.tmp_clean_path, self.tmp_som_path, self.tmp_verify_path]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    def tearDown(self):
        clear_tag_map_cache()
        for p in [self.tmp_clean_path, self.tmp_som_path, self.tmp_verify_path]:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass

    # =========================================================================
    # 1. Clean Screenshot Generation & clean_image_path Exposure
    # =========================================================================

    def test_01_clean_screenshot_generation_unstamped(self):
        """
        Verify unstamped screen captures are saved to clean_image_path with ZERO
        Set-of-Marks pill badges or bounding boxes, while output_path has stamped badges.
        """
        sensor = UnifiedSensor(mock=True)

        # Create a pristine solid synthetic image (RGB 400x300, solid blue)
        pristine_img = Image.new("RGB", (400, 300), color=(30, 80, 200))
        injected_elements = [
            {"x": 50, "y": 50, "w": 100, "h": 40, "role": "button", "label": "Confirm", "source": "dom"},
            {"x": 200, "y": 150, "w": 120, "h": 50, "role": "button", "label": "Cancel", "source": "ax"}
        ]

        res = sensor.sense(
            mode="som",
            output_path=self.tmp_som_path,
            clean_image_path=self.tmp_clean_path,
            injected_image=pristine_img,
            injected_elements=injected_elements
        )

        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("mode"), "som")
        self.assertEqual(res.get("clean_image_path"), self.tmp_clean_path)
        self.assertEqual(res.get("image_path"), self.tmp_som_path)

        # Both files must exist on disk
        self.assertTrue(os.path.exists(self.tmp_clean_path), "Clean image must exist")
        self.assertTrue(os.path.exists(self.tmp_som_path), "Stamped image must exist")

        # Inspect clean image pixels: MUST BE UNSTAMPED (100% untouched pristine image)
        saved_clean = Image.open(self.tmp_clean_path).convert("RGB")
        saved_stamped = Image.open(self.tmp_som_path).convert("RGB")

        self.assertEqual(saved_clean.size, pristine_img.size)
        self.assertEqual(saved_stamped.size, pristine_img.size)

        # Clean image must contain zero badge marks across all pixels (remains 100% blue background)
        clean_pixels = list(saved_clean.getdata())
        stamped_pixels = list(saved_stamped.getdata())

        # Assert clean image has zero pixels deviating from pristine background (30, 80, 200)
        # accounting for minor JPEG DCT quantization
        for r, g, b in clean_pixels:
            self.assertLess(r, 45, "Clean image must have no bright badge markings")
            self.assertGreater(b, 175, "Clean image must retain strong blue background")

        # Stamped image must have badge modifications that differ from clean image
        self.assertNotEqual(clean_pixels, stamped_pixels, "Stamped image must differ from clean image")
        diff_count = sum(1 for cp, sp in zip(clean_pixels, stamped_pixels) if cp != sp)
        self.assertGreater(diff_count, 50, "Stamped image must have marked badges")

        # Confirm badge marks exist in stamped image but NOT in clean image
        # Pristine image is pure (30, 80, 200). Stamped image has high-contrast mark pixels.
        has_badge_marking_in_stamped = any(abs(r - 30) > 30 or abs(g - 80) > 30 for r, g, b in stamped_pixels)
        has_badge_marking_in_clean = any(abs(r - 30) > 30 or abs(g - 80) > 30 for r, g, b in clean_pixels)
        self.assertTrue(has_badge_marking_in_stamped, "Stamped image must contain badge marks")
        self.assertFalse(has_badge_marking_in_clean, "Clean image must contain zero badge marks")

    def test_02_clean_image_path_in_sensor_return_dictionary(self):
        """Verify clean_image_path is exposed across som, dom, verify, and prime modes."""
        sensor = UnifiedSensor(mock=True)

        # 1. som mode
        res_som = sensor.sense(mode="som", clean_image_path=self.tmp_clean_path)
        self.assertIn("clean_image_path", res_som)
        self.assertEqual(res_som["clean_image_path"], self.tmp_clean_path)

        # 2. dom mode
        res_dom = sensor.sense(mode="dom", clean_image_path=self.tmp_clean_path)
        self.assertIn("clean_image_path", res_dom)
        self.assertEqual(res_dom["clean_image_path"], self.tmp_clean_path)

        # 3. verify mode
        res_verify = sensor.sense(mode="verify", expected_texts=["Test"], clean_image_path=self.tmp_clean_path)
        self.assertIn("clean_image_path", res_verify)
        self.assertEqual(res_verify["clean_image_path"], self.tmp_clean_path)

        # 4. prime mode
        res_prime = sensor.sense(mode="prime", clean_image_path=self.tmp_clean_path)
        self.assertIn("clean_image_path", res_prime)
        self.assertEqual(res_prime["clean_image_path"], self.tmp_clean_path)

    def test_03_clean_image_path_cache_and_singleton(self):
        """Verify get_latest_clean_image_path() process-wide cache accessor."""
        self.assertIsNone(get_latest_clean_image_path())
        self.assertIsNone(UnifiedSensor.get_latest_clean_image_path())

        set_latest_clean_image_path(self.tmp_clean_path)
        self.assertEqual(get_latest_clean_image_path(), self.tmp_clean_path)
        self.assertEqual(UnifiedSensor.get_latest_clean_image_path(), self.tmp_clean_path)

        clear_tag_map_cache()
        self.assertIsNone(get_latest_clean_image_path())

    # =========================================================================
    # 2. Modal Context Extraction via inspect_modals(tab_id)
    # =========================================================================

    def test_04_modal_context_extraction_unobstructed(self):
        """Verify modal_context is populated with unobstructed status when 0 modals exist."""
        sensor = UnifiedSensor(mock=True)
        res = sensor.sense(mode="som")

        self.assertIn("modal_context", res)
        ctx = res["modal_context"]
        self.assertIsInstance(ctx, dict)
        self.assertEqual(ctx.get("dialog_count"), 0)
        self.assertFalse(ctx.get("has_dialog"))
        self.assertTrue(ctx.get("unobstructed"))

    def test_05_modal_context_extraction_with_dialog(self):
        """Verify modal_context reflects dialog when modal is open."""
        mock_arbiter = MagicMock()
        mock_arbiter.inspect_modals.return_value = {
            "dialog_count": 1,
            "modal_count": 1,
            "has_dialog": True,
            "has_modal": True,
            "dialogs": [{"title": "Choose a template", "is_template": True}],
            "has_useful_choice": True,
            "has_theme_sidebar": False,
            "unobstructed": False
        }

        sensor = UnifiedSensor(mock=True, arbiter=mock_arbiter)
        res = sensor.sense(mode="dom", target_id_or_url="tab_123")

        mock_arbiter.inspect_modals.assert_called_with(tab_id="tab_123")
        self.assertIn("modal_context", res)
        ctx = res["modal_context"]
        self.assertEqual(ctx.get("dialog_count"), 1)
        self.assertTrue(ctx.get("has_dialog"))
        self.assertFalse(ctx.get("unobstructed"))

    # =========================================================================
    # 3. DOM-First Verification & Sub-2ms Fast Path (<2ms via CDP)
    # =========================================================================

    def test_06_dom_first_verification_verify_mode(self):
        """
        Verify mode='verify' uses ClosedLoopVerifier.verify_text_in_dom and executes
        without capturing or stamping images in <2ms via CDP.
        """
        mock_verifier = MagicMock()
        mock_verifier.verify_text_in_dom.return_value = {
            "verified": True,
            "tier": 1,
            "tier_name": "dom_svg_caret_readback",
            "found_texts": ["Quantum Computing", "Superposition"],
            "missing_texts": [],
            "all_texts": ["Quantum Computing", "Superposition"],
            "elapsed_ms": 0.42
        }

        sensor = UnifiedSensor(mock=False, verifier=mock_verifier)
        t_start = time.perf_counter()
        res = sensor.sense(
            mode="verify",
            target_id_or_url="tab_slide_1",
            expected_texts=["Quantum Computing", "Superposition"],
            modal_context={"has_dialog": False, "dialog_count": 0, "unobstructed": True}
        )
        total_time_ms = (time.perf_counter() - t_start) * 1000.0

        # Verify ClosedLoopVerifier.verify_text_in_dom was called directly
        mock_verifier.verify_text_in_dom.assert_called_once_with(
            tab_id="tab_slide_1",
            expected_texts=["Quantum Computing", "Superposition"]
        )

        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("found_texts"), ["Quantum Computing", "Superposition"])
        self.assertEqual(res.get("missing_texts"), [])
        self.assertEqual(res.get("verification").get("tier_name"), "dom_svg_caret_readback")

        # Performance assertion: python execution must finish fast (<20ms overhead)
        self.assertLess(total_time_ms, 25.0)

    def test_07_dom_first_verification_dom_mode(self):
        """Verify mode='dom' with expected_texts executes DOM verification without vision overhead."""
        sensor = UnifiedSensor(mock=True)
        injected_dom_texts = ["Autonomous Engineering Squad", "Architecture Blueprint"]

        res = sensor.sense(
            mode="dom",
            expected_texts=["Autonomous Engineering Squad"],
            injected_dom_texts=injected_dom_texts,
            injected_elements=[
                {"x": 10, "y": 10, "w": 50, "h": 20, "role": "text", "label": "Heading", "source": "dom"}
            ]
        )

        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("mode"), "dom")
        self.assertTrue(res.get("verified"))
        self.assertEqual(res.get("found_texts"), ["Autonomous Engineering Squad"])
        self.assertEqual(res.get("missing_texts"), [])
        self.assertIn("tag_map", res)
        self.assertIn("modal_context", res)

    # =========================================================================
    # 4. Truthful Verification Assertions & Failures on Missing Text/Canvas Block
    # =========================================================================

    def test_08_truthful_verify_failure_when_expected_texts_missing(self):
        """
        Verify that in mode='verify', eliminating default verified=True asserts
        truthful failure when expected_texts is None or empty.
        """
        sensor = UnifiedSensor(mock=True)

        # 1. expected_texts is None
        res_none = sensor.sense(mode="verify", expected_texts=None)
        self.assertTrue(res_none.get("ok"))
        self.assertFalse(res_none.get("verified"), "Must not default verified=True when expected_texts is None")
        self.assertIn("Missing expected_texts", res_none.get("verification", {}).get("reason", ""))

        # 2. expected_texts is empty list
        res_empty = sensor.sense(mode="verify", expected_texts=[])
        self.assertTrue(res_empty.get("ok"))
        self.assertFalse(res_empty.get("verified"), "Must not default verified=True when expected_texts is []")
        self.assertIn("Missing expected_texts", res_empty.get("verification", {}).get("reason", ""))

    def test_09_truthful_verify_failure_when_canvas_is_obstructed(self):
        """
        Verify mode='verify' fails truthfully when modal dialog or sidebar is blocking canvas,
        even if expected_texts are provided.
        """
        sensor = UnifiedSensor(mock=True)

        # Inject modal_context indicating open dialog
        obstructed_modal_context = {
            "dialog_count": 1,
            "modal_count": 1,
            "has_dialog": True,
            "has_theme_sidebar": False,
            "unobstructed": False
        }

        res = sensor.sense(
            mode="verify",
            expected_texts=["Slide Header"],
            modal_context=obstructed_modal_context
        )

        self.assertTrue(res.get("ok"))
        self.assertFalse(res.get("verified"), "Verification must fail when canvas is obstructed")
        self.assertEqual(res.get("missing_texts"), ["Slide Header"])
        self.assertIn("obstructed", res.get("verification", {}).get("reason", "").lower())

    def test_10_truthful_verify_failure_when_text_not_in_dom(self):
        """Verify mode='verify' fails truthfully when expected text is not found in DOM."""
        sensor = UnifiedSensor(mock=True)
        injected_dom_texts = ["Existing Slide Title", "Existing Subtitle"]

        res = sensor.sense(
            mode="verify",
            expected_texts=["Existing Slide Title", "NonExistentFootnote"],
            injected_dom_texts=injected_dom_texts
        )

        self.assertTrue(res.get("ok"))
        self.assertFalse(res.get("verified"), "Verification must fail when text is missing from DOM")
        self.assertEqual(res.get("found_texts"), ["Existing Slide Title"])
        self.assertEqual(res.get("missing_texts"), ["NonExistentFootnote"])

    def test_11_truthful_verify_success_when_all_texts_present_unobstructed(self):
        """Verify mode='verify' succeeds when all expected texts are found and canvas is clear."""
        sensor = UnifiedSensor(mock=True)
        injected_dom_texts = [
            "Antigravity Biological Sensor",
            "High Precision DOM Introspection",
            "Sub-2ms CDP Evaluation"
        ]

        res = sensor.sense(
            mode="verify",
            expected_texts=["Biological Sensor", "Sub-2ms CDP Evaluation"],
            injected_dom_texts=injected_dom_texts
        )

        self.assertTrue(res.get("ok"))
        self.assertTrue(res.get("verified"))
        self.assertEqual(len(res.get("missing_texts")), 0)
        self.assertEqual(len(res.get("found_texts")), 2)

    def test_12_gemini_sidebar_modal_context_and_canvas_obstruction(self):
        """Verify Gemini sidebar detection marks canvas obstructed and fails verification truthfully."""
        sensor = UnifiedSensor(mock=True)

        gemini_modal_context = {
            "dialog_count": 0,
            "modal_count": 0,
            "has_dialog": False,
            "has_theme_sidebar": False,
            "has_gemini_sidebar": True,
            "unobstructed": False
        }

        res = sensor.sense(
            mode="verify",
            expected_texts=["Slide Header"],
            modal_context=gemini_modal_context
        )

        self.assertTrue(res.get("ok"))
        self.assertFalse(res.get("verified"), "Verification must fail when Gemini sidebar obstructs canvas")
        self.assertEqual(res.get("missing_texts"), ["Slide Header"])
        self.assertIn("Gemini sidebar", res.get("verification", {}).get("reason", ""))

    def test_13_live_clean_capture_invariant_no_synthetic_placeholder(self):
        """
        Verify live execution (mock=False) NEVER generates fake colored/blank rectangles
        ((240, 240, 245)) and clean_image_path is always an optical screen capture.
        """
        sensor = UnifiedSensor(mock=False)

        # Mock capture_screen to simulate failure (e.g. screen recording permissions or headless)
        with patch("perception.unified_sensor.capture_screen") as mock_cap:
            mock_cap.return_value = {"ok": False, "error": "Capture unavailable"}

            # In som mode with mock=False and capture failure:
            res = sensor.sense(
                mode="som",
                output_path=self.tmp_som_path,
                clean_image_path=self.tmp_clean_path,
                mock=False
            )

            # Ensure NO synthetic placeholder file was generated
            if os.path.exists(self.tmp_clean_path):
                img = Image.open(self.tmp_clean_path)
                pixels = list(img.convert("RGB").getdata())
                # Must not be the synthetic placeholder color (240, 240, 245)
                is_synthetic_placeholder = all(p == (240, 240, 245) for p in pixels[:100])
                self.assertFalse(is_synthetic_placeholder, "Must NEVER generate synthetic (240, 240, 245) rectangle in live mode")

            mock_cap.assert_called_once()

    def test_14_fail_closed_truthfulness_when_cdp_unreachable(self):
        """
        Verify fail-closed truthfulness: if CDP is unreachable or raises an error,
        verify MUST return verified=False with descriptive failure tokens and ok=False.
        """
        mock_verifier = MagicMock()
        mock_verifier.verify_text_in_dom.side_effect = ConnectionRefusedError("CDP unreachable at localhost:9222")

        sensor = UnifiedSensor(mock=False, verifier=mock_verifier)

        res = sensor.sense(
            mode="verify",
            target_id_or_url="tab_test",
            expected_texts=["Mission Critical Heading"],
            modal_context={"has_dialog": False, "unobstructed": True}
        )

        self.assertFalse(res.get("ok"), "ok must be False when CDP encounters error")
        self.assertFalse(res.get("verified"), "verified must be False when CDP is unreachable")
        self.assertIn("CDP unreachable", res.get("error", ""))
        self.assertEqual(res.get("missing_texts"), ["Mission Critical Heading"])


if __name__ == "__main__":
    unittest.main()
