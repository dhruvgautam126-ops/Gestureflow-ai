"""Lean, colorful Aurora Liquid Glass UI for GestureFlow AI.

Combines a Midnight-Cyan-Mint-Violet frosted glass aesthetic with custom capsule
controls, a sleek Dynamic Island telemetry header, a streamlined Control Center
with live tuning sliders + Middle-Click selector, 9 recognized hand signs,
multi-color hand skeletons, a floating on-video HUD pill, and Expo mode.
"""

from __future__ import annotations

import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import ttk

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageTk

from gestureflow_ai import (
    ASSISTANT_FULL_NAME,
    ASSISTANT_INTRO,
    ASSISTANT_NAME,
    ASSISTANT_TAGLINE,
    __version__ as APP_VERSION,
)
from gestureflow_ai.app_installer import (
    ICON_REL_ICO,
    ICON_REL_PNG,
    generate_app_icons,
    is_windows_autostart_enabled,
    set_windows_autostart,
)
from gestureflow_ai.camera.capture import CameraCapture
from gestureflow_ai.coordinator import DetectorKind
from gestureflow_ai.hand_gesture_advanced import HAND_CONNECTIONS
from gestureflow_ai.paths import get_app_root
from gestureflow_ai.single_instance import SingleInstanceGuard
from gestureflow_ai.tray_and_voice import TrayVoiceController
from gestureflow_ai.voice_dictation import (
    DEFAULT_WISPR_LANGUAGE,
    WISPR_LANGUAGE_MODES,
    get_wispr_language_label,
    normalize_wispr_language,
    search_wispr_languages,
    type_text_at_cursor,
)
from gestureflow_ai.ui.device_share_window import DeviceShareWindow
from gestureflow_ai.ui.main_window import MainWindow as DetectionWindow, REQUESTED_FPS, REQUESTED_HEIGHT, REQUESTED_WIDTH, _font
from gestureflow_ai.ui.monochrome_widgets import (
    DynamicIslandPill,
    IOSToggleSwitch,
    MonochromeSlider,
    PillButton,
    PillDropdown,
    SegmentedPill,
)
from gestureflow_ai.ui.water_effects import WaterBackdrop, WisprWaveformOverlay, apply_window_clear_glass


BG = "#070d18"
SURFACE = "#10223b"
SURFACE_ALT = "#132946"
SURFACE_CARD = "#0b1729"
PILL_BG = "#081324"
DIVIDER = "#1d3a5c"
STROKE = "#5ce1e6"
TEXT = "#f0f7ff"
MUTED = "#8fb3d4"
CYAN = "#22d3ee"
SKY = "#38bdf8"
MINT = "#34d399"
VIOLET = "#a78bfa"
AMBER = "#fbbf24"
CORAL = "#fb7185"
VIDEO_BG = "#081220"
GITHUB_REPO_URL = "https://github.com/dhruvgautam126-ops/Gestureflow-ai"

GESTURE_ACTIONS = {
    "POINTING": ("Aim (palm anchor)", SKY),
    "THUMB TAP": ("Left click", MINT),
    "PINCH": ("Drag / Tip tap", MINT),
    "PEACE": ("Right click (V)", AMBER),
    "OPEN HAND": ("1-Slide / Scroll", VIOLET),
    "APP SWITCH": ("Switch apps (L/R)", CYAN),
    "THUMBS UP": ("Left click (alt)", MINT),
    "THREE FINGERS": ("Middle click", VIOLET),
    "ROCK ON": ("Double click", SKY),
    "SHAKA": ("Play / pause", CYAN),
    "OK SIGN": ("Mute / unmute", AMBER),
    "CLOSED FIST": ("Lock cursor", MUTED),
}


def configure_glass_style(root: tk.Tk) -> None:
    root.configure(bg=BG)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure("App.TFrame", background=BG)
    style.configure("Glass.TFrame", background=SURFACE)
    style.configure("GlassAlt.TFrame", background=SURFACE_ALT)
    style.configure("GlassInner.TFrame", background=SURFACE_CARD)

    style.configure(
        "Brand.TLabel",
        background=SURFACE,
        foreground=TEXT,
        font=("Segoe UI", 15, "bold"),
    )
    style.configure(
        "Subtitle.TLabel",
        background=SURFACE,
        foreground="#8fb3d4",
        font=("Segoe UI", 9),
    )
    style.configure(
        "CardTitle.TLabel",
        background=SURFACE,
        foreground=TEXT,
        font=("Segoe UI", 10, "bold"),
    )
    style.configure(
        "InnerTitle.TLabel",
        background=SURFACE_CARD,
        foreground=CYAN,
        font=("Segoe UI", 8, "bold"),
    )
    style.configure(
        "InnerBody.TLabel",
        background=SURFACE_CARD,
        foreground=TEXT,
        font=("Segoe UI", 8),
    )
    style.configure(
        "InnerMuted.TLabel",
        background=SURFACE_CARD,
        foreground=MUTED,
        font=("Segoe UI", 8),
    )
    style.configure(
        "InnerActive.TLabel",
        background=SURFACE_CARD,
        foreground=MINT,
        font=("Segoe UI", 8, "bold"),
    )
    style.configure(
        "Body.TLabel",
        background=SURFACE,
        foreground=TEXT,
        font=("Segoe UI", 9),
    )
    style.configure(
        "Muted.TLabel",
        background=SURFACE,
        foreground=MUTED,
        font=("Segoe UI", 8),
    )
    style.configure(
        "FooterMuted.TLabel",
        background=SURFACE_ALT,
        foreground=MUTED,
        font=("Segoe UI", 9),
    )
    style.configure(
        "Metric.TLabel",
        background=SURFACE,
        foreground=CYAN,
        font=("Segoe UI", 9, "bold"),
    )
    style.configure(
        "Badge.TLabel",
        background=PILL_BG,
        foreground=CYAN,
        font=("Segoe UI", 9, "bold"),
        padding=(10, 6),
    )
    style.configure("Preview.TLabel", background=VIDEO_BG, foreground=TEXT)


class GlassCard(tk.Canvas):
    """Frosted Aurora Liquid Glass panel backed by blurred fluid backdrop."""

    def __init__(
        self,
        backdrop: WaterBackdrop,
        *,
        padding: int = 12,
        tint_rgb: tuple[int, int, int] = (13, 27, 48),
        tint_alpha: float = 0.58,
        style_suffix: str = "",
        **kwargs,
    ):
        super().__init__(
            backdrop,
            background=BG,
            borderwidth=0,
            highlightthickness=0,
            **kwargs,
        )
        self._backdrop = backdrop
        self._padding = padding
        self._tint_rgb = tint_rgb
        self._tint_alpha = tint_alpha
        self._style_suffix = style_suffix
        self._glass_photo: ImageTk.PhotoImage | None = None
        self._bg_item = self.create_image(0, 0, anchor="nw")
        self._shape_ids: list[int] = []
        self._backdrop_pos: tuple[int, int] = (0, 0)
        self._last_render: tuple[int, int, int, int, tuple[int, int]] | None = None
        self._surface_widgets: list = []

        self._style_name = f"GlassCard{style_suffix}.TFrame"
        self._body_bg = SURFACE_ALT if style_suffix == "Alt" else SURFACE
        self._style = ttk.Style(self)
        self._style.configure(self._style_name, background=self._body_bg)
        self.body = ttk.Frame(self, style=self._style_name)
        self._body_id = self.create_window(
            padding, padding, anchor="nw", window=self.body
        )
        self.bind("<Configure>", self._resize)

    def register_surface_widget(self, widget) -> None:
        self._surface_widgets.append(widget)
        if hasattr(widget, "set_surface_bg"):
            widget.set_surface_bg(self._body_bg)

    def set_backdrop_origin(self, x: int, y: int) -> None:
        self._backdrop_pos = (int(x), int(y))

    def refresh_glass(self, width: int | None = None, height: int | None = None) -> None:
        w = max(1, int(width if width is not None else self.winfo_width()))
        h = max(1, int(height if height is not None else self.winfo_height()))
        self._render(w, h)

    def _resize(self, event) -> None:
        width, height = max(1, event.width), max(1, event.height)
        self._render(width, height)

    def _render(self, width: int, height: int) -> None:
        bx, by = self._backdrop_pos
        tex_size = self._backdrop._texture_size
        render_key = (bx, by, width, height, tex_size)
        if self._last_render == render_key:
            return
        self._last_render = render_key

        for item in self._shape_ids:
            self.delete(item)
        self._shape_ids.clear()

        photo, center_hex = self._backdrop.render_glass_card(
            bx,
            by,
            width,
            height,
            radius=22,
            tint_rgb=self._tint_rgb,
            tint_alpha=self._tint_alpha,
        )
        if photo is not None:
            self._glass_photo = photo
            self.itemconfigure(self._bg_item, image=self._glass_photo)
            self._apply_surface_tone(center_hex)
        else:
            inset = 1
            radius = min(20, max(6, min(width, height) // 4))
            x1, y1 = inset, inset
            x2, y2 = max(inset + 2, width - inset), max(inset + 2, height - inset)
            points = (
                x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
                x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
                x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
            )
            self._shape_ids.append(
                self.create_polygon(
                    *points,
                    smooth=True,
                    splinesteps=16,
                    fill=self._body_bg,
                    outline=STROKE,
                    width=1,
                )
            )

        available_width = max(1, width - self._padding * 2)
        available_height = max(1, height - self._padding * 2)
        self.itemconfigure(self._body_id, width=available_width, height=available_height)
        self.tag_raise(self._body_id)

    def _apply_surface_tone(self, hex_color: str) -> None:
        if hex_color == self._body_bg:
            return
        self._body_bg = hex_color
        self._style.configure(self._style_name, background=hex_color)
        for widget in self._surface_widgets:
            if hasattr(widget, "set_surface_bg"):
                widget.set_surface_bg(hex_color)
        for child in self._walk_children(self.body):
            if isinstance(child, ttk.Label):
                st = str(child.cget("style") or "")
                if st in ("Brand.TLabel", "Subtitle.TLabel", "CardTitle.TLabel",
                          "Body.TLabel", "Muted.TLabel", "Metric.TLabel",
                          "FooterMuted.TLabel"):
                    child.configure(background=hex_color)
            elif isinstance(child, ttk.Frame):
                st = str(child.cget("style") or "")
                if st in ("Glass.TFrame", "GlassAlt.TFrame"):
                    child.configure(style=self._style_name)

    @classmethod
    def _walk_children(cls, widget) -> list:
        found = []
        for child in widget.winfo_children():
            found.append(child)
            found.extend(cls._walk_children(child))
        return found


class MiniVideoWindow(tk.Toplevel):
    """Draggable always-on-top Mini PiP video window shown when main app is closed."""

    WIDTH = 368
    HEIGHT = 308

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_expand,
        on_quit,
        on_toggle_camera,
        on_toggle_mouse,
        on_toggle_mirror,
        on_toggle_wispr=None,
        on_cycle_wispr_lang=None,
    ) -> None:
        super().__init__(parent)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=CYAN)
        apply_window_clear_glass(self, alpha=0.92)

        screen_w = max(800, self.winfo_screenwidth())
        screen_h = max(600, self.winfo_screenheight())
        pos_x = max(12, screen_w - self.WIDTH - 24)
        pos_y = max(12, screen_h - self.HEIGHT - 64)
        self.geometry(f"{self.WIDTH}x{self.HEIGHT}+{pos_x}+{pos_y}")

        self._drag_origin: tuple[int, int] | None = None

        shell = tk.Frame(self, bg=SURFACE_CARD, padx=8, pady=7)
        shell.pack(fill="both", expand=True, padx=1, pady=1)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(1, weight=1)

        # Draggable header bar
        header = tk.Frame(shell, bg=SURFACE_CARD, cursor="fleur")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        header.columnconfigure(1, weight=1)
        header.bind("<ButtonPress-1>", self._start_drag)
        header.bind("<B1-Motion>", self._do_drag)

        self._dot = tk.Canvas(header, width=10, height=10, bg=SURFACE_CARD, highlightthickness=0)
        self._dot.grid(row=0, column=0, padx=(0, 6))
        self._dot_id = self._dot.create_oval(1, 1, 9, 9, fill="#475569", outline="")

        self._title_lbl = tk.Label(
            header,
            text=f"{ASSISTANT_NAME} Mini · Standby",
            bg=SURFACE_CARD,
            fg=TEXT,
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        )
        self._title_lbl.grid(row=0, column=1, sticky="ew")
        self._title_lbl.bind("<ButtonPress-1>", self._start_drag)
        self._title_lbl.bind("<B1-Motion>", self._do_drag)

        self.expand_button = PillButton(
            header,
            text="Expand",
            command=on_expand,
            variant="primary",
            surface_bg=SURFACE_CARD,
            width=64,
            height=22,
            font=("Segoe UI", 7, "bold"),
        )
        self.expand_button.grid(row=0, column=2, padx=(6, 4))

        self.quit_button = PillButton(
            header,
            text="✕",
            command=on_quit,
            variant="secondary",
            surface_bg=SURFACE_CARD,
            width=28,
            height=22,
            font=("Segoe UI", 8, "bold"),
        )
        self.quit_button.grid(row=0, column=3)

        # Mini live video label
        self.preview_label = ttk.Label(shell, text="", anchor="center", style="Preview.TLabel")
        self.preview_label.grid(row=1, column=0, sticky="nsew")

        # Compact desktop-style live caption strip inside Mini PiP
        self.caption_label = tk.Label(
            shell,
            text="STANDBY  ·  Hold hand in camera",
            bg=PILL_BG,
            fg=SKY,
            font=("Segoe UI", 8, "bold"),
            anchor="w",
            padx=8,
            pady=3,
        )
        self.caption_label.grid(row=2, column=0, sticky="ew", pady=(5, 0))

        # Small OpenWhispr bar (language cycle + mic toggle + live transcript)
        wispr_bar = tk.Frame(shell, bg=SURFACE_CARD)
        wispr_bar.grid(row=3, column=0, sticky="ew", pady=(5, 0))
        wispr_bar.columnconfigure(2, weight=1)

        self.wispr_lang_button = PillButton(
            wispr_bar,
            text="EN (IN)",
            command=on_cycle_wispr_lang or (lambda: None),
            variant="secondary",
            surface_bg=SURFACE_CARD,
            width=64,
            height=22,
            font=("Segoe UI", 7, "bold"),
        )
        self.wispr_lang_button.grid(row=0, column=0, padx=(0, 4))

        self.wispr_button = PillButton(
            wispr_bar,
            text="Listener",
            command=on_toggle_wispr or (lambda: None),
            variant="primary",
            surface_bg=SURFACE_CARD,
            width=56,
            height=22,
            font=("Segoe UI", 7, "bold"),
        )
        self.wispr_button.grid(row=0, column=1, padx=(0, 6))

        self.wispr_text_label = tk.Label(
            wispr_bar,
            text="Listener ready…",
            bg=PILL_BG,
            fg=MUTED,
            font=("Segoe UI", 8),
            anchor="w",
            padx=7,
            pady=2,
        )
        self.wispr_text_label.grid(row=0, column=2, sticky="ew")

        # Bottom quick controls
        controls = tk.Frame(shell, bg=SURFACE_CARD)
        controls.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        controls.columnconfigure(1, weight=1)

        self.cam_button = PillButton(
            controls,
            text="Cam ON",
            command=on_toggle_camera,
            variant="secondary",
            surface_bg=SURFACE_CARD,
            width=74,
            height=24,
            font=("Segoe UI", 8, "bold"),
        )
        self.cam_button.grid(row=0, column=0, sticky="w")

        self.mouse_switch = IOSToggleSwitch(
            controls,
            label="Mouse",
            initial=False,
            command=on_toggle_mouse,
            surface_bg=SURFACE_CARD,
            on_color=MINT,
        )
        self.mouse_switch.grid(row=0, column=1, sticky="e", padx=(0, 8))

        self.mirror_switch = IOSToggleSwitch(
            controls,
            label="Mirror",
            initial=True,
            command=on_toggle_mirror,
            surface_bg=SURFACE_CARD,
            on_color=CYAN,
        )
        self.mirror_switch.grid(row=0, column=2, sticky="e")

    def _start_drag(self, event) -> None:
        self._drag_origin = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _do_drag(self, event) -> None:
        if self._drag_origin is None:
            return
        x = event.x_root - self._drag_origin[0]
        y = event.y_root - self._drag_origin[1]
        self.geometry(f"+{x}+{y}")

    def sync_status(
        self,
        *,
        cam_on: bool,
        mouse_on: bool,
        mirror_on: bool,
        gesture_text: str,
        wispr_open: bool = False,
        wispr_lang: str = DEFAULT_WISPR_LANGUAGE,
        wispr_text: str = "",
    ) -> None:
        short_label = gesture_text.split("·")[0].strip() if gesture_text else "Standby"
        lang_tag = get_wispr_language_label(wispr_lang, short=True)
        snippet = (wispr_text or ("Listening…" if wispr_open else "Listener ready…")).strip()
        if len(snippet) > 36:
            snippet = snippet[-36:]
        sync_key = (cam_on, mouse_on, mirror_on, short_label, gesture_text, wispr_open, lang_tag, snippet)
        if getattr(self, "_last_sync", None) == sync_key:
            return
        self._last_sync = sync_key
        self._dot.itemconfigure(self._dot_id, fill=MINT if cam_on else "#475569")
        self.cam_button.configure(text="Cam OFF" if cam_on else "Cam ON")
        self.mouse_switch.configure(state="normal" if cam_on else "disabled")
        self.mouse_switch.set(mouse_on)
        self.mirror_switch.set(mirror_on)
        self._title_lbl.configure(text=f"Mini · {short_label}")
        self.caption_label.configure(
            text=gesture_text or "STANDBY  ·  Hold hand in camera",
            fg=MINT if gesture_text.startswith("Picked:") else SKY,
        )
        self.wispr_lang_button.configure(text=lang_tag)
        self.wispr_button.configure(text="Stop" if wispr_open else "Listener")
        self.wispr_text_label.configure(
            text=snippet,
            fg=TEXT if (wispr_open or wispr_text) else MUTED,
        )


class LiquidGlassWindow(DetectionWindow):
    """Minimal, responsive Aurora Liquid Glass interface for GestureFlow AI."""

    def _build(self) -> None:
        self._video_bg_rgb = (8, 18, 32)
        self._frame_corner_radius = 18
        self._overlays_use_normalized = True
        self.mirror_preview = True
        self._expo_fullscreen = False
        self._mini_mode = False
        self._hidden_to_tray = False
        self._resume_camera_on_restore = False
        self._voice_wake_enabled = True
        self._mini_window: MiniVideoWindow | None = None
        self._expo_guide_window = None
        self._tray_hint_shown = False
        self._instance_guard: SingleInstanceGuard | None = None
        ico_candidate = get_app_root() / ICON_REL_ICO
        self.tray_voice = TrayVoiceController(
            enable_voice=True,
            autostart_enabled=is_windows_autostart_enabled(),
            icon_path=str(ico_candidate) if ico_candidate.is_file() else None,
        )
        self.tray_voice.start()
        self.wispr_waveform_overlay = WisprWaveformOverlay(self.parent)
        self._wispr_wave_after_id: str | None = None
        self._smoothed_landmarks: dict[int, tuple[np.ndarray, float]] = {}
        self._last_overlay_mirror: bool = self.mirror_preview
        self._active_info_tab = "tune"
        self._last_specs_refresh = 0.0
        self._gesture_row_labels: dict[str, ttk.Label] = {}
        self._passive_picked_gesture: str = ""
        self._passive_picked_action: str = ""
        self._passive_picked_at: float = 0.0
        self._passive_last_live: str = "UNKNOWN"

        self._camera_scan_results = queue.SimpleQueue()
        self._camera_scan_running = False
        self._initial_camera_scan_done = False
        self._open_camera_menu_after_scan = False
        self._camera_notice_override = ""
        apply_window_clear_glass(self.parent, alpha=0.94)
        self.configure(style="App.TFrame")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        backdrop = WaterBackdrop(self)
        self.water_backdrop = backdrop
        backdrop.grid(row=0, column=0, sticky="nsew")

        # --- Minimal Header Glass Card ---
        header = GlassCard(
            backdrop,
            padding=9,
            tint_rgb=(16, 46, 82),
            tint_alpha=0.28,
            style_suffix="Header",
        )
        header.body.columnconfigure(1, weight=1)

        brand = ttk.Frame(header.body, style="Glass.TFrame")
        brand.grid(row=0, column=0, sticky="w")
        self._brand_frame = brand
        ttk.Label(brand, text="GestureFlow AI", style="Brand.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            brand,
            text=f"Powered by {ASSISTANT_NAME} · {ASSISTANT_TAGLINE} · v{APP_VERSION}",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        self._island_pill = DynamicIslandPill(header.body, width=360, height=38)
        self._island_pill.grid(row=0, column=1, padx=(12, 12))
        header.register_surface_widget(self._island_pill)

        header_actions = ttk.Frame(header.body, style="Glass.TFrame")
        header_actions.grid(row=0, column=2, sticky="e")
        self.power_all_button = PillButton(
            header_actions,
            text="Start All",
            command=self._toggle_all_power,
            variant="primary",
            width=92,
            height=30,
        )
        self.power_all_button.grid(row=0, column=0, sticky="e", padx=(0, 8))
        header.register_surface_widget(self.power_all_button)

        self.toggle_button = PillButton(
            header_actions,
            text="Turn Camera ON",
            command=self._toggle_camera,
            variant="secondary",
            width=128,
            height=30,
        )
        self.toggle_button.grid(row=0, column=1, sticky="e", padx=(0, 8))
        header.register_surface_widget(self.toggle_button)

        self.expo_mode_button = PillButton(
            header_actions,
            text="Fullscreen",
            command=self._toggle_expo_mode,
            variant="secondary",
            width=94,
            height=30,
        )
        self.expo_mode_button.grid(row=0, column=2, sticky="e", padx=(0, 8))
        header.register_surface_widget(self.expo_mode_button)

        self.settings_button = PillButton(
            header_actions,
            text="⚙ Settings",
            command=lambda: self._select_info_tab("tune"),
            variant="secondary",
            width=92,
            height=30,
        )
        self.settings_button.grid(row=0, column=3, sticky="e")
        header.register_surface_widget(self.settings_button)

        # --- Clean Viewport Glass Card ---
        preview = GlassCard(
            backdrop,
            padding=12,
            tint_rgb=(12, 38, 68),
            tint_alpha=0.26,
            style_suffix="Preview",
        )
        preview.body.columnconfigure(0, weight=1)
        preview.body.rowconfigure(1, weight=1)
        preview_header = ttk.Frame(preview.body, style="Glass.TFrame")
        preview_header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        preview_header.columnconfigure(0, weight=1)
        ttk.Label(preview_header, text="Camera Feed", style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )

        source_controls = ttk.Frame(preview_header, style="Glass.TFrame")
        source_controls.grid(row=0, column=1, sticky="e", padx=(8, 10))
        self.camera_source_var = tk.StringVar(
            master=self, value=f"Camera {self.camera.camera_index}"
        )
        self.camera_source_box = PillDropdown(
            source_controls,
            textvariable=self.camera_source_var,
            values=(f"Camera {self.camera.camera_index}",),
            width=100,
            height=26,
            on_select=lambda _val: self._select_camera_input(),
        )
        self.camera_source_box.grid(row=0, column=0, sticky="e")
        preview.register_surface_widget(self.camera_source_box)

        self.camera_scan_button = PillButton(
            source_controls,
            text="Find",
            command=self._scan_camera_inputs,
            variant="secondary",
            width=52,
            height=26,
        )
        self.camera_scan_button.grid(row=0, column=1, sticky="e", padx=(6, 0))
        preview.register_surface_widget(self.camera_scan_button)

        self.mirror_switch = IOSToggleSwitch(
            preview_header,
            label="Mirror",
            initial=True,
            command=self._toggle_mirror_preview,
            on_color=CYAN,
        )
        self.mirror_switch.grid(row=0, column=2, sticky="e", padx=(0, 10))
        preview.register_surface_widget(self.mirror_switch)

        self.noise_cleaner_switch = IOSToggleSwitch(
            preview_header,
            label="Denoise",
            initial=False,
            command=self._toggle_noise_cleaner,
            on_color=VIOLET,
        )
        self.noise_cleaner_switch.grid(row=0, column=3, sticky="e")
        preview.register_surface_widget(self.noise_cleaner_switch)

        self.preview_label = ttk.Label(
            preview.body,
            text="",
            anchor="center",
            style="Preview.TLabel",
        )
        self.preview_label.grid(row=1, column=0, sticky="nsew")

        # --- Minimal Sidebar Glass Card ---
        hand_card = self._build_sidebar_card(backdrop)

        # --- Clean Footer Bar ---
        footer = GlassCard(
            backdrop,
            padding=8,
            tint_rgb=(14, 42, 76),
            tint_alpha=0.26,
            style_suffix="Alt",
        )
        footer.body.columnconfigure(0, weight=1)
        self.notice_value = ttk.Label(
            footer.body,
            text="Ready  ·  Turn camera on to begin",
            style="FooterMuted.TLabel",
            anchor="w",
        )
        self.notice_value.grid(row=0, column=0, sticky="ew")

        self.expo_info_button = PillButton(
            footer.body,
            text="Guide",
            command=self._open_expo_guide,
            variant="secondary",
            width=68,
            height=26,
        )
        self.expo_info_button.grid(row=0, column=1, sticky="e", padx=(6, 0))
        footer.register_surface_widget(self.expo_info_button)

        self.mini_mode_button = PillButton(
            footer.body,
            text="Mini View",
            command=self._enter_mini_mode,
            variant="secondary",
            width=80,
            height=26,
        )
        self.mini_mode_button.grid(row=0, column=2, sticky="e", padx=(6, 0))
        footer.register_surface_widget(self.mini_mode_button)

        self.share_button = PillButton(
            footer.body,
            text="Share File",
            command=self._open_device_share,
            variant="secondary",
            width=84,
            height=26,
        )
        self.share_button.grid(row=0, column=3, sticky="e", padx=(6, 0))
        footer.register_surface_widget(self.share_button)

        self.quit_button = PillButton(
            footer.body,
            text="Exit",
            command=self._on_close,
            variant="secondary",
            width=58,
            height=26,
        )
        self.quit_button.grid(row=0, column=4, sticky="e", padx=(6, 0))
        footer.register_surface_widget(self.quit_button)

        self._header_card = header
        self._preview_card = preview
        self._hand_card = hand_card
        self._footer_card = footer

        self._header_window_id = backdrop.create_window(12, 12, anchor="nw", window=header)
        self._preview_window_id = backdrop.create_window(12, 92, anchor="nw", window=preview)
        self._hand_window_id = backdrop.create_window(700, 92, anchor="nw", window=hand_card)
        self._footer_window_id = backdrop.create_window(12, 640, anchor="nw", window=footer)
        backdrop.bind("<Configure>", self._layout_main, add="+")

        try:
            self.parent.bind("<F11>", lambda _e: self._toggle_expo_mode())
            self.parent.bind("<Escape>", lambda _e: self._exit_expo_mode())
            self.parent.bind("<Control-Alt-a>", lambda _e: self._restore_from_tray(to_mini=False))
            self.parent.bind("<Control-Alt-s>", lambda _e: self._hide_to_tray())
            self.parent.bind("<Control-Alt-m>", lambda _e: self._restore_from_tray(to_mini=True))
            self.parent.bind("<Control-Alt-w>", lambda _e: self._toggle_wispr_dictation())
            self.parent.bind("<Unmap>", self._on_parent_unmap, add="+")
            self.parent.bind("<Map>", self._on_parent_map, add="+")
        except Exception:
            pass
        self.after(100, self._poll_camera_scan)
        self.after(140, self._poll_tray_voice)
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            self.after(240, self._maybe_start_initial_camera_scan)

    def _build_sidebar_card(self, parent: WaterBackdrop) -> GlassCard:
        card = GlassCard(
            parent,
            padding=13,
            tint_rgb=(15, 44, 80),
            tint_alpha=0.28,
            style_suffix="Sidebar",
        )
        card.body.columnconfigure(0, weight=1)
        card.body.rowconfigure(3, weight=1)

        # Row 0: Minimal header + Reset pill
        top_row = ttk.Frame(card.body, style="Glass.TFrame")
        top_row.grid(row=0, column=0, sticky="ew")
        top_row.columnconfigure(0, weight=1)
        ttk.Label(top_row, text="Controls", style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        reset_btn = PillButton(
            top_row,
            text="Reset",
            command=self._reset_tuning_defaults,
            variant="secondary",
            width=56,
            height=24,
        )
        reset_btn.grid(row=0, column=1, sticky="e")
        card.register_surface_widget(reset_btn)

        # Row 1: Single live gesture / status pill (zero duplicate status lines)
        self.gesture_badge = ttk.Label(
            card.body,
            text="Standby  ·  Turn camera on",
            style="Badge.TLabel",
            anchor="center",
        )
        self.gesture_badge.grid(row=1, column=0, sticky="ew", pady=(6, 6))
        # Aliases keep MainWindow / toggle hooks cleanly writing to one spot.
        self.hand_info = self.gesture_badge
        self.gesture_control_info = self.gesture_badge

        # Row 2: Clean control strip (Start AI | Stop AI | Mouse toggle)
        buttons = ttk.Frame(card.body, style="Glass.TFrame")
        buttons.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        buttons.columnconfigure((0, 1), weight=1)
        self.start_hand_button = PillButton(
            buttons,
            text="Start AI",
            command=lambda: self._set_detector(self._hand_kind(), True),
            variant="primary",
            state="disabled",
            height=28,
        )
        self.start_hand_button.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        card.register_surface_widget(self.start_hand_button)

        self.stop_hand_button = PillButton(
            buttons,
            text="Stop AI",
            command=lambda: self._set_detector(self._hand_kind(), False),
            variant="secondary",
            state="disabled",
            height=28,
        )
        self.stop_hand_button.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        card.register_surface_widget(self.stop_hand_button)

        self.gesture_control_button = IOSToggleSwitch(
            buttons,
            label="Mouse",
            initial=False,
            command=self._toggle_gesture_control,
            on_color=MINT,
        )
        self.gesture_control_button.configure(state="disabled")
        self.gesture_control_button.grid(row=0, column=2, sticky="e")
        card.register_surface_widget(self.gesture_control_button)

        # Row 3: 5-tab workspace (OpenWhispr | Settings | Gestures | System | Privacy)
        info_panel = ttk.Frame(card.body, style="GlassInner.TFrame", padding=8)
        info_panel.grid(row=3, column=0, sticky="nsew")
        info_panel.columnconfigure(0, weight=1)
        info_panel.rowconfigure(1, weight=1)

        self._info_segmented = SegmentedPill(
            info_panel,
            options=(
                ("wispr", "Listener"),
                ("tune", "Settings"),
                ("gestures", "Gestures"),
                ("specs", "System"),
                ("privacy", "Privacy"),
            ),
            initial="wispr",
            height=26,
            surface_bg=SURFACE_CARD,
            on_select=self._select_info_tab,
        )
        self._info_segmented.grid(row=0, column=0, sticky="ew", pady=(0, 6))

        self._tab_frames: dict[str, ttk.Frame] = {}

        # Tab 1: OpenWhispr Voice & Spacious 101-Language Search Bar (Main clean view)
        wispr_tab = ttk.Frame(info_panel, style="GlassInner.TFrame")
        wispr_tab.columnconfigure(0, weight=1)

        wispr_hdr = ttk.Frame(wispr_tab, style="GlassInner.TFrame")
        wispr_hdr.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        wispr_hdr.columnconfigure(0, weight=1)
        ttk.Label(
            wispr_hdr,
            text=f'{ASSISTANT_NAME} VOICE ("ARISE" / "OPEN LISTENER") & TRAY',
            style="InnerTitle.TLabel",
        ).grid(row=0, column=0, sticky="w")
        self.voice_status_label = ttk.Label(
            wispr_hdr,
            text="● Voice Ready",
            style="InnerActive.TLabel",
            anchor="e",
        )
        self.voice_status_label.grid(row=0, column=1, sticky="e")

        voice_row = ttk.Frame(wispr_tab, style="GlassInner.TFrame")
        voice_row.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        voice_row.columnconfigure(0, weight=1)
        self.voice_wake_switch = IOSToggleSwitch(
            voice_row,
            label="Voice Wake",
            initial=True,
            command=self._toggle_voice_wake,
            surface_bg=SURFACE_CARD,
            on_color=CYAN,
        )
        self.voice_wake_switch.grid(row=0, column=0, sticky="w")

        self.wispr_button = PillButton(
            voice_row,
            text="Open Listener",
            command=self._toggle_wispr_dictation,
            variant="primary",
            surface_bg=SURFACE_CARD,
            width=88,
            height=26,
        )
        self.wispr_button.grid(row=0, column=1, sticky="e", padx=(0, 6))

        self.tray_hide_button = PillButton(
            voice_row,
            text="Tray Hide",
            command=self._hide_to_tray,
            variant="secondary",
            surface_bg=SURFACE_CARD,
            width=80,
            height=26,
        )
        self.tray_hide_button.grid(row=0, column=2, sticky="e")

        # --- OpenWhispr Language Search Bar + Scrollable 101-Language Grid ---
        self._wispr_lang_frame = ttk.Frame(wispr_tab, style="GlassInner.TFrame")
        self._wispr_lang_frame.columnconfigure(0, weight=1)
        self._wispr_lang_frame.rowconfigure(2, weight=1)

        self._wispr_primary_lang = tk.StringVar(master=self, value=DEFAULT_WISPR_LANGUAGE)
        self._wispr_secondary_lang = tk.StringVar(master=self, value="hinglish")
        self._wispr_search_placeholder = f"Search {len(WISPR_LANGUAGE_MODES)} languages (English default)…"
        self._wispr_search_placeholder_active = True

        lang_header = ttk.Frame(self._wispr_lang_frame, style="GlassInner.TFrame")
        lang_header.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        lang_header.columnconfigure(1, weight=1)

        ttk.Label(
            lang_header,
            text="WHISPR LANGUAGE",
            style="InnerTitle.TLabel",
        ).grid(row=0, column=0, sticky="w")

        self._wispr_active_badge = ttk.Label(
            lang_header,
            text=get_wispr_language_label(DEFAULT_WISPR_LANGUAGE),
            style="InnerMuted.TLabel",
            anchor="e",
        )
        self._wispr_active_badge.grid(row=0, column=1, sticky="ew", padx=(6, 6))

        self._wispr_toggle_btn = PillButton(
            lang_header,
            text="↔ Hinglish",
            command=self._toggle_wispr_primary_secondary,
            variant="secondary",
            surface_bg=SURFACE_CARD,
            width=82,
            height=20,
            font=("Segoe UI", 7, "bold"),
        )
        self._wispr_toggle_btn.grid(row=0, column=2, sticky="e")

        search_frame = ttk.Frame(self._wispr_lang_frame, style="GlassInner.TFrame")
        search_frame.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        search_frame.columnconfigure(1, weight=1)

        self._wispr_search_icon = tk.Canvas(
            search_frame,
            width=22,
            height=22,
            bg="#081324",
            highlightthickness=1,
            highlightbackground=DIVIDER,
            bd=0,
            cursor="hand2",
        )
        self._wispr_search_icon.create_oval(5, 5, 14, 14, outline=CYAN, width=1.7)
        self._wispr_search_icon.create_line(13, 13, 18, 18, fill=CYAN, width=1.9, capstyle=tk.ROUND)
        self._wispr_search_icon.grid(row=0, column=0, sticky="w", padx=(0, 5))
        self._wispr_search_icon.bind("<Button-1>", lambda _e: self._wispr_lang_search.focus_set())

        self._wispr_lang_search = tk.Entry(
            search_frame,
            bg="#081324",
            fg=MUTED,
            insertbackground="#22d3ee",
            font=("Segoe UI", 9),
            relief="flat",
            borderwidth=1,
            highlightthickness=1,
            highlightbackground=DIVIDER,
            highlightcolor=CYAN,
        )
        self._wispr_lang_search.grid(row=0, column=1, sticky="ew", ipady=3)
        self._wispr_lang_search.insert(0, self._wispr_search_placeholder)
        self._wispr_lang_search.bind("<FocusIn>", self._on_wispr_search_focus_in)
        self._wispr_lang_search.bind("<FocusOut>", self._on_wispr_search_focus_out)
        self._wispr_lang_search.bind("<KeyRelease>", lambda _e: self._filter_wispr_languages())
        self._wispr_lang_search.bind("<Return>", self._on_wispr_search_enter)

        self._wispr_search_count_lbl = ttk.Label(
            search_frame,
            text=f"{len(WISPR_LANGUAGE_MODES)}",
            style="InnerMuted.TLabel",
        )
        self._wispr_search_count_lbl.grid(row=0, column=2, padx=(6, 4))

        self._wispr_search_clear_btn = PillButton(
            search_frame,
            text="All",
            command=self._reset_wispr_search,
            variant="secondary",
            surface_bg=SURFACE_CARD,
            width=38,
            height=24,
            font=("Segoe UI", 7, "bold"),
        )
        self._wispr_search_clear_btn.grid(row=0, column=3, sticky="e")

        list_wrap = ttk.Frame(self._wispr_lang_frame, style="GlassInner.TFrame")
        list_wrap.grid(row=2, column=0, sticky="nsew")
        list_wrap.columnconfigure(0, weight=1)
        list_wrap.rowconfigure(0, weight=1)

        self._wispr_lang_canvas = tk.Canvas(
            list_wrap,
            height=190,
            bg=SURFACE_CARD,
            highlightthickness=0,
            bd=0,
        )
        self._wispr_lang_canvas.grid(row=0, column=0, sticky="nsew")

        self._wispr_lang_scroll = ttk.Scrollbar(
            list_wrap,
            orient="vertical",
            command=self._wispr_lang_canvas.yview,
        )
        self._wispr_lang_scroll.grid(row=0, column=1, sticky="ns")
        self._wispr_lang_canvas.configure(yscrollcommand=self._wispr_lang_scroll.set)

        self._wispr_lang_list_frame = tk.Frame(self._wispr_lang_canvas, bg=SURFACE_CARD)
        self._wispr_lang_list_frame.columnconfigure(0, weight=1)
        self._wispr_lang_list_frame.columnconfigure(1, weight=1)
        self._wispr_lang_canvas_window = self._wispr_lang_canvas.create_window(
            (0, 0), window=self._wispr_lang_list_frame, anchor="nw"
        )
        self._wispr_lang_list_frame.bind("<Configure>", self._sync_wispr_scroll_region)
        self._wispr_lang_canvas.bind("<Configure>", self._on_wispr_canvas_resize)
        self._wispr_lang_canvas.bind("<MouseWheel>", self._on_wispr_mousewheel)

        self._wispr_empty_label = ttk.Label(
            self._wispr_lang_list_frame,
            text="No matching language — click 'All' to scan all languages.",
            style="InnerMuted.TLabel",
        )

        self._wispr_lang_buttons: dict[str, PillButton] = {}
        self._build_wispr_lang_list()
        self._filter_wispr_languages()

        self._wispr_lang_frame.grid(row=2, column=0, sticky="nsew", pady=(2, 0))
        wispr_tab.rowconfigure(2, weight=1)
        self._tab_frames["wispr"] = wispr_tab

        # Tab 2: Settings (Scroll Mode + 4 sliders + Middle Click)
        tune_tab = ttk.Frame(info_panel, style="GlassInner.TFrame")
        tune_tab.columnconfigure((0, 1), weight=1)

        ttk.Label(
            tune_tab,
            text="OPEN-PALM SCROLL MODE",
            style="InnerTitle.TLabel",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 3))

        self.scroll_mode_var = tk.StringVar(master=self, value="page")
        self.scroll_mode_selector = SegmentedPill(
            tune_tab,
            options=(("page", "1-Slide / Page"), ("smooth", "Smooth Scroll")),
            initial="page",
            height=26,
            surface_bg=SURFACE_CARD,
            active_fill=MINT,
            active_outline="#a7f3d0",
            on_select=self._on_scroll_mode_select,
        )
        self.scroll_mode_selector.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        self.cursor_speed_slider = MonochromeSlider(
            tune_tab,
            label="Cursor Speed",
            min_val=0.5,
            max_val=3.5,
            initial=1.90,
            fmt="{:.2f}x",
            bg_color=SURFACE_CARD,
            accent_color=SKY,
            on_change=lambda v: self._apply_tuning(cursor_gain=v),
        )
        self.cursor_speed_slider.grid(row=2, column=0, sticky="ew", padx=(0, 8), pady=(0, 6))

        self.cursor_response_slider = MonochromeSlider(
            tune_tab,
            label="Response",
            min_val=10.0,
            max_val=100.0,
            initial=66.0,
            fmt="{:.0f}%",
            bg_color=SURFACE_CARD,
            accent_color=MINT,
            on_change=lambda v: self._apply_tuning(cursor_smoothing=v / 100.0),
        )
        self.cursor_response_slider.grid(row=2, column=1, sticky="ew", padx=(8, 0), pady=(0, 6))

        self.scroll_speed_slider = MonochromeSlider(
            tune_tab,
            label="Scroll Step",
            min_val=0.4,
            max_val=3.0,
            initial=1.0,
            fmt="{:.2f}x",
            bg_color=SURFACE_CARD,
            accent_color=VIOLET,
            on_change=lambda v: self._apply_tuning(scroll_speed=v),
        )
        self.scroll_speed_slider.grid(row=3, column=0, sticky="ew", padx=(0, 8), pady=(0, 8))

        self.ai_smooth_slider = MonochromeSlider(
            tune_tab,
            label="AI Stability",
            min_val=0.0,
            max_val=90.0,
            initial=45.0,
            fmt="{:.0f}%",
            bg_color=SURFACE_CARD,
            accent_color=AMBER,
            on_change=lambda v: self._apply_tuning(landmark_smoothing=v / 100.0),
        )
        self.ai_smooth_slider.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(0, 8))

        tk.Frame(tune_tab, height=1, bg=DIVIDER).grid(
            row=4, column=0, columnspan=2, sticky="ew", pady=(0, 6)
        )

        ttk.Label(
            tune_tab,
            text="MIDDLE CLICK ACTION",
            style="InnerTitle.TLabel",
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 4))

        mid_row = ttk.Frame(tune_tab, style="GlassInner.TFrame")
        mid_row.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        mid_row.columnconfigure(0, weight=1)
        self.middle_click_var = tk.StringVar(master=self, value="THREE FINGERS")
        self.middle_click_selector = SegmentedPill(
            mid_row,
            options=(("THREE FINGERS", "3 Fingers"), ("OK SIGN", "OK"), ("ROCK ON", "Rock On")),
            initial="THREE FINGERS",
            height=26,
            surface_bg=SURFACE_CARD,
            active_fill=VIOLET,
            active_outline="#ddd6fe",
            on_select=self._on_middle_click_select,
        )
        self.middle_click_selector.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.middle_click_button = PillButton(
            mid_row,
            text="Test Click",
            command=self._trigger_middle_click_action,
            variant="primary",
            surface_bg=SURFACE_CARD,
            width=86,
            height=26,
        )
        self.middle_click_button.grid(row=0, column=1, sticky="e")

        self._tab_frames["tune"] = tune_tab

        # Tab 2: Clean Gesture Reference with live highlighting
        gestures_tab = ttk.Frame(info_panel, style="GlassInner.TFrame")
        gestures_tab.columnconfigure((0, 1), weight=1)
        gesture_rows = (
            ("POINTING", "Aim (palm anchor)"),
            ("THUMB TAP", "Left click (tap 1st)"),
            ("PINCH", "Drag / Tip click"),
            ("PEACE", "Right click (V)"),
            ("OPEN HAND", "1-Slide / Scroll"),
            ("CLOSED FIST", "Lock cursor"),
            ("THREE FINGERS", "Middle click"),
            ("ROCK ON", "Double click"),
            ("SHAKA", "Play / pause"),
            ("OK SIGN", "Mute audio"),
            ("APP SWITCH", "Switch apps (L/R)"),
            ("THUMBS UP", "Left click (alt)"),
        )
        for row_idx, (pose, action) in enumerate(gesture_rows):
            col_group = 0 if row_idx < 6 else 1
            r = row_idx if row_idx < 6 else row_idx - 6
            lbl = ttk.Label(
                gestures_tab,
                text=f"●  {pose.title()}\n    {action}",
                style="InnerBody.TLabel",
                justify="left",
            )
            lbl.grid(
                row=r,
                column=col_group,
                sticky="nw",
                padx=(0, 10 if col_group == 0 else 0),
                pady=4,
            )
            self._gesture_row_labels[pose] = lbl
        self._tab_frames["gestures"] = gestures_tab

        # Tab 3: Clean System & Privacy Specs
        specs_tab = ttk.Frame(info_panel, style="GlassInner.TFrame")
        specs_tab.columnconfigure(1, weight=1)
        self._specs_labels: dict[str, ttk.Label] = {}
        spec_rows = (
            ("assistant", "Assistant", f"{ASSISTANT_NAME} — {ASSISTANT_TAGLINE}"),
            ("session", "Session", "Standby · 0 frames"),
            ("rates", "Speed", "Cam — · View — · AI —"),
            ("model", "Model", "Hybrid 3D Landmarks + FP16"),
            ("input", "Video", "1280×720 · 448px AI"),
            ("share", "Handoff", "Wi-Fi LAN · Consent-gated"),
            ("privacy", "Offline", "100% offline CPU & voice"),
            ("team", "Team · Expo", "Dhruv Gautam & Vansh Chaudhary (@VANSH-MONSTER) · CBSE Expo, Meerut"),
        )
        for row_idx, (key, title, initial) in enumerate(spec_rows):
            ttk.Label(specs_tab, text=title, style="InnerMuted.TLabel").grid(
                row=row_idx, column=0, sticky="nw", padx=(0, 12), pady=7
            )
            val = ttk.Label(
                specs_tab,
                text=initial,
                style="InnerBody.TLabel",
                wraplength=220,
                justify="left",
            )
            val.grid(row=row_idx, column=1, sticky="w", pady=7)
            self._specs_labels[key] = val
        self._tab_frames["specs"] = specs_tab

        # Tab 4: Privacy Policy & Terms and Conditions
        privacy_tab = ttk.Frame(info_panel, style="GlassInner.TFrame")
        privacy_tab.columnconfigure(0, weight=1)
        ttk.Label(
            privacy_tab,
            text="PRIVACY & TERMS AND CONDITIONS",
            style="InnerTitle.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        privacy_points = (
            ("100% Offline & On-Device", "Runs offline on your desktop or phone; camera stops automatically when minimized or hidden to tray."),
            ("Turn On / Off Anytime", "You are always in control—switch Camera, AI, Mouse, Voice, or Background mode ON or OFF whenever you want."),
            ("AES-256-GCM Encrypted & Zero Data Sharing", "Optional LAN transfers & Desktop Bridge payloads use AES-256-GCM encryption + brute-force lockout; nothing is sent to external servers."),
            ("No Face Recording or Tracking", "Your face and body are never stored or identified; frames stay ephemerally in local memory solely for hand control."),
            ("Terms & Conditions", "Provided for touchless productivity and accessibility. Optional Wi-Fi LAN Share Drop only runs on your local network with your explicit approval."),
        )
        for idx, (heading, body_txt) in enumerate(privacy_points, start=1):
            ttk.Label(
                privacy_tab,
                text=f"• {heading}: {body_txt}",
                style="InnerBody.TLabel",
                wraplength=310,
                justify="left",
            ).grid(row=idx, column=0, sticky="w", pady=3)
        self._tab_frames["privacy"] = privacy_tab

        self._select_info_tab("wispr")
        return card

    def _set_all_power(self, enable: bool) -> None:
        """Turn Camera, Hand AI, and Virtual Mouse all ON or all OFF together."""
        cam_on = self.camera.snapshot().state == "on"
        ai_on = self.coordinator.is_enabled(DetectorKind.HAND)
        mouse_on = self.gesture_mouse.active
        if not enable:
            if mouse_on:
                self._toggle_gesture_control()
            if ai_on:
                self._set_detector(self._hand_kind(), False)
            if cam_on:
                self._toggle_camera()
            self.power_all_button.configure(text="Start All", variant="primary")
            self._set_camera_notice("Turned OFF Camera, Hand AI, and Mouse.")
        else:
            if not cam_on:
                self._toggle_camera()
            if not ai_on:
                self._set_detector(self._hand_kind(), True)
            if not mouse_on and self.camera.snapshot().state in ("on", "starting"):
                self._toggle_gesture_control()
            self.power_all_button.configure(text="Stop All", variant="secondary")
            self._set_camera_notice("Started Camera, Hand AI, and Virtual Mouse.")

    def _toggle_all_power(self) -> None:
        """Toggle Camera, Hand AI, and Virtual Mouse together (unified On/Off switch)."""
        cam_on = self.camera.snapshot().state == "on"
        ai_on = self.coordinator.is_enabled(DetectorKind.HAND)
        mouse_on = self.gesture_mouse.active
        self._set_all_power(not (cam_on and ai_on and mouse_on))

    def _on_scroll_mode_select(self, mode_key: str) -> None:
        self.scroll_mode_var.set(mode_key)
        self._apply_tuning(scroll_mode=mode_key)
        desc = "1-Slide / Page step" if mode_key == "page" else "Smooth continuous scroll"
        self._set_camera_notice(f"Open-palm scroll set to {desc}.")

    def _on_middle_click_select(self, gesture_key: str) -> None:
        self.middle_click_var.set(gesture_key)
        self._apply_tuning(middle_click_gesture=gesture_key)

    def _apply_tuning(
        self,
        *,
        cursor_gain: float | None = None,
        cursor_smoothing: float | None = None,
        scroll_speed: float | None = None,
        scroll_mode: str | None = None,
        landmark_smoothing: float | None = None,
        middle_click_gesture: str | None = None,
    ) -> None:
        if hasattr(self, "gesture_mouse"):
            self.gesture_mouse.set_tuning(
                cursor_gain=cursor_gain,
                cursor_smoothing=cursor_smoothing,
                scroll_speed=scroll_speed,
                scroll_mode=scroll_mode,
                middle_click_gesture=middle_click_gesture,
            )
        if landmark_smoothing is not None and hasattr(self, "hand_detection"):
            self.hand_detection.set_landmark_smoothing(landmark_smoothing)
        if middle_click_gesture is not None:
            self._set_camera_notice(
                f"Middle Click mapped to {middle_click_gesture}."
            )

    def _reset_tuning_defaults(self) -> None:
        self.scroll_mode_var.set("page")
        self.scroll_mode_selector.set("page")
        self.cursor_speed_slider.set(1.90, notify=True)
        self.cursor_response_slider.set(66.0, notify=True)
        self.scroll_speed_slider.set(1.0, notify=True)
        self.ai_smooth_slider.set(45.0, notify=True)
        self.middle_click_var.set("THREE FINGERS")
        self.middle_click_selector.set("THREE FINGERS")
        self._apply_tuning(scroll_mode="page", middle_click_gesture="THREE FINGERS")
        self._set_camera_notice("Controls reset to responsive defaults.")

    def _trigger_middle_click_action(self) -> None:
        if hasattr(self, "gesture_mouse"):
            self.gesture_mouse.trigger_middle_click()
        self._set_camera_notice(
            f"Middle Click triggered (also mapped to {self.middle_click_var.get()})."
        )

    def _toggle_gesture_control(self) -> None:
        if self.gesture_mouse.active:
            self.gesture_mouse.stop()
            self.gesture_control_button.set(False)
            self._configure_cached(
                "gesture_badge",
                self.gesture_badge,
                text="Mouse Off  ·  AI tracking only",
                foreground=MUTED,
            )
            return

        if self.camera.snapshot().state != "on":
            self.gesture_control_button.set(False)
            self._configure_cached(
                "gesture_badge",
                self.gesture_badge,
                text="Turn camera ON first",
                foreground=CORAL,
            )
            return

        if not self.coordinator.is_enabled(DetectorKind.HAND):
            self._set_detector(DetectorKind.HAND, True)
        if self.gesture_mouse.start():
            self.gesture_control_button.set(True)
            self._configure_cached(
                "gesture_badge",
                self.gesture_badge,
                text="Mouse Active  ·  Point index finger",
                foreground=MINT,
            )
        else:
            self.gesture_control_button.set(False)
            self._configure_cached(
                "gesture_badge",
                self.gesture_badge,
                text="Allow Accessibility cursor permission in System Settings",
                foreground=CORAL,
            )

    def _select_info_tab(self, tab_key: str) -> None:
        self._active_info_tab = tab_key
        self._info_segmented.set(tab_key)
        for key, frame in self._tab_frames.items():
            if key == tab_key:
                frame.grid(row=1, column=0, sticky="nsew")
            else:
                frame.grid_forget()

    def _active_preview_label(self):
        if self._mini_mode and self._mini_window is not None:
            try:
                if self._mini_window.winfo_exists():
                    return self._mini_window.preview_label
            except tk.TclError:
                pass
        return self.preview_label

    def _enter_mini_mode(self) -> None:
        """Minimize the full window into a floating live-video PiP window."""
        if self._closing:
            return
        if self._expo_fullscreen:
            self._exit_expo_mode()
        if self._mini_window is None or not self._mini_window.winfo_exists():
            self._mini_window = MiniVideoWindow(
                self.parent,
                on_expand=self._exit_mini_mode,
                on_quit=self._hide_to_tray,
                on_toggle_camera=self._toggle_camera,
                on_toggle_mouse=self._toggle_gesture_control,
                on_toggle_mirror=self._toggle_mirror_preview,
                on_toggle_wispr=self._toggle_wispr_dictation,
                on_cycle_wispr_lang=self._cycle_wispr_language,
            )
            if self._mini_window not in self.gesture_mouse.protected_widgets:
                self.gesture_mouse.protected_widgets.append(self._mini_window)
            if self._mini_window.quit_button not in self.gesture_mouse.protected_widgets:
                self.gesture_mouse.protected_widgets.append(self._mini_window.quit_button)
        self._mini_mode = True
        self._last_rendered_frame_seq = None
        self._last_rendered_size = None
        self.parent.withdraw()
        self._mini_window.deiconify()
        self._mini_window.lift()
        self._refresh()

    def _exit_mini_mode(self) -> None:
        """Restore the full dashboard window from the Mini PiP window."""
        self._mini_mode = False
        self._hidden_to_tray = False
        if self._mini_window is not None:
            try:
                if self._mini_window.winfo_exists():
                    self._mini_window.withdraw()
            except tk.TclError:
                pass
        self._last_rendered_frame_seq = None
        self._last_rendered_size = None
        # Always deiconify + raise the main window, even when restoring from tray
        try:
            self.parent.deiconify()
        except tk.TclError:
            pass
        _bring_window_to_front(self.parent)
        self._refresh()

    def _on_parent_unmap(self, event=None) -> None:
        """Stop camera sensor automatically if window is minimized/hidden without Mini View."""
        if event is not None and getattr(event, "widget", None) is not self.parent:
            return
        if self._closing or self._mini_mode or getattr(self, "_hidden_to_tray", False):
            return
        try:
            if str(self.parent.state()) == "iconic" and self.camera.snapshot().state == "on":
                self._resume_camera_on_restore = True
                self._hidden_to_tray = True
                if self.gesture_mouse.active:
                    self.gesture_mouse.stop()
                self.camera.stop()
                self.hand_detection.set_enabled(False)
                self.coordinator.disable(DetectorKind.HAND)
                self._set_camera_notice("Camera locked while minimized (zero background capture).")
        except Exception:
            pass

    def _on_parent_map(self, event=None) -> None:
        """Clear minimized lock state when the user restores the window from the taskbar."""
        if event is not None and getattr(event, "widget", None) is not self.parent:
            return
        if self._closing or not getattr(self, "_hidden_to_tray", False):
            return
        try:
            if str(self.parent.state()) != "iconic":
                self._hidden_to_tray = False
                resume_cam = getattr(self, "_resume_camera_on_restore", False)
                self._resume_camera_on_restore = False
                if resume_cam and self.camera.snapshot().state not in ("on", "starting"):
                    if self.camera.start():
                        self.coordinator.enable(DetectorKind.HAND)
                        self.hand_detection.set_enabled(True)
                self._refresh()
        except Exception:
            pass

    def _hide_to_tray(self) -> None:
        """Hide GestureFlow AI cleanly into the taskbar system tray (voice still listens)."""
        if not self._hidden_to_tray:
            self._resume_camera_on_restore = self.camera.snapshot().state == "on"
        self._hidden_to_tray = True
        self._mini_mode = False
        if self.gesture_mouse.active:
            self.gesture_mouse.stop()
        if self.camera.snapshot().state == "on":
            self.camera.stop()
            self.hand_detection.set_enabled(False)
            self.coordinator.disable(DetectorKind.HAND)
        if self._mini_window is not None:
            try:
                if self._mini_window.winfo_exists():
                    self._mini_window.withdraw()
            except tk.TclError:
                pass
        try:
            self.gesture_caption_overlay.hide()
        except Exception:
            pass
        try:
            self.parent.withdraw()
        except tk.TclError:
            pass
        self.tray_voice.set_tooltip("GestureFlow AI · Shadow Sleep ('arise' / Ctrl+Alt+A)")
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray_voice.notify(
                "GestureFlow AI in Shadow Sleep",
                "Say 'arise' (or press Ctrl+Alt+A) to reopen, or say 'exit' to quit.",
            )

    def _restore_from_tray(self, *, to_mini: bool = False) -> None:
        """Pop GestureFlow AI back onto the desktop display from background tray."""
        was_hidden = self._hidden_to_tray
        self._hidden_to_tray = False
        resume_cam = was_hidden and self._resume_camera_on_restore
        self._resume_camera_on_restore = False
        if resume_cam and self.camera.snapshot().state != "on":
            if self.camera.start():
                self.coordinator.enable(DetectorKind.HAND)
                self.hand_detection.set_enabled(True)
        self._last_rendered_frame_seq = None
        self._last_rendered_size = None
        self.tray_voice.set_tooltip("GestureFlow AI (Offline Active)")
        if to_mini:
            self._enter_mini_mode()
        else:
            self._exit_mini_mode()
            if not os.environ.get("PYTEST_CURRENT_TEST"):
                self.after(200, self._maybe_start_initial_camera_scan)

    def _maybe_start_initial_camera_scan(self) -> None:
        if self._initial_camera_scan_done or self._closing or self._hidden_to_tray:
            return
        if self.camera.snapshot().state in ("off", "error") and not self._camera_scan_running:
            self._initial_camera_scan_done = True
            self._scan_camera_inputs()

    def _open_camera_finder(self) -> None:
        """Open camera finder list / scan cameras via 'find' voice command."""
        if self._hidden_to_tray or self._mini_mode:
            self._restore_from_tray(to_mini=False)
        if self.camera.snapshot().state == "on":
            self._set_camera_enabled(False)
            self._open_camera_menu_after_scan = True
            self.after(220, self._scan_camera_inputs)
            return
        self._open_camera_menu_after_scan = True
        if not self._camera_scan_running:
            self._scan_camera_inputs()

    def _select_camera_by_index(self, index: int) -> None:
        """Select a specific camera input index (e.g., 0 or 1) via voice."""
        idx = max(0, int(index))
        if self.camera.snapshot().state == "on" and self.camera.camera_index != idx:
            self._set_camera_enabled(False)
            self.after(180, lambda: self._select_camera_by_index(idx))
            return
        label = f"Camera {idx}"
        existing = tuple(getattr(self.camera_source_box, "_values", ()) or ())
        if label not in existing:
            self.camera_source_box.configure(values=tuple((*existing, label)))
        self.camera_source_var.set(label)
        self._select_camera_input()

    def _set_camera_enabled(self, enabled: bool) -> None:
        is_on = self.camera.snapshot().state == "on"
        if bool(enabled) != is_on:
            self._toggle_camera()
            self._set_camera_notice(
                "Camera activated." if enabled else "Camera turned off."
            )

    def _set_ai_enabled(self, enabled: bool | None) -> None:
        kind = self._hand_kind()
        is_on = self.coordinator.is_enabled(kind)
        target = (not is_on) if enabled is None else bool(enabled)
        if target != is_on:
            self._set_detector(kind, target)
        self._set_camera_notice(
            f"Hand AI detection {'ON' if target else 'OFF'}."
        )

    def _set_mouse_enabled(self, enabled: bool | None) -> None:
        is_on = self.gesture_mouse.active
        target = (not is_on) if enabled is None else bool(enabled)
        if target == is_on:
            self._set_camera_notice(
                f"Desktop mouse already {'ON' if is_on else 'OFF'}."
            )
            return
        if target and self.camera.snapshot().state != "on":
            self._set_camera_notice("Turn camera ON first (say 'activate camera').")
            return
        self._toggle_gesture_control()

    def _open_repository_page(self) -> None:
        """Open GestureFlow AI GitHub repository - first stop for learning about the project"""
        try:
            webbrowser.open(GITHUB_REPO_URL)
            self._set_camera_notice(
                f"Opened GitHub repository: {GITHUB_REPO_URL} · Your first stop for GestureFlow AI info"
            )
        except Exception as exc:
            self._set_camera_notice(f"Could not open GitHub: {exc}")

    def _set_fullscreen(self, enabled: bool) -> None:
        target = bool(enabled)
        if target:
            if self._hidden_to_tray or self._mini_mode:
                self._restore_from_tray(to_mini=False)
            if not self._expo_fullscreen:
                self._toggle_expo_mode()
            _bring_window_to_front(self.parent)
            self._set_camera_notice("Fullscreen ON (say 'exit full screen' to exit).")
        else:
            if self._expo_fullscreen:
                self._exit_expo_mode()
            self._set_camera_notice("Exited fullscreen mode.")

    def _expand_window(self) -> None:
        if self._hidden_to_tray or self._mini_mode:
            self._restore_from_tray(to_mini=False)
        if self._expo_fullscreen:
            self._exit_expo_mode()
        _bring_window_to_front(self.parent)
        if sys.platform == "win32":
            try:
                self.parent.state("zoomed")
            except tk.TclError:
                pass
        self._refresh()
        self._set_camera_notice("Expanded GestureFlow AI window.")

    def _toggle_voice_wake(self) -> None:
        """Enable or pause offline 'GestureFlow arise / close' voice commands."""
        self._voice_wake_enabled = not self._voice_wake_enabled
        self.voice_wake_switch.set(self._voice_wake_enabled)
        self.tray_voice.set_voice_enabled(self._voice_wake_enabled)
        state = "ON" if self._voice_wake_enabled else "OFF"
        if hasattr(self, "voice_status_label"):
            self._configure_cached(
                "voice_status_lbl",
                self.voice_status_label,
                text="● Voice Ready" if self._voice_wake_enabled else "○ Voice Paused",
                style="InnerActive.TLabel" if self._voice_wake_enabled else "InnerMuted.TLabel",
            )
        self._set_camera_notice(
            f"Offline Voice Wake {state} ('arise' / 'shadow sleep' / 'open listener' · Ctrl+Alt+A/S/W)."
        )

    def _sync_wispr_scroll_region(self, _event=None) -> None:
        if hasattr(self, "_wispr_lang_canvas"):
            self._wispr_lang_canvas.configure(scrollregion=self._wispr_lang_canvas.bbox("all"))

    def _on_wispr_canvas_resize(self, event) -> None:
        if hasattr(self, "_wispr_lang_canvas") and hasattr(self, "_wispr_lang_canvas_window"):
            self._wispr_lang_canvas.itemconfigure(
                self._wispr_lang_canvas_window, width=max(1, int(event.width))
            )

    def _on_wispr_mousewheel(self, event) -> str:
        if hasattr(self, "_wispr_lang_canvas"):
            raw_delta = getattr(event, "delta", 0)
            if raw_delta:
                delta = int(-1 * (raw_delta / 120)) if abs(raw_delta) >= 120 else (-1 if raw_delta > 0 else 1)
            else:
                delta = 0
            if delta == 0 and getattr(event, "num", None) in (4, 5):
                delta = -1 if event.num == 4 else 1
            if delta != 0:
                self._wispr_lang_canvas.yview_scroll(delta, "units")
        return "break"

    def _on_wispr_search_focus_in(self, _event=None) -> None:
        if self._wispr_search_placeholder_active:
            self._wispr_lang_search.delete(0, tk.END)
            self._wispr_lang_search.configure(fg=TEXT)
            self._wispr_search_placeholder_active = False

    def _on_wispr_search_focus_out(self, _event=None) -> None:
        if not self._wispr_lang_search.get().strip():
            self._wispr_lang_search.delete(0, tk.END)
            self._wispr_lang_search.insert(0, self._wispr_search_placeholder)
            self._wispr_lang_search.configure(fg=MUTED)
            self._wispr_search_placeholder_active = True
            self._filter_wispr_languages()

    def _get_wispr_search_query(self) -> str:
        if getattr(self, "_wispr_search_placeholder_active", False):
            return ""
        raw = self._wispr_lang_search.get().strip()
        if raw == getattr(self, "_wispr_search_placeholder", ""):
            return ""
        return raw

    def _reset_wispr_search(self) -> None:
        self._wispr_lang_search.delete(0, tk.END)
        self._wispr_lang_search.insert(0, self._wispr_search_placeholder)
        self._wispr_lang_search.configure(fg=MUTED)
        self._wispr_search_placeholder_active = True
        self._filter_wispr_languages()
        if hasattr(self, "_wispr_lang_canvas"):
            self._wispr_lang_canvas.yview_moveto(0.0)

    def _on_wispr_search_enter(self, _event=None) -> str | None:
        matches = search_wispr_languages(self._get_wispr_search_query())
        if matches:
            self._set_wispr_language(matches[0][0])
        return "break"

    def _build_wispr_lang_list(self) -> None:
        """Build compact scrollable buttons for all OpenWhispr languages (English default)."""
        active_code = normalize_wispr_language(
            getattr(self.tray_voice, "dictation_language", DEFAULT_WISPR_LANGUAGE)
        )
        for lang_code, meta in WISPR_LANGUAGE_MODES.items():
            lang_label = meta[1]
            btn = PillButton(
                self._wispr_lang_list_frame,
                text=lang_label,
                command=lambda code=lang_code: self._set_wispr_language(code),
                variant="primary" if lang_code == active_code else "secondary",
                surface_bg=SURFACE_CARD,
                width=148,
                height=22,
                font=("Segoe UI", 7, "bold"),
            )
            btn.bind("<MouseWheel>", self._on_wispr_mousewheel)
            self._wispr_lang_buttons[lang_code] = btn

        self._wispr_primary_lang.set(active_code)
        self._refresh_wispr_lang_indicators(active_code)

    def _filter_wispr_languages(self) -> None:
        """Filter language buttons in real time by name, native script, alias, or code."""
        query = self._get_wispr_search_query()
        matches = search_wispr_languages(query)
        matched_codes = [code for code, _label in matches]
        matched_set = set(matched_codes)

        for lang_code, btn in self._wispr_lang_buttons.items():
            if lang_code not in matched_set:
                btn.grid_remove()

        row = 0
        col = 0
        for lang_code in matched_codes:
            btn = self._wispr_lang_buttons.get(lang_code)
            if btn is None:
                continue
            btn.grid(row=row, column=col, sticky="ew", padx=(0, 4), pady=(0, 3))
            col += 1
            if col >= 2:
                col = 0
                row += 1

        if hasattr(self, "_wispr_empty_label"):
            if not matched_codes:
                self._wispr_empty_label.grid(row=0, column=0, columnspan=2, sticky="w", padx=4, pady=6)
            else:
                self._wispr_empty_label.grid_remove()

        if hasattr(self, "_wispr_search_count_lbl"):
            total = len(WISPR_LANGUAGE_MODES)
            shown = len(matched_codes)
            self._wispr_search_count_lbl.configure(
                text=f"{shown}/{total}" if query else f"{total}"
            )
        if hasattr(self, "_wispr_lang_canvas"):
            self._wispr_lang_canvas.yview_moveto(0.0)
            self._sync_wispr_scroll_region()

    def _get_lang_label(self, lang_code: str) -> str:
        """Return display label for an OpenWhispr language code."""
        return get_wispr_language_label(lang_code)

    def _refresh_wispr_lang_indicators(self, active_code: str) -> None:
        for code, btn in self._wispr_lang_buttons.items():
            target_variant = "primary" if code == active_code else "secondary"
            if getattr(btn, "_variant", None) != target_variant:
                btn.configure(variant=target_variant)
        if hasattr(self, "_wispr_active_badge"):
            self._wispr_active_badge.configure(text=get_wispr_language_label(active_code))
        if hasattr(self, "_wispr_toggle_btn"):
            alt_code = self._wispr_secondary_lang.get()
            if alt_code == active_code:
                alt_code = DEFAULT_WISPR_LANGUAGE if active_code != DEFAULT_WISPR_LANGUAGE else "hinglish"
                self._wispr_secondary_lang.set(alt_code)
            self._wispr_toggle_btn.configure(
                text=f"↔ {get_wispr_language_label(alt_code, short=True)}"
            )

    def _toggle_wispr_primary_secondary(self) -> None:
        """Swap between the active language and secondary quick-toggle language."""
        primary = normalize_wispr_language(self._wispr_primary_lang.get())
        secondary = normalize_wispr_language(self._wispr_secondary_lang.get())
        if secondary == primary:
            secondary = "hinglish" if primary != "hinglish" else DEFAULT_WISPR_LANGUAGE
        self._wispr_secondary_lang.set(primary)
        self._set_wispr_language(secondary)

    def _set_wispr_language(self, mode: str) -> None:
        key = self.tray_voice.set_dictation_language(mode)
        prev = normalize_wispr_language(self._wispr_primary_lang.get()) if hasattr(self, "_wispr_primary_lang") else DEFAULT_WISPR_LANGUAGE
        if hasattr(self, "_wispr_secondary_lang") and prev != key:
            self._wispr_secondary_lang.set(prev)
        if hasattr(self, "_wispr_primary_lang"):
            self._wispr_primary_lang.set(key)
        if hasattr(self, "wispr_lang_selector"):  # Compatibility with old UI
            try:
                self.wispr_lang_selector.set(key)
            except Exception:
                pass
        self._refresh_wispr_lang_indicators(key)
        self._set_camera_notice(f"Listener Language -> {get_wispr_language_label(key)}")

    def _cycle_wispr_language(self) -> None:
        """Cycle through core primary language options (English -> Hinglish -> Hindi)."""
        order = ("en", "hinglish", "hi")
        cur = getattr(self.tray_voice, "dictation_language", DEFAULT_WISPR_LANGUAGE)
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else DEFAULT_WISPR_LANGUAGE
        self._set_wispr_language(nxt)

    def _open_github_repo(self) -> None:
        """Open GestureFlow AI GitHub repository - first stop for learning about the project"""
        try:
            webbrowser.open(GITHUB_REPO_URL)
            self._set_camera_notice(
                f"{ASSISTANT_NAME}: Opened GitHub repository ({GITHUB_REPO_URL})."
            )
        except Exception as exc:
            self._set_camera_notice(f"Could not open GitHub: {exc}")

    def _start_wispr_ui(self) -> None:
        self.wispr_waveform_overlay.reset_wave()
        self.wispr_waveform_overlay.show_wave(0.0)
        if hasattr(self, "wispr_button"):
            self.wispr_button.configure(text="Close Listener")
        lang_tag = get_wispr_language_label(
            getattr(self.tray_voice, "dictation_language", DEFAULT_WISPR_LANGUAGE),
            short=True,
        )
        self._set_camera_notice(
            f"Listener [{lang_tag}] ON · Speak now, then end with 'check' (or pause 6s)."
        )
        if self._wispr_wave_after_id is None:
            self._wispr_wave_after_id = self.after(55, self._tick_wispr_waveform)

    def _stop_wispr_ui(self) -> None:
        if self._wispr_wave_after_id is not None:
            try:
                self.after_cancel(self._wispr_wave_after_id)
            except tk.TclError:
                pass
            self._wispr_wave_after_id = None
        self.wispr_waveform_overlay.hide()
        if hasattr(self, "wispr_button"):
            self.wispr_button.configure(text="Open Listener")

    def _tick_wispr_waveform(self) -> None:
        self._wispr_wave_after_id = None
        if getattr(self, "_closing", False) or not self.tray_voice.dictation_active:
            self._stop_wispr_ui()
            return
        self.wispr_waveform_overlay.show_wave(self.tray_voice.current_audio_level())
        try:
            self._wispr_wave_after_id = self.after(55, self._tick_wispr_waveform)
        except tk.TclError:
            pass

    def _toggle_wispr_dictation(self) -> None:
        if self.tray_voice.dictation_active:
            self.tray_voice.stop_dictation()
            return
        if self.tray_voice.start_dictation(emit_event=False):
            self._start_wispr_ui()
        else:
            self._set_camera_notice(
                "Offline Vosk model is required to run Listener voice keyboard."
            )

    def _poll_tray_voice(self) -> None:
        """Drain background Windows tray & offline voice events on the Tk main thread."""
        if getattr(self, "_closing", False):
            return
        try:
            # Auto-restart tray host if it crashed (e.g., from a speech engine error).
            self.tray_voice.restart_if_dead()

            guard = self._instance_guard
            if guard is not None and guard.consume_wake_signal():
                self._restore_from_tray(to_mini=False)
                self._set_camera_notice("GestureFlow AI brought to front.")
            for ev in self.tray_voice.poll_events():
                if ev.kind == "status":
                    if hasattr(self, "voice_status_label"):
                        st_txt = (
                            "● Vosk Active"
                            if (ev.voice_available and ev.voice_listening)
                            else ("○ Voice Paused" if ev.voice_available else f"⚠ {ev.reason or 'Mic N/A'}"[:24])
                        )
                        st_style = "InnerActive.TLabel" if (ev.voice_available and ev.voice_listening) else "InnerMuted.TLabel"
                        self._configure_cached("voice_status_lbl", self.voice_status_label, text=st_txt, style=st_style)
                    if self._voice_wake_enabled and ev.voice_available is False and ev.reason:
                        self._set_camera_notice(f"System Tray ready · Voice note: {ev.reason}")
                    continue
                if ev.kind == "voice" and ev.action and ev.phrase and hasattr(self, "voice_status_label"):
                    self._configure_cached(
                        "voice_status_lbl",
                        self.voice_status_label,
                        text=f'● Heard "{ev.phrase[:18]}"',
                        style="InnerActive.TLabel",
                    )
                if ev.kind == "wispr":
                    if ev.action == "open":
                        self._start_wispr_ui()
                    elif ev.action == "partial" and ev.text:
                        self._mini_wispr_snippet = ev.text[-68:]
                        self._set_camera_notice(f'Wispr listening: "{ev.text[-68:]}"')
                    elif ev.action == "processing":
                        self._stop_wispr_ui()
                        self._set_camera_notice(f"Listener finalizing ({ev.phrase or 'hinglish'})…")
                    elif ev.action == "commit":
                        self._stop_wispr_ui()
                        if ev.text:
                            spoken_text = ev.text
                            self._mini_wispr_snippet = spoken_text[-68:]
                            try:
                                self.parent.clipboard_clear()
                                self.parent.clipboard_append(spoken_text)
                            except tk.TclError:
                                pass
                            threading.Thread(
                                target=type_text_at_cursor,
                                args=(spoken_text,),
                                name="GestureFlowWisprType",
                                daemon=True,
                            ).start()
                            self._set_camera_notice(f'Wispr typed & synced: "{spoken_text[:64]}"')
                        else:
                            msg = (
                                "Listener stopped (6s silence)."
                                if ev.phrase == "timeout"
                                else "Listener voice keyboard closed."
                            )
                            self._set_camera_notice(msg)
                elif ev.action == "wispr_open" or (ev.action and ev.action.startswith("wispr_open:")):
                    if ":" in ev.action:
                        self._set_wispr_language(ev.action.split(":", 1)[1])
                    if self.tray_voice.start_dictation(emit_event=False):
                        self._start_wispr_ui()
                elif ev.action and ev.action.startswith("wispr_lang:"):
                    self._set_wispr_language(ev.action.split(":", 1)[1])
                elif ev.action == "wispr_close":
                    self.tray_voice.stop_dictation()
                elif ev.action == "wispr_toggle":
                    self._toggle_wispr_dictation()
                elif ev.action == "camera_find":
                    self._open_camera_finder()
                elif ev.action and ev.action.startswith("camera_select:"):
                    self.camera_source_box.close_menu()
                    try:
                        cam_num = int(ev.action.split(":", 1)[1])
                        self._select_camera_by_index(cam_num)
                    except ValueError:
                        pass
                elif ev.action == "camera_on":
                    self.camera_source_box.close_menu()
                    self._set_camera_enabled(True)
                elif ev.action == "camera_off":
                    self.camera_source_box.close_menu()
                    self._set_camera_enabled(False)
                elif ev.action == "ai_on":
                    self._set_ai_enabled(True)
                elif ev.action == "ai_off":
                    self._set_ai_enabled(False)
                elif ev.action == "ai_toggle":
                    self._set_ai_enabled(None)
                elif ev.action == "mouse_on":
                    self._set_mouse_enabled(True)
                elif ev.action == "mouse_off":
                    self._set_mouse_enabled(False)
                elif ev.action == "mouse_toggle":
                    self._set_mouse_enabled(None)
                elif ev.action == "start_all":
                    self._set_all_power(True)
                elif ev.action == "stop_all":
                    self._set_all_power(False)
                elif ev.action == "voice_on":
                    if not self._voice_wake_enabled:
                        self._toggle_voice_wake()
                elif ev.action == "voice_off":
                    if self._voice_wake_enabled:
                        self._toggle_voice_wake()
                elif ev.action == "mirror_on":
                    if not self.mirror_preview:
                        self._toggle_mirror_preview()
                    self._set_camera_notice("Camera mirror preview ON.")
                elif ev.action == "mirror_off":
                    if self.mirror_preview:
                        self._toggle_mirror_preview()
                    self._set_camera_notice("Camera mirror preview OFF.")
                elif ev.action == "mirror_toggle":
                    self._toggle_mirror_preview()
                    self._set_camera_notice(
                        f"Camera mirror preview {'ON' if self.mirror_preview else 'OFF'}."
                    )
                elif ev.action == "fullscreen_on":
                    self._set_fullscreen(True)
                elif ev.action == "fullscreen_off":
                    self._set_fullscreen(False)
                elif ev.action == "expand":
                    self._expand_window()
                elif ev.action == "guide_open":
                    self._open_expo_guide()
                elif ev.action == "tab_gestures":
                    self._restore_from_tray(to_mini=False)
                    self._select_info_tab("gestures")
                elif ev.action == "tab_specs":
                    self._restore_from_tray(to_mini=False)
                    self._select_info_tab("specs")
                elif ev.action == "tab_tune":
                    self._restore_from_tray(to_mini=False)
                    self._select_info_tab("tune")
                elif ev.action == "tab_privacy":
                    self._restore_from_tray(to_mini=False)
                    self._select_info_tab("privacy")
                elif ev.action == "share_open":
                    self._restore_from_tray(to_mini=False)
                    self._open_device_share()
                elif ev.action == "repo_open":
                    self._open_repository_page()
                elif ev.action == "show":
                    self._restore_from_tray(to_mini=False)
                    if ev.kind == "voice":
                        self._set_camera_notice(f'Voice command "{ev.phrase}" -> GestureFlow open.')
                elif ev.action == "hide":
                    self._hide_to_tray()
                    if ev.kind == "voice":
                        self.tray_voice.notify(
                            "GestureFlow AI Hidden",
                            f'Voice "{ev.phrase}" -> running in tray. Say "arise" to reopen.',
                        )
                elif ev.action == "mini":
                    self._restore_from_tray(to_mini=True)
                elif ev.action == "toggle_voice":
                    self._toggle_voice_wake()
                elif ev.action == "toggle_autostart":
                    new_state = not is_windows_autostart_enabled()
                    actual = set_windows_autostart(new_state)
                    self.tray_voice.set_autostart_enabled(actual)
                    self._set_camera_notice(
                        f"24/7 Startup at login {'ENABLED' if actual else 'DISABLED'}."
                    )
                elif ev.action == "exit":
                    self._on_close()
                    return
        except Exception:
            pass
        if not getattr(self, "_closing", False):
            try:
                self.after(140, self._poll_tray_voice)
            except tk.TclError:
                pass

    def _on_close(self) -> None:
        self._mini_mode = False
        self._hidden_to_tray = False
        self._stop_wispr_ui()
        try:
            self.wispr_waveform_overlay.destroy()
        except Exception:
            pass
        try:
            self.tray_voice.stop()
        except Exception:
            pass
        if self._instance_guard is not None:
            try:
                self._instance_guard.close()
            except Exception:
                pass
            self._instance_guard = None
        if self._mini_window is not None:
            try:
                if self._mini_window.winfo_exists():
                    self._mini_window.destroy()
            except tk.TclError:
                pass
            self._mini_window = None
        super()._on_close()

    def _toggle_mirror_preview(self) -> None:
        self.mirror_preview = not self.mirror_preview
        self._smoothed_landmarks.clear()
        self.mirror_switch.set(self.mirror_preview)
        if self._mini_window is not None:
            try:
                if self._mini_window.winfo_exists():
                    self._mini_window.mirror_switch.set(self.mirror_preview)
            except tk.TclError:
                pass

    def _toggle_noise_cleaner(self) -> None:
        self.preview_noise_cleaner_enabled = not self.preview_noise_cleaner_enabled
        self.noise_cleaner_switch.set(self.preview_noise_cleaner_enabled)

    def _toggle_expo_mode(self) -> None:
        self._expo_fullscreen = not self._expo_fullscreen
        try:
            self.parent.attributes("-fullscreen", self._expo_fullscreen)
        except tk.TclError:
            pass
        if self._expo_fullscreen:
            self._select_info_tab("gestures")
            self.expo_mode_button.configure(text="Exit Fullscreen")
        else:
            self._select_info_tab("tune")
            self.expo_mode_button.configure(text="Fullscreen")

    def _exit_expo_mode(self) -> None:
        if self._expo_fullscreen:
            self._toggle_expo_mode()

    def _open_expo_guide(self) -> None:
        win = self._expo_guide_window
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                return
        except Exception:
            pass
        win = tk.Toplevel(self.parent)
        win.title("GestureFlow AI · Guide")
        win.geometry("610x640")
        win.configure(bg=BG)
        win.transient(self.parent)
        self._expo_guide_window = win

        body = ttk.Frame(win, style="Glass.TFrame", padding=20)
        body.pack(fill="both", expand=True, padx=14, pady=14)
        body.columnconfigure(0, weight=1)

        ttk.Label(
            body,
            text=f"GestureFlow AI · {ASSISTANT_NAME}",
            style="Brand.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))

        sections = (
            (
                f"G.E.S.T.R.A. — {ASSISTANT_FULL_NAME}",
                f"“{ASSISTANT_TAGLINE}”\n"
                f"{ASSISTANT_INTRO}\n"
                "Intelligent AI Assistant powering GestureFlow AI — analytical, calm, adaptive, and engineered to turn natural gestures into effortless digital actions.",
            ),
            (
                "Creators & Team Contributors (CBSE Expo, Meerut)",
                "• Co-Creators: Dhruv Gautam (@dhruvgautam126-ops) & Vansh Chaudhary (@VANSH-MONSTER).\n"
                "• Team Contribution: Vansh Chaudhary (classmate) helped build GestureFlow AI from the ground up and helped present Dhruv Gautam and GestureFlow AI at the CBSE Expo, Meerut.",
            ),
            (
                "Project Evolution (HomeGuardAI -> GestureFlow AI)",
                "• Evolved from our multi-phase HomeGuardAI architecture (async camera capture, FrameCoordinator, human-body association, persistent hand Track IDs, and volatile memory security principles) into GestureFlow AI.\n"
                "• 100% Offline Desktop Engine: MediaPipe FP16 landmarks + our 26-feature 3D pose model + offline voice wake run completely offline on local CPU.\n"
                "• Palm-Anchored Pointer: Cursor aiming anchors at the middle of your palm with a fixed endpoint mark, so opening/tapping fingers never pulls the cursor away.",
            ),
            (
                "What It Can Do + Voice & Background Tray",
                "• Desktop Mouse: Pointing (palm-anchored aim), Thumb Tap on 1st finger (left click), Pinch (drag or tip-tap click), Victory V / Peace (right click), Three Fingers (middle click), Rock On (double click), Closed Fist (lock cursor).\n"
                "• Slides, App Switch & Media: Open Hand palm up/down moves 1 slide or smooth-scrolls; Vertical Blade Palm swipes left/right across Windows apps; Shaka toggles Play/Pause; OK Sign mutes audio.\n"
                "• Offline Voice & Taskbar Tray: Say 'GestureFlow arise' to pop the app onto the screen, 'open listener' to dictate (end with 'check'), or 'GestureFlow close' to hide it into the system tray.",
            ),
        )
        for idx, (title, copy) in enumerate(sections):
            ttk.Label(body, text=title, style="Metric.TLabel").grid(
                row=1 + idx * 2, column=0, sticky="w", pady=(10, 4)
            )
            ttk.Label(
                body, text=copy, style="Body.TLabel", wraplength=530, justify="left"
            ).grid(row=2 + idx * 2, column=0, sticky="w")

        close_btn = PillButton(
            body,
            text="Close",
            command=win.destroy,
            variant="primary",
            width=88,
            height=30,
        )
        close_btn.grid(row=10, column=0, sticky="e", pady=(16, 0))

    def _open_device_share(self) -> None:
        window = getattr(self, "_device_share_window", None)
        try:
            if window is not None and window.winfo_exists():
                window.deiconify()
                window.lift()
                return
        except Exception:
            pass
        self._device_share_window = DeviceShareWindow(
            self.parent,
            on_arm=self._arm_device_share_gesture,
            on_caption=self._show_share_caption,
        )

    def _show_share_caption(self, primary: str, secondary: str, picked: bool) -> None:
        try:
            self.gesture_caption_overlay.update_caption(
                primary=primary,
                secondary=secondary,
                picked=bool(picked),
            )
        except Exception:
            pass

    def _arm_device_share_gesture(self) -> bool:
        if self.camera.snapshot().state != "on":
            return False
        if self.gesture_mouse.active:
            self.gesture_mouse.stop()
            self.gesture_control_button.set(False)
            self._configure_cached(
                "gesture_badge",
                self.gesture_badge,
                text="Desktop mouse paused for Wi-Fi handoff",
                foreground=AMBER,
            )
        if not self.coordinator.is_enabled(self._hand_kind()):
            self._set_detector(self._hand_kind(), True)
        return self.coordinator.is_enabled(self._hand_kind())

    def _process_device_share_gestures(self, hand_result) -> None:
        window = getattr(self, "_device_share_window", None)
        if window is None:
            return
        try:
            if not window.winfo_exists():
                return
            candidates = hand_result.hand_candidates if hand_result else ()
            tracks = hand_result.hand_visible_tracks if hand_result else ()
            source_seq = hand_result.source_seq if hand_result else None
            window.process_hand_gestures(
                candidates or (), tracks or (), source_seq=source_seq
            )
        except Exception as exc:
            try:
                if window.winfo_exists():
                    window.status.set(f"Gesture handoff notice: {exc}")
            except tk.TclError:
                pass

    def _select_camera_input(self, _event=None) -> None:
        try:
            camera_index = int(self.camera_source_var.get().rsplit(" ", 1)[1])
            selected = self.camera.set_camera_index(camera_index)
        except (IndexError, ValueError):
            selected = False
            camera_index = self.camera.camera_index

        if selected:
            self._set_camera_notice(
                f"Camera {camera_index} selected. Turn the camera on to check its feed."
            )
        else:
            self.camera_source_var.set(f"Camera {self.camera.camera_index}")
            self._set_camera_notice("Turn the camera off before changing the input.")

    def _scan_camera_inputs(self) -> None:
        if self._camera_scan_running:
            return
        if self.camera.snapshot().state not in ("off", "error"):
            self._set_camera_notice("Turn the camera off before searching for inputs.")
            return

        self._camera_scan_running = True
        self.camera_scan_button.configure(state="disabled")
        self.camera_source_box.configure(state="disabled")
        self.toggle_button.configure(state="disabled", text="Searching…")
        self._set_camera_notice(
            "Searching for camera feeds. For a phone, connect by USB cable and select Webcam."
        )
        threading.Thread(
            target=self._camera_scan_worker,
            name="GestureFlowCameraScan",
            daemon=True,
        ).start()

    def _camera_scan_worker(self) -> None:
        try:
            result = (CameraCapture.find_available_indices(max_index=10), "")
        except Exception as exc:
            result = ((), str(exc))
        self._camera_scan_results.put(result)

    def _poll_camera_scan(self) -> None:
        if self._closing:
            return
        try:
            indices, error = self._camera_scan_results.get_nowait()
        except queue.Empty:
            indices = None
            error = ""

        if indices is not None:
            self._camera_scan_running = False
            self.camera_scan_button.configure(state="normal")
            current_index = self.camera.camera_index

            if error:
                self.camera_source_box.configure(
                    values=(f"Camera {current_index}",), state="readonly"
                )
                self.camera_source_var.set(f"Camera {current_index}")
                self._set_camera_notice(f"Camera search failed: {error}")
            elif indices:
                choices = tuple(f"Camera {index}" for index in indices)
                self.camera_source_box.configure(values=choices, state="readonly")
                selected_index = current_index if current_index in indices else indices[0]
                if selected_index != current_index:
                    self.camera.set_camera_index(selected_index)
                self.camera_source_var.set(f"Camera {selected_index}")
                if len(indices) == 1 and indices[0] == 0:
                    self._set_camera_notice(
                        "Found Camera 0. For a phone webcam, enable USB Webcam mode and click Find again."
                    )
                else:
                    self._set_camera_notice(
                        "Working camera inputs: "
                        + ", ".join(str(index) for index in indices)
                        + ". Select one and turn the camera on."
                    )
            else:
                self.camera_source_box.configure(
                    values=(f"Camera {current_index}",), state="readonly"
                )
                self.camera_source_var.set(f"Camera {current_index}")
                self._set_camera_notice(
                    "No camera returned video. Check Windows camera privacy settings and try Find again."
                )

            self._initial_camera_scan_done = True
            should_open_menu = bool(getattr(self, "_open_camera_menu_after_scan", False))
            self._open_camera_menu_after_scan = False
            self._refresh()
            if (
                should_open_menu
                and indices
                and not os.environ.get("PYTEST_CURRENT_TEST")
                and not self._hidden_to_tray
            ):
                try:
                    self.after(40, self.camera_source_box.open_nonblocking_menu)
                except Exception:
                    pass

        if not self._closing:
            self.after(100, self._poll_camera_scan)

    def _set_camera_notice(self, text: str) -> None:
        self._camera_notice_override = text
        self._configure_cached("notice_value", self.notice_value, text=text)

    def _toggle_camera(self) -> None:
        if not self._camera_scan_running:
            self._camera_notice_override = ""
        self._smoothed_landmarks.clear()
        super()._toggle_camera()

    def _active_hand_entry(self, candidates, tracks) -> tuple[int, str]:
        """Select the tracked hand actively driving controls (or first candidate)."""
        active_id = self.gesture_mouse._track_id if self.gesture_mouse.active else None
        fallback_label = "UNKNOWN"
        for index, candidate in enumerate(candidates or ()):
            track = tracks[index] if tracks and index < len(tracks) else None
            label = getattr(track, "stable_gesture", "UNKNOWN") if track else "UNKNOWN"
            if label == "UNKNOWN":
                label = getattr(candidate, "gesture", "UNKNOWN")
            label = str(label)
            if index == 0:
                fallback_label = label
            if active_id is not None and track is not None and getattr(track, "track_id", None) == active_id:
                return index, label
        return 0, fallback_label

    def _resolve_action_label(self, gesture: str) -> tuple[str, str]:
        if gesture == self.middle_click_var.get():
            return "Middle click", VIOLET
        return GESTURE_ACTIONS.get(gesture, ("Tracking", SKY))

    def _update_hand_display(self, hand_result) -> None:
        camera_on = self.camera.snapshot().state == "on"
        hand_enabled = self.coordinator.is_enabled(DetectorKind.HAND)
        worker_state = self.hand_detection.snapshot()

        if hand_result is None:
            hand_count = 0
            primary_gesture = "UNKNOWN"
            if camera_on and hand_enabled:
                can_start, can_stop = False, worker_state.state != "off"
                badge_text, badge_fg = (
                    ("AI Error", CORAL)
                    if worker_state.state == "error"
                    else ("Warming up hand model…", SKY)
                )
            elif camera_on:
                can_start, can_stop = True, False
                badge_text, badge_fg = "AI Paused", MUTED
            else:
                can_start, can_stop = False, False
                badge_text, badge_fg = "Standby  ·  Turn camera on", MUTED
        else:
            candidates = hand_result.hand_candidates or ()
            tracks = hand_result.hand_visible_tracks or ()
            hand_count = len(candidates)
            _active_idx, primary_gesture = self._active_hand_entry(candidates, tracks)

            can_start, can_stop = False, True
            if hand_count == 0:
                badge_text, badge_fg = "Searching for hand…", MUTED
            elif primary_gesture in GESTURE_ACTIONS:
                default_action, action_color = self._resolve_action_label(primary_gesture)
                badge_text, badge_fg = f"{primary_gesture}  ·  {default_action}", action_color
            else:
                badge_text, badge_fg = f"{hand_count} Hand Detected", SKY

        if not self._mini_mode and not getattr(self, "_hidden_to_tray", False):
            self._configure_cached("start_hand_btn", self.start_hand_button, state="normal" if can_start else "disabled")
            self._configure_cached("stop_hand_btn", self.stop_hand_button, state="normal" if can_stop else "disabled")
            self._configure_cached("gesture_ctrl_btn", self.gesture_control_button, state="normal" if camera_on else "disabled")
            self.gesture_control_button.set(self.gesture_mouse.active)
            if not self.gesture_mouse.active:
                self._configure_cached("gesture_badge", self.gesture_badge, text=badge_text, foreground=badge_fg)

            for pose, lbl in self._gesture_row_labels.items():
                is_active = camera_on and pose == primary_gesture
                self._configure_cached(
                    f"g_row_{pose}",
                    lbl,
                    style="InnerActive.TLabel" if is_active else "InnerBody.TLabel",
                )

        # Feed live hand detections to the Wi-Fi Air-Grab / Push / Paste window even when
        # the main window is minimized or in the background over another app.
        self._process_device_share_gestures(hand_result)

        now = time.monotonic()
        if self.gesture_mouse.active:
            live_g, live_a, picked_g, picked_a, picked_fresh = (
                self.gesture_mouse.get_caption_state(now)
            )
            if primary_gesture != "UNKNOWN" and live_g == "UNKNOWN":
                live_g = primary_gesture
                live_a = self._resolve_action_label(primary_gesture)[0]
        else:
            live_g = primary_gesture
            live_a = (
                self._resolve_action_label(primary_gesture)[0]
                if primary_gesture != "UNKNOWN"
                else "Waiting for hand"
            )
            if primary_gesture != "UNKNOWN" and primary_gesture != self._passive_last_live:
                self._passive_picked_gesture = primary_gesture
                self._passive_picked_action = live_a
                self._passive_picked_at = now
            self._passive_last_live = primary_gesture
            picked_g = self._passive_picked_gesture
            picked_a = self._passive_picked_action
            picked_fresh = bool(picked_g and (now - self._passive_picked_at) <= 1.25)

        caption_overlay = getattr(self, "gesture_caption_overlay", None)
        if caption_overlay is not None:
            caption_overlay.update_caption(
                live_gesture=live_g,
                live_action=live_a,
                picked_gesture=picked_g,
                picked_action=picked_a,
                picked_fresh=picked_fresh,
                visible=bool(camera_on and hand_enabled),
            )

        if not self._mini_mode and not getattr(self, "_hidden_to_tray", False):
            ai_fps_text = f"{worker_state.processing_fps:.0f}" if (camera_on and worker_state.processing_fps > 0) else "—"
            self._island_pill.update_metrics(hands=f"{hand_count} / 2", ai=ai_fps_text)
        if self._mini_mode and self._mini_window is not None:
            try:
                if self._mini_window.winfo_exists():
                    mini_status = (
                        f"Picked: {picked_g}" if picked_fresh and picked_g else badge_text
                    )
                    self._mini_window.sync_status(
                        cam_on=camera_on,
                        mouse_on=self.gesture_mouse.active,
                        mirror_on=self.mirror_preview,
                        gesture_text=mini_status,
                        wispr_open=bool(self.tray_voice.dictation_active),
                        wispr_lang=getattr(self.tray_voice, "dictation_language", DEFAULT_WISPR_LANGUAGE),
                        wispr_text=getattr(self, "_mini_wispr_snippet", ""),
                    )
            except tk.TclError:
                pass

    def _set_status_display(
        self, state: str, message: str, width: int, height: int, fps: float
    ) -> None:
        self._configure_cached(
            "camera_source_box",
            self.camera_source_box,
            state="readonly" if state in ("off", "error") else "disabled",
        )
        state_short = {"off": "OFF", "starting": "BOOT", "on": "LIVE", "stopping": "STOP", "error": "ERR"}.get(state, state.upper())
        res_str = f"{width}×{height}" if (state == "on" and width > 0 and height > 0) else "—"
        shown_fps = self._display_fps if (state == "on" and self._display_fps > 0) else fps
        fps_str = f"{shown_fps:.0f}" if (state == "on" and shown_fps > 0) else "—"
        self._island_pill.update_metrics(
            state=state_short,
            res=res_str,
            fps=fps_str,
            live=(state == "on"),
        )

        if state == "error" and message:
            notice = message
        elif state == "on":
            notice = "Live  ·  Mouse off (toggle Mouse in sidebar to control desktop)" if not self.gesture_mouse.active else "Desktop mouse active"
        elif message and state != "off":
            notice = message
        else:
            notice = "Ready  ·  Turn camera on to begin"
        if self._camera_scan_running:
            self._configure_cached("camera_source_box", self.camera_source_box, state="disabled")
            self._configure_cached("toggle_button", self.toggle_button, state="disabled", text="Searching…")
            self._configure_cached("notice_value", self.notice_value, text=self._camera_notice_override)
        else:
            if state == "starting":
                self._configure_cached("toggle_button", self.toggle_button, state="disabled", text="Opening Camera…")
            elif state == "stopping":
                self._configure_cached("toggle_button", self.toggle_button, state="disabled", text="Turning Camera OFF")
            elif state == "on":
                self._configure_cached("toggle_button", self.toggle_button, state="normal", text="Turn Camera OFF")
            else:
                self._configure_cached("toggle_button", self.toggle_button, state="normal", text="Turn Camera ON")
            final_notice = self._camera_notice_override if (state == "off" and self._camera_notice_override) else notice
            self._configure_cached("notice_value", self.notice_value, text=final_notice)

        now = time.monotonic()
        if now - self._last_specs_refresh >= 0.4:
            self._last_specs_refresh = now
            self._refresh_live_data_tab(state, width, height, fps)

    def _refresh_live_data_tab(self, state: str, width: int, height: int, cam_fps: float) -> None:
        specs = getattr(self, "_specs_labels", None)
        if not specs:
            return
        if state == "on" and self._session_started_at > 0:
            uptime = int(max(0, time.monotonic() - self._session_started_at))
            mins, secs = divmod(uptime, 60)
            session_text = f"Active {mins:02d}:{secs:02d} · {self._frames_rendered} frames rendered"
        else:
            session_text = f"Standby · {self._frames_rendered} total frames"

        worker_fps = self.hand_detection.snapshot().processing_fps
        rates_text = (
            f"Cam {cam_fps:.0f} FPS · View {self._display_fps:.0f} FPS · AI {worker_fps:.0f} FPS"
            if state == "on"
            else "Capture — · Preview — · AI —"
        )
        res_text = f"{width}×{height}" if (state == "on" and width > 0) else "1280×720"
        noise_str = "ON" if self.preview_noise_cleaner_enabled else "OFF"
        mirror_str = "ON" if self.mirror_preview else "OFF"
        input_text = f"{res_text} · Mirror {mirror_str} · Denoise {noise_str}"

        self._configure_cached("spec_session", specs["session"], text=session_text)
        self._configure_cached("spec_rates", specs["rates"], text=rates_text)
        self._configure_cached("spec_input", specs["input"], text=input_text)

    @staticmethod
    def _hand_kind():
        return DetectorKind.HAND

    def _layout_main(self, event) -> None:
        width, height = max(1, event.width), max(1, event.height)
        if width < 100 or height < 100:
            return
        margin, gap = 14, 12
        header_h = 76
        footer_h = 46
        inner_w = max(1, width - margin * 2)
        body_y = margin + header_h + gap
        body_h = max(1, height - margin * 2 - header_h - footer_h - gap * 2)
        footer_y = body_y + body_h + gap

        hand_width = max(350, min(400, round(inner_w * 0.32)))
        preview_width = max(1, inner_w - gap - hand_width)
        hand_x = margin + preview_width + gap

        placements = (
            (self._header_window_id, self._header_card, margin, margin, inner_w, header_h),
            (self._preview_window_id, self._preview_card, margin, body_y, preview_width, body_h),
            (self._hand_window_id, self._hand_card, hand_x, body_y, hand_width, body_h),
            (self._footer_window_id, self._footer_card, margin, footer_y, inner_w, footer_h),
        )
        for win_id, card, x, y, w, h in placements:
            card.set_backdrop_origin(x, y)
            self.water_backdrop.coords(win_id, x, y)
            self.water_backdrop.itemconfigure(win_id, width=w, height=h)
            card.refresh_glass(w, h)

    def _show_placeholder(self) -> None:
        target = self._active_preview_label()
        width, height = self._preview_size()
        if self._placeholder is None or self._placeholder_size != (width, height):
            base = Image.new("RGB", (width, height), VIDEO_BG)
            top = np.asarray((10, 22, 42), dtype=np.float32)
            bottom = np.asarray((16, 40, 68), dtype=np.float32)
            ramp = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
            pixels = np.repeat(
                top[None, None, :] * (1 - ramp) + bottom[None, None, :] * ramp,
                width,
                axis=1,
            ).astype(np.uint8)
            inner = Image.fromarray(pixels, mode="RGB")
            draw_inner = ImageDraw.Draw(inner)
            cx, cy = width // 2, height // 2 - (10 if width < 450 else 22)
            scale = 0.68 if width < 450 else 1.0
            rw, rh = round(42 * scale), round(28 * scale)
            lr = round(12 * scale)
            draw_inner.rounded_rectangle(
                (cx - rw, cy - rh, cx + rw, cy + rh),
                radius=round(16 * scale),
                outline="#38bdf8",
                width=2,
            )
            draw_inner.ellipse((cx - lr, cy - lr, cx + lr, cy + lr), outline="#34d399", width=2)
            draw_inner.text(
                (cx, cy + round(52 * scale)),
                "CAMERA OFF",
                fill=TEXT,
                font=_font(12 if width < 450 else 15),
                anchor="mm",
            )
            if width >= 450:
                draw_inner.text(
                    (cx, cy + 78),
                    "Click Turn Camera ON above to begin",
                    fill=MUTED,
                    font=_font(10),
                    anchor="mm",
                )
            mask = Image.new("L", (width, height), 0)
            ImageDraw.Draw(mask).rounded_rectangle(
                (0, 0, max(1, width - 1), max(1, height - 1)),
                radius=self._frame_corner_radius,
                fill=255,
            )
            base.paste(inner, (0, 0), mask)
            self._placeholder = ImageTk.PhotoImage(base, master=self)
            self._placeholder_size = (width, height)
        if self._photo is not self._placeholder or self._photo_target is not target:
            target.configure(image=self._placeholder)
            self._photo_target = target
        self._photo = self._placeholder
        self._photo_size = (width, height)

    def _draw_hud_pill(
        self, annotated: np.ndarray, text: str, border_bgr: tuple[int, int, int]
    ) -> None:
        """Draw a translucent colorful HUD pill vertically down & centered on video."""
        height, width = annotated.shape[:2]
        if width < 180 or height < 120 or not text:
            return
        font_scale = 0.56 if width >= 640 else (0.46 if width >= 420 else 0.36)
        pad_x, pad_y = (18, 9) if width >= 420 else (10, 5)
        (tw, th), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
        box_w = min(width - 16, tw + pad_x * 2)
        box_h = th + baseline + pad_y * 2
        x1 = max(8, (width - box_w) // 2)
        y2 = height - (12 if height >= 260 else 8)
        y1 = max(8, y2 - box_h)
        x2 = min(width - 8, x1 + box_w)

        roi = annotated[y1:y2, x1:x2]
        overlay = roi.copy()
        overlay[:] = (32, 18, 10)
        cv2.addWeighted(overlay, 0.75, roi, 0.25, 0.0, dst=roi)
        cv2.rectangle(annotated, (x1, y1), (x2, y2), border_bgr, 1, cv2.LINE_AA)
        tx = x1 + max(6, (box_w - tw) // 2)
        ty = y1 + pad_y + th
        cv2.putText(
            annotated,
            text,
            (tx, ty),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (255, 248, 240),
            1,
            cv2.LINE_AA,
        )

    def _draw_hand_overlays(self, frame, candidates, tracks, *, copy_frame: bool = True):
        """Draw clean, minimal 21-point hand skeletons, pinch halos, and one HUD pill."""
        annotated = frame.copy() if copy_frame else frame
        height, width = annotated.shape[:2]
        now = time.monotonic()

        if self._last_overlay_mirror != self.mirror_preview:
            self._smoothed_landmarks.clear()
            self._last_overlay_mirror = self.mirror_preview

        # BGR palette: Sky Cyan, Emerald Mint
        palette = (
            (248, 189, 56),
            (153, 211, 52),
        )
        seen_keys: set[int] = set()
        hud_summary = ""
        hud_color = palette[0]
        active_idx, _active_lbl = self._active_hand_entry(candidates, tracks)

        for index, candidate in enumerate(candidates or ()):
            track = tracks[index] if tracks and index < len(tracks) else None
            points = getattr(candidate, "image_points", None)
            if points is None or len(points) != 21:
                continue

            pts_arr = np.asarray(points[:, :2], dtype=np.float32).copy()
            if not self.mirror_preview:
                pts_arr[:, 0] = 1.0 - pts_arr[:, 0]

            track_key = int(getattr(track, "track_id", -(index + 1))) if track else -(index + 1)
            seen_keys.add(track_key)
            prev_entry = self._smoothed_landmarks.get(track_key)
            if prev_entry is not None and (now - prev_entry[1]) <= 0.35:
                delta = float(np.mean(np.linalg.norm(pts_arr - prev_entry[0], axis=1)))
                alpha = float(np.clip(0.50 + delta * 14.0, 0.50, 0.96))
                pts_arr = alpha * pts_arr + (1.0 - alpha) * prev_entry[0]
            self._smoothed_landmarks[track_key] = (pts_arr, now)

            xy: list[tuple[int, int]] = []
            visible: list[bool] = []
            for px, py in pts_arr:
                in_frame = 0.0 <= px <= 1.0 and 0.0 <= py <= 1.0
                x = max(0, min(width - 1, int(round(float(px) * (width - 1)))))
                y = max(0, min(height - 1, int(round(float(py) * (height - 1)))))
                xy.append((x, y))
                visible.append(in_frame)

            palm_norm = np.mean(pts_arr[[0, 5, 9, 13, 17]], axis=0)
            palm_in_frame = 0.0 <= float(palm_norm[0]) <= 1.0 and 0.0 <= float(palm_norm[1]) <= 1.0
            palm_xy = (
                max(0, min(width - 1, int(round(float(palm_norm[0]) * (width - 1))))),
                max(0, min(height - 1, int(round(float(palm_norm[1]) * (height - 1))))),
            )

            color = palette[index % len(palette)]
            for first, second in HAND_CONNECTIONS:
                if visible[first] and visible[second]:
                    cv2.line(annotated, xy[first], xy[second], color, 2, cv2.LINE_AA)
            for lm_idx, (point, is_visible) in enumerate(zip(xy, visible)):
                if is_visible:
                    if lm_idx in (4, 8):
                        cv2.circle(annotated, point, 5, (255, 255, 255), -1, cv2.LINE_AA)
                        cv2.circle(annotated, point, 8, color, 2, cv2.LINE_AA)
                    else:
                        cv2.circle(annotated, point, 3, (245, 251, 255), -1, cv2.LINE_AA)

            gesture = getattr(track, "stable_gesture", "UNKNOWN") if track else "UNKNOWN"
            if gesture == "UNKNOWN":
                gesture = getattr(candidate, "gesture", "UNKNOWN")
            if index == active_idx:
                action = self._resolve_action_label(gesture)[0]
                if self.gesture_mouse.active:
                    _lg, _la, picked_g, picked_a, picked_fresh = self.gesture_mouse.get_caption_state(now)
                    if picked_fresh and picked_g:
                        hud_summary = f"PICKED: {picked_g}  ·  {picked_a}"
                        hud_color = (56, 189, 248) if picked_g == "PEACE" else (153, 211, 52)
                    else:
                        hud_summary = f"NOW: {gesture}  ·  {action}" if gesture != "UNKNOWN" else "Hand detected"
                        hud_color = (153, 211, 52) if gesture != "UNKNOWN" else palette[0]
                else:
                    hud_summary = f"NOW: {gesture}  ·  {action}" if gesture != "UNKNOWN" else "Hand detected"
                    hud_color = (153, 211, 52) if gesture != "UNKNOWN" else palette[0]

            # Middle-of-palm pointer anchor mark + endpoint link (remains steady as fingers extend).
            if palm_in_frame:
                anchor_color = (
                    (56, 189, 248)
                    if gesture == "PEACE"
                    else (153, 211, 52)
                    if gesture in ("THUMB TAP", "PINCH", "POINTING")
                    else color
                )
                px_c, py_c = palm_xy
                if visible[8]:
                    cv2.line(annotated, palm_xy, xy[8], (120, 190, 225), 1, cv2.LINE_AA)
                cv2.circle(annotated, palm_xy, 12, anchor_color, 2, cv2.LINE_AA)
                cv2.circle(annotated, palm_xy, 6, (10, 20, 36), -1, cv2.LINE_AA)
                cv2.circle(annotated, palm_xy, 4, (255, 255, 255), -1, cv2.LINE_AA)
                for dx, dy in ((-15, -10), (10, 15)):
                    cv2.line(annotated, (px_c + dx, py_c), (px_c + dy, py_c), anchor_color, 1, cv2.LINE_AA)
                    cv2.line(annotated, (px_c, py_c + dx), (px_c, py_c + dy), anchor_color, 1, cv2.LINE_AA)

            # Endpoint mark at last fingertip + active click feedback rings.
            if visible[8]:
                ex, ey = xy[8]
                cv2.circle(annotated, (ex, ey), 11, (248, 189, 56), 1, cv2.LINE_AA)
                for dx, dy in ((-14, -8), (8, 14)):
                    cv2.line(annotated, (ex + dx, ey), (ex + dy, ey), (255, 248, 240), 1, cv2.LINE_AA)
                    cv2.line(annotated, (ex, ey + dx), (ex, ey + dy), (255, 248, 240), 1, cv2.LINE_AA)

            if gesture in ("PINCH", "OK SIGN") and visible[4] and visible[8]:
                cv2.line(annotated, xy[4], xy[8], (153, 211, 52), 2, cv2.LINE_AA)
                mid = ((xy[4][0] + xy[8][0]) // 2, (xy[4][1] + xy[8][1]) // 2)
                cv2.circle(annotated, mid, 9, (153, 211, 52), 2, cv2.LINE_AA)
            elif gesture == "THUMB TAP" and visible[4] and visible[7]:
                cv2.line(annotated, xy[4], xy[7], (153, 211, 52), 2, cv2.LINE_AA)
                mid = ((xy[4][0] + xy[7][0]) // 2, (xy[4][1] + xy[7][1]) // 2)
                cv2.circle(annotated, mid, 9, (153, 211, 52), 2, cv2.LINE_AA)
            elif gesture == "PEACE" and visible[8] and visible[12]:
                cv2.line(annotated, xy[6], xy[12], (56, 189, 248), 1, cv2.LINE_AA)
                cv2.circle(annotated, xy[12], 10, (56, 189, 248), 2, cv2.LINE_AA)
            elif gesture == "APP SWITCH" and visible[4] and visible[5] and visible[17]:
                cv2.line(annotated, xy[4], xy[5], (238, 211, 34), 2, cv2.LINE_AA)
                cv2.line(annotated, xy[5], xy[17], (238, 211, 34), 2, cv2.LINE_AA)
                if palm_in_frame:
                    px_c, py_c = palm_xy
                    cv2.line(annotated, (px_c - 22, py_c), (px_c - 32, py_c), (238, 211, 34), 2, cv2.LINE_AA)
                    cv2.line(annotated, (px_c + 22, py_c), (px_c + 32, py_c), (238, 211, 34), 2, cv2.LINE_AA)

        if hud_summary and width >= 180 and not (self._mini_mode and height < 210):
            self._draw_hud_pill(annotated, hud_summary, hud_color)

        self._smoothed_landmarks = {
            k: v
            for k, v in self._smoothed_landmarks.items()
            if k in seen_keys or (now - v[1]) <= 0.4
        }
        return annotated


def _fit_window_to_screen(root: tk.Tk) -> None:
    """Size and center the window cleanly inside the current display bounds."""
    screen_w = max(800, root.winfo_screenwidth())
    screen_h = max(600, root.winfo_screenheight())
    win_w = min(1360, max(960, screen_w - 46))
    win_h = min(840, max(660, screen_h - 68))
    min_w = min(win_w, 1120)
    min_h = min(win_h, 690)
    pos_x = max(0, (screen_w - win_w) // 2)
    pos_y = max(0, (screen_h - win_h - 32) // 2)
    root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
    root.minsize(min_w, min_h)


def _bring_window_to_front(root: tk.Tk) -> None:
    """Raise and focus the GestureFlow AI window reliably above all Windows apps."""
    try:
        root.update_idletasks()
        root.deiconify()
        try:
            root.state("normal")
        except tk.TclError:
            pass
        if root.winfo_width() < 400 or root.winfo_height() < 300:
            _fit_window_to_screen(root)
        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                hwnd = int(root.winfo_id())
                target_hwnd = (
                    int(user32.GetAncestor(hwnd, 2) or 0)
                    or int(user32.GetParent(hwnd) or 0)
                    or hwnd
                )
                fg_hwnd = user32.GetForegroundWindow()
                fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
                cur_tid = kernel32.GetCurrentThreadId()
                attached = False
                if fg_tid and fg_tid != cur_tid:
                    attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
                try:
                    user32.ShowWindow(target_hwnd, 9)  # SW_RESTORE
                    user32.ShowWindow(target_hwnd, 5)  # SW_SHOW
                    # HWND_TOPMOST (-1) then HWND_NOTOPMOST (-2) to pop to front cleanly
                    flags = 0x0002 | 0x0001 | 0x0040  # SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
                    user32.SetWindowPos(target_hwnd, -1, 0, 0, 0, 0, flags)
                    user32.BringWindowToTop(target_hwnd)
                    user32.SetForegroundWindow(target_hwnd)
                    user32.SetWindowPos(target_hwnd, -2, 0, 0, 0, 0, flags)
                finally:
                    if attached:
                        user32.AttachThreadInput(fg_tid, cur_tid, False)
            except Exception:
                pass
        root.lift()
        root.attributes("-topmost", True)
        root.update()
        root.attributes("-topmost", False)
        root.focus_force()
    except tk.TclError:
        pass


def main(*, start_in_tray: bool = False) -> None:
    guard = SingleInstanceGuard()
    if not guard.acquire_or_wake():
        # Existing 24/7 tray instance has been signaled to pop to front.
        return

    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    root = tk.Tk()
    root.title("GestureFlow AI")
    try:
        ico_path, png_path = generate_app_icons()
        if sys.platform == "win32" and ico_path.is_file():
            root.iconbitmap(default=str(ico_path))
        if png_path.is_file():
            icon_img = ImageTk.PhotoImage(Image.open(png_path), master=root)
            root._app_icon_photo = icon_img  # Keep reference alive
            root.iconphoto(True, icon_img)
    except Exception:
        pass
    _fit_window_to_screen(root)
    configure_glass_style(root)
    window = LiquidGlassWindow(root)
    window._instance_guard = guard
    window.pack(fill="both", expand=True)
    # On Windows, closing the main window (X) hides cleanly to the 24/7 System Tray;
    # on macOS/Linux (where no tray icon is registered), close exits cleanly.
    close_handler = window._hide_to_tray if sys.platform == "win32" else window._on_close
    root.protocol("WM_DELETE_WINDOW", close_handler)
    if start_in_tray:
        try:
            root.withdraw()
        except tk.TclError:
            pass
        root.after(80, window._hide_to_tray)
        print("GestureFlow AI running 24/7 in the taskbar system tray.", flush=True)
    else:
        root.after(40, lambda: _bring_window_to_front(root))
        print("GestureFlow AI window is open. Close (X) hides to 24/7 Tray; Exit in tray quits.", flush=True)
    root.mainloop()
