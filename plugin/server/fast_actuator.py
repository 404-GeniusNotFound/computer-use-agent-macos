#!/usr/bin/env python3
"""
⚡ FastActuator: High-Performance macOS Native Desktop Actuator
Antigravity-OS Universal Actuation Subsystem

Directly invokes macOS CoreGraphics C API via ctypes (/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics)
to achieve sub-millisecond cursor movement, multi-button clicks, drags, keycodes, and complex hotkeys.
Supports batch macro execution entirely in memory without process spawning overhead.
"""

import sys
import os
import socket
import threading
import signal
import json
import time
import math
import random
import argparse
import ctypes
from typing import Optional, Dict, Any, Tuple, List, Union
from ctypes import (
    cdll, c_void_p, c_uint32, c_uint64, c_int32, c_int64, c_double,
    c_ushort, c_ulong, Structure, POINTER
)

# Load CoreGraphics and CoreFoundation
_cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
_cf = cdll.LoadLibrary('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')

class CGPoint(Structure):
    _fields_ = [('x', c_double), ('y', c_double)]

# CoreGraphics Event Types
kCGEventNull = 0
kCGEventLeftMouseDown = 1
kCGEventLeftMouseUp = 2
kCGEventRightMouseDown = 3
kCGEventRightMouseUp = 4
kCGEventMouseMoved = 5
kCGEventLeftMouseDragged = 6
kCGEventRightMouseDragged = 7
kCGEventKeyDown = 10
kCGEventKeyUp = 11
kCGEventFlagsChanged = 12
kCGEventScrollWheel = 22

# Mouse Buttons
kCGMouseButtonLeft = 0
kCGMouseButtonRight = 1
kCGMouseButtonCenter = 2

# Event Tap Locations
kCGHIDEventTap = 0
kCGSessionEventTap = 1
kCGAnnotatedSessionEventTap = 2

# Event Fields
kCGMouseEventClickState = 1

# Modifier Flag Masks
kCGEventFlagMaskShift = 0x00020000
kCGEventFlagMaskControl = 0x00040000
kCGEventFlagMaskAlternate = 0x00080000  # Option / Alt
kCGEventFlagMaskCommand = 0x00100000
kCGEventFlagMaskSecondaryFn = 0x00800000

# Function Signatures
_cg.CGEventCreateMouseEvent.restype = c_void_p
_cg.CGEventCreateMouseEvent.argtypes = [c_void_p, c_uint32, CGPoint, c_uint32]

_cg.CGEventCreateKeyboardEvent.restype = c_void_p
_cg.CGEventCreateKeyboardEvent.argtypes = [c_void_p, c_ushort, ctypes.c_bool]

_cg.CGEventKeyboardSetUnicodeString.restype = None
_cg.CGEventKeyboardSetUnicodeString.argtypes = [c_void_p, c_ulong, POINTER(c_ushort)]

_cg.CGEventSetType.restype = None
_cg.CGEventSetType.argtypes = [c_void_p, c_uint32]

_cg.CGEventSetFlags.restype = None
_cg.CGEventSetFlags.argtypes = [c_void_p, c_uint64]

_cg.CGEventGetFlags.restype = c_uint64
_cg.CGEventGetFlags.argtypes = [c_void_p]

_cg.CGEventSetIntegerValueField.restype = None
_cg.CGEventSetIntegerValueField.argtypes = [c_void_p, c_uint32, c_int64]

_cg.CGEventPost.restype = None
_cg.CGEventPost.argtypes = [c_uint32, c_void_p]

_cg.CGWarpMouseCursorPosition.restype = None
_cg.CGWarpMouseCursorPosition.argtypes = [CGPoint]

_cg.CGEventCreate.restype = c_void_p
_cg.CGEventCreate.argtypes = [c_void_p]

_cg.CGEventCreateScrollWheelEvent.restype = c_void_p
_cg.CGEventCreateScrollWheelEvent.argtypes = [c_void_p, c_uint32, c_uint32, c_int32]

_cg.CGEventGetLocation.restype = CGPoint
_cg.CGEventGetLocation.argtypes = [c_void_p]

_cf.CFRelease.restype = None
_cf.CFRelease.argtypes = [c_void_p]

DEFAULT_MOTOR_SOCKET_PATH = "/tmp/antigravity_motor.sock"

# macOS Virtual Keycode Map
KEY_CODES = {
    # Letters
    'a': 0, 's': 1, 'd': 2, 'f': 3, 'h': 4, 'g': 5, 'z': 6, 'x': 7,
    'c': 8, 'v': 9, 'b': 11, 'q': 12, 'w': 13, 'e': 14, 'r': 15,
    'y': 16, 't': 17, '1': 18, '2': 19, '3': 20, '4': 21, '6': 22,
    '5': 23, '=': 24, '9': 25, '7': 26, '-': 27, '8': 28, '0': 29,
    ']': 30, 'o': 31, 'u': 32, '[': 33, 'i': 34, 'p': 35, 'l': 37,
    'j': 38, "'": 39, 'k': 40, ';': 41, '\\': 42, ',': 43, '/': 44,
    'n': 45, 'm': 46, '.': 47,
    # Whitespace & Control
    'tab': 48, 'space': 49, '`': 50, 'delete': 51, 'backspace': 51,
    'return': 36, 'enter': 36, 'escape': 53, 'esc': 53,
    # Modifiers
    'command': 55, 'cmd': 55, 'shift': 56, 'capslock': 57,
    'option': 58, 'alt': 58, 'control': 59, 'ctrl': 59,
    'right_shift': 60, 'right_option': 61, 'right_control': 62,
    # Navigation & Function Keys
    'left': 123, 'right': 124, 'down': 125, 'up': 126,
    'home': 115, 'pageup': 116, 'forwarddelete': 117, 'end': 119, 'pagedown': 121,
    'f1': 122, 'f2': 120, 'f3': 99, 'f4': 118, 'f5': 96, 'f6': 97,
    'f7': 98, 'f8': 100, 'f9': 101, 'f10': 109, 'f11': 103, 'f12': 111
}

MODIFIER_MASKS = {
    'command': kCGEventFlagMaskCommand,
    'cmd': kCGEventFlagMaskCommand,
    'shift': kCGEventFlagMaskShift,
    'option': kCGEventFlagMaskAlternate,
    'alt': kCGEventFlagMaskAlternate,
    'control': kCGEventFlagMaskControl,
    'ctrl': kCGEventFlagMaskControl,
}

# Speed Mode Profiles for Biological and Machine Actuation
SPEED_PROFILES = {
    'instant': {
        'name': 'instant',
        'step_delay_ms': 0.0,
        'step_delay_range': (0.0, 0.0),
        'transit_delay_ms': 0.0,
        'transit_range_ms': (0.0, 0.0),
        'default_steps': 10,
        'apply_curvature': False,
        'micro_pause_ms': 0.0,
    },
    'fast': {
        'name': 'fast',
        'step_delay_ms': 3.0,
        'step_delay_range': (2.0, 4.0),
        'transit_delay_ms': 15.0,
        'transit_range_ms': (10.0, 20.0),
        'default_steps': 15,
        'apply_curvature': False,
        'micro_pause_ms': 0.0,
    },
    'human': {
        'name': 'human',
        'step_delay_ms': 7.0,
        'step_delay_range': (5.0, 9.0),
        'transit_delay_ms': 45.0,
        'transit_range_ms': (35.0, 60.0),
        'default_steps': 16,
        'apply_curvature': True,
        'micro_pause_ms': 4.0,
    },
    'slow_sketch': {
        'name': 'slow_sketch',
        'step_delay_ms': 40.0,
        'step_delay_range': (30.0, 50.0),
        'transit_delay_ms': 250.0,
        'transit_range_ms': (200.0, 300.0),
        'default_steps': 35,
        'apply_curvature': True,
        'micro_pause_ms': 30.0,
    },
}


def compute_bezier_curvature(p0, p1, p2, s: float) -> float:
    """
    Computes exact geometric curvature kappa(s) of quadratic Bézier curve at parameter s in [0, 1].
    kappa(s) = |x'(s)*y''(s) - y'(s)*x''(s)| / (x'(s)^2 + y'(s)^2 + 1e-6)^(3/2).
    """
    p0_x, p0_y = float(p0[0]), float(p0[1])
    p1_x, p1_y = float(p1[0]), float(p1[1])
    p2_x, p2_y = float(p2[0]), float(p2[1])

    omt = 1.0 - s
    dx = 2.0 * (omt * (p1_x - p0_x) + s * (p2_x - p1_x))
    dy = 2.0 * (omt * (p1_y - p0_y) + s * (p2_y - p1_y))

    ddx = 2.0 * (p2_x - 2.0 * p1_x + p0_x)
    ddy = 2.0 * (p2_y - 2.0 * p1_y + p0_y)

    speed_sq = dx * dx + dy * dy
    if speed_sq < 1e-6:
        return 0.0

    numerator = abs(dx * ddy - dy * ddx)
    denominator = speed_sq ** 1.5
    return float(numerator / (denominator + 1e-9))


class FastActuator:
    """High-performance in-memory desktop actuator backed by native CoreGraphics."""

    def __init__(
        self,
        tap_location=kCGHIDEventTap,
        mock: Optional[bool] = None,
        virtual_cursor: bool = False,
        virtual_cursor_controller: Optional[Any] = None,
    ):
        self.tap_location = tap_location
        if mock is None:
            mock = bool(os.environ.get('ANTIGRAVITY_TESTING') or os.environ.get('ANTIGRAVITY_MOCK_MOTOR'))
        self.mock = mock
        self.virtual_cursor = virtual_cursor or bool(os.environ.get('ANTIGRAVITY_VIRTUAL_CURSOR'))
        self._virtual_cursor_controller = virtual_cursor_controller
        self.last_synthetic_pos: Optional[Tuple[float, float]] = None
        self._cursor_position_override: Optional[Tuple[float, float]] = None
        self.enable_interrupt_monitoring: bool = False
        self.clear_modifiers_count: int = 0
        self.last_cleared_modifiers: List[str] = []

    @property
    def virtual_cursor_controller(self) -> Optional[Any]:
        if self._virtual_cursor_controller is None and self.virtual_cursor:
            try:
                from src.hud.virtual_cursor import VirtualCursorController
                self._virtual_cursor_controller = VirtualCursorController.get_instance(auto_start=True, mock=self.mock)
            except Exception:
                pass
        return self._virtual_cursor_controller

    @virtual_cursor_controller.setter
    def virtual_cursor_controller(self, val: Any):
        self._virtual_cursor_controller = val

    def get_cursor_position(self) -> Tuple[float, float]:
        """Queries current physical or virtual cursor position via CoreGraphics or test override."""
        if self._cursor_position_override is not None:
            return self._cursor_position_override
        if self.virtual_cursor:
            if self.last_synthetic_pos is not None:
                return self.last_synthetic_pos
            if self.virtual_cursor_controller:
                return self.virtual_cursor_controller.get_position()
        ev_cur = _cg.CGEventCreate(None)
        if not ev_cur:
            return (0.0, 0.0)
        try:
            pt = _cg.CGEventGetLocation(ev_cur)
            return (float(pt.x), float(pt.y))
        finally:
            _cf.CFRelease(ev_cur)

    def check_user_interrupt(
        self,
        expected_x: Optional[Union[float, Tuple[float, float]]] = None,
        expected_y: Optional[float] = None,
        threshold: float = 20.0
    ) -> bool:
        """
        Detects physical human mouse movement (>20px delta) during synthetic trajectory.
        Returns True if the physical cursor position deviates from expected synthetic
        position by more than threshold (default 20.0px), signaling an operator interrupt.
        Executes in <0.05ms to enable abort within 10ms.
        """
        if isinstance(expected_x, (tuple, list)) and len(expected_x) >= 2:
            exp_x, exp_y = float(expected_x[0]), float(expected_x[1])
        elif expected_x is not None and expected_y is not None:
            exp_x, exp_y = float(expected_x), float(expected_y)
        elif self.last_synthetic_pos is not None:
            exp_x, exp_y = self.last_synthetic_pos
        else:
            return False

        curr_x, curr_y = self.get_cursor_position()
        delta = math.hypot(curr_x - exp_x, curr_y - exp_y)
        return delta > threshold

    def clear_all_modifiers(self) -> Dict[str, Any]:
        """
        Explicitly posts key-up events for Cmd, Shift, Option, Control post-stroke,
        and clears all modifier flag masks to prevent stuck modifier state.
        """
        modifiers_to_clear = [
            ('command', 55),
            ('shift', 56),
            ('option', 58),
            ('control', 59),
            ('right_shift', 60),
            ('right_option', 61),
            ('right_control', 62)
        ]
        cleared = []
        for name, code in modifiers_to_clear:
            up_ev = _cg.CGEventCreateKeyboardEvent(None, code, False)
            if up_ev:
                _cg.CGEventSetFlags(up_ev, 0)
                self._post_and_release(up_ev)
                cleared.append(name)

        # Explicitly post flagsChanged event with 0 flags
        flags_reset = _cg.CGEventCreate(None)
        if flags_reset:
            _cg.CGEventSetType(flags_reset, kCGEventFlagsChanged)
            _cg.CGEventSetFlags(flags_reset, 0)
            self._post_and_release(flags_reset)

        self.clear_modifiers_count += 1
        self.last_cleared_modifiers = list(cleared)
        return {
            'ok': True,
            'cleared_modifiers': cleared,
            'flags_reset': True
        }

    def _post_and_release(self, event_ref):
        """Post a CGEvent to the system event tap and release memory immediately."""
        if event_ref:
            try:
                if not self.mock:
                    _cg.CGEventPost(self.tap_location, event_ref)
            finally:
                _cf.CFRelease(event_ref)

    def _move_instant(self, x: float, y: float):
        """Move cursor instantly without delay."""
        self.last_synthetic_pos = (float(x), float(y))
        if self.virtual_cursor:
            if self.virtual_cursor_controller:
                self.virtual_cursor_controller.glide_to(x, y, duration_ms=60.0)
            return
        pt = CGPoint(float(x), float(y))
        if not self.mock:
            _cg.CGWarpMouseCursorPosition(pt)
        ev = _cg.CGEventCreateMouseEvent(None, kCGEventMouseMoved, pt, kCGMouseButtonLeft)
        self._post_and_release(ev)

    def mouse_move(self, x: float, y: float):
        """Move cursor directly to (x, y) without delay."""
        return self._move_instant(x, y)

    def glide(self, x: float, y: float, duration_ms: float = 180.0, cp: Optional[Tuple[float, float]] = None) -> bool:
        """Glide smoothly to (x, y). In virtual_cursor mode, animates the overlay reticle."""
        self.last_synthetic_pos = (float(x), float(y))
        if self.virtual_cursor and self.virtual_cursor_controller:
            return self.virtual_cursor_controller.glide_to(x, y, duration_ms=duration_ms, cp=cp)
        self._move_instant(x, y)
        return True

    def left_click(self, x: float = None, y: float = None):
        """Perform a single left click. If x, y are provided, moves first."""
        if self.virtual_cursor:
            if x is not None and y is not None:
                self.glide(x, y, duration_ms=100.0)
                time.sleep(0.02)
                target_x, target_y = float(x), float(y)
            elif self.last_synthetic_pos is not None:
                target_x, target_y = self.last_synthetic_pos
            else:
                target_x, target_y = self.get_cursor_position()

            if self.virtual_cursor_controller:
                self.virtual_cursor_controller.pulse()

            if not self.mock:
                orig_physical = None
                ev_cur = _cg.CGEventCreate(None)
                if ev_cur:
                    orig_physical = _cg.CGEventGetLocation(ev_cur)
                    _cf.CFRelease(ev_cur)

                target_pt = CGPoint(target_x, target_y)
                down = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, target_pt, kCGMouseButtonLeft)
                up = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, target_pt, kCGMouseButtonLeft)
                _cg.CGEventSetIntegerValueField(down, kCGMouseEventClickState, 1)
                _cg.CGEventSetIntegerValueField(up, kCGMouseEventClickState, 1)
                self._post_and_release(down)
                time.sleep(0.04)
                self._post_and_release(up)

                if orig_physical is not None:
                    _cg.CGWarpMouseCursorPosition(orig_physical)
            return

        pt = CGPoint(float(x), float(y)) if x is not None and y is not None else None
        if pt is not None:
            self.mouse_move(x, y)
            time.sleep(0.04)
        else:
            ev_cur = _cg.CGEventCreate(None)
            pt = _cg.CGEventGetLocation(ev_cur)
            _cf.CFRelease(ev_cur)
        down = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, pt, kCGMouseButtonLeft)
        up = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, pt, kCGMouseButtonLeft)
        _cg.CGEventSetIntegerValueField(down, kCGMouseEventClickState, 1)
        _cg.CGEventSetIntegerValueField(up, kCGMouseEventClickState, 1)
        self._post_and_release(down)
        time.sleep(0.04)
        self._post_and_release(up)
        time.sleep(0.03)

    click = left_click

    def right_click(self, x: float = None, y: float = None):
        """Perform a single right click."""
        if self.virtual_cursor:
            if x is not None and y is not None:
                self.glide(x, y, duration_ms=100.0)
                time.sleep(0.02)
                target_x, target_y = float(x), float(y)
            elif self.last_synthetic_pos is not None:
                target_x, target_y = self.last_synthetic_pos
            else:
                target_x, target_y = self.get_cursor_position()

            if self.virtual_cursor_controller:
                self.virtual_cursor_controller.pulse()

            if not self.mock:
                orig_physical = None
                ev_cur = _cg.CGEventCreate(None)
                if ev_cur:
                    orig_physical = _cg.CGEventGetLocation(ev_cur)
                    _cf.CFRelease(ev_cur)

                target_pt = CGPoint(target_x, target_y)
                down = _cg.CGEventCreateMouseEvent(None, kCGEventRightMouseDown, target_pt, kCGMouseButtonRight)
                up = _cg.CGEventCreateMouseEvent(None, kCGEventRightMouseUp, target_pt, kCGMouseButtonRight)
                _cg.CGEventSetIntegerValueField(down, kCGMouseEventClickState, 1)
                _cg.CGEventSetIntegerValueField(up, kCGMouseEventClickState, 1)
                self._post_and_release(down)
                time.sleep(0.03)
                self._post_and_release(up)

                if orig_physical is not None:
                    _cg.CGWarpMouseCursorPosition(orig_physical)
            return

        pt = CGPoint(float(x), float(y)) if x is not None and y is not None else None
        if pt is not None:
            self.mouse_move(x, y)
        else:
            ev_cur = _cg.CGEventCreate(None)
            pt = _cg.CGEventGetLocation(ev_cur)
            _cf.CFRelease(ev_cur)
        down = _cg.CGEventCreateMouseEvent(None, kCGEventRightMouseDown, pt, kCGMouseButtonRight)
        up = _cg.CGEventCreateMouseEvent(None, kCGEventRightMouseUp, pt, kCGMouseButtonRight)
        _cg.CGEventSetIntegerValueField(down, kCGMouseEventClickState, 1)
        _cg.CGEventSetIntegerValueField(up, kCGMouseEventClickState, 1)
        self._post_and_release(down)
        time.sleep(0.03)
        self._post_and_release(up)

    def double_click(self, x: float = None, y: float = None):
        """Perform a native double click with click state fields."""
        if self.virtual_cursor:
            if x is not None and y is not None:
                self.glide(x, y, duration_ms=100.0)
                time.sleep(0.02)
                target_x, target_y = float(x), float(y)
            elif self.last_synthetic_pos is not None:
                target_x, target_y = self.last_synthetic_pos
            else:
                target_x, target_y = self.get_cursor_position()

            if self.virtual_cursor_controller:
                self.virtual_cursor_controller.pulse()

            if not self.mock:
                orig_physical = None
                ev_cur = _cg.CGEventCreate(None)
                if ev_cur:
                    orig_physical = _cg.CGEventGetLocation(ev_cur)
                    _cf.CFRelease(ev_cur)

                target_pt = CGPoint(target_x, target_y)
                down1 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, target_pt, kCGMouseButtonLeft)
                up1 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, target_pt, kCGMouseButtonLeft)
                _cg.CGEventSetIntegerValueField(down1, kCGMouseEventClickState, 1)
                _cg.CGEventSetIntegerValueField(up1, kCGMouseEventClickState, 1)
                self._post_and_release(down1)
                self._post_and_release(up1)
                time.sleep(0.03)

                down2 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, target_pt, kCGMouseButtonLeft)
                up2 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, target_pt, kCGMouseButtonLeft)
                _cg.CGEventSetIntegerValueField(down2, kCGMouseEventClickState, 2)
                _cg.CGEventSetIntegerValueField(up2, kCGMouseEventClickState, 2)
                self._post_and_release(down2)
                self._post_and_release(up2)

                if orig_physical is not None:
                    _cg.CGWarpMouseCursorPosition(orig_physical)
            return

        pt = CGPoint(float(x), float(y)) if x is not None and y is not None else None
        if pt is not None:
            self.mouse_move(x, y)
        else:
            ev_cur = _cg.CGEventCreate(None)
            pt = _cg.CGEventGetLocation(ev_cur)
            _cf.CFRelease(ev_cur)
        target_pt = pt

        # First click
        down1 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, target_pt, kCGMouseButtonLeft)
        up1 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, target_pt, kCGMouseButtonLeft)
        _cg.CGEventSetIntegerValueField(down1, kCGMouseEventClickState, 1)
        _cg.CGEventSetIntegerValueField(up1, kCGMouseEventClickState, 1)
        self._post_and_release(down1)
        self._post_and_release(up1)
        time.sleep(0.04)

        # Second click with click state = 2
        down2 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDown, target_pt, kCGMouseButtonLeft)
        up2 = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseUp, target_pt, kCGMouseButtonLeft)
        _cg.CGEventSetIntegerValueField(down2, kCGMouseEventClickState, 2)
        _cg.CGEventSetIntegerValueField(up2, kCGMouseEventClickState, 2)
        self._post_and_release(down2)
        self._post_and_release(up2)

    def mouse_down(self, x: float = None, y: float = None, button: int = kCGMouseButtonLeft):
        """Press down a mouse button at (x, y) or current location."""
        if x is not None and y is not None:
            pt = CGPoint(float(x), float(y))
            self.mouse_move(x, y)
        else:
            ev_cur = _cg.CGEventCreate(None)
            pt = _cg.CGEventGetLocation(ev_cur)
            _cf.CFRelease(ev_cur)
        event_type = kCGEventRightMouseDown if button == kCGMouseButtonRight else kCGEventLeftMouseDown
        down = _cg.CGEventCreateMouseEvent(None, event_type, pt, button)
        _cg.CGEventSetIntegerValueField(down, kCGMouseEventClickState, 1)
        self._post_and_release(down)

    def mouse_up(self, x: float = None, y: float = None, button: int = kCGMouseButtonLeft):
        """Release a mouse button at (x, y) or current location."""
        if x is not None and y is not None:
            pt = CGPoint(float(x), float(y))
        else:
            ev_cur = _cg.CGEventCreate(None)
            pt = _cg.CGEventGetLocation(ev_cur)
            _cf.CFRelease(ev_cur)
        event_type = kCGEventRightMouseUp if button == kCGMouseButtonRight else kCGEventLeftMouseUp
        up = _cg.CGEventCreateMouseEvent(None, event_type, pt, button)
        _cg.CGEventSetIntegerValueField(up, kCGMouseEventClickState, 1)
        self._post_and_release(up)

    def drag(
        self,
        start_x: float,
        start_y: float,
        end_x: float,
        end_y: float,
        steps: int = 10,
        delay_ms: float = 0,
        speed_mode: Optional[str] = None,
        abort_event=None,
        check_interrupt: bool = False
    ):
        """
        Smooth native drag from (start_x, start_y) to (end_x, end_y) with abort monitoring
        and biological minimum-jerk acceleration / deceleration when speed_mode is enabled.
        """
        if abort_event is not None and abort_event.is_set():
            return {'ok': False, 'aborted': True}

        mode = speed_mode.lower() if speed_mode else None
        profile = SPEED_PROFILES.get(mode) if mode else None

        # Determine inter-step delay
        if profile is not None and delay_ms == 0:
            nominal_delay_sec = profile['step_delay_ms'] / 1000.0
            delay_range = (profile['step_delay_range'][0] / 1000.0, profile['step_delay_range'][1] / 1000.0)
        else:
            nominal_delay_sec = max(0.0, float(delay_ms) / 1000.0)
            delay_range = (nominal_delay_sec, nominal_delay_sec)

        steps = max(1, int(steps))
        curr_x, curr_y = start_x, start_y

        orig_physical = None
        if self.virtual_cursor and not self.mock and _cg is not None:
            ev_cur = _cg.CGEventCreate(None)
            if ev_cur:
                orig_physical = _cg.CGEventGetLocation(ev_cur)
                _cf.CFRelease(ev_cur)

        # Move to start position and press down
        self.mouse_move(start_x, start_y)
        self.last_synthetic_pos = (float(start_x), float(start_y))
        self.mouse_down(start_x, start_y)

        for i in range(1, steps + 1):
            if abort_event is not None and abort_event.is_set():
                self.mouse_up(curr_x, curr_y)
                if orig_physical is not None:
                    _cg.CGWarpMouseCursorPosition(orig_physical)
                return {'ok': False, 'aborted': True, 'steps_completed': i - 1}

            tau = float(i) / float(steps)

            # Flash-Hogan polynomial progress for human / slow_sketch modes
            if mode in ('human', 'slow_sketch'):
                s = 10.0 * (tau ** 3) - 15.0 * (tau ** 4) + 6.0 * (tau ** 5)
            else:
                s = tau

            curr_x = start_x + (end_x - start_x) * s
            curr_y = start_y + (end_y - start_y) * s

            should_check_interrupt = check_interrupt or getattr(self, 'enable_interrupt_monitoring', False)
            if should_check_interrupt and self.last_synthetic_pos is not None and self.check_user_interrupt(self.last_synthetic_pos[0], self.last_synthetic_pos[1]):
                self.mouse_up(curr_x, curr_y)
                self.clear_all_modifiers()
                if orig_physical is not None:
                    _cg.CGWarpMouseCursorPosition(orig_physical)
                return {
                    'ok': False,
                    'aborted': True,
                    'interrupted': True,
                    'reason': 'user_interrupt',
                    'steps_completed': i - 1,
                    'last_point': (curr_x, curr_y)
                }

            curr_pt = CGPoint(curr_x, curr_y)
            if not self.mock and not self.virtual_cursor:
                _cg.CGWarpMouseCursorPosition(curr_pt)
            elif self.virtual_cursor and self.virtual_cursor_controller:
                self.virtual_cursor_controller.glide_to(curr_x, curr_y, duration_ms=10.0)
            drag_ev = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDragged, curr_pt, kCGMouseButtonLeft)
            self._post_and_release(drag_ev)
            self.last_synthetic_pos = (curr_x, curr_y)

            if delay_range[1] > 0 or nominal_delay_sec > 0:
                step_sec = random.uniform(delay_range[0], delay_range[1]) if delay_range[1] > delay_range[0] else nominal_delay_sec
                if abort_event is not None:
                    if abort_event.wait(timeout=step_sec):
                        self.mouse_up(curr_x, curr_y)
                        if orig_physical is not None:
                            _cg.CGWarpMouseCursorPosition(orig_physical)
                        return {'ok': False, 'aborted': True, 'steps_completed': i}
                else:
                    time.sleep(step_sec)

        # Release at end position
        self.mouse_up(end_x, end_y)
        self.last_synthetic_pos = (float(end_x), float(end_y))
        self.clear_all_modifiers()
        if orig_physical is not None:
            _cg.CGWarpMouseCursorPosition(orig_physical)
        return {'ok': True, 'aborted': False, 'steps_completed': steps}

    def execute_bezier_stroke(
        self,
        p0,
        p1,
        p2,
        steps: int = 20,
        duration: Optional[float] = None,
        speed_mode: Optional[str] = None,
        abort_event=None,
        check_interrupt: bool = False
    ) -> dict:
        """
        Executes a biologically smooth minimum-jerk Bézier stroke from p0 via control point p1 to p2.
        Supports speed modes:
          - 'instant': 0ms delay, 200 Hz machine burst
          - 'fast': 2-4ms inter-step delay (~60 Hz)
          - 'human': 12-18ms inter-step delay, Flash-Hogan polynomial, Viviani Two-Thirds Power Law
                     curvature deceleration, and micro-pauses at sharp inflection points
          - 'slow_sketch': 30-50ms inter-step delay, 200-300ms contemplation pauses
        """
        t0 = time.perf_counter()

        p0_x, p0_y = float(p0[0]), float(p0[1])
        p1_x, p1_y = float(p1[0]), float(p1[1])
        p2_x, p2_y = float(p2[0]), float(p2[1])

        if self.virtual_cursor:
            if self.virtual_cursor_controller:
                dur_ms = (duration * 1000.0) if duration is not None else max(50.0, steps * 8.0)
                self.virtual_cursor_controller.glide_to(
                    p2_x, p2_y, duration_ms=dur_ms, from_pos=(p0_x, p0_y), cp=(p1_x, p1_y)
                )
            self.last_synthetic_pos = (p2_x, p2_y)
            return {
                'ok': True,
                'steps_completed': steps,
                'last_point': (p2_x, p2_y),
                'virtual_cursor': True,
                'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
            }

        # Immediate abort check before down
        if abort_event is not None and abort_event.is_set():
            return {
                'ok': False,
                'aborted': True,
                'steps_completed': 0,
                'last_point': (p0_x, p0_y),
                'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
            }

        mode = speed_mode.lower() if speed_mode else None
        profile = SPEED_PROFILES.get(mode) if mode else None

        steps = max(1, int(steps))

        # Base inter-step delay calculation
        if profile is not None:
            if duration is not None and mode == 'instant':
                base_delay = 0.0
            elif duration is not None:
                base_delay = max(0.0, float(duration) / float(steps))
            else:
                base_delay = profile['step_delay_ms'] / 1000.0
            delay_range = (profile['step_delay_range'][0] / 1000.0, profile['step_delay_range'][1] / 1000.0)
            apply_curvature = profile.get('apply_curvature', False)
            micro_pause_sec = profile.get('micro_pause_ms', 0.0) / 1000.0
        else:
            dur = 0.1 if duration is None else float(duration)
            base_delay = max(0.0, dur / float(steps))
            delay_range = (base_delay, base_delay)
            apply_curvature = False
            micro_pause_sec = 0.0

        # Characteristic chord length for normalized curvature
        chord_len = math.hypot(p2_x - p0_x, p2_y - p0_y) + 1.0

        # Move to start position and press down
        self.mouse_move(p0_x, p0_y)
        self.last_synthetic_pos = (float(p0_x), float(p0_y))
        self.mouse_down(p0_x, p0_y)

        last_pt = (p0_x, p0_y)

        for i in range(1, steps + 1):
            if abort_event is not None and abort_event.is_set():
                self.mouse_up(last_pt[0], last_pt[1])
                return {
                    'ok': False,
                    'aborted': True,
                    'steps_completed': i - 1,
                    'last_point': last_pt,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                }

            tau = float(i) / float(steps)

            # Flash-Hogan Minimum-Jerk polynomial: s(tau) = 10*tau^3 - 15*tau^4 + 6*tau^5
            s = 10.0 * (tau ** 3) - 15.0 * (tau ** 4) + 6.0 * (tau ** 5)

            # Quadratic Bézier interpolation
            omt = 1.0 - s
            curr_x = omt * omt * p0_x + 2.0 * omt * s * p1_x + s * s * p2_x
            curr_y = omt * omt * p0_y + 2.0 * omt * s * p1_y + s * s * p2_y
            last_pt = (curr_x, curr_y)

            should_check_interrupt = check_interrupt or getattr(self, 'enable_interrupt_monitoring', False)
            if should_check_interrupt and self.last_synthetic_pos is not None and self.check_user_interrupt(self.last_synthetic_pos[0], self.last_synthetic_pos[1]):
                self.mouse_up(last_pt[0], last_pt[1])
                self.clear_all_modifiers()
                return {
                    'ok': False,
                    'aborted': True,
                    'interrupted': True,
                    'reason': 'user_interrupt',
                    'steps_completed': i - 1,
                    'last_point': last_pt,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                }

            # Dispatch drag event
            drag_pt = CGPoint(curr_x, curr_y)
            if not self.mock:
                _cg.CGWarpMouseCursorPosition(drag_pt)
            drag_ev = _cg.CGEventCreateMouseEvent(None, kCGEventLeftMouseDragged, drag_pt, kCGMouseButtonLeft)
            self._post_and_release(drag_ev)
            self.last_synthetic_pos = last_pt

            # Calculate step delay
            if delay_range[1] > 0 or base_delay > 0:
                if delay_range[1] > delay_range[0]:
                    step_delay = random.uniform(delay_range[0], delay_range[1])
                else:
                    step_delay = base_delay

                # Viviani Two-Thirds Power Law curvature deceleration & micro-pauses
                if apply_curvature:
                    kappa = compute_bezier_curvature(p0, p1, p2, s)
                    dimless_kappa = kappa * chord_len
                    # v proportional to kappa^(-1/3) => dt proportional to (1 + dimless_kappa)^(1/3)
                    viviani_factor = (1.0 + min(8.0, dimless_kappa)) ** (1.0 / 3.0)
                    step_delay *= viviani_factor

                    # Micro-pause at sharp inflection points
                    if dimless_kappa > 3.0 and micro_pause_sec > 0:
                        step_delay += micro_pause_sec

                if step_delay > 0:
                    if abort_event is not None:
                        if abort_event.wait(timeout=step_delay):
                            self.mouse_up(last_pt[0], last_pt[1])
                            return {
                                'ok': False,
                                'aborted': True,
                                'steps_completed': i,
                                'last_point': last_pt,
                                'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                            }
                    else:
                        time.sleep(step_delay)

        # Complete stroke and lift mouse button
        self.mouse_up(p2_x, p2_y)
        self.last_synthetic_pos = (float(p2_x), float(p2_y))
        self.clear_all_modifiers()
        t1 = time.perf_counter()

        return {
            'ok': True,
            'aborted': False,
            'steps_completed': steps,
            'last_point': (p2_x, p2_y),
            'elapsed_ms': round((t1 - t0) * 1000.0, 3),
            'speed_mode': mode or 'custom'
        }

    def scroll(self, dy: int = -5, dx: int = 0, x: Optional[float] = None, y: Optional[float] = None):
        """Scrolls using native macOS CoreGraphics scroll wheel events."""
        if not self.mock and _cg is not None:
            orig_physical = None
            target_x = x if x is not None else (self.last_synthetic_pos[0] if self.last_synthetic_pos else None)
            target_y = y if y is not None else (self.last_synthetic_pos[1] if self.last_synthetic_pos else None)
            if target_x is not None and target_y is not None:
                ev_cur = _cg.CGEventCreate(None)
                if ev_cur:
                    orig_physical = _cg.CGEventGetLocation(ev_cur)
                    _cf.CFRelease(ev_cur)
                _cg.CGWarpMouseCursorPosition(CGPoint(float(target_x), float(target_y)))

            ev = _cg.CGEventCreateScrollWheelEvent(None, 0, 1, int(dy))
            if ev:
                self._post_and_release(ev)

            if orig_physical is not None:
                _cg.CGWarpMouseCursorPosition(orig_physical)

    def key_press(self, key):
        """Press and release a virtual key by name or code."""
        if isinstance(key, int):
            code = key
        else:
            key_str = str(key).lower()
            code = KEY_CODES.get(key_str)
            if code is None:
                if isinstance(key, str) and len(key) == 1:
                    self.type_text(key)
                    return
                raise ValueError(f"Unknown key name or code: {key}")

        down = _cg.CGEventCreateKeyboardEvent(None, code, True)
        up = _cg.CGEventCreateKeyboardEvent(None, code, False)
        self._post_and_release(down)
        self._post_and_release(up)

    def hotkey(self, keys):
        """
        Execute a keyboard hotkey combination (e.g. ['cmd', 'c'], ['ctrl', 'alt', 't']).
        Applies modifier masks to the target key.
        """
        if isinstance(keys, str):
            keys = [k.strip() for k in keys.replace('+', ' ').replace('-', ' ').split()]

        mod_flags = 0
        main_key = None

        for k in keys:
            k_lower = k.lower()
            if k_lower in MODIFIER_MASKS:
                mod_flags |= MODIFIER_MASKS[k_lower]
            else:
                main_key = k_lower

        if not main_key:
            return

        code = KEY_CODES.get(main_key)
        if code is None:
            if len(main_key) == 1 and main_key.isalnum():
                code = KEY_CODES.get(main_key)
            if code is None:
                raise ValueError(f"Unknown target key for hotkey: {main_key}")

        down = _cg.CGEventCreateKeyboardEvent(None, code, True)
        up = _cg.CGEventCreateKeyboardEvent(None, code, False)

        if mod_flags:
            _cg.CGEventSetFlags(down, mod_flags)
            _cg.CGEventSetFlags(up, mod_flags)

        self._post_and_release(down)
        self._post_and_release(up)

        if mod_flags:
            # Explicitly reset modifier flags to 0 to prevent stuck modifier state
            flags_reset = _cg.CGEventCreate(None)
            _cg.CGEventSetType(flags_reset, kCGEventFlagsChanged)
            _cg.CGEventSetFlags(flags_reset, 0)
            self._post_and_release(flags_reset)

    def type_text(self, text: str):
        """Type a text string using native CoreGraphics Unicode keyboard events."""
        if not text:
            return

        # Chunk into 20-character blocks (CoreGraphics Unicode buffer limit is 20 UniChars per event)
        chunk_size = 20
        for i in range(0, len(text), chunk_size):
            chunk = text[i:i + chunk_size]
            length = len(chunk)
            buf = (c_ushort * length)(*[ord(c) for c in chunk])

            down = _cg.CGEventCreateKeyboardEvent(None, 0, True)
            _cg.CGEventKeyboardSetUnicodeString(down, length, buf)
            self._post_and_release(down)

            up = _cg.CGEventCreateKeyboardEvent(None, 0, False)
            _cg.CGEventKeyboardSetUnicodeString(up, length, buf)
            self._post_and_release(up)

    def sleep(self, ms: float):
        """In-macro pause in milliseconds."""
        if ms > 0:
            time.sleep(float(ms) / 1000.0)

    def execute_batch(self, actions: list, speed_mode: Optional[str] = None, abort_event=None) -> dict:
        """
        Execute a batch of actions sequentially entirely in-memory.
        Supports speed_mode ('instant', 'fast', 'human', 'slow_sketch') with natural pen-up transit
        delays (60-120ms in human mode, 200-300ms in slow_sketch) between strokes.
        """
        t0 = time.perf_counter()
        executed_count = 0
        batch_mode = speed_mode.lower() if speed_mode else None
        prev_was_stroke = False

        for item in actions:
            if abort_event is not None and abort_event.is_set():
                return {
                    'ok': False,
                    'aborted': True,
                    'count': executed_count,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                }

            action_type = str(item.get('action') or item.get('type') or '').strip().lower()
            if not action_type:
                continue

            item_mode = item.get('speed_mode') or batch_mode
            is_stroke = action_type in ('drag', 'bezier_stroke', 'bezier')

            # Natural pen-up transit pause before a new stroke if previous action was also a stroke
            if is_stroke and prev_was_stroke and item_mode:
                profile = SPEED_PROFILES.get(item_mode)
                if profile:
                    tr_min, tr_max = profile['transit_range_ms']
                    if tr_max > 0:
                        transit_sec = random.uniform(tr_min / 1000.0, tr_max / 1000.0) if tr_max > tr_min else (profile['transit_delay_ms'] / 1000.0)
                        if abort_event is not None:
                            if abort_event.wait(timeout=transit_sec):
                                return {
                                    'ok': False,
                                    'aborted': True,
                                    'count': executed_count,
                                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                                }
                        else:
                            time.sleep(transit_sec)

            if action_type in ('mouse_move', 'move'):
                self.mouse_move(item['x'], item['y'])
                prev_was_stroke = False
            elif action_type in ('left_click', 'click'):
                btn = str(item.get('button', 'left')).lower()
                if btn in ('right', '1'):
                    self.right_click(item.get('x'), item.get('y'))
                else:
                    self.left_click(item.get('x'), item.get('y'))
                prev_was_stroke = False
            elif action_type == 'right_click':
                self.right_click(item.get('x'), item.get('y'))
                prev_was_stroke = False
            elif action_type == 'double_click':
                self.double_click(item.get('x'), item.get('y'))
                prev_was_stroke = False
            elif action_type in ('mouse_down', 'down'):
                btn = item.get('button', kCGMouseButtonLeft)
                if isinstance(btn, str):
                    btn = kCGMouseButtonRight if btn.lower() == 'right' else kCGMouseButtonLeft
                self.mouse_down(item.get('x'), item.get('y'), button=btn)
                prev_was_stroke = False
            elif action_type in ('mouse_up', 'up'):
                btn = item.get('button', kCGMouseButtonLeft)
                if isinstance(btn, str):
                    btn = kCGMouseButtonRight if btn.lower() == 'right' else kCGMouseButtonLeft
                self.mouse_up(item.get('x'), item.get('y'), button=btn)
                prev_was_stroke = False
            elif action_type == 'drag':
                res = self.drag(
                    item['start_x'], item['start_y'],
                    item['end_x'], item['end_y'],
                    steps=item.get('steps', 10),
                    delay_ms=item.get('delay_ms', 0),
                    speed_mode=item_mode,
                    abort_event=abort_event
                )
                prev_was_stroke = True
                if isinstance(res, dict) and res.get('aborted'):
                    return {
                        'ok': False,
                        'aborted': True,
                        'count': executed_count,
                        'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                    }
            elif action_type in ('bezier_stroke', 'bezier'):
                res = self.execute_bezier_stroke(
                    p0=item['p0'],
                    p1=item['p1'],
                    p2=item['p2'],
                    steps=item.get('steps', 20),
                    duration=item.get('duration'),
                    speed_mode=item_mode,
                    abort_event=abort_event
                )
                prev_was_stroke = True
                if isinstance(res, dict) and res.get('aborted'):
                    return {
                        'ok': False,
                        'aborted': True,
                        'count': executed_count,
                        'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                    }
            elif action_type in ('type_text', 'type'):
                self.type_text(item.get('text', ''))
                prev_was_stroke = False
            elif action_type in ('key_press', 'key', 'keystroke'):
                key = item.get('key')
                modifiers = item.get('modifiers')
                if modifiers:
                    keys = list(modifiers) + [key] if isinstance(modifiers, list) else [modifiers, key]
                    self.hotkey(keys)
                else:
                    self.key_press(key)
                prev_was_stroke = False
            elif action_type == 'hotkey':
                self.hotkey(item.get('keys') or item.get('combination'))
                prev_was_stroke = False
            elif action_type in ('sleep', 'delay', 'pause'):
                ms = item.get('ms', item.get('duration_ms', item.get('delay_ms', 0)))
                if abort_event is not None and ms > 0:
                    if abort_event.wait(timeout=float(ms) / 1000.0):
                        return {
                            'ok': False,
                            'aborted': True,
                            'count': executed_count,
                            'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3)
                        }
                else:
                    self.sleep(ms)
                prev_was_stroke = False
            elif action_type in ('color_switch', 'palette'):
                if 'x' in item and 'y' in item:
                    self.left_click(item['x'], item['y'])
                elif 'key' in item:
                    self.key_press(item['key'])
                elif 'hotkey' in item or 'combination' in item:
                    self.hotkey(item.get('hotkey') or item.get('combination'))
                if item.get('delay_ms') or item.get('ms'):
                    self.sleep(item.get('delay_ms') or item.get('ms'))
                prev_was_stroke = False
            elif action_type == 'clear_modifiers':
                self.clear_all_modifiers()
                prev_was_stroke = False
            else:
                raise ValueError(f"Unsupported batch action: {action_type}")

            executed_count += 1

        t1 = time.perf_counter()
        elapsed_ms = (t1 - t0) * 1000.0

        return {
            'ok': True,
            'count': executed_count,
            'elapsed_ms': round(elapsed_ms, 3)
        }


class ActionChunkBuffer:
    """
    High-performance action chunking and macro compilation buffer (2026 Autonomous Architecture).
    Aggregates multi-stroke trajectories, applies biological motor kinematics
    (Flash-Hogan minimum-jerk polynomial pacing and Viviani Two-Thirds Power Law curvature deceleration),
    and executes trajectories with sub-millisecond interruptible abort monitoring (<1ms).
    """

    def __init__(self, actuator: Optional['FastActuator'] = None):
        self.actuator = actuator if actuator is not None else FastActuator()
        self.actions: List[Dict[str, Any]] = []
        self._aborted: bool = False

    def add_stroke(self, stroke_points: List[Tuple[float, float]], speed_mode: str = 'human') -> None:
        """
        Add a multi-point stroke trajectory to the buffer.
        Decomposes points into linear drags or quadratic Béziers.
        """
        if not stroke_points or len(stroke_points) < 2:
            return

        if len(stroke_points) == 2:
            self.actions.append({
                'action': 'drag',
                'start_x': float(stroke_points[0][0]),
                'start_y': float(stroke_points[0][1]),
                'end_x': float(stroke_points[1][0]),
                'end_y': float(stroke_points[1][1]),
                'speed_mode': speed_mode
            })
        elif len(stroke_points) == 3:
            self.actions.append({
                'action': 'bezier_stroke',
                'p0': (float(stroke_points[0][0]), float(stroke_points[0][1])),
                'p1': (float(stroke_points[1][0]), float(stroke_points[1][1])),
                'p2': (float(stroke_points[2][0]), float(stroke_points[2][1])),
                'speed_mode': speed_mode
            })
        else:
            # Polyline: decompose into successive Béziers
            p0 = stroke_points[0]
            i = 1
            while i < len(stroke_points) - 1:
                p1 = stroke_points[i]
                p2 = stroke_points[i + 1]
                self.actions.append({
                    'action': 'bezier_stroke',
                    'p0': (float(p0[0]), float(p0[1])),
                    'p1': (float(p1[0]), float(p1[1])),
                    'p2': (float(p2[0]), float(p2[1])),
                    'speed_mode': speed_mode
                })
                p0 = p2
                i += 2
            if i == len(stroke_points) - 1:
                last_pt = stroke_points[-1]
                mid_x = (p0[0] + last_pt[0]) / 2.0
                mid_y = (p0[1] + last_pt[1]) / 2.0
                self.actions.append({
                    'action': 'bezier_stroke',
                    'p0': (float(p0[0]), float(p0[1])),
                    'p1': (float(mid_x), float(mid_y)),
                    'p2': (float(last_pt[0]), float(last_pt[1])),
                    'speed_mode': speed_mode
                })

    def add_action(self, action: Dict[str, Any]) -> None:
        """Add a discrete action object to the buffer."""
        self.actions.append(dict(action))

    def compile_trajectory(self, speed_mode: str = 'human') -> List[Dict[str, Any]]:
        """
        Compiles high-level buffered actions into discrete kinetic execution waypoints
        using Flash-Hogan minimum-jerk pacing s(t) = 10t^3 - 15t^4 + 6t^5 and
        Viviani Two-Thirds Power Law curvature deceleration v proportional to kappa^(-1/3).
        Returns a list of compiled waypoint/action objects.
        """
        compiled: List[Dict[str, Any]] = []
        mode = speed_mode.lower()
        profile = SPEED_PROFILES.get(mode, SPEED_PROFILES['human'])
        steps = profile.get('default_steps', 20)
        apply_curvature = profile.get('apply_curvature', True)
        base_step_ms = profile.get('step_delay_ms', 15.0)

        for act in self.actions:
            act_type = act.get('action')
            if act_type == 'bezier_stroke':
                p0 = act.get('p0')
                p1 = act.get('p1')
                p2 = act.get('p2')
                act_steps = act.get('steps', steps)
                act_mode = act.get('speed_mode', speed_mode)

                chord_len = math.hypot(p2[0] - p0[0], p2[1] - p0[1]) + 1.0
                stroke_waypoints = []
                for i in range(1, act_steps + 1):
                    tau = float(i) / float(act_steps)
                    s = 10.0 * (tau ** 3) - 15.0 * (tau ** 4) + 6.0 * (tau ** 5)
                    omt = 1.0 - s
                    x = omt * omt * p0[0] + 2.0 * omt * s * p1[0] + s * s * p2[0]
                    y = omt * omt * p0[1] + 2.0 * omt * s * p1[1] + s * s * p2[1]

                    delay_ms = base_step_ms
                    kappa = 0.0
                    if apply_curvature:
                        kappa = compute_bezier_curvature(p0, p1, p2, s)
                        dimless_kappa = kappa * chord_len
                        viviani_factor = (1.0 + min(8.0, dimless_kappa)) ** (1.0 / 3.0)
                        delay_ms = base_step_ms * viviani_factor

                    stroke_waypoints.append({
                        'type': 'drag_step',
                        'x': round(x, 2),
                        'y': round(y, 2),
                        'delay_ms': round(delay_ms, 2),
                        's': round(s, 4),
                        'kappa': round(kappa, 5)
                    })

                compiled.append({
                    'action': 'compiled_bezier',
                    'start_point': p0,
                    'end_point': p2,
                    'waypoints': stroke_waypoints,
                    'total_waypoints': len(stroke_waypoints),
                    'speed_mode': act_mode
                })
            elif act_type == 'drag':
                start_x, start_y = act['start_x'], act['start_y']
                end_x, end_y = act['end_x'], act['end_y']
                drag_steps = act.get('steps', 10)
                waypoints = []
                for i in range(1, drag_steps + 1):
                    tau = float(i) / float(drag_steps)
                    s = 10.0 * (tau ** 3) - 15.0 * (tau ** 4) + 6.0 * (tau ** 5)
                    curr_x = start_x + (end_x - start_x) * s
                    curr_y = start_y + (end_y - start_y) * s
                    waypoints.append({
                        'type': 'drag_step',
                        'x': round(curr_x, 2),
                        'y': round(curr_y, 2),
                        'delay_ms': base_step_ms,
                        's': round(s, 4)
                    })
                compiled.append({
                    'action': 'compiled_drag',
                    'start': (start_x, start_y),
                    'end': (end_x, end_y),
                    'waypoints': waypoints
                })
            else:
                compiled.append(act)

        return compiled

    def execute(self, abort_listener: Optional[Any] = None) -> Dict[str, Any]:
        """
        Execute buffered actions with sub-millisecond interruptible abort listener (<1ms).
        abort_listener can be a callable () -> bool, a threading.Event, or an object with is_set().
        """
        t0 = time.perf_counter()
        if self._aborted:
            return {
                'ok': False,
                'aborted': True,
                'executed_count': 0,
                'elapsed_ms': 0.0,
                'abort_check_latency_ms': 0.0
            }

        def _is_aborted() -> bool:
            if self._aborted:
                return True
            if abort_listener is not None:
                if callable(abort_listener):
                    return bool(abort_listener())
                if hasattr(abort_listener, 'is_set'):
                    return bool(abort_listener.is_set())
                return bool(abort_listener)
            return False

        t_check_start = time.perf_counter()
        check_val = _is_aborted()
        abort_check_latency_ms = (time.perf_counter() - t_check_start) * 1000.0

        if check_val:
            return {
                'ok': False,
                'aborted': True,
                'executed_count': 0,
                'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3),
                'abort_check_latency_ms': round(abort_check_latency_ms, 4)
            }

        class _AbortWrapper:
            def is_set(self):
                return _is_aborted()
            def wait(self, timeout=0.0):
                t_end = time.perf_counter() + timeout
                while time.perf_counter() < t_end:
                    if _is_aborted():
                        return True
                    time.sleep(min(0.001, max(0.0, t_end - time.perf_counter())))
                return _is_aborted()

        abort_event = _AbortWrapper()
        executed_count = 0

        for action in self.actions:
            if _is_aborted():
                self._aborted = True
                return {
                    'ok': False,
                    'aborted': True,
                    'executed_count': executed_count,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3),
                    'abort_check_latency_ms': round(abort_check_latency_ms, 4)
                }

            act_type = action.get('action')
            speed_mode = action.get('speed_mode', 'instant')

            if act_type == 'bezier_stroke':
                res = self.actuator.execute_bezier_stroke(
                    action['p0'], action['p1'], action['p2'],
                    steps=action.get('steps', 20),
                    duration=action.get('duration'),
                    speed_mode=speed_mode,
                    abort_event=abort_event
                )
                if res.get('aborted'):
                    self._aborted = True
                    return {
                        'ok': False,
                        'aborted': True,
                        'executed_count': executed_count,
                        'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3),
                        'abort_check_latency_ms': round(abort_check_latency_ms, 4)
                    }
            elif act_type == 'drag':
                res = self.actuator.drag(
                    action['start_x'], action['start_y'],
                    action['end_x'], action['end_y'],
                    steps=action.get('steps', 10),
                    delay_ms=action.get('delay_ms', 0),
                    speed_mode=speed_mode,
                    abort_event=abort_event
                )
                if res.get('aborted'):
                    self._aborted = True
                    return {
                        'ok': False,
                        'aborted': True,
                        'executed_count': executed_count,
                        'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3),
                        'abort_check_latency_ms': round(abort_check_latency_ms, 4)
                    }
            elif act_type in ('click', 'left_click'):
                self.actuator.left_click(action.get('x'), action.get('y'))
            elif act_type == 'right_click':
                self.actuator.right_click(action.get('x'), action.get('y'))
            elif act_type == 'double_click':
                self.actuator.double_click(action.get('x'), action.get('y'))
            elif act_type == 'mouse_move':
                self.actuator.mouse_move(action['x'], action['y'])
            elif act_type == 'mouse_down':
                self.actuator.mouse_down(action.get('x'), action.get('y'), action.get('button', 0))
            elif act_type == 'mouse_up':
                self.actuator.mouse_up(action.get('x'), action.get('y'), action.get('button', 0))
            elif act_type == 'type_text':
                self.actuator.type_text(action.get('text', ''))
            elif act_type == 'key_press':
                self.actuator.key_press(action['key'])
            elif act_type == 'hotkey':
                self.actuator.hotkey(action.get('keys') or action.get('combination'))
            elif act_type in ('sleep', 'delay'):
                ms = action.get('ms', 0)
                if abort_event.wait(float(ms) / 1000.0):
                    self._aborted = True
                    return {
                        'ok': False,
                        'aborted': True,
                        'executed_count': executed_count,
                        'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 3),
                        'abort_check_latency_ms': round(abort_check_latency_ms, 4)
                    }
            else:
                self.actuator.execute_batch([action], speed_mode=speed_mode, abort_event=abort_event)

            executed_count += 1

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            'ok': True,
            'aborted': False,
            'executed_count': executed_count,
            'elapsed_ms': round(elapsed_ms, 3),
            'abort_check_latency_ms': round(abort_check_latency_ms, 4)
        }

    def abort(self) -> None:
        """Immediately sets abort flag."""
        self._aborted = True

    def check_user_interrupt(self, threshold: float = 20.0) -> bool:
        """Delegates interrupt check to underlying FastActuator."""
        return self.actuator.check_user_interrupt(threshold=threshold)

    def clear(self) -> None:
        """Clears all buffered actions and resets abort state."""
        self.actions.clear()
        self._aborted = False



class FastActuatorDaemon:
    """
    High-Performance Native Motor Daemon for Antigravity-OS.
    Listens on Unix Domain Socket (/tmp/antigravity_motor.sock).
    Maintains macOS CoreGraphics C connection open permanently in memory
    to achieve sub-millisecond dispatch times (<0.5ms).
    
    Supported commands:
      - CLICK: left or right click at (x, y)
      - DOUBLE_CLICK: double click at (x, y)
      - MOUSE_DOWN: mouse down at (x, y, button)
      - MOUSE_UP: mouse up at (x, y, button)
      - DRAG: drag from (start_x, start_y) to (end_x, end_y)
      - KEY: key press or hotkey with modifiers
      - TYPE: text entry via unicode string
      - CLEAR_MODIFIERS: clear stuck hardware modifier flags
      - STATUS: query daemon health, uptime, commands executed, and cursor location
      - PING: ultra-fast ping-pong liveness check
      - BATCH: execute array of action dicts
    """

    def __init__(
        self,
        socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
        actuator: Optional[FastActuator] = None,
        mock: Optional[bool] = None,
        virtual_cursor: bool = False,
    ):
        self.socket_path = socket_path
        if mock is None:
            mock = bool(os.environ.get('ANTIGRAVITY_TESTING') or os.environ.get('ANTIGRAVITY_MOCK_MOTOR'))
        self.mock = mock
        self.virtual_cursor = virtual_cursor or bool(os.environ.get('ANTIGRAVITY_VIRTUAL_CURSOR'))
        self.actuator = actuator if actuator is not None else FastActuator(mock=self.mock, virtual_cursor=self.virtual_cursor)
        self._server_sock: Optional[socket.socket] = None
        self._running: bool = False
        self._thread: Optional[threading.Thread] = None
        self._commands_executed: int = 0
        self._start_time: float = 0.0
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def commands_executed(self) -> int:
        return self._commands_executed

    def start(self, background: bool = False) -> None:
        """
        Start the Unix domain socket server.
        If background is True, runs in a dedicated background daemon thread.
        """
        if self._running:
            return

        # Clean up stale socket file if it exists
        if os.path.exists(self.socket_path):
            try:
                test_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                test_sock.connect(self.socket_path)
                test_sock.close()
                raise RuntimeError(f"Another FastActuatorDaemon is already running on {self.socket_path}")
            except (ConnectionRefusedError, FileNotFoundError, OSError):
                try:
                    os.unlink(self.socket_path)
                except OSError:
                    pass

        self._server_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server_sock.bind(self.socket_path)
        try:
            os.chmod(self.socket_path, 0o600)
        except OSError:
            pass
        self._server_sock.listen(32)
        self._running = True
        self._start_time = time.time()

        if background:
            self._thread = threading.Thread(target=self._server_loop, daemon=True, name="FastActuatorDaemonThread")
            self._thread.start()
        else:
            self._server_loop()

    def _server_loop(self) -> None:
        """Accept client connections and spawn handler threads."""
        while self._running and self._server_sock:
            try:
                self._server_sock.settimeout(0.5)
                client_sock, _ = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            handler = threading.Thread(
                target=self._handle_client,
                args=(client_sock,),
                daemon=True,
                name="FastActuatorClientHandler"
            )
            handler.start()

    def _handle_client(self, client_sock: socket.socket) -> None:
        """Handle communication with a connected client on the domain socket."""
        client_sock.settimeout(30.0)
        try:
            with client_sock:
                f = client_sock.makefile('rwb', buffering=0)
                while self._running:
                    line = f.readline()
                    if not line:
                        break
                    try:
                        req_str = line.decode('utf-8').strip()
                        if not req_str:
                            continue
                        req = json.loads(req_str)
                        resp = self.dispatch_command(req)
                    except Exception as e:
                        resp = {'ok': False, 'error': str(e)}

                    out_bytes = (json.dumps(resp) + '\n').encode('utf-8')
                    f.write(out_bytes)
                    f.flush()
        except (ConnectionResetError, BrokenPipeError, socket.timeout, OSError):
            pass

    def _handle_command(self, req: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch command alias for task specification adherence."""
        return self.dispatch_command(req)

    def dispatch_command(self, req: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch command dictionary to FastActuator."""
        cmd = req.get('command') or req.get('cmd') or req.get('action')
        if not cmd:
            return {'ok': False, 'error': 'Missing command parameter'}

        cmd_upper = str(cmd).strip().upper()
        t0 = time.perf_counter()

        with self._lock:
            self._commands_executed += 1

            if cmd_upper == 'PING':
                return {
                    'ok': True,
                    'pong': True,
                    'timestamp': time.time(),
                    'dispatch_latency_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'STATUS':
                cursor = self.actuator.get_cursor_position()
                return {
                    'ok': True,
                    'status': 'RUNNING',
                    'pid': os.getpid(),
                    'socket': self.socket_path,
                    'uptime_sec': round(time.time() - self._start_time, 2),
                    'commands_executed': self._commands_executed,
                    'virtual_cursor': self.actuator.virtual_cursor,
                    'cursor': {'x': cursor[0], 'y': cursor[1]}
                }

            elif cmd_upper in ('SET_VIRTUAL_CURSOR', 'VIRTUAL_CURSOR'):
                enabled = bool(req.get('enabled', req.get('virtual_cursor', True)))
                self.actuator.virtual_cursor = enabled
                return {
                    'ok': True,
                    'action': 'set_virtual_cursor',
                    'virtual_cursor': enabled,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'GET_VIRTUAL_CURSOR':
                vc_running = self.actuator.virtual_cursor_controller.is_running() if self.actuator.virtual_cursor_controller else False
                return {
                    'ok': True,
                    'action': 'get_virtual_cursor',
                    'virtual_cursor': self.actuator.virtual_cursor,
                    'overlay_running': vc_running,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'GLIDE':
                target_x = float(req.get('x', (req.get('to') or [0, 0])[0]))
                target_y = float(req.get('y', (req.get('to') or [0, 0])[1]))
                duration_ms = float(req.get('duration_ms', 180.0))
                self.actuator.glide(target_x, target_y, duration_ms=duration_ms)
                return {
                    'ok': True,
                    'action': 'glide',
                    'x': target_x,
                    'y': target_y,
                    'duration_ms': duration_ms,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'CLEAR_MODIFIERS':
                res = self.actuator.clear_all_modifiers()
                return {
                    'ok': True,
                    'action': 'clear_modifiers',
                    'result': res,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'CLICK':
                x = req.get('x')
                y = req.get('y')
                btn = str(req.get('button', 'left')).lower()
                if btn in ('right', '1'):
                    self.actuator.right_click(x, y)
                else:
                    self.actuator.left_click(x, y)
                return {
                    'ok': True,
                    'action': 'click',
                    'x': x,
                    'y': y,
                    'button': btn,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'DOUBLE_CLICK':
                x = req.get('x')
                y = req.get('y')
                self.actuator.double_click(x, y)
                return {
                    'ok': True,
                    'action': 'double_click',
                    'x': x,
                    'y': y,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'MOUSE_DOWN':
                x = req.get('x')
                y = req.get('y')
                btn = req.get('button', kCGMouseButtonLeft)
                if isinstance(btn, str):
                    btn = kCGMouseButtonRight if btn.lower() == 'right' else kCGMouseButtonLeft
                self.actuator.mouse_down(x, y, button=btn)
                return {
                    'ok': True,
                    'action': 'mouse_down',
                    'x': x,
                    'y': y,
                    'button': btn,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'MOUSE_UP':
                x = req.get('x')
                y = req.get('y')
                btn = req.get('button', kCGMouseButtonLeft)
                if isinstance(btn, str):
                    btn = kCGMouseButtonRight if btn.lower() == 'right' else kCGMouseButtonLeft
                self.actuator.mouse_up(x, y, button=btn)
                return {
                    'ok': True,
                    'action': 'mouse_up',
                    'x': x,
                    'y': y,
                    'button': btn,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'DRAG':
                start_x = req['start_x']
                start_y = req['start_y']
                end_x = req['end_x']
                end_y = req['end_y']
                speed_mode = req.get('speed_mode', 'instant')
                steps = req.get('steps', 10)
                delay_ms = req.get('delay_ms', 0)
                res = self.actuator.drag(start_x, start_y, end_x, end_y, steps=steps, delay_ms=delay_ms, speed_mode=speed_mode)
                return {
                    'ok': True,
                    'action': 'drag',
                    'result': res,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper in ('KEY', 'KEYSTROKE'):
                key = req.get('key')
                modifiers = req.get('modifiers')
                if modifiers:
                    keys = list(modifiers) + [key] if isinstance(modifiers, list) else [modifiers, key]
                    self.actuator.hotkey(keys)
                else:
                    self.actuator.key_press(key)
                return {
                    'ok': True,
                    'action': 'key',
                    'key': key,
                    'modifiers': modifiers,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'TYPE':
                text = req.get('text', '')
                self.actuator.type_text(text)
                return {
                    'ok': True,
                    'action': 'type',
                    'length': len(text),
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper in ('BEZIER_STROKE', 'BEZIER'):
                p0 = req['p0']
                p1 = req['p1']
                p2 = req['p2']
                res = self.actuator.execute_bezier_stroke(
                    p0, p1, p2,
                    steps=req.get('steps', 20),
                    duration=req.get('duration'),
                    speed_mode=req.get('speed_mode', 'instant'),
                )
                return {
                    'ok': True,
                    'action': 'bezier_stroke',
                    'result': res,
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper in ('STOP', 'SHUTDOWN', 'QUIT'):
                threading.Thread(target=self.stop, daemon=True).start()
                return {
                    'ok': True,
                    'action': 'stop',
                    'status': 'STOPPING',
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            elif cmd_upper == 'BATCH':
                actions = req.get('actions', [])
                speed_mode = req.get('speed_mode')
                res = self.actuator.execute_batch(actions, speed_mode=speed_mode)
                ok = res.get('ok', True) if isinstance(res, dict) else True
                return {
                    'ok': ok,
                    'action': 'batch',
                    'result': res,
                    'count': res.get('count', len(actions)) if isinstance(res, dict) else len(actions),
                    'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
                }

            else:
                return {'ok': False, 'error': f'Unsupported daemon command: {cmd}'}

    def stop(self) -> None:
        """Stop server, close socket, and clean up socket file."""
        self._running = False
        if os.path.exists(self.socket_path):
            try:
                os.unlink(self.socket_path)
            except OSError:
                pass

        if self._server_sock:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None

        if self._thread and self._thread.is_alive() and threading.current_thread() != self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None


class MotorSocketClient:
    """
    Motor Socket Client connecting to FastActuatorDaemon via Unix Domain Socket.
    Maintains persistent socket connection with sub-millisecond dispatch.
    Automatically falls back to direct in-process ctypes execution if daemon is absent.
    """

    def __init__(
        self,
        socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
        fallback_to_ctypes: bool = True,
        actuator: Optional[FastActuator] = None,
        mock: Optional[bool] = None
    ):
        self.socket_path = socket_path
        self.fallback_to_ctypes = fallback_to_ctypes
        self._sock: Optional[socket.socket] = None
        self._sock_file = None
        if mock is None:
            mock = bool(os.environ.get('ANTIGRAVITY_TESTING') or os.environ.get('ANTIGRAVITY_MOCK_MOTOR'))
        self.mock = mock
        self._actuator = actuator
        self._lock = threading.Lock()

    @property
    def in_process_actuator(self) -> FastActuator:
        """Lazy-instantiate in-process FastActuator fallback."""
        if self._actuator is None:
            self._actuator = FastActuator(mock=self.mock)
        return self._actuator

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    def is_connected(self) -> bool:
        return self._sock is not None

    def connect(self) -> bool:
        """Establish or verify connection to daemon socket."""
        if self._sock is not None:
            return True

        if not os.path.exists(self.socket_path):
            return False

        s = None
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(5.0)
            s.connect(self.socket_path)
            self._sock = s
            self._sock_file = s.makefile('rwb', buffering=0)
            return True
        except (ConnectionRefusedError, FileNotFoundError, OSError):
            if s:
                try:
                    s.close()
                except OSError:
                    pass
            self.close()
            return False

    def close(self) -> None:
        """Close socket connection if open."""
        if self._sock_file:
            try:
                self._sock_file.close()
            except OSError:
                pass
            self._sock_file = None

        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def send_command(self, command: str, **kwargs) -> Dict[str, Any]:
        """
        Send a command to the daemon over socket.
        Falls back to direct in-process ctypes execution if socket is absent/unreachable.
        """
        cmd = command.strip()
        payload = {'command': cmd, **kwargs}

        with self._lock:
            # 1. Attempt socket transmission
            connected = self.connect()
            if connected and self._sock_file:
                try:
                    data = (json.dumps(payload) + '\n').encode('utf-8')
                    self._sock_file.write(data)
                    self._sock_file.flush()

                    resp_line = self._sock_file.readline()
                    if resp_line:
                        return json.loads(resp_line.decode('utf-8'))
                except (ConnectionResetError, BrokenPipeError, socket.timeout, OSError):
                    self.close()

            # 2. Socket absent or transmission failed -> evaluate fallback
            if not self.fallback_to_ctypes:
                raise ConnectionRefusedError(
                    f"FastActuatorDaemon unavailable at {self.socket_path} and fallback_to_ctypes is False."
                )

            # In-process fallback execution
            return self._execute_inprocess(cmd, kwargs)

    def _execute_inprocess(self, cmd: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Direct execution using in-process ctypes FastActuator instance."""
        cmd_upper = cmd.upper()
        act = self.in_process_actuator
        t0 = time.perf_counter()

        if cmd_upper == 'PING':
            return {
                'ok': True,
                'pong': True,
                'fallback': True,
                'timestamp': time.time(),
                'dispatch_latency_ms': round((time.perf_counter() - t0) * 1000.0, 4)
            }
        elif cmd_upper == 'STATUS':
            cursor = act.get_cursor_position()
            return {
                'ok': True,
                'status': 'RUNNING_FALLBACK',
                'pid': os.getpid(),
                'cursor': {'x': cursor[0], 'y': cursor[1]}
            }
        elif cmd_upper == 'CLEAR_MODIFIERS':
            res = act.clear_all_modifiers()
            return {'ok': True, 'action': 'clear_modifiers', 'fallback': True, 'result': res}
        elif cmd_upper == 'CLICK':
            x, y = params.get('x'), params.get('y')
            btn = str(params.get('button', 'left')).lower()
            if btn in ('right', '1'):
                act.right_click(x, y)
            else:
                act.left_click(x, y)
            return {'ok': True, 'action': 'click', 'fallback': True, 'x': x, 'y': y, 'button': btn}
        elif cmd_upper == 'DOUBLE_CLICK':
            x, y = params.get('x'), params.get('y')
            act.double_click(x, y)
            return {'ok': True, 'action': 'double_click', 'fallback': True, 'x': x, 'y': y}
        elif cmd_upper == 'MOUSE_DOWN':
            x, y = params.get('x'), params.get('y')
            btn = params.get('button', kCGMouseButtonLeft)
            if isinstance(btn, str):
                btn = kCGMouseButtonRight if btn.lower() == 'right' else kCGMouseButtonLeft
            act.mouse_down(x, y, button=btn)
            return {'ok': True, 'action': 'mouse_down', 'fallback': True, 'x': x, 'y': y}
        elif cmd_upper == 'MOUSE_UP':
            x, y = params.get('x'), params.get('y')
            btn = params.get('button', kCGMouseButtonLeft)
            if isinstance(btn, str):
                btn = kCGMouseButtonRight if btn.lower() == 'right' else kCGMouseButtonLeft
            act.mouse_up(x, y, button=btn)
            return {'ok': True, 'action': 'mouse_up', 'fallback': True, 'x': x, 'y': y}
        elif cmd_upper == 'DRAG':
            res = act.drag(
                params['start_x'], params['start_y'],
                params['end_x'], params['end_y'],
                steps=params.get('steps', 10),
                delay_ms=params.get('delay_ms', 0),
                speed_mode=params.get('speed_mode', 'instant')
            )
            return {'ok': True, 'action': 'drag', 'fallback': True, 'result': res}
        elif cmd_upper in ('KEY', 'KEYSTROKE'):
            key = params.get('key')
            modifiers = params.get('modifiers')
            if modifiers:
                keys = list(modifiers) + [key] if isinstance(modifiers, list) else [modifiers, key]
                act.hotkey(keys)
            else:
                act.key_press(key)
            return {'ok': True, 'action': 'key', 'fallback': True, 'key': key}
        elif cmd_upper == 'TYPE':
            text = params.get('text', '')
            act.type_text(text)
            return {'ok': True, 'action': 'type', 'fallback': True, 'length': len(text)}
        elif cmd_upper in ('BEZIER_STROKE', 'BEZIER'):
            p0 = params['p0']
            p1 = params['p1']
            p2 = params['p2']
            res = act.execute_bezier_stroke(
                p0, p1, p2,
                steps=params.get('steps', 20),
                duration=params.get('duration'),
                speed_mode=params.get('speed_mode', 'instant'),
            )
            return {'ok': True, 'action': 'bezier_stroke', 'fallback': True, 'result': res}
        elif cmd_upper == 'BATCH':
            actions = params.get('actions', [])
            res = act.execute_batch(actions, speed_mode=params.get('speed_mode'))
            ok = res.get('ok', True) if isinstance(res, dict) else True
            return {
                'ok': ok,
                'action': 'batch',
                'fallback': True,
                'result': res,
                'count': res.get('count', len(actions)) if isinstance(res, dict) else len(actions),
                'elapsed_ms': round((time.perf_counter() - t0) * 1000.0, 4)
            }
        else:
            return {'ok': False, 'error': f'Unsupported in-process command: {cmd}'}

    def execute_batch(self, actions: List[Dict[str, Any]], speed_mode: Optional[str] = None) -> Dict[str, Any]:
        """Execute batch of actions in-memory over resident daemon socket or in-process fallback."""
        return self.send_command('BATCH', actions=actions, speed_mode=speed_mode)

    def execute_bezier(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        steps: int = 20,
        duration: Optional[float] = None,
        speed_mode: str = 'instant'
    ) -> Dict[str, Any]:
        """Execute a biologically smooth minimum-jerk Bézier stroke."""
        return self.bezier_stroke(p0, p1, p2, steps=steps, duration=duration, speed_mode=speed_mode)

    def stop_daemon(self) -> Dict[str, Any]:
        """Request daemon to gracefully shutdown."""
        return self.send_command('STOP')

    def set_virtual_cursor(self, enabled: bool = True) -> Dict[str, Any]:
        """Toggle virtual cursor overlay mode."""
        return self.send_command('SET_VIRTUAL_CURSOR', enabled=enabled)

    def get_virtual_cursor(self) -> Dict[str, Any]:
        """Get virtual cursor status from daemon."""
        return self.send_command('GET_VIRTUAL_CURSOR')

    def glide(self, x: float, y: float, duration_ms: float = 180.0) -> Dict[str, Any]:
        """Glide virtual cursor smoothly to (x, y)."""
        return self.send_command('GLIDE', x=x, y=y, duration_ms=duration_ms)

    # Convenience API methods
    def click(self, x: Optional[float] = None, y: Optional[float] = None, button: str = 'left') -> Dict[str, Any]:
        return self.send_command('CLICK', x=x, y=y, button=button)

    def double_click(self, x: Optional[float] = None, y: Optional[float] = None) -> Dict[str, Any]:
        return self.send_command('DOUBLE_CLICK', x=x, y=y)

    def mouse_down(self, x: Optional[float] = None, y: Optional[float] = None, button: int = 0) -> Dict[str, Any]:
        return self.send_command('MOUSE_DOWN', x=x, y=y, button=button)

    def mouse_up(self, x: Optional[float] = None, y: Optional[float] = None, button: int = 0) -> Dict[str, Any]:
        return self.send_command('MOUSE_UP', x=x, y=y, button=button)

    def drag(
        self,
        start_x: float,
        start_y: float,
        end_x: float,
        end_y: float,
        speed_mode: str = 'instant',
        steps: int = 10
    ) -> Dict[str, Any]:
        return self.send_command('DRAG', start_x=start_x, start_y=start_y, end_x=end_x, end_y=end_y, speed_mode=speed_mode, steps=steps)

    def bezier_stroke(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        steps: int = 20,
        duration: Optional[float] = None,
        speed_mode: str = 'instant'
    ) -> Dict[str, Any]:
        return self.send_command('BEZIER_STROKE', p0=p0, p1=p1, p2=p2, steps=steps, duration=duration, speed_mode=speed_mode)

    def execute_bezier_stroke(
        self,
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        p2: Tuple[float, float],
        steps: int = 20,
        duration: Optional[float] = None,
        speed_mode: str = 'instant'
    ) -> Dict[str, Any]:
        return self.bezier_stroke(p0, p1, p2, steps=steps, duration=duration, speed_mode=speed_mode)

    def key(self, key: str, modifiers: Optional[List[str]] = None) -> Dict[str, Any]:
        return self.send_command('KEY', key=key, modifiers=modifiers)

    def type_text(self, text: str) -> Dict[str, Any]:
        return self.send_command('TYPE', text=text)

    def clear_modifiers(self) -> Dict[str, Any]:
        return self.send_command('CLEAR_MODIFIERS')

    def status(self) -> Dict[str, Any]:
        return self.send_command('STATUS')

    def ping(self) -> bool:
        res = self.send_command('PING')
        return bool(res.get('ok') and res.get('pong'))

    def execute_action(self, action: Dict[str, Any]) -> Dict[str, Any]:
        """Directly execute an action dictionary produced by ActionTokenStreamParser."""
        act_type = action.get('type') or action.get('action')
        if not act_type:
            return {'ok': False, 'error': 'Missing action type'}

        act_type = act_type.lower()
        if act_type in ('click', 'left_click', 'right_click'):
            btn = 'right' if act_type == 'right_click' or action.get('button') == 'right' else 'left'
            return self.click(action.get('x'), action.get('y'), button=btn)
        elif act_type == 'double_click':
            return self.double_click(action.get('x'), action.get('y'))
        elif act_type == 'mouse_down':
            return self.mouse_down(action.get('x'), action.get('y'), button=action.get('button', 0))
        elif act_type == 'mouse_up':
            return self.mouse_up(action.get('x'), action.get('y'), button=action.get('button', 0))
        elif act_type == 'drag':
            return self.drag(
                action['start_x'], action['start_y'],
                action['end_x'], action['end_y'],
                speed_mode=action.get('speed_mode', 'instant')
            )
        elif act_type in ('bezier', 'bezier_stroke'):
            return self.bezier_stroke(
                action['p0'], action['p1'], action['p2'],
                steps=action.get('steps', 20),
                duration=action.get('duration'),
                speed_mode=action.get('speed_mode', 'instant')
            )
        elif act_type in ('keystroke', 'key_press', 'hotkey'):
            return self.key(action.get('key', ''), modifiers=action.get('modifiers'))
        elif act_type in ('type', 'type_text'):
            return self.type_text(action.get('text', ''))
        elif act_type in ('pause', 'sleep'):
            ms = action.get('duration_ms', action.get('ms', 50.0))
            time.sleep(ms / 1000.0)
            return {'ok': True, 'action': 'sleep', 'ms': ms}
        else:
            return {'ok': False, 'error': f'Unsupported action dictionary: {act_type}'}


_GLOBAL_MOTOR_DAEMONS: Dict[str, FastActuatorDaemon] = {}
_ACTIVE_MOTOR_CLIENT: Optional[MotorSocketClient] = None


FastActuatorClient = MotorSocketClient


def get_motor_client(
    socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
    fallback_to_ctypes: bool = True,
    mock: Optional[bool] = None
) -> MotorSocketClient:
    """Returns singleton MotorSocketClient for the given socket_path."""
    global _ACTIVE_MOTOR_CLIENT
    if _ACTIVE_MOTOR_CLIENT is None or _ACTIVE_MOTOR_CLIENT.socket_path != socket_path:
        _ACTIVE_MOTOR_CLIENT = MotorSocketClient(
            socket_path=socket_path,
            fallback_to_ctypes=fallback_to_ctypes,
            mock=mock
        )
    return _ACTIVE_MOTOR_CLIENT


def ensure_motor_daemon_running(
    socket_path: str = DEFAULT_MOTOR_SOCKET_PATH,
    background: bool = True,
    mock: Optional[bool] = None,
    timeout: float = 3.0
) -> MotorSocketClient:
    """
    Auto-supervisor liveness helper for the resident motor daemon.
    Tests the socket with a PING command; if absent or unresponsive,
    spawns/starts FastActuatorDaemon in a persistent background daemon thread,
    and polls until PING responds or timeout is reached.
    Returns a connected MotorSocketClient.
    """
    global _GLOBAL_MOTOR_DAEMONS
    test_client = MotorSocketClient(socket_path=socket_path, fallback_to_ctypes=False, mock=mock)
    try:
        if test_client.ping():
            return MotorSocketClient(socket_path=socket_path, fallback_to_ctypes=True, mock=mock)
    except Exception:
        pass
    finally:
        test_client.close()

    # Clean up stale socket file if it exists and not responding
    if os.path.exists(socket_path):
        try:
            os.unlink(socket_path)
        except OSError:
            pass

    # Start FastActuatorDaemon
    daemon = FastActuatorDaemon(socket_path=socket_path, mock=mock)
    daemon.start(background=background)
    _GLOBAL_MOTOR_DAEMONS[socket_path] = daemon

    # Poll until daemon is responsive
    deadline = time.time() + timeout
    poll_client = MotorSocketClient(socket_path=socket_path, fallback_to_ctypes=False, mock=mock)
    try:
        while time.time() < deadline:
            try:
                if os.path.exists(socket_path) and poll_client.ping():
                    break
            except Exception:
                pass
            time.sleep(0.02)
    finally:
        poll_client.close()

    return MotorSocketClient(socket_path=socket_path, fallback_to_ctypes=True, mock=mock)


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Fast Desktop Actuator (Native CoreGraphics)")
    parser.add_argument('--batch', type=str, help="JSON array of action objects, or '-' to read from stdin")
    parser.add_argument('--click', type=str, help="Quick left click at 'x,y'")
    parser.add_argument('--drag', type=str, help="Quick drag 'start_x,start_y,end_x,end_y'")
    parser.add_argument('--bezier', type=str, help="Bézier stroke 'p0x,p0y,p1x,p1y,p2x,p2y'")
    parser.add_argument('--move', type=str, help="Quick mouse move to 'x,y'")
    parser.add_argument('--type', type=str, dest='type_text', help="Quick text typing")
    parser.add_argument('--hotkey', type=str, help="Quick hotkey e.g. 'cmd,c'")
    parser.add_argument('--speed-mode', type=str, choices=['instant', 'fast', 'human', 'slow_sketch'],
                        default='instant', help="Actuation speed mode (instant, fast, human, slow_sketch)")
    parser.add_argument('--daemon', action='store_true', help="Run FastActuatorDaemon on Unix domain socket")
    parser.add_argument('--socket-path', type=str, default=DEFAULT_MOTOR_SOCKET_PATH, help="Unix domain socket path")
    args = parser.parse_args()

    if args.daemon:
        daemon = FastActuatorDaemon(socket_path=args.socket_path)
        print(f"[FastActuatorDaemon] Listening on Unix domain socket {args.socket_path}...")
        try:
            daemon.start(background=False)
        except KeyboardInterrupt:
            print("\n[FastActuatorDaemon] Received interrupt, stopping...")
        finally:
            daemon.stop()
        return

    actuator = FastActuator()

    # If --batch is given
    if args.batch is not None:
        if args.batch == '-' or (not sys.stdin.isatty() and args.batch == ''):
            raw_input = sys.stdin.read().strip()
        else:
            raw_input = args.batch.strip()
        actions = json.loads(raw_input)
        if not isinstance(actions, list):
            actions = [actions]
        res = actuator.execute_batch(actions, speed_mode=args.speed_mode)
        print(json.dumps(res))
        return

    # Check stdin if no explicit args and stdin is redirected
    has_explicit_args = any([args.batch is not None, args.click, args.drag, args.bezier, args.move, args.type_text, args.hotkey])
    if not has_explicit_args and not sys.stdin.isatty():
        raw_input = sys.stdin.read().strip()
        if raw_input:
            actions = json.loads(raw_input)
            if not isinstance(actions, list):
                actions = [actions]
            res = actuator.execute_batch(actions, speed_mode=args.speed_mode)
            print(json.dumps(res))
            return

    # Convenience single action CLI flags
    if args.click:
        x, y = map(float, args.click.split(','))
        actuator.left_click(x, y)
        print(json.dumps({'ok': True, 'action': 'left_click', 'x': x, 'y': y}))
    elif args.drag:
        coords = list(map(float, args.drag.split(',')))
        if len(coords) != 4:
            raise ValueError("Expected 4 coordinates for --drag: start_x,start_y,end_x,end_y")
        res = actuator.drag(coords[0], coords[1], coords[2], coords[3], speed_mode=args.speed_mode)
        print(json.dumps(res))
    elif args.bezier:
        coords = list(map(float, args.bezier.split(',')))
        if len(coords) != 6:
            raise ValueError("Expected 6 coordinates for --bezier: p0x,p0y,p1x,p1y,p2x,p2y")
        p0 = (coords[0], coords[1])
        p1 = (coords[2], coords[3])
        p2 = (coords[4], coords[5])
        res = actuator.execute_bezier_stroke(p0, p1, p2, speed_mode=args.speed_mode)
        print(json.dumps(res))
    elif args.move:
        x, y = map(float, args.move.split(','))
        actuator.mouse_move(x, y)
        print(json.dumps({'ok': True, 'action': 'mouse_move', 'x': x, 'y': y}))
    elif args.type_text:
        actuator.type_text(args.type_text)
        print(json.dumps({'ok': True, 'action': 'type_text'}))
    elif args.hotkey:
        actuator.hotkey(args.hotkey.split(','))
        print(json.dumps({'ok': True, 'action': 'hotkey', 'keys': args.hotkey}))
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
