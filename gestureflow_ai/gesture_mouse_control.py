"""Opt-in whole-desktop mouse control from tracked hand landmarks."""

from __future__ import annotations

import ctypes
import math
import os
import subprocess
import sys
import time
from ctypes import wintypes

import numpy as np

_NEUTRAL_CLICK_RESET_GESTURES = frozenset({"POINTING", "OPEN HAND", "CLOSED FIST", "APP SWITCH"})
_HOLD_CURSOR_GESTURES = frozenset({
    "UNKNOWN",
    "CLOSED FIST",
    "THUMBS UP",
    "THUMB TAP",
    "APP SWITCH",
    "PEACE",
    "THREE FINGERS",
    "ROCK ON",
    "SHAKA",
    "OK SIGN",
    "PINCH",
    "OPEN HAND",
})


class GestureMouseController:
    """Map one tracked hand to the Windows desktop cursor, scroll, and clicks.

    POINTING aims stably from the middle point of the palm so extending or
    curling fingers never pulls the cursor off its last resting spot.
    THUMB TAP (thumb tapping on the first finger) left-clicks cleanly;
    PINCH grabs and drags (and tip-tapping + releasing inside deadzone also
    left-clicks); PEACE (opening first + middle fingers into a Victory V)
    right-clicks; OPEN HAND releases drag and scrolls; APP SWITCH (vertical
    sideways palm with thumb up and fingers toward camera) switches Windows
    apps via horizontal left/right movement; THREE FINGERS middle-clicks;
    ROCK ON double-clicks; SHAKA toggles play/pause; OK SIGN mutes volume;
    CLOSED FIST safely locks/pauses the cursor.
    """

    PINCH_DOWN_RATIO = 0.40
    PINCH_UP_RATIO = 0.58
    PINCH_APPROACH_RATIO = 0.56
    DRAG_DEADZONE_NORM = 0.009
    CONFIRM_FRAMES = 2
    CLICK_CONFIRM_FRAMES = 3
    THUMB_TAP_CONFIRM_FRAMES = 2
    NEUTRAL_RESET_FRAMES = 2
    ACTION_COOLDOWN_SECONDS = 0.28
    LOST_HAND_RELEASE_SECONDS = 0.30
    HAND_RESELECT_SECONDS = 0.8
    SCROLL_STEP_NORM = 0.14
    SCROLL_DEADZONE = 0.0045
    PAGE_SCROLL_TRIGGER = 0.068
    PAGE_SCROLL_COOLDOWN = 0.55
    SMOOTH_SCROLL_INTERVAL = 0.075
    APP_SWITCH_TRIGGER_NORM = 0.068
    APP_SWITCH_COOLDOWN = 0.24
    CURSOR_SMOOTHING = 0.66
    CURSOR_GAIN = 1.90
    HAND_DEADZONE = 0.0013

    def __init__(self, window, protected_widgets=(), on_click=None, on_button=None, on_active=None, on_mode=None):
        self.window = window
        self.protected_widgets = list(protected_widgets)
        self.on_click = on_click
        self.on_button = on_button
        self.on_active = on_active
        self.on_mode = on_mode
        self.active = False
        self._pressed = False
        self._grab_hits = 0
        self._release_hits = 0
        self._track_id: int | None = None
        self._last_hand_seen = 0.0
        self._cursor: tuple[float, float] | None = None
        self._target_cursor: tuple[float, float] | None = None
        self._last_glide_at: float = 0.0
        self._pointer_hand_position: tuple[float, float] | None = None
        self._pointer_anchor_ts: float = 0.0
        self._prev_pinch_ratio: float = math.inf
        self._unknown_pointer_frames = 0
        self._drag_unlocked = False
        self._pointer_mode: str | None = None
        self._pointer_state_mode: str = ""
        self._grab_origin_wrist: tuple[float, float] | None = None
        self._grab_origin_cursor: tuple[float, float] | None = None
        self._last_scroll_y: float | None = None
        self._scroll_accumulator = 0.0
        self._scroll_vel_y = 0.0
        self._last_scroll_emit_at = 0.0
        self._last_scroll_dir = 0
        self._scroll_mode = False
        self._previous_gesture = "UNKNOWN"
        self._pending_click_gesture = "UNKNOWN"
        self._pending_click_hits = 0
        self._fired_click_gesture = "UNKNOWN"
        self._neutral_reset_hits = 0
        self._thumb_tap_cooldown = False
        self._last_action_at: float = 0.0
        self._last_picked_gesture: str = ""
        self._last_picked_action: str = ""
        self._last_picked_at: float = 0.0
        self._app_switch_hits = 0
        self._app_switch_anchor_x: float | None = None
        self._app_switch_last_at: float = 0.0
        self._app_switch_alt_held = False
        self._app_switch_miss_frames = 0
        self._last_source_seq: int | None = None
        self.cursor_gain = float(self.CURSOR_GAIN)
        self.cursor_smoothing = float(self.CURSOR_SMOOTHING)
        self.scroll_speed = 1.0
        self.scroll_mode = "page"  # "page" (1-slide/page step) or "smooth" (continuous)
        self.middle_click_gesture = "THREE FINGERS"

    def set_tuning(
        self,
        *,
        cursor_gain: float | None = None,
        cursor_smoothing: float | None = None,
        scroll_speed: float | None = None,
        scroll_mode: str | None = None,
        middle_click_gesture: str | None = None,
    ) -> None:
        if cursor_gain is not None:
            self.cursor_gain = float(max(0.5, min(4.0, cursor_gain)))
        if cursor_smoothing is not None:
            self.cursor_smoothing = float(max(0.10, min(1.0, cursor_smoothing)))
        if scroll_speed is not None:
            self.scroll_speed = float(max(0.3, min(3.5, scroll_speed)))
        if scroll_mode is not None:
            mode = str(scroll_mode).strip().lower()
            if mode in ("page", "smooth"):
                self.scroll_mode = mode
                self._scroll_accumulator = 0.0
                self._scroll_vel_y = 0.0
                self._last_scroll_emit_at = 0.0
                self._last_scroll_dir = 0
        if middle_click_gesture is not None:
            self.middle_click_gesture = str(middle_click_gesture).upper().replace("_", " ")

    def trigger_middle_click(self) -> None:
        """Issue a desktop middle mouse click at the current cursor position."""
        if os.name != "nt" and sys.platform != "darwin":
            return
        self._click_button("middle")
        point = self._read_cursor_position()
        if point is not None:
            self._notify_click((round(point[0]), round(point[1])))

    def start(self) -> bool:
        if os.name != "nt" and sys.platform != "darwin":
            return False
        if sys.platform == "darwin":
            try:
                shim = ctypes_user32()
                mac = getattr(shim, "_mac", None)
                if mac is not None and not mac.accessibility_allowed():
                    return False
            except Exception:
                return False
        self.active = True
        self._reset_tracking(release=True)
        self._cursor = self._read_cursor_position()
        self._notify_active(True)
        return True

    def stop(self) -> None:
        self.active = False
        self._reset_tracking(release=True)
        self._notify_active(False)

    def update(self, candidates, tracks, source_seq: int | None = None) -> str:
        if not self.active:
            return "Gesture control is off."

        hand = self._select_hand(candidates or (), tracks or ())
        now = time.monotonic()
        if hand is None:
            # Preserve the OS cursor and reacquire a fresh hand anchor later.
            self._pointer_hand_position = None
            self._reset_scroll_state()
            if self._app_switch_alt_held and self._last_hand_seen and (now - self._last_hand_seen) >= 0.12:
                self._release_app_switcher()
            if self._last_hand_seen and now - self._last_hand_seen >= self.LOST_HAND_RELEASE_SECONDS:
                self._reset_tracking(release=True, keep_track=True)
            if now - self._last_hand_seen >= self.HAND_RESELECT_SECONDS:
                self._track_id = None
            return "Show one hand clearly to control the cursor."

        if source_seq is not None:
            if source_seq == self._last_source_seq:
                self._glide_cursor(now)
                return self._status_text(self._previous_gesture)
            self._last_source_seq = source_seq

        candidate, track = hand
        self._last_hand_seen = now
        points = np.asarray(candidate.image_points, dtype=np.float32)
        world = np.asarray(candidate.world_points, dtype=np.float32)
        if points.shape[0] < 21 or world.shape[0] < 21:
            return "Hand landmarks are incomplete."

        wrist_x, wrist_y = map(float, points[0, :2])
        stable_gesture = str(getattr(track, "stable_gesture", "UNKNOWN") or "UNKNOWN")
        stable_gesture = stable_gesture.upper().replace("_", " ")
        candidate_gesture = str(getattr(candidate, "gesture", "UNKNOWN") or "UNKNOWN")
        candidate_gesture = candidate_gesture.upper().replace("_", " ")
        # Precise pointer/pinch/thumb-tap/app-switch poses bypass temporal history for snappy control.
        gesture = (
            candidate_gesture
            if candidate_gesture in {"POINTING", "PINCH", "THUMB TAP", "APP SWITCH"}
            else stable_gesture
        )
        if gesture == "UNKNOWN":
            gesture = candidate_gesture
        # Require both instantaneous candidate and temporal stable_gesture to agree
        # for discrete clicks so changing poses never overlap mid-transition.
        if candidate_gesture in {"THUMB TAP", "PINCH", "POINTING", "OPEN HAND", "CLOSED FIST", "APP SWITCH"}:
            click_gesture = candidate_gesture
        elif candidate_gesture == stable_gesture:
            click_gesture = stable_gesture
        else:
            click_gesture = "UNKNOWN"

        palm_width = float(np.linalg.norm(world[5] - world[17]))
        pinch_distance = float(np.linalg.norm(world[4] - world[8]))
        pinch_ratio = (
            pinch_distance / palm_width
            if np.isfinite(palm_width) and palm_width > 1e-5
            else math.inf
        )
        pinch_active = pinch_ratio <= self.PINCH_DOWN_RATIO
        if gesture == "UNKNOWN":
            self._unknown_pointer_frames += 1
        else:
            self._unknown_pointer_frames = 0

        # Always drive cursor aiming from the palm center so opening/curling
        # fingers to form V (right-click) or thumb-tap (left-click) never pulls
        # the cursor away from its resting spot.
        pointing_pose = (
            gesture == "POINTING"
            and candidate_gesture == "POINTING"
            and not pinch_active
        )
        pointer_mode = "palm"
        anchor_x, anchor_y = self._palm_anchor(points)
        if not all(
            0.0 <= value <= 1.0
            for value in (anchor_x, anchor_y, wrist_x, wrist_y)
        ):
            self._reset_tracking(release=True, keep_track=True)
            return "Keep the hand in view."

        open_palm = stable_gesture == "OPEN HAND"
        if (
            self._thumb_tap_cooldown
            and candidate_gesture not in {"THUMB TAP", "PINCH"}
            and pinch_ratio >= self.PINCH_UP_RATIO
        ):
            self._thumb_tap_cooldown = False

        grab_signal = (
            gesture == "PINCH"
            and pinch_active
            and not self._thumb_tap_cooldown
        )
        release_signal = open_palm or pinch_ratio >= self.PINCH_UP_RATIO
        gesture_holds_cursor = (
            not pointing_pose
            or gesture in _HOLD_CURSOR_GESTURES
            or candidate_gesture in _HOLD_CURSOR_GESTURES
        )

        if self._cursor is None:
            self._cursor = self._read_cursor_position()
            self._target_cursor = self._cursor
        if self._cursor is None:
            return "Could not read the current cursor position."
        if self._target_cursor is None:
            self._target_cursor = self._cursor
        if gesture_holds_cursor and not self._pressed:
            # Freeze glide target immediately at the resting cursor position.
            self._target_cursor = self._cursor
        first_hand_frame = self._pointer_hand_position is None
        pointer_mode_changed = self._pointer_mode != pointer_mode
        if first_hand_frame or pointer_mode_changed:
            # Anchor at the current palm origin when acquiring a hand cleanly.
            self._pointer_hand_position = (anchor_x, anchor_y)
            self._pointer_anchor_ts = now
            self._prev_pinch_ratio = pinch_ratio
            self._pointer_mode = pointer_mode
            self._target_cursor = self._cursor
        else:
            raw_dx = anchor_x - self._pointer_hand_position[0]
            raw_dy = anchor_y - self._pointer_hand_position[1]
            dt = max(0.012, min(0.12, now - self._pointer_anchor_ts)) if self._pointer_anchor_ts else 0.033
            self._pointer_hand_position = (anchor_x, anchor_y)
            self._pointer_anchor_ts = now
            if not gesture_holds_cursor:
                mag = math.hypot(raw_dx, raw_dy)
                if mag > self.HAND_DEADZONE:
                    # Smooth radial deadzone so diagonal sweeps stay crisp without stair-stepping.
                    scale = (mag - self.HAND_DEADZONE) / mag
                    eff_dx = raw_dx * scale
                    eff_dy = raw_dy * scale

                    # Non-linear precision curve: responsive fine aim + boosted wide sweeps.
                    speed_norm = math.hypot(eff_dx, eff_dy) / dt
                    if speed_norm <= 0.14:
                        curve = 0.66 + 0.34 * (speed_norm / 0.14)
                    elif speed_norm <= 0.65:
                        curve = 1.0 + 0.25 * ((speed_norm - 0.14) / 0.51)
                    else:
                        curve = min(1.65, 1.25 + 0.40 * min(1.0, (speed_norm - 0.65) / 0.70))

                    # Pre-pinch / pre-tap stabilization: cushion motion if thumb is closing onto index.
                    if (
                        pointing_pose
                        and math.isfinite(pinch_ratio)
                        and math.isfinite(self._prev_pinch_ratio)
                        and pinch_ratio <= self.PINCH_APPROACH_RATIO
                        and pinch_ratio < self._prev_pinch_ratio - 0.015
                    ):
                        curve *= 0.28

                    _, _, screen_width, screen_height = self._virtual_screen()
                    self._move_cursor(
                        self._target_cursor[0] + eff_dx * screen_width * self.cursor_gain * curve,
                        self._target_cursor[1] + eff_dy * screen_height * self.cursor_gain * curve,
                    )
            self._prev_pinch_ratio = pinch_ratio
        screen_point = (round(self._cursor[0]), round(self._cursor[1]))

        just_released_drag = False
        if not self._pressed:
            if grab_signal:
                if (
                    self._pending_click_gesture == "THUMB TAP"
                    and self._pending_click_hits >= 1
                ):
                    # Bridge fast side-to-tip thumb tap without dropping the frame count.
                    self._grab_hits = max(self._grab_hits, 1)
                self._grab_hits += 1
                self._release_hits = 0
            else:
                self._grab_hits = 0
            if self._grab_hits >= self.CONFIRM_FRAMES:
                if not self._is_protected_target(*screen_point):
                    self._mouse_button(down=True)
                    self._pressed = True
                    self._drag_unlocked = False
                    self._grab_origin_wrist = self._palm_anchor(points)
                    cursor_origin = self._cursor or screen_point
                    self._grab_origin_cursor = (
                        float(cursor_origin[0]),
                        float(cursor_origin[1]),
                    )
                    self._notify_button(True)
                    self._notify_click(screen_point)
        else:
            if release_signal:
                self._release_hits += 1
            else:
                self._release_hits = 0
            if self._release_hits >= (1 if open_palm else self.CONFIRM_FRAMES):
                self._release_button()
                just_released_drag = True
            elif self._grab_origin_wrist and self._grab_origin_cursor:
                palm_now = self._palm_anchor(points)
                dx = palm_now[0] - self._grab_origin_wrist[0]
                dy = palm_now[1] - self._grab_origin_wrist[1]
                if not self._drag_unlocked:
                    dist = math.hypot(dx, dy)
                    if dist >= self.DRAG_DEADZONE_NORM:
                        self._drag_unlocked = True
                        eff_scale = (dist - self.DRAG_DEADZONE_NORM) / dist
                        self._grab_origin_wrist = (
                            self._grab_origin_wrist[0] + dx * (1.0 - eff_scale),
                            self._grab_origin_wrist[1] + dy * (1.0 - eff_scale),
                        )
                        dx *= eff_scale
                        dy *= eff_scale
                if self._drag_unlocked:
                    _left, _top, width, height = self._virtual_screen()
                    self._move_cursor(
                        self._grab_origin_cursor[0] + dx * width * self.cursor_gain,
                        self._grab_origin_cursor[1] + dy * height * self.cursor_gain,
                    )

        # Scroll only with an open palm and no held mouse button.
        was_scroll_mode = self._scroll_mode
        if self._pressed or just_released_drag:
            self._reset_scroll_state()
        elif open_palm and pinch_ratio >= self.PINCH_UP_RATIO:
            if not self._scroll_mode:
                self._last_scroll_y = self._palm_anchor(points)[1]
                self._scroll_accumulator = 0.0
                self._scroll_vel_y = 0.0
                self._last_scroll_emit_at = 0.0
                self._last_scroll_dir = 0
                self._scroll_mode = True
            else:
                self._apply_vertical_scroll(points, now)
        else:
            self._reset_scroll_state()
            if was_scroll_mode:
                self._pending_click_hits = 0
                self._neutral_reset_hits = 0
                if self._last_scroll_emit_at > 0.0 and (now - self._last_scroll_emit_at) <= 0.6:
                    self._last_action_at = now

        # Vertical sideways palm (4 fingers facing camera + thumb up): horizontal Alt+Tab app switching.
        was_alt_held = self._app_switch_alt_held
        app_switch_active = (
            not self._pressed
            and not self._scroll_mode
            and candidate_gesture == "APP SWITCH"
        )
        if app_switch_active:
            self._app_switch_hits += 1
            self._app_switch_miss_frames = 0
            if self._app_switch_hits >= self.CONFIRM_FRAMES:
                if self._app_switch_anchor_x is None:
                    self._app_switch_anchor_x = anchor_x
                else:
                    dx = anchor_x - self._app_switch_anchor_x
                    if abs(dx) >= self.APP_SWITCH_TRIGGER_NORM and (
                        self._app_switch_last_at == 0.0
                        or (now - self._app_switch_last_at) >= self.APP_SWITCH_COOLDOWN
                    ):
                        self._step_app_switcher(
                            forward=(dx > 0.0),
                            screen_point=screen_point,
                            now=now,
                        )
                        self._app_switch_anchor_x = anchor_x
        elif self._app_switch_alt_held and candidate_gesture == "UNKNOWN" and self._app_switch_miss_frames < 2:
            self._app_switch_miss_frames += 1
        else:
            self._release_app_switcher()
            if was_alt_held:
                self._last_action_at = now
                self._record_picked("APP SWITCH", "Selected app", now)
                self._pending_click_hits = 0
                self._neutral_reset_hits = 0

        if first_hand_frame or app_switch_active or self._app_switch_alt_held or self._scroll_mode or self._pressed:
            self._previous_gesture = click_gesture
            if first_hand_frame:
                if click_gesture in _NEUTRAL_CLICK_RESET_GESTURES:
                    self._fired_click_gesture = "UNKNOWN"
                    self._neutral_reset_hits = self.NEUTRAL_RESET_FRAMES
                else:
                    self._fired_click_gesture = click_gesture
                    self._neutral_reset_hits = 0
            self._pending_click_gesture = click_gesture
            self._pending_click_hits = 0
        else:
            if click_gesture in _NEUTRAL_CLICK_RESET_GESTURES:
                self._neutral_reset_hits += 1
                if self._neutral_reset_hits >= self.NEUTRAL_RESET_FRAMES:
                    self._fired_click_gesture = "UNKNOWN"
            else:
                self._neutral_reset_hits = 0

            if click_gesture == self._pending_click_gesture:
                self._pending_click_hits += 1
            else:
                self._pending_click_gesture = click_gesture
                self._pending_click_hits = 1

            required_hits = (
                self.THUMB_TAP_CONFIRM_FRAMES
                if click_gesture == "THUMB TAP"
                else self.CLICK_CONFIRM_FRAMES
            )
            cooldown_elapsed = (
                self._last_action_at == 0.0
                or (now - self._last_action_at) >= self.ACTION_COOLDOWN_SECONDS
            )
            if (
                self._pending_click_hits >= required_hits
                and cooldown_elapsed
                and click_gesture not in _NEUTRAL_CLICK_RESET_GESTURES
                and click_gesture != "UNKNOWN"
                and self._fired_click_gesture == "UNKNOWN"
                and not self._pressed
            ):
                if click_gesture == "THUMB TAP":
                    if not self._thumb_tap_cooldown:
                        self._fired_click_gesture = click_gesture
                        self._thumb_tap_cooldown = True
                        self._last_action_at = now
                        if not self._is_protected_target(*screen_point):
                            self._click(left=True)
                            self._record_picked("THUMB TAP", "Left click", now)
                            self._notify_click(screen_point)
                else:
                    self._fired_click_gesture = click_gesture
                    self._last_action_at = now
                    if not self._is_protected_target(*screen_point):
                        if click_gesture == "PEACE":
                            self._click(left=False)
                            self._record_picked("PEACE", "Right click (V)", now)
                            self._notify_click(screen_point)
                        elif click_gesture == self.middle_click_gesture:
                            self._click_button("middle")
                            self._record_picked(click_gesture, "Middle click", now)
                            self._notify_click(screen_point)
                        elif click_gesture == "THUMBS UP":
                            self._click(left=True)
                            self._record_picked("THUMBS UP", "Left click", now)
                            self._notify_click(screen_point)
                        elif click_gesture == "ROCK ON":
                            self._click(left=True)
                            self._click(left=True)
                            self._record_picked("ROCK ON", "Double click", now)
                            self._notify_click(screen_point)
                        elif click_gesture == "OK SIGN":
                            self._press_media_key(0xAD)  # VK_VOLUME_MUTE
                            self._record_picked("OK SIGN", "Mute toggled", now)
                            self._notify_click(screen_point)
                        elif click_gesture == "SHAKA":
                            self._press_media_key(0xB3)  # VK_MEDIA_PLAY_PAUSE
                            self._record_picked("SHAKA", "Play / Pause", now)
                            self._notify_click(screen_point)
        self._previous_gesture = gesture
        if self._pressed or grab_signal:
            self._notify_mode("pinch")
        elif self._scroll_mode:
            self._notify_mode("scroll")
        elif app_switch_active or self._app_switch_alt_held or gesture == "APP SWITCH":
            self._notify_mode("switch")
        elif gesture == "CLOSED FIST":
            self._notify_mode("locked")
        elif pointing_pose:
            self._notify_mode("pointing")
        else:
            self._notify_mode("idle")
        return self._status_text(gesture)

    def _status_text(self, gesture: str) -> str:
        if self._pressed:
            return "Dragging · Open hand to release"
        if self._scroll_mode:
            mode_label = "1-Slide step" if self.scroll_mode == "page" else "Smooth scroll"
            return f"Open hand ({mode_label}) · Move palm up or down"
        if self._app_switch_alt_held:
            return "App Switcher · Move left/right, drop pose to select"
        if gesture == "APP SWITCH":
            return "Vertical Palm · Move left/right horizontally to switch apps"
        if gesture == "POINTING":
            return "Pointing (palm anchor) · Thumb tap: left click · V: right click"
        if gesture == "THUMB TAP":
            return "THUMB TAP · Left click"
        if gesture == "PINCH":
            return "Pinch · Tap for left click or hold & move to drag"
        if gesture == "CLOSED FIST":
            return "Cursor locked safely · Extend index to resume"
        if gesture == "PEACE":
            return "PEACE (Victory V) · Right click"
        if gesture == self.middle_click_gesture:
            return f"{gesture} · Middle click"
        if gesture in {"THUMBS UP", "THREE FINGERS", "ROCK ON", "SHAKA", "OK SIGN"}:
            return f"{gesture} active · Extend index to aim"
        return "Extend index finger to aim · Thumb tap to left-click"

    @staticmethod
    def _palm_anchor(points: np.ndarray) -> tuple[float, float]:
        """Return a hand-shape-stable point from the palm and knuckle bases.

        Fingertips shift substantially between pointing, open-hand, fist, and
        thumbs-up poses. The wrist and MCP joints (landmarks 0, 5, 9, 13, 17)
        stay near the palm, so their centroid avoids that pose-induced cursor
        jump while still following actual hand movement.
        """
        palm_indices = (0, 5, 9, 13, 17)
        anchor = np.mean(points[list(palm_indices), :2], axis=0)
        return float(anchor[0]), float(anchor[1])

    def _select_hand(self, candidates, tracks):
        pairs = []
        for candidate, track in zip(candidates, tracks):
            if float(getattr(candidate, "quality", 0.0)) < 0.45:
                continue
            pairs.append((candidate, track))

        if self._track_id is not None:
            for candidate, track in pairs:
                if track.track_id == self._track_id:
                    return candidate, track
            return None
        if not pairs:
            return None

        right_hands = [
            pair for pair in pairs
            if getattr(pair[1], "handedness", None) == "RIGHT"
            and float(getattr(pair[1], "handedness_score", 0.0)) >= 0.65
        ]
        if right_hands:
            selected = max(right_hands, key=lambda pair: pair[0].quality)
        elif len(pairs) == 1:
            selected = pairs[0]
        else:
            selected = max(pairs, key=lambda pair: pair[0].quality)
        self._track_id = selected[1].track_id
        return selected

    @staticmethod
    def _virtual_screen() -> tuple[int, int, int, int]:
        user32 = ctypes_user32()
        return (
            user32.GetSystemMetrics(76),
            user32.GetSystemMetrics(77),
            max(1, user32.GetSystemMetrics(78)),
            max(1, user32.GetSystemMetrics(79)),
        )

    @staticmethod
    def _read_cursor_position() -> tuple[float, float] | None:
        try:
            user32 = ctypes_user32()
            if isinstance(user32, _MacUser32Shim):
                return user32._mac.cursor_position()
            point = wintypes.POINT()
            user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
            user32.GetCursorPos.restype = wintypes.BOOL
            if user32.GetCursorPos(ctypes.byref(point)):
                return float(point.x), float(point.y)
        except Exception:
            pass
        return None

    def _move_cursor(self, x: float, y: float) -> None:
        left, top, width, height = self._virtual_screen()
        x = min(float(left + width - 1), max(float(left), float(x)))
        y = min(float(top + height - 1), max(float(top), float(y)))
        self._target_cursor = (x, y)
        if self._cursor is None:
            smooth_x, smooth_y = x, y
        else:
            # Velocity-adaptive smoothing scaled by user response slider.
            dist = math.hypot(x - self._cursor[0], y - self._cursor[1])
            alpha = min(1.0, max(0.28, self.cursor_smoothing + dist / 220.0))
            smooth_x = self._cursor[0] + alpha * (x - self._cursor[0])
            smooth_y = self._cursor[1] + alpha * (y - self._cursor[1])
        self._cursor = smooth_x, smooth_y
        self._last_glide_at = time.monotonic()
        try:
            ctypes_user32().SetCursorPos(round(smooth_x), round(smooth_y))
        except Exception:
            pass

    def _glide_cursor(self, now: float) -> None:
        """Interpolate cursor smoothly at 60 Hz between AI detection frames."""
        if self._cursor is None or self._target_cursor is None:
            return
        tx, ty = self._target_cursor
        cx, cy = self._cursor
        dx, dy = tx - cx, ty - cy
        if math.hypot(dx, dy) < 0.45:
            return
        dt = max(0.004, min(0.05, now - self._last_glide_at)) if self._last_glide_at else 0.016
        self._last_glide_at = now
        alpha = min(0.85, max(0.28, self.cursor_smoothing * (dt / 0.016)))
        nx = cx + alpha * dx
        ny = cy + alpha * dy
        if (round(nx), round(ny)) != (round(cx), round(cy)):
            try:
                ctypes_user32().SetCursorPos(round(nx), round(ny))
            except Exception:
                pass
        self._cursor = (nx, ny)

    def _is_protected_target(self, x: int, y: int) -> bool:
        for widget in self.protected_widgets:
            try:
                if widget.winfo_exists() and widget.winfo_viewable():
                    left, top = widget.winfo_rootx(), widget.winfo_rooty()
                    if left <= x < left + widget.winfo_width() and top <= y < top + widget.winfo_height():
                        return True
            except Exception:
                continue
        return False

    @staticmethod
    def _mouse_button(*, down: bool) -> None:
        flags = 0x0002 if down else 0x0004
        ctypes_user32().mouse_event(flags, 0, 0, 0, 0)

    def _release_button(self) -> None:
        if self._pressed:
            self._mouse_button(down=False)
            self._notify_button(False)
            now = time.monotonic()
            self._last_action_at = now
            self._record_picked(
                "PINCH",
                "Left click" if not self._drag_unlocked else "Drag dropped",
                now,
            )
            self._pending_click_hits = 0
            self._neutral_reset_hits = 0
        self._pressed = False
        self._drag_unlocked = False
        self._grab_origin_wrist = None
        self._grab_origin_cursor = None
        self._reset_scroll_state()
        self._release_hits = 0

    def _record_picked(self, gesture: str, action: str, now: float) -> None:
        self._last_picked_gesture = str(gesture)
        self._last_picked_action = str(action)
        self._last_picked_at = float(now)

    def get_caption_state(
        self, now: float | None = None
    ) -> tuple[str, str, str, str, bool]:
        """Return (live_gesture, live_action, picked_gesture, picked_action, picked_fresh)."""
        ts = time.monotonic() if now is None else now
        live_gesture = self._previous_gesture or "UNKNOWN"
        live_action = self._status_text(live_gesture)
        picked_fresh = bool(
            self._last_picked_gesture and (ts - self._last_picked_at) <= 1.25
        )
        return (
            live_gesture,
            live_action,
            self._last_picked_gesture,
            self._last_picked_action,
            picked_fresh,
        )

    def _reset_scroll_state(self) -> None:
        self._scroll_mode = False
        self._last_scroll_y = None
        self._scroll_accumulator = 0.0
        self._scroll_vel_y = 0.0
        self._last_scroll_dir = 0

    def _notify_button(self, pressed: bool) -> None:
        if self.on_button:
            try:
                self.on_button(pressed)
            except Exception:
                pass

    def _notify_click(self, screen_point) -> None:
        if self.on_click:
            try:
                self.on_click(screen_point)
            except Exception:
                pass

    def _notify_active(self, active: bool) -> None:
        if self.on_active:
            try:
                self.on_active(active)
            except Exception:
                pass

    def _notify_mode(self, mode: str) -> None:
        if mode == self._pointer_state_mode:
            return
        self._pointer_state_mode = mode
        if self.on_mode:
            try:
                self.on_mode(mode)
            except Exception:
                pass

    def _click(self, *, left: bool) -> None:
        self._click_button("left" if left else "right")

    def _click_button(self, button: str) -> None:
        user32 = ctypes_user32()
        down, up = {
            "left": (0x0002, 0x0004),
            "right": (0x0008, 0x0010),
            "middle": (0x0020, 0x0040),
        }[button]
        try:
            user32.mouse_event(down, 0, 0, 0, 0)
            user32.mouse_event(up, 0, 0, 0, 0)
        except Exception:
            pass

    @staticmethod
    def _press_media_key(vk_code: int) -> None:
        user32 = ctypes_user32()
        try:
            user32.keybd_event(vk_code, 0, 0, 0)
            user32.keybd_event(vk_code, 0, 0x0002, 0)
        except Exception:
            pass

    def _step_app_switcher(
        self,
        *,
        forward: bool,
        screen_point: tuple[int, int],
        now: float,
    ) -> None:
        """Hold Alt and step Windows Alt+Tab left or right across open apps."""
        user32 = ctypes_user32()
        try:
            if not self._app_switch_alt_held:
                user32.keybd_event(0x12, 0, 0, 0)  # VK_MENU (Alt) down
                self._app_switch_alt_held = True
            if not forward:
                user32.keybd_event(0x10, 0, 0, 0)  # VK_SHIFT down
            user32.keybd_event(0x09, 0, 0, 0)      # VK_TAB down
            user32.keybd_event(0x09, 0, 0x0002, 0) # VK_TAB up
            if not forward:
                user32.keybd_event(0x10, 0, 0x0002, 0)  # VK_SHIFT up
        except Exception:
            pass
        self._app_switch_last_at = now
        self._record_picked(
            "APP SWITCH",
            "Next app ->" if forward else "<- Prev app",
            now,
        )
        self._notify_click(screen_point)

    def _release_app_switcher(self) -> None:
        """Release Alt key safely so Windows switches to the highlighted app."""
        if self._app_switch_alt_held:
            try:
                ctypes_user32().keybd_event(0x12, 0, 0x0002, 0)  # VK_MENU up
            except Exception:
                pass
        self._app_switch_alt_held = False
        self._app_switch_hits = 0
        self._app_switch_anchor_x = None
        self._app_switch_miss_frames = 0

    def _apply_vertical_scroll(self, points: np.ndarray, now: float | None = None) -> None:
        palm_y = self._palm_anchor(points)[1]
        if not np.isfinite(palm_y):
            self._last_scroll_y = None
            self._scroll_accumulator = 0.0
            self._scroll_vel_y = 0.0
            return
        if self._last_scroll_y is None:
            self._last_scroll_y = palm_y
            return
        ts = time.monotonic() if now is None else now
        # Image y=0 is top: moving the palm upward decreases y, so upward motion
        # becomes positive delta (+120 wheel ticks = scroll UP on Windows).
        delta_up = self._last_scroll_y - palm_y
        self._last_scroll_y = palm_y
        magnitude = abs(delta_up) - self.SCROLL_DEADZONE
        if magnitude <= 0:
            if self.scroll_mode == "page":
                self._scroll_accumulator *= 0.78
            else:
                self._scroll_vel_y *= 0.65
            return
        filtered_delta = math.copysign(magnitude, delta_up)

        if self.scroll_mode == "page":
            # Reset accumulated stroke immediately on direction reversal.
            if self._scroll_accumulator != 0.0 and (
                (filtered_delta > 0) != (self._scroll_accumulator > 0)
            ):
                self._scroll_accumulator = 0.0
            self._scroll_accumulator += filtered_delta
            trigger = max(0.032, self.PAGE_SCROLL_TRIGGER / self.scroll_speed)
            cooldown = max(0.25, self.PAGE_SCROLL_COOLDOWN / self.scroll_speed)
            if abs(self._scroll_accumulator) >= trigger:
                direction = 1 if self._scroll_accumulator > 0 else -1
                same_dir_blocked = (
                    direction == self._last_scroll_dir
                    and (ts - self._last_scroll_emit_at) < cooldown
                )
                self._scroll_accumulator = 0.0
                if not same_dir_blocked:
                    wheel_units = 120 * direction
                    wheel_delta = ctypes.c_uint32(wheel_units).value
                    try:
                        ctypes_user32().mouse_event(0x0800, 0, 0, wheel_delta, 0)
                    except Exception:
                        pass
                    self._last_scroll_dir = direction
                    self._last_scroll_emit_at = ts
                    self._record_picked(
                        "OPEN HAND",
                        "Scroll / Slide UP" if direction > 0 else "Scroll / Slide DOWN",
                        ts,
                    )
            return

        # Continuous Smooth mode with EMA velocity smoothing & pacing.
        self._scroll_vel_y = 0.45 * filtered_delta + 0.55 * self._scroll_vel_y
        self._scroll_accumulator += (
            self._scroll_vel_y * 120.0 * self.scroll_speed / self.SCROLL_STEP_NORM
        )
        wheel_units = int(self._scroll_accumulator)
        if abs(wheel_units) >= 24 and (
            (ts - self._last_scroll_emit_at) >= self.SMOOTH_SCROLL_INTERVAL
            or self._last_scroll_emit_at == 0.0
        ):
            wheel_units = max(-96, min(96, wheel_units))
            wheel_delta = ctypes.c_uint32(wheel_units).value
            try:
                ctypes_user32().mouse_event(0x0800, 0, 0, wheel_delta, 0)
            except Exception:
                pass
            self._scroll_accumulator -= wheel_units
            self._last_scroll_emit_at = ts
            self._record_picked(
                "OPEN HAND",
                "Smooth scroll UP" if wheel_units > 0 else "Smooth scroll DOWN",
                ts,
            )

    def _reset_tracking(self, *, release: bool, keep_track: bool = False) -> None:
        self._release_app_switcher()
        if release:
            self._release_button()
        self._grab_hits = 0
        self._release_hits = 0
        self._drag_unlocked = False
        self._pointer_hand_position = None
        self._pointer_anchor_ts = 0.0
        self._prev_pinch_ratio = math.inf
        self._unknown_pointer_frames = 0
        self._pointer_mode = None
        self._pointer_state_mode = ""
        self._target_cursor = self._cursor
        self._previous_gesture = "UNKNOWN"
        self._pending_click_gesture = "UNKNOWN"
        self._pending_click_hits = 0
        self._fired_click_gesture = "UNKNOWN"
        self._neutral_reset_hits = 0
        self._thumb_tap_cooldown = False
        self._last_action_at = 0.0
        self._last_picked_gesture = ""
        self._last_picked_action = ""
        self._last_picked_at = 0.0
        self._last_source_seq = None
        if not keep_track:
            self._track_id = None


_USER32_CACHE = None


class _MacUser32Shim:
    """Thin CoreGraphics adapter implementing the Windows user32 calls used above."""

    def __init__(self, mac_input) -> None:
        self._mac = mac_input
        self._shift_held = False

    def GetSystemMetrics(self, index: int) -> int:
        left, top, width, height = self._mac.virtual_screen()
        if index == 76:
            return int(left)
        if index == 77:
            return int(top)
        if index in (0, 78):
            return int(width)
        if index in (1, 79):
            return int(height)
        return 0

    def GetCursorPos(self, ptr) -> int:
        pos = self._mac.cursor_position()
        if pos is None:
            return 0
        if hasattr(ptr, "_obj"):
            ptr._obj.x = round(pos[0])
            ptr._obj.y = round(pos[1])
        return 1

    def SetCursorPos(self, x: int, y: int) -> int:
        self._mac.move_cursor(int(x), int(y))
        return 1

    def mouse_event(self, dw_flags: int, _dx: int, _dy: int, dw_data: int, _extra: int) -> None:
        if dw_flags == 0x0002:
            self._mac.mouse_button(down=True, left=True)
        elif dw_flags == 0x0004:
            self._mac.mouse_button(down=False, left=True)
        elif dw_flags == 0x0008:
            self._mac.mouse_button(down=True, left=False)
        elif dw_flags == 0x0010:
            self._mac.mouse_button(down=False, left=False)
        elif dw_flags == 0x0020:
            self._mac.mouse_button(down=True, middle=True)
        elif dw_flags == 0x0040:
            self._mac.mouse_button(down=False, middle=True)
        elif dw_flags == 0x0800:
            signed = ctypes.c_int32(int(dw_data)).value
            lines = max(-10, min(10, round(signed / 40.0))) or (1 if signed > 0 else -1)
            self._mac.scroll(lines)

    def keybd_event(self, vk: int, _scan: int, flags: int, _extra: int) -> None:
        is_up = bool(flags & 0x0002)
        if vk == 0x10:  # Shift modifier for backward Cmd+Shift+Tab
            self._shift_held = not is_up
            return
        if is_up:
            return
        if vk == 0xAD:  # Mute toggle
            subprocess.Popen(
                ["osascript", "-e", "set volume output muted (not (output muted of (get volume settings)))"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif vk == 0xB3:  # Media Play / Pause fallback
            subprocess.Popen(
                ["osascript", "-e", 'tell application "System Events" to key code 49'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        elif vk == 0x09:  # Command+Tab switch step
            mod = "{command down, shift down}" if self._shift_held else "command down"
            subprocess.Popen(
                ["osascript", "-e", f'tell application "System Events" to key code 48 using {mod}'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


def ctypes_user32():
    global _USER32_CACHE
    if _USER32_CACHE is not None:
        return _USER32_CACHE
    import sys

    if sys.platform == "darwin":
        from gestureflow_ai.mac_desktop_input import MacDesktopInput

        _USER32_CACHE = _MacUser32Shim(MacDesktopInput())
        return _USER32_CACHE

    user32 = ctypes.windll.user32
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.SetCursorPos.restype = wintypes.BOOL
    user32.mouse_event.argtypes = [
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_size_t,
    ]
    user32.mouse_event.restype = None
    user32.keybd_event.argtypes = [
        wintypes.BYTE,
        wintypes.BYTE,
        wintypes.DWORD,
        ctypes.c_size_t,
    ]
    user32.keybd_event.restype = None
    _USER32_CACHE = user32
    return user32
