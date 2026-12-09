#!/usr/bin/env python3
"""
TaskEnvelope Subsystem - Execution Budget Contract
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Implements TaskEnvelope:
  - Strict validation:
      * task_id: non-empty string
      * max_tokens: positive integer (> 0)
      * max_turns: positive integer (> 0)
      * reserve_ratio: numeric in [0.0, 0.5]
  - Properties for usable_tokens and reserve_tokens calculation.
  - Bidirectional serialization: to_dict / from_dict and to_json / from_json.
  - Backward and forward compatibility with tokens/turns keyword aliases.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union


@dataclass
class TaskEnvelope:
    """
    TaskEnvelope:
    Represents an execution contract and budget allocation for an agent task.
    """
    task_id: str
    max_tokens: int = 100_000
    max_turns: int = 30
    reserve_ratio: float = 0.1
    profile: str = "balanced"
    domain: str = "BACKEND_AND_STORAGE"
    assigned_specialist: Optional[str] = None
    in_scope: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    protocol: str = "squad.task-envelope.v2"
    threshold_pause_ratio: float = 0.90
    allow_threshold_pause: bool = False
    threshold_alerted: bool = False

    def __init__(
        self,
        task_id: str,
        max_tokens: Optional[int] = None,
        max_turns: Optional[int] = None,
        reserve_ratio: float = 0.1,
        profile: str = "balanced",
        domain: str = "BACKEND_AND_STORAGE",
        assigned_specialist: Optional[str] = None,
        in_scope: Optional[List[str]] = None,
        acceptance_criteria: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        protocol: str = "squad.task-envelope.v2",
        tokens: Optional[int] = None,
        turns: Optional[int] = None,
        threshold_pause_ratio: float = 0.90,
        allow_threshold_pause: bool = False,
        threshold_alerted: bool = False,
        **kwargs: Any
    ) -> None:
        self.task_id = task_id
        
        # Support both max_tokens/max_turns and tokens/turns aliases
        resolved_tokens = tokens if tokens is not None else (max_tokens if max_tokens is not None else 100_000)
        resolved_turns = turns if turns is not None else (max_turns if max_turns is not None else 30)

        self.max_tokens = resolved_tokens
        self.max_turns = resolved_turns
        self.reserve_ratio = reserve_ratio
        self.profile = profile
        self.domain = domain
        self.assigned_specialist = assigned_specialist
        self.in_scope = list(in_scope) if in_scope is not None else []
        self.acceptance_criteria = list(acceptance_criteria) if acceptance_criteria is not None else []
        
        meta = dict(metadata) if metadata is not None else {}
        if kwargs:
            meta.update(kwargs)
        self.metadata = meta
        self.protocol = protocol
        self.threshold_pause_ratio = threshold_pause_ratio
        self.allow_threshold_pause = allow_threshold_pause
        self.threshold_alerted = threshold_alerted

        self.validate()

    def validate(self) -> None:
        """
        Validates all invariants strictly:
          - task_id must be a non-empty string.
          - max_tokens must be an integer > 0.
          - max_turns must be an integer > 0.
          - reserve_ratio must be a numeric value in [0.0, 0.5].
        """
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError(f"task_id must be a non-empty string, got {self.task_id!r}")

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

        # Validate threshold pause fields
        if isinstance(self.threshold_pause_ratio, bool) or not isinstance(self.threshold_pause_ratio, (int, float)):
            raise TypeError(f"threshold_pause_ratio must be a numeric float, got {type(self.threshold_pause_ratio).__name__}")
        pause_val = float(self.threshold_pause_ratio)
        if pause_val < 0.0 or pause_val > 1.0:
            raise ValueError(f"threshold_pause_ratio must be within [0.0, 1.0], got {self.threshold_pause_ratio}")
        self.threshold_pause_ratio = pause_val

        if not isinstance(self.allow_threshold_pause, bool):
            raise TypeError(f"allow_threshold_pause must be a bool, got {type(self.allow_threshold_pause).__name__}")
        if not isinstance(self.threshold_alerted, bool):
            raise TypeError(f"threshold_alerted must be a bool, got {type(self.threshold_alerted).__name__}")

    @property
    def tokens(self) -> int:
        """Alias for max_tokens."""
        return self.max_tokens

    @tokens.setter
    def tokens(self, val: int) -> None:
        self.max_tokens = val
        self.validate()

    @property
    def turns(self) -> int:
        """Alias for max_turns."""
        return self.max_turns

    @turns.setter
    def turns(self, val: int) -> None:
        self.max_turns = val
        self.validate()

    @property
    def usable_tokens(self) -> int:
        """Calculates usable token budget excluding reserve buffer."""
        return int(self.max_tokens * (1.0 - self.reserve_ratio))

    @property
    def reserve_tokens(self) -> int:
        """Calculates token count held in reserve buffer."""
        return self.max_tokens - self.usable_tokens

    def to_dict(self) -> Dict[str, Any]:
        """Serializes the envelope to a clean dictionary."""
        return {
            "protocol": self.protocol,
            "task_id": self.task_id,
            "max_tokens": self.max_tokens,
            "tokens": self.max_tokens,
            "max_turns": self.max_turns,
            "turns": self.max_turns,
            "reserve_ratio": self.reserve_ratio,
            "usable_tokens": self.usable_tokens,
            "reserve_tokens": self.reserve_tokens,
            "profile": self.profile,
            "domain": self.domain,
            "assigned_specialist": self.assigned_specialist,
            "in_scope": list(self.in_scope),
            "acceptance_criteria": list(self.acceptance_criteria),
            "metadata": dict(self.metadata),
            "threshold_pause_ratio": self.threshold_pause_ratio,
            "allow_threshold_pause": self.allow_threshold_pause,
            "threshold_alerted": self.threshold_alerted,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> TaskEnvelope:
        """Constructs and validates a TaskEnvelope from a dictionary."""
        if not isinstance(data, dict):
            raise TypeError(f"from_dict expected dict, got {type(data).__name__}")

        # Resolve tokens / max_tokens
        max_tokens = data.get("max_tokens")
        if max_tokens is None:
            max_tokens = data.get("tokens")

        # Resolve turns / max_turns
        max_turns = data.get("max_turns")
        if max_turns is None:
            max_turns = data.get("turns")

        reserve_ratio = data.get("reserve_ratio", 0.1)
        profile = data.get("profile", "balanced")
        domain = data.get("domain", "BACKEND_AND_STORAGE")
        assigned_specialist = data.get("assigned_specialist")
        in_scope = data.get("in_scope") or []
        acceptance_criteria = data.get("acceptance_criteria") or []
        metadata = data.get("metadata") or {}
        protocol = data.get("protocol", "squad.task-envelope.v2")
        threshold_pause_ratio = data.get("threshold_pause_ratio", 0.90)
        allow_threshold_pause = data.get("allow_threshold_pause", False)
        threshold_alerted = data.get("threshold_alerted", False)

        return cls(
            task_id=data.get("task_id", ""),
            max_tokens=max_tokens,
            max_turns=max_turns,
            reserve_ratio=reserve_ratio,
            profile=profile,
            domain=domain,
            assigned_specialist=assigned_specialist,
            in_scope=in_scope,
            acceptance_criteria=acceptance_criteria,
            metadata=metadata,
            protocol=protocol,
            threshold_pause_ratio=threshold_pause_ratio,
            allow_threshold_pause=allow_threshold_pause,
            threshold_alerted=threshold_alerted,
        )

    def to_json(self, indent: Optional[int] = None) -> str:
        """Serializes the envelope to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_json(cls, json_str: str) -> TaskEnvelope:
        """Constructs a TaskEnvelope from a JSON string."""
        data = json.loads(json_str)
        return cls.from_dict(data)
