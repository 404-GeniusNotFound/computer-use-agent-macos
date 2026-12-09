#!/usr/bin/env python3
"""
Unit Test Suite: Governor Subsystem (Phase 1 Budget Contract)
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Validates:
  1. TaskEnvelope strict validation:
     - positive tokens/turns (> 0, rejecting 0, negative, and non-int types).
     - reserve_ratio bounds in [0.0, 0.5] (validating boundaries and rejecting <0 or >0.5).
     - task_id non-empty string validation.
     - usable_tokens and reserve_tokens calculation.
     - Bidirectional dictionary (to_dict / from_dict) and JSON serialization.
     - tokens and turns attribute aliases.
  2. GovernorProfile validation and attributes:
     - Profile parameter validation.
     - Pre-configured profiles ("eco", "balanced", "high_fidelity") specifications.
     - Profile create_envelope helper with overrides.
     - Profile serialization roundtrips.
  3. get_profile resolver:
     - Case-insensitivity ("eco", "ECO", "balanced", "high_fidelity", "high-fidelity", "High Fidelity").
     - Pass-through of existing GovernorProfile instances.
     - Unknown profile error handling and default fallback.
  4. GovernorDecision dataclass:
     - is_approved and status properties.
     - Factory constructors (approve, reject).
     - Full dictionary and JSON serialization roundtrips.
  5. Decision mappings & evaluation:
     - Within-budget approval.
     - Over-budget clamping (non-strict mode).
     - Over-budget rejection (strict mode).
     - Direct profile.decide(envelope) integration.
  6. Governor module exports integrity.
"""

import json
import os
import sys
import unittest

# Ensure repository root and src directory are in sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
SRC_GOVERNOR = os.path.join(SRC_DIR, "governor")

for p in [PROJECT_ROOT, SRC_DIR, SRC_GOVERNOR]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

from src.governor.envelope import TaskEnvelope
from src.governor.profiles import (
    GovernorProfile,
    GovernorDecision,
    get_profile,
    PROFILES,
    PROFILE_ECO,
    PROFILE_BALANCED,
    PROFILE_HIGH_FIDELITY,
    evaluate_decision,
)
import src.governor as governor_module


# =============================================================================
# 1. TaskEnvelope Tests
# =============================================================================

class TestTaskEnvelopeValidation(unittest.TestCase):
    """Tests strict validation and serialization for TaskEnvelope."""

    def test_default_initialization(self):
        """Assert default envelope values comply with architecture standards."""
        env = TaskEnvelope(task_id="TASK-001")
        self.assertEqual(env.task_id, "TASK-001")
        self.assertEqual(env.max_tokens, 100_000)
        self.assertEqual(env.tokens, 100_000)
        self.assertEqual(env.max_turns, 30)
        self.assertEqual(env.turns, 30)
        self.assertAlmostEqual(env.reserve_ratio, 0.1)
        self.assertEqual(env.usable_tokens, 90_000)
        self.assertEqual(env.reserve_tokens, 10_000)
        self.assertEqual(env.profile, "balanced")
        self.assertEqual(env.domain, "BACKEND_AND_STORAGE")
        self.assertEqual(env.protocol, "squad.task-envelope.v2")

    def test_custom_initialization(self):
        """Assert custom envelope fields are properly assigned and calculated."""
        env = TaskEnvelope(
            task_id="TASK-CUSTOM",
            max_tokens=50_000,
            max_turns=20,
            reserve_ratio=0.2,
            profile="eco",
            domain="PERCEPTION",
            assigned_specialist="senior-backend-engineer",
            in_scope=["step 1", "step 2"],
            acceptance_criteria=["criterion 1"],
            metadata={"priority": "P0"}
        )
        self.assertEqual(env.task_id, "TASK-CUSTOM")
        self.assertEqual(env.max_tokens, 50_000)
        self.assertEqual(env.max_turns, 20)
        self.assertAlmostEqual(env.reserve_ratio, 0.2)
        self.assertEqual(env.usable_tokens, 40_000)
        self.assertEqual(env.reserve_tokens, 10_000)
        self.assertEqual(env.profile, "eco")
        self.assertEqual(env.domain, "PERCEPTION")
        self.assertEqual(env.assigned_specialist, "senior-backend-engineer")
        self.assertEqual(len(env.in_scope), 2)
        self.assertEqual(len(env.acceptance_criteria), 1)
        self.assertEqual(env.metadata.get("priority"), "P0")

    def test_tokens_and_turns_aliases(self):
        """Assert tokens/turns aliases work for initialization and attribute access."""
        env = TaskEnvelope(task_id="TASK-ALIAS", tokens=80_000, turns=25)
        self.assertEqual(env.max_tokens, 80_000)
        self.assertEqual(env.tokens, 80_000)
        self.assertEqual(env.max_turns, 25)
        self.assertEqual(env.turns, 25)

        # Mutate via properties
        env.tokens = 60_000
        self.assertEqual(env.max_tokens, 60_000)
        self.assertEqual(env.tokens, 60_000)

        env.turns = 15
        self.assertEqual(env.max_turns, 15)
        self.assertEqual(env.turns, 15)

    def test_positive_tokens_strict_validation(self):
        """Assert max_tokens <= 0 or invalid types raise ValueError or TypeError."""
        # Zero tokens
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", max_tokens=0)

        # Negative tokens
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", max_tokens=-500)

        # Boolean as tokens (should be rejected even though bool inherits from int)
        with self.assertRaises(TypeError):
            TaskEnvelope(task_id="T1", max_tokens=True)

        # String or float non-integer
        with self.assertRaises(TypeError):
            TaskEnvelope(task_id="T1", max_tokens="1000") # type: ignore

        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", max_tokens=100.5)

        # Mutation to invalid token value
        env = TaskEnvelope(task_id="T1", max_tokens=1000)
        with self.assertRaises(ValueError):
            env.tokens = -10

    def test_positive_turns_strict_validation(self):
        """Assert max_turns <= 0 or invalid types raise ValueError or TypeError."""
        # Zero turns
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", max_turns=0)

        # Negative turns
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", max_turns=-5)

        # Boolean as turns
        with self.assertRaises(TypeError):
            TaskEnvelope(task_id="T1", max_turns=False)

        # Float non-integer
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", max_turns=5.5)

        # Mutation to invalid turn value
        env = TaskEnvelope(task_id="T1", max_turns=10)
        with self.assertRaises(ValueError):
            env.turns = 0

    def test_reserve_ratio_boundary_validation(self):
        """Assert reserve_ratio in [0.0, 0.5] boundary conditions."""
        # Exact lower bound 0.0 is valid
        env_zero = TaskEnvelope(task_id="T-ZERO", max_tokens=10_000, reserve_ratio=0.0)
        self.assertAlmostEqual(env_zero.reserve_ratio, 0.0)
        self.assertEqual(env_zero.usable_tokens, 10_000)
        self.assertEqual(env_zero.reserve_tokens, 0)

        # Exact upper bound 0.5 is valid
        env_half = TaskEnvelope(task_id="T-HALF", max_tokens=10_000, reserve_ratio=0.5)
        self.assertAlmostEqual(env_half.reserve_ratio, 0.5)
        self.assertEqual(env_half.usable_tokens, 5_000)
        self.assertEqual(env_half.reserve_tokens, 5_000)

        # Intermediate ratio 0.25 is valid
        env_mid = TaskEnvelope(task_id="T-MID", max_tokens=100_000, reserve_ratio=0.25)
        self.assertAlmostEqual(env_mid.reserve_ratio, 0.25)
        self.assertEqual(env_mid.usable_tokens, 75_000)
        self.assertEqual(env_mid.reserve_tokens, 25_000)

        # Negative reserve ratio (< 0.0) raises ValueError
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", reserve_ratio=-0.05)

        # Reserve ratio > 0.5 raises ValueError
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", reserve_ratio=0.51)

        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="T1", reserve_ratio=1.0)

        # Non-numeric reserve ratio raises TypeError
        with self.assertRaises(TypeError):
            TaskEnvelope(task_id="T1", reserve_ratio="0.2") # type: ignore

        with self.assertRaises(TypeError):
            TaskEnvelope(task_id="T1", reserve_ratio=True)

    def test_task_id_strict_validation(self):
        """Assert task_id must be a non-empty, non-whitespace string."""
        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="")

        with self.assertRaises(ValueError):
            TaskEnvelope(task_id="   ")

        with self.assertRaises(ValueError):
            TaskEnvelope(task_id=None) # type: ignore

    def test_to_dict_and_from_dict_roundtrip(self):
        """Assert full bidirectional fidelity when serializing to and from dict."""
        original = TaskEnvelope(
            task_id="TASK-ROUNDTRIP-01",
            max_tokens=75_000,
            max_turns=24,
            reserve_ratio=0.15,
            profile="balanced",
            domain="CONTROL",
            assigned_specialist="senior-backend-engineer",
            in_scope=["impl a", "impl b"],
            acceptance_criteria=["all pass"],
            metadata={"test_run": True, "seed": 42}
        )

        d = original.to_dict()
        self.assertIsInstance(d, dict)
        self.assertEqual(d["task_id"], "TASK-ROUNDTRIP-01")
        self.assertEqual(d["max_tokens"], 75_000)
        self.assertEqual(d["tokens"], 75_000)
        self.assertEqual(d["max_turns"], 24)
        self.assertEqual(d["turns"], 24)
        self.assertAlmostEqual(d["reserve_ratio"], 0.15)
        self.assertEqual(d["usable_tokens"], original.usable_tokens)
        self.assertEqual(d["reserve_tokens"], original.reserve_tokens)

        restored = TaskEnvelope.from_dict(d)
        self.assertEqual(restored.task_id, original.task_id)
        self.assertEqual(restored.max_tokens, original.max_tokens)
        self.assertEqual(restored.max_turns, original.max_turns)
        self.assertAlmostEqual(restored.reserve_ratio, original.reserve_ratio)
        self.assertEqual(restored.usable_tokens, original.usable_tokens)
        self.assertEqual(restored.reserve_tokens, original.reserve_tokens)
        self.assertEqual(restored.in_scope, original.in_scope)
        self.assertEqual(restored.acceptance_criteria, original.acceptance_criteria)
        self.assertEqual(restored.metadata, original.metadata)

    def test_json_serialization_roundtrip(self):
        """Assert JSON serialization and deserialization integrity."""
        original = TaskEnvelope(task_id="TASK-JSON-01", max_tokens=45_000, max_turns=12)
        json_str = original.to_json()
        self.assertIsInstance(json_str, str)

        restored = TaskEnvelope.from_json(json_str)
        self.assertEqual(restored.task_id, original.task_id)
        self.assertEqual(restored.max_tokens, original.max_tokens)
        self.assertEqual(restored.max_turns, original.max_turns)


# =============================================================================
# 2. GovernorProfile Tests
# =============================================================================

class TestGovernorProfileValidationAndAttributes(unittest.TestCase):
    """Tests GovernorProfile validation, pre-configured profiles, and methods."""

    def test_profile_validation_rules(self):
        """Assert GovernorProfile validates positive tokens/turns and reserve bounds."""
        # Valid profile
        p = GovernorProfile(name="custom", max_tokens=50_000, max_turns=20, reserve_ratio=0.1)
        self.assertEqual(p.name, "custom")
        self.assertEqual(p.tokens, 50_000)
        self.assertEqual(p.turns, 20)

        # Empty name
        with self.assertRaises(ValueError):
            GovernorProfile(name="", max_tokens=50_000, max_turns=20)

        # Zero tokens
        with self.assertRaises(ValueError):
            GovernorProfile(name="bad", max_tokens=0, max_turns=20)

        # Negative tokens
        with self.assertRaises(ValueError):
            GovernorProfile(name="bad", max_tokens=-1000, max_turns=20)

        # Zero turns
        with self.assertRaises(ValueError):
            GovernorProfile(name="bad", max_tokens=1000, max_turns=0)

        # Reserve ratio > 0.5
        with self.assertRaises(ValueError):
            GovernorProfile(name="bad", max_tokens=1000, max_turns=10, reserve_ratio=0.6)

        # Reserve ratio < 0.0
        with self.assertRaises(ValueError):
            GovernorProfile(name="bad", max_tokens=1000, max_turns=10, reserve_ratio=-0.1)

    def test_preconfigured_profiles_specifications(self):
        """Assert pre-configured profiles (eco, balanced, high_fidelity) attributes."""
        # Eco profile
        eco = PROFILES["eco"]
        self.assertEqual(eco.name, "eco")
        self.assertEqual(eco.max_tokens, 30_000)
        self.assertEqual(eco.max_turns, 15)
        self.assertAlmostEqual(eco.reserve_ratio, 0.1)
        self.assertEqual(eco.model_tier, "fast")
        self.assertFalse(eco.allow_delegation)
        self.assertEqual(eco.verification_rigor, "fast")
        self.assertEqual(eco.usable_tokens + eco.reserve_tokens, eco.max_tokens)

        # Balanced profile
        bal = PROFILES["balanced"]
        self.assertEqual(bal.name, "balanced")
        self.assertEqual(bal.max_tokens, 100_000)
        self.assertEqual(bal.max_turns, 30)
        self.assertAlmostEqual(bal.reserve_ratio, 0.2)
        self.assertEqual(bal.model_tier, "standard")
        self.assertTrue(bal.allow_delegation)
        self.assertEqual(bal.verification_rigor, "standard")
        self.assertEqual(bal.usable_tokens + bal.reserve_tokens, bal.max_tokens)

        # High-Fidelity profile
        hifi = PROFILES["high_fidelity"]
        self.assertEqual(hifi.name, "high_fidelity")
        self.assertEqual(hifi.max_tokens, 250_000)
        self.assertEqual(hifi.max_turns, 60)
        self.assertAlmostEqual(hifi.reserve_ratio, 0.25)
        self.assertEqual(hifi.model_tier, "reasoning")
        self.assertTrue(hifi.allow_delegation)
        self.assertEqual(hifi.verification_rigor, "rigorous")
        self.assertEqual(hifi.usable_tokens + hifi.reserve_tokens, hifi.max_tokens)

    def test_profile_create_envelope_helper(self):
        """Assert profile.create_envelope creates a properly bound TaskEnvelope."""
        profile = PROFILES["balanced"]
        env = profile.create_envelope(task_id="TASK-PRODUCED-01")

        self.assertEqual(env.task_id, "TASK-PRODUCED-01")
        self.assertEqual(env.max_tokens, profile.max_tokens)
        self.assertEqual(env.max_turns, profile.max_turns)
        self.assertAlmostEqual(env.reserve_ratio, profile.reserve_ratio)
        self.assertEqual(env.profile, profile.name)

        # With explicit overrides
        env_override = profile.create_envelope(
            task_id="TASK-OVERRIDE",
            max_tokens=60_000,
            domain="PERCEPTION"
        )
        self.assertEqual(env_override.max_tokens, 60_000)
        self.assertEqual(env_override.domain, "PERCEPTION")
        self.assertEqual(env_override.max_turns, profile.max_turns)

    def test_profile_serialization_roundtrip(self):
        """Assert GovernorProfile serialization to and from dict and JSON."""
        original = PROFILES["eco"]
        d = original.to_dict()
        restored = GovernorProfile.from_dict(d)

        self.assertEqual(restored.name, original.name)
        self.assertEqual(restored.max_tokens, original.max_tokens)
        self.assertEqual(restored.max_turns, original.max_turns)
        self.assertAlmostEqual(restored.reserve_ratio, original.reserve_ratio)
        self.assertEqual(restored.model_tier, original.model_tier)

        json_str = original.to_json()
        restored_json = GovernorProfile.from_json(json_str)
        self.assertEqual(restored_json.name, original.name)


# =============================================================================
# 3. get_profile Resolver Tests
# =============================================================================

class TestGetProfileResolver(unittest.TestCase):
    """Tests case-insensitivity, normalization, and error handling for get_profile."""

    def test_case_insensitive_resolution(self):
        """Assert get_profile correctly resolves diverse casings and separators."""
        # Eco variants
        self.assertIs(get_profile("eco"), PROFILE_ECO)
        self.assertIs(get_profile("ECO"), PROFILE_ECO)
        self.assertIs(get_profile("Eco"), PROFILE_ECO)
        self.assertIs(get_profile(" economy "), PROFILE_ECO)

        # Balanced variants
        self.assertIs(get_profile("balanced"), PROFILE_BALANCED)
        self.assertIs(get_profile("BALANCED"), PROFILE_BALANCED)
        self.assertIs(get_profile("Balanced"), PROFILE_BALANCED)
        self.assertIs(get_profile(" default "), PROFILE_BALANCED)
        self.assertIs(get_profile(" standard "), PROFILE_BALANCED)

        # High fidelity variants
        self.assertIs(get_profile("high_fidelity"), PROFILE_HIGH_FIDELITY)
        self.assertIs(get_profile("HIGH_FIDELITY"), PROFILE_HIGH_FIDELITY)
        self.assertIs(get_profile("high-fidelity"), PROFILE_HIGH_FIDELITY)
        self.assertIs(get_profile("HIGH-FIDELITY"), PROFILE_HIGH_FIDELITY)
        self.assertIs(get_profile("High Fidelity"), PROFILE_HIGH_FIDELITY)
        self.assertIs(get_profile("highfidelity"), PROFILE_HIGH_FIDELITY)
        self.assertIs(get_profile("hifi"), PROFILE_HIGH_FIDELITY)

    def test_pass_through_instance(self):
        """Assert passing an existing GovernorProfile returns it directly."""
        custom = GovernorProfile(name="custom_p", max_tokens=12_000, max_turns=8)
        self.assertIs(get_profile(custom), custom)
        self.assertIs(get_profile(PROFILE_ECO), PROFILE_ECO)

    def test_unknown_profile_handling(self):
        """Assert unknown profiles raise ValueError or return default."""
        with self.assertRaises(ValueError) as ctx:
            get_profile("ultra_extreme_profile")
        self.assertIn("Available profiles:", str(ctx.exception))

        # With default fallback
        fallback = get_profile("unknown_profile", default=PROFILE_BALANCED)
        self.assertIs(fallback, PROFILE_BALANCED)

    def test_invalid_type_raises_type_error(self):
        """Assert non-string/non-profile argument raises TypeError."""
        with self.assertRaises(TypeError):
            get_profile(12345) # type: ignore


# =============================================================================
# 4. GovernorDecision & Decision Mapping Tests
# =============================================================================

class TestGovernorDecisionAndMappings(unittest.TestCase):
    """Tests GovernorDecision dataclass, serialization, and decision mappings."""

    def test_decision_properties_and_status(self):
        """Assert approved/is_approved and status properties."""
        approved = GovernorDecision(approved=True, task_id="T1")
        self.assertTrue(approved.approved)
        self.assertTrue(approved.is_approved)
        self.assertEqual(approved.status, "APPROVED")

        rejected = GovernorDecision(approved=False, task_id="T2")
        self.assertFalse(rejected.approved)
        self.assertFalse(rejected.is_approved)
        self.assertEqual(rejected.status, "REJECTED")

    def test_decision_factory_methods(self):
        """Assert approve and reject factory constructors."""
        dec_app = GovernorDecision.approve(
            task_id="TASK-APPROVE",
            profile=PROFILE_BALANCED,
            allocated_tokens=80_000,
            allocated_turns=20,
            reserve_ratio=0.2
        )
        self.assertTrue(dec_app.approved)
        self.assertEqual(dec_app.task_id, "TASK-APPROVE")
        self.assertEqual(dec_app.profile_name, "balanced")
        self.assertEqual(dec_app.allocated_tokens, 80_000)
        self.assertEqual(dec_app.usable_tokens, 64_000)
        self.assertEqual(dec_app.reserve_tokens, 16_000)
        self.assertEqual(dec_app.action, "ALLOW")

        dec_rej = GovernorDecision.reject(
            task_id="TASK-REJECT",
            reason="Exceeded global concurrency spend",
            profile="eco"
        )
        self.assertFalse(dec_rej.approved)
        self.assertEqual(dec_rej.allocated_tokens, 0)
        self.assertEqual(dec_rej.action, "REJECT")
        self.assertIn("Exceeded", dec_rej.reason)

    def test_decision_serialization_roundtrip(self):
        """Assert GovernorDecision to_dict / from_dict and JSON serialization."""
        dec = GovernorDecision.approve(
            task_id="TASK-SER",
            profile="high_fidelity",
            allocated_tokens=200_000,
            allocated_turns=40,
            reserve_ratio=0.25,
            metadata={"agent": "senior-backend-engineer"}
        )

        d = dec.to_dict()
        self.assertTrue(d["approved"])
        self.assertTrue(d["is_approved"])
        self.assertEqual(d["status"], "APPROVED")
        self.assertEqual(d["allocated_tokens"], 200_000)
        self.assertEqual(d["usable_tokens"], 150_000)
        self.assertEqual(d["reserve_tokens"], 50_000)

        restored = GovernorDecision.from_dict(d)
        self.assertEqual(restored.task_id, dec.task_id)
        self.assertEqual(restored.approved, dec.approved)
        self.assertEqual(restored.allocated_tokens, dec.allocated_tokens)
        self.assertEqual(restored.usable_tokens, dec.usable_tokens)
        self.assertEqual(restored.reserve_tokens, dec.reserve_tokens)

        # JSON roundtrip
        json_str = dec.to_json()
        restored_json = GovernorDecision.from_json(json_str)
        self.assertEqual(restored_json.task_id, dec.task_id)
        self.assertEqual(restored_json.status, "APPROVED")

    def test_evaluate_decision_within_budget(self):
        """Assert requested budget within profile is approved as ALLOW."""
        envelope = TaskEnvelope(task_id="T-OK", max_tokens=40_000, max_turns=15, reserve_ratio=0.1)
        decision = evaluate_decision(envelope, profile=PROFILE_BALANCED)

        self.assertTrue(decision.approved)
        self.assertEqual(decision.action, "ALLOW")
        self.assertEqual(decision.allocated_tokens, 40_000)
        self.assertEqual(decision.allocated_turns, 15)
        self.assertEqual(decision.usable_tokens, 36_000)
        self.assertEqual(decision.reserve_tokens, 4_000)
        self.assertEqual(decision.profile_name, "balanced")

    def test_evaluate_decision_clamped_when_exceeding_non_strict(self):
        """Assert budget exceeding profile is clamped to profile caps in non-strict mode."""
        # Request 150_000 tokens when balanced profile cap is 100_000
        envelope = TaskEnvelope(task_id="T-EXCEED", max_tokens=150_000, max_turns=50, reserve_ratio=0.2)
        decision = evaluate_decision(envelope, profile="balanced", strict=False)

        self.assertTrue(decision.approved)
        self.assertEqual(decision.action, "CLAMP")
        self.assertEqual(decision.allocated_tokens, 100_000)
        self.assertEqual(decision.allocated_turns, 30)
        self.assertEqual(decision.usable_tokens, 80_000)
        self.assertEqual(decision.reserve_tokens, 20_000)
        self.assertIn("Clamped to profile balanced caps", decision.reason)

    def test_evaluate_decision_rejected_when_exceeding_strict(self):
        """Assert budget exceeding profile is rejected in strict mode."""
        envelope = TaskEnvelope(task_id="T-STRICT-REJ", max_tokens=80_000, max_turns=20)
        # Profile eco has cap 30_000 tokens, 15 turns
        decision = evaluate_decision(envelope, profile="eco", strict=True)

        self.assertFalse(decision.approved)
        self.assertEqual(decision.action, "REJECT")
        self.assertEqual(decision.status, "REJECTED")
        self.assertEqual(decision.allocated_tokens, 0)
        self.assertIn("Requested tokens (80000) exceeds profile limit (30000)", decision.reason)
        self.assertIn("Requested turns (20) exceeds profile limit (15)", decision.reason)

    def test_profile_decide_method(self):
        """Assert profile.decide(envelope) helper behaves identically to evaluate_decision."""
        profile = PROFILES["eco"]
        env = TaskEnvelope(task_id="T-DECIDE", max_tokens=20_000, max_turns=10)
        decision = profile.decide(env)

        self.assertTrue(decision.approved)
        self.assertEqual(decision.allocated_tokens, 20_000)
        self.assertEqual(decision.profile_name, "eco")


# =============================================================================
# 5. Governor Module Exports Test
# =============================================================================

class TestGovernorModuleExports(unittest.TestCase):
    """Tests module level exports from src/governor/__init__.py."""

    def test_all_symbols_present(self):
        """Assert all declared symbols in __all__ are importable from governor module."""
        expected_symbols = [
            "TaskEnvelope",
            "GovernorProfile",
            "GovernorDecision",
            "get_profile",
            "PROFILES",
            "PROFILE_ECO",
            "PROFILE_BALANCED",
            "PROFILE_HIGH_FIDELITY",
            "evaluate_decision",
        ]
        for symbol in expected_symbols:
            self.assertTrue(
                hasattr(governor_module, symbol),
                f"Symbol '{symbol}' missing from src/governor module exports"
            )
            self.assertIn(symbol, governor_module.__all__)


if __name__ == "__main__":
    unittest.main()
