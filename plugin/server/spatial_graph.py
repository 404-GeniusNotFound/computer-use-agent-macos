#!/usr/bin/env python3
"""
🧠 SpatialMemoryGraph: Episodic Relational Scene Graph Engine (2026 Architecture)
Antigravity-OS Universal Memory Subsystem

Replaces amnesic Markovian perception with a structured relational scene graph,
enabling sub-millisecond (<1ms) multi-turn spatial continuity across drawing
and UI automation sessions.

Integrates AppCheatSheetEngine for O(1) Keyboard-First Tool Resolution,
prioritizing ~5ms CoreGraphics shortcuts over physical toolbar clicks.

Manages schema: 'spatial.memory.v1' (persisted in canvas_memory.json).
Tracks:
  - Canvas bounding frame (x, y, width, height)
  - Normalized coordinate transforms (norm_x, norm_y) <-> (screen_x, screen_y)
  - Landmark nodes: forehead, chin, left_eye, right_eye, bridge_hub, etc.
  - Relational spatial edges and geometric constraints
  - O(1) Keyboard-First tool execution plans via AppCheatSheetEngine
"""

import os
import json
import time
import datetime
from typing import Optional, Dict, Any, Tuple, List, Union


class SpatialMemoryGraph:
    """
    Episodic Spatial Memory Graph Engine managing schema spatial.memory.v1.
    Provides sub-millisecond (<1ms) anchor coordinate retrieval, atomic persistence,
    and O(1) Keyboard-First tool action resolution.
    """

    SCHEMA = "spatial.memory.v1"
    VERSION = "1.0.0"

    def __init__(self, storage_path: Optional[str] = None, cheat_sheet_engine: Optional[Any] = None, playbook_engine: Optional[Any] = None):
        self.storage_path = storage_path or "canvas_memory.json"
        self.canvas: Optional[Dict[str, Any]] = None
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self.metadata: Dict[str, Any] = {
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "version": self.VERSION
        }

        # Initialize AppCheatSheetEngine for O(1) keyboard-first tool resolution
        if cheat_sheet_engine is not None:
            self.cheat_sheet_engine = cheat_sheet_engine
        else:
            try:
                from .cheat_sheet_engine import AppCheatSheetEngine
                self.cheat_sheet_engine = AppCheatSheetEngine()
            except ImportError:
                try:
                    from cheat_sheet_engine import AppCheatSheetEngine
                    self.cheat_sheet_engine = AppCheatSheetEngine()
                except ImportError:
                    self.cheat_sheet_engine = None

        # Initialize PlaybookEngine for instant O(1) procedural playbook lookup
        if playbook_engine is not None:
            self.playbook_engine = playbook_engine
        else:
            try:
                from .playbook_engine import PlaybookEngine
                self.playbook_engine = PlaybookEngine()
            except ImportError:
                try:
                    from playbook_engine import PlaybookEngine
                    self.playbook_engine = PlaybookEngine()
                except ImportError:
                    self.playbook_engine = None

        # Auto-load if file exists
        if os.path.exists(self.storage_path):
            try:
                self.load(self.storage_path)
            except Exception:
                pass

    def register_canvas(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        metadata: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Register physical screen bounding box for the digital canvas.
        Re-computes physical screen coordinates for all previously committed landmarks.
        """
        self.canvas = {
            "x": float(x),
            "y": float(y),
            "width": float(width),
            "height": float(height),
            "metadata": metadata or {}
        }

        # Recompute physical screen coordinates for all existing nodes
        for name, node in self.nodes.items():
            norm_x = node.get("norm_x", 0.0)
            norm_y = node.get("norm_y", 0.0)
            node["screen_x"] = round(float(x) + norm_x * float(width), 2)
            node["screen_y"] = round(float(y) + norm_y * float(height), 2)

        return self.canvas

    def commit_feature(
        self,
        name: str,
        norm_x: float,
        norm_y: float,
        category: str = "landmark",
        properties: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Commit a semantic landmark or geometric feature node into the spatial graph.
        Calculates screen coordinates if canvas is already registered.
        """
        norm_x = float(norm_x)
        norm_y = float(norm_y)

        screen_x = None
        screen_y = None
        if self.canvas is not None:
            screen_x = round(self.canvas["x"] + norm_x * self.canvas["width"], 2)
            screen_y = round(self.canvas["y"] + norm_y * self.canvas["height"], 2)

        node = {
            "name": name,
            "norm_x": norm_x,
            "norm_y": norm_y,
            "screen_x": screen_x,
            "screen_y": screen_y,
            "category": category,
            "properties": properties or {},
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }
        self.nodes[name] = node
        return node

    def add_edge(
        self,
        source: str,
        target: str,
        relationship: str = "connected_to",
        properties: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """Add a directed or relational edge between two spatial nodes."""
        edge = {
            "source": source,
            "target": target,
            "relationship": relationship,
            "properties": properties or {}
        }
        self.edges.append(edge)
        return edge

    def get_anchor(self, name: str) -> Optional[Dict[str, float]]:
        """
        Sub-millisecond retrieval (<1ms) of anchor coordinate dictionary.
        Returns {'norm_x': float, 'norm_y': float, 'screen_x': float, 'screen_y': float} or None.
        """
        node = self.nodes.get(name)
        if not node:
            return None
        return {
            "norm_x": node["norm_x"],
            "norm_y": node["norm_y"],
            "screen_x": node.get("screen_x"),
            "screen_y": node.get("screen_y")
        }

    def get_screen_coords(self, name: str) -> Optional[Tuple[float, float]]:
        """
        Sub-millisecond retrieval (<1ms) of anchor physical screen coordinates as (x, y).
        Returns None if node not found or canvas not registered.
        """
        node = self.nodes.get(name)
        if not node or node.get("screen_x") is None or node.get("screen_y") is None:
            return None
        return (node["screen_x"], node["screen_y"])

    def to_screen_coords(self, norm_x: float, norm_y: float) -> Tuple[float, float]:
        """Convert arbitrary normalized [0.0, 1.0] coordinates to physical screen coordinates."""
        if not self.canvas:
            return (0.0, 0.0)
        return (round(self.canvas["x"] + float(norm_x) * self.canvas["width"], 2),
                round(self.canvas["y"] + float(norm_y) * self.canvas["height"], 2))

    # -------------------------------------------------------------------------
    # O(1) Keyboard-First Tool Action Resolution Subsystem
    # -------------------------------------------------------------------------

    def get_action_execution_plan(
        self,
        app_id: str,
        action: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Retrieve O(1) action execution plan from AppCheatSheetEngine.
        Prioritizes 5ms keyboard shortcuts over clicks.
        """
        if self.cheat_sheet_engine:
            return self.cheat_sheet_engine.get_action_execution_plan(app_id, action, context=context)
        return {
            "app_id": app_id,
            "action": action,
            "strategy": "dynamic_discovery",
            "action_type": "discover_and_click",
            "requires_perception": True,
            "estimated_latency_ms": 800,
            "confidence": 0.3,
            "source": "engine_unavailable",
            "description": "AppCheatSheetEngine not available; fallback to perception"
        }

    def resolve_tool_action(
        self,
        app_id: str,
        action: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        O(1) tool action resolution combining keyboard-first shortcuts and spatial memory anchor coordinates.
        - If keyboard shortcut exists: returns instant ~5ms hotkey plan.
        - If click fallback: enriches with physical screen coordinates from spatial scene graph anchors.
        - If unknown: returns dynamic perception discovery plan.
        """
        plan = self.get_action_execution_plan(app_id, action, context=context)

        # If keyboard shortcut, execution is immediately ready (<5ms)
        if plan.get("strategy") == "keyboard":
            plan["execution_ready"] = True
            return plan

        # If click strategy, resolve target coordinates from spatial memory
        if plan.get("strategy") == "click":
            target = plan.get("target", {})
            anchor_name = target.get("anchor")

            if anchor_name and anchor_name in self.nodes:
                anchor_info = self.get_anchor(anchor_name)
                if anchor_info:
                    plan["screen_x"] = anchor_info.get("screen_x")
                    plan["screen_y"] = anchor_info.get("screen_y")
                    plan["norm_x"] = anchor_info.get("norm_x")
                    plan["norm_y"] = anchor_info.get("norm_y")
                    plan["anchor_resolved"] = True
            elif "norm_x" in target and "norm_y" in target:
                plan["norm_x"] = target["norm_x"]
                plan["norm_y"] = target["norm_y"]
                if self.canvas is not None:
                    sx, sy = self.to_screen_coords(target["norm_x"], target["norm_y"])
                    plan["screen_x"] = sx
                    plan["screen_y"] = sy
                    plan["anchor_resolved"] = True
                else:
                    plan["anchor_resolved"] = False

            plan["execution_ready"] = (plan.get("screen_x") is not None)
            return plan

        plan["execution_ready"] = False
        return plan

    def resolve_action(
        self,
        app_id: str,
        action: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Semantic alias for resolve_tool_action."""
        return self.resolve_tool_action(app_id, action, context=context)

    def register_app_shortcut(
        self,
        app_id: str,
        action: str,
        keys: Union[str, List[str], Dict[str, Any]],
        description: Optional[str] = None,
        persist: bool = True
    ) -> Dict[str, Any]:
        """Register or update a shortcut in the underlying AppCheatSheetEngine."""
        if self.cheat_sheet_engine:
            return self.cheat_sheet_engine.register_shortcut(
                app_id, action, keys, description=description, persist=persist
            )
        return {}

    def register_app_cheat_sheet(self, sheet: Any, persist: bool = True) -> Any:
        """Register a full cheat sheet in the underlying AppCheatSheetEngine."""
        if self.cheat_sheet_engine:
            return self.cheat_sheet_engine.register_cheat_sheet(sheet, persist=persist)
        return sheet

    # -------------------------------------------------------------------------
    # Procedural Playbook Resolution Subsystem (O(1) Lookup)
    # -------------------------------------------------------------------------

    def get_playbook(self, app_id: str, task_id: str) -> Optional[Any]:
        """
        Instant O(1) procedural playbook lookup via PlaybookEngine.
        Returns PlaybookSpec or None.
        """
        if self.playbook_engine:
            return self.playbook_engine.get_playbook(app_id, task_id)
        return None

    def resolve_playbook_macro(
        self,
        app_id: str,
        task_id: str,
        include_inter_step_delays: bool = False
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Retrieve playbook specification and compile to executable motor macro in O(1).
        Returns list of motor action dictionaries or None if playbook not found.
        """
        if not self.playbook_engine:
            return None
        spec = self.playbook_engine.get_playbook(app_id, task_id)
        if not spec:
            return None
        return self.playbook_engine.compile_to_macro(
            spec, include_inter_step_delays=include_inter_step_delays
        )

    def register_playbook(self, spec: Any) -> Optional[str]:
        """Register and save a procedural playbook into PlaybookEngine."""
        if self.playbook_engine:
            return self.playbook_engine.save_playbook(spec)
        return None

    def list_playbooks(self, app_id: Optional[str] = None) -> List[Any]:
        """List all playbooks registered in PlaybookEngine."""
        if self.playbook_engine:
            return self.playbook_engine.list_playbooks(app_id=app_id)
        return []

    # -------------------------------------------------------------------------
    # Persistence & Serialization
    # -------------------------------------------------------------------------

    def serialize(self, path: Optional[str] = None) -> str:
        """
        Persist spatial scene graph to disk adhering to schema spatial.memory.v1.
        Returns the formatted JSON string.
        """
        target_path = path or self.storage_path
        payload = self.to_dict()
        data_str = json.dumps(payload, indent=2)

        target_dir = os.path.dirname(os.path.abspath(target_path))
        if target_dir:
            os.makedirs(target_dir, exist_ok=True)

        temp_path = target_path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(data_str)
        os.replace(temp_path, target_path)

        return data_str

    def load(self, path: Optional[str] = None) -> Dict[str, Any]:
        """
        Load spatial scene graph from disk and validate schema.
        """
        target_path = path or self.storage_path
        with open(target_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        schema = data.get("schema")
        if schema and schema != self.SCHEMA:
            raise ValueError(f"Schema mismatch: expected {self.SCHEMA}, found {schema}")

        self.canvas = data.get("canvas")
        self.nodes = data.get("nodes", {})
        self.edges = data.get("edges", [])
        self.metadata = data.get("metadata", {})
        return data

    def to_dict(self) -> Dict[str, Any]:
        """Return full JSON-serializable scene graph payload."""
        return {
            "schema": self.SCHEMA,
            "version": self.metadata.get("version", self.VERSION),
            "canvas": self.canvas,
            "nodes": self.nodes,
            "edges": self.edges,
            "metadata": {
                **self.metadata,
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
                "cheat_sheet_engine_active": self.cheat_sheet_engine is not None,
                "playbook_engine_active": self.playbook_engine is not None,
                "last_updated": datetime.datetime.now(datetime.timezone.utc).isoformat()
            }
        }
