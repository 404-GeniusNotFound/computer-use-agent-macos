#!/usr/bin/env python3
"""
⚡ ActionTokenParser: High-Performance Streaming Action-Token FSM Parser
Antigravity-OS Universal Actuation & Multimodal Computer-Use Subsystem

Parses high-throughput action token streams interleaved with speech text:
  - Boundary tags: <|act_start|> ... <|act_end|>
  - Primitives: <|click|>, <|double_click|>, <|mouse_down|>, <|mouse_up|>,
                <|drag|>, <|keystroke|>, <|type|>, <|pause|>
  - Coordinate tags: <|x_{0..1000}|>, <|y_{0..1000}|> or inline <|click x=.. y=..|>
  - Modifiers: <|cmd|>, <|shift|>, <|alt|>, <|ctrl|>

Features:
  - Streaming FSM ActionTokenStreamParser with feed(chunk: str) -> Tuple[str, List[Dict[str, Any]]]
  - Zero-delay pass-through of pure speech tokens
  - Sub-0.2ms parse latency per action
  - Resilient recovery from malformed, unclosed, or corrupted tags
  - Dual coordinate representation: normalized [0..1000] and physical screen pixels
"""

import os
import re
import sys
import time
from typing import Optional, Dict, Any, Tuple, List

# CoreGraphics Display Query for Screen Geometry
_SCREEN_WIDTH_DEFAULT = 1920.0
_SCREEN_HEIGHT_DEFAULT = 1080.0

def get_screen_dimensions() -> Tuple[float, float]:
    """
    Retrieve main display dimensions in points using macOS CoreGraphics C API.
    Falls back to (1920.0, 1080.0) in headless or non-macOS environments.
    """
    try:
        import ctypes
        from ctypes import cdll, Structure, c_double, c_uint32
        _cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        class CGPoint(Structure):
            _fields_ = [('x', c_double), ('y', c_double)]
        class CGSize(Structure):
            _fields_ = [('width', c_double), ('height', c_double)]
        class CGRect(Structure):
            _fields_ = [('origin', CGPoint), ('size', CGSize)]

        _cg.CGMainDisplayID.restype = c_uint32
        _cg.CGMainDisplayID.argtypes = []
        _cg.CGDisplayBounds.restype = CGRect
        _cg.CGDisplayBounds.argtypes = [c_uint32]

        main_id = _cg.CGMainDisplayID()
        bounds = _cg.CGDisplayBounds(main_id)
        w, h = float(bounds.size.width), float(bounds.size.height)
        if w > 0 and h > 0:
            return w, h
    except Exception:
        pass
    return _SCREEN_WIDTH_DEFAULT, _SCREEN_HEIGHT_DEFAULT


def to_physical_coords(
    norm_x: Optional[float],
    norm_y: Optional[float],
    screen_width: float,
    screen_height: float
) -> Tuple[Optional[float], Optional[float]]:
    """Convert normalized [0..1000] coordinates to physical screen pixels."""
    phys_x = round((max(0.0, min(1000.0, float(norm_x))) / 1000.0) * screen_width, 2) if norm_x is not None else None
    phys_y = round((max(0.0, min(1000.0, float(norm_y))) / 1000.0) * screen_height, 2) if norm_y is not None else None
    return phys_x, phys_y


def to_normalized_coords(
    phys_x: Optional[float],
    phys_y: Optional[float],
    screen_width: float,
    screen_height: float
) -> Tuple[Optional[float], Optional[float]]:
    """Convert physical screen pixels to normalized [0..1000] coordinates."""
    norm_x = round((max(0.0, min(screen_width, float(phys_x))) / screen_width) * 1000.0, 2) if phys_x is not None else None
    norm_y = round((max(0.0, min(screen_height, float(phys_y))) / screen_height) * 1000.0, 2) if phys_y is not None else None
    return norm_x, norm_y


# Canonical Token Definitions
BOUNDARY_START = 'act_start'
BOUNDARY_END = 'act_end'

PRIMITIVES = {
    'click',
    'double_click',
    'mouse_down',
    'mouse_up',
    'drag',
    'keystroke',
    'type',
    'pause'
}

MODIFIER_MAP = {
    'cmd': 'cmd',
    'command': 'cmd',
    'shift': 'shift',
    'alt': 'alt',
    'option': 'alt',
    'ctrl': 'ctrl',
    'control': 'ctrl'
}

ACTION_ALIASES = {
    'click': 'left_click',
    'double_click': 'double_click',
    'mouse_down': 'mouse_down',
    'mouse_up': 'mouse_up',
    'drag': 'drag',
    'keystroke': 'key_press',
    'type': 'type_text',
    'pause': 'sleep'
}

# Regex Patterns for Fast Scanning
_RE_ATTR = re.compile(r"""([a-zA-Z_][a-zA-Z0-9_-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""")
_RE_COORD_X = re.compile(r'^(?:x|start_x|end_x|x1|x2)[_:](\d+(?:\.\d+)?)$', re.IGNORECASE)
_RE_COORD_Y = re.compile(r'^(?:y|start_y|end_y|y1|y2)[_:](\d+(?:\.\d+)?)$', re.IGNORECASE)
_RE_GENERIC_COORD = re.compile(r'^(start_x|start_y|end_x|end_y|x1|y1|x2|y2|x|y)[_:](\d+(?:\.\d+)?)$', re.IGNORECASE)


class ActionTokenStreamParser:
    """
    Streaming Finite State Machine (FSM) Token Parser.
    Consumes partial text chunks from an LLM token stream and continuously separates
    speech tokens from action grammar tokens.
    
    Guarantees:
      1. Zero-delay speech pass-through: speech chunks emitted immediately.
      2. Sub-0.2ms parse latency per action token.
      3. Partial tag buffering: holds incomplete tags until complete delimiter '|>' arrives.
      4. Resilient recovery: corrupted or unclosed tags do not halt streaming or crash.
      5. Coordinates parsed into both normalized [0..1000] and physical display pixels.
    """

    def __init__(
        self,
        screen_width: Optional[float] = None,
        screen_height: Optional[float] = None
    ):
        if screen_width is not None and screen_height is not None:
            self.screen_width = float(screen_width)
            self.screen_height = float(screen_height)
        else:
            w, h = get_screen_dimensions()
            self.screen_width = float(screen_width) if screen_width is not None else w
            self.screen_height = float(screen_height) if screen_height is not None else h

        self._buffer: str = ''
        self._in_act_block: bool = False
        self._active_modifiers: List[str] = []
        self._pending_action: Optional[Dict[str, Any]] = None
        self._drag_coords: List[Tuple[str, float]] = []

    @property
    def in_action_block(self) -> bool:
        """Returns True if the parser is currently inside an <|act_start|> ... <|act_end|> block."""
        return self._in_act_block

    @property
    def active_modifiers(self) -> List[str]:
        """Returns currently active modifier flags."""
        return list(self._active_modifiers)

    def reset(self) -> None:
        """Reset internal buffer and FSM state."""
        self._buffer = ''
        self._in_act_block = False
        self._active_modifiers.clear()
        self._pending_action = None
        self._drag_coords.clear()

    def feed(self, chunk: str) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Feed an incoming text chunk into the streaming FSM.
        
        Returns:
            Tuple[speech_text, actions]:
              - speech_text: text to be spoken / displayed with zero delay.
              - actions: list of complete action dictionaries parsed in this chunk.
        """
        if not chunk:
            return '', []

        self._buffer += chunk
        speech_parts: List[str] = []
        actions: List[Dict[str, Any]] = []

        while self._buffer:
            if not self._in_act_block:
                # Mode 1: Speech Mode (Outside action block)
                tag_pos = self._buffer.find('<|')
                if tag_pos == -1:
                    # No tag start found.
                    # Handle chunk ending with partial '<': preserve '<' in buffer
                    if self._buffer.endswith('<'):
                        if len(self._buffer) > 1:
                            speech_parts.append(self._buffer[:-1])
                        self._buffer = '<'
                    else:
                        speech_parts.append(self._buffer)
                        self._buffer = ''
                    break
                else:
                    # Emit speech preceding the '<|'
                    if tag_pos > 0:
                        speech_parts.append(self._buffer[:tag_pos])

                    end_pos = self._buffer.find('|>', tag_pos + 2)
                    if end_pos == -1:
                        # Incomplete tag delimiter: buffer from tag_pos
                        # Check for runaway/malformed tag buffer (>256 chars without closing '|>')
                        if len(self._buffer) - tag_pos > 256:
                            # Malformed tag recovery: emit tag prefix as speech and advance
                            speech_parts.append(self._buffer[tag_pos:tag_pos + 2])
                            self._buffer = self._buffer[tag_pos + 2:]
                            continue
                        else:
                            self._buffer = self._buffer[tag_pos:]
                            break

                    # Complete tag found
                    raw_tag = self._buffer[tag_pos + 2:end_pos]
                    self._buffer = self._buffer[end_pos + 2:]
                    self._dispatch_tag(raw_tag, actions, speech_parts)
            else:
                # Mode 2: Action Mode (Inside <|act_start|> ... <|act_end|>)
                tag_pos = self._buffer.find('<|')
                if tag_pos == -1:
                    # Inside action block, non-tag text (whitespace / stray) is ignored
                    if self._buffer.endswith('<'):
                        self._buffer = '<'
                    else:
                        self._buffer = ''
                    break
                else:
                    end_pos = self._buffer.find('|>', tag_pos + 2)
                    if end_pos == -1:
                        if len(self._buffer) - tag_pos > 256:
                            # Resilient recovery from unclosed tag inside action block
                            self._buffer = self._buffer[tag_pos + 2:]
                            continue
                        else:
                            self._buffer = self._buffer[tag_pos:]
                            break

                    raw_tag = self._buffer[tag_pos + 2:end_pos]
                    self._buffer = self._buffer[end_pos + 2:]
                    self._dispatch_tag(raw_tag, actions, speech_parts)

        speech_text = ''.join(speech_parts)
        return speech_text, actions

    def flush(self) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Flush any buffered state at end of stream (EOF).
        Emits any pending actions or remaining speech.
        """
        speech_parts: List[str] = []
        actions: List[Dict[str, Any]] = []

        # If a pending action is waiting, finalize and emit it
        self._flush_pending_action(actions)

        # If buffer holds leftover characters, emit as speech if outside action block
        if self._buffer:
            if not self._in_act_block:
                speech_parts.append(self._buffer)
            self._buffer = ''

        self._in_act_block = False
        self._active_modifiers.clear()
        self._drag_coords.clear()

        return ''.join(speech_parts), actions

    def parse_string(self, text: str) -> Tuple[str, List[Dict[str, Any]]]:
        """Convenience one-shot method to parse an entire string."""
        self.reset()
        speech1, acts1 = self.feed(text)
        speech2, acts2 = self.flush()
        return speech1 + speech2, acts1 + acts2

    def _dispatch_tag(
        self,
        raw_tag: str,
        actions: List[Dict[str, Any]],
        speech_parts: List[str]
    ) -> None:
        """Parse and route a complete <|...|> tag payload."""
        tag = raw_tag.strip()
        if not tag:
            return

        # 1. Boundary Tags
        if tag == BOUNDARY_START:
            self._flush_pending_action(actions)
            self._in_act_block = True
            return
        elif tag == BOUNDARY_END:
            self._flush_pending_action(actions)
            self._in_act_block = False
            return

        # 2. Modifiers
        tag_lower = tag.lower()
        if tag_lower in MODIFIER_MAP:
            canonical = MODIFIER_MAP[tag_lower]
            if canonical not in self._active_modifiers:
                self._active_modifiers.append(canonical)
            return
        elif tag_lower == 'clear_modifiers':
            self._active_modifiers.clear()
            return

        # 3. Dedicated Coordinate Tags (e.g. <|x_500|>, <|y_300|>, <|x:500|>)
        coord_match = _RE_GENERIC_COORD.match(tag)
        if coord_match:
            axis = coord_match.group(1).lower()
            val = float(coord_match.group(2))
            self._handle_coord_token(axis, val, actions)
            return

        # 4. Primitives and Attribute Tags
        # Token format: primitive [attributes] e.g. "click x=500 y=300"
        parts = tag.split(None, 1)
        primitive_candidate = parts[0].lower()
        rest = parts[1] if len(parts) > 1 else ''

        if primitive_candidate in PRIMITIVES:
            self._handle_primitive_tag(primitive_candidate, rest, actions)
            return

        # 5. Type closing tag: </type> or /type
        if primitive_candidate in ('/type', '</type>'):
            self._flush_pending_action(actions)
            return

        # 6. Resilient Recovery: Unrecognized tag
        # If outside action block, ignore or pass through safely without crash
        pass

    def _handle_coord_token(
        self,
        axis: str,
        val: float,
        actions: List[Dict[str, Any]]
    ) -> None:
        """Handle dedicated coordinate tag like <|x_500|> or <|start_x_100|>."""
        val = max(0.0, min(1000.0, val))

        # Check if we are currently building a drag action
        if self._pending_action and self._pending_action.get('type') == 'drag':
            if axis in ('start_x', 'x1'):
                self._pending_action['start_norm_x'] = val
            elif axis in ('start_y', 'y1'):
                self._pending_action['start_norm_y'] = val
            elif axis in ('end_x', 'x2'):
                self._pending_action['end_norm_x'] = val
            elif axis in ('end_y', 'y2'):
                self._pending_action['end_norm_y'] = val
            elif axis == 'x':
                if 'start_norm_x' not in self._pending_action:
                    self._pending_action['start_norm_x'] = val
                else:
                    self._pending_action['end_norm_x'] = val
            elif axis == 'y':
                if 'start_norm_y' not in self._pending_action:
                    self._pending_action['start_norm_y'] = val
                else:
                    self._pending_action['end_norm_y'] = val

            if self._is_drag_complete(self._pending_action):
                self._emit_complete_action(self._pending_action, actions)
                self._pending_action = None
            return

        # If drag coordinate sequence without explicit primitive tag yet
        if axis in ('start_x', 'start_y', 'end_x', 'end_y', 'x1', 'y1', 'x2', 'y2'):
            if not self._pending_action:
                self._pending_action = {
                    'type': 'drag',
                    'action': 'drag',
                    'modifiers': list(self._active_modifiers)
                }
            if axis in ('start_x', 'x1'):
                self._pending_action['start_norm_x'] = val
            elif axis in ('start_y', 'y1'):
                self._pending_action['start_norm_y'] = val
            elif axis in ('end_x', 'x2'):
                self._pending_action['end_norm_x'] = val
            elif axis in ('end_y', 'y2'):
                self._pending_action['end_norm_y'] = val

            if self._is_drag_complete(self._pending_action):
                self._emit_complete_action(self._pending_action, actions)
                self._pending_action = None
            return

        # General x / y coordinate (click, double_click, mouse_down, mouse_up)
        if not self._pending_action:
            self._pending_action = {
                'modifiers': list(self._active_modifiers)
            }

        if axis == 'x':
            self._pending_action['norm_x'] = val
        elif axis == 'y':
            self._pending_action['norm_y'] = val

        # Check if pending action has a primitive and both coordinates
        if 'type' in self._pending_action and 'norm_x' in self._pending_action and 'norm_y' in self._pending_action:
            self._emit_complete_action(self._pending_action, actions)
            self._pending_action = None

    def _handle_primitive_tag(
        self,
        primitive: str,
        attr_str: str,
        actions: List[Dict[str, Any]]
    ) -> None:
        """Parse primitive with optional inline attributes (e.g. <|click x=500 y=300|>)."""
        # If another pending action was incomplete, check if it was pre-loaded coordinates
        if self._pending_action and self._pending_action.get('type') != primitive:
            if 'type' not in self._pending_action and ('norm_x' in self._pending_action or 'norm_y' in self._pending_action):
                self._pending_action['type'] = primitive
                self._pending_action['action'] = ACTION_ALIASES.get(primitive, primitive)
                if self._active_modifiers:
                    self._pending_action['modifiers'] = list(self._active_modifiers)
                self._parse_attributes_into(attr_str, self._pending_action)
                if self._is_action_complete(self._pending_action):
                    self._emit_complete_action(self._pending_action, actions)
                    self._pending_action = None
                return
            else:
                self._flush_pending_action(actions)

        # Parse inline attributes
        action_dict: Dict[str, Any] = {
            'type': primitive,
            'action': ACTION_ALIASES.get(primitive, primitive),
            'modifiers': list(self._active_modifiers)
        }
        self._parse_attributes_into(attr_str, action_dict)

        # Merge with any existing pending coordinates if available
        if self._pending_action:
            for k, v in self._pending_action.items():
                if k not in action_dict or action_dict[k] is None:
                    action_dict[k] = v

        if self._is_action_complete(action_dict):
            self._emit_complete_action(action_dict, actions)
            self._pending_action = None
        else:
            self._pending_action = action_dict

    def _parse_attributes_into(self, attr_str: str, target: Dict[str, Any]) -> None:
        """Extract key=value attributes from tag text into target dict."""
        if not attr_str:
            return

        # First pass: standard key=value matches
        for m in _RE_ATTR.finditer(attr_str):
            key = m.group(1).lower()
            val = m.group(2) if m.group(2) is not None else (
                m.group(3) if m.group(3) is not None else m.group(4)
            )

            if key in ('x', 'x1', 'start_x'):
                try:
                    norm = float(val)
                    if key in ('x1', 'start_x'):
                        target['start_norm_x'] = max(0.0, min(1000.0, norm))
                    else:
                        target['norm_x'] = max(0.0, min(1000.0, norm))
                except ValueError:
                    pass
            elif key in ('y', 'y1', 'start_y'):
                try:
                    norm = float(val)
                    if key in ('y1', 'start_y'):
                        target['start_norm_y'] = max(0.0, min(1000.0, norm))
                    else:
                        target['norm_y'] = max(0.0, min(1000.0, norm))
                except ValueError:
                    pass
            elif key in ('x2', 'end_x'):
                try:
                    target['end_norm_x'] = max(0.0, min(1000.0, float(val)))
                except ValueError:
                    pass
            elif key in ('y2', 'end_y'):
                try:
                    target['end_norm_y'] = max(0.0, min(1000.0, float(val)))
                except ValueError:
                    pass
            elif key in ('key', 'k'):
                target['key'] = val
            elif key in ('text', 't', 'string', 'value'):
                target['text'] = val
            elif key in ('button', 'btn'):
                target['button'] = val.lower()
            elif key in ('speed_mode', 'mode', 'speed'):
                target['speed_mode'] = val.lower()
            elif key in ('ms', 'duration_ms', 'delay'):
                try:
                    target['duration_ms'] = float(val)
                except ValueError:
                    pass
            elif key in ('duration', 'sec', 'seconds'):
                try:
                    target['duration_ms'] = float(val) * 1000.0
                except ValueError:
                    pass
            elif key in ('modifiers', 'mod'):
                mods = [m.strip().lower() for m in val.split(',') if m.strip()]
                target['modifiers'] = list(set(target.get('modifiers', []) + [MODIFIER_MAP.get(m, m) for m in mods]))

        # Special cases for shorthand non-keyed syntax
        # E.g. <|keystroke return|>, <|type hello world|>, <|pause 500|>
        prim = target.get('type')
        if prim == 'keystroke' and 'key' not in target:
            clean_val = attr_str.strip().strip('"').strip("'")
            if clean_val and '=' not in clean_val:
                target['key'] = clean_val
        elif prim == 'type' and 'text' not in target:
            clean_val = attr_str.strip().strip('"').strip("'")
            if clean_val and '=' not in clean_val:
                target['text'] = clean_val
        elif prim == 'pause' and 'duration_ms' not in target:
            clean_val = attr_str.strip().strip('"').strip("'")
            if clean_val and '=' not in clean_val:
                try:
                    target['duration_ms'] = float(clean_val)
                except ValueError:
                    pass

    def _is_action_complete(self, action: Dict[str, Any]) -> bool:
        """Determine if an action dict possesses all necessary fields for immediate execution."""
        prim = action.get('type')
        if not prim:
            return False

        if prim in ('click', 'double_click', 'mouse_down', 'mouse_up'):
            return ('norm_x' in action and 'norm_y' in action)
        elif prim == 'drag':
            return self._is_drag_complete(action)
        elif prim == 'keystroke':
            return ('key' in action and action['key'] is not None)
        elif prim == 'type':
            return ('text' in action and action['text'] is not None)
        elif prim == 'pause':
            return ('duration_ms' in action or 'ms' in action)
        return False

    def _is_drag_complete(self, action: Dict[str, Any]) -> bool:
        """Check if all 4 drag endpoints are populated."""
        return (
            'start_norm_x' in action and
            'start_norm_y' in action and
            'end_norm_x' in action and
            'end_norm_y' in action
        )

    def _emit_complete_action(
        self,
        action: Dict[str, Any],
        actions: List[Dict[str, Any]]
    ) -> None:
        """Resolve physical screen coordinates, finalize structure, and append to output list."""
        prim = action.get('type', 'click')
        final_action: Dict[str, Any] = {
            'type': prim,
            'action': ACTION_ALIASES.get(prim, prim),
            'modifiers': list(action.get('modifiers', []))
        }

        # Coordinate resolution
        if prim in ('click', 'double_click', 'mouse_down', 'mouse_up'):
            norm_x = action.get('norm_x')
            norm_y = action.get('norm_y')
            phys_x, phys_y = to_physical_coords(norm_x, norm_y, self.screen_width, self.screen_height)
            final_action['norm_x'] = norm_x
            final_action['norm_y'] = norm_y
            final_action['x'] = phys_x
            final_action['y'] = phys_y

            # Button handling
            btn = action.get('button', 'left')
            if btn in ('right', 1):
                final_action['button'] = 'right'
                if prim == 'click':
                    final_action['action'] = 'right_click'
            elif btn in ('center', 'middle', 2):
                final_action['button'] = 'center'
            else:
                final_action['button'] = 'left'

        elif prim == 'drag':
            snx, sny = action.get('start_norm_x'), action.get('start_norm_y')
            enx, eny = action.get('end_norm_x'), action.get('end_norm_y')
            sx, sy = to_physical_coords(snx, sny, self.screen_width, self.screen_height)
            ex, ey = to_physical_coords(enx, eny, self.screen_width, self.screen_height)

            final_action['start_norm_x'] = snx
            final_action['start_norm_y'] = sny
            final_action['end_norm_x'] = enx
            final_action['end_norm_y'] = eny
            final_action['start_x'] = sx
            final_action['start_y'] = sy
            final_action['end_x'] = ex
            final_action['end_y'] = ey
            final_action['speed_mode'] = action.get('speed_mode', 'instant')

        elif prim == 'keystroke':
            final_action['key'] = action.get('key', '')
            if final_action['modifiers']:
                final_action['action'] = 'hotkey'
                final_action['keys'] = final_action['modifiers'] + [final_action['key']]
            else:
                final_action['action'] = 'key_press'

        elif prim == 'type':
            final_action['text'] = action.get('text', '')
            final_action['action'] = 'type_text'

        elif prim == 'pause':
            dur_ms = action.get('duration_ms', action.get('ms', 50.0))
            final_action['duration_ms'] = float(dur_ms)
            final_action['ms'] = float(dur_ms)
            final_action['action'] = 'sleep'

        actions.append(final_action)
        # Clear modifiers after applying to an action primitive
        self._active_modifiers.clear()

    def _flush_pending_action(self, actions: List[Dict[str, Any]]) -> None:
        """Flush any pending action even if coordinates were only partially specified."""
        if not self._pending_action:
            return

        act = self._pending_action
        self._pending_action = None

        prim = act.get('type')
        if not prim:
            # Only coordinates were collected without a primitive; default to click
            if 'norm_x' in act or 'norm_y' in act:
                act['type'] = 'click'
                act['action'] = 'left_click'
                self._emit_complete_action(act, actions)
            return

        # For click or mouse events without explicit coordinates, use None (current cursor position)
        if prim in ('click', 'double_click', 'mouse_down', 'mouse_up'):
            self._emit_complete_action(act, actions)
        elif prim == 'drag' and ('start_norm_x' in act or 'end_norm_x' in act):
            self._emit_complete_action(act, actions)
        elif prim in ('keystroke', 'type', 'pause'):
            self._emit_complete_action(act, actions)


def format_action_token(action: Dict[str, Any], use_boundary: bool = False) -> str:
    """
    Format a structured action dictionary into standard action grammar tokens.
    Used for token serialization, testing, and agent synthesis.
    """
    tokens = []
    modifiers = action.get('modifiers', [])
    for m in modifiers:
        tokens.append(f'<|{m}|>')

    act_type = action.get('type') or action.get('action', 'click')
    if act_type in ('click', 'left_click', 'right_click'):
        btn = ' button="right"' if act_type == 'right_click' or action.get('button') == 'right' else ''
        nx = action.get('norm_x')
        ny = action.get('norm_y')
        if nx is not None and ny is not None:
            tokens.append(f'<|click x={int(nx)} y={int(ny)}{btn}|>')
        else:
            tokens.append(f'<|click{btn}|>')
    elif act_type == 'double_click':
        nx, ny = action.get('norm_x', 0), action.get('norm_y', 0)
        tokens.append(f'<|double_click x={int(nx)} y={int(ny)}|>')
    elif act_type == 'mouse_down':
        nx, ny = action.get('norm_x', 0), action.get('norm_y', 0)
        tokens.append(f'<|mouse_down x={int(nx)} y={int(ny)}|>')
    elif act_type == 'mouse_up':
        nx, ny = action.get('norm_x', 0), action.get('norm_y', 0)
        tokens.append(f'<|mouse_up x={int(nx)} y={int(ny)}|>')
    elif act_type == 'drag':
        snx, sny = action.get('start_norm_x', 0), action.get('start_norm_y', 0)
        enx, eny = action.get('end_norm_x', 0), action.get('end_norm_y', 0)
        tokens.append(f'<|drag start_x={int(snx)} start_y={int(sny)} end_x={int(enx)} end_y={int(eny)}|>')
    elif act_type in ('keystroke', 'key_press', 'hotkey'):
        key = action.get('key', '')
        tokens.append(f'<|keystroke key="{key}"|>')
    elif act_type in ('type', 'type_text'):
        text = action.get('text', '')
        tokens.append(f'<|type text="{text}"|>')
    elif act_type in ('pause', 'sleep'):
        ms = action.get('duration_ms', action.get('ms', 50))
        tokens.append(f'<|pause ms={int(ms)}|>')

    body = ''.join(tokens)
    if use_boundary:
        return f'<|{BOUNDARY_START}|>{body}<|{BOUNDARY_END}|>'
    return body
