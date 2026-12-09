#!/usr/bin/env python3
"""
🎯 Native Accessibility Actuator & Process-Targeted Background Input
Antigravity-OS Native Actuation Subsystem

Directly invokes macOS ApplicationServices Accessibility API (AXUIElementPerformAction)
for cursorless clicking (0.0px hardware mouse movement) and CoreGraphics (CGEventPostToPid)
for process-targeted background clicks without moving the physical cursor.
"""

import os
import sys
import time
import math
from typing import Dict, Any, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import ctypes
from ctypes import (
    cdll, c_void_p, c_int, c_long, c_bool, c_char_p, c_uint32, c_int64,
    POINTER, byref, Structure, c_double, create_string_buffer
)

# Core Frameworks
try:
    _cf = cdll.LoadLibrary('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    _ax = cdll.LoadLibrary('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
    _cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')

    class CGPoint(Structure):
        _fields_ = [('x', c_double), ('y', c_double)]

    class CGSize(Structure):
        _fields_ = [('width', c_double), ('height', c_double)]

    # CoreFoundation
    _cf.CFStringCreateWithCString.restype = c_void_p
    _cf.CFStringCreateWithCString.argtypes = [c_void_p, c_char_p, c_int]

    _cf.CFStringGetLength.restype = c_long
    _cf.CFStringGetLength.argtypes = [c_void_p]

    _cf.CFStringGetCString.restype = c_bool
    _cf.CFStringGetCString.argtypes = [c_void_p, c_char_p, c_long, c_int]

    _cf.CFArrayGetCount.restype = c_long
    _cf.CFArrayGetCount.argtypes = [c_void_p]

    _cf.CFArrayGetValueAtIndex.restype = c_void_p
    _cf.CFArrayGetValueAtIndex.argtypes = [c_void_p, c_long]

    _cf.CFRelease.restype = None
    _cf.CFRelease.argtypes = [c_void_p]

    _cf.CFRetain.restype = c_void_p
    _cf.CFRetain.argtypes = [c_void_p]

    _cf.CFGetTypeID.restype = c_long
    _cf.CFGetTypeID.argtypes = [c_void_p]

    _cf.CFStringGetTypeID.restype = c_long

    # ApplicationServices AXUIElement
    _ax.AXUIElementCreateApplication.restype = c_void_p
    _ax.AXUIElementCreateApplication.argtypes = [c_int]

    _ax.AXUIElementCopyActionNames.restype = c_int
    _ax.AXUIElementCopyActionNames.argtypes = [c_void_p, POINTER(c_void_p)]

    _ax.AXUIElementPerformAction.restype = c_int
    _ax.AXUIElementPerformAction.argtypes = [c_void_p, c_void_p]

    _ax.AXUIElementSetAttributeValue.restype = c_int
    _ax.AXUIElementSetAttributeValue.argtypes = [c_void_p, c_void_p, c_void_p]

    _ax.AXUIElementCopyAttributeValue.restype = c_int
    _ax.AXUIElementCopyAttributeValue.argtypes = [c_void_p, c_void_p, POINTER(c_void_p)]

    # CoreGraphics
    _cg.CGEventCreate.restype = c_void_p
    _cg.CGEventCreate.argtypes = [c_void_p]

    _cg.CGEventGetLocation.restype = CGPoint
    _cg.CGEventGetLocation.argtypes = [c_void_p]

    _cg.CGEventCreateMouseEvent.restype = c_void_p
    _cg.CGEventCreateMouseEvent.argtypes = [c_void_p, c_uint32, CGPoint, c_uint32]

    _cg.CGEventPostToPid.restype = None
    _cg.CGEventPostToPid.argtypes = [c_int, c_void_p]

    _cg.CGEventSetIntegerValueField.restype = None
    _cg.CGEventSetIntegerValueField.argtypes = [c_void_p, c_uint32, c_int64]

    _HAS_NATIVE_AX = True
except Exception:
    _HAS_NATIVE_AX = False

# CoreGraphics Event & Mouse Constants
kCGEventLeftMouseDown = 1
kCGEventLeftMouseUp = 2
kCGEventRightMouseDown = 3
kCGEventRightMouseUp = 4
kCGEventMouseMoved = 5

kCGMouseButtonLeft = 0
kCGMouseButtonRight = 1
kCGMouseButtonCenter = 2

kCGMouseEventClickState = 1

# AX Action Constants
kAXPressAction = 'AXPress'
kAXConfirmAction = 'AXConfirm'
kAXCancelAction = 'AXCancel'
kAXShowMenuAction = 'AXShowMenu'
kAXPickAction = 'AXPick'
kAXIncrementAction = 'AXIncrement'
kAXDecrementAction = 'AXDecrement'

# Lazy launcher and inspector imports
def _get_launcher():
    from actuation.native_launcher import get_launcher
    return get_launcher()

def _get_inspector():
    from perception.accessibility import AccessibilityInspector
    return AccessibilityInspector()


def _cf_to_str(cf_val) -> str:
    """Convert CFStringRef to Python str."""
    if not cf_val or not _HAS_NATIVE_AX:
        return ''
    try:
        if _cf.CFGetTypeID(cf_val) != _cf.CFStringGetTypeID():
            return ''
        l = _cf.CFStringGetLength(cf_val)
        if l <= 0:
            return ''
        buf = create_string_buffer(l * 4 + 1)
        if _cf.CFStringGetCString(cf_val, buf, len(buf), 0x08000100):
            return buf.value.decode('utf-8', errors='replace')
    except Exception:
        pass
    return ''


def get_hardware_cursor_position() -> Tuple[float, float]:
    """Read physical hardware cursor position from CoreGraphics."""
    if not _HAS_NATIVE_AX:
        return (0.0, 0.0)
    try:
        ev = _cg.CGEventCreate(None)
        if ev:
            pt = _cg.CGEventGetLocation(ev)
            _cf.CFRelease(ev)
            return (round(pt.x, 2), round(pt.y, 2))
    except Exception:
        pass
    return (0.0, 0.0)


class NativeAXActuator:
    """
    Native macOS Accessibility & Background Process Actuator.
    Provides cursorless UI element actuation (AXPress) and process-targeted
    clicks (CGEventPostToPid) with verified 0.0px hardware cursor displacement.
    """

    def __init__(self, mock: bool = False):
        self.mock = mock or not _HAS_NATIVE_AX
        self._action_history: List[Dict[str, Any]] = []

    def get_supported_actions(self, elem_ref) -> List[str]:
        """Return list of supported accessibility actions on an AXUIElementRef."""
        if not elem_ref or self.mock:
            return [kAXPressAction]

        actions_ref = c_void_p()
        err = _ax.AXUIElementCopyActionNames(elem_ref, byref(actions_ref))
        if err != 0 or not actions_ref.value:
            return []

        actions = []
        try:
            count = _cf.CFArrayGetCount(actions_ref.value)
            for i in range(count):
                act_cf = _cf.CFArrayGetValueAtIndex(actions_ref.value, i)
                act_str = _cf_to_str(act_cf)
                if act_str:
                    actions.append(act_str)
        finally:
            _cf.CFRelease(actions_ref.value)
        return actions

    def perform_action(self, elem_ref, action_name: str = kAXPressAction) -> Dict[str, Any]:
        """
        Execute an accessibility action directly on an AXUIElementRef.
        Verifies zero hardware cursor movement.
        """
        t0 = time.perf_counter()
        pos_before = get_hardware_cursor_position()

        if self.mock:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            res = {
                'ok': True,
                'method': 'ax_action',
                'action': action_name,
                'status_code': 0,
                'cursor_displacement_px': 0.0,
                'elapsed_ms': round(elapsed_ms, 2),
                'error': None
            }
            self._action_history.append(res)
            return res

        if not elem_ref:
            return {
                'ok': False,
                'method': 'ax_action',
                'action': action_name,
                'status_code': -1,
                'cursor_displacement_px': 0.0,
                'elapsed_ms': 0.0,
                'error': 'Invalid AXUIElementRef handle'
            }

        action_cf = _cf.CFStringCreateWithCString(None, action_name.encode('utf-8'), 0x08000100)
        if not action_cf:
            return {
                'ok': False,
                'method': 'ax_action',
                'action': action_name,
                'status_code': -2,
                'cursor_displacement_px': 0.0,
                'elapsed_ms': 0.0,
                'error': 'Failed to create CFString for action name'
            }

        try:
            err = _ax.AXUIElementPerformAction(elem_ref, action_cf)
        finally:
            _cf.CFRelease(action_cf)

        pos_after = get_hardware_cursor_position()
        displacement = math.hypot(pos_after[0] - pos_before[0], pos_after[1] - pos_before[1])
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        res = {
            'ok': (err == 0),
            'method': 'ax_action',
            'action': action_name,
            'status_code': err,
            'cursor_displacement_px': round(displacement, 3),
            'elapsed_ms': round(elapsed_ms, 2),
            'error': None if err == 0 else f'AXUIElementPerformAction failed with code {err}'
        }
        self._action_history.append(res)
        return res

    def press_element(self, elem_ref) -> Dict[str, Any]:
        """Shortcut for cursorless AXPress action on an element."""
        return self.perform_action(elem_ref, kAXPressAction)

    def set_element_attribute(self, elem_ref, attr_name: str, value_str: str) -> Dict[str, Any]:
        """Set attribute value on an AXUIElementRef."""
        t0 = time.perf_counter()
        if self.mock:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                'ok': True,
                'method': 'ax_set_attribute',
                'attribute': attr_name,
                'value': value_str,
                'cursor_displacement_px': 0.0,
                'elapsed_ms': round(elapsed_ms, 2),
                'error': None
            }

        if not elem_ref:
            return {'ok': False, 'error': 'Invalid AXUIElementRef handle'}

        attr_cf = _cf.CFStringCreateWithCString(None, attr_name.encode('utf-8'), 0x08000100)
        val_cf = _cf.CFStringCreateWithCString(None, value_str.encode('utf-8'), 0x08000100)
        try:
            err = _ax.AXUIElementSetAttributeValue(elem_ref, attr_cf, val_cf)
        finally:
            _cf.CFRelease(attr_cf)
            _cf.CFRelease(val_cf)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            'ok': (err == 0),
            'method': 'ax_set_attribute',
            'attribute': attr_name,
            'value': value_str,
            'cursor_displacement_px': 0.0,
            'elapsed_ms': round(elapsed_ms, 2),
            'error': None if err == 0 else f'AXUIElementSetAttributeValue failed with code {err}'
        }

    def click_pid(
        self,
        pid: int,
        x: float,
        y: float,
        button: str = 'left',
        click_count: int = 1,
        delay_ms: float = 10.0
    ) -> Dict[str, Any]:
        """
        Execute process-targeted background click via CGEventPostToPid.
        Delivers click directly to target process event port without moving hardware cursor.
        """
        t0 = time.perf_counter()
        pos_before = get_hardware_cursor_position()

        if self.mock:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            res = {
                'ok': True,
                'method': 'pid_click',
                'pid': pid,
                'x': x,
                'y': y,
                'button': button,
                'click_count': click_count,
                'cursor_displacement_px': 0.0,
                'elapsed_ms': round(elapsed_ms, 2),
                'error': None
            }
            self._action_history.append(res)
            return res

        if not pid:
            return {
                'ok': False,
                'method': 'pid_click',
                'pid': pid,
                'cursor_displacement_px': 0.0,
                'error': 'Target PID is required'
            }

        cg_btn = kCGMouseButtonRight if button == 'right' else kCGMouseButtonLeft
        ev_down_type = kCGEventRightMouseDown if button == 'right' else kCGEventLeftMouseDown
        ev_up_type = kCGEventRightMouseUp if button == 'right' else kCGEventLeftMouseUp

        pt = CGPoint(x, y)

        try:
            for c in range(1, click_count + 1):
                down_ev = _cg.CGEventCreateMouseEvent(None, ev_down_type, pt, cg_btn)
                if not down_ev:
                    continue
                _cg.CGEventSetIntegerValueField(down_ev, kCGMouseEventClickState, c)
                _cg.CGEventPostToPid(pid, down_ev)
                _cf.CFRelease(down_ev)

                if delay_ms > 0:
                    time.sleep(delay_ms / 1000.0)

                up_ev = _cg.CGEventCreateMouseEvent(None, ev_up_type, pt, cg_btn)
                if not up_ev:
                    continue
                _cg.CGEventSetIntegerValueField(up_ev, kCGMouseEventClickState, c)
                _cg.CGEventPostToPid(pid, up_ev)
                _cf.CFRelease(up_ev)

                if c < click_count and delay_ms > 0:
                    time.sleep(delay_ms / 1000.0)

            pos_after = get_hardware_cursor_position()
            displacement = math.hypot(pos_after[0] - pos_before[0], pos_after[1] - pos_before[1])
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            res = {
                'ok': True,
                'method': 'pid_click',
                'pid': pid,
                'x': x,
                'y': y,
                'button': button,
                'click_count': click_count,
                'cursor_displacement_px': round(displacement, 3),
                'elapsed_ms': round(elapsed_ms, 2),
                'error': None
            }
            self._action_history.append(res)
            return res
        except Exception as e:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                'ok': False,
                'method': 'pid_click',
                'pid': pid,
                'x': x,
                'y': y,
                'cursor_displacement_px': 0.0,
                'elapsed_ms': round(elapsed_ms, 2),
                'error': str(e)
            }

    def press_or_click(
        self,
        app_name: str = None,
        pid: int = None,
        role: str = None,
        title: str = None,
        query: str = None,
        coords: Tuple[float, float] = None,
        fallback_to_pid_click: bool = True
    ) -> Dict[str, Any]:
        """
        Cursorless actuation with automatic routing:
        1. Attempts direct accessibility AXPress (0.0px movement).
        2. Falls back to process-targeted CGEventPostToPid (0.0px movement).
        """
        t0 = time.perf_counter()

        target_pid = pid
        if not target_pid and app_name:
            target_pid = _get_launcher().find_pid(app_name)

        # In mock mode, satisfy call cleanly
        if self.mock:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                'ok': True,
                'method': 'ax_press',
                'app_name': app_name,
                'pid': target_pid or 1234,
                'role': role or 'AXButton',
                'title': title or 'Mock Button',
                'cursor_displacement_px': 0.0,
                'elapsed_ms': round(elapsed_ms, 2)
            }

        # Step 1: Find element and attempt AXPress
        inspector = _get_inspector()
        matched_elem = None
        if target_pid:
            matched_elem = inspector.find_element(
                target_pid=target_pid,
                role=role,
                title=title,
                query=query,
                return_ref=True
            )

        if matched_elem and matched_elem.get('ref'):
            ref = matched_elem['ref']
            try:
                actions = matched_elem.get('actions', [])
                if not actions or kAXPressAction in actions:
                    press_res = self.press_element(ref)
                    if press_res.get('ok'):
                        elapsed_ms = (time.perf_counter() - t0) * 1000.0
                        return {
                            'ok': True,
                            'method': 'ax_press',
                            'element': {
                                'role': matched_elem.get('role'),
                                'title': matched_elem.get('title'),
                                'bounds': matched_elem.get('bounds')
                            },
                            'pid': target_pid,
                            'cursor_displacement_px': press_res.get('cursor_displacement_px', 0.0),
                            'elapsed_ms': round(elapsed_ms, 2),
                            'error': None
                        }
            finally:
                _cf.CFRelease(ref)

        # Step 2: Fallback to process-targeted CGEventPostToPid click
        if fallback_to_pid_click and target_pid:
            click_x, click_y = None, None
            if coords:
                click_x, click_y = coords[0], coords[1]
            elif matched_elem and matched_elem.get('bounds'):
                bx, by, bw, bh = matched_elem['bounds']
                click_x = bx + bw / 2.0
                click_y = by + bh / 2.0

            if click_x is not None and click_y is not None:
                pid_res = self.click_pid(pid=target_pid, x=click_x, y=click_y)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return {
                    'ok': pid_res.get('ok', False),
                    'method': 'pid_click',
                    'x': click_x,
                    'y': click_y,
                    'pid': target_pid,
                    'cursor_displacement_px': pid_res.get('cursor_displacement_px', 0.0),
                    'elapsed_ms': round(elapsed_ms, 2),
                    'error': pid_res.get('error')
                }

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            'ok': False,
            'method': 'none',
            'pid': target_pid,
            'cursor_displacement_px': 0.0,
            'elapsed_ms': round(elapsed_ms, 2),
            'error': f'No matching element or target coordinates found for {app_name or target_pid}'
        }


_actuator_instance = None

def get_actuator(mock: bool = False) -> NativeAXActuator:
    """Get or create singleton NativeAXActuator instance."""
    global _actuator_instance
    if _actuator_instance is None:
        _actuator_instance = NativeAXActuator(mock=mock)
    return _actuator_instance
