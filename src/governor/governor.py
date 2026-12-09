#!/usr/bin/env python3
"""
Governor Subsystem - Pure Policy Engine
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Implements Governor:
  - Initialized with TaskEnvelope (and resolves GovernorProfile via get_profile).
  - Deterministic state machine: GREEN (<=50% burn), AMBER (50-80%), RED (>80%), EXHAUSTED (>=100%).
  - Verification reserve locking: When in RED or remaining <= reserve_tokens, lock remaining budget
    exclusively for verification assertions; reject or clamp non-verification steps.
  - decide(is_verification: bool = False) -> GovernorDecision returning dynamic max_dimension,
    image_quality, visible_only, minimum_batch_size, force_batching, verification_reserve_locked, state.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional, Union

try:
    from src.governor.envelope import TaskEnvelope
    from src.governor.odometer import Odometer
    from src.governor.profiles import GovernorDecision, GovernorProfile, get_profile, PROFILE_BALANCED
except ImportError:
    try:
        from .envelope import TaskEnvelope
        from .odometer import Odometer
        from .profiles import GovernorDecision, GovernorProfile, get_profile, PROFILE_BALANCED
    except ImportError:
        from envelope import TaskEnvelope
        from odometer import Odometer
        from profiles import GovernorDecision, GovernorProfile, get_profile, PROFILE_BALANCED


DEFAULT_POLICY_MATRIX: Dict[str, Dict[str, Dict[str, Any]]] = {
    "eco": {
        "GREEN": {
            "max_dimension": 1024,
            "image_quality": 75,
            "visible_only": True,
            "minimum_batch_size": 2,
            "force_batching": False,
        },
        "AMBER": {
            "max_dimension": 768,
            "image_quality": 60,
            "visible_only": True,
            "minimum_batch_size": 3,
            "force_batching": True,
        },
        "RED": {
            "max_dimension": 512,
            "image_quality": 40,
            "visible_only": True,
            "minimum_batch_size": 5,
            "force_batching": True,
        },
        "EXHAUSTED": {
            "max_dimension": 384,
            "image_quality": 30,
            "visible_only": True,
            "minimum_batch_size": 5,
            "force_batching": True,
        },
    },
    "balanced": {
        "GREEN": {
            "max_dimension": 1280,
            "image_quality": 85,
            "visible_only": True,
            "minimum_batch_size": 1,
            "force_batching": False,
        },
        "AMBER": {
            "max_dimension": 1024,
            "image_quality": 70,
            "visible_only": True,
            "minimum_batch_size": 2,
            "force_batching": True,
        },
        "RED": {
            "max_dimension": 768,
            "image_quality": 50,
            "visible_only": True,
            "minimum_batch_size": 4,
            "force_batching": True,
        },
        "EXHAUSTED": {
            "max_dimension": 512,
            "image_quality": 30,
            "visible_only": True,
            "minimum_batch_size": 4,
            "force_batching": True,
        },
    },
    "high_fidelity": {
        "GREEN": {
            "max_dimension": 1920,
            "image_quality": 95,
            "visible_only": True,
            "minimum_batch_size": 1,
            "force_batching": False,
        },
        "AMBER": {
            "max_dimension": 1280,
            "image_quality": 80,
            "visible_only": True,
            "minimum_batch_size": 2,
            "force_batching": False,
        },
        "RED": {
            "max_dimension": 1024,
            "image_quality": 60,
            "visible_only": True,
            "minimum_batch_size": 3,
            "force_batching": True,
        },
        "EXHAUSTED": {
            "max_dimension": 768,
            "image_quality": 40,
            "visible_only": True,
            "minimum_batch_size": 3,
            "force_batching": True,
        },
    },
}


class Governor:
    """
    Governor:
    Pure policy engine controlling agent budget consumption, multimodal downscaling,
    action batching, and verification reserve locking.
    """

    def __init__(
        self,
        envelope: TaskEnvelope,
        profile: Optional[Union[str, GovernorProfile]] = None,
        odometer: Optional[Odometer] = None,
        policy_matrix: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not isinstance(envelope, TaskEnvelope):
            raise TypeError(f"envelope must be a TaskEnvelope, got {type(envelope).__name__}")
        self.envelope = envelope

        # Resolve GovernorProfile (explicit argument overrides envelope.profile)
        if profile is not None:
            self.profile = get_profile(profile)
        else:
            self.profile = get_profile(envelope.profile, default=PROFILE_BALANCED)

        # Initialize or assign Odometer
        if odometer is not None:
            if not isinstance(odometer, Odometer):
                raise TypeError(f"odometer must be an Odometer instance, got {type(odometer).__name__}")
            self.odometer = odometer
        else:
            self.odometer = Odometer(
                max_tokens=self.envelope.max_tokens,
                max_turns=self.envelope.max_turns,
                reserve_tokens=self.envelope.reserve_tokens,
            )

        self.policy_matrix = policy_matrix or DEFAULT_POLICY_MATRIX

    @property
    def state(self) -> str:
        """Current operational state: GREEN | AMBER | RED | EXHAUSTED."""
        return self.odometer.state

    @property
    def verification_reserve_locked(self) -> bool:
        """
        Verification reserve locking condition:
        Active when in RED or EXHAUSTED state, or when remaining tokens drop below reserve tokens.
        """
        return (
            (self.odometer.state in ("RED", "EXHAUSTED"))
            or (self.odometer.remaining_tokens <= self.envelope.reserve_tokens)
        )

    @property
    def is_locked(self) -> bool:
        """Alias for verification_reserve_locked."""
        return self.verification_reserve_locked

    @property
    def remaining_tokens(self) -> int:
        """Remaining token budget."""
        return self.odometer.remaining_tokens

    @property
    def total_tokens_used(self) -> int:
        """Cumulative tokens consumed."""
        return self.odometer.total_tokens_used

    @property
    def burn_percentage(self) -> float:
        """Percentage of total tokens consumed [0.0 - 100.0%]."""
        return self.odometer.burn_percentage

    @property
    def turns_used(self) -> int:
        """Turns executed so far."""
        return self.odometer.turns_used

    @property
    def max_turns(self) -> int:
        """Maximum allowable turns."""
        return self.odometer.max_turns

    @property
    def max_tokens(self) -> int:
        """Maximum allowable tokens."""
        return self.odometer.max_tokens

    def record_turn(
        self,
        tokens_delta: int = 0,
        exact: bool = False,
        image_tokens: int = 0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Records a turn consumption into the underlying odometer and updates governor accounting.
        """
        return self.odometer.record_turn(
            tokens_delta=tokens_delta,
            exact=exact,
            image_tokens=image_tokens,
            metadata=metadata,
        )

    def get_policy_for_state(self, state: Optional[str] = None) -> Dict[str, Any]:
        """
        Retrieves dynamic downscaling, batching, and pruning policy for the current or specified state.
        """
        st = state or self.state
        prof_name = self.profile.name if self.profile.name in self.policy_matrix else "balanced"
        prof_matrix = self.policy_matrix.get(prof_name, self.policy_matrix.get("balanced", {}))
        return prof_matrix.get(st, prof_matrix.get("GREEN", {}))

    def decide(self, is_verification: bool = False, **overrides: Any) -> GovernorDecision:
        """
        Authoritative decision evaluator:
        Returns a GovernorDecision with dynamic sensory limits, batch constraints,
        reserve locking status, and execution allowance.
        """
        current_state = self.state
        is_locked = self.verification_reserve_locked

        # Dynamic sensory & batch policy
        base_policy = self.get_policy_for_state(current_state).copy()
        base_policy.update(overrides)

        max_dimension = base_policy.get("max_dimension")
        image_quality = base_policy.get("image_quality")
        visible_only = base_policy.get("visible_only", False)
        format_val = base_policy.get("format")
        minimum_batch_size = base_policy.get("minimum_batch_size", 1)
        force_batching = base_policy.get("force_batching", False)

        # Decision logic
        if current_state == "EXHAUSTED":
            approved = False
            action = "REJECT"
            reason = "Execution halted: budget exhausted (100% tokens burned or turns limit reached)"
        elif is_locked:
            if not is_verification:
                approved = False
                action = "REJECT"
                reason = "Verification reserve locked: budget reserved exclusively for verification assertions; non-verification operation rejected"
            else:
                approved = True
                action = "ALLOW"
                reason = "Approved for verification assertion within locked reserve"
        else:
            approved = True
            action = "ALLOW"
            reason = f"Approved within budget (state={current_state})"

        return GovernorDecision(
            approved=approved,
            task_id=self.envelope.task_id,
            profile_name=self.profile.name,
            allocated_tokens=self.envelope.max_tokens,
            allocated_turns=self.envelope.max_turns,
            reserve_tokens=self.envelope.reserve_tokens,
            usable_tokens=self.envelope.usable_tokens,
            remaining_tokens=self.odometer.remaining_tokens,
            reason=reason,
            action=action,
            max_dimension=max_dimension,
            image_quality=image_quality,
            visible_only=visible_only,
            minimum_batch_size=minimum_batch_size,
            force_batching=force_batching,
            verification_reserve_locked=is_locked,
            format=format_val,
            state=current_state,
            metadata={
                "burn_percentage": round(self.odometer.burn_percentage, 2),
                "total_tokens_used": self.odometer.total_tokens_used,
                "remaining_tokens": self.odometer.remaining_tokens,
                "turns_used": self.odometer.turns_used,
                "max_turns": self.odometer.max_turns,
                "measurement_quality": self.odometer.measurement_quality,
                "is_verification": is_verification,
            },
        )

    def preflight(self) -> GovernorDecision:
        """Convenience alias for initial preflight decision before execution begins."""
        return self.decide(is_verification=False)

    def to_compact_dict(self) -> Dict[str, Any]:
        """Returns compact dictionary of governor status."""
        return {
            "task_id": self.envelope.task_id,
            "profile": self.profile.name,
            "state": self.state,
            "verification_reserve_locked": self.verification_reserve_locked,
            "odometer": self.odometer.to_compact_dict(),
        }

    def to_dict(self) -> Dict[str, Any]:
        """Returns full dictionary representation of Governor."""
        return {
            "task_id": self.envelope.task_id,
            "profile": self.profile.to_dict(),
            "envelope": self.envelope.to_dict(),
            "state": self.state,
            "verification_reserve_locked": self.verification_reserve_locked,
            "odometer": self.odometer.to_dict(),
        }
