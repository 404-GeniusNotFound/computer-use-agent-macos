#!/usr/bin/env python3
"""
Odometer & TokenEstimator Subsystem - Turn & Budget Accounting
Antigravity-OS Universal Multimodal Controller Subsystem (v2.1.0)
Architectural Tier: Backend / Control Layer (Governor)

Implements:
  1. TokenEstimator: Pure static/class methods for text and multimodal image token heuristics.
  2. Odometer: Complete token accounting dataclass tracking exact and estimated token usage,
     burn rate, projections, quality levels, and state transitions (GREEN, AMBER, RED, EXHAUSTED).
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union


class TokenEstimator:
    """
    TokenEstimator:
    Provides heuristic token estimation algorithms for text prompts and multimodal image assets.
    """
    CHARS_PER_TOKEN: float = 4.0
    DEFAULT_TILE_SIZE: int = 512
    BASE_IMAGE_TOKENS: int = 85
    TOKENS_PER_TILE: int = 170

    @classmethod
    def estimate_text_tokens(cls, text: str, chars_per_token: Optional[float] = None) -> int:
        """
        Estimates the token count for a text string using character-based heuristics.
        Returns 0 for empty string, otherwise ceil(len(text) / chars_per_token).
        """
        if not text:
            return 0
        cpt = chars_per_token if chars_per_token is not None else cls.CHARS_PER_TOKEN
        if cpt <= 0:
            raise ValueError(f"chars_per_token must be positive (> 0), got {cpt}")
        return max(1, int(math.ceil(len(text) / cpt)))

    @classmethod
    def estimate_image_tokens(
        cls,
        width: int,
        height: int,
        tile_size: Optional[int] = None,
        base_tokens: Optional[int] = None,
        tokens_per_tile: Optional[int] = None,
    ) -> int:
        """
        Estimates image tokens using industry-standard tiled visual grid calculation.
        Handles downscaling to max 2048x2048 bound and scaling shortest side to 768,
        then tiling into patches (default 512x512).
        Returns 0 if width <= 0 or height <= 0.
        """
        if width <= 0 or height <= 0:
            return 0

        ts = tile_size if tile_size is not None else cls.DEFAULT_TILE_SIZE
        base = base_tokens if base_tokens is not None else cls.BASE_IMAGE_TOKENS
        per_tile = tokens_per_tile if tokens_per_tile is not None else cls.TOKENS_PER_TILE

        if ts <= 0:
            raise ValueError(f"tile_size must be positive (> 0), got {ts}")

        # Scale down to 2048 max bounding box
        w, h = float(width), float(height)
        max_dim = max(w, h)
        if max_dim > 2048:
            scale = 2048.0 / max_dim
            w *= scale
            h *= scale

        # Scale shortest side to 768
        min_dim = min(w, h)
        if min_dim > 768:
            scale = 768.0 / min_dim
            w *= scale
            h *= scale

        tiles_w = math.ceil(w / ts)
        tiles_h = math.ceil(h / ts)
        total_tiles = tiles_w * tiles_h
        return int(base + total_tiles * per_tile)




@dataclass
class PreFlightEstimate:
    """
    PreFlightEstimate:
    Represents pre-execution token and turn projections categorized by task archetype.
    """
    archetype: str
    min_tokens: int
    max_tokens: int
    estimated_tokens: int
    min_turns: int
    max_turns: int
    estimated_turns: int
    confidence: float = 0.90
    rationale: str = ""

    @property
    def tokens(self) -> int:
        """Alias for estimated_tokens."""
        return self.estimated_tokens

    @property
    def turns(self) -> int:
        """Alias for estimated_turns."""
        return self.estimated_turns

    def to_dict(self) -> Dict[str, Any]:
        """Serializes estimate to a dictionary."""
        return {
            "archetype": self.archetype,
            "min_tokens": self.min_tokens,
            "max_tokens": self.max_tokens,
            "estimated_tokens": self.estimated_tokens,
            "min_turns": self.min_turns,
            "max_turns": self.max_turns,
            "estimated_turns": self.estimated_turns,
            "confidence": self.confidence,
            "rationale": self.rationale,
        }


class PreFlightEstimator:
    """
    PreFlightEstimator:
    Classifies task intent into deterministic archetypes and sizes token and turn envelopes.
    Archetypes:
      - MICRO_SURGICAL_PATCH (~500-1200 tok, 1 turn)
      - OPEN_WHITEBOARD_SCENE (~2000-3500 tok, 2 turns)
      - CLOSED_APP_GUI (~4000-6500 tok, 3-5 turns)
      - FULLSTACK_QA_BUILD (~12000-20000 tok, 6-10 turns)
    """

    ARCHETYPES: Dict[str, Dict[str, Any]] = {
        "MICRO_SURGICAL_PATCH": {
            "min_tokens": 500,
            "max_tokens": 1200,
            "estimated_tokens": 850,
            "min_turns": 1,
            "max_turns": 1,
            "estimated_turns": 1,
            "keywords": [
                "micro", "surgical", "patch", "typo", "hotfix", "one-line",
                "one line", "quick fix", "quickfix", "minor edit", "tweak",
                "single file", "single-file", "bugfix", "fix typo", "small fix",
                "micro_surgical_patch", "surgical_patch"
            ],
        },
        "OPEN_WHITEBOARD_SCENE": {
            "min_tokens": 2000,
            "max_tokens": 3500,
            "estimated_tokens": 2750,
            "min_turns": 2,
            "max_turns": 2,
            "estimated_turns": 2,
            "keywords": [
                "whiteboard", "canvas", "draw", "sketch", "excalidraw", "tldraw",
                "diagram", "freehand", "shape", "stroke", "painting", "illustration",
                "svg", "art", "creative", "open_whiteboard_scene", "whiteboard_scene"
            ],
        },
        "CLOSED_APP_GUI": {
            "min_tokens": 4000,
            "max_tokens": 6500,
            "estimated_tokens": 5250,
            "min_turns": 3,
            "max_turns": 5,
            "estimated_turns": 4,
            "keywords": [
                "gui", "calculator", "desktop", "native app", "app", "window",
                "dialog", "form", "button", "input", "settings", "menu", "dock",
                "finder", "click", "navigate", "ui element", "screen", "inspect_ui",
                "closed_app_gui", "app_gui"
            ],
        },
        "FULLSTACK_QA_BUILD": {
            "min_tokens": 12000,
            "max_tokens": 20000,
            "estimated_tokens": 16000,
            "min_turns": 6,
            "max_turns": 10,
            "estimated_turns": 8,
            "keywords": [
                "fullstack", "full-stack", "qa", "test suite", "test automation",
                "e2e", "end-to-end", "build", "pipeline", "ci/cd", "ci",
                "regression", "migration", "integration test", "verify all",
                "deploy", "certification", "refactor all", "fullstack_qa_build"
            ],
        },
    }

    @classmethod
    def classify_and_estimate_task(
        cls,
        task_description: str,
        app_context: Optional[str] = None
    ) -> PreFlightEstimate:
        """
        Classifies task description and optional app context into an archetype and returns PreFlightEstimate.
        """
        text = str(task_description or "").strip()
        context = str(app_context or "").strip()
        combined = f"{text} {context}".lower()

        # Check direct archetype name match
        clean_upper = text.upper().replace("-", "_").replace(" ", "_")
        for arch_key in cls.ARCHETYPES:
            if arch_key in clean_upper or arch_key.lower() in combined:
                spec = cls.ARCHETYPES[arch_key]
                return PreFlightEstimate(
                    archetype=arch_key,
                    min_tokens=spec["min_tokens"],
                    max_tokens=spec["max_tokens"],
                    estimated_tokens=spec["estimated_tokens"],
                    min_turns=spec["min_turns"],
                    max_turns=spec["max_turns"],
                    estimated_turns=spec["estimated_turns"],
                    confidence=0.95,
                    rationale=f"Direct archetype identifier match for '{arch_key}'."
                )

        # Keyword-based scoring
        scores: Dict[str, float] = {k: 0.0 for k in cls.ARCHETYPES}

        # App context contextual hints
        context_lower = context.lower()
        if any(w in context_lower for w in ["whiteboard", "canvas", "excalidraw", "tldraw"]):
            scores["OPEN_WHITEBOARD_SCENE"] += 2.5
        if any(w in context_lower for w in ["test", "ci", "build", "pipeline", "suite"]):
            scores["FULLSTACK_QA_BUILD"] += 2.5
        if any(w in context_lower for w in ["desktop", "calculator", "window", "native", "gui"]):
            scores["CLOSED_APP_GUI"] += 2.0

        for arch, spec in cls.ARCHETYPES.items():
            for kw in spec["keywords"]:
                if kw in combined:
                    # Longer / multi-word keywords carry more weight
                    weight = 2.0 if (" " in kw or "_" in kw or len(kw) > 6) else 1.0
                    scores[arch] += weight

        best_arch = max(scores, key=lambda k: scores[k])
        max_score = scores[best_arch]

        # If zero keywords matched, apply heuristics on length and terms
        if max_score <= 0.0:
            words = text.split()
            if len(words) <= 5 and any(w in combined for w in ["fix", "edit", "change", "set"]):
                best_arch = "MICRO_SURGICAL_PATCH"
                rationale = "Heuristic fallback: brief task description with simple edit verbs."
            elif any(w in combined for w in ["create", "page", "app", "view"]):
                best_arch = "CLOSED_APP_GUI"
                rationale = "Heuristic fallback: app creation or viewing intent."
            else:
                best_arch = "CLOSED_APP_GUI"
                rationale = "Default fallback archetype."
            confidence = 0.60
        else:
            confidence = min(0.95, 0.70 + (max_score * 0.05))
            rationale = f"Matched keywords with score {max_score:.1f} for {best_arch}."

        spec = cls.ARCHETYPES[best_arch]
        return PreFlightEstimate(
            archetype=best_arch,
            min_tokens=spec["min_tokens"],
            max_tokens=spec["max_tokens"],
            estimated_tokens=spec["estimated_tokens"],
            min_turns=spec["min_turns"],
            max_turns=spec["max_turns"],
            estimated_turns=spec["estimated_turns"],
            confidence=round(confidence, 2),
            rationale=rationale,
        )


@dataclass
class Odometer:
    """
    Odometer:
    High-precision token and turn accounting engine for agent execution loops.
    Tracks exact API measurements, heuristic estimates, burn rates, and projections.
    """
    max_tokens: int = 100_000
    max_turns: int = 30
    reserve_tokens: int = 0
    measured_tokens: int = 0
    estimated_tokens: int = 0
    total_tokens_used: int = 0
    remaining_tokens: int = 100_000
    projected_final_tokens: int = 0
    turns_used: int = 0
    burn_percentage: float = 0.0
    measurement_quality: str = "exact"  # exact | estimated | mixed
    state: str = "GREEN"  # GREEN | AMBER | RED | EXHAUSTED
    history: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.validate()
        self._recalculate()

    def validate(self) -> None:
        """Validates internal invariants."""
        if isinstance(self.max_tokens, bool) or not isinstance(self.max_tokens, (int, float)) or self.max_tokens <= 0:
            raise ValueError(f"max_tokens must be positive integer (> 0), got {self.max_tokens}")
        self.max_tokens = int(self.max_tokens)

        if isinstance(self.max_turns, bool) or not isinstance(self.max_turns, (int, float)) or self.max_turns <= 0:
            raise ValueError(f"max_turns must be positive integer (> 0), got {self.max_turns}")
        self.max_turns = int(self.max_turns)

        if self.measured_tokens < 0:
            raise ValueError(f"measured_tokens cannot be negative, got {self.measured_tokens}")
        if self.estimated_tokens < 0:
            raise ValueError(f"estimated_tokens cannot be negative, got {self.estimated_tokens}")
        if self.turns_used < 0:
            raise ValueError(f"turns_used cannot be negative, got {self.turns_used}")

    def _recalculate(self) -> None:
        """Synchronizes calculated fields based on current consumption."""
        self.total_tokens_used = self.measured_tokens + self.estimated_tokens
        self.remaining_tokens = max(0, self.max_tokens - self.total_tokens_used)

        if self.max_tokens > 0:
            self.burn_percentage = (self.total_tokens_used / self.max_tokens) * 100.0
        else:
            self.burn_percentage = 0.0

        # Measurement quality: exact | estimated | mixed
        if self.measured_tokens > 0 and self.estimated_tokens > 0:
            self.measurement_quality = "mixed"
        elif self.estimated_tokens > 0:
            self.measurement_quality = "estimated"
        else:
            self.measurement_quality = "exact"

        self.projected_final_tokens = self.compute_projected_final()

        # Deterministic state machine:
        # GREEN (<=50% burn), AMBER (50-80%), RED (>80%), EXHAUSTED (>=100% or turns exhausted or tokens exhausted)
        if self.burn_percentage >= 100.0 or self.turns_used >= self.max_turns or self.remaining_tokens <= 0:
            self.state = "EXHAUSTED"
        elif self.burn_percentage > 80.0:
            self.state = "RED"
        elif self.burn_percentage > 50.0:
            self.state = "AMBER"
        else:
            self.state = "GREEN"

    def record_turn(
        self,
        tokens_delta: int = 0,
        exact: bool = False,
        image_tokens: int = 0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Records a turn consumption, updates internal accounting, and appends to history.
        tokens_delta is the token delta consumed this turn (or fallback to image_tokens if tokens_delta == 0).
        """
        if tokens_delta < 0 or image_tokens < 0:
            raise ValueError(
                f"Tokens delta and image tokens cannot be negative, got tokens_delta={tokens_delta}, image_tokens={image_tokens}"
            )

        delta = tokens_delta if tokens_delta > 0 else image_tokens

        if exact:
            self.measured_tokens += delta
        else:
            self.estimated_tokens += delta

        self.turns_used += 1
        self._recalculate()

        turn_entry = {
            "turn": self.turns_used,
            "tokens_delta": delta,
            "exact": exact,
            "image_tokens": image_tokens,
            "cumulative_tokens": self.total_tokens_used,
            "remaining_tokens": self.remaining_tokens,
            "state": self.state,
            "burn_percentage": round(self.burn_percentage, 2),
            "quality": self.measurement_quality,
            "timestamp": time.time(),
            "metadata": dict(metadata) if metadata else {},
        }
        self.history.append(turn_entry)
        return turn_entry

    def compute_projected_final(self) -> int:
        """
        Computes linear projected final token consumption across max_turns.
        If no turns have been used, returns total_tokens_used.
        """
        if self.turns_used <= 0:
            return self.total_tokens_used
        avg_rate = self.total_tokens_used / self.turns_used
        return int(avg_rate * self.max_turns)

    def estimate_text_tokens(self, text: str, chars_per_token: Optional[float] = None) -> int:
        """Delegates text token estimation to TokenEstimator."""
        return TokenEstimator.estimate_text_tokens(text, chars_per_token=chars_per_token)

    def estimate_image_tokens(
        self,
        width: int,
        height: int,
        tile_size: Optional[int] = None,
        base_tokens: Optional[int] = None,
        tokens_per_tile: Optional[int] = None,
    ) -> int:
        """Delegates image token estimation to TokenEstimator."""
        return TokenEstimator.estimate_image_tokens(
            width, height, tile_size=tile_size, base_tokens=base_tokens, tokens_per_tile=tokens_per_tile
        )

    def is_threshold_reached(self, ratio: float = 0.90) -> bool:
        """
        Determines whether cumulative token usage has reached or exceeded
        the given fraction of the total allowable token budget.
        """
        if self.max_tokens <= 0:
            return True
        return (self.total_tokens_used / self.max_tokens) >= ratio

    def format_telemetry_badge(self, turn_tokens: Optional[int] = None) -> str:
        """
        Formats a visible, human-readable telemetry badge summarizing current
        odometer readings, turn delta, and governor state.
        Example:
            📊 [Odometer: GREEN] Turn 1/30 | 1,500/100,000 tok (1.5%) | +1,500 tok | Rem: 98,500
        """
        turn_str = f"Turn {self.turns_used}/{self.max_turns}"
        burn_str = f"{self.total_tokens_used:,}/{self.max_tokens:,} tok ({self.burn_percentage:.1f}%)"
        delta_str = f" | +{turn_tokens:,} tok" if turn_tokens is not None else ""
        return f"📊 [Odometer: {self.state}] {turn_str} | {burn_str}{delta_str} | Rem: {self.remaining_tokens:,}"

    def to_compact_dict(self) -> Dict[str, Any]:
        """Returns a concise dictionary of current odometer readings."""
        return {
            "measured_tokens": self.measured_tokens,
            "estimated_tokens": self.estimated_tokens,
            "total_tokens_used": self.total_tokens_used,
            "remaining_tokens": self.remaining_tokens,
            "projected_final_tokens": self.projected_final_tokens,
            "turns_used": self.turns_used,
            "max_turns": self.max_turns,
            "max_tokens": self.max_tokens,
            "burn_percentage": round(self.burn_percentage, 2),
            "measurement_quality": self.measurement_quality,
            "state": self.state,
        }

    def to_dict(self) -> Dict[str, Any]:
        """Returns complete odometer state including full history."""
        d = self.to_compact_dict()
        d["reserve_tokens"] = self.reserve_tokens
        d["history"] = [dict(h) for h in self.history]
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Odometer:
        """Constructs an Odometer from a serialized dictionary."""
        return cls(
            max_tokens=data.get("max_tokens", 100_000),
            max_turns=data.get("max_turns", 30),
            reserve_tokens=data.get("reserve_tokens", 0),
            measured_tokens=data.get("measured_tokens", 0),
            estimated_tokens=data.get("estimated_tokens", 0),
            turns_used=data.get("turns_used", 0),
            history=data.get("history") or [],
        )

    def to_json(self, indent: Optional[int] = None) -> str:
        """Serializes odometer to JSON."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_json(cls, json_str: str) -> Odometer:
        """Constructs odometer from JSON string."""
        return cls.from_dict(json.loads(json_str))
