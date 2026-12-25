import os
import ctypes
import tkinter as tk
from tkinter import ttk
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageTk

from gestureflow_ai.coordinator import DetectorKind, FrameCoordinator
from gestureflow_ai.camera.capture import CameraCapture as CameraService, CameraStatus
from gestureflow_ai.hand_gesture_advanced import AdvancedHandDetectionWorker
from gestureflow_ai.camera.noise_cleaner import CameraNoiseCleaner
from gestureflow_ai.gesture_mouse_control import GestureMouseController
from gestureflow_ai.ui.water_effects import GestureCaptionOverlay, WaterCursorOverlay


# --- Visual constants ---
PREVIEW_BG = "#0f1620"
VIDEO_BG = "#0a0f14"
TEXT = "#e8eaed"
MUTED = "#6a7b8d"
ACCENT = "#2a7ae2"
ACCENT_HOVER = "#1d5fc4"
DANGER = "#b42318"
DANGER_HOVER = "#8a1a13"
HAND_CANDIDATE_COLOR = (0, 255, 0)
HAND_TRACK_COLOR = (0, 200, 255)


def _enable_windows_dpi() -> None:
    """Set Windows DPI awareness for proper scaling on high-DPI displays."""
    import sys
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
OFF_MESSAGE = "Camera is off"
REQUESTED_WIDTH = 1280
REQUESTED_HEIGHT = 720
REQUESTED_FPS = 30


def _placeholder_image(width: int, height: int) -> Image.Image:
    """Create a placeholder image for the camera preview area."""
    import numpy as np
    from PIL import Image
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    arr[:] = (40, 44, 48)  # PREVIEW_BG color
    return Image.fromarray(arr)


def _draw_camera_icon(draw: ImageDraw.ImageDraw, center_x: int, center_y: int) -> None:
    """Draw a camera icon on the given draw context."""
    color = "#6a7b8d"
    body = (center_x - 54, center_y - 34, center_x + 54, center_y + 34)
    draw.rounded_rectangle(body, radius=12, outline=color, width=5)
    draw.rounded_rectangle(
        (center_x + 18, center_y - 52, center_x + 48, center_y - 32),
        radius=4,
        outline=color,
        width=5,
    )
    draw.ellipse(
        (center_x - 20, center_y - 20, center_x + 20, center_y + 20),
        outline=color,
        width=5,
    )
    draw.line(
        (center_x - 70, center_y + 48, center_x + 70, center_y - 52),
        fill="#9aabbd",
        width=5,
    )


def _fit_image(image: Image.Image, width: int, height: int, background: str) -> Image.Image:
    """Fit an image into a canvas with the given background."""
    canvas = Image.new("RGB", (width, height), background)
    scale = min(width / image.width, height / image.height)
    resized = image.resize(
        (max(1, int(image.width * scale)), max(1, int(image.height * scale))),
        Image.Resampling.BILINEAR,
    )
    x = (width - resized.width) // 2
    y = (height - resized.height) // 2
    canvas.paste(resized, (x, y))
    return canvas


def _fit_font(draw: ImageDraw.ImageDraw, text: str, max_width: int, size: int) -> ImageFont.ImageFont:
    """Find a font size that fits within max_width."""
    font = _font(size)
    while size > 12:
        bbox = draw.textbbox((0, 0), text, font=font)
        if bbox[2] - bbox[0] <= max_width:
            return font
        size -= 1
        font = _font(size)
    return font


def _font(size: int) -> ImageFont.ImageFont:
    """Load a Segoe UI font at the given size, falling back to default."""
    windows = os.environ.get("WINDIR", r"C:\Windows")
    path = os.path.join(windows, "Fonts", "segoeui.ttf")
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def main() -> None:
    _enable_windows_dpi()
    root = tk.Tk()
    root.title("GestureFlow AI")
    root.geometry("1180x760")
    root.minsize(1020, 680)
    root.configure(bg=PREVIEW_BG)
    window = MainWindow(root)
    window.pack(fill="both", expand=True)
    root.protocol("WM_DELETE_WINDOW", window._on_close)
    root.mainloop()


class MainWindow(ttk.Frame):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.parent = parent

        self.camera = CameraService()
        self.coordinator = FrameCoordinator(self.camera)
        self._closing = False
        self._camera_active_for_tick = False
        self._tick_after_id: Optional[str] = None
        self._placeholder: Optional[ImageTk.PhotoImage] = None
        self._placeholder_size: Optional[tuple[int, int]] = None
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._photo_size: Optional[tuple[int, int]] = None
        self._photo_target: Optional[tk.Widget] = None
        self._rgb_canvas: Optional[np.ndarray] = None
        self._rgb_canvas_size: Optional[tuple[int, int]] = None
        self._corner_mask: Optional[np.ndarray] = None
        self._corner_mask_key: Optional[tuple[int, int, int]] = None
        self._frame_corner_radius: int = 0
        self._video_bg_rgb: tuple[int, int, int] = (10, 15, 20)
        self.preview_noise_cleaner_enabled = False
        self.mirror_preview = False
        self.camera_noise_cleaner = CameraNoiseCleaner()
        self._last_rendered_frame_seq: Optional[int] = None
        self._last_rendered_hand_seq: Optional[int] = None
        self._last_rendered_noise: Optional[bool] = None
        self._last_rendered_mirror: Optional[bool] = None
        self._last_rendered_size: Optional[tuple[int, int]] = None
        self._display_fps: float = 0.0
        self._last_display_tick: float = 0.0
        self._frames_rendered: int = 0
        self._session_started_at: float = 0.0
        self._ui_cache: dict[str, object] = {}

        # GestureFlow AI runs the hand and gesture worker only.
        self.hand_detection = AdvancedHandDetectionWorker(
            frame_provider=self.camera.get_frame,
            coordinator=self.coordinator,
            kind=DetectorKind.HAND,
        )

        self.coordinator.start()

        self._build()
        self.water_cursor = WaterCursorOverlay(self.parent)
        self.gesture_caption_overlay = GestureCaptionOverlay(self.parent)
        self.gesture_mouse = GestureMouseController(
            self.parent,
            protected_widgets=(self.quit_button,),
            on_click=self._on_gesture_click,
            on_button=self.water_cursor.set_pressed,
            on_active=self.water_cursor.set_active,
            on_mode=self.water_cursor.set_mode,
        )
        self._enable_dpi_awareness()
        self._tick_after_id = self.after(16, self._tick)

    def _enable_dpi_awareness(self) -> None:
        _enable_windows_dpi()

    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # --- Header bar ---
        header = ttk.Frame(self)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        header.columnconfigure(1, weight=1)

        ttk.Label(header, text="GestureFlow AI", font=("Segoe UI", 16, "bold")).grid(row=0, column=0, sticky="w")

        status_frame = ttk.Frame(header)
        status_frame.grid(row=0, column=1, sticky="e")
        status_frame.columnconfigure((0, 2, 4), weight=1)

        ttk.Label(status_frame, text="State:", font=("Segoe UI", 9)).grid(row=0, column=0, sticky="e", padx=(0, 4))
        self.state_value = ttk.Label(status_frame, text="OFF", font=("Segoe UI", 9, "bold"), foreground=MUTED)
        self.state_value.grid(row=0, column=1, sticky="w", padx=(0, 16))

        ttk.Label(status_frame, text="Resolution:", font=("Segoe UI", 9)).grid(row=0, column=2, sticky="e", padx=(0, 4))
        self.resolution_value = ttk.Label(status_frame, text="—", font=("Segoe UI", 9))
        self.resolution_value.grid(row=0, column=3, sticky="w", padx=(0, 16))

        ttk.Label(status_frame, text="FPS:", font=("Segoe UI", 9)).grid(row=0, column=4, sticky="e", padx=(0, 4))
        self.fps_value = ttk.Label(status_frame, text="—", font=("Segoe UI", 9))
        self.fps_value.grid(row=0, column=5, sticky="w")

        # --- Video preview ---
        preview_container = ttk.Frame(self)
        preview_container.grid(row=1, column=0, sticky="nsew", padx=12, pady=6)
        preview_container.columnconfigure(0, weight=1)
        preview_container.rowconfigure(0, weight=1)

        self.preview_label = ttk.Label(preview_container, background=VIDEO_BG, anchor="center")
        self.preview_label.grid(row=0, column=0, sticky="nsew")

        # --- Notice bar ---
        notice_frame = ttk.Frame(self)
        notice_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 6))
        notice_frame.columnconfigure(0, weight=1)
        self.notice_value = ttk.Label(notice_frame, text="", font=("Segoe UI", 9), foreground=MUTED, anchor="center")
        self.notice_value.grid(row=0, column=0, sticky="ew")

        # --- Control panel ---
        controls = ttk.Frame(self)
        controls.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 12))
        controls.columnconfigure((0, 1, 2), weight=1)

        # Camera toggle
        cam_frame = ttk.LabelFrame(controls, text="Camera", padding=8)
        cam_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        cam_frame.columnconfigure(0, weight=1)

        self.toggle_button = ttk.Button(
            cam_frame,
            text="Turn Camera ON",
            command=self._toggle_camera,
            width=18,
        )
        self.toggle_button.grid(row=0, column=0, pady=4, sticky="ew")

        # Hand detection
        hand_frame = ttk.LabelFrame(controls, text="Hand Detection", padding=8)
        hand_frame.grid(row=0, column=1, sticky="nsew", padx=6)
        hand_frame.columnconfigure(0, weight=1)

        self.hand_info = ttk.Label(hand_frame, text="Turn the camera on before starting hand detection.", font=("Segoe UI", 9), foreground=MUTED, anchor="center", wraplength=180)
        self.hand_info.grid(row=0, column=0, pady=(0, 6), sticky="ew")

        hand_btn_row = ttk.Frame(hand_frame)
        hand_btn_row.grid(row=1, column=0, sticky="ew")
        hand_btn_row.columnconfigure((0, 1), weight=1)

        self.start_hand_button = ttk.Button(hand_btn_row, text="Start", command=lambda: self._set_detector(DetectorKind.HAND, True), width=10, state="disabled")
        self.start_hand_button.grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self.stop_hand_button = ttk.Button(hand_btn_row, text="Stop", command=lambda: self._set_detector(DetectorKind.HAND, False), width=10, state="disabled")
        self.stop_hand_button.grid(row=0, column=1, padx=(4, 0), sticky="ew")

        self.gesture_control_button = ttk.Button(
            hand_frame,
            text="Enable Gesture Control",
            command=self._toggle_gesture_control,
            state="disabled",
        )
        self.gesture_control_button.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        self.gesture_guide = ttk.Label(
            hand_frame,
            text="POINTING: aim from palm center\nTHUMB TAP / PINCH: left-click & drag  ·  PEACE (V): right-click\nOPEN HAND: release + move palm up/down scroll",
            font=("Segoe UI", 8),
            foreground=MUTED,
            anchor="center",
            justify="center",
            wraplength=270,
        )
        self.gesture_guide.grid(row=3, column=0, sticky="ew", pady=(5, 0))
        self.gesture_control_info = ttk.Label(
            hand_frame,
            text="Enable gesture control to use the cursor across your desktop.",
            font=("Segoe UI", 8),
            foreground=MUTED,
            anchor="center",
            wraplength=240,
        )
        self.gesture_control_info.grid(row=4, column=0, sticky="ew", pady=(4, 0))

        # Quit button
        quit_frame = ttk.Frame(controls)
        quit_frame.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        quit_frame.columnconfigure(0, weight=1)
        self.quit_button = ttk.Button(quit_frame, text="Quit", command=self._on_close, width=10)
        self.quit_button.grid(row=0, column=0, sticky="e")

    def _toggle_gesture_control(self) -> None:
        if self.gesture_mouse.active:
            self.gesture_mouse.stop()
            self.gesture_control_button.configure(text="Enable Desktop Gesture Control")
            self.gesture_control_info.configure(
                text="Gesture control is off.",
                foreground=MUTED,
            )
            return

        if self.camera.snapshot().state != "on":
            self.gesture_control_info.configure(
                text="Turn on the camera and hand detection first.",
                foreground=DANGER,
            )
            return
        if not self.coordinator.is_enabled(DetectorKind.HAND):
            self._set_detector(DetectorKind.HAND, True)
        if self.gesture_mouse.start():
            self.gesture_control_button.configure(text="Disable Desktop Gesture Control")
            self.gesture_control_info.configure(
                text="Active across the desktop · show one clear hand to begin.",
                foreground="#65e6b3" if hasattr(self, "water_backdrop") else "#1b7f3a",
            )
        else:
            self.gesture_control_info.configure(
                text="Gesture control requires Windows or macOS.",
                foreground=DANGER,
            )

    def _on_gesture_click(self, screen_point=None) -> None:
        if hasattr(self, "water_cursor"):
            self.water_cursor.splash(screen_point)
        water_surface = getattr(self, "water_backdrop", None)
        if water_surface is None:
            return
        try:
            if screen_point is None:
                water_surface.tap()
                return
            left, top = water_surface.winfo_rootx(), water_surface.winfo_rooty()
            x, y = screen_point[0] - left, screen_point[1] - top
            if 0 <= x < water_surface.winfo_width() and 0 <= y < water_surface.winfo_height():
                water_surface.tap(x, y)
        except Exception:
            water_surface.tap()

    def _toggle_camera(self) -> None:
        status = self.camera.snapshot()
        if status.state == "on":
            self.gesture_mouse.stop()
            self.camera.stop()
            self.hand_detection.set_enabled(False)
            self.coordinator.disable(DetectorKind.HAND)
        else:
            # Try to start the camera; if it fails, keep it off but refresh UI
            started = self.camera.start()
            if not started:
                self._refresh()
                return
            # Start only the gesture detector when the camera becomes ready.
            self.coordinator.enable(DetectorKind.HAND)
            self.hand_detection.set_enabled(True)
        self._refresh()

    def _set_detector(self, kind: DetectorKind, enable: bool) -> None:
        import traceback
        if kind != DetectorKind.HAND:
            return
        try:
            if enable:
                self.coordinator.enable(kind)
                self.hand_detection.set_enabled(True)
            else:
                self.coordinator.disable(kind)
                if kind == DetectorKind.HAND:
                    self.hand_detection.set_enabled(False)
                    self.gesture_mouse.stop()
        except Exception as e:
            print(f"[DIAG EXCEPTION] {kind.name} {enable=}: {e}")
            traceback.print_exc()
        self._refresh()

    def _on_close(self) -> None:
        self._closing = True
        if self._tick_after_id is not None:
            try:
                self.after_cancel(self._tick_after_id)
            except tk.TclError:
                pass
            self._tick_after_id = None
        share_win = getattr(self, "_device_share_window", None)
        if share_win is not None:
            try:
                if share_win.winfo_exists():
                    share_win._close()
            except Exception:
                pass
            self._device_share_window = None
        water_surface = getattr(self, "water_backdrop", None)
        if water_surface is not None and hasattr(water_surface, "stop"):
            try:
                water_surface.stop()
            except Exception:
                pass
        if hasattr(self, "water_cursor"):
            try:
                self.water_cursor.destroy()
            except Exception:
                pass
        if hasattr(self, "gesture_caption_overlay"):
            try:
                self.gesture_caption_overlay.destroy()
            except Exception:
                pass
        self.gesture_mouse.stop()
        self.hand_detection.shutdown(timeout=1.0)
        self.coordinator.stop()
        self.camera.shutdown(timeout=2.0)
        self.parent.destroy()

    def _configure_cached(self, key: str, widget, **kwargs) -> None:
        if self._ui_cache.get(key) != kwargs:
            widget.configure(**kwargs)
            self._ui_cache[key] = kwargs

    def _tick(self) -> None:
        import time as _time

        self._tick_after_id = None
        started = _time.perf_counter()
        try:
            self._refresh()
        except Exception as exc:
            self._configure_cached(
                "hand_info",
                self.hand_info,
                text=f"UI error: {exc}",
                foreground="#b42318",
            )
        finally:
            if not self._closing:
                elapsed_ms = (_time.perf_counter() - started) * 1000.0
                # Poll at ~60 Hz while camera is active for smooth video pacing,
                # and drop to lightweight idle polling while camera is off.
                target_ms = 16 if self._camera_active_for_tick else 60
                delay = max(4, int(target_ms - elapsed_ms))
                self._tick_after_id = self.after(delay, self._tick)

    def _refresh(self) -> None:
        import time as _time

        status = self.camera.snapshot()
        self._camera_active_for_tick = status.state in ("starting", "on")
        preview_size = self._preview_size()
        force_redraw = (
            preview_size != self._last_rendered_size
            or self.preview_noise_cleaner_enabled != self._last_rendered_noise
            or self.mirror_preview != self._last_rendered_mirror
        )

        # Keep the camera preview on the newest capture frame while hand
        # inference runs asynchronously to avoid overloading the machine.
        frame, results, _synced, frame_seq = self.coordinator.compose_if_newer(
            prefer_latest_frame=True,
            last_frame_seq=None if force_redraw else self._last_rendered_frame_seq,
        )

        # GestureFlow AI composes only the hand detector with the camera frame.
        hand_result = results.get(DetectorKind.HAND)
        hand_seq = hand_result.source_seq if hand_result else None

        # If a new detection result arrived while the camera is still on the
        # previous frame, fetch a fresh copy so landmarks update immediately.
        if (
            frame is None
            and status.state == "on"
            and frame_seq is not None
            and hand_seq != self._last_rendered_hand_seq
        ):
            frame, results, _synced, frame_seq = self.coordinator.compose_if_newer(
                prefer_latest_frame=True,
                last_frame_seq=None,
            )
            hand_result = results.get(DetectorKind.HAND)
            hand_seq = hand_result.source_seq if hand_result else None

        self._process_device_share_gestures(hand_result)

        share_win = getattr(self, "_device_share_window", None)
        share_armed = False
        if share_win is not None:
            try:
                share_armed = bool(
                    share_win.winfo_exists() and getattr(share_win, "_gesture_armed", False)
                )
            except Exception:
                share_armed = False

        if self.gesture_mouse.active:
            if share_armed:
                self.gesture_mouse.stop()
            elif status.state != "on" or not self.coordinator.is_enabled(DetectorKind.HAND):
                self.gesture_mouse.stop()
                if not hasattr(self, "water_backdrop"):
                    self._configure_cached(
                        "gesture_ctrl_btn",
                        self.gesture_control_button,
                        text="Enable Desktop Gesture Control",
                    )
                cache_key = (
                    "gesture_badge"
                    if hasattr(self, "gesture_badge")
                    and self.gesture_control_info is self.gesture_badge
                    else "gesture_ctrl_info"
                )
                self._configure_cached(
                    cache_key,
                    self.gesture_control_info,
                    text="Mouse off  ·  Camera off",
                    foreground=MUTED,
                )
            else:
                candidates = hand_result.hand_candidates if hand_result else ()
                tracks = hand_result.hand_visible_tracks if hand_result else ()
                message = self.gesture_mouse.update(
                    candidates or (),
                    tracks or (),
                    source_seq=hand_seq,
                )
                active_color = "#65e6b3" if hasattr(self, "water_backdrop") else "#1b7f3a"
                color = active_color if message.startswith("Dragging") else ACCENT
                cache_key = (
                    "gesture_badge"
                    if hasattr(self, "gesture_badge")
                    and self.gesture_control_info is self.gesture_badge
                    else "gesture_ctrl_info"
                )
                self._configure_cached(
                    cache_key,
                    self.gesture_control_info,
                    text=message,
                    foreground=color,
                )

        # Stop workers if camera is off (keep enabled while starting so frames flow immediately)
        if status.state not in ("on", "starting"):
            if self.coordinator.is_enabled(DetectorKind.HAND):
                self.coordinator.disable(DetectorKind.HAND)
            self._last_rendered_frame_seq = None
            self._last_rendered_hand_seq = None
            self._display_fps = 0.0
            self._last_display_tick = 0.0
            self._session_started_at = 0.0
        elif status.state == "on" and self._session_started_at == 0.0:
            self._session_started_at = _time.monotonic()

        # Update display status
        self._update_hand_display(hand_result)
        self._set_status_display(
            status.state,
            status.message,
            status.width,
            status.height,
            status.fps,
        )
        if status.state == "on":
            # Skip pixel video blit when dashboard is iconified/tray-hidden (not in Mini mode),
            # while continuing to update AI, mouse control, and native screen captions smoothly.
            preview_hidden = bool(getattr(self, "_hidden_to_tray", False))
            if not preview_hidden and not getattr(self, "_mini_mode", False):
                try:
                    preview_hidden = self.parent.state() == "iconic"
                except Exception:
                    preview_hidden = False
            if frame is not None and not preview_hidden:
                is_new_frame = frame_seq != self._last_rendered_frame_seq
                if is_new_frame:
                    now_tick = _time.perf_counter()
                    if self._last_display_tick > 0:
                        dt = now_tick - self._last_display_tick
                        if dt > 0:
                            inst_fps = 1.0 / dt
                            self._display_fps = (
                                inst_fps
                                if self._display_fps == 0.0
                                else (self._display_fps * 0.85 + inst_fps * 0.15)
                            )
                    self._last_display_tick = now_tick
                    self._frames_rendered += 1

                display = frame
                if getattr(self, "_overlays_use_normalized", False):
                    # Downscale to preview size BEFORE flipping & drawing overlays
                    # so mirror/denoise process 3x-15x fewer pixels per frame.
                    src_h, src_w = display.shape[:2]
                    pw, ph = preview_size
                    if src_w > pw or src_h > ph:
                        scale = min(pw / src_w, ph / src_h)
                        fit_w = max(1, min(pw, int(src_w * scale)))
                        fit_h = max(1, min(ph, int(src_h * scale)))
                        if (fit_w, fit_h) != (src_w, src_h):
                            display = cv2.resize(
                                display,
                                (fit_w, fit_h),
                                interpolation=cv2.INTER_LINEAR,
                            )
                if self.mirror_preview:
                    display = cv2.flip(display, 1)
                if self.preview_noise_cleaner_enabled:
                    display = self.camera_noise_cleaner.apply(display)
                if hand_result and hand_result.hand_candidates is not None:
                    try:
                        candidates = hand_result.hand_candidates or ()
                        tracks = hand_result.hand_visible_tracks or ()
                        display = self._draw_hand_overlays(
                            display, candidates, tracks, copy_frame=False
                        )
                    except Exception:
                        pass
                self._show_frame(display)
                self._last_rendered_frame_seq = frame_seq
                self._last_rendered_hand_seq = hand_seq
                self._last_rendered_noise = self.preview_noise_cleaner_enabled
                self._last_rendered_mirror = self.mirror_preview
                self._last_rendered_size = preview_size
            return
        self._show_placeholder()

    def _update_hand_display(self, hand_result) -> None:
        camera_on = self.camera.snapshot().state == "on"
        if hand_result is None:
            worker_state = self.hand_detection.snapshot()
            if camera_on and self.coordinator.is_enabled(DetectorKind.HAND):
                text = worker_state.message or "Hand detection is starting."
                color = DANGER if worker_state.state == "error" else ACCENT
                can_start = False
                can_stop = worker_state.state != "off"
            elif camera_on:
                text = "Hand detection is off."
                color = MUTED
                can_start = True
                can_stop = False
            else:
                text = "Turn the camera on before starting hand detection."
                color = MUTED
                can_start = False
                can_stop = False
        else:
            candidates = hand_result.hand_candidates or ()
            tracks = hand_result.hand_visible_tracks or ()
            gestures = []
            for index, candidate in enumerate(candidates):
                track = tracks[index] if index < len(tracks) else None
                label = getattr(track, "stable_gesture", "UNKNOWN") if track else "UNKNOWN"
                if label == "UNKNOWN":
                    label = getattr(candidate, "gesture", "UNKNOWN")
                if label != "UNKNOWN" and label not in gestures:
                    gestures.append(str(label))
            gesture_text = f" · {', '.join(gestures)}" if gestures else " · recognizing…"
            worker_state = self.hand_detection.snapshot()
            fps_text = (
                f" · {worker_state.processing_fps:.0f} FPS"
                if worker_state.processing_fps > 0
                else ""
            )
            text = f"Detected hands: {len(candidates)}{gesture_text}{fps_text}"
            color = "#1b7f3a" if len(candidates) > 0 else MUTED
            can_start = False
            can_stop = True
        self._configure_cached("hand_info", self.hand_info, text=text, foreground=color)

        self._configure_cached(
            "start_hand_btn",
            self.start_hand_button,
            state="normal" if can_start else "disabled",
        )
        self._configure_cached(
            "stop_hand_btn",
            self.stop_hand_button,
            state="normal" if can_stop else "disabled",
        )
        self._configure_cached(
            "gesture_ctrl_btn",
            self.gesture_control_button,
            state="normal" if camera_on else "disabled",
            text="Disable Desktop Gesture Control" if self.gesture_mouse.active else "Enable Desktop Gesture Control",
        )

    def _process_device_share_gestures(self, hand_result) -> None:
        """Hook for opt-in handoff windows provided by the liquid-glass UI."""

    def _set_status_display(
        self,
        state: str,
        message: str,
        width: int,
        height: int,
        fps: float,
    ) -> None:
        camera_source_box = getattr(self, "camera_source_box", None)
        if camera_source_box is not None:
            self._configure_cached(
                "camera_source_box",
                camera_source_box,
                state="readonly" if state in ("off", "error") else "disabled",
            )
        self._configure_cached(
            "state_value",
            self.state_value,
            text={"off": "OFF", "starting": "STARTING", "on": "ON", "stopping": "STOPPING", "error": "ERROR"}.get(state, state.upper()),
            foreground={"off": MUTED, "starting": ACCENT, "on": "#65e6b3" if hasattr(self, "water_backdrop") else "#1b7f3a", "stopping": "#e8a838", "error": DANGER}.get(state, TEXT),
        )
        if state == "on" and width > 0 and height > 0:
            self._configure_cached("resolution_value", self.resolution_value, text=f"{width} × {height}")
        else:
            self._configure_cached("resolution_value", self.resolution_value, text="—")
        if state == "on" and fps > 0:
            self._configure_cached("fps_value", self.fps_value, text=f"{fps:.0f} FPS")
        else:
            self._configure_cached("fps_value", self.fps_value, text="—")

        requested = f"Requested {REQUESTED_WIDTH} × {REQUESTED_HEIGHT} at {REQUESTED_FPS} FPS."
        if state == "error" and message:
            notice = message
        elif message and state != "off":
            notice = message
        else:
            notice = requested
        self._configure_cached("notice_value", self.notice_value, text=notice)

        if state == "starting":
            self._configure_cached("toggle_button", self.toggle_button, state="disabled", text="Opening Camera…")
        elif state == "stopping":
            self._configure_cached("toggle_button", self.toggle_button, state="disabled", text="Turning Camera OFF")
        elif state == "on":
            self._configure_cached("toggle_button", self.toggle_button, state="normal", text="Turn Camera OFF")
        else:
            self._configure_cached("toggle_button", self.toggle_button, state="normal", text="Turn Camera ON")

    def _active_preview_label(self):
        return self.preview_label

    def _preview_size(self) -> tuple[int, int]:
        target = self._active_preview_label()
        width = target.winfo_width()
        height = target.winfo_height()
        if width < 160 or height < 90:
            if target is not self.preview_label:
                return 340, 176
            return 800, 450
        return width, height

    def _show_placeholder(self) -> None:
        target = self._active_preview_label()
        size = self._preview_size()
        if self._placeholder is None or self._placeholder_size != size:
            image = _placeholder_image(size[0], size[1])
            self._placeholder = ImageTk.PhotoImage(image, master=self)
            self._placeholder_size = size
        if self._photo is not self._placeholder or self._photo_target is not target:
            target.configure(image=self._placeholder)
            self._photo_target = target
        self._photo = self._placeholder
        self._photo_size = size

    def _show_frame(self, frame) -> None:
        target = self._active_preview_label()
        width, height = self._preview_size()
        source_height, source_width = frame.shape[:2]
        scale = min(width / source_width, height / source_height)
        display_width = max(1, min(width, int(source_width * scale)))
        display_height = max(1, min(height, int(source_height * scale)))
        if (display_width, display_height) != (source_width, source_height):
            frame = cv2.resize(
                frame,
                (display_width, display_height),
                interpolation=cv2.INTER_LINEAR,
            )
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        size = (width, height)
        if self._rgb_canvas is None or self._rgb_canvas_size != size:
            self._rgb_canvas = np.empty((height, width, 3), dtype=np.uint8)
            self._rgb_canvas[:, :] = self._video_bg_rgb
            self._rgb_canvas_size = size
            self._last_fit_box = None
        fit_box = (display_width, display_height)
        if fit_box != size and getattr(self, "_last_fit_box", None) != fit_box:
            self._rgb_canvas[:, :] = self._video_bg_rgb
        self._last_fit_box = fit_box
        x0 = max(0, (width - display_width) // 2)
        y0 = max(0, (height - display_height) // 2)
        self._rgb_canvas[y0:y0 + display_height, x0:x0 + display_width] = rgb
        r = min(self._frame_corner_radius, display_width // 2, display_height // 2)
        if r > 0:
            mask_key = (r,)
            if self._corner_mask_key != mask_key:
                box = 2 * r
                mask_img = Image.new("L", (box, box), 0)
                ImageDraw.Draw(mask_img).rounded_rectangle(
                    (0, 0, box - 1, box - 1),
                    radius=r,
                    fill=255,
                )
                zero = np.asarray(mask_img, dtype=np.uint8) == 0
                self._corner_mask = (
                    zero[:r, :r],
                    zero[:r, r:],
                    zero[r:, :r],
                    zero[r:, r:],
                )
                self._corner_mask_key = mask_key
            if self._corner_mask is not None:
                tl, tr, bl, br = self._corner_mask
                region = self._rgb_canvas[y0:y0 + display_height, x0:x0 + display_width]
                region[:r, :r][tl] = self._video_bg_rgb
                region[:r, -r:][tr] = self._video_bg_rgb
                region[-r:, :r][bl] = self._video_bg_rgb
                region[-r:, -r:][br] = self._video_bg_rgb
        fitted = Image.fromarray(self._rgb_canvas)
        if (
            self._photo is None
            or self._photo is self._placeholder
            or self._photo_size != size
            or self._photo_target is not target
        ):
            self._photo = ImageTk.PhotoImage(fitted, master=self)
            target.configure(image=self._photo)
            self._photo_size = size
            self._photo_target = target
        else:
            # Reuse the Tk image object between frames to reduce allocations
            # and avoid small preview flashes while the live feed is updating.
            self._photo.paste(fitted)

    def _draw_hand_overlays(self, frame, candidates, tracks, *, copy_frame: bool = True):
        """Draw hand candidates/tracks on the composed UI frame."""
        annotated = frame.copy() if copy_frame else frame
        h, w = annotated.shape[:2]

        def _candidate_point(candidate):
            # Try .wrist first (pixel coordinates from MediaPipe)
            wrist = getattr(candidate, "wrist", None)
            if wrist is not None:
                try:
                    x, y = float(wrist[0]), float(wrist[1])
                    if 0 <= x < w and 0 <= y < h:
                        # The detector mirrors its input for natural gesture
                        # control. Flip the landmark back for the raw preview.
                        return max(0, w - 1 - int(x)), int(y)
                except Exception:
                    pass
            # Try .x, .y (normalized)
            try:
                x_norm = float(candidate.x)
                y_norm = float(candidate.y)
                x = int(x_norm * w)
                y = int(y_norm * h)
                if 0 <= x < w and 0 <= y < h:
                    return x, y
            except Exception:
                pass
            # Try .bbox as pixel coordinates [x1, y1, x2, y2]
            bbox = getattr(candidate, "bbox", None)
            if bbox is not None:
                try:
                    x1, y1, x2, y2 = bbox
                    x = int((x1 + x2) / 2)
                    y = int((y1 + y2) / 2)
                    if 0 <= x < w and 0 <= y < h:
                        return x, y
                except Exception:
                    pass
            # Try .bbox as normalized coordinates
            if bbox is not None:
                try:
                    x1, y1, x2, y2 = bbox
                    x = int((x1 + x2) / 2 * w)
                    y = int((y1 + y2) / 2 * h)
                    if 0 <= x < w and 0 <= y < h:
                        return w - x, y
                except Exception:
                    pass
            # Dict or subscriptable formats (normalized).
            try:
                x_norm, y_norm = float(candidate[0]), float(candidate[1])
                x = int(x_norm * w)
                y = int(y_norm * h)
                if 0 <= x < w and 0 <= y < h:
                    return w - x, y
            except Exception:
                pass
            return None

        for candidate in candidates or ():
            try:
                point = _candidate_point(candidate)
                if point is None:
                    continue
                x, y = point
                cv2.circle(annotated, (x, y), 6, (0, 255, 0), 2)
            except Exception:
                continue
        for track in tracks or ():
            try:
                # Try tuple/list format first
                if isinstance(track, (tuple, list)) and len(track) >= 2:
                    x, y = int(track[0]), int(track[1])
                else:
                    # Try object with bbox attribute (pixel coordinates)
                    bbox = getattr(track, "bbox", None)
                    if bbox is not None:
                        x1, y1, x2, y2 = bbox
                        x = int((x1 + x2) / 2)
                        y = int((y1 + y2) / 2)
                    else:
                        continue
                    w = annotated.shape[1]
                    x = w - 1 - x
                    cv2.circle(annotated, (x, y), 4, (0, 200, 255), -1)
            except Exception:
                continue
        return annotated

def main() -> None:
    _enable_windows_dpi()
    root = tk.Tk()
    root.title("GestureFlow AI")
    root.geometry("1180x760")
    root.minsize(1020, 680)
    root.configure(bg=PREVIEW_BG)
    window = MainWindow(root)
    window.pack(fill="both", expand=True)
    root.protocol("WM_DELETE_WINDOW", window._on_close)
    root.mainloop()
