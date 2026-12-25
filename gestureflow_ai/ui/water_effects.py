"""Aurora Liquid Glass backdrop, frosted refraction, and luminous cursor halo."""

from __future__ import annotations

import ctypes
import math
import sys
import time
import tkinter as tk
from ctypes import wintypes

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk


class WaterBackdrop(tk.Canvas):
    """Luminous Midnight-Cyan-Teal-Violet backdrop with frosted glass refraction."""

    def __init__(self, parent, **kwargs):
        super().__init__(
            parent,
            background="#070d18",
            borderwidth=0,
            highlightthickness=0,
            **kwargs,
        )
        self._image_id = self.create_image(0, 0, anchor="nw")
        self._photo = None
        self._base_image: Image.Image | None = None
        self._frosted_image: Image.Image | None = None
        self._base_source: Image.Image | None = None
        self._frosted_source: Image.Image | None = None
        self._texture_size = (0, 0)
        self._ripples: list[tuple[float, float, float, int, int]] = []
        self._stopped = False
        self._animate_after_id = None
        self.bind("<Configure>", self._on_resize, add="+")

    def stop(self) -> None:
        self._stopped = True
        if self._animate_after_id is not None:
            try:
                self.after_cancel(self._animate_after_id)
            except tk.TclError:
                pass
            self._animate_after_id = None

    def tap(self, x: float | None = None, y: float | None = None) -> None:
        width, height = max(1, self.winfo_width()), max(1, self.winfo_height())
        ripple_x = float(width * 0.5 if x is None else x)
        ripple_y = float(height * 0.48 if y is None else y)
        outer = self.create_oval(ripple_x, ripple_y, ripple_x, ripple_y, outline="#67e8f9", width=2)
        inner = self.create_oval(ripple_x, ripple_y, ripple_x, ripple_y, outline="#6ee7b7", width=1)
        self._ripples.append(
            (ripple_x, ripple_y, time.monotonic(), outer, inner)
        )
        for old_ripple in self._ripples[:-5]:
            self.delete(old_ripple[3], old_ripple[4])
        self._ripples = self._ripples[-5:]
        if self._animate_after_id is None and not self._stopped:
            self._animate_after_id = self.after(20, self._animate)

    def render_glass_card(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        *,
        radius: int = 22,
        tint_rgb: tuple[int, int, int] = (16, 46, 82),
        tint_alpha: float = 0.28,
        sheen_alpha: float = 0.24,
    ) -> tuple[ImageTk.PhotoImage | None, str]:
        """Slice frosted backdrop at (x, y, width, height) into a crystal-clear glass panel."""
        if (
            self._base_image is None
            or self._frosted_image is None
            or width < 4
            or height < 4
        ):
            return None, "#143154"

        bw, bh = self._base_image.size
        x1 = max(0, min(bw - 1, int(x)))
        y1 = max(0, min(bh - 1, int(y)))
        x2 = max(x1 + 1, min(bw, int(x) + int(width)))
        y2 = max(y1 + 1, min(bh, int(y) + int(height)))

        base_patch = self._base_image.crop((x1, y1, x2, y2)).resize(
            (width, height), Image.Resampling.BILINEAR
        ).convert("RGBA")
        frosted_patch = self._frosted_image.crop((x1, y1, x2, y2)).resize(
            (width, height), Image.Resampling.BILINEAR
        ).convert("RGBA")

        frosted_arr = np.asarray(frosted_patch, dtype=np.float32)
        tint = np.asarray([tint_rgb[0], tint_rgb[1], tint_rgb[2], 255.0], dtype=np.float32)
        blended = frosted_arr * (1.0 - tint_alpha) + tint * tint_alpha

        yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
        xx = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :, None]
        top_sheen = np.exp(-((yy / 0.24) ** 2)) * (0.78 + 0.22 * (1.0 - xx))
        diagonal_glint = np.exp(-(((xx * 0.72 + yy * 0.95 - 0.36) / 0.20) ** 2)) * 0.34
        bottom_bounce = np.exp(-(((1.0 - yy) / 0.16) ** 2)) * 0.32
        highlight = (top_sheen + diagonal_glint + bottom_bounce) * sheen_alpha * 255.0
        blended[..., :3] = np.clip(blended[..., :3] + highlight, 0, 255)
        blended[..., 3] = 255.0
        glass_fill = Image.fromarray(blended.astype(np.uint8), mode="RGBA")

        cy, cx = height // 2, width // 2
        center_rgb = blended[cy, cx, :3].astype(np.uint8)
        center_hex = "#%02x%02x%02x" % (
            int(center_rgb[0]),
            int(center_rgb[1]),
            int(center_rgb[2]),
        )

        r = min(radius, max(4, min(width, height) // 4))
        sw, sh = max(4, width // 2), max(4, height // 2)
        sr = max(2, r // 2)
        shadow_small = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        ImageDraw.Draw(shadow_small).rounded_rectangle(
            (1, 2, max(2, sw - 1), max(3, sh - 1)),
            radius=sr,
            fill=(2, 8, 20, 108),
        )
        shadow_layer = shadow_small.filter(ImageFilter.GaussianBlur(radius=2)).resize(
            (width, height), Image.Resampling.BILINEAR
        )
        composed = Image.alpha_composite(base_patch, shadow_layer)

        mask = Image.new("L", (width, height), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.rounded_rectangle(
            (1, 1, max(2, width - 2), max(2, height - 2)),
            radius=r,
            fill=255,
        )
        glass_card = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        glass_card.paste(glass_fill, (0, 0), mask)
        composed = Image.alpha_composite(composed, glass_card)

        rim_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        rim_draw = ImageDraw.Draw(rim_layer)
        rim_draw.rounded_rectangle(
            (1, 1, max(2, width - 2), max(2, height - 2)),
            radius=r,
            outline=(140, 238, 255, 178),
            width=1,
        )
        rim_draw.rounded_rectangle(
            (2, 2, max(3, width - 3), max(3, height - 3)),
            radius=max(2, r - 1),
            outline=(224, 252, 255, 86),
            width=1,
        )
        rim_draw.line(
            (r + 6, 2, max(r + 8, width - r - 6), 2),
            fill=(238, 254, 255, 225),
            width=2,
        )
        composed = Image.alpha_composite(composed, rim_layer)
        return ImageTk.PhotoImage(composed.convert("RGB"), master=self), center_hex

    def _ensure_gradient_sources(self) -> tuple[Image.Image, Image.Image]:
        if self._base_source is not None and self._frosted_source is not None:
            return self._base_source, self._frosted_source
        texture_width, texture_height = 420, 260
        yy, xx = np.mgrid[0:1:complex(texture_height), 0:1:complex(texture_width)]
        stops = np.asarray(
            [
                (7, 17, 34),
                (10, 32, 62),
                (12, 48, 84),
                (9, 24, 52),
            ],
            dtype=np.float32,
        )
        segment = yy * (len(stops) - 1)
        low = np.floor(segment).astype(np.int32).clip(0, len(stops) - 2)
        mix = (segment - low)[..., None]
        color = stops[low] * (1.0 - mix) + stops[low + 1] * mix
        sky_glow = np.exp(-(((xx - 0.16) / 0.42) ** 2 + ((yy - 0.14) / 0.44) ** 2))
        mint_glow = np.exp(-(((xx - 0.56) / 0.36) ** 2 + ((yy - 0.50) / 0.40) ** 2))
        violet_glow = np.exp(-(((xx - 0.86) / 0.44) ** 2 + ((yy - 0.85) / 0.50) ** 2))
        caustic_ribbon = np.exp(-(((yy - 0.34 - 0.24 * xx) / 0.14) ** 2))
        color += np.asarray((18, 92, 138), dtype=np.float32) * sky_glow[..., None]
        color += np.asarray((14, 78, 82), dtype=np.float32) * mint_glow[..., None]
        color += np.asarray((44, 36, 114), dtype=np.float32) * violet_glow[..., None]
        color += np.asarray((14, 62, 96), dtype=np.float32) * caustic_ribbon[..., None]
        pixels = np.clip(color, 0, 255).astype(np.uint8)

        base_small = Image.fromarray(pixels, mode="RGB")
        frosted_small = base_small.filter(ImageFilter.GaussianBlur(radius=12))
        frosted_arr = np.clip(
            np.asarray(frosted_small, dtype=np.float32) * 1.18 + 18.0, 0, 255
        ).astype(np.uint8)
        self._base_source = base_small
        self._frosted_source = Image.fromarray(frosted_arr, mode="RGB")
        return self._base_source, self._frosted_source

    def _on_resize(self, _event=None) -> None:
        width, height = self.winfo_width(), self.winfo_height()
        if width < 2 or height < 2:
            return
        if (width, height) == self._texture_size and self._base_image is not None:
            return
        self._texture_size = (width, height)
        base_small, frosted_small = self._ensure_gradient_sources()
        water_image = base_small.resize((width, height), Image.Resampling.BILINEAR)
        self._base_image = water_image
        self._frosted_image = frosted_small.resize((width, height), Image.Resampling.BILINEAR)
        self._photo = ImageTk.PhotoImage(water_image, master=self)
        self.itemconfigure(self._image_id, image=self._photo)

    def _animate(self) -> None:
        self._animate_after_id = None
        if self._stopped or not self._ripples:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        now = time.monotonic()
        active = []
        for x, y, started, outer, inner in self._ripples:
            age = now - started
            if age >= 0.9:
                self.delete(outer, inner)
                continue
            active.append((x, y, started, outer, inner))
            radius = 14 + age * 165
            fade = max(0.0, 1.0 - age)
            color = "#%02x%02x%02x" % (
                int(36 + 75 * fade),
                int(175 + 75 * fade),
                int(210 + 45 * fade),
            )
            outer_radius = radius
            inner_radius = radius * 0.66
            self.coords(outer, x - outer_radius, y - outer_radius * 0.34,
                        x + outer_radius, y + outer_radius * 0.34)
            self.itemconfigure(outer, outline=color)
            self.coords(inner, x - inner_radius, y - inner_radius * 0.34,
                        x + inner_radius, y + inner_radius * 0.34)
            self.itemconfigure(inner, outline="#%02x%02x%02x" % (
                int(52 + 65 * fade), int(200 + 50 * fade), int(165 + 45 * fade)
            ))
        self._ripples = active
        if self._ripples and not self._stopped:
            self._animate_after_id = self.after(28, self._animate)


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


class _SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", _BITMAPINFOHEADER),
        ("bmiColors", wintypes.DWORD * 3),
    ]


_OVERLAY_WIN32_APIS = None
_LAYERED_WIN32_APIS = None


def _overlay_win32_apis():
    """Return cached Win32 functions for click-through transparent overlay windows."""
    global _OVERLAY_WIN32_APIS
    if _OVERLAY_WIN32_APIS is not None:
        return _OVERLAY_WIN32_APIS
    user32 = ctypes.windll.user32
    get_long = user32.GetWindowLongW
    get_long.argtypes = [wintypes.HWND, ctypes.c_int]
    get_long.restype = ctypes.c_long
    set_long = user32.SetWindowLongW
    set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    set_long.restype = ctypes.c_long
    get_cursor = user32.GetCursorPos
    get_cursor.argtypes = [ctypes.POINTER(wintypes.POINT)]
    get_cursor.restype = wintypes.BOOL
    set_pos = user32.SetWindowPos
    set_pos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    set_pos.restype = wintypes.BOOL
    sys_param = user32.SystemParametersInfoW
    sys_param.argtypes = [
        wintypes.UINT,
        wintypes.UINT,
        ctypes.c_void_p,
        wintypes.UINT,
    ]
    sys_param.restype = wintypes.BOOL
    _OVERLAY_WIN32_APIS = (get_long, set_long, get_cursor, set_pos, sys_param)
    return _OVERLAY_WIN32_APIS


def _layered_win32_apis():
    """Return cached Win32/GDI32 functions for native per-pixel alpha display windows."""
    global _LAYERED_WIN32_APIS
    if _LAYERED_WIN32_APIS is not None:
        return _LAYERED_WIN32_APIS
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    user32.UpdateLayeredWindow.argtypes = [
        wintypes.HWND,
        wintypes.HDC,
        ctypes.POINTER(wintypes.POINT),
        ctypes.POINTER(_SIZE),
        wintypes.HDC,
        ctypes.POINTER(wintypes.POINT),
        wintypes.COLORREF,
        ctypes.POINTER(_BLENDFUNCTION),
        wintypes.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wintypes.BOOL
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.restype = wintypes.BOOL
    gdi32.CreateDIBSection.argtypes = [
        wintypes.HDC,
        ctypes.POINTER(_BITMAPINFO),
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_void_p),
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteObject.restype = wintypes.BOOL
    _LAYERED_WIN32_APIS = (user32, gdi32)
    return _LAYERED_WIN32_APIS


def _caption_fonts():
    for bold_name in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            f_pri = ImageFont.truetype(bold_name, 14)
            break
        except OSError:
            f_pri = None
    for reg_name in ("segoeui.ttf", "arial.ttf"):
        try:
            f_sec = ImageFont.truetype(reg_name, 11)
            break
        except OSError:
            f_sec = None
    default_f = ImageFont.load_default()
    return f_pri or default_f, f_sec or default_f


def _apply_click_through_window(window: tk.Toplevel) -> None:
    if sys.platform != "win32":
        return
    try:
        get_long, set_long, _, _, _ = _overlay_win32_apis()
        hwnd = wintypes.HWND(window.winfo_id())
        style = get_long(hwnd, -20)
        style |= 0x00000020 | 0x00000080 | 0x00080000 | 0x08000000
        set_long(hwnd, -20, style)
    except Exception:
        pass


def has_hardware_mouse() -> bool:
    """Return True when the OS reports an attached mouse or pointing device."""
    if sys.platform == "win32":
        try:
            # SM_MOUSEPRESENT = 19 -> non-zero when any mouse/trackpad is present.
            return bool(ctypes.windll.user32.GetSystemMetrics(19))
        except Exception:
            return True
    return True


class WaterCursorOverlay:
    """AUX-port sized pure white circular dot cursor (22px) shown only when no hardware mouse is present."""

    KEY = "#ff00fe"
    SIZE = 58
    DOT_DIAMETER = 22
    SUPERSAMPLE = 4
    MODE_COLORS = {
        "pointing": ("#ffffff", "#ffffff"),
        "pinch": ("#ffffff", "#f1f5f9"),
        "scroll": ("#ffffff", "#e2e8f0"),
        "switch": ("#ffffff", "#e2e8f0"),
        "locked": ("#cbd5e1", "#94a3b8"),
        "idle": ("#ffffff", "#e2e8f0"),
    }

    @classmethod
    def _win32(cls):
        return _overlay_win32_apis()[:4]

    def __init__(
        self,
        parent,
        *,
        only_when_no_mouse: bool = True,
        mouse_present_fn=None,
    ):
        self.parent = parent
        self.only_when_no_mouse = bool(only_when_no_mouse)
        self._mouse_present_check = mouse_present_fn or has_hardware_mouse
        self.active = False
        self.pressed = False
        self.mode = "idle"
        self._ripples: list[float] = []
        self._last_cursor: tuple[int, int, float] | None = None
        self._last_drawn_state: tuple | None = None
        self._speed = 0.0
        self._tick_after_id = None
        self._native_hwnd: int = 0
        self._window = None
        self._canvas = None

        if sys.platform == "win32":
            try:
                user32, _gdi32 = _layered_win32_apis()
                ex_style = (
                    0x00080000  # WS_EX_LAYERED
                    | 0x00000020  # WS_EX_TRANSPARENT (click-through)
                    | 0x00000008  # WS_EX_TOPMOST
                    | 0x00000080  # WS_EX_TOOLWINDOW
                    | 0x08000000  # WS_EX_NOACTIVATE
                )
                hwnd = user32.CreateWindowExW(
                    ex_style,
                    "STATIC",
                    "GestureFlowCursorDot",
                    0x80000000,  # WS_POPUP
                    0,
                    0,
                    self.SIZE,
                    self.SIZE,
                    None,
                    None,
                    None,
                    None,
                )
                self._native_hwnd = int(hwnd or 0)
            except Exception:
                self._native_hwnd = 0

        if not self._native_hwnd:
            self._window = tk.Toplevel(parent)
            self._window.overrideredirect(True)
            self._window.configure(bg=self.KEY)
            self._window.attributes("-topmost", True)
            try:
                self._window.attributes("-transparentcolor", self.KEY)
            except tk.TclError:
                pass
            self._window.geometry(f"{self.SIZE}x{self.SIZE}+0+0")
            self._canvas = tk.Canvas(
                self._window,
                width=self.SIZE,
                height=self.SIZE,
                bg=self.KEY,
                borderwidth=0,
                highlightthickness=0,
            )
            self._canvas.pack()
            self._dot_item = self._canvas.create_oval(
                0, 0, 0, 0, fill="#ffffff", outline="#0f172a", width=2
            )
            self._ripple_items = [
                self._canvas.create_oval(0, 0, 0, 0, outline="#ffffff", width=2, state="hidden")
                for _ in range(4)
            ]
            self._window.withdraw()
            self._apply_click_through()

    def should_display(self) -> bool:
        """Display white dot only when no physical mouse is connected (or gating disabled)."""
        if not self.only_when_no_mouse:
            return True
        try:
            return not bool(self._mouse_present_check())
        except Exception:
            return False

    def set_mode(self, mode: str) -> None:
        normalized = str(mode or "idle").lower()
        if normalized in self.MODE_COLORS:
            self.mode = normalized

    def set_active(self, active: bool) -> None:
        if sys.platform != "win32":
            return
        active = bool(active) and self.should_display()
        if self.active == active:
            return
        self.active = active
        if self.active:
            if self._native_hwnd:
                try:
                    user32, _ = _layered_win32_apis()
                    user32.ShowWindow(wintypes.HWND(self._native_hwnd), 8)  # SW_SHOWNA
                except Exception:
                    pass
            elif self._window is not None:
                self._apply_click_through()
                self._window.deiconify()
                self._apply_click_through()
            self._last_drawn_state = None
            self._tick()
        else:
            if self._tick_after_id is not None:
                try:
                    self.parent.after_cancel(self._tick_after_id)
                except tk.TclError:
                    pass
                self._tick_after_id = None
            self._last_cursor = None
            if self._native_hwnd:
                try:
                    user32, _ = _layered_win32_apis()
                    user32.ShowWindow(wintypes.HWND(self._native_hwnd), 0)  # SW_HIDE
                except Exception:
                    pass
            elif self._window is not None:
                self._window.withdraw()

    def set_pressed(self, pressed: bool) -> None:
        self.pressed = bool(pressed)

    def splash(self, _screen_point=None) -> None:
        if not self.should_display():
            self._ripples.clear()
            return
        self._ripples.append(time.monotonic())
        self._ripples = self._ripples[-4:]

    def destroy(self) -> None:
        try:
            if self._tick_after_id is not None:
                self.parent.after_cancel(self._tick_after_id)
                self._tick_after_id = None
        except tk.TclError:
            pass
        if self._native_hwnd:
            try:
                user32, _ = _layered_win32_apis()
                user32.DestroyWindow(wintypes.HWND(self._native_hwnd))
            except Exception:
                pass
            self._native_hwnd = 0
        if self._window is not None:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None

    def _apply_click_through(self) -> None:
        if sys.platform != "win32" or self._window is None:
            return
        try:
            get_long, set_long, _, _ = self._win32()
            hwnd = wintypes.HWND(self._window.winfo_id())
            style = get_long(hwnd, -20)
            style |= 0x00000020 | 0x00000080 | 0x00080000 | 0x08000000
            set_long(hwnd, -20, style)
        except Exception:
            pass

    def _render_dot_rgba(self, now: float) -> Image.Image:
        """Render an anti-aliased 22px AUX-port style pure white circular dot."""
        ss = self.SUPERSAMPLE
        sz = self.SIZE
        s4 = sz * ss
        img = Image.new("RGBA", (s4, s4), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        c4 = s4 // 2

        effective_mode = "pinch" if self.pressed else self.mode
        base_d = 16.0 if self.pressed else (18.0 if effective_mode == "locked" else float(self.DOT_DIAMETER))
        r4 = int(round((base_d / 2.0) * ss))
        dot_alpha = 175 if effective_mode == "locked" else 252

        # Expanding subtle click ripples
        alive: list[float] = []
        for started in self._ripples:
            age = now - started
            if age < 0.55:
                alive.append(started)
                prog = age / 0.55
                rip_r4 = r4 + int(round(prog * 15 * ss))
                rip_alpha = max(0, int(round((1.0 - prog) * 185)))
                if rip_alpha > 0:
                    draw.ellipse(
                        (c4 - rip_r4, c4 - rip_r4, c4 + rip_r4, c4 + rip_r4),
                        outline=(255, 255, 255, rip_alpha),
                        width=max(2, int(round(1.6 * ss))),
                    )
        self._ripples = alive

        # Crisp dark contrast halo + pure solid white circular dot
        rim4 = r4 + ss
        draw.ellipse((c4 - rim4, c4 - rim4, c4 + rim4, c4 + rim4), fill=(10, 15, 28, 195))
        draw.ellipse((c4 - r4, c4 - r4, c4 + r4, c4 + r4), fill=(255, 255, 255, dot_alpha))

        resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
        return img.resize((sz, sz), resample=resample)

    def _blit_native(self, img: Image.Image, pos_x: int, pos_y: int) -> None:
        if not self._native_hwnd:
            return
        try:
            user32, gdi32 = _layered_win32_apis()
            w, h = img.size
            rgba = np.asarray(img, dtype=np.uint8).copy()
            alpha = rgba[..., 3:4].astype(np.float32) / 255.0
            bgra = np.empty((h, w, 4), dtype=np.uint8)
            bgra[..., 0] = np.clip(rgba[..., 2] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 1] = np.clip(rgba[..., 1] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 2] = np.clip(rgba[..., 0] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 3] = rgba[..., 3]

            screen_dc = user32.GetDC(None)
            mem_dc = gdi32.CreateCompatibleDC(screen_dc)
            bmi = _BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0

            bits_ptr = ctypes.c_void_p()
            h_bmp = None
            old_bmp = None
            try:
                h_bmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0)
                if not h_bmp or not bits_ptr.value:
                    return
                old_bmp = gdi32.SelectObject(mem_dc, h_bmp)
                ctypes.memmove(bits_ptr, bgra.ctypes.data, bgra.nbytes)

                pt_dst = wintypes.POINT(pos_x, pos_y)
                pt_src = wintypes.POINT(0, 0)
                sz = _SIZE(w, h)
                blend = _BLENDFUNCTION(0, 0, 255, 1)
                user32.UpdateLayeredWindow(
                    wintypes.HWND(self._native_hwnd),
                    screen_dc,
                    ctypes.byref(pt_dst),
                    ctypes.byref(sz),
                    mem_dc,
                    ctypes.byref(pt_src),
                    0,
                    ctypes.byref(blend),
                    0x00000002,
                )
            finally:
                if old_bmp:
                    gdi32.SelectObject(mem_dc, old_bmp)
                if h_bmp:
                    gdi32.DeleteObject(h_bmp)
                gdi32.DeleteDC(mem_dc)
                user32.ReleaseDC(None, screen_dc)
        except Exception:
            pass

    def _tick(self) -> None:
        if not self.active:
            self._tick_after_id = None
            return
        self._tick_after_id = None
        try:
            _, _, get_cursor_pos, set_window_pos = self._win32()
            point = wintypes.POINT()
            get_cursor_pos(ctypes.byref(point))
            now = time.monotonic()
            moved = True
            if self._last_cursor is not None:
                old_x, old_y, old_time = self._last_cursor
                dt = max(0.008, now - old_time)
                dx, dy = point.x - old_x, point.y - old_y
                moved = (dx != 0 or dy != 0)
                measured = min(1.0, math.hypot(dx, dy) / (dt * 1700.0))
                self._speed = self._speed * 0.70 + measured * 0.30
            self._last_cursor = (point.x, point.y, now)
            pos_x = point.x - self.SIZE // 2
            pos_y = point.y - self.SIZE // 2

            if self._native_hwnd:
                effective_mode = "pinch" if self.pressed else self.mode
                ripple_count = len(self._ripples)
                state_key = (effective_mode, self.pressed, ripple_count > 0)
                if ripple_count > 0 or state_key != self._last_drawn_state:
                    self._last_drawn_state = state_key
                    img = self._render_dot_rgba(now)
                    self._blit_native(img, pos_x, pos_y)
                elif moved:
                    set_window_pos(
                        wintypes.HWND(self._native_hwnd),
                        wintypes.HWND(-1),
                        pos_x,
                        pos_y,
                        self.SIZE,
                        self.SIZE,
                        0x0010 | 0x0001,
                    )
                if moved or self._last_drawn_state is None:
                    set_window_pos(
                        wintypes.HWND(self._native_hwnd),
                        wintypes.HWND(-1),
                        pos_x,
                        pos_y,
                        self.SIZE,
                        self.SIZE,
                        0x0010 | 0x0040,
                    )
            else:
                if moved or self._last_drawn_state is None:
                    child_hwnd = wintypes.HWND(self._window.winfo_id())
                    hwnd = wintypes.HWND(ctypes.windll.user32.GetParent(child_hwnd) or child_hwnd)
                    set_window_pos(
                        hwnd,
                        wintypes.HWND(-1),
                        pos_x,
                        pos_y,
                        self.SIZE,
                        self.SIZE,
                        0x0010 | 0x0040,
                    )
                self._draw(now)
        except Exception:
            pass
        if self.active and self._tick_after_id is None:
            self._tick_after_id = self.parent.after(16, self._tick)

    def _draw(self, now: float | None = None) -> None:
        if self._canvas is None:
            return
        now = now or time.monotonic()
        canvas = self._canvas
        center = self.SIZE / 2
        effective_mode = "pinch" if self.pressed else self.mode
        base_r = 8.0 if self.pressed else (9.0 if effective_mode == "locked" else self.DOT_DIAMETER / 2.0)
        state_key = (effective_mode, self.pressed)
        if state_key != self._last_drawn_state:
            self._last_drawn_state = state_key
            canvas.coords(
                self._dot_item,
                center - base_r,
                center - base_r,
                center + base_r,
                center + base_r,
            )
            fill_col = "#cbd5e1" if effective_mode == "locked" else "#ffffff"
            canvas.itemconfigure(self._dot_item, fill=fill_col, outline="#0f172a")

        alive = []
        for index, started in enumerate(self._ripples):
            age = now - started
            item = self._ripple_items[index]
            if age >= 0.55:
                canvas.itemconfigure(item, state="hidden")
                continue
            alive.append(started)
            r = base_r + (age / 0.55) * 14
            canvas.coords(item, center - r, center - r, center + r, center + r)
            canvas.itemconfigure(item, outline="#ffffff", state="normal")
        self._ripples = alive


class GestureCaptionOverlay:
    """Native display-top bottom-center glass pill showing live & picked gestures."""

    WIDTH = 492
    HEIGHT = 60

    def __init__(self, parent) -> None:
        self.parent = parent
        self.visible = False
        self._last_render_key: tuple | None = None
        self._positioned_work_area: tuple[int, int, int, int] | None = None
        self._geometry_str = f"{self.WIDTH}x{self.HEIGHT}+0+0"
        self._last_primary = ""
        self._last_secondary = ""
        self._last_topmost_at = 0.0
        self._flow_step = 0
        self._native_hwnd: int = 0
        self._window = None
        self._canvas = None

        if sys.platform == "win32":
            try:
                user32, _gdi32 = _layered_win32_apis()
                ex_style = (
                    0x00080000  # WS_EX_LAYERED
                    | 0x00000020  # WS_EX_TRANSPARENT (click-through)
                    | 0x00000008  # WS_EX_TOPMOST
                    | 0x00000080  # WS_EX_TOOLWINDOW (no taskbar icon)
                    | 0x08000000  # WS_EX_NOACTIVATE
                )
                hwnd = user32.CreateWindowExW(
                    ex_style,
                    "STATIC",
                    "GestureFlowCaption",
                    0x80000000,  # WS_POPUP (hidden until camera/AI starts)
                    0,
                    0,
                    self.WIDTH,
                    self.HEIGHT,
                    None,  # Detached from Tk root minimize ownership
                    None,
                    None,
                    None,
                )
                self._native_hwnd = int(hwnd or 0)
            except Exception:
                self._native_hwnd = 0

        if not self._native_hwnd:
            self._window = tk.Toplevel(parent)
            self._window.overrideredirect(True)
            self._window.configure(bg="#0b1628")
            self._window.attributes("-topmost", True)
            self._canvas = tk.Canvas(
                self._window,
                width=self.WIDTH,
                height=self.HEIGHT,
                bg="#0b1628",
                highlightthickness=0,
            )
            self._canvas.pack(fill="both", expand=True)
            self._photo = None
            self._window.withdraw()

        self._fonts = _caption_fonts()
        self._position_bottom_center()

    def _work_area(self) -> tuple[int, int, int, int]:
        if sys.platform == "win32":
            try:
                rect = wintypes.RECT()
                _, _, _, _, sys_param = _overlay_win32_apis()
                if sys_param(48, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
                    return (
                        int(rect.left),
                        int(rect.top),
                        int(rect.right),
                        int(rect.bottom),
                    )
            except Exception:
                pass
        screen_w = max(800, int(self.parent.winfo_screenwidth()))
        screen_h = max(600, int(self.parent.winfo_screenheight()))
        return (0, 0, screen_w, max(120, screen_h - 48))

    def _position_bottom_center(self) -> tuple[int, int]:
        left, top, right, bottom = self._work_area()
        pos_x = left + max(8, (right - left - self.WIDTH) // 2)
        pos_y = max(top + 8, bottom - self.HEIGHT - 12)
        self._geometry_str = f"{self.WIDTH}x{self.HEIGHT}+{pos_x}+{pos_y}"
        if (left, top, right, bottom) != self._positioned_work_area:
            self._positioned_work_area = (left, top, right, bottom)
            if self._native_hwnd:
                try:
                    _, _, _, set_pos, _ = _overlay_win32_apis()
                    set_pos(
                        wintypes.HWND(self._native_hwnd),
                        wintypes.HWND(-1),
                        pos_x,
                        pos_y,
                        self.WIDTH,
                        self.HEIGHT,
                        0x0010 | 0x0001,  # SWP_NOACTIVATE | SWP_NOSIZE
                    )
                except Exception:
                    pass
            elif self._window is not None:
                try:
                    self._window.geometry(self._geometry_str)
                except tk.TclError:
                    pass
        return pos_x, pos_y

    def _render_capsule_rgba(
        self,
        primary: str,
        secondary: str,
        border_rgb: tuple[int, int, int],
        dot_rgb: tuple[int, int, int],
        picked_fresh: bool,
        flow_phase: int,
    ) -> Image.Image:
        w, h = self.WIDTH, self.HEIGHT
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Soft outer drop shadow + frosted dark navy capsule
        draw.rounded_rectangle((3, 5, w - 3, h - 1), radius=24, fill=(2, 8, 18, 125))
        draw.rounded_rectangle(
            (4, 2, w - 4, h - 5),
            radius=23,
            fill=(9, 20, 39, 232),
            outline=(*border_rgb, 235),
            width=2,
        )
        # Inner top glass highlight
        draw.line((26, 4, w - 26, 4), fill=(195, 245, 255, 75), width=1)

        # Flowing accent bar along lower rim so state transitions feel alive
        track_x1, track_x2 = 34, w - 34
        span = max(40, track_x2 - track_x1)
        pulse_w = 56 if picked_fresh else 34
        offset = (flow_phase * 9) % max(1, span - pulse_w)
        draw.line((track_x1, h - 7, track_x2, h - 7), fill=(30, 58, 95, 110), width=2)
        draw.line(
            (track_x1 + offset, h - 7, track_x1 + offset + pulse_w, h - 7),
            fill=(*dot_rgb, 235),
            width=2,
        )

        # Luminous status orb
        cx, cy = 26, h // 2 - 2
        draw.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=(*dot_rgb, 60))
        draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=(*dot_rgb, 255))

        f_pri, f_sec = self._fonts
        text_cx = w // 2 + 10
        draw.text((text_cx, 18), primary[:56], font=f_pri, fill=(244, 248, 255, 255), anchor="mm")
        sec_color = (209, 226, 246, 245) if picked_fresh else (148, 168, 194, 235)
        draw.text((text_cx, 38), secondary[:66], font=f_sec, fill=sec_color, anchor="mm")
        return img

    def _blit_native(self, img: Image.Image, pos_x: int, pos_y: int) -> None:
        if not self._native_hwnd:
            return
        try:
            user32, gdi32 = _layered_win32_apis()
            w, h = img.size
            rgba = np.asarray(img, dtype=np.uint8).copy()
            # Premultiply BGR channels by alpha for UpdateLayeredWindow (AC_SRC_ALPHA)
            alpha = rgba[..., 3:4].astype(np.float32) / 255.0
            bgra = np.empty((h, w, 4), dtype=np.uint8)
            bgra[..., 0] = np.clip(rgba[..., 2] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 1] = np.clip(rgba[..., 1] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 2] = np.clip(rgba[..., 0] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 3] = rgba[..., 3]

            screen_dc = user32.GetDC(None)
            mem_dc = gdi32.CreateCompatibleDC(screen_dc)
            bmi = _BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h  # Top-down DIB
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0  # BI_RGB

            bits_ptr = ctypes.c_void_p()
            h_bmp = None
            old_bmp = None
            try:
                h_bmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0)
                if not h_bmp or not bits_ptr.value:
                    return
                old_bmp = gdi32.SelectObject(mem_dc, h_bmp)
                ctypes.memmove(bits_ptr, bgra.ctypes.data, bgra.nbytes)

                pt_dst = wintypes.POINT(pos_x, pos_y)
                pt_src = wintypes.POINT(0, 0)
                sz = _SIZE(w, h)
                blend = _BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, AC_SRC_ALPHA
                user32.UpdateLayeredWindow(
                    wintypes.HWND(self._native_hwnd),
                    screen_dc,
                    ctypes.byref(pt_dst),
                    ctypes.byref(sz),
                    mem_dc,
                    ctypes.byref(pt_src),
                    0,
                    ctypes.byref(blend),
                    0x00000002,  # ULW_ALPHA
                )
            finally:
                if old_bmp:
                    gdi32.SelectObject(mem_dc, old_bmp)
                if h_bmp:
                    gdi32.DeleteObject(h_bmp)
                gdi32.DeleteDC(mem_dc)
                user32.ReleaseDC(None, screen_dc)
        except Exception:
            pass

    def update_caption(
        self,
        *,
        live_gesture: str,
        live_action: str,
        picked_gesture: str = "",
        picked_action: str = "",
        picked_fresh: bool = False,
        visible: bool = True,
    ) -> None:
        if not visible:
            if self.visible:
                self.visible = False
                self._last_render_key = None
                if self._native_hwnd:
                    try:
                        user32, _ = _layered_win32_apis()
                        user32.ShowWindow(wintypes.HWND(self._native_hwnd), 0)  # SW_HIDE
                    except Exception:
                        pass
                elif self._window is not None:
                    try:
                        self._window.withdraw()
                    except tk.TclError:
                        pass
            return

        if picked_fresh and picked_gesture:
            dot_rgb = (251, 191, 36) if picked_gesture == "PEACE" else (52, 211, 153)
            border_rgb = dot_rgb
            primary = f"PICKED: {picked_gesture}  ·  {picked_action}"
            if live_gesture and live_gesture not in ("UNKNOWN", picked_gesture):
                secondary = f"Live now: {live_gesture} ({live_action})"
            else:
                secondary = f"Active: {live_gesture}" if live_gesture and live_gesture != "UNKNOWN" else "Ready for next gesture"
        elif live_gesture and live_gesture != "UNKNOWN":
            dot_rgb = (34, 211, 238) if live_gesture == "APP SWITCH" else (
                (100, 116, 139) if live_gesture == "CLOSED FIST" else (56, 189, 248)
            )
            border_rgb = dot_rgb
            primary = f"NOW: {live_gesture}  ·  {live_action}"
            secondary = (
                f"Last picked: {picked_gesture} ({picked_action})"
                if picked_gesture
                else "Show one hand clearly"
            )
        else:
            dot_rgb = (100, 116, 139)
            border_rgb = (40, 82, 132)
            primary = "READY  ·  Show one hand cleanly"
            secondary = (
                f"Last picked: {picked_gesture} ({picked_action})"
                if picked_gesture
                else "Bottom captions stay on top of all windows"
            )

        self._last_primary = primary
        self._last_secondary = secondary
        now = time.monotonic()
        flow_bucket = int(now * 10) % 24
        pos_x, pos_y = self._position_bottom_center()
        render_key = (primary, secondary, dot_rgb, border_rgb, flow_bucket, pos_x, pos_y)

        if render_key != self._last_render_key or not self.visible:
            self._last_render_key = render_key
            if self._native_hwnd:
                img = self._render_capsule_rgba(
                    primary, secondary, border_rgb, dot_rgb, picked_fresh, flow_bucket
                )
                self._blit_native(img, pos_x, pos_y)
            elif self._window is not None and self._canvas is not None:
                try:
                    img = self._render_capsule_rgba(
                        primary, secondary, border_rgb, dot_rgb, picked_fresh, flow_bucket
                    )
                    self._photo = ImageTk.PhotoImage(img, master=self._window)
                    self._canvas.delete("all")
                    self._canvas.create_image(0, 0, anchor="nw", image=self._photo)
                except tk.TclError:
                    pass

        if not self.visible or (now - self._last_topmost_at) >= 0.45:
            was_visible = self.visible
            self.visible = True
            self._last_topmost_at = now
            if self._native_hwnd:
                try:
                    user32, _ = _layered_win32_apis()
                    _, _, _, set_pos, _ = _overlay_win32_apis()
                    if not was_visible:
                        user32.ShowWindow(wintypes.HWND(self._native_hwnd), 8)  # SW_SHOWNA
                    set_pos(
                        wintypes.HWND(self._native_hwnd),
                        wintypes.HWND(-1),
                        pos_x,
                        pos_y,
                        self.WIDTH,
                        self.HEIGHT,
                        0x0010 | 0x0040,  # SWP_NOACTIVATE | SWP_SHOWWINDOW
                    )
                except Exception:
                    pass
            elif self._window is not None and not was_visible:
                try:
                    self._window.deiconify()
                    self._window.lift()
                except tk.TclError:
                    pass

    def destroy(self) -> None:
        self.visible = False
        if self._native_hwnd:
            try:
                user32, _ = _layered_win32_apis()
                user32.DestroyWindow(wintypes.HWND(self._native_hwnd))
            except Exception:
                pass
            self._native_hwnd = 0
        if self._window is not None:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None


class WisprWaveformOverlay:
    """Floating seamless black stadium-pill HUD with white amplitude waves above captions."""

    WIDTH = 228
    HEIGHT = 42
    BAR_COUNT = 17
    BAR_MIN_PX = 4
    BAR_MAX_PX = 24
    SUPERSAMPLE = 4

    def __init__(self, parent) -> None:
        self.parent = parent
        self.visible = False
        self._levels: list[float] = [0.0] * self.BAR_COUNT
        self._phase = 0.0
        self._last_topmost_at = 0.0
        self._positioned_work_area: tuple[int, int, int, int] | None = None
        self._geometry_str = f"{self.WIDTH}x{self.HEIGHT}+0+0"
        self._native_hwnd: int = 0
        self._window = None
        self._canvas = None
        self._photo = None

        if sys.platform == "win32":
            try:
                user32, _gdi32 = _layered_win32_apis()
                ex_style = (
                    0x00080000  # WS_EX_LAYERED
                    | 0x00000020  # WS_EX_TRANSPARENT (click-through)
                    | 0x00000008  # WS_EX_TOPMOST
                    | 0x00000080  # WS_EX_TOOLWINDOW (no taskbar button)
                    | 0x08000000  # WS_EX_NOACTIVATE (never steals typing focus!)
                )
                hwnd = user32.CreateWindowExW(
                    ex_style,
                    "STATIC",
                    "GestureFlowWisprPill",
                    0x80000000,  # WS_POPUP (hidden initially)
                    0,
                    0,
                    self.WIDTH,
                    self.HEIGHT,
                    None,
                    None,
                    None,
                    None,
                )
                self._native_hwnd = int(hwnd or 0)
            except Exception:
                self._native_hwnd = 0

        if not self._native_hwnd:
            self._window = tk.Toplevel(parent)
            self._window.overrideredirect(True)
            self._window.configure(bg="#050507")
            self._window.attributes("-topmost", True)
            self._canvas = tk.Canvas(
                self._window,
                width=self.WIDTH,
                height=self.HEIGHT,
                bg="#050507",
                highlightthickness=0,
            )
            self._canvas.pack(fill="both", expand=True)
            self._window.withdraw()

        self._position_above_captions()

    def _work_area(self) -> tuple[int, int, int, int]:
        if sys.platform == "win32":
            try:
                rect = wintypes.RECT()
                _, _, _, _, sys_param = _overlay_win32_apis()
                if sys_param(48, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
                    return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
            except Exception:
                pass
        screen_w = max(800, int(self.parent.winfo_screenwidth()))
        screen_h = max(600, int(self.parent.winfo_screenheight()))
        return (0, 0, screen_w, max(120, screen_h - 48))

    def _position_above_captions(self) -> tuple[int, int]:
        left, top, right, bottom = self._work_area()
        pos_x = left + max(8, (right - left - self.WIDTH) // 2)
        # Hover directly above GestureCaptionOverlay (HEIGHT=60, bottom margin=12) with 10px gap
        pos_y = max(top + 8, bottom - GestureCaptionOverlay.HEIGHT - 12 - self.HEIGHT - 10)
        self._geometry_str = f"{self.WIDTH}x{self.HEIGHT}+{pos_x}+{pos_y}"
        if (left, top, right, bottom) != self._positioned_work_area:
            self._positioned_work_area = (left, top, right, bottom)
            if self._native_hwnd:
                try:
                    _, _, _, set_pos, _ = _overlay_win32_apis()
                    set_pos(
                        wintypes.HWND(self._native_hwnd),
                        wintypes.HWND(-1),
                        pos_x,
                        pos_y,
                        self.WIDTH,
                        self.HEIGHT,
                        0x0010 | 0x0001,  # SWP_NOACTIVATE | SWP_NOSIZE
                    )
                except Exception:
                    pass
            elif self._window is not None:
                try:
                    self._window.geometry(self._geometry_str)
                except tk.TclError:
                    pass
        return pos_x, pos_y

    def _render_stadium_rgba(self) -> Image.Image:
        """Render a seamless black stadium pill with monochrome white flowing waveform bars."""
        ss = self.SUPERSAMPLE
        w, h = self.WIDTH, self.HEIGHT
        w4, h4 = w * ss, h * ss
        img = Image.new("RGBA", (w4, h4), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        pad = 2 * ss
        x1, y1 = pad, pad
        x2, y2 = w4 - pad - 1, h4 - pad - 1
        pill_h4 = max(4, y2 - y1)
        radius4 = pill_h4 // 2

        # Soft monochrome ambient shadow for legibility against bright backgrounds
        draw.rounded_rectangle(
            (x1, y1 + ss, x2, y2 + ss),
            radius=radius4,
            fill=(0, 0, 0, 95),
        )
        # Single continuous stadium capsule (horizontal box + seamless left/right hemispheres)
        draw.rounded_rectangle(
            (x1, y1, x2, y2),
            radius=radius4,
            fill=(4, 4, 6, 250),
            outline=(255, 255, 255, 76),
            width=ss,
        )

        # Flowing white monochrome amplitude bars centered smoothly inside the black interior
        bar_w = 3 * ss
        gap = 5 * ss
        total_w = self.BAR_COUNT * bar_w + (self.BAR_COUNT - 1) * gap
        start_x = (w4 - total_w) // 2
        cy = (y1 + y2) // 2
        half_mid = (self.BAR_COUNT - 1) / 2.0

        for idx, lvl in enumerate(self._levels):
            dist = abs(idx - half_mid) / max(1.0, half_mid)
            envelope = 1.0 - 0.34 * (dist * dist)
            # Subtle ambient pulse when active + crisp syllable amplitude response
            ripple = 0.08 * (0.5 + 0.5 * math.sin(self._phase + idx * 0.55)) if lvl > 0.03 else 0.0
            eff = min(1.0, max(0.0, lvl * envelope + ripple * envelope))
            bar_px = self.BAR_MIN_PX + eff * (self.BAR_MAX_PX - self.BAR_MIN_PX)
            bar_h4 = int(round(bar_px * ss))
            bx1 = start_x + idx * (bar_w + gap)
            bx2 = bx1 + bar_w
            by1 = cy - bar_h4 // 2
            by2 = by1 + bar_h4
            tone = int(round(225 + 30 * envelope))
            alpha = 215 if lvl <= 0.02 else 255
            draw.rounded_rectangle(
                (bx1, by1, bx2, by2),
                radius=max(1, bar_w // 2),
                fill=(tone, tone, tone, alpha),
            )

        resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.BICUBIC)
        return img.resize((w, h), resample=resample)

    def _blit_native(self, img: Image.Image, pos_x: int, pos_y: int) -> None:
        if not self._native_hwnd:
            return
        try:
            user32, gdi32 = _layered_win32_apis()
            w, h = img.size
            rgba = np.asarray(img, dtype=np.uint8).copy()
            alpha = rgba[..., 3:4].astype(np.float32) / 255.0
            bgra = np.empty((h, w, 4), dtype=np.uint8)
            bgra[..., 0] = np.clip(rgba[..., 2] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 1] = np.clip(rgba[..., 1] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 2] = np.clip(rgba[..., 0] * alpha[..., 0], 0, 255).astype(np.uint8)
            bgra[..., 3] = rgba[..., 3]

            screen_dc = user32.GetDC(None)
            mem_dc = gdi32.CreateCompatibleDC(screen_dc)
            bmi = _BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0

            bits_ptr = ctypes.c_void_p()
            h_bmp = None
            old_bmp = None
            try:
                h_bmp = gdi32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits_ptr), None, 0)
                if not h_bmp or not bits_ptr.value:
                    return
                old_bmp = gdi32.SelectObject(mem_dc, h_bmp)
                ctypes.memmove(bits_ptr, bgra.ctypes.data, bgra.nbytes)

                pt_dst = wintypes.POINT(pos_x, pos_y)
                pt_src = wintypes.POINT(0, 0)
                sz = _SIZE(w, h)
                blend = _BLENDFUNCTION(0, 0, 255, 1)
                user32.UpdateLayeredWindow(
                    wintypes.HWND(self._native_hwnd),
                    screen_dc,
                    ctypes.byref(pt_dst),
                    ctypes.byref(sz),
                    mem_dc,
                    ctypes.byref(pt_src),
                    0,
                    ctypes.byref(blend),
                    0x00000002,
                )
            finally:
                if old_bmp:
                    gdi32.SelectObject(mem_dc, old_bmp)
                if h_bmp:
                    gdi32.DeleteObject(h_bmp)
                gdi32.DeleteDC(mem_dc)
                user32.ReleaseDC(None, screen_dc)
        except Exception:
            pass

    def reset_wave(self) -> None:
        self._levels = [0.0] * self.BAR_COUNT
        self._phase = 0.0

    def show_wave(self, level: float = 0.0) -> None:
        self._phase = (self._phase + 0.45) % (math.tau * 4)
        clamped = max(0.0, min(1.0, float(level)))
        self._levels.pop(0)
        self._levels.append(clamped)

        pos_x, pos_y = self._position_above_captions()
        img = self._render_stadium_rgba()
        if self._native_hwnd:
            self._blit_native(img, pos_x, pos_y)
            now = time.monotonic()
            was_visible = self.visible
            self.visible = True
            if not was_visible or (now - self._last_topmost_at) >= 0.45:
                self._last_topmost_at = now
                try:
                    user32, _ = _layered_win32_apis()
                    _, _, _, set_pos, _ = _overlay_win32_apis()
                    if not was_visible:
                        user32.ShowWindow(wintypes.HWND(self._native_hwnd), 8)  # SW_SHOWNA
                    set_pos(
                        wintypes.HWND(self._native_hwnd),
                        wintypes.HWND(-1),
                        pos_x,
                        pos_y,
                        self.WIDTH,
                        self.HEIGHT,
                        0x0010 | 0x0040,  # SWP_NOACTIVATE | SWP_SHOWWINDOW
                    )
                except Exception:
                    pass
        elif self._window is not None and self._canvas is not None:
            try:
                self._photo = ImageTk.PhotoImage(img, master=self._window)
                self._canvas.delete("all")
                self._canvas.create_image(0, 0, anchor="nw", image=self._photo)
                if not self.visible:
                    self.visible = True
                    self._window.deiconify()
                    self._window.lift()
            except tk.TclError:
                pass

    def hide(self) -> None:
        if not self.visible:
            return
        self.visible = False
        self.reset_wave()
        if self._native_hwnd:
            try:
                user32, _ = _layered_win32_apis()
                user32.ShowWindow(wintypes.HWND(self._native_hwnd), 0)  # SW_HIDE
            except Exception:
                pass
        elif self._window is not None:
            try:
                self._window.withdraw()
            except tk.TclError:
                pass

    def destroy(self) -> None:
        self.visible = False
        if self._native_hwnd:
            try:
                user32, _ = _layered_win32_apis()
                user32.DestroyWindow(wintypes.HWND(self._native_hwnd))
            except Exception:
                pass
            self._native_hwnd = 0
        if self._window is not None:
            try:
                self._window.destroy()
            except tk.TclError:
                pass
            self._window = None


def apply_window_clear_glass(window: tk.Misc, *, alpha: float = 0.94) -> None:
    """Apply smooth translucent glass opacity and Windows 11 DWM rounded crystal rim."""
    try:
        clamped = max(0.75, min(1.0, float(alpha)))
        window.attributes("-alpha", clamped)
    except tk.TclError:
        pass
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        hwnd = int(ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id())
        if not hwnd:
            return
        dwm = ctypes.windll.dwmapi
        corner_round = ctypes.c_int(2)  # DWMWCP_ROUND
        dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), 33, ctypes.byref(corner_round), ctypes.sizeof(corner_round)
        )
        border_bgr = ctypes.c_uint32(0x00F6DC6B)  # Luminous icy cyan crystal rim
        dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), 34, ctypes.byref(border_bgr), ctypes.sizeof(border_bgr)
        )
        caption_bgr = ctypes.c_uint32(0x0024140A)  # Deep sapphire glass title bar
        dwm.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), 35, ctypes.byref(caption_bgr), ctypes.sizeof(caption_bgr)
        )
    except Exception:
        pass
