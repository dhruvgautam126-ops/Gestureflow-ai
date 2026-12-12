"""Unit and integration tests for Wi-Fi file sharing and error fixes."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

from gestureflow_ai.device_sharing import (
    DeviceShareReceiver,
    check_receiver,
    discover_receivers,
    pull_grabbed_file,
    sanitize_filename,
    send_file,
    send_gesture_state,
    sync_peer_status,
)


class TestFilenameSanitization(unittest.TestCase):
    def test_sanitizes_windows_illegal_characters_and_reserved_names(self) -> None:
        self.assertEqual(sanitize_filename('my<bad>:file?.txt'), "my_bad__file_.txt")
        self.assertEqual(sanitize_filename("CON.txt"), "_CON.txt")
        self.assertEqual(sanitize_filename("..\\..\\secret.pdf"), "secret.pdf")

    def test_rejects_empty_or_dot_names(self) -> None:
        with self.assertRaises(ValueError):
            sanitize_filename("..")
        with self.assertRaises(ValueError):
            sanitize_filename("   ")


class TestDeviceSharingProtocol(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.recv_dir = Path(self.tmpdir.name) / "received"
        self.receiver = DeviceShareReceiver(
            receive_directory=self.recv_dir,
            port=0,
            enable_discovery=False,
        )
        _addr, self.port, self.code = self.receiver.start()

    def tearDown(self) -> None:
        self.receiver.stop()
        self.tmpdir.cleanup()

    def test_health_endpoint_responds_200(self) -> None:
        ok, message = check_receiver("127.0.0.1", self.port, timeout=3.0)
        self.assertTrue(ok, message)
        self.assertIn("ready", message.lower())

    def test_send_file_and_approve(self) -> None:
        src = Path(self.tmpdir.name) / "expo_demo.txt"
        src.write_bytes(b"GestureFlow AI CBSE Expo payload")

        result_holder: list[str] = []
        error_holder: list[Exception] = []

        def sender():
            try:
                result_holder.append(send_file("127.0.0.1", self.port, self.code, src))
            except Exception as exc:
                error_holder.append(exc)

        thread = threading.Thread(target=sender, daemon=True)
        thread.start()

        deadline = time.monotonic() + 3.0
        incoming = None
        while time.monotonic() < deadline and incoming is None:
            incoming = self.receiver.next_request()
            if incoming is None:
                time.sleep(0.02)
        self.assertIsNotNone(incoming)
        self.assertTrue(self.receiver.decide(incoming.request_id, True))

        thread.join(timeout=3.0)
        self.assertEqual(error_holder, [])
        self.assertEqual(len(result_holder), 1)
        saved = self.recv_dir / "expo_demo.txt"
        self.assertTrue(saved.is_file())
        self.assertEqual(saved.read_bytes(), b"GestureFlow AI CBSE Expo payload")
        self.assertEqual(list(self.recv_dir.glob(".incoming-*.part")), [])

    def test_wrong_pairing_code_rejected_and_staged_cleaned(self) -> None:
        for size in (5, 256 * 1024):
            src = Path(self.tmpdir.name) / f"test_{size}.bin"
            src.write_bytes(b"x" * size)
            with self.assertRaises(RuntimeError) as ctx:
                send_file("127.0.0.1", self.port, "00000000", src)
            self.assertIn("Pairing code", str(ctx.exception))
        self.assertEqual(list(self.recv_dir.glob(".incoming-*.part")), [])

    def test_decline_and_stop_do_not_hang_or_leave_part_files(self) -> None:
        src = Path(self.tmpdir.name) / "declined.txt"
        src.write_bytes(b"cancel me")

        error_holder: list[Exception] = []

        def sender():
            try:
                send_file("127.0.0.1", self.port, self.code, src)
            except Exception as exc:
                error_holder.append(exc)

        thread = threading.Thread(target=sender, daemon=True)
        thread.start()

        deadline = time.monotonic() + 3.0
        incoming = None
        while time.monotonic() < deadline and incoming is None:
            incoming = self.receiver.next_request()
            time.sleep(0.02)
        self.assertIsNotNone(incoming)

        started_stop = time.monotonic()
        self.receiver.stop()
        thread.join(timeout=3.0)
        self.assertLess(time.monotonic() - started_stop, 2.0)
        self.assertEqual(len(error_holder), 1)
        self.assertEqual(list(self.recv_dir.glob(".incoming-*.part")), [])

    def test_gesture_state_endpoint_and_validation(self) -> None:
        send_gesture_state("127.0.0.1", self.port, self.code, "holding", "slides.pdf")
        status = self.receiver.remote_gesture_status()
        self.assertIsNotNone(status)
        self.assertEqual(status["state"], "holding")
        self.assertEqual(status["filename"], "slides.pdf")

        with self.assertRaises(ValueError):
            send_gesture_state("127.0.0.1", "not-a-port", self.code, "holding", "a.txt")

    def test_lan_discovery_finds_running_receiver(self) -> None:
        self.receiver.stop()
        disc_receiver = DeviceShareReceiver(
            receive_directory=self.recv_dir,
            port=0,
            enable_discovery=True,
        )
        _addr, disc_port, _code = disc_receiver.start()
        try:
            if disc_receiver._discovery_sock is not None:
                found = discover_receivers(timeout=0.6)
                ports = {item["port"] for item in found}
                self.assertIn(disc_port, ports)
        finally:
            disc_receiver.stop()

    def test_air_grab_hold_and_pull_round_trip(self) -> None:
        src = Path(self.tmpdir.name) / "grabbed_notes.txt"
        src.write_bytes(b"Bidirectional Air-Grab payload")
        _addr, port, pickup_code, fname = self.receiver.hold_grabbed_file(
            src, title="grabbed_notes.txt"
        )
        self.assertEqual(fname, "grabbed_notes.txt")
        self.assertEqual(len(pickup_code), 6)

        # Wrong pickup code must be rejected without writing to destination.
        pull_dir = Path(self.tmpdir.name) / "laptop_b"
        with self.assertRaises(RuntimeError) as ctx:
            pull_grabbed_file("127.0.0.1", port, "999999", pull_dir)
        self.assertIn("Pickup code", str(ctx.exception))
        self.assertFalse((pull_dir / "grabbed_notes.txt").exists())

        # Valid pickup code downloads cleanly and atomically.
        saved = pull_grabbed_file("127.0.0.1", port, pickup_code, pull_dir)
        self.assertTrue(saved.is_file())
        self.assertEqual(saved.read_bytes(), b"Bidirectional Air-Grab payload")
        self.assertEqual(list(pull_dir.glob(".incoming-*.part")), [])

    def test_sync_peer_status_refreshes_pairing_and_pickup_codes(self) -> None:
        # Default receiver has allow_auto_grab_discovery=False, so /sync stays disabled.
        self.assertIsNone(sync_peer_status("127.0.0.1", self.port, timeout=1.0))

        self.receiver.stop()
        auto_recv = DeviceShareReceiver(
            receive_directory=self.recv_dir,
            port=0,
            enable_discovery=False,
            allow_auto_grab_discovery=True,
        )
        _addr, port, pairing_code = auto_recv.start()
        try:
            synced = sync_peer_status("127.0.0.1", port, timeout=1.5)
            self.assertIsNotNone(synced)
            self.assertEqual(synced["pairing_code"], pairing_code)
            self.assertNotIn("grab", synced)

            src1 = Path(self.tmpdir.name) / "first.txt"
            src1.write_bytes(b"one")
            _a, _p, pickup1, _fn = auto_recv.hold_grabbed_file(src1, pickup_code="112233")
            synced1 = sync_peer_status("127.0.0.1", port, timeout=1.5)
            self.assertIsNotNone(synced1)
            self.assertEqual(synced1["grab"]["auto_code"], pickup1)

            src2 = Path(self.tmpdir.name) / "second.txt"
            src2.write_bytes(b"two")
            _a, _p, pickup2, _fn = auto_recv.hold_grabbed_file(src2, pickup_code="445566")
            synced2 = sync_peer_status("127.0.0.1", port, timeout=1.5)
            self.assertIsNotNone(synced2)
            self.assertEqual(synced2["grab"]["auto_code"], pickup2)
        finally:
            auto_recv.stop()


class TestAirGrabResolution(unittest.TestCase):
    def test_title_filename_extraction_handles_app_prefixes(self) -> None:
        from gestureflow_ai.air_grab import _extract_title_filenames

        self.assertIn(
            "report.pdf",
            _extract_title_filenames("Adobe Acrobat Reader - report.pdf"),
        )
        self.assertIn(
            "README.md",
            _extract_title_filenames("Visual Studio Code - README.md"),
        )
        self.assertIn(
            "slides.pptx",
            _extract_title_filenames("slides.pptx - PowerPoint"),
        )

    def test_resolve_window_title_finds_file_in_cwd(self) -> None:
        import os
        from gestureflow_ai.air_grab import _resolve_file_from_window_title

        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "expo_deck.pdf"
            doc.write_bytes(b"%PDF-1.4")
            prev_cwd = Path.cwd()
            try:
                os.chdir(tmp)
                resolved = _resolve_file_from_window_title("Viewer - expo_deck.pdf")
            finally:
                os.chdir(prev_cwd)
            self.assertEqual(resolved, doc)

    def test_win32_clipboard_apis_use_64bit_pointer_types_on_windows(self) -> None:
        import os
        from ctypes import wintypes
        from gestureflow_ai.air_grab import _win32_clipboard_apis

        if os.name != "nt":
            self.skipTest("Windows-only ctypes check")
        user32, kernel32, _shell32 = _win32_clipboard_apis()
        self.assertEqual(user32.GetClipboardData.restype, wintypes.HANDLE)
        self.assertEqual(kernel32.GlobalLock.restype, wintypes.LPVOID)
        self.assertEqual(user32.GetForegroundWindow.restype, wintypes.HWND)

    def test_create_page_handoff_file_url_and_note(self) -> None:
        from unittest.mock import patch
        from gestureflow_ai.air_grab import _create_page_handoff_file

        with tempfile.TemporaryDirectory() as tmp:
            outbox = Path(tmp)
            with patch(
                "gestureflow_ai.air_grab._clipboard_text",
                return_value="https://example.com/demo",
            ):
                html_file = _create_page_handoff_file(
                    title="Demo Page - Browser", outbox_dir=outbox
                )
            self.assertEqual(html_file.suffix, ".html")
            self.assertIn("https://example.com/demo", html_file.read_text(encoding="utf-8"))

            with patch("gestureflow_ai.air_grab._clipboard_text", return_value="hello"):
                txt_file = _create_page_handoff_file(
                    title="Scratch Note", outbox_dir=outbox
                )
            self.assertEqual(txt_file.suffix, ".txt")
            self.assertIn("hello", txt_file.read_text(encoding="utf-8"))

    def test_aes256_gcm_stream_tamper_rate_limit_and_platform_security_contracts(self) -> None:
        import io
        import urllib.error
        import urllib.request
        from gestureflow_ai.device_sharing import (
            DeviceShareReceiver,
            _share_encrypted_wire_size,
            decrypt_share_stream_to_file,
            iter_encrypted_share_chunks,
        )
        from gestureflow_ai.paths import get_app_root

        # 1. Verify AES-256-GCM wire stream hides plaintext & rejects wrong key / bit-flip tamper
        plain = b"Sensitive Secret GestureFlow Payload " * 40
        wire = b"".join(iter_encrypted_share_chunks(io.BytesIO(plain), "87654321", chunk_size=256))
        self.assertEqual(len(wire), _share_encrypted_wire_size(len(plain), chunk_size=256))
        self.assertNotIn(b"Sensitive Secret", wire)

        out = io.BytesIO()
        dec_len = decrypt_share_stream_to_file(io.BytesIO(wire), out, "87654321", declared_wire_size=len(wire))
        self.assertEqual(dec_len, len(plain))
        self.assertEqual(out.getvalue(), plain)

        with self.assertRaises(ValueError):
            decrypt_share_stream_to_file(io.BytesIO(wire), io.BytesIO(), "00000000", declared_wire_size=len(wire))

        tampered = bytearray(wire)
        tampered[40] ^= 0xFF
        with self.assertRaises(ValueError):
            decrypt_share_stream_to_file(io.BytesIO(tampered), io.BytesIO(), "87654321", declared_wire_size=len(tampered))

        # 2. Verify brute-force pairing code rate-limiting returns HTTP 429 after 5 wrong guesses
        with tempfile.TemporaryDirectory() as tmp:
            recv = DeviceShareReceiver(receive_directory=Path(tmp), port=0, enable_discovery=False)
            _addr, r_port, _code = recv.start()
            try:
                for idx in range(6):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{r_port}/gesture",
                        data=b'{"state":"holding","filename":"x.txt"}',
                        method="POST",
                        headers={"Content-Type": "application/json", "X-Share-Code": "99999999"},
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req, timeout=3)
                    self.assertEqual(ctx.exception.code, 401 if idx < 5 else 429)
            finally:
                recv.stop()

        # 3. Verify Android, iOS, Web & Desktop camera-lock and anti-tamper security contracts
        root = get_app_root()
        manifest = (root / "mobile" / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text(encoding="utf-8")
        gradle = (root / "mobile" / "android" / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        net_cfg = (root / "mobile" / "android" / "app" / "src" / "main" / "res" / "xml" / "network_security_config.xml").read_text(encoding="utf-8")
        kt_grab = (root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai" / "LanAirGrabManager.kt").read_text(encoding="utf-8")
        kt_rt = (root / "mobile" / "android" / "app" / "src" / "main" / "java" / "com" / "gestureflow" / "ai" / "GestureFlowRuntime.kt").read_text(encoding="utf-8")
        self.assertIn('android:allowBackup="false"', manifest)
        self.assertIn("network_security_config", manifest)
        self.assertNotIn("usesCleartextTraffic", manifest)
        self.assertIn("isMinifyEnabled = true", gradle)
        self.assertIn('cleartextTrafficPermitted="false"', net_cfg)
        self.assertIn("AES/GCM/NoPadding", kt_grab)
        self.assertIn("isPrivateOrLoopbackHost", kt_grab)
        self.assertIn("lockCameraForBackground", kt_rt)

        ios_vc = (root / "mobile" / "ios" / "GestureFlowAI" / "ViewController.swift").read_text(encoding="utf-8")
        ios_plist = (root / "mobile" / "ios" / "GestureFlowAI" / "Info.plist").read_text(encoding="utf-8")
        self.assertIn("didEnterBackgroundNotification", ios_vc)
        self.assertIn("decisionHandler(.deny)", ios_vc)
        self.assertIn("<key>NSAllowsArbitraryLoads</key>\n    <false/>", ios_plist.replace("\r\n", "\n"))

        web_html = (root / "web" / "index.html").read_text(encoding="utf-8")
        web_app = (root / "web" / "js" / "app.js").read_text(encoding="utf-8")
        web_bridge = (root / "web" / "js" / "desktop-bridge.js").read_text(encoding="utf-8")
        self.assertIn("Content-Security-Policy", web_html)
        self.assertIn("gestureFlowPauseCameraBackground", web_app)
        self.assertIn("AES-GCM", web_bridge)

        desktop_ui = (root / "gestureflow_ai" / "ui" / "liquid_glass_window.py").read_text(encoding="utf-8")
        self.assertIn("_on_parent_unmap", desktop_ui)


if __name__ == "__main__":
    unittest.main()
