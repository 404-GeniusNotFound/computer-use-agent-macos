"""Learn by watching: the person does something once, and it is written down as plain steps.

It watches only between "watch me" and "done", and the panel says so all that time. It sees which control is under the mouse at a
click and what a field says when the person leaves it. It never records keys, and it skips password fields and private apps. The
steps become a note from the person (learned.py). Gemini follows that note next time and goes by the screen, not by positions.
"""
import ctypes
import re
import sys
import time

import learned
import private

MAX_STEPS, MAX_TEXT = 15, 60
START = re.compile(r"(?:please )?(?:watch me|look what I do|(?:let me|I(?:'ll| will| want to| can)) show you|learn from me|learn by watching(?: me)?)(?: (?:do (?:it|this|that)|how it(?:'s| is) done|how|once))?"
                   r"(?:[:,]? (?:how to |how I |to |do )?(.{4,}))?", re.I | re.S)
DONE = re.compile(r"(?:(?:ok(?:ay)?|and|so|yes|now)[, ]+)?(?:(?:I'?m |I am |we'?re |that'?s |all )?(?:done|finished|it|all)|stop (?:watching|recording|learning)|end|ready)[.! ]*", re.I)
WRITES = {"textfield", "textarea", "searchfield", "combobox"}


class Mac:
    """What macOS says about the mouse and the control under it. It needs the same permission as controlling apps."""

    def __init__(self):
        system = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        core = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        pointer, self.system, self.core = ctypes.c_void_p, system, core

        class Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]
        for library, name, back, given in (
                (system, "CGEventSourceButtonState", ctypes.c_bool, [ctypes.c_int32, ctypes.c_uint32]), (system, "CGEventCreate", pointer, [pointer]),
                (system, "CGEventGetLocation", Point, [pointer]), (system, "AXUIElementCreateSystemWide", pointer, []),
                (system, "AXUIElementCreateApplication", pointer, [ctypes.c_int32]), (system, "AXUIElementSetMessagingTimeout", ctypes.c_int32, [pointer, ctypes.c_float]),
                (system, "AXUIElementCopyElementAtPosition", ctypes.c_int32, [pointer, ctypes.c_float, ctypes.c_float, ctypes.POINTER(pointer)]),
                (system, "AXUIElementCopyAttributeValue", ctypes.c_int32, [pointer, pointer, ctypes.POINTER(pointer)]),
                (system, "AXUIElementGetPid", ctypes.c_int32, [pointer, ctypes.POINTER(ctypes.c_int32)]),
                (core, "CFRelease", None, [pointer]), (core, "CFGetTypeID", ctypes.c_ulong, [pointer]), (core, "CFStringGetTypeID", ctypes.c_ulong, []),
                (core, "CFEqual", ctypes.c_bool, [pointer, pointer]), (core, "CFURLGetTypeID", ctypes.c_ulong, []),
                (core, "CFURLGetString", pointer, [pointer]), (core, "CFRetain", pointer, [pointer]),
                (core, "CFStringCreateWithCString", pointer, [pointer, ctypes.c_char_p, ctypes.c_uint32]),
                (core, "CFStringGetLength", ctypes.c_long, [pointer]), (core, "CFStringGetCString", ctypes.c_bool, [pointer, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32])):
            function = getattr(library, name)
            function.restype, function.argtypes = back, given
        self.names, self.everything, self.clicked = {}, system.AXUIElementCreateSystemWide(), None
        system.AXUIElementSetMessagingTimeout(self.everything, 0.5)

    def copy(self, element, name):
        """An attribute, which the caller has to release, or None."""
        key = self.names.setdefault(name, self.core.CFStringCreateWithCString(None, name.encode(), 0x08000100))
        found = ctypes.c_void_p()
        return found.value if not self.system.AXUIElementCopyAttributeValue(element, key, ctypes.byref(found)) else None

    def text(self, element, name):
        value = self.copy(element, name)
        if not value:
            return ""
        try:
            if self.core.CFGetTypeID(value) == self.core.CFURLGetTypeID():
                address = self.core.CFRetain(self.core.CFURLGetString(value))
                self.core.CFRelease(value)
                value = address
            if self.core.CFGetTypeID(value) != self.core.CFStringGetTypeID():
                return ""
            room = ctypes.create_string_buffer(min(self.core.CFStringGetLength(value), 5000) * 4 + 1)
            return room.value.decode(errors="ignore") if self.core.CFStringGetCString(value, room, len(room), 0x08000100) else ""
        finally:
            self.core.CFRelease(value)

    def mouse(self):
        """(whether the button is down, x, y)"""
        event = self.system.CGEventCreate(None)
        at = self.system.CGEventGetLocation(event)
        self.core.CFRelease(event)
        return self.system.CGEventSourceButtonState(1, 0), at.x, at.y

    def about(self, element):
        """The app, the kind and the name of a control. A button without a name of its own is called after what is in or around it."""
        process = ctypes.c_int32()
        self.system.AXUIElementGetPid(element, ctypes.byref(process))
        app = self.system.AXUIElementCreateApplication(process.value)
        role, hidden = self.text(element, "AXRole").removeprefix("AX"), "Secure" in self.text(element, "AXSubrole")
        writes = role.lower() in WRITES
        label = next((text for text in (self.text(element, name) for name in ("AXTitle", "AXDescription", "AXPlaceholderValue", "AXHelp", *(() if writes or hidden else ("AXValue",))))
                      if text.strip()), "")
        found = {"app": self.text(app, "AXTitle"), "role": role, "label": label, "secret": hidden}
        self.core.CFRelease(app)
        return found

    def site(self, element):
        """The site that a control is on, as learned.py names it, or "". Nothing else of the address is kept."""
        self.core.CFRetain(element)
        for _ in range(60):
            address = self.text(element, "AXURL") if self.text(element, "AXRole") == "AXWebArea" else ""
            above = None if address else self.copy(element, "AXParent")
            self.core.CFRelease(element)
            if not above:
                return learned.place_of(address, "")
            element = above
        self.core.CFRelease(element)
        return ""

    def under(self, x, y):
        found = ctypes.c_void_p()
        if self.system.AXUIElementCopyElementAtPosition(self.everything, x, y, ctypes.byref(found)) or not found.value:
            return None
        try:
            process = ctypes.c_int32()
            if not self.system.AXUIElementGetPid(found.value, ctypes.byref(process)):
                self.clicked = process.value
            here = self.about(found.value)
            if not here["label"]:
                above = self.copy(found.value, "AXParent")
                if above:
                    there = self.about(above)
                    self.core.CFRelease(above)
                    if there["label"] and there["role"] not in ("Window", "Group", "Application", "WebArea"):
                        here = there
            return {**here, "place": self.site(found.value)}
        finally:
            self.core.CFRelease(found.value)

    def field(self):
        """The field that has the cursor: (the control, what it says), or None. The control is to be given back with let_go()."""
        element = self.copy(self.everything, "AXFocusedUIElement")
        if not element and self.clicked:  # macOS often has no answer for the whole system (-25204), but the app that was clicked last has one
            app = self.system.AXUIElementCreateApplication(self.clicked)
            self.system.AXUIElementSetMessagingTimeout(app, 0.5)
            element = self.copy(app, "AXFocusedUIElement")
            self.core.CFRelease(app)
        if not element:
            return None
        here = self.about(element)
        if here["role"].lower() not in WRITES or here["secret"]:
            self.core.CFRelease(element)
            return None
        return {**here, "element": element, "value": self.text(element, "AXValue"), "place": self.site(element)}

    def value(self, field):
        return self.text(field["element"], "AXValue")

    def same(self, one, other):
        return self.core.CFEqual(one["element"], other["element"])

    def let_go(self, field):
        self.core.CFRelease(field["element"])


def short(text):
    text = " ".join(private.mask(text).split())
    return text[:MAX_TEXT] + ("…" if len(text) > MAX_TEXT else "")


class Watch:
    """Turns what the person does into steps."""

    def __init__(self, eyes, blocked):
        self.eyes, self.blocked = eyes, blocked  # blocked(app) is True for an app that nobody may look into
        self.steps, self.places, self.writing, self.was_down, self.looked = [], [], None, False, 0.0

    def add(self, app, step, place=""):
        if (place or app) not in self.places:
            self.places.append(place or app)  # a note about a site comes back at that site, not in every page of the browser
        if not self.steps or self.steps[-1][0] != app:
            step = f"in {app}, {step}"
        if len(self.steps) < MAX_STEPS and (step.startswith("press Button ") or not (self.steps and self.steps[-1][1].endswith(step))):  # a double click is one step, but 4 and 4 is 44
            self.steps.append((app, step))

    def left(self):
        """The person has left a field: note what it says now, if they changed it."""
        field, self.writing = self.writing, None
        if field:
            now = self.eyes.value(field) or field["latest"]
            if now.strip() and now != field["value"]:
                self.add(field["app"], f'write in {short(field["label"]) or "the text"}, for example "{short(now[len(field["value"]):] if now.startswith(field["value"]) else now)}"', field.get("place"))
            self.eyes.let_go(field)

    def look(self):
        """To be called again and again, many times a second."""
        down, x, y = self.eyes.mouse()
        if down and not self.was_down:
            here = self.eyes.under(x, y)
            self.left()
            if here and here["app"] and here["app"] != "Mac Agent" and not self.blocked(here["app"]) and not here["secret"]:
                name = short(here["label"])
                if here["role"].lower() not in WRITES and name:
                    self.add(here["app"], f'press {here["role"]} "{name}"', here.get("place"))
        self.was_down = down
        if not down and time.time() - self.looked > 0.3:
            self.looked = time.time()
            field = self.eyes.field()
            if field and (field["app"] == "Mac Agent" or self.blocked(field["app"])):
                self.eyes.let_go(field)
                field = None
            if field and self.writing and self.eyes.same(field, self.writing):
                self.writing["latest"] = field["value"]
                self.eyes.let_go(field)
            elif field:
                self.left()
                self.writing = {**field, "latest": field["value"]}
            elif self.writing:
                self.left()

    def in_words(self):
        return "; ".join(f"{number}. {step}" for number, (_, step) in enumerate(self.steps, 1))


def available():
    return sys.platform == "darwin"
