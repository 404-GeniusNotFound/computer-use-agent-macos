#!/usr/bin/env python3
"""
Governor Profiles & Decisions Subsystem
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Implements:
  1. GovernorProfile dataclass with validation and serialization.
  2. Pre-configured profiles: "eco", "balanced", "high_fidelity".
  3. Case-insensitive get_profile resolver.
  4. GovernorDecision dataclass with serialization (dict and JSON).
  5. evaluate_decision helper for mapping TaskEnvelopes to decisions.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

try:
    from src.governor.envelope import TaskEnvelope
except ImportError:
    try:
        from .envelope import TaskEnvelope
    except ImportError:
        from envelope import TaskEnvelope


# =============================================================================
# 1. GovernorDecision Dataclass & Serialization
# =============================================================================

@dataclass
class GovernorDecision:
    """
    GovernorDecision:
    Represents an authoritative decision made by the Governor regarding
    a task execution request, including allocated budget and safety bounds.
    """
    approved: bool = True
    task_id: str = ""
    profile_name: str = "balanced"
    allocated_tokens: int = 0
    allocated_turns: int = 0
    reserve_tokens: int = 0
    usable_tokens: int = 0
    reason: str = "Approved within budget"
    action: str = "ALLOW"
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    max_dimension: Optional[int] = None
    image_quality: Optional[int] = None
    visible_only: bool = False
    minimum_batch_size: int = 1
    force_batching: bool = False
    verification_reserve_locked: bool = False
    state: str = "GREEN"

    def __init__(
        self,
        approved: bool = True,
        task_id: str = "",
        profile_name: str = "balanced",
        allocated_tokens: int = 0,
        allocated_turns: int = 0,
        reserve_tokens: int = 0,
        usable_tokens: int = 0,
        reason: str = "Approved within budget",
        action: str = "ALLOW",
        metadata: Optional[Dict[str, Any]] = None,
        timestamp: Optional[float] = None,
        is_approved: Optional[bool] = None,
        max_dimension: Optional[int] = None,
        image_quality: Optional[int] = None,
        visible_only: bool = False,
        minimum_batch_size: int = 1,
        force_batching: bool = False,
        verification_reserve_locked: bool = False,
        state: str = "GREEN",
        remaining_tokens: Optional[int] = None,
        **kwargs: Any
    ) -> None:
        self.approved = is_approved if is_approved is not None else approved
        self.task_id = task_id
        self.profile_name = profile_name
        self.allocated_tokens = allocated_tokens
        self.allocated_turns = allocated_turns
        self.reserve_tokens = reserve_tokens
        self.usable_tokens = usable_tokens
        self.reason = reason
        self.action = action
        self.max_dimension = max_dimension
        self.image_quality = image_quality
        self.visible_only = visible_only
        self.minimum_batch_size = minimum_batch_size
        self.force_batching = force_batching
        self.verification_reserve_locked = verification_reserve_locked
        self.state = state

        meta = dict(metadata) if metadata is not None else {}
        if kwargs:
            meta.update(kwargs)
        if remaining_tokens is not None:
            meta["remaining_tokens"] = remaining_tokens
        self.metadata = meta
        self.timestamp = timestamp if timestamp is not None else time.time()

    @property
    def is_approved(self) -> bool:
        """Convenience boolean property for decision approval."""
        return self.approved

    @property
    def status(self) -> str:
        """Standard string representation of decision status: APPROVED or REJECTED."""
        return "APPROVED" if self.approved else "REJECTED"

    @property
    def quality(self) -> Optional[int]:
        """Convenience alias for image_quality."""
        return self.image_quality

    @property
    def format(self) -> Optional[str]:
        """Image format specified in metadata or policy."""
        return self.metadata.get("format")

    def to_dict(self) -> Dict[str, Any]:
        """Serializes the decision to a plain dictionary."""
        return {
            "approved": self.approved,
            "is_approved": self.approved,
            "status": self.status,
            "task_id": self.task_id,
            "profile_name": self.profile_name,
            "allocated_tokens": self.allocated_tokens,
            "allocated_turns": self.allocated_turns,
            "reserve_tokens": self.reserve_tokens,
            "usable_tokens": self.usable_tokens,
            "reason": self.reason,
            "action": self.action,
            "max_dimension": self.max_dimension,
            "image_quality": self.image_quality,
            "visible_only": self.visible_only,
            "minimum_batch_size": self.minimum_batch_size,
            "force_batching": self.force_batching,
            "verification_reserve_locked": self.verification_reserve_locked,
            "state": self.state,
            "metadata": dict(self.metadata),
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> GovernorDecision:
        """Constructs a GovernorDecision from a dictionary."""
        if not isinstance(data, dict):
            raise TypeError(f"from_dict expected dict, got {type(data).__name__}")
        
        approved = data.get("approved")
        if approved is None:
            approved = data.get("is_approved", True)

        return cls(
            approved=bool(approved),
            task_id=data.get("task_id", ""),
            profile_name=data.get("profile_name", "balanced"),
            allocated_tokens=data.get("allocated_tokens", 0),
            allocated_turns=data.get("allocated_turns", 0),
            reserve_tokens=data.get("reserve_tokens", 0),
            usable_tokens=data.get("usable_tokens", 0),
            reason=data.get("reason", "Approved within budget"),
            action=data.get("action", "ALLOW"),
            max_dimension=data.get("max_dimension"),
            image_quality=data.get("image_quality"),
            visible_only=data.get("visible_only", False),
            minimum_batch_size=data.get("minimum_batch_size", 1),
            force_batching=data.get("force_batching", False),
            verification_reserve_locked=data.get("verification_reserve_locked", False),
            state=data.get("state", "GREEN"),
            metadata=data.get("metadata") or {},
            timestamp=data.get("timestamp"),
        )

    def to_json(self, indent: Optional[int] = None) -> str:
        """Serializes the decision to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_json(cls, json_str: str) -> GovernorDecision:
        """Constructs a GovernorDecision from a JSON string."""
        return cls.from_dict(json.loads(json_str))

    @classmethod
    def approve(
        cls,
        task_id: str,
        profile: Union[GovernorProfile, str] = "balanced",
        allocated_tokens: int = 100_000,
        allocated_turns: int = 30,
        reserve_ratio: float = 0.1,
        reason: str = "Approved within budget",
        action: str = "ALLOW",
        **kwargs: Any
    ) -> GovernorDecision:
        """Factory method to create an approved decision."""
        profile_name = profile.name if isinstance(profile, GovernorProfile) else str(profile)
        usable = int(allocated_tokens * (1.0 - reserve_ratio))
        reserve = allocated_tokens - usable
        return cls(
            approved=True,
            task_id=task_id,
            profile_name=profile_name,
            allocated_tokens=allocated_tokens,
            allocated_turns=allocated_turns,
            reserve_tokens=reserve,
            usable_tokens=usable,
            reason=reason,
            action=action,
            **kwargs
        )

    @classmethod
    def reject(
        cls,
        task_id: str,
        reason: str,
        profile: Union[GovernorProfile, str] = "balanced",
        action: str = "REJECT",
        **kwargs: Any
    ) -> GovernorDecision:
        """Factory method to create a rejected decision."""
        profile_name = profile.name if isinstance(profile, GovernorProfile) else str(profile)
        return cls(
            approved=False,
            task_id=task_id,
            profile_name=profile_name,
            allocated_tokens=0,
            allocated_turns=0,
            reserve_tokens=0,
            usable_tokens=0,
            reason=reason,
            action=action,
            **kwargs
        )


# =============================================================================
# 2. GovernorProfile Dataclass
# =============================================================================

@dataclass
class GovernorProfile:
    """
    GovernorProfile:
    Defines baseline budget caps, safety buffers, and execution characteristics
    for different workload tiers.
    """
    name: str
    max_tokens: int
    max_turns: int
    reserve_ratio: float = 0.1
    description: str = ""
    temperature: float = 0.2
    model_tier: str = "standard"
    allow_delegation: bool = True
    verification_rigor: str = "standard"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Validates profile attributes strictly."""
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"Profile name must be a non-empty string, got {self.name!r}")

        # Validate max_tokens
        if isinstance(self.max_tokens, bool) or not isinstance(self.max_tokens, (int, float)):
            raise TypeError(f"max_tokens must be an integer > 0, got {type(self.max_tokens).__name__}")
        if int(self.max_tokens) != self.max_tokens or self.max_tokens <= 0:
            raise ValueError(f"max_tokens must be a positive integer (> 0), got {self.max_tokens}")
        self.max_tokens = int(self.max_tokens)

        # Validate max_turns
        if isinstance(self.max_turns, bool) or not isinstance(self.max_turns, (int, float)):
            raise TypeError(f"max_turns must be an integer > 0, got {type(self.max_turns).__name__}")
        if int(self.max_turns) != self.max_turns or self.max_turns <= 0:
            raise ValueError(f"max_turns must be a positive integer (> 0), got {self.max_turns}")
        self.max_turns = int(self.max_turns)

        # Validate reserve_ratio
        if isinstance(self.reserve_ratio, bool) or not isinstance(self.reserve_ratio, (int, float)):
            raise TypeError(f"reserve_ratio must be a numeric float, got {type(self.reserve_ratio).__name__}")
        reserve_val = float(self.reserve_ratio)
        if reserve_val < 0.0 or reserve_val > 0.5:
            raise ValueError(f"reserve_ratio must be within [0.0, 0.5], got {self.reserve_ratio}")
        self.reserve_ratio = reserve_val

    @property
    def tokens(self) -> int:
        """Alias for max_tokens."""
        return self.max_tokens

    @property
    def turns(self) -> int:
        """Alias for max_turns."""
        return self.max_turns

    @property
    def usable_tokens(self) -> int:
        """Usable token capacity after reserve buffer."""
        return int(self.max_tokens * (1.0 - self.reserve_ratio))

    @property
    def reserve_tokens(self) -> int:
        """Tokens reserved as safety margin."""
        return self.max_tokens - self.usable_tokens

    def create_envelope(self, task_id: str, **overrides: Any) -> TaskEnvelope:
        """
        Creates a TaskEnvelope configured according to this profile with optional overrides.
        """
        envelope_args: Dict[str, Any] = {
            "task_id": task_id,
            "max_tokens": self.max_tokens,
            "max_turns": self.max_turns,
            "reserve_ratio": self.reserve_ratio,
            "profile": self.name,
        }
        envelope_args.update(overrides)
        return TaskEnvelope(**envelope_args)

    def decide(self, envelope: TaskEnvelope, strict: bool = False) -> GovernorDecision:
        """Convenience method to evaluate a TaskEnvelope against this profile."""
        return evaluate_decision(envelope, profile=self, strict=strict)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes profile to dictionary."""
        return {
            "name": self.name,
            "max_tokens": self.max_tokens,
            "tokens": self.max_tokens,
            "max_turns": self.max_turns,
            "turns": self.max_turns,
            "reserve_ratio": self.reserve_ratio,
            "usable_tokens": self.usable_tokens,
            "reserve_tokens": self.reserve_tokens,
            "description": self.description,
            "temperature": self.temperature,
            "model_tier": self.model_tier,
            "allow_delegation": self.allow_delegation,
            "verification_rigor": self.verification_rigor,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> GovernorProfile:
        """Constructs a GovernorProfile from a dictionary."""
        if not isinstance(data, dict):
            raise TypeError(f"from_dict expected dict, got {type(data).__name__}")
        
        max_tokens = data.get("max_tokens")
        if max_tokens is None:
            max_tokens = data.get("tokens")
        if max_tokens is None:
            raise ValueError("max_tokens or tokens is required")

        max_turns = data.get("max_turns")
        if max_turns is None:
            max_turns = data.get("turns")
        if max_turns is None:
            raise ValueError("max_turns or turns is required")

        return cls(
            name=data.get("name", "custom"),
            max_tokens=max_tokens,
            max_turns=max_turns,
            reserve_ratio=data.get("reserve_ratio", 0.1),
            description=data.get("description", ""),
            temperature=data.get("temperature", 0.2),
            model_tier=data.get("model_tier", "standard"),
            allow_delegation=data.get("allow_delegation", True),
            verification_rigor=data.get("verification_rigor", "standard"),
            metadata=data.get("metadata") or {},
        )

    def to_json(self, indent: Optional[int] = None) -> str:
        """Serializes profile to JSON."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_json(cls, json_str: str) -> GovernorProfile:
        """Constructs profile from JSON."""
        return cls.from_dict(json.loads(json_str))


# =============================================================================
# 3. Pre-Configured Governor Profiles
# =============================================================================

PROFILE_ECO = GovernorProfile(
    name="eco",
    max_tokens=30_000,
    max_turns=15,
    reserve_ratio=0.1,
    description="Lightweight, token-conserving execution profile for fast, low-cost tasks",
    temperature=0.1,
    model_tier="fast",
    allow_delegation=False,
    verification_rigor="fast",
)

PROFILE_BALANCED = GovernorProfile(
    name="balanced",
    max_tokens=100_000,
    max_turns=30,
    reserve_ratio=0.2,
    description="Default standard profile balancing reasoning depth, safety reserve, and token budget",
    temperature=0.2,
    model_tier="standard",
    allow_delegation=True,
    verification_rigor="standard",
)

PROFILE_HIGH_FIDELITY = GovernorProfile(
    name="high_fidelity",
    max_tokens=250_000,
    max_turns=60,
    reserve_ratio=0.25,
    description="High-depth reasoning profile with generous budget for complex multi-step tasks",
    temperature=0.3,
    model_tier="reasoning",
    allow_delegation=True,
    verification_rigor="rigorous",
)

PROFILES: Dict[str, GovernorProfile] = {
    "eco": PROFILE_ECO,
    "balanced": PROFILE_BALANCED,
    "high_fidelity": PROFILE_HIGH_FIDELITY,
}


# =============================================================================
# 4. Profile Resolver (Case-Insensitive)
# =============================================================================

def get_profile(
    name: Union[str, GovernorProfile],
    default: Optional[GovernorProfile] = None
) -> GovernorProfile:
    """
    Resolves a GovernorProfile by name in a case-insensitive manner.
    Accepts hyphens, underscores, or spaces (e.g., high-fidelity, HIGH_FIDELITY, High Fidelity).
    """
    if isinstance(name, GovernorProfile):
        return name

    if not isinstance(name, str):
        if default is not None:
            return default
        raise TypeError(f"Profile name must be a string or GovernorProfile, got {type(name).__name__}")

    normalized = name.strip().lower().replace("-", "_").replace(" ", "_")

    if normalized in PROFILES:
        return PROFILES[normalized]

    # Alias synonyms
    alias_map: Dict[str, str] = {
        "highfidelity": "high_fidelity",
        "hifi": "high_fidelity",
        "economy": "eco",
        "default": "balanced",
        "standard": "balanced",
    }

    if normalized in alias_map and alias_map[normalized] in PROFILES:
        return PROFILES[alias_map[normalized]]

    if default is not None:
        return default

    available = ", ".join(sorted(PROFILES.keys()))
    raise ValueError(f"Unknown governor profile '{name}'. Available profiles: {available}")


# =============================================================================
# 5. Decision Mapping & Evaluation Helper
# =============================================================================

def evaluate_decision(
    envelope: TaskEnvelope,
    profile: Optional[Union[GovernorProfile, str]] = None,
    strict: bool = False
) -> GovernorDecision:
    """
    Evaluates a TaskEnvelope against a GovernorProfile to produce an authoritative GovernorDecision.
    
    If profile is omitted, resolves envelope.profile.
    If strict=True:
      Rejects the task if requested budget exceeds profile limits.
    If strict=False:
      Clamps the allocated budget to the profile limits with action='CLAMP'.
    """
    if profile is None:
        prof = get_profile(envelope.profile, default=PROFILE_BALANCED)
    elif isinstance(profile, str):
        prof = get_profile(profile)
    else:
        prof = profile

    # Check limits
    token_exceeded = envelope.max_tokens > prof.max_tokens
    turn_exceeded = envelope.max_turns > prof.max_turns

    if strict and (token_exceeded or turn_exceeded):
        reasons = []
        if token_exceeded:
            reasons.append(f"Requested tokens ({envelope.max_tokens}) exceeds profile limit ({prof.max_tokens})")
        if turn_exceeded:
            reasons.append(f"Requested turns ({envelope.max_turns}) exceeds profile limit ({prof.max_turns})")
        return GovernorDecision.reject(
            task_id=envelope.task_id,
            reason="; ".join(reasons),
            profile=prof,
            action="REJECT"
        )

    # Allocate budget (clamped if exceeding, otherwise requested)
    allocated_tokens = min(envelope.max_tokens, prof.max_tokens)
    allocated_turns = min(envelope.max_turns, prof.max_turns)
    
    # Reserve ratio comes from envelope (bounded in [0.0, 0.5])
    effective_reserve_ratio = envelope.reserve_ratio
    usable = int(allocated_tokens * (1.0 - effective_reserve_ratio))
    reserve = allocated_tokens - usable

    action = "CLAMP" if (token_exceeded or turn_exceeded) else "ALLOW"
    reason = (
        f"Clamped to profile {prof.name} caps ({allocated_tokens} tokens, {allocated_turns} turns)"
        if action == "CLAMP"
        else f"Approved within {prof.name} profile budget"
    )

    return GovernorDecision(
        approved=True,
        task_id=envelope.task_id,
        profile_name=prof.name,
        allocated_tokens=allocated_tokens,
        allocated_turns=allocated_turns,
        reserve_tokens=reserve,
        usable_tokens=usable,
        reason=reason,
        action=action,
        metadata={
            "requested_tokens": envelope.max_tokens,
            "requested_turns": envelope.max_turns,
            "profile_model_tier": prof.model_tier,
            "profile_verification_rigor": prof.verification_rigor,
            "reserve_ratio": effective_reserve_ratio,
        }
    )
