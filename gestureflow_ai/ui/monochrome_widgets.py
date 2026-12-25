"""Custom Aurora Glass iOS-style canvas widgets for GestureFlow AI."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Iterable


BG_VOID = "#070d18"
SURFACE = "#10223b"
PILL_TRACK = "#081324"
BORDER_SUBTLE = "#2b4d74"
BORDER_CYAN = "#5ce1e6"
TEXT_PRIMARY = "#f0f7ff"
TEXT_MUTED = "#8fb3d4"
TEXT_DARK = "#051423"
ACCENT_BLUE = "#3b82f6"
ACCENT_BLUE_GLOW = "#60a5fa"
ACCENT_CYAN = "#22d3ee"
ACCENT_CYAN_BRIGHT = "#67e8f9"
ACCENT_MINT = "#34d399"


def _draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs,
) -> int:
    r = max(2.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts = (
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    )
    return canvas.create_polygon(*pts, smooth=True, splinesteps=16, **kwargs)


class PillButton(tk.Canvas):
    """Capsule-shaped Aurora Glass button compatible with .configure(text, state)."""

    def __init__(
        self,
        parent,
        *,
        text: str = "",
        command: Callable[[], None] | None = None,
        variant: str = "secondary",
        state: str = "normal",
        height: int = 30,
        width: int | None = None,
        font: tuple = ("Segoe UI", 8, "bold"),
        surface_bg: str = SURFACE,
    ) -> None:
        super().__init__(
            parent,
            height=height,
            width=width or 84,
            bg=surface_bg,
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2" if state == "normal" else "arrow",
        )
        self._text = text
        self._command = command
        self._variant = variant
        self._state = state
        self._height = height
        self._font = font
        self._surface_bg = surface_bg
        self._hovered = False
        self._pressed = False

        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._redraw()

    def set_surface_bg(self, bg_color: str) -> None:
        if bg_color != self._surface_bg:
            self._surface_bg = bg_color
            super().configure(bg=bg_color)
            self._redraw()

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs = {**cnf, **kwargs}
        redraw_needed = False
        if "text" in kwargs:
            new_text = str(kwargs.pop("text"))
            if new_text != self._text:
                self._text = new_text
                redraw_needed = True
        if "state" in kwargs:
            new_state = str(kwargs.pop("state"))
            if new_state != self._state:
                self._state = new_state
                super().configure(cursor="hand2" if self._state == "normal" else "arrow")
                redraw_needed = True
        if "variant" in kwargs:
            new_variant = str(kwargs.pop("variant"))
            if new_variant != self._variant:
                self._variant = new_variant
                redraw_needed = True
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        if kwargs:
            super().configure(**kwargs)
        if redraw_needed:
            self._redraw()

    config = configure

    def cget(self, key: str):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        return super().cget(key)

    def _on_enter(self, _e) -> None:
        self._hovered = True
        self._redraw()

    def _on_leave(self, _e) -> None:
        self._hovered = False
        self._pressed = False
        self._redraw()

    def _on_press(self, _e) -> None:
        if self._state == "normal":
            self._pressed = True
            self._redraw()

    def _on_release(self, event) -> None:
        was_pressed = self._pressed
        self._pressed = False
        self._redraw()
        if (
            was_pressed
            and self._state == "normal"
            and self._command is not None
            and 0 <= event.x <= self.winfo_width()
            and 0 <= event.y <= self.winfo_height()
        ):
            self._command()

    def _redraw(self) -> None:
        self.delete("all")
        w = max(24, self.winfo_width() if self.winfo_width() > 2 else int(self["width"]))
        h = max(20, self.winfo_height() if self.winfo_height() > 2 else self._height)
        disabled = self._state == "disabled"

        if self._variant == "primary":
            if disabled:
                fill, outline, fg = "#10233a", "#1e3756", "#5c7d9e"
            elif self._pressed:
                fill, outline, fg = "#cfe6f7", "#ffffff", TEXT_DARK
            elif self._hovered:
                fill, outline, fg = "#ffffff", "#ffffff", TEXT_DARK
            else:
                fill, outline, fg = "#edf6fc", "#d8ecfa", TEXT_DARK
        else:
            if disabled:
                fill, outline, fg = "#0b182b", "#172c47", "#4d6b8a"
            elif self._pressed:
                fill, outline, fg = "#173456", "#4b749f", TEXT_PRIMARY
            elif self._hovered:
                fill, outline, fg = "#142d4c", "#3c628a", TEXT_PRIMARY
            else:
                fill, outline, fg = "#0f223a", "#234062", TEXT_PRIMARY

        _draw_rounded_rect(
            self, 1, 1, w - 1, h - 1, (h - 2) / 2.0,
            fill=fill, outline=outline, width=1,
        )
        self.create_text(
            w / 2.0, h / 2.0, text=self._text, fill=fg, font=self._font, anchor="center"
        )


class IOSToggleSwitch(tk.Canvas):
    """Vibrant iOS-style toggle switch with emerald-mint ON state."""

    def __init__(
        self,
        parent,
        *,
        label: str = "",
        initial: bool = False,
        command: Callable[[], None] | None = None,
        surface_bg: str = SURFACE,
        height: int = 26,
        on_color: str = ACCENT_MINT,
    ) -> None:
        width = 48 + (len(label) * 7 + 10 if label else 0)
        super().__init__(
            parent,
            width=max(46, width),
            height=height,
            bg=surface_bg,
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._label = label
        self._on = bool(initial)
        self._command = command
        self._surface_bg = surface_bg
        self._on_color = on_color
        self._state = "normal"
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Button-1>", self._toggle)
        self._redraw()

    def set_surface_bg(self, bg_color: str) -> None:
        if bg_color != self._surface_bg:
            self._surface_bg = bg_color
            super().configure(bg=bg_color)
            self._redraw()

    def get(self) -> bool:
        return self._on

    def set(self, value: bool) -> None:
        new_val = bool(value)
        if new_val != self._on:
            self._on = new_val
            self._redraw()

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs = {**cnf, **kwargs}
        redraw = False
        if "text" in kwargs:
            text = str(kwargs.pop("text"))
            if ": ON" in text:
                new_on = True
                new_label = text.split(": ON", 1)[0]
            elif ": OFF" in text:
                new_on = False
                new_label = text.split(": OFF", 1)[0]
            else:
                new_on = self._on
                new_label = text
            if new_on != self._on or new_label != self._label:
                self._on = new_on
                self._label = new_label
                redraw = True
        if "state" in kwargs:
            new_state = str(kwargs.pop("state"))
            if new_state != self._state:
                self._state = new_state
                super().configure(cursor="hand2" if self._state == "normal" else "arrow")
                redraw = True
        if "value" in kwargs:
            new_on = bool(kwargs.pop("value"))
            if new_on != self._on:
                self._on = new_on
                redraw = True
        if kwargs:
            super().configure(**kwargs)
        if redraw:
            self._redraw()

    config = configure

    def _toggle(self, _e=None) -> None:
        if self._state == "disabled":
            return
        self._on = not self._on
        self._redraw()
        if self._command is not None:
            self._command()

    def _redraw(self) -> None:
        self.delete("all")
        w = max(44, self.winfo_width() if self.winfo_width() > 2 else int(self["width"]))
        h = max(22, self.winfo_height() if self.winfo_height() > 2 else int(self["height"]))
        disabled = self._state == "disabled"

        sw_w, sw_h = 38, 20
        sw_x2 = w - 2
        sw_x1 = sw_x2 - sw_w
        sw_y1 = (h - sw_h) / 2.0
        sw_y2 = sw_y1 + sw_h

        if self._label:
            fg = "#4d6b8a" if disabled else (TEXT_PRIMARY if self._on else TEXT_MUTED)
            self.create_text(
                2, h / 2.0, text=self._label, fill=fg,
                font=("Segoe UI", 8, "bold"), anchor="w",
            )

        if disabled:
            track_fill, track_out, knob_fill = "#0e1d33", "#1e3656", "#4b698a"
        elif self._on:
            track_fill, track_out, knob_fill = self._on_color, "#a7f3d0", "#052019"
        else:
            track_fill, track_out, knob_fill = "#132946", "#355e8a", "#9ec2e4"

        _draw_rounded_rect(
            self, sw_x1, sw_y1, sw_x2, sw_y2, sw_h / 2.0,
            fill=track_fill, outline=track_out, width=1,
        )
        kr = 7.0
        kx = sw_x2 - 3 - kr if self._on else sw_x1 + 3 + kr
        ky = h / 2.0
        self.create_oval(kx - kr, ky - kr, kx + kr, ky + kr, fill=knob_fill, outline="")


class SegmentedPill(tk.Canvas):
    """Aurora Glass segmented pill bar inside a deep midnight capsule track."""

    def __init__(
        self,
        parent,
        *,
        options: Iterable[tuple[str, str]],
        initial: str,
        on_select: Callable[[str], None] | None = None,
        height: int = 28,
        surface_bg: str = SURFACE,
        font: tuple = ("Segoe UI", 8, "bold"),
        active_fill: str = ACCENT_CYAN,
        active_outline: str = "#a5f3fc",
    ) -> None:
        super().__init__(
            parent,
            height=height,
            bg=surface_bg,
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._segments = list(options)
        self._active = initial
        self._on_select = on_select
        self._height = height
        self._surface_bg = surface_bg
        self._font = font
        self._active_fill = active_fill
        self._active_outline = active_outline
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Button-1>", self._on_click)
        self._redraw()

    def set_surface_bg(self, bg_color: str) -> None:
        if bg_color != self._surface_bg:
            self._surface_bg = bg_color
            super().configure(bg=bg_color)
            self._redraw()

    def get(self) -> str:
        return self._active

    def set(self, key: str, *, notify: bool = False) -> None:
        if key == self._active:
            return
        self._active = key
        self._redraw()
        if notify and self._on_select is not None:
            self._on_select(key)

    def _on_click(self, event) -> None:
        if not self._segments:
            return
        w = max(1, self.winfo_width())
        seg_w = w / len(self._segments)
        idx = max(0, min(len(self._segments) - 1, int(event.x // seg_w)))
        key = self._segments[idx][0]
        if key != self._active:
            self._active = key
            self._redraw()
            if self._on_select is not None:
                self._on_select(key)

    def _redraw(self) -> None:
        self.delete("all")
        if not self._segments:
            return
        w = max(60, self.winfo_width() if self.winfo_width() > 2 else 220)
        h = max(22, self.winfo_height() if self.winfo_height() > 2 else self._height)
        _draw_rounded_rect(
            self, 1, 1, w - 1, h - 1, (h - 2) / 2.0,
            fill=PILL_TRACK, outline="#26476f", width=1,
        )
        pad = 3
        seg_w = (w - pad * 2) / len(self._segments)
        for idx, (key, label) in enumerate(self._segments):
            x1 = pad + idx * seg_w
            x2 = x1 + seg_w
            cx = (x1 + x2) / 2.0
            if key == self._active:
                _draw_rounded_rect(
                    self, x1 + 1, pad, x2 - 1, h - pad, (h - pad * 2) / 2.0,
                    fill=self._active_fill, outline=self._active_outline, width=1,
                )
                fg = TEXT_DARK
            else:
                fg = TEXT_MUTED
            self.create_text(cx, h / 2.0, text=label, fill=fg, font=self._font)


class PillDropdown(tk.Canvas):
    """Rounded glass capsule picker replacing square ttk.Combobox."""

    def __init__(
        self,
        parent,
        *,
        textvariable: tk.StringVar,
        values: tuple[str, ...] = (),
        width: int = 104,
        height: int = 28,
        surface_bg: str = SURFACE,
        on_select: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=surface_bg,
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._var = textvariable
        self._values = tuple(values)
        self._state = "readonly"
        self._surface_bg = surface_bg
        self._on_select = on_select
        self._menu = tk.Menu(
            self,
            tearoff=0,
            bg="#0b1a2e",
            fg=TEXT_PRIMARY,
            activebackground=ACCENT_CYAN,
            activeforeground=TEXT_DARK,
            borderwidth=1,
            font=("Segoe UI", 9),
        )
        self._voice_popup: tk.Toplevel | None = None
        self._var.trace_add("write", lambda *_args: self._redraw())
        self.bind("<Configure>", lambda _e: self._redraw())
        self.bind("<Button-1>", self._open_menu)
        self._redraw()

    def set_surface_bg(self, bg_color: str) -> None:
        if bg_color != self._surface_bg:
            self._surface_bg = bg_color
            super().configure(bg=bg_color)
            self._redraw()

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs = {**cnf, **kwargs}
        redraw = False
        if "values" in kwargs:
            self._values = tuple(kwargs.pop("values"))
            redraw = True
        if "state" in kwargs:
            self._state = str(kwargs.pop("state"))
            super().configure(cursor="arrow" if self._state == "disabled" else "hand2")
            redraw = True
        if kwargs:
            super().configure(**kwargs)
        if redraw:
            self._redraw()

    config = configure

    def _open_menu(self, _event=None) -> None:
        if self._state == "disabled" or not self._values:
            return
        self.close_menu()
        self._menu.delete(0, "end")
        for item in self._values:
            self._menu.add_command(label=item, command=lambda v=item: self._choose(v))
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 2
        try:
            self._menu.tk_popup(x, y)
        finally:
            self._menu.grab_release()

    def open_nonblocking_menu(self) -> None:
        """Open a non-modal camera dropdown so voice polling keeps running smoothly."""
        if self._state == "disabled" or not self._values:
            return
        self.close_menu()
        popup = tk.Toplevel(self.winfo_toplevel())
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        popup.configure(bg="#1d3a5c")
        frame = tk.Frame(popup, bg="#0e1e36", padx=4, pady=4)
        frame.pack(fill="both", expand=True, padx=1, pady=1)
        for item in self._values:
            btn = tk.Button(
                frame,
                text=item,
                anchor="w",
                bg="#0e1e36",
                fg=TEXT_PRIMARY,
                activebackground=ACCENT_CYAN,
                activeforeground="#061224",
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                font=("Segoe UI", 8, "bold"),
                command=lambda v=item: self._choose(v),
            )
            btn.pack(fill="x")
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 2
        popup.geometry(f"+{x}+{y}")
        self._voice_popup = popup
        popup.after(4500, self.close_menu)

    def close_menu(self) -> None:
        popup = getattr(self, "_voice_popup", None)
        if popup is not None:
            self._voice_popup = None
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except tk.TclError:
                pass

    def _choose(self, value: str) -> None:
        self.close_menu()
        self._var.set(value)
        if self._on_select is not None:
            self._on_select(value)
        self.event_generate("<<ComboboxSelected>>")

    def _redraw(self) -> None:
        self.delete("all")
        w = max(56, self.winfo_width() if self.winfo_width() > 2 else int(self["width"]))
        h = max(22, self.winfo_height() if self.winfo_height() > 2 else int(self["height"]))
        disabled = self._state == "disabled"
        fill = "#0d1b30" if disabled else "#122946"
        out = "#1c3352" if disabled else "#3b6b99"
        fg = "#4d6b8a" if disabled else TEXT_PRIMARY
        _draw_rounded_rect(
            self, 1, 1, w - 1, h - 1, (h - 2) / 2.0,
            fill=fill, outline=out, width=1,
        )
        text = self._var.get()
        self.create_text(11, h / 2.0, text=text, fill=fg, font=("Segoe UI", 8, "bold"), anchor="w")
        self.create_text(w - 11, h / 2.0, text="▾", fill=ACCENT_CYAN if not disabled else fg, font=("Segoe UI", 8), anchor="e")


class DynamicIslandPill(tk.Canvas):
    """Colorful Aurora telemetry capsule in the header bar."""

    def __init__(self, parent, *, surface_bg: str = SURFACE, width: int = 420, height: int = 38):
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=surface_bg,
            borderwidth=0,
            highlightthickness=0,
        )
        self._surface_bg = surface_bg
        self._values = {
            "state": "OFF",
            "res": "—",
            "fps": "—",
            "ai": "—",
            "hands": "0 / 4",
        }
        self._live = False
        self.bind("<Configure>", lambda _e: self._redraw())
        self._redraw()

    def set_surface_bg(self, bg_color: str) -> None:
        if bg_color != self._surface_bg:
            self._surface_bg = bg_color
            super().configure(bg=bg_color)
            self._redraw()

    def update_metrics(
        self,
        *,
        state: str | None = None,
        res: str | None = None,
        fps: str | None = None,
        ai: str | None = None,
        hands: str | None = None,
        live: bool | None = None,
    ) -> None:
        changed = False
        for k, v in (("state", state), ("res", res), ("fps", fps), ("ai", ai), ("hands", hands)):
            if v is not None and self._values[k] != v:
                self._values[k] = v
                changed = True
        if live is not None and self._live != live:
            self._live = live
            changed = True
        if changed:
            self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        w = max(240, self.winfo_width() if self.winfo_width() > 2 else int(self["width"]))
        h = max(30, self.winfo_height() if self.winfo_height() > 2 else int(self["height"]))
        _draw_rounded_rect(
            self, 1, 1, w - 1, h - 1, (h - 2) / 2.0,
            fill=PILL_TRACK, outline="#24486f", width=1,
        )

        dot_color = ACCENT_MINT if self._live else "#47607c"
        self.create_oval(14, h / 2 - 4, 22, h / 2 + 4, fill=dot_color, outline="")

        cols = (
            ("STATUS", self._values["state"], 0.16, ACCENT_MINT if self._live else TEXT_MUTED),
            ("VIDEO", self._values["fps"], 0.43, ACCENT_CYAN_BRIGHT if self._live else TEXT_MUTED),
            ("MODEL", self._values["ai"], 0.68, "#a78bfa" if self._live else TEXT_MUTED),
            ("HANDS", self._values["hands"], 0.90, "#fbbf24" if self._live else TEXT_MUTED),
        )
        for idx, (label, val, frac, val_fg) in enumerate(cols):
            cx = 24 + (w - 34) * (frac - 0.04)
            if idx > 0:
                div_x = cx - (w * 0.115)
                self.create_line(div_x, 9, div_x, h - 9, fill="#19304d", width=1)
            self.create_text(
                cx, h * 0.30, text=label, fill=TEXT_MUTED,
                font=("Segoe UI", 7, "bold"), anchor="center",
            )
            self.create_text(
                cx, h * 0.69, text=val, fill=val_fg,
                font=("Segoe UI", 8, "bold"), anchor="center",
            )


class MonochromeSlider(tk.Frame):
    """Sleek pill slider with customizable vibrant accent fill and live readout."""

    def __init__(
        self,
        parent,
        *,
        label: str,
        min_val: float,
        max_val: float,
        initial: float,
        fmt: str = "{:.2f}",
        bg_color: str = SURFACE,
        accent_color: str = ACCENT_CYAN,
        on_change=None,
    ) -> None:
        super().__init__(parent, bg=bg_color)
        self._label_text = label
        self._min = float(min_val)
        self._max = float(max_val)
        self._value = float(max(min_val, min(max_val, initial)))
        self._fmt = fmt
        self._bg = bg_color
        self._accent = accent_color
        self._on_change = on_change

        self.columnconfigure(0, weight=1)
        top = tk.Frame(self, bg=bg_color)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)

        self._title_lbl = tk.Label(
            top, text=label, bg=bg_color, fg=TEXT_PRIMARY, font=("Segoe UI", 8, "bold")
        )
        self._title_lbl.grid(row=0, column=0, sticky="w")
        self._val_lbl = tk.Label(
            top, text=self._fmt.format(self._value), bg=bg_color, fg=self._accent,
            font=("Consolas", 8, "bold"),
        )
        self._val_lbl.grid(row=0, column=1, sticky="e")

        self._canvas = tk.Canvas(
            self, height=18, bg=bg_color, borderwidth=0, highlightthickness=0, cursor="hand2"
        )
        self._canvas.grid(row=1, column=0, sticky="ew", pady=(1, 0))
        self._canvas.bind("<Configure>", lambda _e: self._redraw())
        self._canvas.bind("<Button-1>", self._on_pointer)
        self._canvas.bind("<B1-Motion>", self._on_pointer)

    def set_surface_bg(self, bg_color: str) -> None:
        if bg_color == self._bg:
            return
        self._bg = bg_color
        self.configure(bg=bg_color)
        self._title_lbl.master.configure(bg=bg_color)
        self._title_lbl.configure(bg=bg_color)
        self._val_lbl.configure(bg=bg_color)
        self._canvas.configure(bg=bg_color)

    def get(self) -> float:
        return self._value

    def set(self, value: float, *, notify: bool = False) -> None:
        clamped = float(max(self._min, min(self._max, value)))
        if clamped != self._value:
            self._value = clamped
            self._val_lbl.configure(text=self._fmt.format(clamped))
            self._redraw()
        if notify and self._on_change is not None:
            self._on_change(clamped)

    def _on_pointer(self, event) -> None:
        w = max(24, self._canvas.winfo_width())
        pad = 8
        ratio = max(0.0, min(1.0, (event.x - pad) / max(1, w - pad * 2)))
        self.set(self._min + ratio * (self._max - self._min), notify=True)

    def _redraw(self) -> None:
        c = self._canvas
        w = max(24, c.winfo_width())
        h = max(18, c.winfo_height())
        c.delete("all")
        pad = 8
        cy = h // 2
        track_h = 5
        span = max(1, w - pad * 2)
        ratio = (self._value - self._min) / max(1e-6, self._max - self._min)
        knob_x = pad + ratio * span

        c.create_line(pad, cy, w - pad, cy, fill="#19304d", width=track_h, capstyle="round")
        if knob_x > pad + 1:
            c.create_line(pad, cy, knob_x, cy, fill=self._accent, width=track_h, capstyle="round")
        r = 6
        c.create_oval(
            knob_x - r, cy - r, knob_x + r, cy + r,
            fill="#ffffff", outline=self._accent, width=2,
        )
