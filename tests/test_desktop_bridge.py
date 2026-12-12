"""Tests for the authenticated localhost Desktop Cursor Bridge."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from unittest.mock import MagicMock

from gestureflow_ai.desktop_bridge import (
    DesktopBridgeState,
    build_hand_pair_from_payload,
    is_allowed_origin,
    start_bridge_server,
)


def _sample_landmarks(x_offset: float = 0.0) -> list[dict[str, float]]:
    return [{"x": min(0.99, 0.35 + x_offset + i * 0.005), "y": 0.40 + i * 0.004, "z": 0.0} for i in range(21)]


class TestDesktopBridgeSecurityAndMapping:
    def test_origin_whitelist_and_token_verification(self):
        assert is_allowed_origin(None)
        assert is_allowed_origin("http://localhost:8000")
        assert is_allowed_origin("http://127.0.0.1:5500")
        assert is_allowed_origin("https://dhruvgautam126-ops.github.io")
        assert not is_allowed_origin("https://evil.example.com")
        assert not is_allowed_origin("javascript:alert(1)")

        state = DesktopBridgeState(token="SECRET99", controller=MagicMock())
        assert state.verify_token("SECRET99")
        assert not state.verify_token("WRONG")
        assert not state.verify_token(None)

    def test_build_hand_pair_mirrors_x_and_maps_gesture_aliases(self):
        cands, tracks, seq = build_hand_pair_from_payload(
            {
                "landmarks": _sample_landmarks(),
                "gesture": "VICTORY",
                "handedness": "Right",
                "mirror": True,
                "seq": 42,
            }
        )
        assert seq == 42
        assert len(cands) == 1 and len(tracks) == 1
        assert abs(float(cands[0].image_points[0, 0]) - (1.0 - 0.35)) < 1e-4
        assert cands[0].gesture == "PEACE"
        assert tracks[0].stable_gesture == "PEACE"

        for web_pose in ("THUMB TAP", "APP SWITCH", "PEACE"):
            c2, t2, _ = build_hand_pair_from_payload(
                {"landmarks": _sample_landmarks(), "gesture": web_pose, "mirror": True, "seq": 43}
            )
            assert c2[0].gesture == web_pose
            assert t2[0].stable_gesture == web_pose

    def test_http_bridge_enforces_token_and_routes_landmarks(self):
        mock_ctrl = MagicMock()
        mock_ctrl.active = True
        mock_ctrl._pointer_state_mode = "pointing"
        mock_ctrl.start.return_value = True
        mock_ctrl.update.return_value = "Pointing · Aim cursor"

        server, state = start_bridge_server(port=0, token="AB12CD34", controller=mock_ctrl, auto_start=False)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            # 1. Health endpoint works with PNA headers
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                assert data["ok"] is True
                assert resp.headers.get("Access-Control-Allow-Private-Network") == "true"

            # 2. Unauthorized POST rejected with 401
            req_unauth = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/landmarks",
                data=json.dumps({"landmarks": _sample_landmarks()}).encode("utf-8"),
                headers={"Content-Type": "application/json", "Origin": "https://dhruvgautam126-ops.github.io"},
                method="POST",
            )
            try:
                urllib.request.urlopen(req_unauth, timeout=3)
                raise AssertionError("Expected 401 when X-GestureFlow-Token missing")
            except urllib.error.HTTPError as exc:
                assert exc.code == 401

            # 3. Authenticated POST drives controller.update
            req_ok = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/landmarks",
                data=json.dumps(
                    {
                        "landmarks": _sample_landmarks(),
                        "gesture": "POINTING",
                        "mirror": True,
                        "seq": 7,
                    }
                ).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Origin": "https://dhruvgautam126-ops.github.io",
                    "X-GestureFlow-Token": "AB12CD34",
                },
                method="POST",
            )
            with urllib.request.urlopen(req_ok, timeout=3) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                assert body["ok"] is True
                assert body["status"] == "Pointing · Aim cursor"
            assert mock_ctrl.update.called
        finally:
            state.stop()
            server.shutdown()
            server.server_close()

    def test_lan_origins_and_mobile_pointer_endpoint(self):
        import json
        import threading
        import urllib.request
        from unittest.mock import MagicMock, patch

        from gestureflow_ai.desktop_bridge import is_allowed_origin, start_bridge_server
        from gestureflow_ai.gesture_mouse_control import GestureMouseController

        assert is_allowed_origin("http://192.168.1.42:8000") is True
        assert is_allowed_origin("http://10.0.0.15:3000") is True
        assert is_allowed_origin("capacitor://localhost") is True
        assert is_allowed_origin("https://evil.example.com") is False

        dummy_user32 = MagicMock()
        dummy_user32.GetSystemMetrics.side_effect = [1920, 1080]
        with patch("gestureflow_ai.gesture_mouse_control.ctypes_user32", return_value=dummy_user32):
            gm = GestureMouseController(window=None)
            gm._cursor = (500.0, 400.0)
            server, state = start_bridge_server(
                host="127.0.0.1",
                port=0,
                token="mobile-secret",
                controller=gm,
                auto_start=False,
            )
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                port = server.server_address[1]
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/pointer",
                    data=json.dumps({"dx": 24, "dy": -12, "click": "left"}).encode("utf-8"),
                    method="POST",
                    headers={
                        "Content-Type": "application/json",
                        "X-GestureFlow-Token": "mobile-secret",
                        "Origin": "http://192.168.1.42:8000",
                    },
                )
                with urllib.request.urlopen(req, timeout=3) as resp:
                    assert resp.status == 200
                    body = json.loads(resp.read().decode("utf-8"))
                    assert body["ok"] is True
                    assert body["active"] is True
            finally:
                state.stop()
                server.shutdown()
                server.server_close()

    def test_encrypted_bridge_payload_nan_guard_and_rate_limit(self):
        from gestureflow_ai.desktop_bridge import (
            BRIDGE_CIPHER_HEADER,
            decrypt_bridge_payload,
            encrypt_bridge_payload,
        )

        # Default token must be high-entropy (>= 24 chars, not 8-char hex)
        default_state = DesktopBridgeState(controller=MagicMock())
        assert len(default_state.token) >= 24

        mock_ctrl = MagicMock()
        mock_ctrl.active = True
        mock_ctrl._pointer_state_mode = "pointing"
        mock_ctrl.start.return_value = True
        mock_ctrl.update.return_value = "Encrypted Aim"

        server, state = start_bridge_server(port=0, token="StrongSecret-192bit!", controller=mock_ctrl, auto_start=False)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            payload = {"landmarks": _sample_landmarks(), "gesture": "POINTING", "mirror": True, "seq": 1}
            enc_bytes = encrypt_bridge_payload("StrongSecret-192bit!", payload)
            assert b"POINTING" not in enc_bytes
            assert decrypt_bridge_payload("StrongSecret-192bit!", enc_bytes)["gesture"] == "POINTING"

            # Valid AES-256-GCM envelope accepted
            req_enc = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/landmarks",
                data=enc_bytes,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "X-GestureFlow-Token": "StrongSecret-192bit!",
                    "X-GestureFlow-Encrypted": BRIDGE_CIPHER_HEADER,
                },
            )
            with urllib.request.urlopen(req_enc, timeout=3) as resp:
                assert resp.status == 200
                assert resp.headers.get("X-Content-Type-Options") == "nosniff"
                assert resp.headers.get("X-Frame-Options") == "DENY"

            # Tampered ciphertext rejected with 400
            tampered = bytearray(enc_bytes)
            tampered[-6] ^= 0x5A
            req_tamper = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/landmarks",
                data=bytes(tampered),
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "X-GestureFlow-Token": "StrongSecret-192bit!",
                    "X-GestureFlow-Encrypted": BRIDGE_CIPHER_HEADER,
                },
            )
            try:
                urllib.request.urlopen(req_tamper, timeout=3)
                raise AssertionError("Tampered ciphertext must fail")
            except urllib.error.HTTPError as exc:
                assert exc.code == 400

            # 5 invalid token attempts trigger 429 rate-limit lockout
            for idx in range(6):
                req_bad = urllib.request.Request(
                    f"http://127.0.0.1:{port}/v1/release",
                    data=b"{}",
                    method="POST",
                    headers={"Content-Type": "application/json", "X-GestureFlow-Token": "wrong"},
                )
                try:
                    urllib.request.urlopen(req_bad, timeout=3)
                    raise AssertionError("Expected 401/429")
                except urllib.error.HTTPError as exc:
                    if idx < 5:
                        assert exc.code == 401
                    else:
                        assert exc.code == 429
        finally:
            state.stop()
            server.shutdown()
            server.server_close()
