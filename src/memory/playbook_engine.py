#!/usr/bin/env python3
"""
⚡ PlaybookEngine: Autonomous Procedural Playbook Synthesis & Fast Macro Execution
Antigravity-OS Universal Memory & Actuation Subsystem (Schema: playbook.v1)

Transforms repetitive computer-use and drawing tasks from slow visual exploration
into sub-second deterministic muscle-memory execution via modular Markdown playbooks.

Features:
  - PlaybookAction dataclass: typed step definitions (key_press, click, drag, type_text, wait, assert)
  - PlaybookSpec dataclass: complete playbook metadata adhering to schema playbook.v1
  - Dual Serialization: YAML frontmatter + structured Markdown table representation
  - Atomic CRUD Operations: disk persistence at ~/.antigravity/playbooks/<app_id>/<task_id>.md
  - Fast Execution Compiler: compiles PlaybookSpec into motor action dicts for FastActuator / DecoupledCoordinator
  - Canonical Built-in Playbooks: Google Slides presentation creation, Canva Whiteboard canvas setup
"""

import os
import re
import sys
import json
import time
import datetime
from dataclasses import dataclass, field, asdict
from typing import Optional, Dict, Any, Tuple, List, Union

DEFAULT_PLAYBOOK_STORAGE_DIR = os.path.expanduser("~/.antigravity/playbooks")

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

@dataclass
class PlaybookAction:
    """
    Atomic procedural action within a Playbook execution plan.
    Represents a low-latency UI actuation, assertion, or synchronization step.
    """
    step_id: int
    action_type: str  # key_press, click, drag, type_text, wait, assert, hotkey, etc.
    key_shortcut: Optional[str] = None
    selector: Optional[str] = None
    coordinates: Optional[Tuple[int, int]] = None
    wait_ms: int = 50
    assertion_type: Optional[str] = None
    assertion_target: Optional[str] = None
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert action to serializable dictionary."""
        return {
            "step_id": self.step_id,
            "action_type": self.action_type,
            "key_shortcut": self.key_shortcut,
            "selector": self.selector,
            "coordinates": list(self.coordinates) if self.coordinates is not None else None,
            "wait_ms": self.wait_ms,
            "assertion_type": self.assertion_type,
            "assertion_target": self.assertion_target,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlaybookAction":
        """Reconstruct action from dictionary."""
        coords = data.get("coordinates")
        parsed_coords = None
        if coords and isinstance(coords, (list, tuple)) and len(coords) >= 2:
            parsed_coords = (int(coords[0]), int(coords[1]))

        return cls(
            step_id=int(data.get("step_id", 0)),
            action_type=str(data.get("action_type", "wait")).strip(),
            key_shortcut=data.get("key_shortcut"),
            selector=data.get("selector"),
            coordinates=parsed_coords,
            wait_ms=int(data.get("wait_ms", 50)),
            assertion_type=data.get("assertion_type"),
            assertion_target=data.get("assertion_target"),
            description=str(data.get("description", "")).strip(),
        )

@dataclass
class PlaybookSpec:
    """
    Complete procedural playbook specification managing schema playbook.v1.
    """
    app_id: str
    task_id: str
    version: str = "1.0.0"
    title: str = ""
    description: str = ""
    avg_duration_sec: float = 0.0
    tags: List[str] = field(default_factory=list)
    actions: List[PlaybookAction] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert specification to dictionary."""
        return {
            "schema": "playbook.v1",
            "app_id": self.app_id,
            "task_id": self.task_id,
            "version": self.version,
            "title": self.title,
            "description": self.description,
            "avg_duration_sec": self.avg_duration_sec,
            "tags": list(self.tags),
            "actions": [a.to_dict() for a in self.actions],
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlaybookSpec":
        """Reconstruct specification from dictionary."""
        raw_actions = data.get("actions", [])
        actions = [
            a if isinstance(a, PlaybookAction) else PlaybookAction.from_dict(a)
            for a in raw_actions
        ]
        return cls(
            app_id=str(data.get("app_id", "")).strip(),
            task_id=str(data.get("task_id", "")).strip(),
            version=str(data.get("version", "1.0.0")).strip(),
            title=str(data.get("title", "")).strip(),
            description=str(data.get("description", "")).strip(),
            avg_duration_sec=float(data.get("avg_duration_sec", 0.0)),
            tags=list(data.get("tags", [])),
            actions=actions,
            metadata=dict(data.get("metadata", {})),
        )

    def to_markdown(self) -> str:
        """Serialize playbook specification to Markdown with YAML frontmatter."""
        return serialize_playbook_markdown(self)

    @classmethod
    def from_markdown(cls, text: str) -> "PlaybookSpec":
        """Deserialize playbook specification from Markdown with YAML frontmatter."""
        return deserialize_playbook_markdown(text)

def _parse_yaml_frontmatter_value(val_str: str) -> Any:
    """Parse a single YAML scalar value with type awareness."""
    val_str = val_str.strip()
    if not val_str or val_str in ("~", "null", "None"):
        return None
    if val_str.lower() in ("true", "yes", "on"):
        return True
    if val_str.lower() in ("false", "no", "off"):
        return False
    if (val_str.startswith('"') and val_str.endswith('"')) or (val_str.startswith("'") and val_str.endswith("'")):
        return val_str[1:-1]
    try:
        if val_str.isdigit() or (val_str.startswith("-") and val_str[1:].isdigit()):
            return int(val_str)
    except ValueError:
        pass
    try:
        return float(val_str)
    except ValueError:
        pass
    if val_str.startswith("[") and val_str.endswith("]"):
        inner = val_str[1:-1].strip()
        if not inner:
            return []
        items = [i.strip() for i in inner.split(",")]
        return [_parse_yaml_frontmatter_value(i) for i in items]
    if val_str.startswith("{") and val_str.endswith("}"):
        try:
            return json.loads(val_str)
        except Exception:
            pass
    return val_str

def parse_yaml_frontmatter(yaml_text: str) -> Dict[str, Any]:
    """
    Robust pure-Python YAML parser for playbook frontmatter metadata.
    Handles top-level keys, multiline lists (- item), nested metadata dictionaries,
    and fallback to PyYAML if present.
    """
    try:
        import yaml
        res = yaml.safe_load(yaml_text)
        if isinstance(res, dict):
            return res
    except Exception:
        pass

    result: Dict[str, Any] = {}
    lines = yaml_text.splitlines()
    current_key: Optional[str] = None

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        indent = len(line) - len(line.lstrip())

        if stripped.startswith("- ") and current_key is not None:
            item_val = _parse_yaml_frontmatter_value(stripped[2:])
            if current_key not in result or not isinstance(result[current_key], list):
                result[current_key] = []
            result[current_key].append(item_val)
            continue

        if indent > 0 and ":" in stripped and current_key is not None:
            sub_k, sub_v = stripped.split(":", 1)
            sub_k = sub_k.strip()
            sub_val = _parse_yaml_frontmatter_value(sub_v)
            if current_key not in result or not isinstance(result[current_key], dict):
                result[current_key] = {}
            result[current_key][sub_k] = sub_val
            continue

        if ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip()
            v_stripped = v.strip()
            if not v_stripped:
                current_key = k
                result[current_key] = {}
            else:
                current_key = k
                parsed_val = _parse_yaml_frontmatter_value(v_stripped)
                result[current_key] = parsed_val

    return result

def serialize_yaml_frontmatter(spec: PlaybookSpec) -> str:
    """Serialize PlaybookSpec metadata to YAML frontmatter string."""
    lines = [
        "---",
        "schema: playbook.v1",
        f"app_id: {spec.app_id}",
        f"task_id: {spec.task_id}",
        f"version: {spec.version}",
        f'title: "{spec.title}"',
        f'description: "{spec.description}"',
        f"avg_duration_sec: {spec.avg_duration_sec}",
    ]

    if spec.tags:
        lines.append("tags:")
        for tag in spec.tags:
            lines.append(f"  - {tag}")
    else:
        lines.append("tags: []")

    if spec.metadata:
        lines.append("metadata:")
        for mk, mv in spec.metadata.items():
            if isinstance(mv, (str, int, float, bool)):
                lines.append(f"  {mk}: {mv}")
            else:
                lines.append(f"  {mk}: {json.dumps(mv)}")
    else:
        lines.append("metadata: {}")

    lines.append("---")
    return "\n".join(lines)

def serialize_playbook_markdown(spec: PlaybookSpec) -> str:
    """
    Serialize a PlaybookSpec into complete Markdown document:
    YAML frontmatter followed by markdown header and structured action table.
    """
    frontmatter = serialize_yaml_frontmatter(spec)
    title_header = f"# {spec.title or spec.task_id}\n\n{spec.description or ''}\n".strip()

    table_header = (
        "| Step | Action Type | Key / Shortcut | Selector | Coordinates | Wait (ms) | Assertion Type | Assertion Target | Description |\n"
        "|---|---|---|---|---|---|---|---|---|"
    )

    rows = []
    for action in spec.actions:
        key_str = action.key_shortcut if action.key_shortcut else "-"
        sel_str = action.selector if action.selector else "-"
        coord_str = f"({action.coordinates[0]}, {action.coordinates[1]})" if action.coordinates else "-"
        wait_str = str(action.wait_ms)
        assert_type = action.assertion_type if action.assertion_type else "-"
        assert_target = action.assertion_target if action.assertion_target else "-"
        desc_str = action.description if action.description else "-"

        key_str = key_str.replace("|", "\\|")
        sel_str = sel_str.replace("|", "\\|")
        desc_str = desc_str.replace("|", "\\|")

        rows.append(
            f"| {action.step_id} | {action.action_type} | {key_str} | {sel_str} | {coord_str} | {wait_str} | {assert_type} | {assert_target} | {desc_str} |"
        )

    table_body = "\n".join(rows) if rows else "| 1 | wait | - | - | - | 50 | - | - | Empty action plan |"
    return f"{frontmatter}\n\n{title_header}\n\n{table_header}\n{table_body}\n"

def _parse_coordinates(coord_str: str) -> Optional[Tuple[int, int]]:
    """Parse coordinate string e.g. '(120, 42)' or '120, 42' into (int, int)."""
    if not coord_str or coord_str.strip() in ("-", "None", "~", ""):
        return None
    match = re.search(r"\(?\s*(\d+)\s*,\s*(\d+)\s*\)?", coord_str)
    if match:
        return (int(match.group(1)), int(match.group(2)))
    return None

def deserialize_playbook_markdown(markdown_text: str) -> PlaybookSpec:
    """
    Parse a complete Markdown document into a PlaybookSpec:
    Extracts YAML frontmatter and parses the structured Markdown action table.
    """
    raw_text = markdown_text.strip()
    frontmatter_data: Dict[str, Any] = {}
    body_text = raw_text

    if raw_text.startswith("---"):
        parts = raw_text.split("---", 2)
        if len(parts) >= 3:
            yaml_block = parts[1]
            body_text = parts[2]
            frontmatter_data = parse_yaml_frontmatter(yaml_block)

    actions: List[PlaybookAction] = []
    lines = body_text.splitlines()
    step_counter = 1

    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue

        cells = [c.strip().replace("\\|", "|") for c in stripped.split("|")]
        if len(cells) >= 2 and cells[0] == "":
            cells = cells[1:]
        if len(cells) >= 1 and cells[-1] == "":
            cells = cells[:-1]

        if not cells:
            continue

        first_cell = cells[0].lower()
        if "step" in first_cell or set(cells[0]) <= {"-", ":", " "}:
            continue

        if all(set(c) <= {"-", ":", " "} for c in cells if c):
            continue

        try:
            step_id = int(cells[0]) if cells[0].isdigit() else step_counter
        except (ValueError, IndexError):
            step_id = step_counter

        action_type = cells[1] if len(cells) > 1 and cells[1] != "-" else "wait"
        key_shortcut = cells[2] if len(cells) > 2 and cells[2] != "-" else None
        selector = cells[3] if len(cells) > 3 and cells[3] != "-" else None
        coord_raw = cells[4] if len(cells) > 4 else None
        coords = _parse_coordinates(coord_raw) if coord_raw else None

        wait_ms = 50
        if len(cells) > 5 and cells[5] != "-":
            try:
                wait_ms = int(re.sub(r"[^\d]", "", cells[5]) or 50)
            except ValueError:
                wait_ms = 50

        assertion_type = cells[6] if len(cells) > 6 and cells[6] != "-" else None
        assertion_target = cells[7] if len(cells) > 7 and cells[7] != "-" else None
        description = cells[8] if len(cells) > 8 and cells[8] != "-" else ""

        action = PlaybookAction(
            step_id=step_id,
            action_type=action_type,
            key_shortcut=key_shortcut,
            selector=selector,
            coordinates=coords,
            wait_ms=wait_ms,
            assertion_type=assertion_type,
            assertion_target=assertion_target,
            description=description,
        )
        actions.append(action)
        step_counter = step_id + 1

    return PlaybookSpec(
        app_id=str(frontmatter_data.get("app_id", "")).strip(),
        task_id=str(frontmatter_data.get("task_id", "")).strip(),
        version=str(frontmatter_data.get("version", "1.0.0")).strip(),
        title=str(frontmatter_data.get("title", "")).strip(),
        description=str(frontmatter_data.get("description", "")).strip(),
        avg_duration_sec=float(frontmatter_data.get("avg_duration_sec", 0.0)),
        tags=list(frontmatter_data.get("tags", [])),
        actions=actions,
        metadata=dict(frontmatter_data.get("metadata", {})),
    )

def build_canonical_google_slides_playbook() -> PlaybookSpec:
    """
    Canonical Playbook: Google Slides Presentation Initialization
    Creates presentation, focuses title, commits name, and inserts 5 slides via Cmd+M hotkey.
    """
    actions = [
        PlaybookAction(
            step_id=1,
            action_type="key_press",
            key_shortcut="cmd+option+shift+n",
            wait_ms=500,
            assertion_type="exists",
            assertion_target="presentation_frame",
            description="Open and initialize presentation frame"
        ),
        PlaybookAction(
            step_id=2,
            action_type="click",
            selector="#docs-title-widget",
            coordinates=(120, 42),
            wait_ms=100,
            assertion_type="exists",
            assertion_target="#docs-title-widget",
            description="Focus presentation title widget"
        ),
        PlaybookAction(
            step_id=3,
            action_type="type_text",
            key_shortcut="Pitch Deck Presentation",
            selector=".docs-title-input",
            wait_ms=150,
            description="Enter presentation title"
        ),
        PlaybookAction(
            step_id=4,
            action_type="key_press",
            key_shortcut="enter",
            wait_ms=100,
            description="Commit presentation title"
        ),
        PlaybookAction(
            step_id=5,
            action_type="key_press",
            key_shortcut="cmd+m",
            wait_ms=100,
            assertion_type="count_min",
            assertion_target="2",
            description="Insert slide 2 via Cmd+M"
        ),
        PlaybookAction(
            step_id=6,
            action_type="key_press",
            key_shortcut="cmd+m",
            wait_ms=100,
            assertion_type="count_min",
            assertion_target="3",
            description="Insert slide 3 via Cmd+M"
        ),
        PlaybookAction(
            step_id=7,
            action_type="key_press",
            key_shortcut="cmd+m",
            wait_ms=100,
            assertion_type="count_min",
            assertion_target="4",
            description="Insert slide 4 via Cmd+M"
        ),
        PlaybookAction(
            step_id=8,
            action_type="key_press",
            key_shortcut="cmd+m",
            wait_ms=100,
            assertion_type="count_min",
            assertion_target="5",
            description="Insert slide 5 via Cmd+M"
        ),
        PlaybookAction(
            step_id=9,
            action_type="key_press",
            key_shortcut="cmd+m",
            wait_ms=100,
            assertion_type="count_min",
            assertion_target="6",
            description="Insert slide 6 via Cmd+M"
        ),
        PlaybookAction(
            step_id=10,
            action_type="key_press",
            key_shortcut="escape",
            wait_ms=50,
            assertion_type="exists",
            assertion_target="slide_canvas",
            description="Focus main slide canvas viewport"
        ),
    ]

    return PlaybookSpec(
        app_id="google_slides",
        task_id="new_deck",
        version="1.0.0",
        title="Create Google Slides Presentation",
        description="Create presentation, set layout, insert 5 slides via Cmd+M",
        avg_duration_sec=1.2,
        tags=["google_slides", "presentation", "deck", "slides"],
        actions=actions,
        metadata={"platform": "web", "creator": "antigravity-os", "canonical": True, "engine": "cdp"}
    )

def build_canonical_canva_whiteboard_playbook() -> PlaybookSpec:
    """
    Canonical Playbook: Canva Whiteboard Canvas Setup
    Focuses whiteboard drawing viewport, fits zoom, selects pen draw tool, and verifies armed tool.
    """
    actions = [
        PlaybookAction(
            step_id=1,
            action_type="click",
            selector="[data-testid='whiteboard-canvas']",
            coordinates=(400, 300),
            wait_ms=100,
            assertion_type="exists",
            assertion_target="[data-testid='whiteboard-canvas']",
            description="Focus whiteboard drawing viewport"
        ),
        PlaybookAction(
            step_id=2,
            action_type="key_press",
            key_shortcut="alt+0",
            wait_ms=100,
            description="Zoom to fit whiteboard canvas"
        ),
        PlaybookAction(
            step_id=3,
            action_type="key_press",
            key_shortcut="p",
            wait_ms=50,
            assertion_type="active_tool",
            assertion_target="draw_tool",
            description="Select draw pen tool via keyboard hotkey P"
        ),
        PlaybookAction(
            step_id=4,
            action_type="wait",
            wait_ms=100,
            description="Allow tool selection to register in viewport"
        ),
        PlaybookAction(
            step_id=5,
            action_type="assert",
            assertion_type="tool_active",
            assertion_target="draw_tool",
            wait_ms=50,
            description="Verify pen drawing tool is armed"
        ),
    ]

    return PlaybookSpec(
        app_id="canva_whiteboard",
        task_id="whiteboard_canvas",
        version="1.0.0",
        title="Initialize Canva Whiteboard Canvas",
        description="Open whiteboard canvas, focus drawing viewport, select draw tool",
        avg_duration_sec=0.8,
        tags=["canva", "canva_whiteboard", "whiteboard", "drawing", "canvas"],
        actions=actions,
        metadata={"platform": "web", "creator": "antigravity-os", "canonical": True}
    )

def get_canonical_playbooks() -> Dict[Tuple[str, str], PlaybookSpec]:
    """Return dictionary of all pre-baked canonical playbooks keyed by (app_id, task_id)."""
    slides = build_canonical_google_slides_playbook()
    canva = build_canonical_canva_whiteboard_playbook()
    return {
        (slides.app_id, slides.task_id): slides,
        (canva.app_id, canva.task_id): canva,
    }

class PlaybookEngine:
    """
    Subsystem engine managing procedural execution playbooks with Markdown+YAML
    persistence, canonical templates, O(1) in-memory cache, and fast macro compilation.
    """

    def __init__(self, storage_dir: Optional[str] = None):
        self.storage_dir = storage_dir or DEFAULT_PLAYBOOK_STORAGE_DIR
        self._cache: Dict[Tuple[str, str], PlaybookSpec] = {}
        self._canonical_specs: Dict[Tuple[str, str], PlaybookSpec] = get_canonical_playbooks()

        # Seed preloaded canonical playbooks into cache
        for k, spec in self._canonical_specs.items():
            self._cache[k] = spec

        self._disk_canonical_dir = self._find_canonical_dir()
        if self._disk_canonical_dir and os.path.isdir(self._disk_canonical_dir):
            self._load_canonical_from_disk(self._disk_canonical_dir)

    def _find_canonical_dir(self) -> Optional[str]:
        """Locate canonical playbooks directory across package layouts."""
        current_dir = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.join(current_dir, "canonical_playbooks"),
            os.path.join(os.path.dirname(current_dir), "memory", "canonical_playbooks"),
            os.path.join(current_dir, "..", "..", "src", "memory", "canonical_playbooks"),
            os.path.join(current_dir, "..", "..", "plugin", "server", "canonical_playbooks"),
        ]
        for c in candidates:
            c_abs = os.path.abspath(c)
            if os.path.isdir(c_abs):
                return c_abs
        return None

    def _load_canonical_from_disk(self, directory: str) -> None:
        """Load canonical playbook markdown files from disk."""
        try:
            for entry in os.listdir(directory):
                if entry.endswith(".md"):
                    path = os.path.join(directory, entry)
                    try:
                        with open(path, "r", encoding="utf-8") as f:
                            content = f.read()
                        spec = deserialize_playbook_markdown(content)
                        if spec.app_id and spec.task_id:
                            resolved_app = self.resolve_app_id(spec.app_id)
                            spec.app_id = resolved_app
                            self._canonical_specs[(resolved_app, spec.task_id)] = spec
                            self._cache[(resolved_app, spec.task_id)] = spec
                    except Exception:
                        pass
        except Exception:
            pass

    def resolve_app_id(self, app_id: str) -> str:
        """Resolve app aliases (e.g. 'canva' -> 'canva_whiteboard', 'slides' -> 'google_slides')."""
        normalized = app_id.lower().strip().replace("-", "_").replace(" ", "_")
        return APP_ALIASES.get(normalized, normalized)

    def to_markdown(self, spec: PlaybookSpec) -> str:
        """Convert PlaybookSpec to Markdown string with YAML frontmatter."""
        return serialize_playbook_markdown(spec)

    def from_markdown(self, text: str) -> PlaybookSpec:
        """Convert Markdown string with YAML frontmatter to PlaybookSpec."""
        return deserialize_playbook_markdown(text)

    def get_playbook_path(self, app_id: str, task_id: str) -> str:
        """Compute disk storage filepath for a given app_id and task_id."""
        resolved_app = self.resolve_app_id(app_id)
        clean_task = task_id.strip().replace(".md", "")
        return os.path.join(self.storage_dir, resolved_app, f"{clean_task}.md")

    def save_playbook(self, spec: PlaybookSpec) -> str:
        """Persist PlaybookSpec to disk as Markdown with YAML frontmatter."""
        resolved_app = self.resolve_app_id(spec.app_id)
        spec.app_id = resolved_app
        filepath = self.get_playbook_path(resolved_app, spec.task_id)

        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        md_content = self.to_markdown(spec)

        temp_path = filepath + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        os.replace(temp_path, filepath)

        self._cache[(resolved_app, spec.task_id)] = spec
        return filepath

    def get_playbook(self, app_id: str, task_id: str) -> Optional[PlaybookSpec]:
        """Retrieve playbook specification by app_id and task_id."""
        resolved_app = self.resolve_app_id(app_id)
        clean_task = task_id.strip().replace(".md", "")
        cache_key = (resolved_app, clean_task)

        if cache_key in self._cache:
            return self._cache[cache_key]

        candidate_paths = [
            os.path.join(self.storage_dir, resolved_app, f"{clean_task}.md"),
            os.path.join(self.storage_dir, f"{resolved_app}_{clean_task}.md"),
            os.path.join(self.storage_dir, f"{clean_task}.md"),
        ]

        for p in candidate_paths:
            if os.path.isfile(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        content = f.read()
                    spec = self.from_markdown(content)
                    if not spec.app_id:
                        spec.app_id = resolved_app
                    if not spec.task_id:
                        spec.task_id = clean_task
                    self._cache[cache_key] = spec
                    return spec
                except Exception:
                    pass

        if cache_key in self._canonical_specs:
            spec = self._canonical_specs[cache_key]
            self._cache[cache_key] = spec
            return spec

        for (c_app, c_task), c_spec in self._canonical_specs.items():
            if c_app == resolved_app and (c_task == clean_task or clean_task in c_task):
                self._cache[cache_key] = c_spec
                return c_spec

        return None

    def list_playbooks(self, app_id: Optional[str] = None) -> List[PlaybookSpec]:
        """List all available playbooks, optionally filtered by app_id."""
        resolved_filter = self.resolve_app_id(app_id) if app_id else None
        results: Dict[Tuple[str, str], PlaybookSpec] = {}

        for (c_app, c_task), spec in self._canonical_specs.items():
            if resolved_filter is None or c_app == resolved_filter:
                results[(c_app, c_task)] = spec

        if os.path.isdir(self.storage_dir):
            for root, _, files in os.walk(self.storage_dir):
                for file in files:
                    if file.endswith(".md"):
                        p = os.path.join(root, file)
                        try:
                            with open(p, "r", encoding="utf-8") as f:
                                content = f.read()
                            spec = self.from_markdown(content)
                            if spec.app_id and spec.task_id:
                                r_app = self.resolve_app_id(spec.app_id)
                                spec.app_id = r_app
                                if resolved_filter is None or r_app == resolved_filter:
                                    results[(r_app, spec.task_id)] = spec
                        except Exception:
                            pass

        return list(results.values())

    def delete_playbook(self, app_id: str, task_id: str) -> bool:
        """Delete a playbook from disk and cache."""
        resolved_app = self.resolve_app_id(app_id)
        clean_task = task_id.strip().replace(".md", "")
        cache_key = (resolved_app, clean_task)

        deleted = False
        candidate_paths = [
            os.path.join(self.storage_dir, resolved_app, f"{clean_task}.md"),
            os.path.join(self.storage_dir, f"{resolved_app}_{clean_task}.md"),
            os.path.join(self.storage_dir, f"{clean_task}.md"),
        ]

        for p in candidate_paths:
            if os.path.isfile(p):
                try:
                    os.remove(p)
                    deleted = True
                except OSError:
                    pass

        if cache_key in self._cache:
            del self._cache[cache_key]
            deleted = True

        if cache_key in self._canonical_specs:
            del self._canonical_specs[cache_key]
            deleted = True

        return deleted

    def invalidate_cache(self) -> None:
        """Invalidate in-memory cache to force disk re-reads."""
        self._cache.clear()
        for k, spec in self._canonical_specs.items():
            self._cache[k] = spec

    def compile_to_macro(
        self,
        spec: PlaybookSpec,
        include_inter_step_delays: bool = False,
        engine: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Fast Execution Compiler: compiles PlaybookSpec into motor or CDP action dicts."""
        macro: List[Dict[str, Any]] = []
        target_engine = engine or spec.metadata.get("engine", "motor")

        for action in spec.actions:
            act_type = action.action_type.lower().strip()
            item: Dict[str, Any] = {
                "step_id": action.step_id,
                "description": action.description,
                "wait_ms": action.wait_ms,
                "engine": target_engine,
            }

            if act_type in ("key_press", "hotkey", "keystroke"):
                shortcut = action.key_shortcut or ""
                has_modifier = any(m in shortcut.lower() for m in ["cmd", "command", "shift", "alt", "option", "ctrl", "control"])
                is_multi = ("+" in shortcut) or (" " in shortcut) or has_modifier

                if is_multi:
                    keys = [k.strip().lower() for k in shortcut.replace("+", " ").replace("-", " ").split() if k.strip()]
                    item.update({
                        "type": "hotkey",
                        "action": "hotkey",
                        "keys": keys,
                        "combination": shortcut,
                    })
                else:
                    item.update({
                        "type": "key_press",
                        "action": "key_press",
                        "key": shortcut,
                    })

            elif act_type in ("click", "left_click"):
                x = action.coordinates[0] if action.coordinates else None
                y = action.coordinates[1] if action.coordinates else None
                item.update({
                    "type": "left_click",
                    "action": "left_click",
                    "x": x,
                    "y": y,
                    "selector": action.selector,
                })

            elif act_type == "right_click":
                x = action.coordinates[0] if action.coordinates else None
                y = action.coordinates[1] if action.coordinates else None
                item.update({
                    "type": "right_click",
                    "action": "right_click",
                    "x": x,
                    "y": y,
                    "selector": action.selector,
                })

            elif act_type == "double_click":
                x = action.coordinates[0] if action.coordinates else None
                y = action.coordinates[1] if action.coordinates else None
                item.update({
                    "type": "double_click",
                    "action": "double_click",
                    "x": x,
                    "y": y,
                    "selector": action.selector,
                })

            elif act_type == "drag":
                start_x = action.coordinates[0] if action.coordinates else 0
                start_y = action.coordinates[1] if action.coordinates else 0
                item.update({
                    "type": "drag",
                    "action": "drag",
                    "start_x": start_x,
                    "start_y": start_y,
                    "end_x": start_x,
                    "end_y": start_y,
                })

            elif act_type in ("type_text", "type"):
                text = action.key_shortcut or action.description or ""
                item.update({
                    "type": "type_text",
                    "action": "type_text",
                    "text": text,
                })

            elif act_type in ("wait", "sleep", "delay"):
                item.update({
                    "type": "sleep",
                    "action": "sleep",
                    "ms": action.wait_ms,
                })

            elif act_type == "assert":
                item.update({
                    "type": "assert",
                    "action": "assert",
                    "assertion_type": action.assertion_type,
                    "assertion_target": action.assertion_target,
                    "selector": action.selector,
                })

            else:
                item.update({
                    "type": act_type,
                    "action": act_type,
                    "selector": action.selector,
                    "coordinates": action.coordinates,
                })

            macro.append(item)

            if include_inter_step_delays and action.wait_ms > 0 and act_type not in ("wait", "sleep", "delay"):
                macro.append({
                    "type": "sleep",
                    "action": "sleep",
                    "ms": action.wait_ms,
                    "step_id": action.step_id,
                    "description": f"Inter-step delay for step {action.step_id}"
                })

        return macro
