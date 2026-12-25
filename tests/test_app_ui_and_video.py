"""Unit and UI integration tests for paths, smoothing, 9 hand signs, sliders, and UI."""

from __future__ import annotations

import ctypes
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from gestureflow_ai.camera.noise_cleaner import CameraNoiseCleaner
from gestureflow_ai.coordinator import FrameCoordinator
from gestureflow_ai.gesture_mouse_control import GestureMouseController
from gestureflow_ai.hand_gesture_advanced import (
    _HandCandidate,
    _HandTrack,
    _apply_hand_candidate,
    _gesture_label_for_hand,
    _index_thumb_gesture,
)
from gestureflow_ai.paths import get_app_root, get_resource_path
from gestureflow_ai.tray_and_voice import TrayVoiceController, parse_voice_phrase
from gestureflow_ai.ui.device_share_window import DeviceShareWindow
from gestureflow_ai.ui.liquid_glass_window import LiquidGlassWindow, configure_glass_style
from tests.test_frame_coordinator import FakeCamera, make_packet


class TestPathsAndPipeline(unittest.TestCase):
    def test_bundled_hand_model_resolves(self) -> None:
        self.assertTrue(get_app_root().is_dir())
        model = get_resource_path("models", "gesture", "gesture_recognizer.task")
        self.assertTrue(model.is_file())

    def test_compose_if_newer_skips_redundant_copy(self) -> None:
        coord = FrameCoordinator(FakeCamera())
        coord._frame_history.append(make_packet(1))

        frame1, _res1, synced1, seq1 = coord.compose_if_newer(
            prefer_latest_frame=True, last_frame_seq=None
        )
        self.assertIsNotNone(frame1)
        self.assertTrue(synced1)
        self.assertEqual(seq1, 1)

        frame2, _res2, synced2, seq2 = coord.compose_if_newer(
            prefer_latest_frame=True, last_frame_seq=seq1
        )
        self.assertIsNone(frame2)
        self.assertTrue(synced2)
        self.assertEqual(seq2, 1)

        coord._frame_history.append(make_packet(2))
        frame3, _res3, _synced3, seq3 = coord.compose_if_newer(
            prefer_latest_frame=True, last_frame_seq=seq1
        )
        self.assertIsNotNone(frame3)
        self.assertEqual(seq3, 2)

    def test_noise_cleaner_returns_copy_without_mutating_source(self) -> None:
        cleaner = CameraNoiseCleaner()
        src = np.full((64, 64, 3), 120, dtype=np.uint8)
        src[10:20, 10:20] = 200
        snapshot = src.copy()
        cleaned = cleaner.apply(src)
        self.assertTrue(np.array_equal(src, snapshot))
        self.assertEqual(cleaned.shape, src.shape)
        self.assertIsNot(cleaned, src)

    def test_landmark_smoothing_reduces_single_frame_jitter(self) -> None:
        pts0 = np.full((21, 3), 0.50, dtype=np.float32)
        pts1 = np.full((21, 3), 0.52, dtype=np.float32)
        track = _HandTrack(
            track_id=1,
            bbox=(100, 100, 200, 200),
            wrist=np.asarray([150.0, 150.0], dtype=np.float32),
            velocity=np.zeros(2, dtype=np.float32),
            landmark_signature=np.ones(30, dtype=np.float32),
            handedness="RIGHT",
            handedness_score=0.9,
            last_seen_at=10.0,
        )
        cand0 = _HandCandidate(
            image_points=pts0.copy(),
            world_points=np.ones((21, 3), dtype=np.float32),
            landmark_signature=np.ones(30, dtype=np.float32),
            bbox=(100, 100, 200, 200),
            wrist=np.asarray([150.0, 150.0], dtype=np.float32),
            handedness="RIGHT",
            handedness_score=0.9,
            quality=0.9,
            gesture="POINTING",
        )
        _apply_hand_candidate(track, cand0, [], 10.03)
        cand1 = _HandCandidate(
            image_points=pts1.copy(),
            world_points=np.ones((21, 3), dtype=np.float32) * 1.02,
            landmark_signature=np.ones(30, dtype=np.float32),
            bbox=(100, 100, 200, 200),
            wrist=np.asarray([152.0, 152.0], dtype=np.float32),
            handedness="RIGHT",
            handedness_score=0.9,
            quality=0.9,
            gesture="POINTING",
        )
        _apply_hand_candidate(track, cand1, [], 10.06)
        smoothed_x = float(cand1.image_points[8, 0])
        self.assertGreater(smoothed_x, 0.50)
        self.assertLess(smoothed_x, 0.52)

    def test_extra_hand_signs_and_ok_sign_geometry(self) -> None:
        for raw, expected in (
            ("Victory", "PEACE"),
            ("ILoveYou", "ROCK ON"),
            ("Pointing_Up", "POINTING"),
            ("Open_Palm", "OPEN HAND"),
            ("Thumb_Up", "THUMBS UP"),
            ("Closed_Fist", "CLOSED FIST"),
        ):
            res = SimpleNamespace(gestures=[[SimpleNamespace(category_name=raw, score=0.9)]])
            self.assertEqual(_gesture_label_for_hand(res, 0), expected)

        # Synthetic 3D hand rig helper
        def _rig(extended_fingers: set[int], *, pinch: bool = False, thumb_out: bool = False):
            w = np.zeros((21, 3), dtype=np.float32)
            w[0] = [0.0, 0.0, 0.0]
            w[5] = [-0.045, 0.10, 0.0]
            w[9] = [-0.01, 0.105, 0.0]
            w[13] = [0.025, 0.10, 0.0]
            w[17] = [0.055, 0.09, 0.0]  # palm_width ~ 0.10
            if thumb_out:
                w[1], w[2], w[3], w[4] = [-0.04, 0.03, 0.0], [-0.07, 0.06, 0.0], [-0.10, 0.09, 0.0], [-0.13, 0.12, 0.0]
            elif pinch:
                w[1], w[2], w[3], w[4] = [-0.03, 0.04, 0.0], [-0.05, 0.09, 0.0], [-0.04, 0.14, 0.0], [-0.03, 0.18, 0.0]
            else:
                w[1], w[2], w[3], w[4] = [-0.02, 0.04, 0.0], [-0.02, 0.07, 0.0], [-0.01, 0.09, 0.0], [0.0, 0.09, 0.0]

            for f_idx, (mcp, pip, dip, tip, x) in enumerate((
                (5, 6, 7, 8, -0.025 if pinch else -0.045),
                (9, 10, 11, 12, -0.01),
                (13, 14, 15, 16, 0.025),
                (17, 18, 19, 20, 0.065),
            )):
                if f_idx in extended_fingers:
                    w[pip] = [x, 0.155, 0.0]
                    w[dip] = [x, 0.205, 0.0]
                    w[tip] = [x, 0.245, 0.0]
                else:
                    w[pip] = [x, 0.12, 0.04]
                    w[dip] = [x, 0.09, 0.05]
                    w[tip] = [x, 0.07, 0.04]
            if pinch:
                w[8] = [-0.02, 0.18, 0.0]
            return w

        image = np.full((21, 3), 0.5, dtype=np.float32)
        self.assertEqual(_index_thumb_gesture(image, _rig({1, 2, 3}, pinch=True)), "OK SIGN")
        self.assertEqual(_index_thumb_gesture(image, _rig({0, 1})), "PEACE")
        self.assertEqual(_index_thumb_gesture(image, _rig({0, 1, 2})), "THREE FINGERS")
        self.assertEqual(_index_thumb_gesture(image, _rig({0, 3})), "ROCK ON")
        self.assertEqual(_index_thumb_gesture(image, _rig({3}, thumb_out=True)), "SHAKA")
        tap_rig = _rig({0})
        tap_rig[4] = [-0.042, 0.178, 0.005]
        self.assertEqual(_index_thumb_gesture(image, tap_rig), "THUMB TAP")
        self.assertEqual(_index_thumb_gesture(image, _rig({0})), "POINTING")

        # Vertical sideways blade hand (4 fingers facing camera along -Z, knuckles stacked vertically, thumb up) -> APP SWITCH
        blade_w = np.zeros((21, 3), dtype=np.float32)
        blade_w[0] = [0.0, 0.0, 0.0]
        blade_w[5] = [0.01, 0.06, -0.05]
        blade_w[9] = [0.01, 0.03, -0.06]
        blade_w[13] = [0.01, 0.0, -0.055]
        blade_w[17] = [0.01, -0.03, -0.045]
        blade_w[1], blade_w[2], blade_w[3], blade_w[4] = (
            [0.01, 0.04, -0.01], [0.01, 0.08, -0.02], [0.01, 0.12, -0.03], [0.01, 0.17, -0.035]
        )
        for m, p, d, t, yy in (
            (5, 6, 7, 8, 0.06),
            (9, 10, 11, 12, 0.03),
            (13, 14, 15, 16, 0.0),
            (17, 18, 19, 20, -0.03),
        ):
            blade_w[p] = [0.01, yy, -0.095]
            blade_w[d] = [0.01, yy, -0.135]
            blade_w[t] = [0.01, yy, -0.170]
        blade_img = np.full((21, 3), 0.5, dtype=np.float32)
        blade_img[:, 0] = 0.5 + blade_w[:, 0]
        blade_img[:, 1] = 0.5 - blade_w[:, 1] * 1.8
        self.assertEqual(_index_thumb_gesture(blade_img, blade_w), "APP SWITCH")

        # Verify trained 3D MLP pose classifier loads and recognizes distinct classes.
        from gestureflow_ai.pose_classifier import predict_trained_pose

        for expected, rig_args in (
            ("OPEN HAND", ({0, 1, 2, 3}, False, True)),
            ("PEACE", ({0, 1}, False, False)),
            ("THREE FINGERS", ({0, 1, 2}, False, False)),
            ("ROCK ON", ({0, 3}, False, False)),
            ("SHAKA", ({3}, False, True)),
            ("OK SIGN", ({1, 2, 3}, True, False)),
        ):
            ext_set, p_flag, t_flag = rig_args
            pred, conf = predict_trained_pose(
                image, _rig(ext_set, pinch=p_flag, thumb_out=t_flag), min_confidence=0.65
            )
            self.assertEqual(pred, expected)
            self.assertGreaterEqual(conf, 0.65)


class _DummyUser32:
    def __init__(self) -> None:
        self.events: list[tuple[int, int]] = []
        self.keys: list[tuple[int, int]] = []
        self.cursor = [500, 400]

    def GetSystemMetrics(self, idx: int) -> int:
        return {76: 0, 77: 0, 78: 1366, 79: 768}.get(idx, 0)

    def GetCursorPos(self, ptr) -> int:
        ptr._obj.x = self.cursor[0]
        ptr._obj.y = self.cursor[1]
        return 1

    def SetCursorPos(self, x: int, y: int) -> int:
        self.cursor = [x, y]
        return 1

    def mouse_event(self, flags: int, _dx: int, _dy: int, data: int, _extra: int) -> None:
        signed = ctypes.c_int32(data).value
        self.events.append((flags, signed))

    def keybd_event(self, vk: int, _scan: int, flags: int, _extra: int) -> None:
        self.keys.append((vk, flags))


class TestVerticalPalmScrollAndNewActions(unittest.TestCase):
    @staticmethod
    def _hand(gesture: str, y: float = 0.5, x: float = 0.5):
        pts = np.full((21, 3), 0.5, dtype=np.float32)
        pts[:, 0] = x
        pts[:, 1] = y
        world = np.zeros((21, 3), dtype=np.float32)
        world[5] = [0.0, 0.0, 0.0]
        world[17] = [0.1, 0.0, 0.0]
        world[4] = [0.0, 0.0, 0.0]
        world[8] = [0.1, 0.0, 0.0]
        candidate = SimpleNamespace(
            image_points=pts,
            world_points=world,
            quality=0.95,
            gesture=gesture,
        )
        track = SimpleNamespace(
            track_id=1,
            stable_gesture=gesture,
            handedness="RIGHT",
            handedness_score=0.9,
        )
        return (candidate,), (track,)

    def test_open_palm_up_scrolls_up_and_down_scrolls_down(self) -> None:
        dummy = _DummyUser32()
        with patch("gestureflow_ai.gesture_mouse_control.ctypes_user32", return_value=dummy):
            ctrl = GestureMouseController(window=None)
            ctrl.active = True
            ctrl._cursor = (500.0, 400.0)

            c1, t1 = self._hand("OPEN HAND", 0.60)
            msg1 = ctrl.update(c1, t1, source_seq=1)
            self.assertIn("move palm up or down", msg1.lower())
            self.assertEqual(dummy.events, [])

            # First deliberate upward stroke emits strictly ONE clean 1-slide (+120) step.
            c2, t2 = self._hand("OPEN HAND", 0.52)
            ctrl.update(c2, t2, source_seq=2)
            wheel_up = [val for flags, val in dummy.events if flags == 0x0800]
            self.assertEqual(wheel_up, [120])

            # Continuing upward immediately inside cooldown must NOT blast extra slides.
            dummy.events.clear()
            c2b, t2b = self._hand("OPEN HAND", 0.43)
            ctrl.update(c2b, t2b, source_seq=3)
            self.assertEqual(dummy.events, [])

            # Reversing downward triggers ONE clean slide down (-120).
            c3, t3 = self._hand("OPEN HAND", 0.54)
            ctrl.update(c3, t3, source_seq=4)
            wheel_down = [val for flags, val in dummy.events if flags == 0x0800]
            self.assertEqual(wheel_down, [-120])
            self.assertEqual(dummy.cursor, [500, 400])

            # Continuous Smooth scroll mode works gently too.
            ctrl.set_tuning(scroll_mode="smooth")
            dummy.events.clear()
            ctrl.update(*self._hand("OPEN HAND", 0.44), source_seq=5)
            smooth_up = [val for flags, val in dummy.events if flags == 0x0800]
            self.assertTrue(smooth_up and all(val > 0 for val in smooth_up))

    def test_new_gesture_actions_and_flicker_debounce(self) -> None:
        dummy = _DummyUser32()
        with patch("gestureflow_ai.gesture_mouse_control.ctypes_user32", return_value=dummy):
            ctrl = GestureMouseController(window=None)
            ctrl.active = True
            ctrl._cursor = (500.0, 400.0)

            # Frame 1 anchors pose cleanly
            ctrl.update(*self._hand("POINTING"), source_seq=1)
            ctrl.update(*self._hand("POINTING"), source_seq=2)

            # Single-frame & 2-frame flicker must NOT trigger an accidental PEACE right click.
            ctrl.update(*self._hand("PEACE"), source_seq=3)
            ctrl.update(*self._hand("PEACE"), source_seq=4)
            self.assertEqual(dummy.events, [])

            # Third consecutive PEACE frame confirms -> right click (0x0008, 0x0010) + PICKED caption
            msg_right = ctrl.update(*self._hand("PEACE"), source_seq=5)
            self.assertEqual([f for f, _ in dummy.events], [0x0008, 0x0010])
            self.assertIn("right click", msg_right.lower())
            self.assertEqual(ctrl.get_caption_state()[2:5], ("PEACE", "Right click (V)", True))

            # Direct gesture chaining WITHOUT neutral reset + cooldown must NOT overlap/fire!
            dummy.events.clear()
            for seq in (6, 7, 8):
                ctrl.update(*self._hand("THREE FINGERS"), source_seq=seq)
            self.assertEqual(dummy.events, [])

            # Only 1 neutral frame is NOT enough to re-arm; require >= 2 neutral frames + cooldown.
            ctrl.update(*self._hand("POINTING"), source_seq=9)
            ctrl.update(*self._hand("THREE FINGERS"), source_seq=10)
            ctrl.update(*self._hand("THREE FINGERS"), source_seq=11)
            ctrl.update(*self._hand("THREE FINGERS"), source_seq=12)
            self.assertEqual(dummy.events, [])

            # Helper to step cleanly back through neutral idle (2 frames) and clear cooldown
            seq_num = 20
            def _neutral_ready():
                nonlocal seq_num
                ctrl.update(*self._hand("POINTING"), source_seq=seq_num)
                seq_num += 1
                ctrl.update(*self._hand("POINTING"), source_seq=seq_num)
                seq_num += 1
                ctrl._last_action_at -= 0.35

            # THUMB TAP (2 frames) -> left click (0x0002, 0x0004) without moving cursor
            _neutral_ready()
            dummy.events.clear()
            ctrl.update(*self._hand("THUMB TAP"), source_seq=31)
            self.assertEqual(dummy.events, [])
            msg_left = ctrl.update(*self._hand("THUMB TAP"), source_seq=32)
            self.assertEqual([f for f, _ in dummy.events], [0x0002, 0x0004])
            self.assertIn("left click", msg_left.lower())
            # Holding THUMB TAP or sliding without opening finger must NOT double-click.
            dummy.events.clear()
            ctrl.update(*self._hand("THUMB TAP"), source_seq=33)
            self.assertEqual(dummy.events, [])

            # Hybrid fast tap: 1 frame THUMB TAP -> 1 frame PINCH -> OPEN HAND release = 1 Left Click.
            _neutral_ready()
            dummy.events.clear()
            ctrl.update(*self._hand("THUMB TAP"), source_seq=35)
            cand_pinch, trk_pinch = self._hand("PINCH")
            cand_pinch[0].world_points[8] = [0.02, 0.0, 0.0]
            ctrl.update(cand_pinch, trk_pinch, source_seq=36)
            ctrl.update(*self._hand("OPEN HAND"), source_seq=37)
            self.assertEqual([f for f, _ in dummy.events], [0x0002, 0x0004])

            # THREE FINGERS (3 frames after neutral) -> middle click (0x0020 down, 0x0040 up)
            _neutral_ready()
            dummy.events.clear()
            for idx in range(3):
                ctrl.update(*self._hand("THREE FINGERS"), source_seq=40 + idx)
            self.assertEqual([f for f, _ in dummy.events], [0x0020, 0x0040])

            # ROCK ON (3 frames after neutral) -> double left click (2x left down+up)
            _neutral_ready()
            dummy.events.clear()
            for idx in range(3):
                ctrl.update(*self._hand("ROCK ON"), source_seq=50 + idx)
            self.assertEqual([f for f, _ in dummy.events], [0x0002, 0x0004, 0x0002, 0x0004])

            # UNKNOWN flicker while holding a pose must NOT fire phantom repeat clicks,
            # while returning to neutral POINTING for 2 frames + cooldown re-arms cleanly.
            _neutral_ready()
            dummy.events.clear()
            for idx in range(3):
                ctrl.update(*self._hand("THUMBS UP"), source_seq=60 + idx)
            self.assertEqual([f for f, _ in dummy.events], [0x0002, 0x0004])
            dummy.events.clear()
            for idx, g in enumerate(("UNKNOWN", "UNKNOWN", "THUMBS UP", "THUMBS UP", "THUMBS UP")):
                ctrl.update(*self._hand(g), source_seq=70 + idx)
            self.assertEqual(dummy.events, [])
            _neutral_ready()
            for idx in range(3):
                ctrl.update(*self._hand("THUMBS UP"), source_seq=80 + idx)
            self.assertEqual([f for f, _ in dummy.events], [0x0002, 0x0004])

            # CLOSED FIST -> safe pause/lock (NO accidental clicks)
            _neutral_ready()
            dummy.events.clear()
            ctrl.update(*self._hand("CLOSED FIST"), source_seq=90)
            msg = ctrl.update(*self._hand("CLOSED FIST"), source_seq=91)
            self.assertEqual(dummy.events, [])
            self.assertIn("locked", msg.lower())

            # SHAKA (3 frames after neutral) -> media play/pause (VK 0xB3)
            _neutral_ready()
            for idx in range(3):
                ctrl.update(*self._hand("SHAKA"), source_seq=100 + idx)
            self.assertEqual(dummy.keys, [(0xB3, 0), (0xB3, 0x0002)])

            # OK SIGN (3 frames after neutral) -> mute (VK 0xAD)
            _neutral_ready()
            dummy.keys.clear()
            for idx in range(3):
                ctrl.update(*self._hand("OK SIGN"), source_seq=110 + idx)
            self.assertEqual(dummy.keys, [(0xAD, 0), (0xAD, 0x0002)])

            # Explicit trigger_middle_click button action
            dummy.events.clear()
            ctrl.trigger_middle_click()
            self.assertEqual([f for f, _ in dummy.events], [0x0020, 0x0040])

    def test_two_finger_right_click_cursor_lock_and_pinch_drag_deadzone(self) -> None:
        dummy = _DummyUser32()
        with patch("gestureflow_ai.gesture_mouse_control.ctypes_user32", return_value=dummy):
            ctrl = GestureMouseController(window=None)
            ctrl.active = True
            ctrl._cursor = (500.0, 400.0)
            ctrl._target_cursor = (500.0, 400.0)

            def _hand_pose(cand_g: str, stable_g: str, *, tip_x: float = 0.5, palm_dx: float = 0.0, gap: float = 0.09):
                pts = np.full((21, 3), 0.5, dtype=np.float32)
                pts[[0, 5, 9, 13, 17], 0] = 0.5 + palm_dx
                pts[6, :2] = [tip_x, 0.40]
                pts[8, :2] = [tip_x, 0.30]
                world = np.zeros((21, 3), dtype=np.float32)
                world[5] = [0.0, 0.0, 0.0]
                world[17] = [0.1, 0.0, 0.0]
                world[4] = [0.0, 0.0, 0.0]
                world[8] = [gap, 0.0, 0.0]
                cand = SimpleNamespace(
                    image_points=pts,
                    world_points=world,
                    quality=0.95,
                    gesture=cand_g,
                )
                trk = SimpleNamespace(
                    track_id=1,
                    stable_gesture=stable_g,
                    handedness="RIGHT",
                    handedness_score=0.9,
                )
                return (cand,), (trk,)

            # Aim with POINTING, then open 2nd finger -> candidate PEACE locks cursor immediately.
            ctrl.update(*_hand_pose("POINTING", "POINTING", tip_x=0.50), source_seq=1)
            ctrl.update(*_hand_pose("POINTING", "POINTING", tip_x=0.50), source_seq=2)
            cursor_on_target = tuple(dummy.cursor)
            ctrl.update(*_hand_pose("PEACE", "POINTING", tip_x=0.56), source_seq=3)
            self.assertEqual(tuple(dummy.cursor), cursor_on_target)
            ctrl.update(*_hand_pose("PEACE", "PEACE", tip_x=0.56), source_seq=4)
            ctrl.update(*_hand_pose("PEACE", "PEACE", tip_x=0.56), source_seq=5)
            self.assertEqual(dummy.events, [])
            ctrl.update(*_hand_pose("PEACE", "PEACE", tip_x=0.56), source_seq=6)
            self.assertEqual([f for f, _ in dummy.events], [0x0008, 0x0010])

            # Stationary PINCH engages left mouse down without micro-dragging inside deadzone,
            # then drags smoothly once movement exceeds DRAG_DEADZONE_NORM.
            dummy.events.clear()
            ctrl.update(*_hand_pose("PINCH", "PINCH", gap=0.02, palm_dx=0.0), source_seq=7)
            ctrl.update(*_hand_pose("PINCH", "PINCH", gap=0.02, palm_dx=0.002), source_seq=8)
            self.assertEqual([f for f, _ in dummy.events], [0x0002])
            cursor_before_wobble = tuple(dummy.cursor)
            ctrl.update(*_hand_pose("PINCH", "PINCH", gap=0.02, palm_dx=0.004), source_seq=9)
            self.assertEqual(tuple(dummy.cursor), cursor_before_wobble)
            ctrl.update(*_hand_pose("PINCH", "PINCH", gap=0.02, palm_dx=0.04), source_seq=10)
            self.assertGreater(dummy.cursor[0], cursor_before_wobble[0] + 10)
            ctrl.update(*_hand_pose("OPEN HAND", "OPEN HAND", gap=0.09, palm_dx=0.04), source_seq=11)
            self.assertEqual([f for f, _ in dummy.events], [0x0002, 0x0004])

    def test_pointer_precision_curve_and_pre_pinch_stabilization(self) -> None:
        dummy = _DummyUser32()
        with patch("gestureflow_ai.gesture_mouse_control.ctypes_user32", return_value=dummy):
            modes: list[str] = []
            ctrl = GestureMouseController(window=None, on_mode=modes.append)
            ctrl.active = True
            ctrl._cursor = (500.0, 400.0)
            ctrl._target_cursor = (500.0, 400.0)

            def _pointing_hand(
                palm_x: float,
                palm_y: float,
                *,
                tip_x: float | None = None,
                tip_y: float | None = None,
                gap: float = 0.09,
                gesture: str = "POINTING",
            ):
                pts = np.full((21, 3), 0.5, dtype=np.float32)
                pts[[0, 5, 9, 13, 17], 0] = palm_x
                pts[[0, 5, 9, 13, 17], 1] = palm_y
                tx = palm_x if tip_x is None else tip_x
                ty = palm_y if tip_y is None else tip_y
                pts[6, :2] = [tx, ty]
                pts[8, :2] = [tx, ty]
                world = np.zeros((21, 3), dtype=np.float32)
                world[5] = [0.0, 0.0, 0.0]
                world[17] = [0.1, 0.0, 0.0]
                world[4] = [0.0, 0.0, 0.0]
                world[8] = [gap, 0.0, 0.0]
                cand = SimpleNamespace(
                    image_points=pts,
                    world_points=world,
                    quality=0.95,
                    gesture=gesture,
                )
                trk = SimpleNamespace(
                    track_id=1,
                    stable_gesture=gesture,
                    handedness="RIGHT",
                    handedness_score=0.9,
                )
                return (cand,), (trk,)

            ctrl.update(*_pointing_hand(0.50, 0.50), source_seq=1)
            ctrl._pointer_anchor_ts = ctrl._last_hand_seen - 0.033
            # Tiny palm movement yields gentle sub-linear delta & emits "pointing" mode.
            ctrl.update(*_pointing_hand(0.503, 0.50), source_seq=2)
            small_shift = ctrl._target_cursor[0] - 500.0
            self.assertGreater(small_shift, 0.0)
            self.assertLess(small_shift, 5.0)
            self.assertEqual(modes[-1], "pointing")
            self.assertEqual(ctrl._pointer_mode, "palm")

            # Fast palm sweep while POINTING covers broad distance cleanly.
            ctrl._pointer_anchor_ts = ctrl._last_hand_seen - 0.033
            prev_x = ctrl._target_cursor[0]
            ctrl.update(*_pointing_hand(0.535, 0.50), source_seq=3)
            self.assertGreater(ctrl._target_cursor[0] - prev_x, 40.0)
            self.assertEqual(ctrl._pointer_mode, "palm")

            # Extending/moving fingers at a stationary palm (even with UNKNOWN transition)
            # keeps cursor glued to its last resting spot without drifting!
            resting = tuple(ctrl._target_cursor)
            resting_cursor = tuple(dummy.cursor)
            ctrl._pointer_anchor_ts = ctrl._last_hand_seen - 0.033
            ctrl.update(
                *_pointing_hand(0.535, 0.50, tip_x=0.62, tip_y=0.35),
                source_seq=4,
            )
            self.assertEqual(tuple(ctrl._target_cursor), resting)
            self.assertEqual(tuple(dummy.cursor), resting_cursor)
            ctrl._pointer_anchor_ts = ctrl._last_hand_seen - 0.033
            ctrl.update(
                *_pointing_hand(0.535, 0.50, tip_x=0.64, tip_y=0.30, gesture="UNKNOWN"),
                source_seq=5,
            )
            self.assertEqual(tuple(ctrl._target_cursor), resting)
            self.assertEqual(tuple(dummy.cursor), resting_cursor)

            # Pre-pinch thumb approach while moving palm gently cushions vertical dive.
            start_y = ctrl._target_cursor[1]
            ctrl._pointer_anchor_ts = ctrl._last_hand_seen - 0.033
            ctrl.update(*_pointing_hand(0.535, 0.520, gap=0.048), source_seq=6)
            cushioned_dy = ctrl._target_cursor[1] - start_y
            self.assertLess(cushioned_dy, 12.0)

    def test_vertical_blade_palm_switches_apps_horizontally_and_releases_alt(self) -> None:
        dummy = _DummyUser32()
        with patch("gestureflow_ai.gesture_mouse_control.ctypes_user32", return_value=dummy):
            modes: list[str] = []
            ctrl = GestureMouseController(window=None, on_mode=modes.append)
            ctrl.active = True
            ctrl._cursor = (500.0, 400.0)
            ctrl._target_cursor = (500.0, 400.0)

            # Confirm vertical blade pose at center without triggering keys or moving cursor.
            ctrl.update(*self._hand("APP SWITCH", x=0.50), source_seq=1)
            ctrl.update(*self._hand("APP SWITCH", x=0.50), source_seq=2)
            self.assertEqual(dummy.keys, [])
            self.assertEqual(dummy.cursor, [500, 400])
            self.assertEqual(modes[-1], "switch")

            # Swipe right -> holds Alt (0x12) + taps Tab (0x09) forward cleanly.
            msg = ctrl.update(*self._hand("APP SWITCH", x=0.59), source_seq=3)
            self.assertIn("app switcher", msg.lower())
            self.assertEqual(dummy.keys, [(0x12, 0), (0x09, 0), (0x09, 0x0002)])
            self.assertTrue(ctrl._app_switch_alt_held)
            self.assertEqual(dummy.cursor, [500, 400])

            # Cooldown allows stepping backward on deliberate left swipe -> Shift+Tab.
            dummy.keys.clear()
            ctrl._app_switch_last_at -= 0.30
            ctrl.update(*self._hand("APP SWITCH", x=0.50), source_seq=4)
            self.assertEqual(
                dummy.keys,
                [(0x10, 0), (0x09, 0), (0x09, 0x0002), (0x10, 0x0002)],
            )

            # Dropping to OPEN HAND immediately releases Alt (0x12, 0x0002) to commit switch.
            dummy.keys.clear()
            ctrl.update(*self._hand("OPEN HAND", x=0.50), source_seq=5)
            self.assertEqual(dummy.keys, [(0x12, 0x0002)])
            self.assertFalse(ctrl._app_switch_alt_held)


class TestLiquidGlassAndShareUI(unittest.TestCase):
    def test_monochrome_ui_sliders_middle_click_tabs_and_clean_shutdown(self) -> None:
        root = tk.Tk()
        root.geometry("1320x700+20+20")
        configure_glass_style(root)
        win = LiquidGlassWindow(root)
        win.pack(fill="both", expand=True)
        root.update_idletasks()
        root.update()

        sidebar = win._hand_card
        self.assertIsNotNone(sidebar._glass_photo)
        # Ensure header subtitle under GestureFlow AI fits cleanly without vertical clipping.
        self.assertLessEqual(
            win._brand_frame.winfo_reqheight(),
            win._header_card.body.winfo_height(),
        )
        win._open_expo_guide()
        self.assertEqual(win._expo_guide_window.title(), "GestureFlow AI · Guide")
        win._expo_guide_window.destroy()

        for key in ("tune", "gestures", "specs"):
            win._select_info_tab(key)
            root.update()
            self.assertEqual(win._active_info_tab, key)
            self.assertLessEqual(
                sidebar.body.winfo_reqheight(),
                sidebar.winfo_height() - 10,
            )

        # Verify scroll mode selector + all 4 sliders update underlying tuning cleanly.
        win.scroll_mode_selector.set("smooth", notify=True)
        self.assertEqual(win.gesture_mouse.scroll_mode, "smooth")
        win.cursor_speed_slider.set(2.5, notify=True)
        win.cursor_response_slider.set(70.0, notify=True)
        win.scroll_speed_slider.set(1.8, notify=True)
        win.ai_smooth_slider.set(40.0, notify=True)
        self.assertAlmostEqual(win.gesture_mouse.cursor_gain, 2.5)
        self.assertAlmostEqual(win.gesture_mouse.cursor_smoothing, 0.70)
        self.assertAlmostEqual(win.gesture_mouse.scroll_speed, 1.8)
        self.assertAlmostEqual(win.hand_detection.get_landmark_smoothing(), 0.40)

        # Verify middle click segmented selector & button work cleanly.
        win.middle_click_selector.set("OK SIGN", notify=True)
        self.assertEqual(win.middle_click_var.get(), "OK SIGN")
        self.assertEqual(win.gesture_mouse.middle_click_gesture, "OK SIGN")
        with patch.object(win.gesture_mouse, "trigger_middle_click") as mock_mid:
            win._trigger_middle_click_action()
            mock_mid.assert_called_once()

        # Verify Expo mode toggles cleanly without crashing.
        win._toggle_expo_mode()
        self.assertTrue(win._expo_fullscreen)
        win._exit_expo_mode()
        self.assertFalse(win._expo_fullscreen)

        win._reset_tuning_defaults()
        self.assertEqual(win.gesture_mouse.scroll_mode, "page")
        self.assertAlmostEqual(win.gesture_mouse.cursor_gain, 1.90)
        self.assertAlmostEqual(win.cursor_response_slider.get(), 66.0)
        self.assertAlmostEqual(win.gesture_mouse.cursor_smoothing, 0.66)
        self.assertAlmostEqual(win.hand_detection.get_landmark_smoothing(), 0.45)
        self.assertEqual(win.gesture_mouse.middle_click_gesture, "THREE FINGERS")

        pts = np.full((21, 3), 0.5, dtype=np.float32)
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        for gesture_name in ("PEACE", "THUMB TAP", "APP SWITCH"):
            candidate = SimpleNamespace(
                image_points=pts,
                bbox=(100, 100, 220, 220),
                gesture=gesture_name,
            )
            track = SimpleNamespace(
                track_id=1,
                stable_gesture=gesture_name,
                person_id=None,
                associated_side="RIGHT",
            )
            for mirror in (True, False):
                win.mirror_preview = mirror
                out = win._draw_hand_overlays(frame, (candidate,), (track,), copy_frame=True)
                self.assertEqual(out.shape, frame.shape)
                self.assertGreater(int(out.sum()), 0)

        # Verify rounded-corner _show_frame & Mini-size HUD pill work cleanly.
        win._show_frame(np.full((240, 320, 3), 180, dtype=np.uint8))
        self.assertIsNotNone(win._corner_mask)
        mini_blank = np.zeros((176, 340, 3), dtype=np.uint8)
        win._draw_hud_pill(mini_blank, "PICKED: PEACE · Right click", (56, 189, 248))
        self.assertGreater(int(mini_blank[135:, :].sum()), 0)

        # Verify bottom-center screen caption overlay renders centered near bottom of screen & hides cleanly.
        cap = win.gesture_caption_overlay
        cap.update_caption(
            live_gesture="POINTING",
            live_action="Aim (palm anchor)",
            picked_gesture="THUMB TAP",
            picked_action="Left click",
            picked_fresh=True,
            visible=True,
        )
        self.assertTrue(cap.visible)
        self.assertIn("PICKED: THUMB TAP", cap._last_primary)
        left, top, right, bottom = cap._work_area()
        expected_x = left + max(8, (right - left - cap.WIDTH) // 2)
        pos_x, pos_y = cap._position_bottom_center()
        self.assertEqual(pos_x, expected_x)
        self.assertGreaterEqual(pos_y, bottom - cap.HEIGHT - 32)
        self.assertLessEqual(pos_y, bottom - cap.HEIGHT)
        self.assertEqual(cap._geometry_str, f"{cap.WIDTH}x{cap.HEIGHT}+{pos_x}+{pos_y}")
        cap.update_caption(live_gesture="UNKNOWN", live_action="", visible=False)
        self.assertFalse(cap.visible)

        # Verify closing main view switches into Mini floating video window (protected from click-through) and restores cleanly.
        win._enter_mini_mode()
        root.update_idletasks()
        root.update()
        self.assertTrue(win._mini_mode)
        self.assertIsNotNone(win._mini_window)
        self.assertIn(win._mini_window, win.gesture_mouse.protected_widgets)
        self.assertIs(win._active_preview_label(), win._mini_window.preview_label)
        self.assertEqual(win._mini_window.winfo_viewable(), 1)
        win._show_placeholder()
        win._show_frame(np.full((240, 320, 3), 180, dtype=np.uint8))
        self.assertIs(win._photo_target, win._mini_window.preview_label)

        win._exit_mini_mode()
        root.update_idletasks()
        root.update()
        self.assertFalse(win._mini_mode)
        self.assertIs(win._active_preview_label(), win.preview_label)

        share = DeviceShareWindow(root)
        share._armed_target = ("127.0.0.1", 8765, "12345678", __file__)
        share._gesture_armed = True
        share._gesture_mode = "push"
        share._gesture_waiting_for_open = True
        share.port.set("invalid-while-armed")
        share.process_hand_gestures(
            (SimpleNamespace(quality=0.9),),
            (SimpleNamespace(track_id=1, stable_gesture="OPEN HAND"),),
            source_seq=10,
        )
        self.assertFalse(share._gesture_waiting_for_open)

        # Verify Air-Grab fist grab mode generates a pickup code & paste mode pulls cleanly.
        share.selected_file.set(__file__)
        share._gesture_mode = "grab"
        share._armed_target = ("", 0, "", "")
        share._gesture_armed = True
        share._gesture_track_id = None
        share._gesture_waiting_for_open = True
        with patch("gestureflow_ai.ui.device_share_window.inspect_active_foreground_target", return_value=None):
            share.process_hand_gestures(
                (SimpleNamespace(quality=0.9),),
                (SimpleNamespace(track_id=1, stable_gesture="OPEN HAND"),),
                source_seq=11,
            )
            self.assertFalse(share._gesture_waiting_for_open)
            share.process_hand_gestures(
                (SimpleNamespace(quality=0.9),),
                (SimpleNamespace(track_id=1, stable_gesture="CLOSED FIST"),),
                source_seq=12,
            )
        self.assertIsNotNone(share.receiver.current_grabbed_info())
        self.assertIn("Receiver READY", share.receiver_details.cget("text"))

        # Verify direct CLOSED FIST Air-Grab works without showing OPEN HAND first,
        # and does not prematurely time out after 6s while user switches windows.
        share.receiver.clear_grabbed_file()
        share._gesture_mode = "grab"
        share._armed_target = ("", 0, "", "")
        share._gesture_armed = True
        share._gesture_track_id = None
        share._gesture_waiting_for_open = True
        share._direct_fist_hits = 0
        share._gesture_missing_since = None
        with patch("gestureflow_ai.ui.device_share_window.inspect_active_foreground_target", return_value=None):
            with patch("gestureflow_ai.ui.device_share_window.time.monotonic", side_effect=[100.0, 107.0]):
                share.process_hand_gestures((), (), source_seq=13)
                share.process_hand_gestures((), (), source_seq=14)
            self.assertTrue(share._gesture_armed)
            for seq in (15, 16, 17):
                share.process_hand_gestures(
                    (SimpleNamespace(quality=0.9),),
                    (SimpleNamespace(track_id=2, stable_gesture="CLOSED FIST"),),
                    source_seq=seq,
                )
        self.assertIsNotNone(share.receiver.current_grabbed_info())

        # Verify paste mode (CLOSED FIST -> OPEN HAND) triggers pull transfer.
        share._gesture_mode = "paste"
        share._armed_target = ("127.0.0.1", share.receiver.port, "123456", "")
        share._gesture_armed = True
        share._gesture_track_id = None
        share._paste_waiting_for_fist = True
        with patch.object(share, "_start_pull_transfer") as mock_pull:
            share.process_hand_gestures(
                (SimpleNamespace(quality=0.9),),
                (SimpleNamespace(track_id=3, stable_gesture="CLOSED FIST"),),
                source_seq=18,
            )
            self.assertFalse(share._paste_waiting_for_fist)
            share.process_hand_gestures(
                (SimpleNamespace(quality=0.9),),
                (SimpleNamespace(track_id=3, stable_gesture="OPEN HAND"),),
                source_seq=19,
            )
            mock_pull.assert_called_once_with("127.0.0.1", share.receiver.port, "123456")

        win._device_share_window = share
        # Verify excess File Share buttons are removed while Wi-Fi search remains.
        self.assertIsNone(share.air_grab_arm_btn)
        self.assertIsNone(share.gesture_button)
        self.assertIsNone(share.paste_gesture_button)
        self.assertIsNone(share.auto_handoff_button)
        self.assertIsNone(share.test_button)
        self.assertIsNone(share.copy_details_button)
        self.assertEqual(share.scan_button.cget("text"), "Scan Wi-Fi")

        # Verify connected-once peer auto-sync resets pairing & pickup codes cleanly.
        share._apply_sync_info(
            {
                "name": "Laptop-B",
                "host": "192.168.1.50",
                "port": 8765,
                "pairing_code": "88776655",
            },
            force_reset=True,
        )
        self.assertTrue(share._connected_once)
        self.assertEqual(share.code.get(), "88776655")
        share._apply_sync_info(
            {
                "name": "Laptop-B",
                "host": "192.168.1.50",
                "port": 8765,
                "pairing_code": "88776655",
                "grab": {"filename": "slides.pdf", "auto_code": "654321"},
            }
        )
        self.assertEqual(share.code.get(), "654321")
        self.assertTrue(share._peer_has_grab)

        # Verify passive 2-3s automation pulls with synced code & avoids local grab overwrite.
        share._gesture_armed = False
        share._passive_last_gesture = "CLOSED FIST"
        share._passive_last_action_at = 0.0
        with patch.object(share, "_ensure_receiver_ready_for_auto", return_value=True), patch.object(
            share, "_start_pull_transfer"
        ) as mock_auto_pull:
            share.process_hand_gestures(
                (SimpleNamespace(quality=0.9),),
                (SimpleNamespace(track_id=4, stable_gesture="OPEN HAND"),),
                source_seq=20,
            )
            mock_auto_pull.assert_called_once_with("192.168.1.50", 8765, "654321")
        del share

        # Verify Voice Wake toggle and background tray hide/restore cycle.
        self.assertTrue(win._voice_wake_enabled)
        win._toggle_voice_wake()
        self.assertFalse(win._voice_wake_enabled)
        win._toggle_voice_wake()
        self.assertTrue(win._voice_wake_enabled)
        win._hide_to_tray()
        self.assertTrue(win._hidden_to_tray)
        self.assertFalse(win.gesture_caption_overlay.visible)
        win._restore_from_tray()
        root.update_idletasks()
        root.update()
        self.assertFalse(win._hidden_to_tray)

        # Verify Listener monochrome capsule pill sits cleanly above captions & types cleaned text.
        self.assertEqual(win.wispr_button.cget("text"), "Open Listener")
        _cx, cap_y = win.gesture_caption_overlay._position_bottom_center()
        _wx, wispr_y = win.wispr_waveform_overlay._position_above_captions()
        self.assertLess(wispr_y + win.wispr_waveform_overlay.HEIGHT, cap_y)
        pill_rgba = win.wispr_waveform_overlay._render_stadium_rgba()
        self.assertEqual(pill_rgba.size, (win.wispr_waveform_overlay.WIDTH, win.wispr_waveform_overlay.HEIGHT))
        with patch("gestureflow_ai.ui.liquid_glass_window.type_text_at_cursor") as mock_type:
            import time as _time
            from gestureflow_ai.tray_and_voice import TrayVoiceEvent

            win.tray_voice._events.put(TrayVoiceEvent(kind="wispr", action="open"))
            win._poll_tray_voice()
            self.assertTrue(win.wispr_waveform_overlay.visible)
            win.tray_voice._events.put(
                TrayVoiceEvent(kind="wispr", action="commit", text="hello from openwispr", stopped_by_command=True)
            )
            win._poll_tray_voice()
            root.update_idletasks()
            self.assertFalse(win.wispr_waveform_overlay.visible)
            _time.sleep(0.05)
            mock_type.assert_called_once_with("hello from openwispr")

        win._on_close()
        self.assertTrue(win._closing)


class TestOfflineVoiceAndTray(unittest.TestCase):
    def test_voice_phrase_mapping_and_confidence_gate(self) -> None:
        self.assertEqual(parse_voice_phrase("open wispr", 0.90), "wispr_open")
        self.assertEqual(parse_voice_phrase("wispr open", 0.90), "wispr_open")
        self.assertEqual(parse_voice_phrase("open whisper", 0.90), "wispr_open")
        self.assertEqual(parse_voice_phrase("close wispr", 0.90), "wispr_close")
        self.assertEqual(parse_voice_phrase("wispr close", 0.90), "wispr_close")
        self.assertEqual(parse_voice_phrase("GestureFlow arise", 0.92), "show")
        self.assertEqual(parse_voice_phrase("arise", 0.85), "show")
        self.assertEqual(parse_voice_phrase("Gesture arise, GestureFlow!", 0.85), "show")
        self.assertEqual(parse_voice_phrase("shadow sleep", 0.90), "hide")
        self.assertEqual(parse_voice_phrase("Close the GestureFlow", 0.90), "hide")
        self.assertEqual(parse_voice_phrase("gesture flow close", 0.88), "hide")
        self.assertEqual(parse_voice_phrase("Mini view GestureFlow", 0.88), "mini")
        self.assertEqual(parse_voice_phrase("exit", 0.90), "exit")
        self.assertEqual(parse_voice_phrase("find", 0.88), "camera_find")
        self.assertEqual(parse_voice_phrase("select the camera number 1", 0.88), "camera_select:1")
        self.assertEqual(parse_voice_phrase("camera 0", 0.88), "camera_select:0")
        self.assertEqual(parse_voice_phrase("activate camera", 0.88), "camera_on")
        self.assertEqual(parse_voice_phrase("open camera", 0.88), "camera_on")
        self.assertEqual(parse_voice_phrase("switch on the ai", 0.88), "ai_on")
        self.assertEqual(parse_voice_phrase("switch off the ai", 0.88), "ai_off")
        self.assertEqual(parse_voice_phrase("switch on and switch off the mouse", 0.88), "mouse_toggle")
        self.assertEqual(parse_voice_phrase("enable the mouse", 0.88), "mouse_on")
        self.assertEqual(parse_voice_phrase("close the mouse", 0.88), "mouse_off")
        self.assertEqual(parse_voice_phrase("full to full screen", 0.88), "fullscreen_on")
        self.assertEqual(parse_voice_phrase("exit full screen", 0.88), "fullscreen_off")
        self.assertEqual(parse_voice_phrase("expand", 0.88), "expand")
        for wake in ("arise", "a rise", "arrive", "arrived", "uh rise", "her eyes", "a rice"):
            self.assertEqual(parse_voice_phrase(wake, 0.80), "show")
        self.assertEqual(parse_voice_phrase("display", 0.88), "guide_open")
        self.assertEqual(parse_voice_phrase("open gestures", 0.88), "tab_gestures")
        self.assertEqual(parse_voice_phrase("open specs", 0.88), "tab_specs")
        self.assertEqual(parse_voice_phrase("open tune", 0.88), "tab_tune")
        self.assertEqual(parse_voice_phrase("open share drop", 0.88), "share_open")
        self.assertEqual(parse_voice_phrase("open repositories", 0.88), "repo_open")
        self.assertIsNone(parse_voice_phrase("GestureFlow arise", 0.45))
        self.assertIsNone(parse_voice_phrase("random background speech", 0.99))

        from gestureflow_ai.tray_and_voice import build_vosk_command_grammar

        grammar = build_vosk_command_grammar()
        self.assertIn("arise", grammar)
        self.assertIn("enable the mouse", grammar)
        self.assertIn("close the mouse", grammar)
        self.assertIn("full to full screen", grammar)
        self.assertIn("exit full screen", grammar)
        self.assertIn("expand", grammar)
        self.assertEqual(grammar[-1], "[unk]")

    def test_white_aux_dot_cursor_overlay_and_voice_ui_controls(self) -> None:
        import time
        from gestureflow_ai.ui.water_effects import WaterCursorOverlay

        root = tk.Tk()
        root.geometry("1280x700+20+20")
        root.withdraw()
        configure_glass_style(root)
        win = LiquidGlassWindow(root)
        win.pack(fill="both", expand=True)
        root.update()
        try:
            overlay = win.water_cursor
            self.assertIsInstance(overlay, WaterCursorOverlay)
            self.assertGreaterEqual(overlay.DOT_DIAMETER, 15)
            self.assertLessEqual(overlay.DOT_DIAMETER, 30)
            self.assertEqual(overlay.DOT_DIAMETER, 22)
            dot_img = overlay._render_dot_rgba(time.monotonic())
            self.assertEqual(dot_img.size, (58, 58))
            cx, cy = dot_img.width // 2, dot_img.height // 2
            r, g, b, a = dot_img.getpixel((cx, cy))
            self.assertEqual((r, g, b), (255, 255, 255))
            self.assertGreater(a, 240)

            gated_with_mouse = WaterCursorOverlay(root, mouse_present_fn=lambda: True)
            try:
                self.assertFalse(gated_with_mouse.should_display())
                gated_with_mouse.set_active(True)
                self.assertFalse(gated_with_mouse.active)
            finally:
                gated_with_mouse.destroy()

            gated_no_mouse = WaterCursorOverlay(root, mouse_present_fn=lambda: False)
            try:
                self.assertTrue(gated_no_mouse.should_display())
                gated_no_mouse.set_active(True)
                self.assertTrue(gated_no_mouse.active)
            finally:
                gated_no_mouse.destroy()

            with patch.object(win, "_scan_camera_inputs") as mock_scan:
                win._open_camera_finder()
                mock_scan.assert_called_once()
                self.assertTrue(win._open_camera_menu_after_scan)

            win.camera_source_box.configure(values=("Camera 0", "Camera 1"))
            with patch.object(win, "_select_camera_input") as mock_select:
                win._select_camera_by_index(1)
                mock_select.assert_called_once_with()
                self.assertEqual(win.camera_source_var.get(), "Camera 1")
                self.assertIn("Camera 1", win.camera_source_box._values)

            with patch.object(win, "_toggle_camera") as mock_cam:
                with patch.object(win.camera, "snapshot", return_value=SimpleNamespace(state="off")):
                    win._set_camera_enabled(True)
                    mock_cam.assert_called_once()

            kind = win._hand_kind()
            with patch.object(win.coordinator, "is_enabled", return_value=False), patch.object(
                win, "_set_detector"
            ) as mock_ai:
                win._set_ai_enabled(True)
                mock_ai.assert_called_once_with(kind, True)

            with patch.object(win, "_toggle_gesture_control") as mock_mouse:
                win.gesture_mouse.active = False
                with patch.object(win.camera, "snapshot", return_value=SimpleNamespace(state="off")):
                    win._set_mouse_enabled(True)
                    mock_mouse.assert_not_called()
                with patch.object(win.camera, "snapshot", return_value=SimpleNamespace(state="on")):
                    win._set_mouse_enabled(None)
                    mock_mouse.assert_called_once()

            with patch("gestureflow_ai.ui.liquid_glass_window.webbrowser.open") as mock_browser:
                win._open_repository_page()
                mock_browser.assert_called_once()
                self.assertIn("github.com/dhruvgautam126-ops/Gestureflow-ai", mock_browser.call_args[0][0])

            win._set_fullscreen(True)
            self.assertTrue(win._expo_fullscreen)
            win._set_fullscreen(False)
            self.assertFalse(win._expo_fullscreen)
            win._expand_window()
            self.assertFalse(win._hidden_to_tray)
            self.assertFalse(win._mini_mode)
        finally:
            win._on_close()

    def test_openwispr_transcript_cleaning_and_rms_levels(self) -> None:
        from gestureflow_ai.voice_dictation import (
            clean_dictation_transcript,
            compute_rms_level,
            has_close_wispr_suffix,
            polish_dictation_grammar,
        )

        # Leading open command + trailing close command both removed cleanly
        cleaned, by_cmd = clean_dictation_transcript("open wispr send the report close wispr")
        self.assertEqual(cleaned, "send the report")
        self.assertTrue(by_cmd)

        cleaned2, by_cmd2 = clean_dictation_transcript("wispr open hello world whisper close")
        self.assertEqual(cleaned2, "hello world")
        self.assertTrue(by_cmd2)

        # On 5-7s silence timeout (no close command at end), final words must stay intact!
        cleaned3, by_cmd3 = clean_dictation_transcript("open wispr meet me at five thirty")
        self.assertEqual(cleaned3, "meet me at five thirty")
        self.assertFalse(by_cmd3)

        # Common Vosk phonetic variants for "open wispr" and "close wispr" match on 1st attempt
        self.assertEqual(parse_voice_phrase("open with spear", 0.90), "wispr_open")
        self.assertEqual(parse_voice_phrase("close with severe", 0.90), "wispr_close")
        self.assertTrue(has_close_wispr_suffix("send report close with spear"))
        self.assertTrue(has_close_wispr_suffix("all done close with severe"))

        cleaned4, by_cmd4 = clean_dictation_transcript(
            "open with spear i need to check open get up and dont stop close with severe",
            apply_grammar=True,
        )
        self.assertTrue(by_cmd4)
        self.assertEqual(cleaned4, "I need to check open GitHub and don't stop")
        self.assertEqual(polish_dictation_grammar("im testing dont skip"), "I'm testing don't skip")

        self.assertTrue(has_close_wispr_suffix("finished typing close wispr"))
        self.assertTrue(has_close_wispr_suffix("whisper close."))
        self.assertFalse(has_close_wispr_suffix("this window is close enough"))

        self.assertEqual(compute_rms_level(b"\x00" * 320), 0.0)
        voiced = np.full(160, 4500, dtype=np.int16).tobytes()
        self.assertGreater(compute_rms_level(voiced), 0.3)

    def test_powershell_host_uses_async_stdin_without_runspace_crash(self) -> None:
        from gestureflow_ai.tray_and_voice import build_powershell_host_script

        script = build_powershell_host_script(enable_voice=False, autostart_enabled=True)
        self.assertIn("ReadLineAsync()", script)
        self.assertIn("$appCtx.ExitThread()", script)
        self.assertNotIn("ThreadStart", script)

        vosk_tray_script = build_powershell_host_script(
            enable_voice=True,
            autostart_enabled=True,
            enable_sapi_engine=False,
        )
        self.assertIn("$sapiEnabled = $false", vosk_tray_script)
        self.assertIn("$voiceWanted = $true", vosk_tray_script)
        self.assertLess(len(vosk_tray_script), 12000)

    def test_tray_voice_controller_decodes_events_with_cooldown(self) -> None:
        ctrl = TrayVoiceController(enabled=False, cooldown_seconds=2.0)
        ev1 = ctrl._decode_event_line('{"type":"voice","phrase":"GestureFlow arise","confidence":0.91}')
        ev2 = ctrl._decode_event_line('{"type":"voice","phrase":"GestureFlow close","confidence":0.95}')
        ev3 = ctrl._decode_event_line('{"type":"action","action":"show"}')
        self.assertIsNotNone(ev1)
        self.assertEqual(ev1.action, "show")
        # Second voice trigger inside cooldown window is suppressed cleanly
        self.assertIsNotNone(ev2)
        self.assertIsNone(ev2.action)
        self.assertEqual(ev3.action, "show")

    def test_openwispr_multilingual_grammar_and_language_commands(self) -> None:
        from gestureflow_ai.voice_dictation import (
            WISPR_LANGUAGE_MODES,
            WhisperDictationEngine,
            clean_dictation_transcript,
        )

        # All 3 requested OpenWhispr language modes must exist
        self.assertIn("hinglish", WISPR_LANGUAGE_MODES)
        self.assertIn("en", WISPR_LANGUAGE_MODES)
        self.assertIn("hi", WISPR_LANGUAGE_MODES)

        # User-reported Indian English accent repair + trailing "a clause" strip on close command
        cleaned_en, by_cmd_en = clean_dictation_transcript(
            "Hey my name is drove them and I'm the creator or just airflow a clause",
            apply_grammar=True,
            force_close_strip=True,
            language_mode="en",
        )
        self.assertTrue(by_cmd_en)
        self.assertEqual(
            cleaned_en,
            "Hey, my name is Dhruv Gautam and I'm the creator of GestureFlow AI",
        )

        # Proper Hindi Devanagari script must remain pure Devanagari (no Romanized mangling)
        hindi_text = "नमस्ते, मेरा नाम ध्रुव गौतम है।"
        cleaned_hi, _ = clean_dictation_transcript(
            hindi_text,
            apply_grammar=True,
            language_mode="hi",
        )
        self.assertEqual(cleaned_hi, hindi_text)

        # Hinglish (Hindi Devanagari + English) preserves Devanagari & repairs English entities
        cleaned_hg, _ = clean_dictation_transcript(
            "नमस्ते मेरा नाम drove them है और मैं creator of just airflow a clause हूँ close wispr",
            apply_grammar=True,
            language_mode="hinglish",
        )
        self.assertIn("नमस्ते", cleaned_hg)
        self.assertIn("Dhruv Gautam", cleaned_hg)
        self.assertNotIn("close wispr", cleaned_hg.lower())

        # Voice language selector commands parse deterministically
        self.assertEqual(parse_voice_phrase("open whisper english", 0.90), "wispr_open:en")
        self.assertEqual(parse_voice_phrase("open whisper hindi", 0.90), "wispr_open:hi")
        self.assertEqual(parse_voice_phrase("open whisper hindi english", 0.90), "wispr_open:hinglish")
        self.assertEqual(parse_voice_phrase("english mode", 0.90), "wispr_lang:en")
        self.assertEqual(parse_voice_phrase("hindi mode", 0.90), "wispr_lang:hi")
        self.assertEqual(parse_voice_phrase("hindi english mode", 0.90), "wispr_lang:hinglish")
        self.assertEqual(parse_voice_phrase("bilingual mode", 0.90), "wispr_lang:hinglish")

        # Core window commands stay crisp and never misroute
        self.assertEqual(parse_voice_phrase("close", 0.90), "hide")
        self.assertEqual(parse_voice_phrase("arise", 0.90), "show")

        # Bundled offline faster-whisper base model resolves cleanly inside workspace
        model_loc = WhisperDictationEngine.resolve_model_location()
        self.assertIsNotNone(model_loc)
        engine = WhisperDictationEngine()
        self.assertTrue(engine.is_available())

    def test_openwispr_41_languages_english_default_and_search_bar(self) -> None:
        from gestureflow_ai.tray_and_voice import TrayVoiceController
        from gestureflow_ai.voice_dictation import (
            DEFAULT_WISPR_LANGUAGE,
            WISPR_LANGUAGE_MODES,
            get_wispr_language_label,
            normalize_wispr_language,
            search_wispr_languages,
        )

        # 21 existing + 20 newly added popular languages = 41 modes, English default
        self.assertEqual(DEFAULT_WISPR_LANGUAGE, "en")
        self.assertGreaterEqual(len(WISPR_LANGUAGE_MODES), 41)
        for code in ("en", "hinglish", "hi", "pa", "gu", "kn", "ml", "ne", "vi", "th", "nl", "pl", "uk", "sv", "no", "da", "fi", "el", "he", "ms", "tl", "sw", "ro"):
            self.assertIn(code, WISPR_LANGUAGE_MODES)

        # Default controller dictation language is English
        ctrl = TrayVoiceController(enabled=False)
        self.assertEqual(ctrl.dictation_language, "en")
        self.assertEqual(ctrl.set_dictation_language("spanish"), "es")
        self.assertEqual(ctrl.set_dictation_language("unknown-lang"), "en")
        self.assertEqual(normalize_wispr_language("Punjabi"), "pa")
        self.assertEqual(get_wispr_language_label("es", short=True), "ES")

        # Search filters by code, English name, native label, and alias
        self.assertEqual(len(search_wispr_languages("")), len(WISPR_LANGUAGE_MODES))
        self.assertEqual(search_wispr_languages("spanish")[0][0], "es")
        self.assertEqual(search_wispr_languages("punjabi")[0][0], "pa")
        self.assertEqual(search_wispr_languages("日本語")[0][0], "ja")
        self.assertEqual(parse_voice_phrase("spanish mode", 0.90), "wispr_lang:es")
        self.assertEqual(parse_voice_phrase("open wispr punjabi", 0.90), "wispr_open:pa")

        # Desktop UI search bar defaults to English, renders all 41 buttons, filters & selects cleanly
        root = tk.Tk()
        root.geometry("1320x700+20+20")
        configure_glass_style(root)
        win = LiquidGlassWindow(root)
        try:
            win.pack(fill="both", expand=True)
            root.update()
            self.assertEqual(win.tray_voice.dictation_language, "en")
            self.assertEqual(win._wispr_primary_lang.get(), "en")
            self.assertEqual(len(win._wispr_lang_buttons), len(WISPR_LANGUAGE_MODES))
            # Placeholder must not filter out buttons on startup
            mapped_initial = [c for c, b in win._wispr_lang_buttons.items() if b.winfo_manager()]
            self.assertEqual(len(mapped_initial), len(WISPR_LANGUAGE_MODES))

            # Filter via search bar and select with Enter
            win._on_wispr_search_focus_in()
            win._wispr_lang_search.insert(0, "punjabi")
            win._filter_wispr_languages()
            mapped_filtered = [c for c, b in win._wispr_lang_buttons.items() if b.winfo_manager()]
            self.assertEqual(mapped_filtered, ["pa"])
            win._on_wispr_search_enter()
            self.assertEqual(win.tray_voice.dictation_language, "pa")
            self.assertEqual(win._wispr_primary_lang.get(), "pa")

            # Reset/scan shows all 41 languages again
            win._reset_wispr_search()
            mapped_reset = [c for c, b in win._wispr_lang_buttons.items() if b.winfo_manager()]
            self.assertEqual(len(mapped_reset), len(WISPR_LANGUAGE_MODES))
        finally:
            win._on_close()

        # Web OpenWhispr parity check
        app_root = get_app_root()
        web_html = (app_root / "web" / "index.html").read_text(encoding="utf-8")
        web_voice = (app_root / "web" / "js" / "voice-commands.js").read_text(encoding="utf-8")
        self.assertIn("wispr-lang-search", web_html)
        self.assertIn("wispr-lang-list", web_html)
        self.assertIn('DEFAULT_WISPR_LANGUAGE = "en"', web_voice)
        self.assertIn("searchWisprLanguages", web_voice)

    def test_cross_platform_voice_grammar_virtual_mouse_and_mini_pip_parity(self) -> None:
        from pathlib import Path
        from gestureflow_ai.tray_and_voice import build_vosk_command_grammar

        grammar = set(build_vosk_command_grammar())
        for phrase in ("mouse on", "mouse off", "ai on", "ai off", "camera on", "camera off", "hinglish", "hinglish mode", "mini mode"):
            self.assertIn(phrase, grammar)
        self.assertEqual(parse_voice_phrase("mouse on", 0.90), "mouse_on")
        self.assertEqual(parse_voice_phrase("mouse off", 0.90), "mouse_off")
        self.assertEqual(parse_voice_phrase("ai on", 0.90), "ai_on")
        self.assertEqual(parse_voice_phrase("ai off", 0.90), "ai_off")
        self.assertEqual(parse_voice_phrase("hinglish mode", 0.90), "wispr_lang:hinglish")
        self.assertEqual(parse_voice_phrase("mini mode", 0.90), "mini")

        root = get_app_root()
        web_html = (root / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn("cursor-arrow-svg", web_html)
        self.assertIn("mini-wispr-bar", web_html)
        self.assertIn("mini-caption-strip", web_html)
        ios_vc = (root / "mobile" / "ios" / "GestureFlowAI" / "ViewController.swift").read_text(encoding="utf-8")
        self.assertIn("LocalWebAppServer", ios_vc)
        kt_dir = root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai"
        self.assertTrue((kt_dir / "VirtualMouseCursorView.kt").is_file())
        self.assertTrue((kt_dir / "GestureFlowRuntime.kt").is_file())
        kt_voice = (kt_dir / "VoiceCommandManager.kt").read_text(encoding="utf-8")
        self.assertIn("model-hi", kt_voice)
        self.assertIn("model-en-in", kt_voice)

    def test_cross_platform_macos_mini_pip_and_mobile_web_parity(self) -> None:
        import ctypes
        from unittest.mock import MagicMock, patch
        from gestureflow_ai.gesture_mouse_control import GestureMouseController, _MacUser32Shim
        from gestureflow_ai.tray_and_voice import TrayVoiceController
        from gestureflow_ai.voice_dictation import type_text_at_cursor

        # 1. macOS mouse shim & controller parity (virtual screen, GetCursorPos, middle click, hotkeys)
        fake_mac = MagicMock()
        fake_mac.virtual_screen.return_value = (-100, 0, 1920, 1080)
        fake_mac.cursor_position.return_value = (420.4, 310.6)
        shim = _MacUser32Shim(fake_mac)
        self.assertEqual(shim.GetSystemMetrics(76), -100)
        self.assertEqual(shim.GetSystemMetrics(77), 0)
        self.assertEqual(shim.GetSystemMetrics(78), 1920)
        self.assertEqual(shim.GetSystemMetrics(79), 1080)

        class _Pt(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = _Pt()
        self.assertEqual(shim.GetCursorPos(ctypes.byref(pt)), 1)
        self.assertEqual((pt.x, pt.y), (420, 311))
        shim.mouse_event(0x0020, 0, 0, 0, 0)
        shim.mouse_event(0x0040, 0, 0, 0, 0)
        fake_mac.mouse_button.assert_any_call(down=True, middle=True)
        fake_mac.mouse_button.assert_any_call(down=False, middle=True)

        with (
            patch("gestureflow_ai.gesture_mouse_control.sys.platform", "darwin"),
            patch("gestureflow_ai.gesture_mouse_control.os.name", "posix"),
            patch("gestureflow_ai.gesture_mouse_control.ctypes_user32", return_value=shim),
        ):
            ctrl = GestureMouseController(MagicMock())
            self.assertTrue(ctrl.start())
            ctrl.trigger_middle_click()
            fake_mac.mouse_button.assert_any_call(down=True, middle=True)
            fake_mac.mouse_button.assert_any_call(down=False, middle=True)
            ctrl.stop()

        # 2. macOS voice controller & dictation typing parity
        tv = TrayVoiceController(enabled=True, enable_voice=True)
        with (
            patch("gestureflow_ai.tray_and_voice.sys.platform", "darwin"),
            patch.object(TrayVoiceController, "_resolve_vosk_model_dir", return_value="/tmp/vosk-model"),
            patch.object(TrayVoiceController, "_ensure_background_workers") as mock_workers,
        ):
            self.assertTrue(tv.start())
            self.assertTrue(tv._using_vosk)
            mock_workers.assert_called_once_with("/tmp/vosk-model")
            tv.stop()

        fake_sd = MagicMock()
        fake_sd.default.device = (0, 1)
        fake_sd.query_devices.return_value = [
            {"name": "MacBook Pro Microphone", "max_input_channels": 1, "default_samplerate": 48000, "hostapi": 2},
        ]
        with patch("gestureflow_ai.tray_and_voice.sys.platform", "darwin"):
            dev_idx, dev_rate = TrayVoiceController._select_vosk_input_device(fake_sd)
            self.assertEqual(dev_idx, 0)
            self.assertEqual(dev_rate, 48000)

        with (
            patch("gestureflow_ai.voice_dictation.sys.platform", "darwin"),
            patch("subprocess.run") as mock_sub_run,
        ):
            self.assertTrue(type_text_at_cursor("Hello macOS"))
            self.assertEqual(mock_sub_run.call_count, 2)
            self.assertEqual(mock_sub_run.call_args_list[0][0][0], ["pbcopy"])

        # 3. Desktop MiniVideoWindow live Caption + OpenWhispr bar parity
        import tkinter as tk
        from gestureflow_ai.ui.liquid_glass_window import MiniVideoWindow

        root_tk = tk.Tk()
        root_tk.withdraw()
        try:
            mini = MiniVideoWindow(
                root_tk,
                on_expand=lambda: None,
                on_toggle_camera=lambda: None,
                on_toggle_mouse=lambda _v: None,
                on_toggle_mirror=lambda _v: None,
                on_quit=lambda: None,
                on_toggle_wispr=lambda: None,
                on_cycle_wispr_lang=lambda: None,
            )
            mini.sync_status(
                cam_on=True,
                mouse_on=True,
                mirror_on=True,
                gesture_text="Picked: PINCH · Left click",
                wispr_open=True,
                wispr_lang="hi",
                wispr_text="नमस्ते",
            )
            self.assertEqual(mini.wispr_lang_button._text, "हिन्दी")
            self.assertEqual(mini.wispr_button._text, "Stop")
            self.assertEqual(mini.caption_label.cget("text"), "Picked: PINCH · Left click")
            self.assertEqual(mini.wispr_text_label.cget("text"), "नमस्ते")
            mini.destroy()
        finally:
            root_tk.destroy()

        # 4. Android & Web/iOS cross-platform feature parity contracts (scroll mode, dwell, remote bridge)
        root = get_app_root()
        kt_dir = root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai"
        kt_engine = (kt_dir / "GestureEngine.kt").read_text(encoding="utf-8")
        kt_main = (kt_dir / "MainActivity.kt").read_text(encoding="utf-8")
        kt_grab = (kt_dir / "LanAirGrabManager.kt").read_text(encoding="utf-8")
        self.assertIn("var scrollMode", kt_engine)
        self.assertIn("var dwellEnabled", kt_engine)
        self.assertIn("fun connectDesktopBridge", kt_grab)
        self.assertIn("fun sendBridgeLandmarks", kt_grab)
        self.assertIn("Palm Scroll Mode", kt_main)
        self.assertIn("Dwell Auto-Click", kt_main)
        self.assertIn("Connect Laptop Cursor Bridge", kt_main)
        self.assertIn("settingsGearDrawable", kt_main)
        self.assertIn("searchIconDrawable", kt_main)
        self.assertIn("startAllBtn", kt_main)
        self.assertIn("wisprMainBtn", kt_main)
        self.assertIn("fpsOptionBtn", kt_main)
        self.assertIn("camSwitchBtn", kt_main)
        self.assertIn("buildPrivacyTab", kt_main)
        kt_voice = (kt_dir / "VoiceCommandManager.kt").read_text(encoding="utf-8")
        self.assertIn("buildSettingsOverlay", kt_main)
        self.assertIn("wisprLangSearchEdit", kt_main)
        self.assertIn("renderWisprLanguageMenu", kt_main)
        self.assertIn("DEFAULT_WISPR_LANGUAGE", kt_voice)
        self.assertIn("WISPR_LANGUAGES", kt_voice)
        self.assertIn("searchLanguages", kt_voice)
        self.assertIn("targetFps", kt_engine)
        for desktop_g in (
            "POINTING",
            "THUMB TAP",
            "PINCH",
            "PEACE",
            "THREE FINGERS",
            "ROCK ON",
            "OPEN HAND",
            "CLOSED FIST",
            "APP SWITCH",
            "SHAKA",
            "OK SIGN",
            "THUMBS UP",
        ):
            self.assertIn(desktop_g, kt_engine)
        for removed_mobile_g in ("CALL_ME", "THUMBS_DOWN", '"FOUR"', '"INDEX_POINT"'):
            self.assertNotIn(removed_mobile_g, kt_engine)

        web_engine = (root / "web" / "js" / "gesture-engine.js").read_text(encoding="utf-8")
        self.assertNotIn("THUMBS DOWN", web_engine)
        web_html = (root / "web" / "index.html").read_text(encoding="utf-8")
        web_app = (root / "web" / "js" / "app.js").read_text(encoding="utf-8")
        web_css = (root / "web" / "css" / "style.css").read_text(encoding="utf-8")
        self.assertIn('this.scrollMode = "page"', web_engine)
        for elem_id in (
            "setting-ai-enabled",
            "setting-mouse-enabled",
            "setting-dwell-enabled",
            "setting-scroll-page",
            "btn-start-all",
            "fps-pill",
        ):
            self.assertIn(elem_id, web_html)
            self.assertIn(elem_id, web_app)
        self.assertIn("settings-gear-icon", web_html)
        self.assertIn("settings-quick-actions", web_html)
        self.assertIn("#btn-toggle-audio", web_css)

    def test_audit_glitch_fixes_across_macos_android_ios_web(self) -> None:
        import tempfile
        import tkinter as tk
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from gestureflow_ai import air_grab
        from gestureflow_ai.ui.water_effects import GestureCaptionOverlay

        # 1. macOS non-Win32 GestureCaptionOverlay renders image cleanly onto Tk Canvas
        root_tk = tk.Tk()
        root_tk.withdraw()
        try:
            with patch("gestureflow_ai.ui.water_effects.sys.platform", "darwin"):
                cap = GestureCaptionOverlay(root_tk)
                self.assertEqual(cap._native_hwnd, 0)
                self.assertIsNotNone(cap._canvas)
                cap.update_caption(
                    live_gesture="POINTING",
                    live_action="Move cursor",
                    picked_gesture="PINCH",
                    picked_action="Left click",
                    picked_fresh=True,
                    visible=True,
                )
                self.assertTrue(cap.visible)
                self.assertIsNotNone(getattr(cap, "_photo", None))
                cap.destroy()
        finally:
            root_tk.destroy()

        # 2. macOS Air-Grab foreground resolution (Finder file + page note)
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_file = Path(tmpdir) / "demo.pdf"
            sample_file.write_bytes(b"%PDF-1.4\n")
            with (
                patch("gestureflow_ai.air_grab.sys.platform", "darwin"),
                patch("gestureflow_ai.air_grab._mac_frontmost_info", return_value=("Finder", "Desktop")),
                patch("gestureflow_ai.air_grab._mac_finder_selected_file", return_value=sample_file),
            ):
                grabbed = air_grab.inspect_active_foreground_target()
                self.assertIsNotNone(grabbed)
                self.assertEqual(grabbed.path, sample_file)
                self.assertEqual(grabbed.source_kind, "explorer")

            with (
                patch("gestureflow_ai.air_grab.sys.platform", "darwin"),
                patch("gestureflow_ai.air_grab._mac_frontmost_info", return_value=("Safari", "Project Report")),
                patch("gestureflow_ai.air_grab._mac_clipboard_text", return_value="https://example.com/guide"),
                patch("subprocess.run", return_value=SimpleNamespace(returncode=0)) as mock_run,
            ):
                note = air_grab.inspect_active_foreground_target(outbox_dir=Path(tmpdir))
                self.assertIsNotNone(note)
                self.assertEqual(note.source_kind, "page_note")
                self.assertTrue(air_grab.dismiss_foreground_window(1))
                self.assertEqual(mock_run.call_count, 1)

        # 3. Android & Web/iOS regression guards
        root = get_app_root()
        kt_dir = root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai"
        kt_voice = (kt_dir / "VoiceCommandManager.kt").read_text(encoding="utf-8")
        kt_bg = (kt_dir / "BackgroundCursorService.kt").read_text(encoding="utf-8")
        kt_acc = (kt_dir / "GestureFlowAccessibilityService.kt").read_text(encoding="utf-8")
        manifest = (root / "mobile" / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("parseVoicePhrase(ptxt, 1.0f, 0.1f) != null", kt_voice)
        self.assertIn("MainActivity.isForegroundActive", kt_voice)
        self.assertIn("RECOGNIZE_SPEECH", manifest)
        self.assertIn("isShowingHintText", kt_acc)
        self.assertIn('"expand"', kt_bg)
        self.assertIn('"wispr_open"', kt_bg)

        web_tracker = (root / "web" / "js" / "hand-tracker.js").read_text(encoding="utf-8")
        self.assertIn("resolveMediaPipeBaseUrl", web_tracker)
        self.assertIn("./mediapipe/hands", web_tracker)

    def test_vansh_chaudhary_team_and_cbse_expo_meerut_credits(self) -> None:
        from gestureflow_ai.voice_dictation import clean_dictation_transcript

        root = get_app_root()
        for rel in (
            "CONTRIBUTORS.md",
            "README.md",
            "EXHIBITION_PROJECT.md",
            "GUIDE.md",
            "web/index.html",
            "gestureflow_ai/ui/liquid_glass_window.py",
            "mobile/android/app/src/main/java/com/gestureflow/ai/MainActivity.kt",
        ):
            txt = (root / rel).read_text(encoding="utf-8")
            self.assertIn("Vansh Chaudhary", txt, msg=rel)
            self.assertIn("VANSH-MONSTER", txt, msg=rel)
            self.assertIn("CBSE Expo, Meerut", txt, msg=rel)

        cleaned_vc, _ = clean_dictation_transcript(
            "once chaudhary and drove them built gestureflow ai",
            apply_grammar=True,
            language_mode="en",
        )
        self.assertIn("Vansh Chaudhary", cleaned_vc)
        self.assertIn("Dhruv Gautam", cleaned_vc)

    def test_all_101_wispr_languages_search_icon_palm_anchor_and_privacy_terms(self) -> None:
        import re
        from gestureflow_ai.voice_dictation import DEFAULT_WISPR_LANGUAGE, WISPR_LANGUAGE_MODES

        self.assertEqual(DEFAULT_WISPR_LANGUAGE, "en")
        self.assertEqual(len(WISPR_LANGUAGE_MODES), 101)
        try:
            import faster_whisper.tokenizer as fw_tok

            for code in fw_tok._LANGUAGE_CODES:
                self.assertIn(code, WISPR_LANGUAGE_MODES)
        except Exception:
            pass

        app_root = get_app_root()

        # Desktop search icon + Privacy & Terms tab fits cleanly inside 1320x700 sidebar
        root = tk.Tk()
        root.geometry("1320x700+20+20")
        configure_glass_style(root)
        win = LiquidGlassWindow(root)
        try:
            win.pack(fill="both", expand=True)
            root.update()
            self.assertEqual(win._active_info_tab, "wispr")
            self.assertIn("wispr", win._tab_frames)
            self.assertIsNotNone(getattr(win, "power_all_button", None))
            self.assertIsNotNone(getattr(win, "settings_button", None))
            self.assertIsNotNone(getattr(win, "_wispr_search_icon", None))
            self.assertIn("privacy", win._tab_frames)
            for tkey in ("wispr", "privacy"):
                win._select_info_tab(tkey)
                root.update()
                self.assertEqual(win._active_info_tab, tkey)
                self.assertLessEqual(
                    win._hand_card.body.winfo_reqheight(),
                    win._hand_card.winfo_height() - 10,
                )
            privacy_text = "\n".join(
                child.cget("text")
                for child in win._tab_frames["privacy"].winfo_children()
                if hasattr(child, "cget") and "text" in child.keys()
            )
            self.assertIn("Offline", privacy_text)
            self.assertIn("Zero Data Sharing", privacy_text)
            self.assertIn("No Face Recording", privacy_text)
        finally:
            win._on_close()

        # Android parity: 101 languages, search icon, thumbOnShaft, palm center tracer, Privacy & Terms tab
        kt_dir = app_root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai"
        kt_voice = (kt_dir / "VoiceCommandManager.kt").read_text(encoding="utf-8")
        kt_codes = re.findall(r'WisprLanguageOption\("([^"]+)"', kt_voice)
        self.assertEqual(len(kt_codes), 101)
        self.assertEqual(set(kt_codes), set(WISPR_LANGUAGE_MODES.keys()))

        kt_theme = (kt_dir / "MonochromeTheme.kt").read_text(encoding="utf-8")
        kt_overlay = (kt_dir / "CameraOverlayView.kt").read_text(encoding="utf-8")
        kt_engine = (kt_dir / "GestureEngine.kt").read_text(encoding="utf-8")
        kt_main = (kt_dir / "MainActivity.kt").read_text(encoding="utf-8")
        self.assertIn("fun searchIconDrawable", kt_theme)
        self.assertIn("palmTracerRingPaint", kt_overlay)
        self.assertIn("thumbOnShaft", kt_engine)
        self.assertIn("Privacy & Terms", kt_main)
        self.assertIn("No Face Recording or Tracking", kt_main)

        # Web/iOS parity: 101 languages, SVG search icon, pinch deadzone lock, Privacy & Terms section
        web_voice = (app_root / "web" / "js" / "voice-commands.js").read_text(encoding="utf-8")
        js_codes = re.findall(r'\{\s*code:\s*"([^"]+)"', web_voice)
        self.assertEqual(len(js_codes), 101)
        self.assertEqual(set(js_codes), set(WISPR_LANGUAGE_MODES.keys()))

        web_cursor = (app_root / "web" / "js" / "virtual-cursor.js").read_text(encoding="utf-8")
        web_html = (app_root / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn("pinchDragUnlocked", web_cursor)
        self.assertIn("wispr-search-icon", web_html)
        self.assertIn("privacy-terms-card", web_html)
        self.assertIn("btn-settings-fps", web_html)
        self.assertIn("btn-settings-privacy", web_html)

    def test_enhanced_12_gesture_model_voice_hardening_and_multi_control_ui(self) -> None:
        import numpy as np
        from gestureflow_ai.hand_gesture_advanced import SUPPORTED_GESTURES
        from gestureflow_ai.pose_classifier import (
            FEATURE_DIM,
            POSE_LABELS,
            _load_weights,
            extract_pose_features,
            predict_trained_pose,
        )
        from gestureflow_ai.tray_and_voice import (
            TrayVoiceController,
            build_powershell_host_script,
            build_vosk_command_grammar,
        )
        from scripts.train_gesture_classifier import _synth_hand

        # 1. All 12 gestures supported end-to-end in tracker & 36-feature 3-layer neural classifier
        self.assertEqual(FEATURE_DIM, 36)
        self.assertEqual(len(POSE_LABELS), 12)
        for g in ("THUMB TAP", "APP SWITCH", "POINTING", "PINCH", "OPEN HAND", "CLOSED FIST"):
            self.assertIn(g, POSE_LABELS)
            self.assertIn(g, SUPPORTED_GESTURES)

        _load_weights.cache_clear()
        rng = np.random.default_rng(1234)
        for label in POSE_LABELS:
            hits = 0
            for _ in range(10):
                img, world = _synth_hand(label, rng)
                feats = extract_pose_features(img, world)
                self.assertIsNotNone(feats)
                self.assertEqual(len(feats), 36)
                pred, conf = predict_trained_pose(img, world, min_confidence=0.60)
                if pred == label and conf >= 0.60:
                    hits += 1
            self.assertGreaterEqual(hits, 9, f"Low neural accuracy for {label}: {hits}/10")

        # 2. Voice anti-false-minimize + full control recognition across Desktop/Android/Web
        for noisy in (
            "i need a mini break today",
            "going to sleep now goodnight",
            "look at that dark shadow",
            "the door is pretty close to the wall",
        ):
            self.assertIsNone(parse_voice_phrase(noisy, 0.95), f"Unexpected match on: {noisy}")

        self.assertEqual(parse_voice_phrase("start ai", 0.88), "ai_on")
        self.assertEqual(parse_voice_phrase("stop ai", 0.88), "ai_off")
        self.assertEqual(parse_voice_phrase("start mouse", 0.88), "mouse_on")
        self.assertEqual(parse_voice_phrase("stop mouse", 0.88), "mouse_off")
        self.assertEqual(parse_voice_phrase("start all", 0.88), "start_all")
        self.assertEqual(parse_voice_phrase("stop all", 0.88), "stop_all")
        self.assertEqual(parse_voice_phrase("open privacy", 0.88), "tab_privacy")
        self.assertEqual(parse_voice_phrase("mini view", 0.90), "mini")
        self.assertEqual(parse_voice_phrase("shadow sleep", 0.90), "hide")

        grammar = set(build_vosk_command_grammar())
        for expected in ("start ai", "stop ai", "start all", "stop all", "open privacy"):
            self.assertIn(expected, grammar)
        for trap in ("shadow", "sleep", "mini", "minimize"):
            self.assertNotIn(trap, grammar)

        ctrl = TrayVoiceController(enabled=False)
        self.assertGreaterEqual(ctrl.min_confidence, 0.50)
        sapi_script = build_powershell_host_script(enable_voice=True, enable_sapi_engine=True)
        self.assertNotIn("Add_SpeechRecognitionRejected", sapi_script)
        self.assertIn('"CFGConfidenceRejectionThreshold", 52', sapi_script)

        # 3. Desktop multi-control + live voice badge + Web/Android Quick Dock parity
        root = tk.Tk()
        root.geometry("1320x700+20+20")
        configure_glass_style(root)
        win = LiquidGlassWindow(root)
        try:
            win.pack(fill="both", expand=True)
            root.update()
            self.assertTrue(hasattr(win, "voice_status_label"))
            with patch.object(win, "_toggle_camera") as mock_cam, patch.object(win, "_set_detector") as mock_ai:
                with patch.object(win.camera, "snapshot", return_value=SimpleNamespace(state="off")):
                    win._set_all_power(True)
                    mock_cam.assert_called_once()
                    mock_ai.assert_called_once()
            for tkey in ("wispr", "tune", "gestures", "specs", "privacy"):
                win._select_info_tab(tkey)
                root.update()
                self.assertLessEqual(
                    win._hand_card.body.winfo_reqheight(),
                    win._hand_card.winfo_height() - 10,
                )
        finally:
            win._on_close()

        app_root = get_app_root()
        web_html = (app_root / "web" / "index.html").read_text(encoding="utf-8")
        for dock_id in ("quick-dock", "btn-dock-start-all", "btn-dock-cam", "btn-dock-ai", "btn-dock-mouse", "btn-dock-fps", "btn-dock-wispr", "btn-dock-settings"):
            self.assertIn(dock_id, web_html)
        kt_main = (app_root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai" / "MainActivity.kt").read_text(encoding="utf-8")
        for kt_sym in ("quickCamPill", "quickAiPill", "quickMousePill", "quickFpsPill", "headerVoiceChip", "v2.0.41"):
            self.assertIn(kt_sym, kt_main)

        from gestureflow_ai import __version__ as pkg_version

        self.assertEqual(pkg_version, "2.0.41")
        gradle_text = (app_root / "mobile" / "android" / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn("minSdk = 24", gradle_text)
        self.assertIn("versionCode = 41", gradle_text)
        self.assertIn('versionName = "2.0.41"', gradle_text)
        self.assertIn("enableV1Signing = true", gradle_text)
        self.assertIn("enableV3Signing = true", gradle_text)
        self.assertIn('abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86")', gradle_text)
        self.assertIn("useLegacyPackaging = true", gradle_text)
        self.assertTrue((app_root / "mobile" / "android" / "keystore" / "gestureflow-community.p12").is_file())
        proguard_text = (app_root / "mobile" / "android" / "app" / "proguard-rules.pro").read_text(encoding="utf-8")
        self.assertIn("com.google.common.flogger", proguard_text)
        voice_kt = (app_root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai" / "VoiceCommandManager.kt").read_text(encoding="utf-8")
        self.assertIn("lastCmdResetAt", voice_kt)
        self.assertIn("zeroReads", voice_kt)
        tray_voice_py = (app_root / "gestureflow_ai" / "tray_and_voice.py").read_text(encoding="utf-8")
        self.assertIn("last_callback_at", tray_voice_py)
        self.assertIn("last_cmd_reset_at", tray_voice_py)
        workflow_text = (app_root / ".github" / "workflows" / "build-releases.yml").read_text(encoding="utf-8")
        self.assertIn(":app:bundleRelease", workflow_text)
        self.assertIn("GestureFlowAI-Android-PlayStore.aab", workflow_text)
        ios_plist = (app_root / "mobile" / "ios" / "GestureFlowAI" / "Info.plist").read_text(encoding="utf-8")
        self.assertIn("<string>2.0.41</string>", ios_plist)
        self.assertIn("<string>41</string>", ios_plist)
        ios_vc = (app_root / "mobile" / "ios" / "GestureFlowAI" / "ViewController.swift").read_text(encoding="utf-8")
        self.assertIn("confidence: avgConf", ios_vc)
        self.assertIn("v2.0.41", web_html)

    def test_camera_os_import_and_full_voice_phrase_coverage(self) -> None:
        import numpy as np
        from gestureflow_ai import app_installer
        from gestureflow_ai.camera.capture import CameraCapture
        from gestureflow_ai.tray_and_voice import (
            ALL_VOICE_PHRASES,
            build_vosk_command_grammar,
        )
        from gestureflow_ai.ui import _hand_overlays_func

        # 1. CameraCapture.find_available_indices & _open_camera must not raise NameError (missing os import)
        fake_frame = np.zeros((240, 320, 3), dtype=np.uint8)

        class _FakeCap:
            def __init__(self, idx, backend=None):
                self.idx = idx
                self.released = False

            def isOpened(self):
                return self.idx == 0

            def set(self, prop, val):
                return True

            def read(self):
                return (self.idx == 0), (fake_frame if self.idx == 0 else None)

            def release(self):
                self.released = True

        with patch("gestureflow_ai.camera.capture.cv2.VideoCapture", side_effect=_FakeCap):
            self.assertEqual(CameraCapture.find_available_indices(max_index=2), (0,))
            cap = CameraCapture(camera_index=0)
            opened = cap._open_camera(0)
            self.assertIsNotNone(opened)
            opened.release()

        # 2. Missing-import guards
        self.assertTrue(hasattr(app_installer, "get_resource_path"))
        _hand_overlays_func._enable_windows_dpi()

        # 3. Every phrase in ALL_VOICE_PHRASES and build_vosk_command_grammar must parse cleanly
        for phrase in ALL_VOICE_PHRASES:
            self.assertIsNotNone(
                parse_voice_phrase(phrase, confidence=1.0, min_confidence=0.38),
                f"ALL_VOICE_PHRASES entry returned None: {phrase!r}",
            )
        for phrase in build_vosk_command_grammar():
            if phrase == "[unk]":
                continue
            self.assertIsNotNone(
                parse_voice_phrase(phrase, confidence=1.0, min_confidence=0.38),
                f"Vosk grammar entry returned None: {phrase!r}",
            )

        # 4. Natural voice controls that previously failed
        expected = {
            "voice on": "voice_on",
            "voice off": "voice_off",
            "turn on voice": "voice_on",
            "turn off voice": "voice_off",
            "mute": "voice_off",
            "unmute": "voice_on",
            "pause ai": "ai_off",
            "resume ai": "ai_on",
            "mirror on": "mirror_on",
            "mirror off": "mirror_off",
            "toggle mirror": "mirror_toggle",
            "normal screen": "fullscreen_off",
            "hinglish": "wispr_lang:hinglish",
            "go mini": "mini",
            "open mini": "mini",
            "switch to english": "wispr_lang:en",
            "switch to hindi": "wispr_lang:hi",
        }
        for spoken, want in expected.items():
            self.assertEqual(parse_voice_phrase(spoken, confidence=0.95), want, spoken)

    def test_listener_rename_trailing_check_and_name_autocorrect(self) -> None:
        from gestureflow_ai.voice_dictation import (
            clean_dictation_transcript,
            has_close_wispr_suffix,
        )

        # Open / Close Listener voice commands
        self.assertEqual(parse_voice_phrase("open listener", 0.92), "wispr_open")
        self.assertEqual(parse_voice_phrase("listener open", 0.92), "wispr_open")
        self.assertEqual(parse_voice_phrase("close listener", 0.92), "wispr_close")
        self.assertEqual(parse_voice_phrase("stop listener", 0.92), "wispr_close")
        self.assertEqual(parse_voice_phrase("open listener hindi", 0.92), "wispr_open:hi")

        # Trailing 'check' closes dictation; mid-sentence 'check' does NOT
        self.assertTrue(has_close_wispr_suffix("hello world check"))
        self.assertTrue(has_close_wispr_suffix("meet tanmay check."))
        self.assertFalse(has_close_wispr_suffix("let me check my email"))

        # Autocorrect for popular names, tech terms, stutters & fillers
        cleaned, stopped = clean_dictation_transcript(
            "open listener um kaimnati and tanmay bhatt played the the game on blue stacks check",
            apply_grammar=True,
            language_mode="en",
        )
        self.assertTrue(stopped)
        self.assertEqual(cleaned, "CarryMinati and Tanmay Bhat played the game on BlueStacks")

    def test_gestra_assistant_rebrand_preserves_parent_and_credits(self) -> None:
        from gestureflow_ai import (
            ASSISTANT_FULL_NAME,
            ASSISTANT_INTRO,
            ASSISTANT_NAME,
            ASSISTANT_TAGLINE,
        )

        self.assertEqual(ASSISTANT_NAME, "GESTRA")
        self.assertEqual(
            ASSISTANT_FULL_NAME,
            "Gesture-Enabled System for Tracking, Recognition and Automation",
        )
        self.assertEqual(ASSISTANT_TAGLINE, "Beyond Touch. Beyond Voice.")
        self.assertIn("GESTRA", ASSISTANT_INTRO)

        app_root = get_app_root()
        for rel in (
            "README.md",
            "GUIDE.md",
            "CONTRIBUTORS.md",
            "web/README.md",
            "web/index.html",
            "mobile/android/app/src/main/java/com/gestureflow/ai/MainActivity.kt",
        ):
            txt = (app_root / rel).read_text(encoding="utf-8")
            self.assertIn("GestureFlow AI", txt, msg=rel)
            self.assertIn("GESTRA", txt, msg=rel)
            self.assertIn("Beyond Touch. Beyond Voice.", txt, msg=rel)


if __name__ == "__main__":
    unittest.main()
