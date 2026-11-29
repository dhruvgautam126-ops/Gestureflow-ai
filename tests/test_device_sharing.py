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


if __name__ == "__main__":
    unittest.main()
