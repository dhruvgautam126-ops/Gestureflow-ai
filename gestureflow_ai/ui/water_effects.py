"""Aurora Liquid Glass backdrop, frosted refraction, and luminous cursor halo."""

from __future__ import annotations

import ctypes
import math
import sys
import time
import tkinter as tk
from ctypes import wintypes

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageTk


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
        tint_rgb: tuple[int, int, int] = (13, 27, 48),
        tint_alpha: float = 0.58,
        sheen_alpha: float = 0.14,
    ) -> tuple[ImageTk.PhotoImage | None, str]:
        """Slice frosted backdrop at (x, y, width, height) into a vibrant glass panel."""
        if (
            self._base_image is None
            or self._frosted_image is None
            or width < 4
            or height < 4
        ):
            return None, "#10233d"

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
        top_sheen = np.exp(-((yy / 0.22) ** 2)) * (0.76 + 0.24 * (1.0 - xx))
        bottom_bounce = np.exp(-(((1.0 - yy) / 0.16) ** 2)) * 0.28
        highlight = (top_sheen + bottom_bounce) * sheen_alpha * 255.0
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

        shadow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        shadow_draw = ImageDraw.Draw(shadow_layer)
        r = min(radius, max(4, min(width, height) // 4))
        shadow_draw.rounded_rectangle(
            (2, 4, max(3, width - 2), max(5, height - 1)),
            radius=r,
            fill=(3, 8, 18, 130),
        )
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=4))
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
            outline=(118, 224, 248, 135),
            width=1,
        )
        rim_draw.rounded_rectangle(
            (2, 2, max(3, width - 3), max(3, height - 3)),
            radius=max(2, r - 1),
            outline=(190, 248, 255, 42),
            width=1,
        )
        rim_draw.line(
            (r + 6, 2, max(r + 8, width - r - 6), 2),
            fill=(195, 250, 255, 200),
            width=1,
        )
        composed = Image.alpha_composite(composed, rim_layer)
        return ImageTk.PhotoImage(composed.convert("RGB")), center_hex

    def _on_resize(self, _event=None) -> None:
        width, height = self.winfo_width(), self.winfo_height()
        if width < 2 or height < 2:
            return
        texture_width = max(360, min(960, width // 2))
        texture_height = max(220, round(texture_width * height / width))
        if (width, height) == self._texture_size and self._base_image is not None:
            return
        self._texture_size = (width, height)
        yy, xx = np.mgrid[0:1:complex(texture_height), 0:1:complex(texture_width)]
        stops = np.asarray(
            [
                (8, 15, 30),
                (11, 25, 48),
                (12, 34, 62),
                (10, 18, 38),
            ],
            dtype=np.float32,
        )
        segment = yy * (len(stops) - 1)
        low = np.floor(segment).astype(np.int32).clip(0, len(stops) - 2)
        mix = (segment - low)[..., None]
        color = stops[low] * (1.0 - mix) + stops[low + 1] * mix
        sky_glow = np.exp(-(((xx - 0.18) / 0.42) ** 2 + ((yy - 0.14) / 0.45) ** 2))
        violet_glow = np.exp(-(((xx - 0.86) / 0.44) ** 2 + ((yy - 0.85) / 0.50) ** 2))
        color += np.asarray((12, 54, 86), dtype=np.float32) * sky_glow[..., None]
        color += np.asarray((28, 22, 68), dtype=np.float32) * violet_glow[..., None]
        pixels = np.clip(color, 0, 255).astype(np.uint8)

        water_image = Image.fromarray(pixels, mode="RGB").resize(
            (width, height), Image.Resampling.BILINEAR
        )
        self._base_image = water_image
        frosted_small = Image.fromarray(pixels, mode="RGB").filter(
            ImageFilter.GaussianBlur(radius=14)
        )
        frosted_arr = np.clip(
            np.asarray(frosted_small, dtype=np.float32) * 1.12 + 10.0, 0, 255
        ).astype(np.uint8)
        self._frosted_image = Image.fromarray(frosted_arr, mode="RGB").resize(
            (width, height), Image.Resampling.BILINEAR
        )
        self._photo = ImageTk.PhotoImage(water_image)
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


class WaterCursorOverlay:
    """Show a translucent cyan-mint aurora halo around the live desktop cursor."""

    KEY = "#ff00fe"
    SIZE = 66

    def __init__(self, parent):
        self.parent = parent
        self.active = False
        self.pressed = False
        self._ripples: list[float] = []
        self._last_cursor: tuple[int, int, float] | None = None
        self._speed = 0.0
        self._direction = 1.0
        self._tick_after_id = None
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
        center = self.SIZE / 2
        self._wake_arcs = [
            self._canvas.create_arc(
                center - 13, center - 17, center + 13, center + 17,
                start=65, extent=110, style="arc", outline="#38bdf8", width=1,
            )
            for _ in range(2)
        ]
        self._wake_dots = [
            self._canvas.create_oval(0, 0, 0, 0, fill="#6ee7b7", outline="", state="hidden")
            for _ in range(2)
        ]
        self._cursor_ring = self._canvas.create_oval(0, 0, 0, 0, outline="#22d3ee", width=1)
        self._cursor_bubble = self._canvas.create_oval(
            0, 0, 0, 0, fill="#38bdf8", outline="#e0f9ff", width=2
        )
        self._cursor_highlight = self._canvas.create_oval(0, 0, 0, 0, fill="#ecfeff", outline="")
        self._cursor_shine = self._canvas.create_arc(
            0, 0, 0, 0, start=205, extent=190, style="arc", outline="#34d399", width=2
        )
        self._ripple_items = [
            self._canvas.create_oval(0, 0, 0, 0, outline="#67e8f9", width=2, state="hidden")
            for _ in range(4)
        ]
        self._window.withdraw()
        self._apply_click_through()

    def set_active(self, active: bool) -> None:
        if sys.platform != "win32":
            return
        active = bool(active)
        if self.active == active:
            return
        self.active = active
        if self.active:
            self._apply_click_through()
            self._window.deiconify()
            self._apply_click_through()
            self._tick()
        else:
            if self._tick_after_id is not None:
                try:
                    self._window.after_cancel(self._tick_after_id)
                except tk.TclError:
                    pass
                self._tick_after_id = None
            self._last_cursor = None
            self._window.withdraw()

    def set_pressed(self, pressed: bool) -> None:
        self.pressed = bool(pressed)

    def splash(self, _screen_point=None) -> None:
        self._ripples.append(time.monotonic())
        self._ripples = self._ripples[-4:]

    def destroy(self) -> None:
        try:
            if self._tick_after_id is not None:
                self._window.after_cancel(self._tick_after_id)
            self._window.destroy()
        except tk.TclError:
            pass

    def _apply_click_through(self) -> None:
        if sys.platform != "win32":
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = wintypes.HWND(self._window.winfo_id())
            get_long = user32.GetWindowLongW
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            get_long.restype = ctypes.c_long
            set_long = user32.SetWindowLongW
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            set_long.restype = ctypes.c_long
            style = get_long(hwnd, -20)
            style |= 0x00000020 | 0x00000080 | 0x00080000 | 0x08000000
            set_long(hwnd, -20, style)
        except Exception:
            pass

    def _tick(self) -> None:
        if not self.active:
            self._tick_after_id = None
            return
        self._tick_after_id = None
        try:
            user32 = ctypes.windll.user32
            point = wintypes.POINT()
            get_cursor_pos = user32.GetCursorPos
            get_cursor_pos.argtypes = [ctypes.POINTER(wintypes.POINT)]
            get_cursor_pos.restype = wintypes.BOOL
            get_cursor_pos(ctypes.byref(point))
            now = time.monotonic()
            if self._last_cursor is not None:
                old_x, old_y, old_time = self._last_cursor
                dt = max(0.008, now - old_time)
                dx, dy = point.x - old_x, point.y - old_y
                measured = min(1.0, math.hypot(dx, dy) / (dt * 1700.0))
                self._speed = self._speed * 0.72 + measured * 0.28
                if abs(dx) > 1:
                    self._direction = 1.0 if dx > 0 else -1.0
            self._last_cursor = (point.x, point.y, now)
            hwnd = wintypes.HWND(self._window.winfo_id())
            set_window_pos = user32.SetWindowPos
            set_window_pos.argtypes = [
                wintypes.HWND,
                wintypes.HWND,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            ]
            set_window_pos.restype = wintypes.BOOL
            set_window_pos(
                hwnd,
                wintypes.HWND(-1),
                point.x - self.SIZE // 2,
                point.y - self.SIZE // 2,
                self.SIZE,
                self.SIZE,
                0x0010 | 0x0040,
            )
            self._draw()
        except Exception:
            pass
        if self.active and self._tick_after_id is None:
            self._tick_after_id = self._window.after(33, self._tick)

    def _draw(self) -> None:
        now = time.monotonic()
        canvas = self._canvas
        center = self.SIZE / 2
        radius = 19 if self.pressed else 16
        strength = min(1.0, self._speed)
        spread = 18 + strength * 15
        phase = now * 7.0
        for index, side in enumerate((-1.0, 1.0)):
            direction = side * self._direction
            x_offset = direction * spread
            sway = math.sin(phase + side) * (2.0 + 7.0 * strength)
            alpha_color = "#67e8f9" if strength > 0.12 else "#38bdf8"
            arc = self._wake_arcs[index]
            canvas.coords(
                arc,
                center + x_offset - 13, center - 17 + sway,
                center + x_offset + 13, center + 17 + sway,
            )
            canvas.itemconfigure(
                arc,
                start=65 if direction > 0 else 245,
                extent=110,
                outline=alpha_color,
                width=1 + int(strength * 2),
            )
            if strength > 0.2:
                dot_x = center + direction * (spread + 8 + 5 * math.sin(phase * 0.7 + side))
                dot_y = center + 8 * math.sin(phase + side * 2)
                dot_r = 1.2 + strength * 1.5
                dot = self._wake_dots[index]
                canvas.coords(
                    dot,
                    dot_x - dot_r, dot_y - dot_r, dot_x + dot_r, dot_y + dot_r,
                )
                canvas.itemconfigure(dot, state="normal")
            else:
                canvas.itemconfigure(self._wake_dots[index], state="hidden")
        canvas.coords(
            self._cursor_ring,
            center - radius - 5, center - radius - 5,
            center + radius + 5, center + radius + 5,
        )
        canvas.coords(
            self._cursor_bubble,
            center - radius, center - radius,
            center + radius, center + radius,
        )
        canvas.coords(
            self._cursor_highlight,
            center - radius + 5, center - radius + 4,
            center + 1, center + 1,
        )
        canvas.coords(
            self._cursor_shine,
            center - radius + 4, center - radius + 4,
            center + radius - 4, center + radius - 4,
        )
        alive = []
        for index, started in enumerate(self._ripples):
            age = now - started
            item = self._ripple_items[index]
            if age >= 0.75:
                canvas.itemconfigure(item, state="hidden")
                continue
            alive.append(started)
            r = radius + 5 + age * 54
            canvas.coords(item, center - r, center - r * 0.72, center + r, center + r * 0.72)
            canvas.itemconfigure(item, state="normal")
        self._ripples = alive
