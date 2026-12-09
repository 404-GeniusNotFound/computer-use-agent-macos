#!/usr/bin/env python3
"""
Governor Middleware Subsystem - MCP Interception & Sensory Budget Enforcement
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Implements GovernorMiddleware:
  - Initialized with an active Governor (or creates a default Governor with TaskEnvelope).
  - set_envelope(envelope: TaskEnvelope) and reset() methods.
  - before_tool_call(tool_name: str, arguments: Dict[str, Any]) -> Tuple[bool, Dict[str, Any], Optional[str]]:
      * Detects is_verification (e.g. mode='verify', vqa_gate=True, or tool name contains 'verify').
      * Calls governor.decide(is_verification=is_verification).
      * If decision rejected: returns (False, arguments, decision.reason).
      * If approved: injects policy parameters into arguments when omitted or exceeding bounds:
          - for sensory tools ('antigravity_sensor', 'antigravity_capture_screen'): injects max_dimension, quality, format, visible_only from decision.
      * Returns (True, modified_arguments, None).
  - after_tool_call(tool_name: str, arguments: Dict[str, Any], result: Any, exact_tokens: Optional[int] = None) -> Any:
      * Computes token spend: uses exact_tokens if provided; else estimates text tokens via TokenEstimator.estimate_text_tokens(json.dumps(arguments) + json.dumps(result)) plus image tokens from result width/height if present.
      * Records delta in governor.odometer.record_turn(...).
      * Attaches compact odometer dictionary (governor.odometer.to_compact_dict()) to result (if dict or structured response) under key 'odometer'.
      * Returns modified result.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple, Union

try:
    from src.governor.envelope import TaskEnvelope
    from src.governor.governor import Governor
    from src.governor.odometer import Odometer, TokenEstimator
    from src.governor.profiles import GovernorDecision
except ImportError:
    try:
        from .envelope import TaskEnvelope
        from .governor import Governor
        from .odometer import Odometer, TokenEstimator
        from .profiles import GovernorDecision
    except ImportError:
        from envelope import TaskEnvelope
        from governor import Governor
        from odometer import Odometer, TokenEstimator
        from profiles import GovernorDecision


SENSORY_TOOLS = {
    "antigravity_sensor",
    "antigravity_capture_screen",
    "antigravity_see",
    "capture_screen",
}

STRUCTURAL_LIMITS = {
    "eco": {"max_elements": 20, "max_output_chars": 2_000, "max_output_tokens": 400},
    "balanced": {"max_elements": 40, "max_output_chars": 4_000, "max_output_tokens": 800},
    "high_fidelity": {"max_elements": 80, "max_output_chars": 8_000, "max_output_tokens": 1_600},
}

STATE_LIMIT_FACTORS = {"GREEN": 1.0, "AMBER": 0.65, "RED": 0.35, "EXHAUSTED": 0.0}


class GovernorMiddleware:
    """
    GovernorMiddleware:
    Enforces budgetary constraints, multimodal parameter downscaling, action batching,
    and odometer telemetry across MCP tool invocations.
    """

    _instance: Optional[GovernorMiddleware] = None

    @classmethod
    def get_instance(cls, envelope: Optional[TaskEnvelope] = None) -> GovernorMiddleware:
        """Process-wide singleton accessor for GovernorMiddleware."""
        if cls._instance is None:
            cls._instance = cls(envelope=envelope)
        elif envelope is not None:
            cls._instance.set_envelope(envelope)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Resets the process-wide singleton."""
        if cls._instance is not None:
            cls._instance.reset()
        else:
            cls._instance = cls()

    def __init__(
        self,
        governor: Optional[Governor] = None,
        envelope: Optional[TaskEnvelope] = None,
    ) -> None:
        self.is_active: bool = (governor is not None or envelope is not None)
        if governor is not None:
            if not isinstance(governor, Governor):
                raise TypeError(f"governor must be a Governor instance, got {type(governor).__name__}")
            self.governor = governor
        elif envelope is not None:
            if not isinstance(envelope, TaskEnvelope):
                raise TypeError(f"envelope must be a TaskEnvelope instance, got {type(envelope).__name__}")
            self.governor = Governor(envelope=envelope)
        else:
            default_envelope = TaskEnvelope(
                task_id="default-mcp-session",
                max_tokens=1_000_000,
                max_turns=10_000,
                reserve_ratio=0.1,
                profile="balanced",
            )
            self.governor = Governor(envelope=default_envelope)

    @property
    def odometer(self) -> Odometer:
        """Underlying odometer reference."""
        return self.governor.odometer

    @property
    def envelope(self) -> TaskEnvelope:
        """Active task envelope."""
        return self.governor.envelope

    @property
    def state(self) -> str:
        """Current governor state (GREEN, AMBER, RED, EXHAUSTED)."""
        return self.governor.state

    def set_envelope(self, envelope: TaskEnvelope) -> None:
        """
        Updates the active task envelope and reinitializes governor.
        """
        if not isinstance(envelope, TaskEnvelope):
            raise TypeError(f"envelope must be a TaskEnvelope, got {type(envelope).__name__}")
        self.governor = Governor(envelope=envelope)
        self.is_active = True

    def reset(self) -> None:
        """
        Resets the governor odometer and state using the current task envelope.
        """
        self.governor = Governor(envelope=self.governor.envelope)
        self.is_active = False

    def extend_budget(
        self,
        additional_tokens: Optional[int] = None,
        new_max_tokens: Optional[int] = None,
    ) -> None:
        """
        Extends token budget, recalculates odometer, and resets threshold alert flag.
        """
        if new_max_tokens is not None:
            self.envelope.max_tokens = new_max_tokens
        elif additional_tokens is not None:
            self.envelope.max_tokens += additional_tokens
        self.envelope.threshold_alerted = False
        self.odometer.max_tokens = self.envelope.max_tokens
        self.odometer.reserve_tokens = self.envelope.reserve_tokens
        self.odometer._recalculate()

    def _is_verification_call(self, tool_name: str, arguments: Dict[str, Any]) -> bool:
        """
        Detects whether a tool invocation represents a verification assertion.
        """
        if not isinstance(arguments, dict):
            arguments = {}

        mode = str(arguments.get("mode", "")).lower()
        if mode == "verify":
            return True

        if arguments.get("vqa_gate") is True:
            return True

        if arguments.get("is_verification") is True or arguments.get("verification") is True or arguments.get("verify") is True:
            return True

        name_lower = tool_name.lower()
        if "verify" in name_lower or "assertion" in name_lower:
            return True

        return False

    def before_tool_call(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        """
        Intercepts tool call prior to execution:
        - Asserts verification reserve locking and budget exhaustion.
        - Injects downscaled parameters (max_dimension, quality, format, visible_only) for sensory tools.
        Returns (approved, modified_arguments, rejection_reason).
        """
        args_copy = dict(arguments) if isinstance(arguments, dict) else {}

        if not self.is_active:
            if "envelope" in args_copy or "budget" in args_copy:
                env_data = args_copy.get("envelope") or args_copy.get("budget")
                if isinstance(env_data, TaskEnvelope):
                    self.set_envelope(env_data)
                elif isinstance(env_data, dict):
                    self.set_envelope(TaskEnvelope.from_dict(env_data))
            else:
                return (True, args_copy, None)

        is_verification = self._is_verification_call(tool_name, args_copy)

        # Synchronize odometer limits with envelope if modified
        if self.odometer.max_tokens != self.envelope.max_tokens:
            self.odometer.max_tokens = self.envelope.max_tokens
            self.odometer.reserve_tokens = self.envelope.reserve_tokens
            self.odometer._recalculate()

        # If budget is fully exhausted or turns limit reached, governor halts immediately
        if self.governor.state == "EXHAUSTED":
            decision = self.governor.decide(is_verification=is_verification)
            return (False, args_copy, decision.reason)

        decision = self.governor.decide(is_verification=is_verification)

        if not decision.approved:
            return (False, args_copy, decision.reason)

        # Policy injection for sensory tools
        if tool_name in SENSORY_TOOLS or "sensor" in tool_name or "capture_screen" in tool_name:
            # 1. max_dimension
            dec_max_dim = getattr(decision, "max_dimension", None)
            if dec_max_dim is not None:
                if "max_dimension" not in args_copy or args_copy["max_dimension"] is None:
                    args_copy["max_dimension"] = dec_max_dim
                elif args_copy["max_dimension"] > dec_max_dim:
                    args_copy["max_dimension"] = dec_max_dim

            # 2. quality (image_quality)
            dec_quality = getattr(decision, "image_quality", None)
            if dec_quality is None:
                dec_quality = getattr(decision, "quality", None)
            if dec_quality is not None:
                if "quality" not in args_copy or args_copy["quality"] is None:
                    args_copy["quality"] = dec_quality
                elif args_copy["quality"] > dec_quality:
                    args_copy["quality"] = dec_quality

            # 3. format
            dec_format = getattr(decision, "format", None)
            if dec_format is None and hasattr(decision, "metadata") and isinstance(decision.metadata, dict):
                dec_format = decision.metadata.get("format")
            if dec_format is not None:
                if "format" not in args_copy or args_copy["format"] is None:
                    args_copy["format"] = dec_format

            # 4. visible_only
            dec_visible_only = getattr(decision, "visible_only", None)
            if dec_visible_only is not None:
                if "visible_only" not in args_copy or args_copy["visible_only"] is None:
                    args_copy["visible_only"] = dec_visible_only
                elif dec_visible_only is True and not args_copy["visible_only"]:
                    args_copy["visible_only"] = True

            # 5. Structural perception payload limits. These govern serialized
            # model context independently of screenshot dimensions.
            profile_name = str(getattr(decision, "profile_name", "balanced")).lower()
            base_limits = STRUCTURAL_LIMITS.get(profile_name, STRUCTURAL_LIMITS["balanced"])
            factor = STATE_LIMIT_FACTORS.get(str(getattr(decision, "state", "GREEN")).upper(), 1.0)
            for key, base_value in base_limits.items():
                policy_limit = max(1, int(base_value * factor))
                supplied = args_copy.get(key)
                if supplied is None:
                    args_copy[key] = policy_limit
                else:
                    try:
                        args_copy[key] = min(int(supplied), policy_limit)
                    except (TypeError, ValueError):
                        args_copy[key] = policy_limit

            args_copy.setdefault("interactive_only", True)
            args_copy.setdefault("payload_mode", "compact")

        return (True, args_copy, None)

    def after_tool_call(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        result: Any,
        exact_tokens: Optional[int] = None,
    ) -> Any:
        """
        Intercepts tool call execution results:
        - Computes turn token expenditure (exact or estimated text + multimodal image tokens).
        - Updates underlying odometer.
        - Injects compact odometer dictionary into result under 'odometer' key.
        - Returns modified result.
        """
        if not self.is_active:
            return result

        exact = False
        image_tokens = 0

        if exact_tokens is not None:
            tokens_delta = max(0, int(exact_tokens))
            exact = True
        else:
            try:
                args_str = json.dumps(arguments, default=str)
            except Exception:
                args_str = str(arguments)

            try:
                res_str = json.dumps(result, default=str)
            except Exception:
                res_str = str(result)

            text_tokens = TokenEstimator.estimate_text_tokens(args_str + res_str)

            # Multimodal image token estimation from result width/height if present
            width = None
            height = None
            if isinstance(result, dict):
                width = result.get("width")
                height = result.get("height")
                if (width is None or height is None) and isinstance(result.get("metadata"), dict):
                    width = result["metadata"].get("width")
                    height = result["metadata"].get("height")
                if width is None and "dimensions" in result and isinstance(result["dimensions"], (list, tuple)) and len(result["dimensions"]) >= 2:
                    width, height = result["dimensions"][0], result["dimensions"][1]

            if width is not None and height is not None:
                try:
                    w_int = int(width)
                    h_int = int(height)
                    if w_int > 0 and h_int > 0:
                        image_tokens = TokenEstimator.estimate_image_tokens(w_int, h_int)
                except (ValueError, TypeError):
                    image_tokens = 0

            tokens_delta = text_tokens + image_tokens

        # Record turn on governor odometer
        self.governor.odometer.record_turn(
            tokens_delta=tokens_delta,
            exact=exact,
            image_tokens=image_tokens,
            metadata={"tool_name": tool_name},
        )

        badge = self.governor.odometer.format_telemetry_badge(turn_tokens=tokens_delta)
        compact_odometer = self.governor.odometer.to_compact_dict()

        if isinstance(result, dict):
            result["odometer"] = compact_odometer
            content = result.get("content")
            if (
                isinstance(content, list)
                and len(content) > 0
                and isinstance(content[0], dict)
                and "text" in content[0]
            ):
                content[0]["text"] = str(content[0]["text"]) + "\n" + badge
        elif hasattr(result, "__dict__"):
            try:
                setattr(result, "odometer", compact_odometer)
            except Exception:
                pass

        return result
