"""Authenticated localhost-only bridge driving full OS cursor control from the web tracker."""

from __future__ import annotations

import argparse
import base64
import ctypes
import functools
import hashlib
import hmac
import ipaddress
import json
import math
import os
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from gestureflow_ai.gesture_mouse_control import GestureMouseController, ctypes_user32
from gestureflow_ai.hand_gesture_advanced import _HandCandidate, _HandTrack

DEFAULT_BRIDGE_HOST = "127.0.0.1"
DEFAULT_BRIDGE_PORT = 8765
BRIDGE_CIPHER_HEADER = "aes-256-gcm-v1"
_BRIDGE_AAD = b"gestureflow-bridge-v1"
_MAX_AUTH_FAILURES = 5
_AUTH_LOCKOUT_SECONDS = 30.0
ALLOWED_ORIGIN_HOSTS = frozenset({"localhost", "127.0.0.1", "dhruvgautam126-ops.github.io"})
ALLOWED_APP_SCHEMES = frozenset({"http", "https", "capacitor", "ionic"})


@functools.lru_cache(maxsize=8)
def _derive_bridge_aes_key(token: str) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        token.encode("utf-8"),
        b"GestureFlowBridge-Salt-v1",
        200_000,
        dklen=32,
    )


def encrypt_bridge_payload(token: str, payload: dict[str, Any]) -> bytes:
    """Encrypt a bridge JSON payload using AES-256-GCM bound to the session token."""
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    nonce = os.urandom(12)
    ct = AESGCM(_derive_bridge_aes_key(token)).encrypt(nonce, raw, _BRIDGE_AAD)
    return json.dumps(
        {
            "v": 1,
            "alg": BRIDGE_CIPHER_HEADER,
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ct": base64.b64encode(ct).decode("ascii"),
        },
        separators=(",", ":"),
    ).encode("utf-8")


def decrypt_bridge_payload(token: str, raw_envelope: bytes) -> dict[str, Any]:
    """Verify and decrypt an AES-256-GCM bridge envelope."""
    env = json.loads(raw_envelope.decode("utf-8"))
    if not isinstance(env, dict) or env.get("alg") != BRIDGE_CIPHER_HEADER:
        raise ValueError("Unsupported bridge encryption envelope")
    nonce = base64.b64decode(str(env["nonce"]), validate=True)
    ct = base64.b64decode(str(env["ct"]), validate=True)
    if len(nonce) != 12:
        raise ValueError("Invalid nonce length")
    plaintext = AESGCM(_derive_bridge_aes_key(token)).decrypt(nonce, ct, _BRIDGE_AAD)
    parsed = json.loads(plaintext.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError("Decrypted payload must be a JSON object")
    return parsed

_GESTURE_ALIASES = {
    "VICTORY": "PEACE",
    "I LOVE YOU": "SHAKA",
}


def is_allowed_origin(origin: str | None) -> bool:
    """Allow requests only from localhost, trusted GitHub Pages, mobile shell, or LAN IP."""
    if not origin:
        return True
    try:
        parsed = urlparse(origin.strip())
    except ValueError:
        return False
    if parsed.scheme not in ALLOWED_APP_SCHEMES:
        return False
    hostname = (parsed.hostname or "").lower()
    if hostname in ALLOWED_ORIGIN_HOSTS:
        return True
    if parsed.scheme in {"capacitor", "ionic"} and hostname in {"", "localhost"}:
        return True
    try:
        ip_obj = ipaddress.ip_address(hostname)
        return bool(ip_obj.is_private or ip_obj.is_loopback)
    except ValueError:
        return False


def _local_lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 80))
        ip = str(sock.getsockname()[0])
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()
    return "127.0.0.1"


def build_hand_pair_from_payload(payload: dict[str, Any]) -> tuple[list[_HandCandidate], list[_HandTrack], int | None]:
    """Convert browser MediaPipe 21-landmark payload into desktop controller inputs."""
    raw_lm = payload.get("landmarks")
    if not isinstance(raw_lm, list) or len(raw_lm) < 21:
        return [], [], payload.get("seq")

    mirror = bool(payload.get("mirror", True))
    pts = np.zeros((21, 3), dtype=np.float32)
    for idx in range(21):
        pt = raw_lm[idx]
        x = float(pt.get("x", 0.0))
        y = float(pt.get("y", 0.0))
        z = float(pt.get("z", 0.0))
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            raise ValueError("Non-finite landmark coordinate rejected")
        if mirror:
            x = 1.0 - x
        pts[idx] = (max(-0.5, min(1.5, x)), max(-0.5, min(1.5, y)), max(-2.0, min(2.0, z)))

    raw_world = payload.get("worldLandmarks")
    if isinstance(raw_world, list) and len(raw_world) >= 21:
        world = np.zeros((21, 3), dtype=np.float32)
        for idx in range(21):
            wpt = raw_world[idx]
            wx = float(wpt.get("x", 0.0))
            wy = float(wpt.get("y", 0.0))
            wz = float(wpt.get("z", 0.0))
            if not (math.isfinite(wx) and math.isfinite(wy) and math.isfinite(wz)):
                raise ValueError("Non-finite world landmark coordinate rejected")
            world[idx] = (-wx if mirror else wx, wy, wz)
    else:
        # Synthesize aspect-consistent pseudo-world coordinates around wrist for pinch scaling.
        world = (pts - pts[0:1]) * np.array([0.64, 0.48, 0.48], dtype=np.float32)

    raw_gesture = str(payload.get("gesture", "UNKNOWN") or "UNKNOWN").upper().replace("_", " ").strip()
    gesture = _GESTURE_ALIASES.get(raw_gesture, raw_gesture)
    handedness = str(payload.get("handedness", "Right") or "Right").upper()

    xs = pts[:, 0] * 640.0
    ys = pts[:, 1] * 480.0
    bbox = (int(np.min(xs)), int(np.min(ys)), int(np.max(xs)), int(np.max(ys)))
    sig = np.zeros(8, dtype=np.float32)

    cand = _HandCandidate(
        image_points=pts,
        world_points=world,
        landmark_signature=sig,
        bbox=bbox,
        wrist=pts[0, :2].copy(),
        handedness=handedness,
        handedness_score=0.95,
        quality=0.95,
        gesture=gesture,
    )
    track = _HandTrack(
        track_id=1,
        bbox=bbox,
        wrist=pts[0, :2].copy(),
        velocity=np.zeros(2, dtype=np.float32),
        landmark_signature=sig.copy(),
        handedness=handedness,
        handedness_score=0.95,
        stable_gesture=gesture,
        smoothed_image_points=pts,
        smoothed_world_points=world,
    )
    seq = payload.get("seq")
    return [cand], [track], int(seq) if isinstance(seq, int) else None


class DesktopBridgeState:
    """Thread-safe holder coordinating web landmark updates and 60 Hz pointer glide."""

    def __init__(self, token: str | None = None, controller: GestureMouseController | None = None) -> None:
        self.token = token or secrets.token_urlsafe(24)
        self.controller = controller or GestureMouseController(window=None, protected_widgets=())
        self.lock = threading.Lock()
        self._auth_failures: dict[str, list[float]] = {}
        self.last_status = "Waiting for browser hand landmarks..."
        self.last_update_at = 0.0
        self._stop_event = threading.Event()
        self._glide_thread: threading.Thread | None = None

    def start(self) -> bool:
        with self.lock:
            started = self.controller.start()
        if started and self._glide_thread is None:
            self._stop_event.clear()
            self._glide_thread = threading.Thread(target=self._glide_loop, daemon=True)
            self._glide_thread.start()
        return started

    def stop(self) -> None:
        self._stop_event.set()
        with self.lock:
            self.controller.stop()

    def verify_token(self, provided: str | None) -> bool:
        if not provided:
            return False
        return hmac.compare_digest(self.token.encode("utf-8"), str(provided).strip().encode("utf-8"))

    def is_rate_limited(self, client_ip: str) -> bool:
        now = time.monotonic()
        with self.lock:
            recent = [t for t in self._auth_failures.get(client_ip, []) if now - t < _AUTH_LOCKOUT_SECONDS]
            if recent:
                self._auth_failures[client_ip] = recent
            else:
                self._auth_failures.pop(client_ip, None)
            return len(recent) >= _MAX_AUTH_FAILURES

    def record_auth_result(self, client_ip: str, ok: bool) -> None:
        now = time.monotonic()
        with self.lock:
            if ok:
                self._auth_failures.pop(client_ip, None)
            else:
                recent = [t for t in self._auth_failures.get(client_ip, []) if now - t < _AUTH_LOCKOUT_SECONDS]
                recent.append(now)
                self._auth_failures[client_ip] = recent

    def process_landmarks(self, payload: dict[str, Any]) -> dict[str, Any]:
        cands, tracks, seq = build_hand_pair_from_payload(payload)
        with self.lock:
            if not self.controller.active:
                self.controller.start()
            tuning = payload.get("tuning")
            if isinstance(tuning, dict):
                self.controller.set_tuning(
                    cursor_gain=tuning.get("cursor_gain"),
                    cursor_smoothing=tuning.get("cursor_smoothing"),
                    scroll_speed=tuning.get("scroll_speed"),
                    scroll_mode=tuning.get("scroll_mode"),
                )
            self.last_status = self.controller.update(cands, tracks, source_seq=seq)
            self.last_update_at = time.monotonic()
            return {
                "ok": True,
                "active": bool(self.controller.active),
                "status": str(self.last_status),
                "mode": str(getattr(self.controller, "_pointer_state_mode", "") or ""),
            }

    def release_hand(self) -> dict[str, Any]:
        with self.lock:
            self.last_status = self.controller.update((), (), source_seq=None)
            return {"ok": True, "active": self.controller.active, "status": self.last_status}

    def apply_mobile_pointer(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Move or click the desktop OS cursor from a connected mobile touch/gyro pad."""
        with self.lock:
            if not self.controller.active:
                self.controller.start()
            try:
                user32 = ctypes_user32()
                screen_w = max(1, int(user32.GetSystemMetrics(0)))
                screen_h = max(1, int(user32.GetSystemMetrics(1)))
                dx = float(payload.get("dx", 0.0) or 0.0)
                dy = float(payload.get("dy", 0.0) or 0.0)
                if dx or dy:
                    cur = self.controller._cursor
                    if cur is None:
                        pt = ctypes.wintypes.POINT() if sys.platform == "win32" else None
                        if pt is not None:
                            user32.GetCursorPos(ctypes.byref(pt))
                            cx, cy = float(pt.x), float(pt.y)
                        else:
                            cx, cy = screen_w * 0.5, screen_h * 0.5
                    else:
                        cx, cy = cur
                    nx = max(0.0, min(float(screen_w - 1), cx + dx))
                    ny = max(0.0, min(float(screen_h - 1), cy + dy))
                    self.controller._cursor = (nx, ny)
                    self.controller._target_cursor = (nx, ny)
                    user32.SetCursorPos(int(round(nx)), int(round(ny)))
                click_kind = str(payload.get("click", "") or "").lower().strip()
                if click_kind == "left":
                    user32.mouse_event(0x0002, 0, 0, 0, 0)
                    user32.mouse_event(0x0004, 0, 0, 0, 0)
                elif click_kind == "right":
                    user32.mouse_event(0x0008, 0, 0, 0, 0)
                    user32.mouse_event(0x0010, 0, 0, 0, 0)
                scroll_dy = int(payload.get("scroll", 0) or 0)
                if scroll_dy:
                    user32.mouse_event(0x0800, 0, 0, ctypes.c_uint32(scroll_dy).value, 0)
                self.last_update_at = time.monotonic()
            except Exception as exc:
                return {"ok": False, "error": str(exc)}
            return {"ok": True, "active": bool(self.controller.active)}

    def _glide_loop(self) -> None:
        while not self._stop_event.wait(1.0 / 60.0):
            with self.lock:
                if not self.controller.active:
                    continue
                if self.last_update_at and time.monotonic() - self.last_update_at > 0.35:
                    self.controller.update((), (), source_seq=None)
                else:
                    self.controller._glide_cursor(time.monotonic())


def _make_handler(state: DesktopBridgeState):
    class BridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_cors_headers(self) -> bool:
            origin = self.headers.get("Origin")
            if not is_allowed_origin(origin):
                return False
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-GestureFlow-Token, X-GestureFlow-Encrypted")
            if self.headers.get("Access-Control-Request-Private-Network", "").lower() == "true":
                self.send_header("Access-Control-Allow-Private-Network", "true")
            else:
                self.send_header("Access-Control-Allow-Private-Network", "true")
            return True

        def _write_json(self, status_code: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status_code)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_OPTIONS(self) -> None:
            if not is_allowed_origin(self.headers.get("Origin")):
                self.send_response(403)
                self.end_headers()
                return
            self.send_response(204)
            self._send_cors_headers()
            self.end_headers()

        def do_GET(self) -> None:
            if self.path != "/v1/health":
                self._write_json(404, {"ok": False, "error": "Not found"})
                return
            self._write_json(
                200,
                {
                    "ok": True,
                    "app": "GestureFlow AI Desktop Bridge",
                    "supported_os": (os.name == "nt" or sys.platform == "darwin"),
                    "os": sys.platform,
                    "active": state.controller.active,
                },
            )

        def do_POST(self) -> None:
            if not is_allowed_origin(self.headers.get("Origin")):
                self._write_json(403, {"ok": False, "error": "Origin not permitted"})
                return
            client_ip = str(self.client_address[0]) if self.client_address else "unknown"
            if state.is_rate_limited(client_ip):
                self._write_json(429, {"ok": False, "error": "Too many authentication failures; retry shortly"})
                return
            if not state.verify_token(self.headers.get("X-GestureFlow-Token")):
                state.record_auth_result(client_ip, False)
                self._write_json(401, {"ok": False, "error": "Invalid or missing X-GestureFlow-Token"})
                return
            state.record_auth_result(client_ip, True)

            length = min(65536, max(0, int(self.headers.get("Content-Length", "0") or 0)))
            raw_body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                enc_header = (self.headers.get("X-GestureFlow-Encrypted") or "").strip().lower()
                if enc_header == BRIDGE_CIPHER_HEADER:
                    payload = decrypt_bridge_payload(state.token, raw_body)
                else:
                    payload = json.loads(raw_body.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("Payload must be a JSON object")
            except Exception:
                self._write_json(400, {"ok": False, "error": "Malformed or tampered payload"})
                return

            try:
                if self.path == "/v1/landmarks":
                    self._write_json(200, state.process_landmarks(payload))
                elif self.path == "/v1/pointer":
                    self._write_json(200, state.apply_mobile_pointer(payload))
                elif self.path == "/v1/release":
                    self._write_json(200, state.release_hand())
                elif self.path == "/v1/stop":
                    state.release_hand()
                    self._write_json(200, {"ok": True, "stopped": True})
                else:
                    self._write_json(404, {"ok": False, "error": "Unknown endpoint"})
            except ValueError as exc:
                self._write_json(400, {"ok": False, "error": str(exc)})

    return BridgeHandler


def start_bridge_server(
    host: str = DEFAULT_BRIDGE_HOST,
    port: int = DEFAULT_BRIDGE_PORT,
    token: str | None = None,
    controller: GestureMouseController | None = None,
    auto_start: bool = True,
) -> tuple[ThreadingHTTPServer, DesktopBridgeState]:
    state = DesktopBridgeState(token=token, controller=controller)
    if auto_start and (os.name == "nt" or sys.platform == "darwin"):
        state.start()
    server = ThreadingHTTPServer((host, port), _make_handler(state))
    return server, state


def run_desktop_bridge(
    port: int = DEFAULT_BRIDGE_PORT,
    token: str | None = None,
    *,
    lan: bool = False,
) -> int:
    bind_host = "0.0.0.0" if lan else DEFAULT_BRIDGE_HOST
    server, state = start_bridge_server(host=bind_host, port=port, token=token)
    actual_port = server.server_address[1]
    lan_ip = _local_lan_ip()
    print("=" * 58, flush=True)
    print("GestureFlow AI - Full Desktop & Mobile Backend Bridge", flush=True)
    print(f"Local URL    : http://{DEFAULT_BRIDGE_HOST}:{actual_port}", flush=True)
    if lan:
        print(f"Mobile LAN   : http://{lan_ip}:{actual_port}", flush=True)
    print(f"Session Token: {state.token}", flush=True)
    if os.name != "nt" and sys.platform != "darwin":
        print("Warning: Native OS cursor control requires Windows or macOS.", flush=True)
    print("Paste URL + Session Token in Desktop/Mobile Settings -> Run in Background.", flush=True)
    print("Press Ctrl+C to stop cleanly.", flush=True)
    print("=" * 58, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Desktop Cursor Bridge...", flush=True)
    finally:
        state.stop()
        server.server_close()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="GestureFlow AI Localhost / LAN Cursor Bridge")
    parser.add_argument("--port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument("--token", type=str, default=None)
    parser.add_argument("--lan", action="store_true", help="Listen on LAN 0.0.0.0 for mobile app backend control")
    args = parser.parse_args()
    raise SystemExit(run_desktop_bridge(port=args.port, token=args.token, lan=args.lan))


if __name__ == "__main__":
    main()
