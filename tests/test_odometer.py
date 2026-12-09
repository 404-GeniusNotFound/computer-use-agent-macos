#!/usr/bin/env python3
"""
Unit Test Suite: Odometer Accounting & TokenEstimator
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Validates:
  1. TokenEstimator text heuristics (empty strings, ceil calculations, custom ratios, error cases).
  2. TokenEstimator image math (boundary boxes, downscaling, grid tiling, custom tile sizes).
  3. Odometer measurement modes (exact, estimated, mixed modes, and quality classification).
  4. Odometer projections (0 turns, multi-turn linear extrapolation, final turn bounds).
  5. Odometer state transitions (GREEN <=50%, AMBER 50-80%, RED >80%, EXHAUSTED >=100% or turns limit).
  6. Odometer serialization roundtrips (to_compact_dict, to_dict, from_dict, to_json, from_json).
  7. Turn history tracking with timestamp, delta, cumulative metrics, and metadata.
"""

import os
import sys
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_GOVERNOR = os.path.join(SRC_DIR, "governor")

for p in [PROJECT_ROOT, SRC_DIR, SRC_GOVERNOR]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from src.governor.odometer import Odometer, TokenEstimator


class TestTokenEstimatorTextHeuristics(unittest.TestCase):
    """Tests character-based text token estimation."""

    def test_empty_or_falsy_text(self):
        """Assert empty or falsy strings return 0 tokens."""
        self.assertEqual(TokenEstimator.estimate_text_tokens(""), 0)
        self.assertEqual(TokenEstimator.estimate_text_tokens(None), 0)

    def test_standard_text_token_estimation(self):
        """Assert standard ~4 chars per token ceil calculation."""
        # 1 to 4 chars -> 1 token
        self.assertEqual(TokenEstimator.estimate_text_tokens("a"), 1)
        self.assertEqual(TokenEstimator.estimate_text_tokens("abcd"), 1)
        
        # 5 to 8 chars -> 2 tokens
        self.assertEqual(TokenEstimator.estimate_text_tokens("abcde"), 2)
        self.assertEqual(TokenEstimator.estimate_text_tokens("abcdefgh"), 2)
        
        # 9 chars -> 3 tokens
        self.assertEqual(TokenEstimator.estimate_text_tokens("abcdefghi"), 3)

        # 100 chars -> 25 tokens
        self.assertEqual(TokenEstimator.estimate_text_tokens("x" * 100), 25)

    def test_custom_chars_per_token(self):
        """Assert custom chars_per_token scales output accurately."""
        # 10 chars at 2.0 chars/token -> 5 tokens
        self.assertEqual(TokenEstimator.estimate_text_tokens("1234567890", chars_per_token=2.0), 5)
        # 10 chars at 10.0 chars/token -> 1 token
        self.assertEqual(TokenEstimator.estimate_text_tokens("1234567890", chars_per_token=10.0), 1)

    def test_invalid_chars_per_token_raises_value_error(self):
        """Assert non-positive chars_per_token raises ValueError."""
        with self.assertRaises(ValueError):
            TokenEstimator.estimate_text_tokens("hello", chars_per_token=0)
        with self.assertRaises(ValueError):
            TokenEstimator.estimate_text_tokens("hello", chars_per_token=-1.5)


class TestTokenEstimatorImageMath(unittest.TestCase):
    """Tests tiled multimodal image token estimation."""

    def test_zero_or_negative_dimensions(self):
        """Assert zero or negative dimensions return 0 tokens."""
        self.assertEqual(TokenEstimator.estimate_image_tokens(0, 0), 0)
        self.assertEqual(TokenEstimator.estimate_image_tokens(-100, 500), 0)
        self.assertEqual(TokenEstimator.estimate_image_tokens(800, -50), 0)

    def test_standard_tile_grid_calculation(self):
        """Assert standard 512x512 tile grid tokens calculation."""
        # 512x512: 1 tile -> base(85) + 1 * 170 = 255 tokens
        self.assertEqual(TokenEstimator.estimate_image_tokens(512, 512), 255)

        # 256x256: 1 tile -> base(85) + 1 * 170 = 255 tokens
        self.assertEqual(TokenEstimator.estimate_image_tokens(256, 256), 255)

        # 1024x1024: min side scaled to 768 -> 768x768 -> 2x2 = 4 tiles -> 85 + 4 * 170 = 765 tokens
        self.assertEqual(TokenEstimator.estimate_image_tokens(1024, 1024), 765)

    def test_large_image_downscaling(self):
        """Assert image exceeding 2048 is downscaled proportionally before tiling."""
        # 4096x2048 -> max side scaled to 2048 -> 2048x1024 -> min side (1024) scaled to 768 -> 1536x768
        # tiles_w = ceil(1536 / 512) = 3, tiles_h = ceil(768 / 512) = 2 -> 6 tiles
        # Tokens = 85 + 6 * 170 = 1105
        tokens = TokenEstimator.estimate_image_tokens(4096, 2048)
        self.assertEqual(tokens, 1105)

    def test_custom_tile_and_token_weights(self):
        """Assert custom tile size and weights are respected."""
        # 200x200 with tile_size=100 -> 2x2 = 4 tiles -> base(50) + 4 * 100 = 450 tokens
        tokens = TokenEstimator.estimate_image_tokens(
            width=200,
            height=200,
            tile_size=100,
            base_tokens=50,
            tokens_per_tile=100
        )
        self.assertEqual(tokens, 450)

    def test_invalid_tile_size_raises_value_error(self):
        """Assert non-positive tile_size raises ValueError."""
        with self.assertRaises(ValueError):
            TokenEstimator.estimate_image_tokens(500, 500, tile_size=0)
        with self.assertRaises(ValueError):
            TokenEstimator.estimate_image_tokens(500, 500, tile_size=-50)


class TestOdometerAccounting(unittest.TestCase):
    """Tests Odometer state transitions, measurement quality, and turn accounting."""

    def test_initial_state_defaults(self):
        """Assert default initialization attributes."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        self.assertEqual(odo.measured_tokens, 0)
        self.assertEqual(odo.estimated_tokens, 0)
        self.assertEqual(odo.total_tokens_used, 0)
        self.assertEqual(odo.remaining_tokens, 100_000)
        self.assertEqual(odo.projected_final_tokens, 0)
        self.assertEqual(odo.turns_used, 0)
        self.assertEqual(odo.max_turns, 30)
        self.assertAlmostEqual(odo.burn_percentage, 0.0)
        self.assertEqual(odo.measurement_quality, "exact")
        self.assertEqual(odo.state, "GREEN")
        self.assertEqual(len(odo.history), 0)

    def test_exact_mode_quality(self):
        """Assert exact turns update measured_tokens and set quality to exact."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        odo.record_turn(tokens_delta=1500, exact=True)

        self.assertEqual(odo.measured_tokens, 1500)
        self.assertEqual(odo.estimated_tokens, 0)
        self.assertEqual(odo.total_tokens_used, 1500)
        self.assertEqual(odo.remaining_tokens, 98_500)
        self.assertEqual(odo.measurement_quality, "exact")
        self.assertEqual(odo.turns_used, 1)

    def test_estimated_mode_quality(self):
        """Assert estimated turns update estimated_tokens and set quality to estimated."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        odo.record_turn(tokens_delta=800, exact=False)

        self.assertEqual(odo.measured_tokens, 0)
        self.assertEqual(odo.estimated_tokens, 800)
        self.assertEqual(odo.total_tokens_used, 800)
        self.assertEqual(odo.measurement_quality, "estimated")
        self.assertEqual(odo.turns_used, 1)

    def test_mixed_mode_quality(self):
        """Assert both exact and estimated usage sets quality to mixed."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        odo.record_turn(tokens_delta=1000, exact=True)
        odo.record_turn(tokens_delta=500, exact=False)

        self.assertEqual(odo.measured_tokens, 1000)
        self.assertEqual(odo.estimated_tokens, 500)
        self.assertEqual(odo.total_tokens_used, 1500)
        self.assertEqual(odo.measurement_quality, "mixed")
        self.assertEqual(odo.turns_used, 2)

    def test_image_tokens_recording(self):
        """Assert image_tokens is used as tokens_delta fallback when tokens_delta=0."""
        odo = Odometer(max_tokens=50_000, max_turns=20)
        entry = odo.record_turn(tokens_delta=0, exact=False, image_tokens=255)

        self.assertEqual(entry["tokens_delta"], 255)
        self.assertEqual(entry["image_tokens"], 255)
        self.assertEqual(odo.estimated_tokens, 255)
        self.assertEqual(odo.total_tokens_used, 255)

    def test_negative_tokens_raises_value_error(self):
        """Assert recording negative tokens delta or image tokens raises ValueError."""
        odo = Odometer(max_tokens=50_000, max_turns=20)
        with self.assertRaises(ValueError):
            odo.record_turn(tokens_delta=-100)
        with self.assertRaises(ValueError):
            odo.record_turn(tokens_delta=100, image_tokens=-5)


class TestOdometerProjections(unittest.TestCase):
    """Tests linear burn rate extrapolation across turns."""

    def test_projection_zero_turns(self):
        """Assert projection with zero turns returns 0."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        self.assertEqual(odo.compute_projected_final(), 0)

    def test_projection_multi_turn_linear(self):
        """Assert projected_final_tokens scales linearly with average burn rate."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        # Turn 1: 2000 tokens -> projected = 2000 * 30 = 60,000
        odo.record_turn(tokens_delta=2000, exact=True)
        self.assertEqual(odo.projected_final_tokens, 60_000)

        # Turn 2: 4000 tokens -> cumulative = 6000 over 2 turns -> avg = 3000 -> projected = 3000 * 30 = 90,000
        odo.record_turn(tokens_delta=4000, exact=True)
        self.assertEqual(odo.projected_final_tokens, 90_000)

    def test_projection_at_max_turns(self):
        """Assert projection at max_turns equals total_tokens_used."""
        odo = Odometer(max_tokens=10_000, max_turns=2)
        odo.record_turn(tokens_delta=3000, exact=True)
        odo.record_turn(tokens_delta=3000, exact=True)
        self.assertEqual(odo.projected_final_tokens, 6000)
        self.assertEqual(odo.turns_used, 2)


class TestOdometerStateTransitions(unittest.TestCase):
    """Tests deterministic state transitions: GREEN, AMBER, RED, EXHAUSTED."""

    def test_green_state_up_to_50_pct(self):
        """Assert state remains GREEN when burn <= 50.0%."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        # 50% burn exactly
        odo.record_turn(tokens_delta=50_000, exact=True)
        self.assertAlmostEqual(odo.burn_percentage, 50.0)
        self.assertEqual(odo.state, "GREEN")

    def test_amber_state_between_50_and_80_pct(self):
        """Assert state transitions to AMBER when 50% < burn <= 80%."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        # 50.01% burn
        odo.record_turn(tokens_delta=50_010, exact=True)
        self.assertEqual(odo.state, "AMBER")

        # 80.0% burn exactly
        odo.record_turn(tokens_delta=29_990, exact=True) # total 80,000
        self.assertAlmostEqual(odo.burn_percentage, 80.0)
        self.assertEqual(odo.state, "AMBER")

    def test_red_state_over_80_pct(self):
        """Assert state transitions to RED when burn > 80% and < 100%."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        odo.record_turn(tokens_delta=80_010, exact=True)
        self.assertEqual(odo.state, "RED")

        # Up to 99%
        odo.record_turn(tokens_delta=19_000, exact=True) # total 99,010
        self.assertEqual(odo.state, "RED")

    def test_exhausted_state_at_100_pct_burn(self):
        """Assert state transitions to EXHAUSTED when burn >= 100%."""
        odo = Odometer(max_tokens=100_000, max_turns=30)
        odo.record_turn(tokens_delta=100_000, exact=True)
        self.assertAlmostEqual(odo.burn_percentage, 100.0)
        self.assertEqual(odo.remaining_tokens, 0)
        self.assertEqual(odo.state, "EXHAUSTED")

    def test_exhausted_state_at_max_turns(self):
        """Assert state transitions to EXHAUSTED when turns_used reaches max_turns."""
        odo = Odometer(max_tokens=100_000, max_turns=3)
        odo.record_turn(tokens_delta=1000, exact=True)
        self.assertEqual(odo.state, "GREEN")
        odo.record_turn(tokens_delta=1000, exact=True)
        self.assertEqual(odo.state, "GREEN")
        odo.record_turn(tokens_delta=1000, exact=True)
        # 3 turns out of 3 used -> EXHAUSTED even though only 3,000 / 100,000 tokens burned
        self.assertEqual(odo.turns_used, 3)
        self.assertEqual(odo.state, "EXHAUSTED")


class TestOdometerSerialization(unittest.TestCase):
    """Tests dictionary and JSON roundtrip serialization for Odometer."""

    def test_to_compact_dict_structure(self):
        """Assert to_compact_dict contains required keys without bloated history."""
        odo = Odometer(max_tokens=50_000, max_turns=10)
        odo.record_turn(tokens_delta=5000, exact=True)

        compact = odo.to_compact_dict()
        self.assertIn("measured_tokens", compact)
        self.assertIn("estimated_tokens", compact)
        self.assertIn("total_tokens_used", compact)
        self.assertIn("remaining_tokens", compact)
        self.assertIn("projected_final_tokens", compact)
        self.assertIn("turns_used", compact)
        self.assertIn("max_turns", compact)
        self.assertIn("max_tokens", compact)
        self.assertIn("burn_percentage", compact)
        self.assertIn("measurement_quality", compact)
        self.assertIn("state", compact)
        self.assertNotIn("history", compact)

    def test_full_dict_and_json_roundtrip(self):
        """Assert complete state preservation across dict and JSON roundtrips."""
        odo = Odometer(max_tokens=80_000, max_turns=25, reserve_tokens=10_000)
        odo.record_turn(tokens_delta=4000, exact=True, metadata={"step": "init"})
        odo.record_turn(tokens_delta=2000, exact=False, image_tokens=255, metadata={"step": "sense"})

        d = odo.to_dict()
        self.assertEqual(len(d["history"]), 2)
        self.assertEqual(d["history"][0]["metadata"]["step"], "init")
        self.assertEqual(d["history"][1]["metadata"]["step"], "sense")

        restored = Odometer.from_dict(d)
        self.assertEqual(restored.max_tokens, odo.max_tokens)
        self.assertEqual(restored.max_turns, odo.max_turns)
        self.assertEqual(restored.total_tokens_used, odo.total_tokens_used)
        self.assertEqual(restored.remaining_tokens, odo.remaining_tokens)
        self.assertEqual(restored.measurement_quality, "mixed")
        self.assertEqual(len(restored.history), 2)

        # JSON
        json_str = odo.to_json()
        restored_json = Odometer.from_json(json_str)
        self.assertEqual(restored_json.total_tokens_used, odo.total_tokens_used)
        self.assertEqual(restored_json.state, odo.state)

    def test_odometer_delegation_methods(self):
        """Assert odometer instance methods correctly delegate to TokenEstimator."""
        odo = Odometer()
        self.assertEqual(odo.estimate_text_tokens("hello"), TokenEstimator.estimate_text_tokens("hello"))
        self.assertEqual(odo.estimate_image_tokens(512, 512), TokenEstimator.estimate_image_tokens(512, 512))


if __name__ == "__main__":
    unittest.main()
