#!/usr/bin/env python3
"""
👁️ Native macOS Accessibility Perception Engine
Antigravity-OS Universal Perception Subsystem

Directly queries macOS ApplicationServices Accessibility API (AXUIElement) via ctypes
(/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices) to inspect
the native UI element hierarchy of any application window.

Extracts exact CGRect bounds [x, y, w, h], role, title, and value in <10ms latency.
Supports returning live AXUIElementRef handles, finding elements by role/title matching,
and action inspection helpers.
"""

import sys
import json
import time
import argparse
import subprocess
import ctypes
from typing import Optional, List, Dict, Any
from ctypes import (
    cdll, c_void_p, c_int, c_long, c_bool, c_char_p,
    POINTER, byref, Structure, c_double, create_string_buffer
)

# Load CoreFrameworks
_cf = cdll.LoadLibrary('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
_ax = cdll.LoadLibrary('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
_objc = cdll.LoadLibrary('/usr/lib/libobjc.A.dylib')
_appkit = cdll.LoadLibrary('/System/Library/Frameworks/AppKit.framework/AppKit')

# Geometry structures
class CGPoint(Structure):
    _fields_ = [('x', c_double), ('y', c_double)]

class CGSize(Structure):
    _fields_ = [('width', c_double), ('height', c_double)]

# CoreFoundation signatures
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

# AXUIElement signatures
_ax.AXUIElementCreateApplication.restype = c_void_p
_ax.AXUIElementCreateApplication.argtypes = [c_int]

_ax.AXUIElementCopyAttributeValue.restype = c_int
_ax.AXUIElementCopyAttributeValue.argtypes = [c_void_p, c_void_p, POINTER(c_void_p)]

_ax.AXValueGetValue.restype = c_bool
_ax.AXValueGetValue.argtypes = [c_void_p, c_int, c_void_p]

_ax.AXUIElementCopyActionNames.restype = c_int
_ax.AXUIElementCopyActionNames.argtypes = [c_void_p, POINTER(c_void_p)]

_ax.AXUIElementPerformAction.restype = c_int
_ax.AXUIElementPerformAction.argtypes = [c_void_p, c_void_p]

_ax.AXUIElementSetAttributeValue.restype = c_int
_ax.AXUIElementSetAttributeValue.argtypes = [c_void_p, c_void_p, c_void_p]

# Objective-C Runtime signatures for instant NSWorkspace PID lookups
_objc.objc_getClass.restype = c_void_p
_objc.objc_getClass.argtypes = [c_char_p]
_objc.sel_registerName.restype = c_void_p
_objc.sel_registerName.argtypes = [c_char_p]
_objc.objc_msgSend.restype = c_void_p
_objc.objc_msgSend.argtypes = [c_void_p, c_void_p]

# Standard Accessibility Action Constants
kAXPressAction = 'AXPress'
kAXConfirmAction = 'AXConfirm'
kAXCancelAction = 'AXCancel'
kAXShowMenuAction = 'AXShowMenu'
kAXPickAction = 'AXPick'
kAXIncrementAction = 'AXIncrement'
kAXDecrementAction = 'AXDecrement'

# Pre-interned CFStrings for zero-allocation traversal loops
_ATTR_NAMES = [
    'AXRole', 'AXSubrole', 'AXTitle', 'AXValue', 'AXDescription', 'AXHelp',
    'AXChildren', 'AXWindows', 'AXFocusedWindow', 'AXMainWindow',
    'AXPosition', 'AXSize'
]
_INTERNED_CFSTRS = {
    name: _cf.CFStringCreateWithCString(None, name.encode('utf-8'), 0x08000100)
    for name in _ATTR_NAMES
}

INTERACTIVE_ROLES = {
    'AXButton', 'AXTextField', 'AXMenuItem', 'AXPopUpButton', 'AXCell',
    'AXLink', 'AXTab', 'AXCheckBox', 'AXRadioButton', 'AXComboBox',
    'AXSlider', 'AXTextArea', 'AXStaticText', 'AXSearchField', 'AXImage',
    'AXMenuButton', 'AXColorWell', 'AXIncrementer', 'AXSegmentedControl',
    'AXWindow', 'AXMenuBar', 'AXMenuBarItem', 'AXMenu'
}


def _cf_to_str(cf_val) -> str:
    """Convert a CFStringRef to Python str."""
    if not cf_val:
        return ''
    if _cf.CFGetTypeID(cf_val) != _cf.CFStringGetTypeID():
        return ''
    length = _cf.CFStringGetLength(cf_val)
    if length <= 0:
        return ''
    buf_size = length * 4 + 1
    buf = create_string_buffer(buf_size)
    if _cf.CFStringGetCString(cf_val, buf, buf_size, 0x08000100):
        return buf.value.decode('utf-8', errors='replace')
    return ''


def _get_attribute_string(elem, attr_name: str) -> str:
    """Read a string attribute from an AX element and immediately release the CF reference."""
    cf_name = _INTERNED_CFSTRS.get(attr_name)
    own_name = False
    if not cf_name:
        cf_name = _cf.CFStringCreateWithCString(None, attr_name.encode('utf-8'), 0x08000100)
        own_name = True

    val = c_void_p()
    err = _ax.AXUIElementCopyAttributeValue(elem, cf_name, byref(val))
    if own_name:
        _cf.CFRelease(cf_name)

    if err == 0 and val.value:
        res = _cf_to_str(val.value)
        _cf.CFRelease(val)
        return res
    return ''


def _get_element_bounds(elem) -> list:
    """Extract exact [x, y, w, h] CGRect from an AX element."""
    pos = CGPoint(0, 0)
    size = CGSize(0, 0)
    val = c_void_p()

    # kAXValueCGPointType = 1
    if _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS['AXPosition'], byref(val)) == 0 and val.value:
        _ax.AXValueGetValue(val.value, 1, byref(pos))
        _cf.CFRelease(val)

    # kAXValueCGSizeType = 2
    if _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS['AXSize'], byref(val)) == 0 and val.value:
        _ax.AXValueGetValue(val.value, 2, byref(size))
        _cf.CFRelease(val)

    return [round(pos.x, 1), round(pos.y, 1), round(size.width, 1), round(size.height, 1)]


def get_element_actions(elem) -> List[str]:
    """Extract list of supported action names (e.g. ['AXPress']) from an AX element."""
    if not elem:
        return []
    actions_ref = c_void_p()
    err = _ax.AXUIElementCopyActionNames(elem, byref(actions_ref))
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


def perform_element_action(elem, action_name: str = kAXPressAction) -> bool:
    """Perform an action on an AXUIElement (e.g. AXPress)."""
    if not elem or not action_name:
        return False
    action_cf = _cf.CFStringCreateWithCString(None, action_name.encode('utf-8'), 0x08000100)
    if not action_cf:
        return False
    try:
        err = _ax.AXUIElementPerformAction(elem, action_cf)
        return err == 0
    finally:
        _cf.CFRelease(action_cf)


def set_element_attribute(elem, attr_name: str, value_str: str) -> bool:
    """Set an attribute on an AXUIElement (e.g. AXValue)."""
    if not elem or not attr_name:
        return False
    attr_cf = _INTERNED_CFSTRS.get(attr_name)
    own_attr = False
    if not attr_cf:
        attr_cf = _cf.CFStringCreateWithCString(None, attr_name.encode('utf-8'), 0x08000100)
        own_attr = True

    val_cf = _cf.CFStringCreateWithCString(None, value_str.encode('utf-8'), 0x08000100)
    try:
        err = _ax.AXUIElementSetAttributeValue(elem, attr_cf, val_cf)
        return err == 0
    finally:
        _cf.CFRelease(val_cf)
        if own_attr:
            _cf.CFRelease(attr_cf)


class AccessibilityInspector:
    """High-speed native Accessibility tree inspector."""

    @staticmethod
    def get_frontmost_pid() -> int:
        """Get PID of currently active frontmost application via NSWorkspace."""
        try:
            cls_workspace = _objc.objc_getClass(b'NSWorkspace')
            sel_shared = _objc.sel_registerName(b'sharedWorkspace')
            ws = _objc.objc_msgSend(cls_workspace, sel_shared)

            sel_front = _objc.sel_registerName(b'frontmostApplication')
            front_app = _objc.objc_msgSend(ws, sel_front)

            sel_pid = _objc.sel_registerName(b'processIdentifier')
            return int(_objc.objc_msgSend(front_app, sel_pid))
        except Exception:
            return 0

    @staticmethod
    def get_pid_for_name(app_name: str) -> int:
        """Find PID for application by name."""
        if not app_name:
            return 0
        try:
            out = subprocess.check_output(['pgrep', '-i', app_name]).decode().strip()
            lines = [int(line) for line in out.splitlines() if line]
            return lines[0] if lines else 0
        except Exception:
            return 0

    @staticmethod
    def get_element_actions(elem) -> List[str]:
        """Extract supported action names from an AX element."""
        return get_element_actions(elem)

    @staticmethod
    def perform_action(elem, action_name: str = kAXPressAction) -> bool:
        """Execute an action on an AX element."""
        return perform_element_action(elem, action_name)

    @staticmethod
    def set_attribute(elem, attr_name: str, value_str: str) -> bool:
        """Set attribute value on an AX element."""
        return set_element_attribute(elem, attr_name, value_str)

    def traverse_node(self, elem, depth: int, max_depth: int, elements: list, max_elements: int = 25, return_refs: bool = False, visible_only: bool = True, include_offscreen: bool = False, display_bounds: Optional[Dict[str, float]] = None):
        """Recursively traverse AXUIElement hierarchy up to max_depth."""
        if depth > max_depth or not elem or len(elements) >= max_elements:
            return

        role = _get_attribute_string(elem, 'AXRole')
        if role in INTERACTIVE_ROLES or role:
            title = _get_attribute_string(elem, 'AXTitle')
            val_str = _get_attribute_string(elem, 'AXValue')
            desc = _get_attribute_string(elem, 'AXDescription')
            help_str = _get_attribute_string(elem, 'AXHelp')
            bounds = _get_element_bounds(elem)

            # Filter zero dimensions and offscreen elements
            is_valid_size = bounds[2] > 0 and bounds[3] > 0
            is_outside = False
            if is_valid_size and visible_only and not include_offscreen and display_bounds:
                dx = float(display_bounds.get('x', 0.0))
                dy = float(display_bounds.get('y', 0.0))
                dw = float(display_bounds.get('w', 1920.0))
                dh = float(display_bounds.get('h', 1080.0))
                if (bounds[0] + bounds[2] <= dx) or (bounds[0] >= dx + dw) or (bounds[1] + bounds[3] <= dy) or (bounds[1] >= dy + dh):
                    is_outside = True

            if is_valid_size and not is_outside:
                item = {
                    'role': role,
                    'title': title or desc or help_str or '',
                    'value': val_str or '',
                    'bounds': bounds
                }
                if return_refs:
                    _cf.CFRetain(elem)
                    item['ref'] = elem
                    item['actions'] = get_element_actions(elem)
                elements.append(item)
                if len(elements) >= max_elements:
                    return

        # Traverse children
        children_ref = c_void_p()
        err = _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS['AXChildren'], byref(children_ref))
        if err == 0 and children_ref.value:
            count = _cf.CFArrayGetCount(children_ref.value)
            for i in range(count):
                if len(elements) >= max_elements:
                    break
                child = _cf.CFArrayGetValueAtIndex(children_ref.value, i)
                self.traverse_node(child, depth + 1, max_depth, elements, max_elements, return_refs=return_refs, visible_only=visible_only, include_offscreen=include_offscreen, display_bounds=display_bounds)
            _cf.CFRelease(children_ref)

    def _matches_filter(self, role: str, title: str, val_str: str, desc: str, help_str: str,
                        filter_role: str = None, filter_title: str = None, filter_query: str = None) -> bool:
        """Check if an element matches the specified search criteria."""
        if filter_role:
            if role.lower() != filter_role.lower():
                return False
        if filter_title:
            t_low = (title or desc or help_str or '').lower()
            if filter_title.lower() not in t_low:
                return False
        if filter_query:
            q_low = filter_query.lower()
            combined = f'{role} {title} {val_str} {desc} {help_str}'.lower()
            if q_low not in combined:
                return False
        return True

    def _find_node(self, elem, depth: int, max_depth: int, filter_role: str, filter_title: str, filter_query: str, return_ref: bool) -> Optional[Dict[str, Any]]:
        """Recursively search for first matching node."""
        if depth > max_depth or not elem:
            return None

        role = _get_attribute_string(elem, 'AXRole')
        title = _get_attribute_string(elem, 'AXTitle')
        val_str = _get_attribute_string(elem, 'AXValue')
        desc = _get_attribute_string(elem, 'AXDescription')
        help_str = _get_attribute_string(elem, 'AXHelp')

        if self._matches_filter(role, title, val_str, desc, help_str, filter_role, filter_title, filter_query):
            bounds = _get_element_bounds(elem)
            res = {
                'role': role,
                'title': title or desc or help_str or '',
                'value': val_str or '',
                'bounds': bounds
            }
            if return_ref:
                _cf.CFRetain(elem)
                res['ref'] = elem
                res['actions'] = get_element_actions(elem)
            return res

        # Check children
        children_ref = c_void_p()
        err = _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS['AXChildren'], byref(children_ref))
        if err == 0 and children_ref.value:
            count = _cf.CFArrayGetCount(children_ref.value)
            for i in range(count):
                child = _cf.CFArrayGetValueAtIndex(children_ref.value, i)
                found = self._find_node(child, depth + 1, max_depth, filter_role, filter_title, filter_query, return_ref)
                if found:
                    _cf.CFRelease(children_ref)
                    return found
            _cf.CFRelease(children_ref)
        return None

    def find_element(
        self,
        target_pid: int = None,
        app_name: str = None,
        role: str = None,
        title: str = None,
        query: str = None,
        max_depth: int = 8,
        return_ref: bool = False
    ) -> Optional[Dict[str, Any]]:
        """
        Find first element matching role/title/query filters in target application.
        If return_ref=True, includes live AXUIElementRef in result['ref'] (retained).
        """
        pid = target_pid
        if not pid and app_name:
            pid = self.get_pid_for_name(app_name)
        elif not pid:
            pid = self.get_frontmost_pid()

        if not pid:
            return None

        app_elem = _ax.AXUIElementCreateApplication(pid)
        if not app_elem:
            return None

        try:
            target_window = None
            for attr in ['AXFocusedWindow', 'AXMainWindow']:
                win_ref = c_void_p()
                if _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS[attr], byref(win_ref)) == 0 and win_ref.value:
                    target_window = win_ref.value
                    break

            if not target_window:
                wins_ref = c_void_p()
                if _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS['AXWindows'], byref(wins_ref)) == 0 and wins_ref.value:
                    count = _cf.CFArrayGetCount(wins_ref.value)
                    if count > 0:
                        target_window = _cf.CFArrayGetValueAtIndex(wins_ref.value, 0)

            root = target_window or app_elem
            return self._find_node(root, depth=0, max_depth=max_depth,
                                   filter_role=role, filter_title=title, filter_query=query,
                                   return_ref=return_ref)
        finally:
            _cf.CFRelease(app_elem)

    def find_elements(
        self,
        target_pid: int = None,
        app_name: str = None,
        role: str = None,
        title: str = None,
        query: str = None,
        max_depth: int = 8,
        max_elements: int = 25,
        return_ref: bool = False
    ) -> List[Dict[str, Any]]:
        """Find all elements matching role/title/query filters up to max_elements."""
        all_elements = self.inspect(target_pid=target_pid, app_name=app_name, max_depth=max_depth,
                                    max_elements=max_elements * 2, return_refs=return_ref)
        matched = []
        for el in all_elements:
            if self._matches_filter(
                el.get('role', ''),
                el.get('title', ''),
                el.get('value', ''),
                '', '',
                filter_role=role,
                filter_title=title,
                filter_query=query
            ):
                matched.append(el)
                if len(matched) >= max_elements:
                    break
        return matched

    def inspect(self, target_pid: int = None, app_name: str = None, max_depth: int = 6, max_elements: int = 25, return_refs: bool = False, visible_only: bool = True, include_offscreen: bool = False, display_bounds: Optional[Dict[str, float]] = None) -> list:
        """
        Inspect interactive elements of target application window.
        Returns compact list of element dicts.
        """
        pid = target_pid
        if not pid and app_name:
            pid = self.get_pid_for_name(app_name)
            if not pid:
                return []
        elif not pid:
            pid = self.get_frontmost_pid()

        if not pid:
            return []

        app_elem = _ax.AXUIElementCreateApplication(pid)
        if not app_elem:
            return []

        try:
            target_window = None
            for attr in ['AXFocusedWindow', 'AXMainWindow']:
                win_ref = c_void_p()
                if _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS[attr], byref(win_ref)) == 0 and win_ref.value:
                    target_window = win_ref.value
                    break

            if not target_window:
                wins_ref = c_void_p()
                if _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS['AXWindows'], byref(wins_ref)) == 0 and wins_ref.value:
                    count = _cf.CFArrayGetCount(wins_ref.value)
                    if count > 0:
                        target_window = _cf.CFArrayGetValueAtIndex(wins_ref.value, 0)

            root = target_window or app_elem
            elements = []
            self.traverse_node(root, depth=0, max_depth=max_depth, elements=elements, max_elements=max_elements, return_refs=return_refs, visible_only=visible_only, include_offscreen=include_offscreen, display_bounds=display_bounds)
            return elements
        finally:
            _cf.CFRelease(app_elem)


def main():
    parser = argparse.ArgumentParser(description="Antigravity-OS Native Accessibility Perception")
    parser.add_argument('--app', type=str, help="Application name (e.g., Finder, Zen, Chrome)")
    parser.add_argument('--pid', type=int, help="Target application PID")
    parser.add_argument('--depth', type=int, default=6, help="Maximum hierarchy search depth (default: 6)")
    parser.add_argument('--frontmost', action='store_true', help="Inspect frontmost active application")
    parser.add_argument('--pretty', action='store_true', help="Output formatted JSON")
    args = parser.parse_args()

    inspector = AccessibilityInspector()
    t0 = time.perf_counter()
    elements = inspector.inspect(target_pid=args.pid, app_name=args.app, max_depth=args.depth)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    if args.pretty:
        print(json.dumps({
            'count': len(elements),
            'elapsed_ms': round(elapsed_ms, 2),
            'elements': elements
        }, indent=2))
    else:
        print(json.dumps(elements))


if __name__ == '__main__':
    main()
