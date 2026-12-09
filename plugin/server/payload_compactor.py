#!/usr/bin/env python3
"""Budgeted, model-facing serialization for perception candidates.

The perception stack needs rich geometry for local actuation, but a language
model generally needs only stable semantic references.  This module separates
those concerns: ``rich_map`` retains the original candidates in-process while
``text`` contains a compact, hard-budgeted view suitable for model context.

It intentionally has no dependency on UnifiedSensor or the MCP server so it can
be integrated at either boundary without creating an import cycle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


Bounds = Tuple[float, float, float, float]


_INTERACTIVE_ROLES = {
    "button",
    "checkbox",
    "combobox",
    "document",
    "gridcell",
    "input",
    "link",
    "listbox",
    "menuitem",
    "option",
    "radio",
    "scrollbar",
    "searchbox",
    "slider",
    "spinbutton",
    "switch",
    "tab",
    "textbox",
    "textarea",
    "treeitem",
    "canvas",
}

_SOURCE_PRIORITY = {"dom": 4, "ax": 3, "accessibility": 3, "vision": 2, "contour": 1}
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Viewport:
    """Active viewport in the same coordinate space as candidate bounds."""

    x: float
    y: float
    width: float
    height: float

    @property
    def bounds(self) -> Bounds:
        return (self.x, self.y, self.width, self.height)


@dataclass(frozen=True)
class PayloadPolicy:
    """Hard limits and filtering behavior for a model-facing payload."""

    max_elements: int = 40
    max_chars: int = 4_000
    max_estimated_tokens: int = 800
    max_label_chars: int = 120
    visible_only: bool = True
    interactive_only: bool = True
    active_window_only: bool = True
    allow_contour_fallback: bool = True

    def __post_init__(self) -> None:
        for name in ("max_elements", "max_chars", "max_estimated_tokens", "max_label_chars"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")


@dataclass
class CompactionResult:
    """Both sides of the perception boundary plus auditable filter statistics."""

    text: str
    marks: List[Dict[str, str]]
    rich_map: Dict[str, Dict[str, Any]]
    omitted: int
    estimated_tokens: int
    stats: Dict[str, int] = field(default_factory=dict)

    def model_payload(self) -> Dict[str, Any]:
        """Return the only portion intended to cross into model context."""

        payload: Dict[str, Any] = {
            "content": self.text,
            "estimated_tokens": self.estimated_tokens,
        }
        if self.omitted:
            payload["omitted"] = self.omitted
            payload["hint"] = "Use a query or region for more targeted results."
        return payload


def estimate_tokens(text: str) -> int:
    """Conservative dependency-free estimate for compact ASCII/Unicode text."""

    if not text:
        return 0
    return max(1, math.ceil(len(text.encode("utf-8")) / 4.0))


def _number(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def extract_bounds(candidate: Mapping[str, Any]) -> Optional[Bounds]:
    """Normalize common ``bounds`` and x/y/w/h representations."""

    raw = candidate.get("bounds")
    values: Optional[Sequence[Any]] = None
    if isinstance(raw, Mapping):
        values = (raw.get("x"), raw.get("y"), raw.get("w", raw.get("width")), raw.get("h", raw.get("height")))
    elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)) and len(raw) >= 4:
        values = raw[:4]
    elif all(key in candidate for key in ("x", "y", "w", "h")):
        values = (candidate.get("x"), candidate.get("y"), candidate.get("w"), candidate.get("h"))

    if values is None:
        return None
    normalized = tuple(_number(value) for value in values)
    if any(value is None for value in normalized):
        return None
    x, y, width, height = normalized
    return (x, y, width, height)  # type: ignore[return-value]


def _intersection_area(first: Bounds, second: Bounds) -> float:
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    left, top = max(ax, bx), max(ay, by)
    right, bottom = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    return max(0.0, right - left) * max(0.0, bottom - top)


def _intersection_bounds(first: Bounds, second: Bounds) -> Optional[Bounds]:
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    left, top = max(ax, bx), max(ay, by)
    right, bottom = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    if right <= left or bottom <= top:
        return None
    return (left, top, right - left, bottom - top)


def _iou(first: Bounds, second: Bounds) -> float:
    intersection = _intersection_area(first, second)
    if intersection <= 0:
        return 0.0
    first_area = max(0.0, first[2]) * max(0.0, first[3])
    second_area = max(0.0, second[2]) * max(0.0, second[3])
    union = first_area + second_area - intersection
    return intersection / union if union > 0 else 0.0


def _clean_text(value: Any, limit: int) -> str:
    text = _WHITESPACE.sub(" ", str(value or "")).strip()
    text = text.replace('"', "'")
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def _role(candidate: Mapping[str, Any]) -> str:
    role = _clean_text(candidate.get("role") or candidate.get("tag") or "element", 40).lower()
    if role.startswith("ax") and len(role) > 2:
        role = role[2:]
    return {
        "textfield": "textbox",
        "text field": "textbox",
        "radiobutton": "radio",
        "checkbutton": "checkbox",
    }.get(role, role)


def _label(candidate: Mapping[str, Any], limit: int) -> str:
    for key in ("label", "name", "title", "aria_label", "text", "value"):
        label = _clean_text(candidate.get(key), limit)
        if label:
            return label
    return ""


def _public_role(candidate: Mapping[str, Any]) -> str:
    """Hide implementation-specific detector terminology from the model."""

    return "visual_target" if _is_contour(candidate) else _role(candidate)


def _public_label(candidate: Mapping[str, Any], limit: int) -> str:
    label = _label(candidate, limit)
    if _is_contour(candidate) and re.fullmatch(r"contour[_ -]?\d+", label, flags=re.IGNORECASE):
        return ""
    return label


def _source(candidate: Mapping[str, Any]) -> str:
    return str(candidate.get("source") or "unknown").strip().lower()


def _is_contour(candidate: Mapping[str, Any]) -> bool:
    return _source(candidate) == "contour" or _role(candidate) == "contour"


def _is_interactive(candidate: Mapping[str, Any]) -> bool:
    role = _role(candidate)
    return bool(
        role in _INTERACTIVE_ROLES
        or candidate.get("interactive") is True
        or candidate.get("focusable") is True
        or candidate.get("clickable") is True
        or candidate.get("action")
    )


class PerceptionPayloadCompactor:
    """Filter, rank and serialize perception candidates under hard limits."""

    def __init__(self, policy: Optional[PayloadPolicy] = None):
        self.policy = policy or PayloadPolicy()

    def compact(
        self,
        candidates: Iterable[Mapping[str, Any]],
        *,
        viewport: Optional[Viewport] = None,
        query: Optional[str] = None,
        mode: str = "compact",
    ) -> CompactionResult:
        if mode not in {"compact", "targeted", "canvas"}:
            raise ValueError("mode must be one of: compact, targeted, canvas")

        original = [dict(candidate) for candidate in candidates]
        stats = {
            "input": len(original),
            "hidden": 0,
            "offscreen": 0,
            "inactive_window": 0,
            "noninteractive": 0,
            "contours_suppressed": 0,
            "duplicates": 0,
            "query_filtered": 0,
            "budget_omitted": 0,
        }
        accepted: List[Dict[str, Any]] = []

        for candidate in original:
            bounds = extract_bounds(candidate)
            if candidate.get("hidden") is True or candidate.get("visible") is False:
                stats["hidden"] += 1
                continue
            if bounds is not None and (bounds[2] <= 0 or bounds[3] <= 0):
                stats["hidden"] += 1
                continue
            if self.policy.active_window_only and candidate.get("active_window") is False:
                stats["inactive_window"] += 1
                continue
            if self.policy.visible_only and viewport is not None:
                visible_bounds = _intersection_bounds(bounds, viewport.bounds) if bounds is not None else None
                if visible_bounds is None:
                    stats["offscreen"] += 1
                    continue
                candidate["visible_bounds"] = list(visible_bounds)
                candidate["visible_center"] = [
                    visible_bounds[0] + visible_bounds[2] / 2.0,
                    visible_bounds[1] + visible_bounds[3] / 2.0,
                ]
            if self.policy.interactive_only and not _is_contour(candidate) and not _is_interactive(candidate):
                stats["noninteractive"] += 1
                continue
            accepted.append(candidate)

        semantic = [candidate for candidate in accepted if not _is_contour(candidate)]
        contours = [candidate for candidate in accepted if _is_contour(candidate)]
        if contours:
            if mode == "canvas":
                canvas_bounds = [
                    bounds
                    for candidate in semantic
                    if _role(candidate) in {"canvas", "document"}
                    for bounds in [extract_bounds(candidate)]
                    if bounds is not None
                ]
                if canvas_bounds:
                    kept_contours = [
                        candidate
                        for candidate in contours
                        if (extract_bounds(candidate) is not None)
                        and any(_intersection_area(extract_bounds(candidate), area) > 0 for area in canvas_bounds)  # type: ignore[arg-type]
                    ]
                    stats["contours_suppressed"] += len(contours) - len(kept_contours)
                    contours = kept_contours
                accepted = semantic + contours
            elif semantic or not self.policy.allow_contour_fallback:
                stats["contours_suppressed"] += len(contours)
                accepted = semantic

        accepted = self._deduplicate(accepted, stats)
        if mode == "targeted" and query:
            normalized_query = _clean_text(query, 10_000).lower()
            before_query = len(accepted)
            accepted = [
                candidate
                for candidate in accepted
                if normalized_query in _label(candidate, 10_000).lower()
                or normalized_query in _role(candidate)
            ]
            stats["query_filtered"] = before_query - len(accepted)
        accepted.sort(key=lambda candidate: self._rank(candidate, query), reverse=True)

        rich_map: Dict[str, Dict[str, Any]] = {}
        marks: List[Dict[str, str]] = []
        lines: List[str] = []
        used_ids: set[str] = set()

        for position, candidate in enumerate(accepted, start=1):
            if len(marks) >= self.policy.max_elements:
                stats["budget_omitted"] += 1
                continue

            mark_id = self._unique_id(candidate, position, used_ids)
            role = _public_role(candidate)
            label = _public_label(candidate, self.policy.max_label_chars)
            line = f'[{mark_id}] {role}' + (f' "{label}"' if label else "")
            prospective = "\n".join(lines + [line])
            if len(prospective) > self.policy.max_chars or estimate_tokens(prospective) > self.policy.max_estimated_tokens:
                stats["budget_omitted"] += 1
                continue

            used_ids.add(mark_id)
            rich_map[mark_id] = candidate
            marks.append({"id": mark_id, "role": role, **({"label": label} if label else {})})
            lines.append(line)

        omitted = len(original) - len(marks)
        text = "\n".join(lines) if lines else "No visible interactive elements."
        return CompactionResult(
            text=text,
            marks=marks,
            rich_map=rich_map,
            omitted=omitted,
            estimated_tokens=estimate_tokens(text),
            stats=stats,
        )

    @staticmethod
    def _rank(candidate: Mapping[str, Any], query: Optional[str]) -> Tuple[int, int, int, int]:
        label = _label(candidate, 10_000).lower()
        role = _role(candidate)
        query_score = 0
        if query:
            normalized_query = _clean_text(query, 10_000).lower()
            if normalized_query == label:
                query_score = 3
            elif normalized_query in label or normalized_query in role:
                query_score = 2
        named = int(bool(label))
        interactive = int(_is_interactive(candidate))
        source = _SOURCE_PRIORITY.get(_source(candidate), 0)
        return (query_score, named, interactive, source)

    @staticmethod
    def _deduplicate(candidates: List[Dict[str, Any]], stats: Dict[str, int]) -> List[Dict[str, Any]]:
        ordered = sorted(candidates, key=lambda item: _SOURCE_PRIORITY.get(_source(item), 0), reverse=True)
        kept: List[Dict[str, Any]] = []
        for candidate in ordered:
            bounds = extract_bounds(candidate)
            role, label = _role(candidate), _label(candidate, 10_000).lower()
            duplicate = False
            for existing in kept:
                existing_bounds = extract_bounds(existing)
                same_semantics = role == _role(existing) and label == _label(existing, 10_000).lower()
                same_geometry = bounds is not None and existing_bounds is not None and _iou(bounds, existing_bounds) >= 0.85
                if same_semantics and (same_geometry or (bounds is None and existing_bounds is None)):
                    duplicate = True
                    break
            if duplicate:
                stats["duplicates"] += 1
            else:
                kept.append(candidate)
        return kept

    @staticmethod
    def _unique_id(candidate: Mapping[str, Any], fallback: int, used: set[str]) -> str:
        raw = fallback if _is_contour(candidate) else (candidate.get("id") or candidate.get("tag") or fallback)
        mark_id = _clean_text(raw, 40).strip("[]") or str(fallback)
        if mark_id not in used:
            return mark_id
        suffix = 2
        while f"{mark_id}-{suffix}" in used:
            suffix += 1
        return f"{mark_id}-{suffix}"


def compact_perception_payload(
    candidates: Iterable[Mapping[str, Any]],
    *,
    viewport: Optional[Viewport] = None,
    query: Optional[str] = None,
    mode: str = "compact",
    policy: Optional[PayloadPolicy] = None,
) -> CompactionResult:
    """Functional convenience wrapper around :class:`PerceptionPayloadCompactor`."""

    return PerceptionPayloadCompactor(policy).compact(
        candidates,
        viewport=viewport,
        query=query,
        mode=mode,
    )
