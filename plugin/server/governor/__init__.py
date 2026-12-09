#!/usr/bin/env python3
"""
Governor Subsystem
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Exports core execution contract, budget governor profiles, odometer accounting, and decision engine.
"""

from .envelope import TaskEnvelope
from .profiles import (
    GovernorProfile,
    GovernorDecision,
    get_profile,
    PROFILES,
    PROFILE_ECO,
    PROFILE_BALANCED,
    PROFILE_HIGH_FIDELITY,
    evaluate_decision,
)
from .odometer import Odometer, TokenEstimator, PreFlightEstimate, PreFlightEstimator
from .governor import Governor
from .middleware import GovernorMiddleware

__all__ = [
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
    "PreFlightEstimate",
    "PreFlightEstimator",
    "Governor",
    "GovernorMiddleware",
]
