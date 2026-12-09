#!/usr/bin/env python3
"""
Unit Test Suite: Governor Pure Policy Engine
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Validates:
  1. Governor initialization and profile resolution (defaults, envelope profile, explicit overrides).
  2. Preflight decisions before turns are consumed.
  3. Deterministic state transitions (GREEN -> AMBER -> RED -> EXHAUSTED).
  4. Dynamic downscaling, quality compression, visible_only pruning, and batch enforcement across states.
  5. Verification reserve locking:
     - Triggers in RED state or when remaining <= reserve_tokens.
     - Non-verification operations (is_verification=False) are rejected when locked.
     - Verification assertions (is_verification=True) are approved when locked.
     - Both rejected when EXHAUSTED.
  6. Profile variations (eco, balanced, high_fidelity).
  7. Custom policy overrides and serialization.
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

from src.governor.envelope import TaskEnvelope
from src.governor.profiles import GovernorProfile, GovernorDecision, PROFILES
from src.governor.odometer import Odometer, TokenEstimator
from src.governor.governor import Governor
import src.governor as governor_module


class TestGovernorInitialization(unittest.TestCase):
    """Tests Governor initialization and profile binding."""

    def test_default_initialization(self):
        """Assert governor resolves default profile and creates odometer matching envelope."""
        env = TaskEnvelope(task_id="GOV-INIT-01", max_tokens=100_000, max_turns=30, reserve_ratio=0.2)
        gov = Governor(env)

        self.assertIs(gov.envelope, env)
        self.assertEqual(gov.profile.name, "balanced")
        self.assertEqual(gov.max_tokens, 100_000)
        self.assertEqual(gov.max_turns, 30)
        self.assertEqual(gov.remaining_tokens, 100_000)
        self.assertEqual(gov.state, "GREEN")
        self.assertFalse(gov.verification_reserve_locked)

    def test_type_error_on_invalid_envelope(self):
        """Assert passing non-TaskEnvelope raises TypeError."""
        with self.assertRaises(TypeError):
            Governor("not-an-envelope") # type: ignore

    def test_profile_resolution_from_envelope(self):
        """Assert envelope.profile string is resolved to matching GovernorProfile."""
        env_eco = TaskEnvelope(task_id="GOV-ECO", profile="eco")
        gov_eco = Governor(env_eco)
        self.assertEqual(gov_eco.profile.name, "eco")

        env_hifi = TaskEnvelope(task_id="GOV-HIFI", profile="high_fidelity")
        gov_hifi = Governor(env_hifi)
        self.assertEqual(gov_hifi.profile.name, "high_fidelity")

    def test_explicit_profile_override(self):
        """Assert explicit profile argument overrides envelope.profile."""
        env = TaskEnvelope(task_id="GOV-OVERRIDE", profile="balanced")
        gov = Governor(env, profile="eco")
        self.assertEqual(gov.profile.name, "eco")

        # Case-insensitive resolution
        gov_case = Governor(env, profile="High-Fidelity")
        self.assertEqual(gov_case.profile.name, "high_fidelity")

    def test_custom_odometer_injection(self):
        """Assert pre-existing Odometer instance can be injected."""
        env = TaskEnvelope(task_id="GOV-ODO-INJECT", max_tokens=50_000, max_turns=10)
        odo = Odometer(max_tokens=50_000, max_turns=10, measured_tokens=5000, turns_used=1)
        gov = Governor(env, odometer=odo)

        self.assertIs(gov.odometer, odo)
        self.assertEqual(gov.turns_used, 1)
        self.assertEqual(gov.total_tokens_used, 5000)


class TestGovernorPreflightDecisions(unittest.TestCase):
    """Tests initial preflight evaluation before execution turns."""

    def test_preflight_allows_with_green_policy(self):
        """Assert preflight decision is approved and uses GREEN tier parameters."""
        env = TaskEnvelope(task_id="PREFLIGHT-01", max_tokens=100_000, max_turns=30, profile="balanced")
        gov = Governor(env)

        decision = gov.preflight()

        self.assertTrue(decision.approved)
        self.assertTrue(decision.is_approved)
        self.assertEqual(decision.action, "ALLOW")
        self.assertEqual(decision.state, "GREEN")
        self.assertFalse(decision.verification_reserve_locked)
        self.assertEqual(decision.max_dimension, 1280)
        self.assertEqual(decision.image_quality, 85)
        self.assertTrue(decision.visible_only)
        self.assertEqual(decision.minimum_batch_size, 1)
        self.assertFalse(decision.force_batching)
        self.assertEqual(decision.task_id, "PREFLIGHT-01")
        self.assertEqual(decision.profile_name, "balanced")


class TestGovernorStateTransitionsAndSensoryPolicy(unittest.TestCase):
    """Tests dynamic sensory pruning, batching, and downscaling across states."""

    def test_green_to_amber_transition(self):
        """Assert state transition to AMBER triggers sensory downscaling and batching."""
        env = TaskEnvelope(task_id="GOV-AMBER-TEST", max_tokens=100_000, max_turns=30, profile="balanced")
        gov = Governor(env)

        # Consume 60% of budget -> AMBER (50-80%)
        gov.record_turn(tokens_delta=60_000, exact=True)
        self.assertEqual(gov.state, "AMBER")
        self.assertAlmostEqual(gov.burn_percentage, 60.0)

        decision = gov.decide(is_verification=False)
        self.assertTrue(decision.approved)
        self.assertEqual(decision.action, "ALLOW")
        self.assertEqual(decision.state, "AMBER")
        # Dynamic AMBER policy for balanced:
        self.assertEqual(decision.max_dimension, 1024)
        self.assertEqual(decision.image_quality, 70)
        self.assertTrue(decision.visible_only)
        self.assertEqual(decision.minimum_batch_size, 2)
        self.assertTrue(decision.force_batching)

    def test_amber_to_red_transition(self):
        """Assert state transition to RED (>80% burn) locks reserve and aggressively downscales."""
        env = TaskEnvelope(task_id="GOV-RED-TEST", max_tokens=100_000, max_turns=30, profile="balanced", reserve_ratio=0.1)
        gov = Governor(env)

        # Burn 85% of budget -> RED (>80%)
        gov.record_turn(tokens_delta=85_000, exact=True)
        self.assertEqual(gov.state, "RED")
        self.assertAlmostEqual(gov.burn_percentage, 85.0)
        self.assertTrue(gov.verification_reserve_locked)

        # Non-verification decide should be rejected
        dec_non_verif = gov.decide(is_verification=False)
        self.assertFalse(dec_non_verif.approved)
        self.assertEqual(dec_non_verif.action, "REJECT")
        self.assertTrue(dec_non_verif.verification_reserve_locked)
        self.assertEqual(dec_non_verif.state, "RED")
        # Dynamic RED policy parameters are still attached:
        self.assertEqual(dec_non_verif.max_dimension, 768)
        self.assertEqual(dec_non_verif.image_quality, 50)
        self.assertTrue(dec_non_verif.visible_only)
        self.assertEqual(dec_non_verif.minimum_batch_size, 4)
        self.assertTrue(dec_non_verif.force_batching)

    def test_red_to_exhausted_transition(self):
        """Assert state transition to EXHAUSTED (100% burn) rejects all operations."""
        env = TaskEnvelope(task_id="GOV-EXH-TEST", max_tokens=100_000, max_turns=30, profile="balanced")
        gov = Governor(env)

        gov.record_turn(tokens_delta=100_000, exact=True)
        self.assertEqual(gov.state, "EXHAUSTED")
        self.assertAlmostEqual(gov.burn_percentage, 100.0)

        # Both non-verification and verification are rejected
        dec_non_verif = gov.decide(is_verification=False)
        self.assertFalse(dec_non_verif.approved)
        self.assertEqual(dec_non_verif.action, "REJECT")
        self.assertEqual(dec_non_verif.state, "EXHAUSTED")

        dec_verif = gov.decide(is_verification=True)
        self.assertFalse(dec_verif.approved)
        self.assertEqual(dec_verif.action, "REJECT")
        self.assertEqual(dec_verif.state, "EXHAUSTED")


class TestGovernorVerificationReserveLocking(unittest.TestCase):
    """Tests strict enforcement of verification reserve locking."""

    def test_locking_in_red_state_allows_only_verification(self):
        """Assert that when locked in RED state, verification is allowed but non-verification is rejected."""
        env = TaskEnvelope(task_id="LOCK-TEST-01", max_tokens=100_000, max_turns=30, reserve_ratio=0.1)
        gov = Governor(env)

        # 85% burn puts governor into RED state
        gov.record_turn(tokens_delta=85_000, exact=True)
        self.assertEqual(gov.state, "RED")
        self.assertTrue(gov.verification_reserve_locked)

        # 1. Non-verification call -> REJECTED
        dec_act = gov.decide(is_verification=False)
        self.assertFalse(dec_act.approved)
        self.assertEqual(dec_act.action, "REJECT")
        self.assertIn("Verification reserve locked", dec_act.reason)

        # 2. Verification call -> ALLOWED
        dec_ver = gov.decide(is_verification=True)
        self.assertTrue(dec_ver.approved)
        self.assertEqual(dec_ver.action, "ALLOW")
        self.assertIn("Approved for verification assertion", dec_ver.reason)

    def test_locking_when_remaining_tokens_under_reserve_threshold(self):
        """Assert locking activates when remaining tokens <= reserve_tokens even if state is AMBER."""
        # reserve_ratio=0.25 -> reserve_tokens = 25,000 tokens
        env = TaskEnvelope(task_id="LOCK-RESERVE-THRESH", max_tokens=100_000, max_turns=30, reserve_ratio=0.25)
        gov = Governor(env)

        self.assertEqual(env.reserve_tokens, 25_000)
        self.assertEqual(env.usable_tokens, 75_000)

        # Consume 76,000 tokens (76% burn -> state is AMBER since 76% <= 80%)
        # But remaining is 24,000 <= 25,000 reserve tokens!
        gov.record_turn(tokens_delta=76_000, exact=True)
        self.assertEqual(gov.state, "AMBER")
        self.assertEqual(gov.remaining_tokens, 24_000)
        self.assertTrue(gov.remaining_tokens <= env.reserve_tokens)
        self.assertTrue(gov.verification_reserve_locked)

        # Non-verification should be locked out!
        dec_blocked = gov.decide(is_verification=False)
        self.assertFalse(dec_blocked.approved)
        self.assertEqual(dec_blocked.action, "REJECT")

        # Verification assertion is approved
        dec_allowed = gov.decide(is_verification=True)
        self.assertTrue(dec_allowed.approved)
        self.assertEqual(dec_allowed.action, "ALLOW")


class TestGovernorProfileVariations(unittest.TestCase):
    """Tests policy behaviors across eco, balanced, and high_fidelity profiles."""

    def test_eco_profile_policy(self):
        """Assert eco profile uses strict downscaling and visible_only by default."""
        env = TaskEnvelope(task_id="GOV-ECO", profile="eco")
        gov = Governor(env)

        dec = gov.preflight()
        self.assertEqual(dec.profile_name, "eco")
        self.assertEqual(dec.max_dimension, 1024)
        self.assertEqual(dec.image_quality, 75)
        self.assertTrue(dec.visible_only)
        self.assertEqual(dec.minimum_batch_size, 2)

    def test_high_fidelity_profile_policy(self):
        """Assert high_fidelity profile preserves full resolution in GREEN and AMBER."""
        env = TaskEnvelope(task_id="GOV-HIFI", profile="high_fidelity")
        gov = Governor(env)

        dec = gov.preflight()
        self.assertEqual(dec.profile_name, "high_fidelity")
        self.assertEqual(dec.max_dimension, 1920)
        self.assertEqual(dec.image_quality, 95)
        self.assertTrue(dec.visible_only)
        self.assertEqual(dec.minimum_batch_size, 1)

    def test_policy_dynamic_overrides(self):
        """Assert caller can provide overrides to decide()."""
        env = TaskEnvelope(task_id="GOV-OVERRIDE", profile="balanced")
        gov = Governor(env)

        dec = gov.decide(is_verification=False, max_dimension=640, image_quality=45)
        self.assertEqual(dec.max_dimension, 640)
        self.assertEqual(dec.image_quality, 45)


class TestGovernorSerializationAndExports(unittest.TestCase):
    """Tests status dictionary serialization and governor module exports."""

    def test_governor_dictionaries(self):
        """Assert to_compact_dict and to_dict structures."""
        env = TaskEnvelope(task_id="SER-01", max_tokens=50_000, max_turns=10)
        gov = Governor(env)
        gov.record_turn(tokens_delta=5000, exact=True)

        compact = gov.to_compact_dict()
        self.assertEqual(compact["task_id"], "SER-01")
        self.assertEqual(compact["profile"], "balanced")
        self.assertEqual(compact["state"], "GREEN")
        self.assertIn("odometer", compact)

        full = gov.to_dict()
        self.assertEqual(full["task_id"], "SER-01")
        self.assertIn("envelope", full)
        self.assertIn("profile", full)
        self.assertIn("odometer", full)

    def test_module_exports_integrity(self):
        """Assert all Phase 1 and Phase 2 symbols are exported from src.governor."""
        required_symbols = [
            "TaskEnvelope",
            "GovernorProfile",
            "GovernorDecision",
            "get_profile",
            "PROFILES",
            "PROFILE_ECO",
            "PROFILE_BALANCED",
            "PROFILE_HIGH_FIDELITY",
            "evaluate_decision",
            "Odometer",
            "TokenEstimator",
            "Governor",
        ]
        for s in required_symbols:
            self.assertTrue(hasattr(governor_module, s), f"Missing {s} in governor module")
            self.assertIn(s, governor_module.__all__)


if __name__ == "__main__":
    unittest.main()
