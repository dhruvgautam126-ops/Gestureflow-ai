"""Small Core Graphics bridge for macOS desktop mouse control.

This module uses only system frameworks through ``ctypes`` so the Mac build
does not need a separate mouse-control package.
"""

from __future__ import annotations

import ctypes
import math


class _CGPoint(ctypes.Structure):
    _fields_ = (("x", ctypes.c_double), ("y", ctypes.c_double))


class _CGSize(ctypes.Structure):
    _fields_ = (("width", ctypes.c_double), ("height", ctypes.c_double))


class _CGRect(ctypes.Structure):
    _fields_ = (("origin", _CGPoint), ("size", _CGSize))


class MacDesktopInput:
    """Read display/cursor state and post native Quartz input events."""

    _HID_EVENT_TAP = 0
    _MOUSE_MOVED = 5
    _LEFT_DOWN = 1
    _LEFT_UP = 2
    _RIGHT_DOWN = 3
    _RIGHT_UP = 4
    _OTHER_DOWN = 25
    _OTHER_UP = 26
    _SCROLL_EVENT = 22
    _SCROLL_UNIT_LINE = 1
    _MOUSE_BUTTON_LEFT = 0
    _MOUSE_BUTTON_RIGHT = 1
    _MOUSE_BUTTON_CENTER = 2
    _MAX_DISPLAYS = 32

    def __init__(self) -> None:
        self._core_graphics = ctypes.CDLL(
            "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
        )
        self._core_foundation = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        self._application_services = ctypes.CDLL(
            "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
        )
        self._configure_functions()

    def _configure_functions(self) -> None:
        cg = self._core_graphics
        cg.CGMainDisplayID.argtypes = []
        cg.CGMainDisplayID.restype = ctypes.c_uint32
        cg.CGGetActiveDisplayList.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        cg.CGGetActiveDisplayList.restype = ctypes.c_int32
        cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
        cg.CGDisplayBounds.restype = _CGRect
        cg.CGEventCreate.argtypes = [ctypes.c_void_p]
        cg.CGEventCreate.restype = ctypes.c_void_p
        cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
        cg.CGEventGetLocation.restype = _CGPoint
        cg.CGEventCreateMouseEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            _CGPoint,
            ctypes.c_uint32,
        ]
        cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
        cg.CGEventCreateScrollWheelEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_int32,
        ]
        cg.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p
        cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        cg.CGEventPost.restype = None
        self._core_foundation.CFRelease.argtypes = [ctypes.c_void_p]
        self._core_foundation.CFRelease.restype = None
        self._application_services.AXIsProcessTrusted.argtypes = []
        self._application_services.AXIsProcessTrusted.restype = ctypes.c_bool

    def accessibility_allowed(self) -> bool:
        """Return whether macOS allows this process to control the desktop."""
        return bool(self._application_services.AXIsProcessTrusted())

    def virtual_screen(self) -> tuple[int, int, int, int]:
        """Return the union of active displays in Quartz global coordinates."""
        count = ctypes.c_uint32(self._MAX_DISPLAYS)
        displays = (ctypes.c_uint32 * self._MAX_DISPLAYS)()
        result = self._core_graphics.CGGetActiveDisplayList(
            self._MAX_DISPLAYS, displays, ctypes.byref(count)
        )
        display_ids = list(displays[: count.value]) if result == 0 else []
        if not display_ids:
            display_ids = [self._core_graphics.CGMainDisplayID()]

        bounds = [self._core_graphics.CGDisplayBounds(display_id) for display_id in display_ids]
        left = min(rect.origin.x for rect in bounds)
        top = min(rect.origin.y for rect in bounds)
        right = max(rect.origin.x + rect.size.width for rect in bounds)
        bottom = max(rect.origin.y + rect.size.height for rect in bounds)
        left_i, top_i = math.floor(left), math.floor(top)
        return (
            left_i,
            top_i,
            max(1, math.ceil(right) - left_i),
            max(1, math.ceil(bottom) - top_i),
        )

    def cursor_position(self) -> tuple[float, float] | None:
        event = self._core_graphics.CGEventCreate(None)
        if not event:
            return None
        try:
            point = self._core_graphics.CGEventGetLocation(event)
            return float(point.x), float(point.y)
        finally:
            self._core_foundation.CFRelease(event)

    def move_cursor(self, x: int, y: int) -> None:
        self._post_mouse(self._MOUSE_MOVED, x, y, self._MOUSE_BUTTON_LEFT)

    def mouse_button(self, *, down: bool, left: bool = True, middle: bool = False) -> None:
        if middle:
            event_type = self._OTHER_DOWN if down else self._OTHER_UP
            button = self._MOUSE_BUTTON_CENTER
        elif left:
            event_type = self._LEFT_DOWN if down else self._LEFT_UP
            button = self._MOUSE_BUTTON_LEFT
        else:
            event_type = self._RIGHT_DOWN if down else self._RIGHT_UP
            button = self._MOUSE_BUTTON_RIGHT
        self._post_mouse(event_type, button=button)

    def click(self, *, left: bool = True, middle: bool = False) -> None:
        self.mouse_button(down=True, left=left, middle=middle)
        self.mouse_button(down=False, left=left, middle=middle)

    def scroll(self, lines: int) -> None:
        if not lines:
            return
        event = self._core_graphics.CGEventCreateScrollWheelEvent(
            None, self._SCROLL_UNIT_LINE, 1, int(lines)
        )
        if event:
            try:
                self._core_graphics.CGEventPost(self._HID_EVENT_TAP, event)
            finally:
                self._core_foundation.CFRelease(event)

    def _post_mouse(
        self,
        event_type: int,
        x: int | None = None,
        y: int | None = None,
        button: int = _MOUSE_BUTTON_LEFT,
    ) -> None:
        if x is None or y is None:
            position = self.cursor_position()
            if position is None:
                return
            x, y = round(position[0]), round(position[1])
        event = self._core_graphics.CGEventCreateMouseEvent(
            None, event_type, _CGPoint(float(x), float(y)), button
        )
        if event:
            try:
                self._core_graphics.CGEventPost(self._HID_EVENT_TAP, event)
            finally:
                self._core_foundation.CFRelease(event)
