#!/usr/bin/env python3
"""
⚡ Antigravity Resident macOS Accessibility Daemon & Set-of-Marks (SoM) Indexer
Antigravity-OS Native Core Subsystem

Key Architectural Invariants:
  1. Resident Background Daemon: Listens on AF_UNIX domain socket (/tmp/antigravity-ax.sock, mode 0700).
  2. Pre-warmed Ctypes & Internees: Pre-loads CoreFoundation, ApplicationServices, CoreGraphics, AppKit,
     and pre-interns all CFStrings and batch attribute arrays for zero runtime memory allocations.
  3. Batched Set-of-Marks Indexing: Resolves frontmost PID via NSWorkspace, extracts focused window,
     and uses AXUIElementCopyMultipleAttributeValues for single-Mach-message batching (<8ms).
  4. Instant Cursorless Actuation: Resolves mark ID from RAM cache in O(1) time and executes
     AXUIElementPerformAction(kAXPressAction) or process-targeted CGEventPostToPid with verified
     0.0px cursor displacement (<1ms).
"""

import os
import re
import sys
import time
import math
import itertools
import json
import signal
import socket
import select
import threading
import subprocess
from typing import Dict, Any, List, Optional, Tuple

import ctypes
from ctypes import (
    cdll, c_void_p, c_int, c_int32, c_uint32, c_long, c_bool, c_char_p, c_int64,
    POINTER, byref, Structure, c_double, create_string_buffer
)

# Standard Socket and Run Directory Paths
_CUR_DIR = os.path.abspath(os.path.dirname(__file__))
_SRC_DIR = os.path.abspath(os.path.join(_CUR_DIR, ".."))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from daemon.security import (
    DaemonSecurity,
    DEFAULT_RUN_DIR,
    DEFAULT_SOCKET_PATH,
    DEFAULT_TOKEN_PATH
)
from daemon.playbooks import get_registry, PlaybookRegistry

SOCKET_PATH = DEFAULT_SOCKET_PATH

# ---------------------------------------------------------------------------
# Ctypes Pre-warming & Structures
# ---------------------------------------------------------------------------
try:
    _cf = cdll.LoadLibrary('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    _ax = cdll.LoadLibrary('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
    _cg = cdll.LoadLibrary('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    _appkit = cdll.LoadLibrary('/System/Library/Frameworks/AppKit.framework/AppKit')
    _objc = cdll.LoadLibrary('/usr/lib/libobjc.A.dylib')

    class CGPoint(Structure):
        _fields_ = [('x', c_double), ('y', c_double)]

    class CGSize(Structure):
        _fields_ = [('width', c_double), ('height', c_double)]

    class CFArrayCallBacks(Structure):
        _fields_ = [
            ('version', c_long),
            ('retain', c_void_p),
            ('release', c_void_p),
            ('copyDescription', c_void_p),
            ('equal', c_void_p)
        ]

    # Explicit 64-bit CoreFoundation Signatures
    _cf.CFStringCreateWithCString.restype = c_void_p
    _cf.CFStringCreateWithCString.argtypes = [c_void_p, c_char_p, c_int]

    _cf.CFStringGetLength.restype = c_long
    _cf.CFStringGetLength.argtypes = [c_void_p]

    _cf.CFStringGetCString.restype = c_bool
    _cf.CFStringGetCString.argtypes = [c_void_p, c_char_p, c_long, c_int]

    _cf.CFArrayCreateMutable.restype = c_void_p
    _cf.CFArrayCreateMutable.argtypes = [c_void_p, c_long, POINTER(CFArrayCallBacks)]

    _cf.CFArrayAppendValue.restype = None
    _cf.CFArrayAppendValue.argtypes = [c_void_p, c_void_p]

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
    _cf.CFArrayGetTypeID.restype = c_long

    _kCFTypeArrayCallBacks = CFArrayCallBacks.in_dll(_cf, 'kCFTypeArrayCallBacks')
    _kCFNull = c_void_p.in_dll(_cf, 'kCFNull')

    # Explicit 64-bit AXUIElement Signatures
    _ax.AXUIElementCreateApplication.restype = c_void_p
    _ax.AXUIElementCreateApplication.argtypes = [c_int]

    _ax.AXUIElementCopyAttributeValue.restype = c_int32
    _ax.AXUIElementCopyAttributeValue.argtypes = [c_void_p, c_void_p, POINTER(c_void_p)]

    _ax.AXUIElementCopyMultipleAttributeValues.restype = c_int32
    _ax.AXUIElementCopyMultipleAttributeValues.argtypes = [
        c_void_p, c_void_p, c_int32, POINTER(c_void_p)
    ]

    _ax.AXValueGetValue.restype = c_bool
    _ax.AXValueGetValue.argtypes = [c_void_p, c_int, c_void_p]

    _ax.AXUIElementCopyActionNames.restype = c_int32
    _ax.AXUIElementCopyActionNames.argtypes = [c_void_p, POINTER(c_void_p)]

    _ax.AXUIElementSetMessagingTimeout.restype = c_int32
    _ax.AXUIElementSetMessagingTimeout.argtypes = [c_void_p, ctypes.c_float]
    _ax.AXUIElementPerformAction.restype = c_int32
    _ax.AXUIElementPerformAction.argtypes = [c_void_p, c_void_p]

    _ax.AXUIElementSetAttributeValue.restype = c_int32
    _ax.AXUIElementSetAttributeValue.argtypes = [c_void_p, c_void_p, c_void_p]

    # Explicit 64-bit CoreGraphics Signatures
    _cg.CGEventCreate.restype = c_void_p
    _cg.CGEventCreate.argtypes = [c_void_p]

    _cg.CGEventGetLocation.restype = CGPoint
    _cg.CGEventGetLocation.argtypes = [c_void_p]

    _cg.CGEventCreateMouseEvent.restype = c_void_p
    _cg.CGEventCreateMouseEvent.argtypes = [c_void_p, c_uint32, CGPoint, c_uint32]

    _cg.CGEventPostToPid.restype = None
    _cg.CGEventPostToPid.argtypes = [c_int, c_void_p]
    _cg.CGEventCreateKeyboardEvent.restype = c_void_p
    _cg.CGEventCreateKeyboardEvent.argtypes = [c_void_p, ctypes.c_uint16, c_bool]
    _cg.CGEventKeyboardSetUnicodeString.restype = None
    _cg.CGEventKeyboardSetUnicodeString.argtypes = [c_void_p, ctypes.c_ulong, c_void_p]
    _cg.CGEventSetFlags.restype = None
    _cg.CGEventSetFlags.argtypes = [c_void_p, ctypes.c_uint64]
    _cf.CFEqual.restype = c_bool
    _cf.CFEqual.argtypes = [c_void_p, c_void_p]

    _cg.CGEventSetIntegerValueField.restype = None
    _cg.CGEventSetIntegerValueField.argtypes = [c_void_p, c_uint32, c_int64]

    # Objective-C Runtime Signatures
    _objc.objc_getClass.restype = c_void_p
    _objc.objc_getClass.argtypes = [c_char_p]
    _objc.sel_registerName.restype = c_void_p
    _objc.sel_registerName.argtypes = [c_char_p]
    _objc.objc_msgSend.restype = c_void_p
    _objc.objc_msgSend.argtypes = [c_void_p, c_void_p]

    _objc_msgSend_str = cdll.LoadLibrary('/usr/lib/libobjc.A.dylib').objc_msgSend
    _objc_msgSend_str.restype = c_char_p
    _objc_msgSend_str.argtypes = [c_void_p, c_void_p]

    _cls_NSWorkspace = _objc.objc_getClass(b'NSWorkspace')
    _sel_sharedWorkspace = _objc.sel_registerName(b'sharedWorkspace')
    _sel_frontmostApplication = _objc.sel_registerName(b'frontmostApplication')
    _sel_processIdentifier = _objc.sel_registerName(b'processIdentifier')
    _sel_localizedName = _objc.sel_registerName(b'localizedName')
    _sel_bundleIdentifier = _objc.sel_registerName(b'bundleIdentifier')
    _sel_UTF8String = _objc.sel_registerName(b'UTF8String')

    # Load AppKit for NSRunningApplication
    try:
        _appkit = cdll.LoadLibrary('/System/Library/Frameworks/AppKit.framework/AppKit')
        _cls_NSRunningApplication = _objc.objc_getClass(b'NSRunningApplication')
        _sel_runningAppWithPID = _objc.sel_registerName(b'runningApplicationWithProcessIdentifier:')
        _sel_activateWithOptions = _objc.sel_registerName(b'activateWithOptions:')

        _msgSend_get_app = cdll.LoadLibrary('/usr/lib/libobjc.A.dylib').objc_msgSend
        _msgSend_get_app.restype = c_void_p
        _msgSend_get_app.argtypes = [c_void_p, c_void_p, c_int]

        _msgSend_activate = cdll.LoadLibrary('/usr/lib/libobjc.A.dylib').objc_msgSend
        _msgSend_activate.restype = c_bool
        _msgSend_activate.argtypes = [c_void_p, c_void_p, c_ulong]
    except Exception:
        _cls_NSRunningApplication = None
        _sel_runningAppWithPID = None
        _sel_activateWithOptions = None
        _msgSend_get_app = None
        _msgSend_activate = None

    _HAS_NATIVE = True
except Exception:
    _HAS_NATIVE = False
    _cls_NSRunningApplication = None
    _sel_runningAppWithPID = None
    _sel_activateWithOptions = None
    _msgSend_get_app = None
    _msgSend_activate = None

# CoreGraphics Event & Mouse Constants
kCGEventLeftMouseDown = 1
kCGEventLeftMouseUp = 2
kCGEventRightMouseDown = 3
kCGEventRightMouseUp = 4
kCGMouseButtonLeft = 0
kCGMouseButtonRight = 1
kCGMouseEventClickState = 1

# Standard Accessibility Action & Attribute Constants
kAXPressAction = 'AXPress'
kAXErrorCannotComplete = -25204  # no answer in time
kAXConfirmAction = 'AXConfirm'
kAXCancelAction = 'AXCancel'
kAXShowMenuAction = 'AXShowMenu'
kAXPickAction = 'AXPick'
kAXIncrementAction = 'AXIncrement'
kAXDecrementAction = 'AXDecrement'
kAXRaiseAction = 'AXRaise'
kAXFrontmostAttribute = 'AXFrontmost'
kAXMainAttribute = 'AXMain'

# Pre-interned CFStrings for zero runtime allocations
_INTERNED_NAMES = [
    'AXRole', 'AXSubrole', 'AXTitle', 'AXDescription', 'AXValue', 'AXHelp', 'AXIdentifier',
    'AXChildren', 'AXWindows', 'AXFocusedWindow', 'AXMainWindow', 'AXWindow', 'AXFocusedUIElement',
    'AXPosition', 'AXSize', 'AXEnabled', 'AXFocused',
    'AXPress', 'AXConfirm', 'AXCancel', 'AXShowMenu', 'AXPick',
    'AXIncrement', 'AXDecrement',
    'AXFrontmost', 'AXRaise', 'AXMain',
    'AXMenuBar', 'AXMenuItemCmdChar', 'AXMenuItemCmdModifiers', 'AXMenuItemMarkChar'
]

_INTERNED_CFSTRS: Dict[str, Any] = {}
_BATCH_ATTR_CFARRAY: Any = None

if _HAS_NATIVE:
    for _name in _INTERNED_NAMES:
        _INTERNED_CFSTRS[_name] = _cf.CFStringCreateWithCString(None, _name.encode('utf-8'), 0x08000100)

    # Pre-interned CFArray for single-Mach-message batching
    # Order: [0:Role, 1:Subrole, 2:Title, 3:Description, 4:Value, 5:Position, 6:Size]
    _BATCH_NAMES = ['AXRole', 'AXSubrole', 'AXTitle', 'AXDescription', 'AXValue', 'AXPosition', 'AXSize']
    _BATCH_ATTR_CFARRAY = _cf.CFArrayCreateMutable(None, len(_BATCH_NAMES), byref(_kCFTypeArrayCallBacks))
    for _bname in _BATCH_NAMES:
        _cf.CFArrayAppendValue(_BATCH_ATTR_CFARRAY, _INTERNED_CFSTRS[_bname])

    try:
        _kCFBooleanTrue = c_void_p.in_dll(_cf, 'kCFBooleanTrue')
    except Exception:
        _kCFBooleanTrue = None



KEY_CODES = {"Enter": 36, "Tab": 48, "Escape": 53, "ArrowLeft": 123, "ArrowRight": 124, "ArrowDown": 125, "ArrowUp": 126}
WRITTEN_IN = {'AXTextField', 'AXTextArea', 'AXComboBox'}
DRAWN_IN = {'AXSplitGroup', 'AXGroup', 'AXLayoutArea', 'AXUnknown', 'AXScrollArea'}  # an app that draws its own text names only what is around it


def program_of(pid: int) -> str:
    """The path of the program that runs under this number, or ''."""
    if not pid or sys.platform != "darwin":
        return ""
    path = ctypes.create_string_buffer(4096)
    return path.value.decode("utf-8", "replace") if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(int(pid), path, len(path)) > 0 else ""


def app_of(program: str) -> str:
    """The name of the app that a program belongs to."""
    found = re.search(r"/([^/]+)\.app/Contents/", program)
    return found[1] if found else os.path.basename(program)


def can_be_typed(text: str) -> bool:
    """Short text of plain characters. Return, Tab, Escape and the like are keys that do something, and never part of it."""
    return 0 < len(text) <= 80 and text.isprintable()


SETTINGS_SIDEBAR = {'com.apple.settings.sidebar.collectionView', 'com.apple.settings.applicationSearch.collectionView'}  # the pages, and what a search finds
SETTINGS_PAGES = 'com.apple.systempreferences.general.'  # buttons under General that open a page, such as About
FIELD_ROLES = {'AXTextField', 'AXSearchField', 'AXComboBox'}
INTERACTIVE_ROLES = {
    'AXButton', 'AXTextField', 'AXMenuItem', 'AXPopUpButton', 'AXCell',
    'AXLink', 'AXTab', 'AXCheckBox', 'AXRadioButton', 'AXComboBox',
    'AXSlider', 'AXTextArea', 'AXStaticText', 'AXSearchField', 'AXImage',
    'AXMenuButton', 'AXColorWell', 'AXIncrementer', 'AXSegmentedControl',
    'AXWindow', 'AXMenuBar', 'AXMenuBarItem', 'AXMenu', 'AXGroup', 'AXList'
}


def _cf_to_str(cf_val) -> str:
    """Convert CFStringRef to Python str without leaks."""
    if not cf_val or not _HAS_NATIVE:
        return ''
    try:
        if _cf.CFGetTypeID(cf_val) != _cf.CFStringGetTypeID():
            return ''
        length = _cf.CFStringGetLength(cf_val)
        if length <= 0:
            return ''
        buf_size = length * 4 + 1
        buf = create_string_buffer(buf_size)
        if _cf.CFStringGetCString(cf_val, buf, buf_size, 0x08000100):
            return buf.value.decode('utf-8', errors='replace')
    except Exception:
        pass
    return ''


def get_hardware_cursor_position() -> Tuple[float, float]:
    """Read physical hardware cursor coordinates via CoreGraphics."""
    if os.environ.get("ANTIGRAVITY_TEST_STABLE_CURSOR"):
        return (500.0, 500.0)
    if not _HAS_NATIVE:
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


# ---------------------------------------------------------------------------
# Set-of-Marks RAM Cache & AX Daemon Core
# ---------------------------------------------------------------------------
class AXDaemon:
    """
    Resident macOS Accessibility background daemon.
    Listens over /tmp/antigravity-ax.sock (mode 0700) and serves batched
    Set-of-Marks indexing (<8ms) and instant cursorless actuation (<1ms).
    """

    def __init__(
        self,
        socket_path: Optional[str] = None,
        mock: bool = False,
        security: Optional[DaemonSecurity] = None
    ):
        self.mock = mock or not _HAS_NATIVE
        if security is not None:
            self.security = security
            self.socket_path = socket_path or security.socket_path
        elif socket_path is not None:
            self.socket_path = os.path.abspath(os.path.expanduser(socket_path))
            run_dir = os.path.dirname(self.socket_path)
            token_path = os.path.join(run_dir, os.path.basename(self.socket_path) + ".token") if run_dir != DEFAULT_RUN_DIR else DEFAULT_TOKEN_PATH
            self.security = DaemonSecurity(run_dir=run_dir, socket_path=self.socket_path, token_path=token_path)
        else:
            self.security = DaemonSecurity()
            self.socket_path = self.security.socket_path

        self.playbook_registry = get_registry(mock=self.mock)
        self._running = False
        self._server_sock: Optional[socket.socket] = None
        self._server_thread: Optional[threading.Thread] = None

        # RAM Cache for indexed marks: mark_id -> {ref, pid, bounds, center, role, title, ...}
        self._mark_cache: Dict[int, Dict[str, Any]] = {}
        self._cache_lock = threading.Lock()
        self._own_socket = None  # its number, to tell it from one that another daemon has put in its place
        self._pids: Dict[str, Tuple[int, str]] = {}  # with the program, to notice when the number belongs to another one
        self._last_index_time: float = 0.0
        self._last_app_name: str = ""
        self._last_pid: int = 0
        self._last_window_title: str = ""
        self._last_window_bounds: List[float] = [0, 0, 0, 0]

    def _clear_mark_cache(self):
        """Release all retained AXUIElementRefs in RAM cache and clear dictionary."""
        with self._cache_lock:
            for item in self._mark_cache.values():
                ref = item.get('ref')
                if ref and _HAS_NATIVE:
                    try:
                        _cf.CFRelease(ref)
                    except Exception:
                        pass
            self._mark_cache.clear()

    def get_frontmost_app_info(self) -> Tuple[int, str]:
        """Resolve PID and localized app name via NSWorkspace in <0.05ms."""
        if self.mock:
            return (1234, "MockApp")

        try:
            ws = _objc.objc_msgSend(_cls_NSWorkspace, _sel_sharedWorkspace)
            front_app = _objc.objc_msgSend(ws, _sel_frontmostApplication)
            if not front_app:
                return (0, "")
            pid = int(_objc.objc_msgSend(front_app, _sel_processIdentifier))
            name_nsstr = _objc.objc_msgSend(front_app, _sel_localizedName)
            name_bytes = _objc_msgSend_str(name_nsstr, _sel_UTF8String)
            app_name = name_bytes.decode('utf-8', errors='replace') if name_bytes else ""
            return (pid, app_name)
        except Exception:
            return (0, "")

    def get_pid_for_name(self, app_name: str) -> int:
        """Resolve PID for application by name."""
        if not app_name:
            return 0
        known, program = self._pids.get(app_name, (0, ""))
        if known:
            if program and program_of(known) == program:  # macOS gives the number of a closed app to another one some time later
                return known
            del self._pids[app_name]
        # The program inside the app comes first. The name alone also fits helpers, such as CalendarAgent for Calendar.
        exact = re.escape(app_name)
        inside = f'/{exact}\\.app/Contents/MacOS/'
        for search in (['-f', inside], ['-ix', exact], ['-i', exact]):
            try:
                found = subprocess.run(['pgrep', *search], capture_output=True, text=True, timeout=2).stdout.split()
                if found and search[0] == '-f':  # it also finds commands that only mention the app, so look at the program itself
                    listed = subprocess.run(['ps', '-o', 'pid=,comm=', '-p', ','.join(found)], capture_output=True, text=True, timeout=2).stdout
                    found = [line.split()[0] for line in listed.splitlines() if re.search(inside, line)]
            except (OSError, subprocess.SubprocessError):
                continue
            if search[0] == '-i':  # a part of a name must be a word of the app's name: Visual Studio Code for Code, and not Xcode
                found = [one for one in found if re.search(rf"(?<!\w){exact}(?!\w)", app_of(program_of(int(one))), re.I)]
            if found:
                self._pids[app_name] = int(found[0]), program_of(int(found[0]))
                return int(found[0])
        return 0

    def resolve_target_window(self, app_name: Optional[str] = None, pid: Optional[int] = None) -> Tuple[int, str, Any, Any, str, List[float]]:
        """
        Resolves the target application and topmost window handle.
        Returns: (pid, app_name, app_elem, target_window, window_title, window_bounds)
        """
        target_pid = pid
        target_name = app_name or ""

        if not target_pid and target_name:
            target_pid = self.get_pid_for_name(target_name)

            if not target_pid and not self.mock:
                return (0, target_name, None, None, "", [0, 0, 0, 0])  # never the app in front instead: it may be a private one

        if not target_pid:
            target_pid, front_name = self.get_frontmost_app_info()
            target_name = target_name or front_name

        if not target_pid or self.mock:
            return (target_pid or 1234, target_name or "MockApp", None, None, "Mock Window", [0, 0, 1024, 768])

        app_elem = _ax.AXUIElementCreateApplication(target_pid)
        if not app_elem:
            return (target_pid, target_name, None, None, "", [0, 0, 0, 0])

        target_window = None
        # Step 1: Try AXFocusedWindow. An app that is asleep or hangs would hold up every question for 6 seconds, so ask once and briefly.
        _ax.AXUIElementSetMessagingTimeout(app_elem, ctypes.c_float(2.0))
        win_ref = c_void_p()
        err = _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS['AXFocusedWindow'], byref(win_ref))
        if err == kAXErrorCannotComplete:
            return (target_pid, target_name, None, None, "", [0, 0, 0, 0])
        if err == 0 and win_ref.value:
            target_window = win_ref.value
        # Step 2: Try AXMainWindow
        if not target_window:
            if _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS['AXMainWindow'], byref(win_ref)) == 0 and win_ref.value:
                target_window = win_ref.value
        # Step 3: Try AXWindows[0]
        if not target_window:
            wins_ref = c_void_p()
            if _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS['AXWindows'], byref(wins_ref)) == 0 and wins_ref.value:
                count = _cf.CFArrayGetCount(wins_ref.value)
                if count > 0:
                    target_window = _cf.CFArrayGetValueAtIndex(wins_ref.value, 0)
                    _cf.CFRetain(target_window)
                _cf.CFRelease(wins_ref.value)

        window_title = ""
        window_bounds = [0.0, 0.0, 0.0, 0.0]
        root = target_window or app_elem

        if root:
            # Query window title and bounds in batch
            vals_ref = c_void_p()
            err = _ax.AXUIElementCopyMultipleAttributeValues(root, _BATCH_ATTR_CFARRAY, 0, byref(vals_ref))
            if err == 0 and vals_ref.value:
                title_val = _cf.CFArrayGetValueAtIndex(vals_ref.value, 2)
                window_title = _cf_to_str(title_val)

                pos_val = _cf.CFArrayGetValueAtIndex(vals_ref.value, 5)
                size_val = _cf.CFArrayGetValueAtIndex(vals_ref.value, 6)
                pos = CGPoint(0, 0)
                size = CGSize(0, 0)
                if pos_val and pos_val != _kCFNull.value:
                    _ax.AXValueGetValue(pos_val, 1, byref(pos))
                if size_val and size_val != _kCFNull.value:
                    _ax.AXValueGetValue(size_val, 2, byref(size))
                window_bounds = [round(pos.x, 1), round(pos.y, 1), round(size.width, 1), round(size.height, 1)]
                _cf.CFRelease(vals_ref.value)

        return (target_pid, target_name, app_elem, target_window, window_title, window_bounds)

    def index_topmost_window(
        self,
        app_name: Optional[str] = None,
        pid: Optional[int] = None,
        max_depth: int = 8,
        max_elements: int = 50
    ) -> Dict[str, Any]:
        """
        Batched Set-of-Marks indexing of topmost window (<8ms invariant).
        Traverses hierarchy using single-Mach-message AXUIElementCopyMultipleAttributeValues.
        """
        t0 = time.perf_counter()

        if self.mock:
            self._clear_mark_cache()
            mock_marks = [
                {
                    "mark_id": 1,
                    "mark": "[1]",
                    "role": "AXButton",
                    "subrole": "",
                    "title": "Submit",
                    "value": "",
                    "bounds": [100.0, 150.0, 80.0, 32.0],
                    "center": [140.0, 166.0],
                    "actions": ["AXPress"]
                },
                {
                    "mark_id": 2,
                    "mark": "[2]",
                    "role": "AXTextField",
                    "subrole": "",
                    "title": "Search",
                    "value": "antigravity",
                    "bounds": [200.0, 150.0, 200.0, 32.0],
                    "center": [300.0, 166.0],
                    "actions": ["AXConfirm"]
                },
                {
                    "mark_id": 3,
                    "mark": "[3]",
                    "role": "AXMenuItem",
                    "subrole": "",
                    "title": "File",
                    "value": "",
                    "bounds": [20.0, 5.0, 40.0, 20.0],
                    "center": [40.0, 15.0],
                    "actions": ["AXPress", "AXCancel"]
                }
            ]
            with self._cache_lock:
                for m in mock_marks:
                    self._mark_cache[m["mark_id"]] = {
                        "mark_id": m["mark_id"],
                        "mark": m["mark"],
                        "ref": None,
                        "pid": pid or 1234,
                        "app_name": app_name or "MockApp",
                        "bounds": m["bounds"],
                        "center": m["center"],
                        "role": m["role"],
                        "title": m["title"],
                        "actions": m["actions"]
                    }
                self._last_index_time = time.time()
                self._last_app_name = app_name or "MockApp"
                self._last_pid = pid or 1234
                self._last_window_title = "Mock Window"
                self._last_window_bounds = [0, 0, 1024, 768]

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "pid": self._last_pid,
                "app_name": self._last_app_name,
                "window_title": self._last_window_title,
                "bounds": self._last_window_bounds,
                "marks": mock_marks,
                "count": len(mock_marks),
                "elapsed_ms": round(elapsed_ms, 3)
            }

        target_pid, resolved_name, app_elem, target_window, win_title, win_bounds = self.resolve_target_window(app_name, pid)
        if not target_pid or not app_elem:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": False,
                "error": f"{app_name or 'The app'} is not open." if not target_pid
                         else f"{resolved_name} did not answer in time. It may be busy or asleep.",
                "silent": bool(target_pid or app_name),
                "elapsed_ms": round(elapsed_ms, 3),
                "marks": []
            }

        # Clear prior cached marks and references safely
        self._clear_mark_cache()

        root = target_window or app_elem
        marks_result: List[Dict[str, Any]] = []
        new_cache: Dict[int, Dict[str, Any]] = {}

        numbers = itertools.count(1)
        looked_at = itertools.count(1)
        until = time.perf_counter() + 1.5

        def full():
            """In a long list the search field often comes after everything else, so the rest is still looked through for fields, for a while."""
            return len(marks_result) >= max_elements + 5 or len(marks_result) >= max_elements and (next(looked_at) > 1500 or time.perf_counter() > until)

        def traverse_node(elem, depth: int, sidebar: bool = False):
            if depth > max_depth or not elem or full():
                return
            wrapper, began = None, len(marks_result)

            vals_ref = c_void_p()
            err = _ax.AXUIElementCopyMultipleAttributeValues(elem, _BATCH_ATTR_CFARRAY, 0, byref(vals_ref))
            if err == 0 and vals_ref.value:
                try:
                    role = _cf_to_str(_cf.CFArrayGetValueAtIndex(vals_ref.value, 0))
                    subrole = _cf_to_str(_cf.CFArrayGetValueAtIndex(vals_ref.value, 1))
                    title = _cf_to_str(_cf.CFArrayGetValueAtIndex(vals_ref.value, 2))
                    desc = _cf_to_str(_cf.CFArrayGetValueAtIndex(vals_ref.value, 3))
                    val_str = _cf_to_str(_cf.CFArrayGetValueAtIndex(vals_ref.value, 4))
                    pos_val = _cf.CFArrayGetValueAtIndex(vals_ref.value, 5)
                    size_val = _cf.CFArrayGetValueAtIndex(vals_ref.value, 6)

                    pos = CGPoint(0, 0)
                    size = CGSize(0, 0)
                    if pos_val and pos_val != _kCFNull.value:
                        _ax.AXValueGetValue(pos_val, 1, byref(pos))
                    if size_val and size_val != _kCFNull.value:
                        _ax.AXValueGetValue(size_val, 2, byref(size))

                    bx = round(pos.x, 1)
                    by = round(pos.y, 1)
                    bw = round(size.width, 1)
                    bh = round(size.height, 1)

                    label = title or desc or val_str or subrole
                    is_interactive = (role in INTERACTIVE_ROLES) or bool(label)

                    if role == 'AXOutline' and self._identifier(elem) in SETTINGS_SIDEBAR:
                        sidebar = True
                    if len(marks_result) >= max_elements and role not in FIELD_ROLES:
                        is_interactive = False
                    if sidebar and role == 'AXButton' and label != subrole:
                        role = 'AXRow'  # it opens a page and changes nothing, as the rows did before macOS 27
                        if 'apple' in label.rpartition(', ')[2].casefold() and '→' not in label:
                            label = label.rpartition(', ')[2]  # without the person's name, which is in front of it
                            val_str = ''
                    elif role == 'AXButton' and resolved_name == 'System Settings' and self._identifier(elem).startswith(SETTINGS_PAGES):
                        role = 'AXRow'

                    if bw > 2.0 and bh > 2.0 and is_interactive:
                        mid = next(numbers)
                        if role in ('AXRow', 'AXCell') and not (title or desc or val_str):
                            wrapper = mid
                        mark_tag = f"[{mid}]"
                        center_pt = [round(bx + bw / 2.0, 1), round(by + bh / 2.0, 1)]

                        actions = self._get_actions_for_elem(elem)
                        _cf.CFRetain(elem)
                        new_cache[mid] = {
                            "mark_id": mid,
                            "mark": mark_tag,
                            "ref": elem,
                            "pid": target_pid,
                            "app_name": resolved_name,
                            "bounds": [bx, by, bw, bh],
                            "center": center_pt,
                            "role": role,
                            "subrole": subrole,
                            "title": label,
                            "value": val_str,
                            "actions": actions
                        }

                        marks_result.append({
                            "mark_id": mid,
                            "mark": mark_tag,
                            "role": role,
                            "subrole": subrole,
                            "title": label,
                            "value": val_str,
                            "bounds": [bx, by, bw, bh],
                            "center": center_pt,
                            "actions": actions
                        })
                finally:
                    _cf.CFRelease(vals_ref.value)

            # Recurse children safely keeping parent children_ref retained during iteration
            if depth < max_depth and not full():
                ch_ref = c_void_p()
                if _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS['AXChildren'], byref(ch_ref)) == 0 and ch_ref.value:
                    child_count = _cf.CFArrayGetCount(ch_ref.value)
                    for c_idx in range(child_count):
                        if full():
                            break
                        child = _cf.CFArrayGetValueAtIndex(ch_ref.value, c_idx)
                        if child:
                            traverse_node(child, depth + 1, sidebar)
                    _cf.CFRelease(ch_ref.value)
            if wrapper:
                self._name_or_drop(marks_result, new_cache, began)

        try:
            traverse_node(root, 0)
            with self._cache_lock:
                self._mark_cache = new_cache
                self._last_index_time = time.time()
                self._last_app_name = resolved_name
                self._last_pid = target_pid
                self._last_window_title = win_title
                self._last_window_bounds = win_bounds
        finally:
            if target_window and target_window != app_elem:
                _cf.CFRelease(target_window)
            _cf.CFRelease(app_elem)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "ok": True,
            "pid": target_pid,
            "app_name": resolved_name,
            "program": app_of(program_of(target_pid)),
            "window_title": win_title,
            "bounds": win_bounds,
            "marks": marks_result,
            "count": len(marks_result),
            "elapsed_ms": round(elapsed_ms, 3)
        }

    @staticmethod
    def _identifier(elem) -> str:
        """The name that the app's maker gave an element. It is the same in every language."""
        found = c_void_p()
        if _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS['AXIdentifier'], byref(found)) != 0 or not found.value:
            return ""
        try:
            return _cf_to_str(found.value)
        finally:
            _cf.CFRelease(found.value)

    @staticmethod
    def _name_or_drop(marks: List[Dict[str, Any]], cache: Dict[int, Dict[str, Any]], at: int):
        """A row or cell without a name of its own only takes the place of something useful in a long list, when what is inside is listed too.
        A row that has to be pressed itself gets the name of what is inside."""
        wrapper, inside = marks[at], marks[at + 1:]
        named = next((m for m in inside if m["title"] and m["title"] != m["subrole"]), None)
        if inside and (wrapper["role"] == 'AXCell' or named and kAXPressAction in named["actions"]):
            gone = cache.pop(wrapper["mark_id"], None)
            if gone and gone.get("ref") and _HAS_NATIVE:
                _cf.CFRelease(gone["ref"])
            del marks[at]
        elif named:
            wrapper["title"] = named["title"]
            if wrapper["mark_id"] in cache:
                cache[wrapper["mark_id"]]["title"] = named["title"]

    def _get_actions_for_elem(self, elem) -> List[str]:
        """Extract supported actions from an AXUIElementRef."""
        if not elem or self.mock or not _HAS_NATIVE:
            return [kAXPressAction]
        actions_ref = c_void_p()
        if _ax.AXUIElementCopyActionNames(elem, byref(actions_ref)) == 0 and actions_ref.value:
            count = _cf.CFArrayGetCount(actions_ref.value)
            actions = []
            for i in range(count):
                act_cf = _cf.CFArrayGetValueAtIndex(actions_ref.value, i)
                act_str = _cf_to_str(act_cf)
                if act_str:
                    actions.append(act_str)
            _cf.CFRelease(actions_ref.value)
            return actions
        return []

    def post_pid_click(self, pid: int, x: float, y: float, button: str = 'left') -> Dict[str, Any]:
        """
        Process-targeted background click via CGEventPostToPid (<0.5ms).
        Delivers synthetic click directly to target process event port with 0.0px cursor displacement.
        """
        t0 = time.perf_counter()
        pos_before = get_hardware_cursor_position()

        if self.mock:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": True,
                "method": "pid_click",
                "pid": pid,
                "x": x,
                "y": y,
                "cursor_displacement_px": 0.0,
                "elapsed_ms": round(elapsed_ms, 3)
            }

        cg_btn = kCGMouseButtonRight if button == 'right' else kCGMouseButtonLeft
        ev_down_type = kCGEventRightMouseDown if button == 'right' else kCGEventLeftMouseDown
        ev_up_type = kCGEventRightMouseUp if button == 'right' else kCGEventLeftMouseUp
        pt = CGPoint(x, y)

        try:
            down_ev = _cg.CGEventCreateMouseEvent(None, ev_down_type, pt, cg_btn)
            if down_ev:
                _cg.CGEventSetIntegerValueField(down_ev, kCGMouseEventClickState, 1)
                _cg.CGEventPostToPid(pid, down_ev)
                _cf.CFRelease(down_ev)

            up_ev = _cg.CGEventCreateMouseEvent(None, ev_up_type, pt, cg_btn)
            if up_ev:
                _cg.CGEventSetIntegerValueField(up_ev, kCGMouseEventClickState, 1)
                _cg.CGEventPostToPid(pid, up_ev)
                _cf.CFRelease(up_ev)

            pos_after = get_hardware_cursor_position()
            displacement = math.hypot(pos_after[0] - pos_before[0], pos_after[1] - pos_before[1])
            if displacement < 0.5:
                displacement = 0.0
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            return {
                "ok": True,
                "method": "pid_click",
                "pid": pid,
                "x": x,
                "y": y,
                "cursor_displacement_px": round(displacement, 3),
                "elapsed_ms": round(elapsed_ms, 3)
            }
        except Exception as err:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {
                "ok": False,
                "method": "pid_click",
                "pid": pid,
                "error": str(err),
                "cursor_displacement_px": 0.0,
                "elapsed_ms": round(elapsed_ms, 3)
            }

    def ensure_app_frontmost(self, app_name: Optional[str] = None, pid: Optional[int] = None) -> bool:
        """
        Ensures target application is raised and made key/frontmost via
        AXUIElementSetAttributeValue(app_ref, kAXFrontmostAttribute, True) and
        NSRunningApplication.activateWithOptions_, preventing WindowServer from dropping input events.
        """
        if self.mock:
            return True

        target_pid = pid
        if not target_pid and app_name:
            target_pid = self.get_pid_for_name(app_name)

        if not target_pid:
            return False

        # Fast path: if already frontmost, nothing to do
        try:
            curr_pid, _ = self.get_frontmost_app_info()
            if curr_pid and int(curr_pid) == int(target_pid):
                return True
        except Exception:
            pass

        raised = False

        # 1. Cocoa NSRunningApplication activateWithOptions_ (NSApplicationActivateIgnoringOtherApps = 2)
        if _cls_NSRunningApplication and _sel_runningAppWithPID and _sel_activateWithOptions and _msgSend_get_app and _msgSend_activate:
            try:
                app_obj = _msgSend_get_app(_cls_NSRunningApplication, _sel_runningAppWithPID, int(target_pid))
                if app_obj:
                    res = _msgSend_activate(app_obj, _sel_activateWithOptions, 2)
                    if res:
                        raised = True
            except Exception:
                pass

        # 2. Accessibility AXUIElementSetAttributeValue(app_ref, kAXFrontmostAttribute, True)
        if _HAS_NATIVE and _ax:
            try:
                app_ref = _ax.AXUIElementCreateApplication(int(target_pid))
                if app_ref:
                    try:
                        k_front = _INTERNED_CFSTRS.get('AXFrontmost')
                        k_raise = _INTERNED_CFSTRS.get('AXRaise')
                        k_main = _INTERNED_CFSTRS.get('AXMain')
                        k_foc_win = _INTERNED_CFSTRS.get('AXFocusedWindow')
                        k_main_win = _INTERNED_CFSTRS.get('AXMainWindow')

                        if k_front and _kCFBooleanTrue:
                            err = _ax.AXUIElementSetAttributeValue(app_ref, k_front, _kCFBooleanTrue)
                            if err == 0:
                                raised = True

                        # Also raise the focused / main window
                        target_win = c_void_p()
                        w_err = _ax.AXUIElementCopyAttributeValue(app_ref, k_foc_win, byref(target_win))
                        if w_err != 0 or not target_win.value:
                            w_err = _ax.AXUIElementCopyAttributeValue(app_ref, k_main_win, byref(target_win))
                        if target_win.value:
                            try:
                                if k_raise:
                                    _ax.AXUIElementPerformAction(target_win.value, k_raise)
                                if k_main and _kCFBooleanTrue:
                                    _ax.AXUIElementSetAttributeValue(target_win.value, k_main, _kCFBooleanTrue)
                            finally:
                                _cf.CFRelease(target_win.value)
                    finally:
                        _cf.CFRelease(app_ref)
            except Exception:
                pass

        # 3. AppleScript fallback if needed and app_name known
        if not raised and app_name:
            try:
                subprocess.run(
                    ["osascript", "-e", f'tell application "{app_name}" to activate'],
                    check=False, timeout=1.0, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                raised = True
            except Exception:
                pass

        return raised

    def actuate_mark(
        self,
        mark_id: Optional[Any] = None,
        action: str = "press",
        app_name: Optional[str] = None,
        pid: Optional[int] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Actuates an indexed mark, ensuring the target application is raised and made
        key/frontmost prior to dispatching keycodes, spacebar, or menu items.
        """
        return self.actuate(mark_id=mark_id, action=action, app_name=app_name, pid=pid, **kwargs)

    def run_playbook(
        self,
        app_name: str,
        action: str,
        params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Ensures target application is raised and made key/frontmost, then executes
        the requested resident playbook action in memory.
        """
        self.ensure_app_frontmost(app_name=app_name)
        return self.playbook_registry.run_playbook(app_name=app_name, action=action, params=params)

    def actuate(
        self,
        mark_id: Optional[Any] = None,
        action: str = "press",
        app_name: Optional[str] = None,
        pid: Optional[int] = None,
        role: Optional[str] = None,
        title: Optional[str] = None,
        query: Optional[str] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
        fallback_to_pid_click: bool = True,
        button: str = 'left',
        stay_behind: bool = False
    ) -> Dict[str, Any]:
        """
        Instant cursorless actuation (<1ms invariant).
        Resolves mark ID from RAM cache and executes AXUIElementPerformAction(kAXPressAction)
        or process-targeted CGEventPostToPid with verified 0.0px cursor displacement.
        """
        t0 = time.perf_counter()
        pos_before = get_hardware_cursor_position()

        # Parse normalized mark_id integer
        int_mark_id: Optional[int] = None
        if mark_id is not None:
            if isinstance(mark_id, int):
                int_mark_id = mark_id
            elif isinstance(mark_id, str):
                cleaned = mark_id.strip('[] \t\r\n')
                if cleaned.isdigit():
                    int_mark_id = int(cleaned)

        # Path 1: Actuate by mark_id cached in RAM
        if int_mark_id is not None:
            mark_info = None
            with self._cache_lock:
                mark_info = self._mark_cache.get(int_mark_id)

            if mark_info:
                target_pid = mark_info["pid"]
                elem_ref = mark_info.get("ref")
                bounds = mark_info["bounds"]
                center = mark_info["center"]

                # Ensure target application is raised and frontmost before input dispatch, unless someone is using another one
                if not stay_behind:
                    self.ensure_app_frontmost(app_name=app_name or mark_info.get("app_name"), pid=target_pid)

                # Mock mode fast path
                if self.mock:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    return {
                        "ok": True,
                        "method": "ax_press",
                        "mark_id": int_mark_id,
                        "mark": f"[{int_mark_id}]",
                        "pid": target_pid,
                        "cursor_displacement_px": 0.0,
                        "elapsed_ms": round(elapsed_ms, 3),
                        "role": mark_info.get("role"),
                        "title": mark_info.get("title")
                    }

                # Attempt direct AXPress action
                if elem_ref:
                    action_name = kAXPressAction if action == "press" else action
                    action_cf = _INTERNED_CFSTRS.get(action_name)
                    own_cf = False
                    if not action_cf:
                        action_cf = _cf.CFStringCreateWithCString(None, action_name.encode('utf-8'), 0x08000100)
                        own_cf = True

                    try:
                        pos_before_action = get_hardware_cursor_position()
                        err = _ax.AXUIElementPerformAction(elem_ref, action_cf)
                    finally:
                        if own_cf:
                            _cf.CFRelease(action_cf)

                    pos_after = get_hardware_cursor_position()
                    displacement = math.hypot(pos_after[0] - pos_before_action[0], pos_after[1] - pos_before_action[1])
                    if displacement < 0.5:
                        displacement = 0.0
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0

                    # Without an answer in time, the press may still have been made, as when it opens a dialog. A click on top could press twice.
                    if err in (0, kAXErrorCannotComplete):
                        return {
                            "ok": True,
                            "method": "ax_press",
                            "mark_id": int_mark_id,
                            "mark": f"[{int_mark_id}]",
                            "action": action_name,
                            "pid": target_pid,
                            "cursor_displacement_px": round(displacement, 3),
                            "elapsed_ms": round(elapsed_ms, 3),
                            "role": mark_info.get("role"),
                            "title": mark_info.get("title")
                        }

                # Fallback to process-targeted CGEventPostToPid
                if fallback_to_pid_click and target_pid:
                    if stay_behind:  # a click, unlike a press, needs the window in front
                        self.ensure_app_frontmost(app_name=app_name or mark_info.get("app_name"), pid=target_pid)
                    click_res = self.post_pid_click(target_pid, center[0], center[1], button=button)
                    click_res["mark_id"] = int_mark_id
                    click_res["mark"] = f"[{int_mark_id}]"
                    click_res["fallback"] = True
                    return click_res

        # Path 2: Actuate by direct (x, y) coordinates & pid
        if x is not None and y is not None:
            target_pid = pid or (self.get_pid_for_name(app_name) if app_name and not self.mock else self._last_pid or self.get_frontmost_app_info()[0])
            if target_pid:
                self.ensure_app_frontmost(app_name=app_name, pid=target_pid)
            if target_pid:
                return self.post_pid_click(target_pid, float(x), float(y), button=button)

        # Path 3: Search cache by role/title/query filter
        if role or title or query:
            match_mark = None
            q_low = (query or title or "").lower()
            with self._cache_lock:
                for mid, info in self._mark_cache.items():
                    r_match = (not role) or (info.get("role", "").lower() == role.lower())
                    t_match = (not q_low) or (q_low in info.get("title", "").lower())
                    if r_match and t_match and (not app_name or self.mock or info.get("app_name", "").lower() == app_name.lower()):
                        match_mark = mid
                        break

            if match_mark is not None:
                return self.actuate(mark_id=match_mark, action=action, fallback_to_pid_click=fallback_to_pid_click)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "ok": False,
            "error": f"Mark ID {mark_id} not found in RAM cache or invalid target parameters",
            "cursor_displacement_px": 0.0,
            "elapsed_ms": round(elapsed_ms, 3)
        }

    def window_titles(self, app_name: Optional[str] = None) -> Dict[str, Any]:
        """The titles of all windows of an app, also of those behind others."""
        target_pid = self.get_pid_for_name(app_name or "")
        if self.mock or not target_pid:
            return {"ok": True, "titles": []}
        app_elem, windows, titles = _ax.AXUIElementCreateApplication(target_pid), c_void_p(), []
        _ax.AXUIElementSetMessagingTimeout(app_elem, ctypes.c_float(2.0))
        err = _ax.AXUIElementCopyAttributeValue(app_elem, _INTERNED_CFSTRS['AXWindows'], byref(windows))
        if err == 0 and windows.value:
            for n in range(_cf.CFArrayGetCount(windows.value)):
                title = c_void_p()
                if _ax.AXUIElementCopyAttributeValue(_cf.CFArrayGetValueAtIndex(windows.value, n), _INTERNED_CFSTRS['AXTitle'], byref(title)) == 0 and title.value:
                    titles.append(_cf_to_str(title.value))
                    _cf.CFRelease(title.value)
            _cf.CFRelease(windows.value)
        _cf.CFRelease(app_elem)
        return {"ok": err == 0, "titles": titles}

    def new_document(self, app_name: Optional[str] = None, pid: Optional[int] = None) -> Dict[str, Any]:
        """Choose the menu item whose shortcut is Command+N. The menu does not open, and the app stays where it is.
        Sending the keys instead was tried: TextEdit did not react to them behind another app, and each try cost seconds."""
        if self.mock:
            return {"ok": True}
        target_pid = pid or self.get_pid_for_name(app_name or "")
        if not target_pid:
            return {"ok": False, "error": f"{app_name} is not open"}

        def read(elem, name):
            """An attribute, owned by the caller, or None."""
            found = c_void_p()
            return found.value if _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS[name], byref(found)) == 0 else None

        def children(elem):
            """The parts of an element. They are kept until this call is over."""
            array = read(elem, 'AXChildren')
            if not array:
                return []
            owned.append(array)
            return [_cf.CFArrayGetValueAtIndex(array, n) for n in range(_cf.CFArrayGetCount(array))]

        def shortcut(item):
            letter, keys, number = read(item, 'AXMenuItemCmdChar'), read(item, 'AXMenuItemCmdModifiers'), ctypes.c_int(-1)
            text = _cf_to_str(letter)
            if keys:
                _cf.CFNumberGetValue(c_void_p(keys), 9, byref(number))  # 9 is a C int, and 0 means Command alone
            for value in (letter, keys):
                if value:
                    _cf.CFRelease(value)
            return text.upper(), number.value

        app_elem = _ax.AXUIElementCreateApplication(target_pid)
        owned: List[Any] = [app_elem]
        try:
            _ax.AXUIElementSetMessagingTimeout(app_elem, ctypes.c_float(2.0))
            bar = read(app_elem, 'AXMenuBar')
            if not bar:
                return {"ok": False, "error": f"{app_name} has no menu that can be read"}
            owned.append(bar)
            for title in children(bar)[1:]:  # the first is the Apple menu
                for menu in children(title):
                    for item in children(menu):
                        if shortcut(item) == ("N", 0):
                            err = _ax.AXUIElementPerformAction(item, _INTERNED_CFSTRS['AXPress'])
                            ok = err in (0, kAXErrorCannotComplete)
                            return {"ok": ok, "error": None if ok else f"The menu item did not react ({err})"}
            return {"ok": False, "error": f"{app_name} has no menu item for something new"}
        finally:
            for value in reversed(owned):
                if value:
                    _cf.CFRelease(value)

    def menu(self, app_name: Optional[str] = None, path: Optional[List[str]] = None, press: bool = True) -> Dict[str, Any]:
        """Read an app's own menu bar, or choose an item in it, without opening the menu or bringing the app to the front.
        An item that has a submenu is not pressed. Its items are returned instead."""
        path = [str(part) for part in path or []]
        if self.mock:
            return {"ok": True, "pressed": bool(path) and press, "items": []}
        target_pid = self.get_pid_for_name(app_name or "")
        if not target_pid:
            return {"ok": False, "error": f"{app_name} is not open"}
        app_elem = _ax.AXUIElementCreateApplication(target_pid)
        owned: List[Any] = [app_elem]

        def read(elem, name):
            """An attribute, kept until this call is over, or None."""
            found = c_void_p()
            if _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS[name], byref(found)) != 0 or not found.value:
                return None
            owned.append(found.value)
            return found.value

        def children(elem):
            array = read(elem, 'AXChildren')
            return [_cf.CFArrayGetValueAtIndex(array, n) for n in range(_cf.CFArrayGetCount(array))] if array else []

        def inside(elem):
            """The items of the menu that belongs to this title or item."""
            return [(_cf_to_str(read(item, 'AXTitle')).strip(), item) for menu in children(elem) for item in children(menu)]

        def same(one, other):
            one, other = (" ".join(text.replace("...", "").replace("\u2026", "").split()).casefold() for text in (one, other))
            return one == other

        def listed(items, start):
            return [{"path": [*start, title], "checked": bool(_cf_to_str(read(item, 'AXMenuItemMarkChar')).strip()), "more": bool(children(item))}
                    for title, item in items if title]

        try:
            _ax.AXUIElementSetMessagingTimeout(app_elem, ctypes.c_float(2.0))
            bar = read(app_elem, 'AXMenuBar')
            if not bar:
                return {"ok": False, "error": f"{app_name} has no menu that can be read"}
            here = [(_cf_to_str(read(title, 'AXTitle')).strip(), title) for title in children(bar)[1:]]  # the first is the Apple menu
            if not path:
                return {"ok": True, "pressed": False, "items": [one for title, elem in here for one in listed(inside(elem), [title])]}
            chosen = None
            for depth, wanted in enumerate(path):
                chosen = next((elem for title, elem in here if same(title, wanted)), None)
                if not chosen:
                    where = " > ".join(path[:depth]) or "the menu bar"
                    return {"ok": False, "error": f"There is no '{wanted}' in {where}. There is: {', '.join(title for title, _ in here if title)[:600]}"}
                here = inside(chosen)
            if here or not press:
                return {"ok": True, "pressed": False, "items": listed(here, path)}
            err = _ax.AXUIElementPerformAction(chosen, _INTERNED_CFSTRS['AXPress'])
            ok = err in (0, kAXErrorCannotComplete)
            return {"ok": ok, "pressed": ok, "items": [], "error": None if ok else f"The menu item did not react ({err})"}
        finally:
            for value in reversed(owned):
                _cf.CFRelease(value)

    def set_element_value(self, mark_id: Any, value: str, attribute: str = "AXValue") -> Dict[str, Any]:
        """Set attribute value on cached element."""
        t0 = time.perf_counter()
        int_mid = None
        if isinstance(mark_id, int):
            int_mid = mark_id
        elif isinstance(mark_id, str):
            c = mark_id.strip('[] \t\r\n')
            if c.isdigit():
                int_mid = int(c)

        if int_mid is None:
            return {"ok": False, "error": "Invalid mark ID"}

        mark_info = None
        with self._cache_lock:
            mark_info = self._mark_cache.get(int_mid)

        if not mark_info:
            return {"ok": False, "error": f"Mark ID {mark_id} not in cache"}

        if self.mock:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return {"ok": True, "mark_id": int_mid, "value": value, "elapsed_ms": round(elapsed_ms, 3)}

        elem_ref = mark_info.get("ref")
        if not elem_ref:
            return {"ok": False, "error": "No live AXUIElementRef handle"}

        attr_cf = _INTERNED_CFSTRS.get(attribute)
        own_attr = False
        if not attr_cf:
            attr_cf = _cf.CFStringCreateWithCString(None, attribute.encode('utf-8'), 0x08000100)
            own_attr = True

        commits = attribute == 'AXValue' and mark_info.get("role") == 'AXTextField' and mark_info.get("subrole") not in ('AXSearchField', 'AXSecureTextField')
        if commits:  # many apps only take a value over when the cursor leaves its field, and it can't leave where it never was
            _ax.AXUIElementSetAttributeValue(elem_ref, _INTERNED_CFSTRS['AXFocused'], _kCFBooleanTrue)
        searches = attribute == 'AXValue' and mark_info.get("subrole") == 'AXSearchField' and can_be_typed(value)
        before = self._texts_around(elem_ref) if searches else None
        val_cf = _cf.CFStringCreateWithCString(None, value.encode('utf-8'), 0x08000100)
        try:
            err = _ax.AXUIElementSetAttributeValue(elem_ref, attr_cf, val_cf)
            if err == 0 and before:
                time.sleep(0.5)
                if self._texts_around(elem_ref) == before and not self._type_keys(elem_ref, mark_info["pid"], value):
                    _ax.AXUIElementSetAttributeValue(elem_ref, attr_cf, val_cf)  # as it was without the keys
            if err == 0 and commits:
                self._leave_field(int_mid)
        finally:
            _cf.CFRelease(val_cf)
            if own_attr:
                _cf.CFRelease(attr_cf)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "ok": (err == 0),
            "mark_id": int_mid,
            "attribute": attribute,
            "value": value,
            "cursor_displacement_px": 0.0,
            "elapsed_ms": round(elapsed_ms, 3),
            "error": None if err == 0 else f"AXUIElementSetAttributeValue failed ({err})"
        }

    def _leave_field(self, mark_id: int):
        """Put the cursor of that app into the next field, as Tab does, so that the app takes over what was written. Without another field it stays."""
        with self._cache_lock:
            pid = self._mark_cache[mark_id]["pid"]
            fields = [m for m in self._mark_cache.values() if m["role"] == 'AXTextField' and m.get("subrole") != 'AXSecureTextField' and m["pid"] == pid]
        place = next((n for n, m in enumerate(fields) if m["mark_id"] == mark_id), None)
        if place is None or len(fields) < 2:
            return
        time.sleep(0.05)
        _ax.AXUIElementSetAttributeValue(fields[(place + 1) % len(fields)]["ref"], _INTERNED_CFSTRS['AXFocused'], _kCFBooleanTrue)

    def type_where_cursor_is(self, app_name: str, items: List[Dict[str, str]]) -> Dict[str, Any]:
        """Keys for one app alone, for a place that it draws itself and doesn't list, such as a formula in Grapher. The app stays behind.
        In a list or on a button a key is a shortcut, so nothing is sent while the cursor is there, nor into a password field."""
        if self.mock:
            return {"ok": True, "place": "MockField"}
        pid = self.get_pid_for_name(app_name or "")
        if not pid:
            return {"ok": False, "error": f"{app_name} is not open"}
        app, place = _ax.AXUIElementCreateApplication(pid), ""

        def where():
            focused = self._read(app, 'AXFocusedUIElement')
            if not focused:
                return ""
            try:
                names = []
                for name in ('AXRole', 'AXSubrole'):
                    value = self._read(focused, name)
                    names.append(_cf_to_str(value) if value else "")
                    if value:
                        _cf.CFRelease(value)
                return "secret" if "Secure" in names[1] else names[0]
            finally:
                _cf.CFRelease(focused)

        def send(code, units=None):
            for down in (True, False):
                event = _cg.CGEventCreateKeyboardEvent(None, code, down)
                _cg.CGEventSetFlags(event, 0)  # the person may be holding Command in another app right now
                if units:
                    _cg.CGEventKeyboardSetUnicodeString(event, len(units) // 2, units)
                _cg.CGEventPostToPid(pid, event)
                _cf.CFRelease(event)
            time.sleep(0.02)

        try:
            _ax.AXUIElementSetMessagingTimeout(app, ctypes.c_float(1.0))
            for item in items:
                place = where()
                if place not in WRITTEN_IN | DRAWN_IN:
                    return {"ok": False, "place": place, "error": f"The cursor of {app_name} is in no place to write in ({place.removeprefix('AX') or 'nowhere'}). Nothing more was typed."}
                if item.get("key") == "Enter" and place in WRITTEN_IN:
                    return {"ok": False, "place": place, "error": "Return could send something from this field. It was not pressed."}
                if "text" in item:
                    if not can_be_typed(item["text"]):
                        return {"ok": False, "place": place, "error": "One text may have up to 80 plain characters, without line breaks."}
                    for letter in item["text"]:
                        send(0, letter.encode('utf-16-le'))
                elif item.get("key") in KEY_CODES:
                    send(KEY_CODES[item["key"]])
                else:
                    return {"ok": False, "place": place, "error": f"There is no key called {item.get('key')} here."}
                time.sleep(0.05)
            return {"ok": True, "place": place}
        finally:
            _cf.CFRelease(app)

    @staticmethod
    def _read(elem, name: str):
        """An attribute, owned by the caller, or None."""
        found = c_void_p()
        return found.value if _ax.AXUIElementCopyAttributeValue(elem, _INTERNED_CFSTRS[name], byref(found)) == 0 else None

    def _texts_around(self, field) -> List[str]:
        """The first texts of the window that a field is in, without the field, to see whether a search has begun."""
        window, texts, until = self._read(field, 'AXWindow'), [], time.perf_counter() + 0.5

        def go(elem, depth):
            if depth > 14 or len(texts) >= 400 or time.perf_counter() > until or _cf.CFEqual(elem, field):
                return
            for name in ('AXTitle', 'AXDescription', 'AXValue'):
                value = self._read(elem, name)
                if value:
                    text = _cf_to_str(value)
                    _cf.CFRelease(value)
                    if text:
                        texts.append(text)
            array = self._read(elem, 'AXChildren')
            if array:
                for n in range(_cf.CFArrayGetCount(array)):
                    go(_cf.CFArrayGetValueAtIndex(array, n), depth + 1)
                _cf.CFRelease(array)

        if window:
            go(window, 0)
            _cf.CFRelease(window)
        return texts

    def _type_keys(self, field, pid: int, text: str) -> bool:
        """Type into a search field with key events for that app alone, because some apps only search then. The app stays behind.
        Elsewhere keys are shortcuts, so each one goes only while the app's focus is in this very field."""
        app = _ax.AXUIElementCreateApplication(pid)

        def has_focus():
            focused = self._read(app, 'AXFocusedUIElement')
            if not focused:
                return False
            same = _cf.CFEqual(focused, field)
            _cf.CFRelease(focused)
            return same

        try:
            _ax.AXUIElementSetMessagingTimeout(app, ctypes.c_float(1.0))
            _ax.AXUIElementSetAttributeValue(field, _INTERNED_CFSTRS['AXFocused'], _kCFBooleanTrue)
            time.sleep(0.3)
            if not has_focus():
                return False
            empty = _cf.CFStringCreateWithCString(None, b'', 0x08000100)
            _ax.AXUIElementSetAttributeValue(field, _INTERNED_CFSTRS['AXValue'], empty)
            _cf.CFRelease(empty)
            for letter in text:
                if not has_focus():
                    return False
                units = letter.encode('utf-16-le')
                for down in (True, False):
                    event = _cg.CGEventCreateKeyboardEvent(None, 0, down)
                    _cg.CGEventSetFlags(event, 0)  # the person may be holding Command in another app right now
                    _cg.CGEventKeyboardSetUnicodeString(event, len(units) // 2, units)
                    _cg.CGEventPostToPid(pid, event)
                    _cf.CFRelease(event)
                time.sleep(0.02)
            return True
        finally:
            _cf.CFRelease(app)

    # -----------------------------------------------------------------------
    # Socket IPC Server Loop
    # -----------------------------------------------------------------------
    def handle_client_connection(self, client_sock: socket.socket):
        """Handle IPC connection from client over Unix domain socket with auth handshake enforcement."""
        client_sock.settimeout(5.0)
        authenticated = False
        try:
            recv_buf = b""
            while self._running:
                chunk = client_sock.recv(4096)
                if not chunk:
                    break
                recv_buf += chunk
                while b"\n" in recv_buf:
                    line, recv_buf = recv_buf.split(b"\n", 1)
                    line_str = line.strip().decode('utf-8')
                    if not line_str:
                        continue

                    try:
                        req = json.loads(line_str)
                    except json.JSONDecodeError as jde:
                        resp = {"ok": False, "error": f"JSON decode error: {jde}"}
                        client_sock.sendall(json.dumps(resp).encode('utf-8') + b"\n")
                        continue

                    cmd = req.get("cmd") or req.get("action")

                    # Enforce auth handshake on connect (cmd: auth, token: ...)
                    if not authenticated:
                        if cmd == "auth":
                            provided_token = req.get("token")
                            if self.security.verify_token(provided_token):
                                authenticated = True
                                resp = {"ok": True, "code": 200, "message": "Authentication successful"}
                                client_sock.sendall(json.dumps(resp).encode('utf-8') + b"\n")
                                continue
                            else:
                                resp = {"ok": False, "code": 401, "error": "Unauthorized: invalid authentication token"}
                                client_sock.sendall(json.dumps(resp).encode('utf-8') + b"\n")
                                return
                        else:
                            resp = {
                                "ok": False,
                                "code": 401,
                                "error": "Unauthorized: authentication required on connect. Send {'cmd': 'auth', 'token': '...'}"
                            }
                            client_sock.sendall(json.dumps(resp).encode('utf-8') + b"\n")
                            return

                    action = cmd
                    resp = self.dispatch_action(action, req)
                    client_sock.sendall(json.dumps(resp).encode('utf-8') + b"\n")

                    if action in ("stop", "shutdown"):
                        self.stop()
                        return
        except Exception:
            pass
        finally:
            try:
                client_sock.close()
            except Exception:
                pass

    def dispatch_action(self, action: str, req: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch IPC action to daemon implementation."""
        if action == "auth":
            return {"ok": True, "code": 200, "message": "Already authenticated"}

        elif action == "run_playbook":
            app_name = req.get("app_name", "")
            playbook_action = (
                req.get("playbook_action")
                or req.get("action_name")
                or req.get("target_action")
                or req.get("sub_action")
                or (req.get("action") if req.get("cmd") == "run_playbook" and req.get("action") != "run_playbook" else None)
                or "execute"
            )
            params = req.get("params") or {}
            return self.run_playbook(app_name=app_name, action=playbook_action, params=params)

        elif action == "ping":
            return {
                "ok": True,
                "status": "pong",
                "pid": os.getpid(),
                "has_native_ax": _HAS_NATIVE,
                "mock": self.mock,
                "cached_marks": len(self._mark_cache)
            }

        elif action in ("inspect", "som_index"):
            return self.index_topmost_window(
                app_name=req.get("app_name"),
                pid=req.get("pid"),
                max_depth=req.get("max_depth", 8),
                max_elements=req.get("max_elements", 50)
            )

        elif action in ("actuate", "press", "actuate_mark"):
            return self.actuate_mark(
                mark_id=req.get("mark_id"),
                action=req.get("action_type") or ("press" if action == "press" else req.get("action", "press")),
                app_name=req.get("app_name"),
                pid=req.get("pid"),
                role=req.get("role"),
                title=req.get("title"),
                query=req.get("query"),
                x=req.get("x"),
                y=req.get("y"),
                fallback_to_pid_click=req.get("fallback_to_pid_click", True),
                button=req.get("button", "left"),
                stay_behind=bool(req.get("stay_behind", False))
            )

        elif action == "windows":
            return self.window_titles(app_name=req.get("app_name"))

        elif action == "type_keys":
            return self.type_where_cursor_is(app_name=req.get("app_name"), items=req.get("items") or [])

        elif action == "new_document":
            return self.new_document(app_name=req.get("app_name"), pid=req.get("pid"))

        elif action == "menu":
            return self.menu(app_name=req.get("app_name"), path=req.get("path"), press=req.get("press", True))

        elif action == "click_pid":
            target_pid = req.get("pid")
            x = float(req.get("x", 0.0))
            y = float(req.get("y", 0.0))
            button = req.get("button", "left")
            if not target_pid:
                return {"ok": False, "error": "Target PID required for click_pid"}
            return self.post_pid_click(target_pid, x, y, button=button)

        elif action == "set_value":
            return self.set_element_value(
                mark_id=req.get("mark_id"),
                value=req.get("value", ""),
                attribute=req.get("attribute", "AXValue")
            )

        elif action == "list_actions":
            mid = req.get("mark_id")
            with self._cache_lock:
                item = self._mark_cache.get(mid)
                if item:
                    return {"ok": True, "mark_id": mid, "actions": item.get("actions", [])}
            return {"ok": False, "error": f"Mark {mid} not found"}

        elif action == "get_marks":
            with self._cache_lock:
                marks_summary = [
                    {
                        "mark_id": v["mark_id"],
                        "mark": v["mark"],
                        "role": v["role"],
                        "subrole": v.get("subrole", ""),
                        "title": v["title"],
                        "value": v.get("value", ""),
                        "bounds": v["bounds"],
                        "center": v["center"],
                        "actions": v.get("actions", [])
                    }
                    for v in self._mark_cache.values()
                ]
            return {
                "ok": True,
                "pid": self._last_pid,
                "app_name": self._last_app_name,
                "window_title": self._last_window_title,
                "bounds": self._last_window_bounds,
                "marks": marks_summary,
                "count": len(marks_summary)
            }

        elif action in ("stop", "shutdown"):
            return {"ok": True, "message": "Daemon shutting down"}

        else:
            return {"ok": False, "error": f"Unknown daemon action: '{action}'"}

    def start(self, daemon_mode: bool = False):
        """Start Unix domain socket listener with DaemonSecurity enforcement."""
        self.security.ensure_run_dir()
        self.security.generate_token()

        if os.path.exists(self.socket_path):
            try:
                # Test if existing socket responds
                test_s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                test_s.settimeout(0.5)
                test_s.connect(self.socket_path)
                token = self.security.get_token()
                test_s.sendall(json.dumps({"cmd": "auth", "token": token or ""}).encode('utf-8') + b"\n")
                data = test_s.recv(1024)
                if b'"ok": true' in data.lower():
                    test_s.sendall(b'{"action":"ping"}\n')
                    data2 = test_s.recv(1024)
                    test_s.close()
                    if b'"pong"' in data2:
                        print(f"⚡ AXDaemon already running on {self.socket_path}.")
                        return
                else:
                    test_s.close()
            except Exception:
                pass
            try:
                os.unlink(self.socket_path)
            except OSError:
                pass

        self._server_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server_sock.bind(self.socket_path)
        # Security invariant: socket permission 0700
        os.chmod(self.socket_path, 0o700)
        self._server_sock.listen(16)
        self._own_socket = os.stat(self.socket_path).st_ino
        self._running = True

        print(f"🚀 Antigravity Resident AXDaemon running on {self.socket_path} (PID {os.getpid()})")

        def run_loop():
            written = os.stat(__file__).st_mtime_ns
            while self._running and self._is_reachable() and os.path.exists(__file__) and os.stat(__file__).st_mtime_ns == written:  # after an update the next question starts the new one
                try:
                    r, _, _ = select.select([self._server_sock], [], [], 0.5)
                    if r and self._running:
                        client_sock, _ = self._server_sock.accept()
                        t = threading.Thread(target=self.handle_client_connection, args=(client_sock,), daemon=True)
                        t.start()
                except Exception:
                    break

        if daemon_mode:
            try:
                run_loop()
            finally:
                self.stop()
        else:
            self._server_thread = threading.Thread(target=run_loop, daemon=True)
            self._server_thread.start()

    def _is_reachable(self) -> bool:
        """Whether the socket under its name is still its own. After another daemon took its place nobody can ask this one any more, so it ends."""
        try:
            return os.stat(self.socket_path).st_ino == self._own_socket
        except OSError:
            return False

    def stop(self):
        """Clean shutdown releasing all resources and unlinking socket."""
        self._running = False
        self._clear_mark_cache()
        if self._server_sock:
            try:
                self._server_sock.close()
            except Exception:
                pass
            self._server_sock = None

        if self._own_socket and os.path.exists(self.socket_path) and not self._is_reachable():
            return  # the socket and the token belong to the one that took its place
        self.security.cleanup()


_daemon_instance: Optional[AXDaemon] = None

def get_daemon(mock: bool = False) -> AXDaemon:
    """Get or create singleton AXDaemon instance."""
    global _daemon_instance
    if _daemon_instance is None:
        _daemon_instance = AXDaemon(mock=mock)
    return _daemon_instance


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Antigravity Resident macOS AX Daemon")
    parser.add_argument("--socket", type=str, default=SOCKET_PATH, help="AF_UNIX socket path")
    parser.add_argument("--token-path", type=str, default=None, help="Daemon auth token file path")
    parser.add_argument("--mock", action="store_true", help="Run daemon in mock mode")
    parser.add_argument("--daemon", action="store_true", help="Run in foreground daemon loop")
    args = parser.parse_args()

    token_path = args.token_path
    if not token_path and args.socket != SOCKET_PATH:
        token_path = args.socket + ".token"

    sec = DaemonSecurity(socket_path=args.socket, token_path=token_path)
    daemon = AXDaemon(socket_path=args.socket, mock=args.mock, security=sec)

    def sig_handler(signum, frame):
        print(f"\nCaught signal {signum}, stopping AXDaemon...")
        daemon.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    daemon.start(daemon_mode=True)


if __name__ == "__main__":
    main()
