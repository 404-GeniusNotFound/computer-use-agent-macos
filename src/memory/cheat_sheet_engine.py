#!/usr/bin/env python3
"""
⚡ AppCheatSheetEngine: Keyboard-First Tool Resolution & Dynamic Cheat Sheet Memory
Antigravity-OS Universal Memory & Actuation Subsystem

Prioritizes ~5ms CoreGraphics keyboard shortcuts over 500-1500ms visual toolbar clicks,
eliminating cursor travel, coordinate drift, and visual occlusion.

Provides:
  - Universal AppCheatSheet dataclass with JSON serialization
  - Built-in pre-baked cheat sheets for Canva Whiteboard, Figma, Apple Freeform, Google Slides
  - Dynamic JSON persistence to ~/.antigravity/memory/cheat_sheets/
  - O(1) Keyboard-first execution plan resolution with dynamic discovery fallback
"""

import os
import json
import time
import datetime
from dataclasses import dataclass, field, asdict
from typing import Optional, Dict, Any, List, Union


DEFAULT_STORAGE_DIR = os.path.expanduser("~/.antigravity/memory/cheat_sheets")

APP_ALIASES: Dict[str, str] = {
    "canva": "canva_whiteboard",
    "canva_whiteboard": "canva_whiteboard",
    "canvawhiteboard": "canva_whiteboard",
    "canva_board": "canva_whiteboard",
    "figma": "figma",
    "figma_design": "figma",
    "figma_canvas": "figma",
    "apple_freeform": "apple_freeform",
    "freeform": "apple_freeform",
    "applefreeform": "apple_freeform",
    "google_slides": "google_slides",
    "slides": "google_slides",
    "googleslides": "google_slides",
    "google_slide": "google_slides",
}

ACTION_SYNONYMS: Dict[str, str] = {
    "text": "text_tool",
    "text_tool": "text_tool",
    "add_text": "text_tool",
    "type": "text_tool",
    "rectangle": "rectangle",
    "rect": "rectangle",
    "shape_rectangle": "rectangle",
    "box": "rectangle",
    "circle": "circle",
    "oval": "circle",
    "ellipse": "circle",
    "shape_circle": "circle",
    "line": "line",
    "shape_line": "line",
    "arrow": "arrow",
    "pen": "draw_tool",
    "select_pen_tool": "pen",
    "select_pen": "pen",
    "select_brush": "pen",
    "pen_tool": "draw_tool",
    "brush_tool": "draw_tool",
    "pencil": "pencil",
    "eraser": "eraser",
    "select_eraser": "eraser",
    "eraser_tool": "eraser",
    "draw": "draw_tool",
    "draw_tool": "draw_tool",
    "brush": "draw_tool",
    "select": "select",
    "pointer": "select",
    "selection": "select",
    "selection_tool": "select",
    "cursor": "select",
    "sticky": "sticky_note",
    "sticky_note": "sticky_note",
    "post_it": "sticky_note",
    "note": "sticky_note",
    "duplicate": "duplicate",
    "clone": "duplicate",
    "copy_in_place": "duplicate",
    "group": "group",
    "ungroup": "ungroup",
    "undo": "undo",
    "redo": "redo",
    "delete": "delete",
    "remove": "delete",
    "zoom_in": "zoom_in",
    "zoom_out": "zoom_out",
    "zoom_fit": "zoom_to_fit",
    "zoom_to_fit": "zoom_to_fit",
    "zoom_selection": "zoom_to_selection",
    "zoom_to_selection": "zoom_to_selection",
    "frame": "frame",
    "artboard": "frame",
    "hand": "hand",
    "pan": "hand",
    "new_slide": "new_slide",
    "add_slide": "new_slide",
    "present": "present",
    "presentation": "present",
    "magic": "magic_action",
    "magic_action": "magic_action",
}


def parse_shortcut_keys(shortcut_val: Union[str, List[str], Dict[str, Any]]) -> Dict[str, Any]:
    """Normalize various shortcut representations into a consistent dictionary."""
    if isinstance(shortcut_val, dict):
        keys = shortcut_val.get("keys")
        if isinstance(keys, str):
            keys = [k.strip() for k in keys.replace("+", " ").replace("-", " ").replace(",", " ").split() if k.strip()]
        elif isinstance(keys, list):
            keys = [str(k).strip() for k in keys]
        else:
            keys = []
        hotkey_str = shortcut_val.get("hotkey") or "+".join(keys)
        latency_ms = shortcut_val.get("latency_ms", 5)
        description = shortcut_val.get("description", "")
        return {
            "keys": keys,
            "hotkey": hotkey_str,
            "latency_ms": latency_ms,
            "description": description
        }
    elif isinstance(shortcut_val, list):
        keys = [str(k).strip() for k in shortcut_val]
        hotkey_str = "+".join(keys)
        return {
            "keys": keys,
            "hotkey": hotkey_str,
            "latency_ms": 5,
            "description": ""
        }
    elif isinstance(shortcut_val, str):
        parts = [k.strip() for k in shortcut_val.replace("+", " ").replace("-", " ").replace(",", " ").split() if k.strip()]
        return {
            "keys": parts,
            "hotkey": shortcut_val,
            "latency_ms": 5,
            "description": ""
        }
    return {
        "keys": [],
        "hotkey": str(shortcut_val),
        "latency_ms": 5,
        "description": ""
    }


@dataclass
class AppCheatSheet:
    """
    Universal application cheat sheet mapping semantic tool actions to
    low-latency keyboard shortcuts (~5ms) and physical UI click fallbacks (~500ms).
    """
    app_id: str
    app_name: str
    version: str = "1.0.0"
    shortcuts: Dict[str, Any] = field(default_factory=dict)
    click_fallbacks: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def resolve_action_name(self, action: str) -> str:
        """Resolve action synonym to canonical form."""
        normalized = action.lower().strip().replace("-", "_").replace(" ", "_")
        return ACTION_SYNONYMS.get(normalized, normalized)

    def get_shortcut(self, action: str) -> Optional[Dict[str, Any]]:
        """Look up keyboard shortcut for an action (supports direct and synonym lookups)."""
        raw = self.shortcuts.get(action)
        if raw is None:
            raw = self.shortcuts.get(action.lower().strip())
        if raw is None:
            canon = self.resolve_action_name(action)
            raw = self.shortcuts.get(canon)
        if raw is None:
            canon = self.resolve_action_name(action)
            for k, v in self.shortcuts.items():
                if self.resolve_action_name(k) == canon:
                    raw = v
                    break
        if raw is None:
            return None
        return parse_shortcut_keys(raw)

    def set_shortcut(
        self,
        action: str,
        keys: Union[str, List[str], Dict[str, Any]],
        description: Optional[str] = None
    ):
        """Set or update keyboard shortcut for an action."""
        parsed = parse_shortcut_keys(keys)
        if description:
            parsed["description"] = description
        canon = self.resolve_action_name(action)
        self.shortcuts[canon] = parsed

    def get_click_fallback(self, action: str) -> Optional[Dict[str, Any]]:
        """Look up physical click fallback target for an action."""
        raw = self.click_fallbacks.get(action)
        if raw is None:
            raw = self.click_fallbacks.get(action.lower().strip())
        if raw is None:
            canon = self.resolve_action_name(action)
            raw = self.click_fallbacks.get(canon)
        if raw is None:
            canon = self.resolve_action_name(action)
            for k, v in self.click_fallbacks.items():
                if self.resolve_action_name(k) == canon:
                    raw = v
                    break
        return raw

    def set_click_fallback(self, action: str, target: Dict[str, Any]):
        """Set or update physical click fallback target for an action."""
        canon = self.resolve_action_name(action)
        self.click_fallbacks[canon] = target

    def to_dict(self) -> Dict[str, Any]:
        """Serialize cheat sheet to JSON-compatible dictionary."""
        return {
            "app_id": self.app_id,
            "app_name": self.app_name,
            "version": self.version,
            "shortcuts": self.shortcuts,
            "click_fallbacks": self.click_fallbacks,
            "metadata": {
                **self.metadata,
                "shortcut_count": len(self.shortcuts),
                "click_fallback_count": len(self.click_fallbacks),
                "last_updated": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppCheatSheet":
        """Deserialize cheat sheet from dictionary."""
        return cls(
            app_id=data["app_id"],
            app_name=data.get("app_name", data["app_id"]),
            version=data.get("version", "1.0.0"),
            shortcuts=data.get("shortcuts", {}),
            click_fallbacks=data.get("click_fallbacks", {}),
            metadata=data.get("metadata", {})
        )


def _build_builtin_cheat_sheets() -> Dict[str, AppCheatSheet]:
    """Instantiate built-in pre-baked cheat sheets for primary creative and productivity apps."""
    sheets = {}

    # 1. Canva Whiteboard
    canva = AppCheatSheet(
        app_id="canva_whiteboard",
        app_name="Canva Whiteboard",
        version="1.0.0",
        shortcuts={
            "text_tool": {"keys": ["t"], "hotkey": "t", "latency_ms": 5, "description": "Add Text Box"},
            "rectangle": {"keys": ["r"], "hotkey": "r", "latency_ms": 5, "description": "Draw Rectangle"},
            "circle": {"keys": ["c"], "hotkey": "c", "latency_ms": 5, "description": "Draw Circle"},
            "line": {"keys": ["l"], "hotkey": "l", "latency_ms": 5, "description": "Draw Line"},
            "draw_tool": {"keys": ["p"], "hotkey": "p", "latency_ms": 5, "description": "Draw Pen Tool"},
            "eraser": {"keys": ["e"], "hotkey": "e", "latency_ms": 5, "description": "Eraser Tool"},
            "select": {"keys": ["v"], "hotkey": "v", "latency_ms": 5, "description": "Select / Pointer Tool"},
            "sticky_note": {"keys": ["s"], "hotkey": "s", "latency_ms": 5, "description": "Add Sticky Note"},
            "duplicate": {"keys": ["cmd", "d"], "hotkey": "cmd+d", "latency_ms": 5, "description": "Duplicate Element"},
            "group": {"keys": ["cmd", "g"], "hotkey": "cmd+g", "latency_ms": 5, "description": "Group Elements"},
            "ungroup": {"keys": ["cmd", "shift", "g"], "hotkey": "cmd+shift+g", "latency_ms": 5, "description": "Ungroup Elements"},
            "undo": {"keys": ["cmd", "z"], "hotkey": "cmd+z", "latency_ms": 5, "description": "Undo Action"},
            "redo": {"keys": ["cmd", "shift", "z"], "hotkey": "cmd+shift+z", "latency_ms": 5, "description": "Redo Action"},
            "delete": {"keys": ["backspace"], "hotkey": "backspace", "latency_ms": 5, "description": "Delete Selected"},
            "zoom_in": {"keys": ["cmd", "="], "hotkey": "cmd+=", "latency_ms": 5, "description": "Zoom In"},
            "zoom_out": {"keys": ["cmd", "-"], "hotkey": "cmd+-", "latency_ms": 5, "description": "Zoom Out"},
            "zoom_to_fit": {"keys": ["alt", "0"], "hotkey": "alt+0", "latency_ms": 5, "description": "Zoom to Fit"},
            "magic_action": {"keys": ["/"], "hotkey": "/", "latency_ms": 5, "description": "Canva Magic Command"},
        },
        click_fallbacks={
            "toolbar_elements": {"anchor": "left_toolbar_elements", "norm_x": 0.02, "norm_y": 0.20, "latency_ms": 500},
            "toolbar_text": {"anchor": "left_toolbar_text", "norm_x": 0.02, "norm_y": 0.25, "latency_ms": 500},
            "toolbar_draw": {"anchor": "left_toolbar_draw", "norm_x": 0.02, "norm_y": 0.30, "latency_ms": 500},
            "eraser": {"anchor": "left_toolbar_eraser", "norm_x": 0.02, "norm_y": 0.35, "latency_ms": 500},
            "toolbar_templates": {"anchor": "left_toolbar_templates", "norm_x": 0.02, "norm_y": 0.15, "latency_ms": 500},
        },
        metadata={"platform": "web", "creator": "antigravity-os"}
    )
    sheets["canva_whiteboard"] = canva

    # 2. Figma
    figma = AppCheatSheet(
        app_id="figma",
        app_name="Figma",
        version="1.0.0",
        shortcuts={
            "select": {"keys": ["v"], "hotkey": "v", "latency_ms": 5, "description": "Move / Select Tool"},
            "frame": {"keys": ["f"], "hotkey": "f", "latency_ms": 5, "description": "Frame Tool"},
            "rectangle": {"keys": ["r"], "hotkey": "r", "latency_ms": 5, "description": "Rectangle Tool"},
            "line": {"keys": ["l"], "hotkey": "l", "latency_ms": 5, "description": "Line Tool"},
            "arrow": {"keys": ["shift", "l"], "hotkey": "shift+l", "latency_ms": 5, "description": "Arrow Tool"},
            "circle": {"keys": ["o"], "hotkey": "o", "latency_ms": 5, "description": "Ellipse / Circle Tool"},
            "draw_tool": {"keys": ["p"], "hotkey": "p", "latency_ms": 5, "description": "Pen Tool"},
            "pencil": {"keys": ["shift", "p"], "hotkey": "shift+p", "latency_ms": 5, "description": "Pencil Tool"},
            "eraser": {"keys": ["shift", "e"], "hotkey": "shift+e", "latency_ms": 5, "description": "Eraser Tool"},
            "text_tool": {"keys": ["t"], "hotkey": "t", "latency_ms": 5, "description": "Text Tool"},
            "hand": {"keys": ["h"], "hotkey": "h", "latency_ms": 5, "description": "Hand / Pan Tool"},
            "comment": {"keys": ["c"], "hotkey": "c", "latency_ms": 5, "description": "Comment Tool"},
            "duplicate": {"keys": ["cmd", "d"], "hotkey": "cmd+d", "latency_ms": 5, "description": "Duplicate in Place"},
            "group": {"keys": ["cmd", "g"], "hotkey": "cmd+g", "latency_ms": 5, "description": "Group Selection"},
            "ungroup": {"keys": ["cmd", "shift", "g"], "hotkey": "cmd+shift+g", "latency_ms": 5, "description": "Ungroup Selection"},
            "undo": {"keys": ["cmd", "z"], "hotkey": "cmd+z", "latency_ms": 5, "description": "Undo"},
            "redo": {"keys": ["cmd", "shift", "z"], "hotkey": "cmd+shift+z", "latency_ms": 5, "description": "Redo"},
            "delete": {"keys": ["backspace"], "hotkey": "backspace", "latency_ms": 5, "description": "Delete Element"},
            "zoom_in": {"keys": ["cmd", "="], "hotkey": "cmd+=", "latency_ms": 5, "description": "Zoom In"},
            "zoom_out": {"keys": ["cmd", "-"], "hotkey": "cmd+-", "latency_ms": 5, "description": "Zoom Out"},
            "zoom_to_fit": {"keys": ["shift", "1"], "hotkey": "shift+1", "latency_ms": 5, "description": "Zoom to Fit"},
            "zoom_to_selection": {"keys": ["shift", "2"], "hotkey": "shift+2", "latency_ms": 5, "description": "Zoom to Selection"},
        },
        click_fallbacks={
            "toolbar_frame": {"anchor": "top_toolbar_frame", "norm_x": 0.08, "norm_y": 0.02, "latency_ms": 500},
            "toolbar_shape": {"anchor": "top_toolbar_shape", "norm_x": 0.11, "norm_y": 0.02, "latency_ms": 500},
            "toolbar_pen": {"anchor": "top_toolbar_pen", "norm_x": 0.14, "norm_y": 0.02, "latency_ms": 500},
            "eraser": {"anchor": "top_toolbar_eraser", "norm_x": 0.22, "norm_y": 0.02, "latency_ms": 500},
            "toolbar_text": {"anchor": "top_toolbar_text", "norm_x": 0.17, "norm_y": 0.02, "latency_ms": 500},
            "toolbar_hand": {"anchor": "top_toolbar_hand", "norm_x": 0.20, "norm_y": 0.02, "latency_ms": 500},
        },
        metadata={"platform": "web/desktop", "creator": "antigravity-os"}
    )
    sheets["figma"] = figma

    # 3. Apple Freeform
    freeform = AppCheatSheet(
        app_id="apple_freeform",
        app_name="Apple Freeform",
        version="1.0.0",
        shortcuts={
            "select": {"keys": ["v"], "hotkey": "v", "latency_ms": 5, "description": "Pointer Selection"},
            "sticky_note": {"keys": ["cmd", "shift", "s"], "hotkey": "cmd+shift+s", "latency_ms": 5, "description": "Insert Sticky Note"},
            "text_tool": {"keys": ["cmd", "shift", "t"], "hotkey": "cmd+shift+t", "latency_ms": 5, "description": "Insert Text Box"},
            "shapes": {"keys": ["cmd", "shift", "h"], "hotkey": "cmd+shift+h", "latency_ms": 5, "description": "Insert Shape Menu"},
            "draw_tool": {"keys": ["cmd", "shift", "p"], "hotkey": "cmd+shift+p", "latency_ms": 5, "description": "Toggle Markup Drawing Pen"},
            "pen": {"keys": ["p"], "hotkey": "p", "latency_ms": 5, "description": "Pen Tool"},
            "eraser": {"keys": ["e"], "hotkey": "e", "latency_ms": 5, "description": "Eraser Tool"},
            "rectangle": {"keys": ["r"], "hotkey": "r", "latency_ms": 5, "description": "Rectangle Tool"},
            "circle": {"keys": ["c"], "hotkey": "c", "latency_ms": 5, "description": "Circle Tool"},
            "line": {"keys": ["l"], "hotkey": "l", "latency_ms": 5, "description": "Line Connector"},
            "duplicate": {"keys": ["cmd", "d"], "hotkey": "cmd+d", "latency_ms": 5, "description": "Duplicate Selection"},
            "group": {"keys": ["cmd", "g"], "hotkey": "cmd+g", "latency_ms": 5, "description": "Group Selection"},
            "ungroup": {"keys": ["cmd", "shift", "g"], "hotkey": "cmd+shift+g", "latency_ms": 5, "description": "Ungroup Selection"},
            "undo": {"keys": ["cmd", "z"], "hotkey": "cmd+z", "latency_ms": 5, "description": "Undo"},
            "redo": {"keys": ["cmd", "shift", "z"], "hotkey": "cmd+shift+z", "latency_ms": 5, "description": "Redo"},
            "delete": {"keys": ["backspace"], "hotkey": "backspace", "latency_ms": 5, "description": "Delete Selection"},
            "zoom_in": {"keys": ["cmd", "="], "hotkey": "cmd+=", "latency_ms": 5, "description": "Zoom In"},
            "zoom_out": {"keys": ["cmd", "-"], "hotkey": "cmd+-", "latency_ms": 5, "description": "Zoom Out"},
            "zoom_to_fit": {"keys": ["cmd", "0"], "hotkey": "cmd+0", "latency_ms": 5, "description": "Zoom to 100%"},
        },
        click_fallbacks={
            "toolbar_sticky": {"anchor": "top_toolbar_sticky", "norm_x": 0.40, "norm_y": 0.04, "latency_ms": 500},
            "toolbar_shape": {"anchor": "top_toolbar_shape", "norm_x": 0.45, "norm_y": 0.04, "latency_ms": 500},
            "toolbar_text": {"anchor": "top_toolbar_text", "norm_x": 0.50, "norm_y": 0.04, "latency_ms": 500},
            "toolbar_draw": {"anchor": "top_toolbar_draw", "norm_x": 0.55, "norm_y": 0.04, "latency_ms": 500},
            "eraser": {"anchor": "top_toolbar_eraser", "norm_x": 0.58, "norm_y": 0.04, "latency_ms": 500},
        },
        metadata={"platform": "macos_native", "creator": "antigravity-os"}
    )
    sheets["apple_freeform"] = freeform

    # 4. Google Slides
    slides = AppCheatSheet(
        app_id="google_slides",
        app_name="Google Slides",
        version="1.0.0",
        shortcuts={
            "select": {"keys": ["esc"], "hotkey": "esc", "latency_ms": 5, "description": "Select / Deselect Cursor"},
            "text_tool": {"keys": ["t"], "hotkey": "t", "latency_ms": 5, "description": "Text Box Tool"},
            "rectangle": {"keys": ["r"], "hotkey": "r", "latency_ms": 5, "description": "Rectangle Shape Tool"},
            "circle": {"keys": ["c"], "hotkey": "c", "latency_ms": 5, "description": "Circle / Oval Tool"},
            "line": {"keys": ["l"], "hotkey": "l", "latency_ms": 5, "description": "Line Tool"},
            "new_slide": {"keys": ["cmd", "m"], "hotkey": "cmd+m", "latency_ms": 5, "description": "Insert New Slide"},
            "duplicate": {"keys": ["cmd", "d"], "hotkey": "cmd+d", "latency_ms": 5, "description": "Duplicate Element / Slide"},
            "group": {"keys": ["cmd", "option", "g"], "hotkey": "cmd+option+g", "latency_ms": 5, "description": "Group Elements"},
            "ungroup": {"keys": ["cmd", "option", "shift", "g"], "hotkey": "cmd+option+shift+g", "latency_ms": 5, "description": "Ungroup Elements"},
            "undo": {"keys": ["cmd", "z"], "hotkey": "cmd+z", "latency_ms": 5, "description": "Undo"},
            "redo": {"keys": ["cmd", "y"], "hotkey": "cmd+y", "latency_ms": 5, "description": "Redo"},
            "delete": {"keys": ["backspace"], "hotkey": "backspace", "latency_ms": 5, "description": "Delete Selection"},
            "zoom_in": {"keys": ["cmd", "option", "="], "hotkey": "cmd+option+=", "latency_ms": 5, "description": "Zoom In"},
            "zoom_out": {"keys": ["cmd", "option", "-"], "hotkey": "cmd+option+-", "latency_ms": 5, "description": "Zoom Out"},
            "present": {"keys": ["cmd", "enter"], "hotkey": "cmd+enter", "latency_ms": 5, "description": "Start Presentation"},
        },
        click_fallbacks={
            "toolbar_select": {"anchor": "top_toolbar_select", "norm_x": 0.15, "norm_y": 0.08, "latency_ms": 500},
            "toolbar_text": {"anchor": "top_toolbar_text", "norm_x": 0.18, "norm_y": 0.08, "latency_ms": 500},
            "toolbar_shape": {"anchor": "top_toolbar_shape", "norm_x": 0.22, "norm_y": 0.08, "latency_ms": 500},
            "toolbar_line": {"anchor": "top_toolbar_line", "norm_x": 0.26, "norm_y": 0.08, "latency_ms": 500},
        },
        metadata={"platform": "web", "creator": "antigravity-os"}
    )
    sheets["google_slides"] = slides

    return sheets


class AppCheatSheetEngine:
    """
    Subsystem engine managing application cheat sheets with dynamic JSON persistence
    and O(1) Keyboard-First action plan resolution.
    """

    def __init__(self, storage_dir: Optional[str] = None):
        self.storage_dir = storage_dir or DEFAULT_STORAGE_DIR
        self.cheat_sheets: Dict[str, AppCheatSheet] = _build_builtin_cheat_sheets()

        # Load persisted custom cheat sheets from disk
        self._load_all_from_disk()

    def resolve_app_id(self, app_id: str) -> str:
        """Resolve app aliases (e.g. 'canva' -> 'canva_whiteboard')."""
        normalized = app_id.lower().strip().replace("-", "_").replace(" ", "_")
        return APP_ALIASES.get(normalized, normalized)

    def get_cheat_sheet(self, app_id: str) -> Optional[AppCheatSheet]:
        """Retrieve cheat sheet by app ID or alias."""
        resolved = self.resolve_app_id(app_id)
        return self.cheat_sheets.get(resolved)

    def register_cheat_sheet(self, sheet: AppCheatSheet, persist: bool = True) -> AppCheatSheet:
        """Register or update a cheat sheet in memory, optionally persisting to disk."""
        resolved = self.resolve_app_id(sheet.app_id)
        sheet.app_id = resolved
        self.cheat_sheets[resolved] = sheet
        if persist:
            self.save_cheat_sheet(sheet)
        return sheet

    def register_shortcut(
        self,
        app_id: str,
        action: str,
        keys: Union[str, List[str], Dict[str, Any]],
        description: Optional[str] = None,
        persist: bool = True
    ) -> Dict[str, Any]:
        """Register or update a single keyboard shortcut for an app."""
        resolved = self.resolve_app_id(app_id)
        sheet = self.get_cheat_sheet(resolved)
        if not sheet:
            sheet = AppCheatSheet(
                app_id=resolved,
                app_name=resolved.replace("_", " ").title()
            )
            self.cheat_sheets[resolved] = sheet

        sheet.set_shortcut(action, keys, description=description)
        if persist:
            self.save_cheat_sheet(sheet)
        return sheet.get_shortcut(action) or {}

    def learn_shortcut(
        self,
        app_id: str,
        action: str,
        keys: Union[str, List[str], Dict[str, Any]],
        description: Optional[str] = None,
        persist: bool = True
    ) -> Dict[str, Any]:
        """Semantic alias for dynamic shortcut discovery and learning."""
        return self.register_shortcut(app_id, action, keys, description=description, persist=persist)

    def get_action_execution_plan(
        self,
        app_id: str,
        action: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Synthesizes an O(1) action execution plan.
        Strictly prioritizes ~5ms CoreGraphics keyboard shortcuts over physical clicks (Keyboard-First Invariant).
        Falls back to registered click targets or dynamic discovery if no shortcut exists.
        """
        resolved_app = self.resolve_app_id(app_id)
        sheet = self.get_cheat_sheet(resolved_app)

        if not sheet:
            return {
                "app_id": resolved_app,
                "action": action,
                "strategy": "dynamic_discovery",
                "action_type": "discover_and_click",
                "requires_perception": True,
                "estimated_latency_ms": 800,
                "confidence": 0.3,
                "source": "unknown_app",
                "description": f"Application '{app_id}' has no registered cheat sheet; fallback to dynamic perception"
            }

        canon_action = sheet.resolve_action_name(action)

        # 1. PRIORITY 1: Direct 5ms Keyboard Shortcut
        shortcut = sheet.get_shortcut(action) or sheet.get_shortcut(canon_action)
        if shortcut and shortcut.get("keys"):
            return {
                "app_id": sheet.app_id,
                "app_name": sheet.app_name,
                "action": action,
                "canonical_action": canon_action,
                "strategy": "keyboard",
                "action_type": "hotkey",
                "keys": shortcut["keys"],
                "hotkey": shortcut["hotkey"],
                "estimated_latency_ms": shortcut.get("latency_ms", 5),
                "confidence": 1.0,
                "source": "cheat_sheet",
                "description": shortcut.get("description") or f"Direct 5ms keyboard shortcut '{shortcut['hotkey']}' for '{action}' in {sheet.app_name}"
            }

        # 2. PRIORITY 2: UI Click Fallback Target
        click_fallback = sheet.get_click_fallback(action) or sheet.get_click_fallback(canon_action)
        if click_fallback:
            return {
                "app_id": sheet.app_id,
                "app_name": sheet.app_name,
                "action": action,
                "canonical_action": canon_action,
                "strategy": "click",
                "action_type": "click",
                "target": click_fallback,
                "estimated_latency_ms": click_fallback.get("latency_ms", 500),
                "confidence": 0.8,
                "source": "click_fallback",
                "description": f"UI click fallback for '{action}' in {sheet.app_name}"
            }

        # 3. PRIORITY 3: Dynamic Perception Discovery Fallback
        return {
            "app_id": sheet.app_id,
            "app_name": sheet.app_name,
            "action": action,
            "canonical_action": canon_action,
            "strategy": "dynamic_discovery",
            "action_type": "discover_and_click",
            "requires_perception": True,
            "estimated_latency_ms": 800,
            "confidence": 0.5,
            "source": "dynamic_discovery",
            "description": f"No shortcut or click fallback for '{action}' in {sheet.app_name}; fallback to dynamic perception"
        }

    def save_cheat_sheet(self, sheet: AppCheatSheet) -> str:
        """Persist a cheat sheet to disk atomically adhering to schema."""
        os.makedirs(self.storage_dir, exist_ok=True)
        file_path = os.path.join(self.storage_dir, f"{sheet.app_id}.json")
        temp_path = f"{file_path}.tmp"

        payload = sheet.to_dict()
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.flush()
            os.fsync(f.fileno())

        os.replace(temp_path, file_path)
        return file_path

    def _load_all_from_disk(self):
        """Load all JSON cheat sheet files present in the storage directory."""
        if not os.path.exists(self.storage_dir):
            return

        try:
            for fname in os.listdir(self.storage_dir):
                if not fname.endswith(".json") or fname.endswith(".tmp"):
                    continue
                fpath = os.path.join(self.storage_dir, fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    app_id = data.get("app_id")
                    if app_id:
                        sheet = AppCheatSheet.from_dict(data)
                        resolved = self.resolve_app_id(app_id)
                        # Merge on top of built-in if already present
                        if resolved in self.cheat_sheets:
                            builtin = self.cheat_sheets[resolved]
                            builtin.shortcuts.update(sheet.shortcuts)
                            builtin.click_fallbacks.update(sheet.click_fallbacks)
                            builtin.metadata.update(sheet.metadata)
                        else:
                            self.cheat_sheets[resolved] = sheet
                except Exception:
                    continue
        except Exception:
            pass

    def list_available_apps(self) -> List[Dict[str, Any]]:
        """Return summary of all registered cheat sheet applications."""
        return [
            {
                "app_id": s.app_id,
                "app_name": s.app_name,
                "version": s.version,
                "shortcut_count": len(s.shortcuts),
                "click_fallback_count": len(s.click_fallbacks)
            }
            for s in self.cheat_sheets.values()
        ]
