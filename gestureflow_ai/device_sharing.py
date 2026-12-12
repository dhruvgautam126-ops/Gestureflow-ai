"""Opt-in, same-network file handoff for GestureFlow AI.

The receiving device must start its receiver and approve every incoming file.
This prototype uses HTTP on a trusted local network, so it is intended for
small, non-sensitive files and should not be exposed to the public internet.
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import http.server
import ipaddress
import json
import os
import queue
import re
import secrets
import socket
import struct
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO
from urllib.parse import quote, unquote

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from gestureflow_ai.paths import get_app_root

SHARE_CIPHER_HEADER = "aes-256-gcm-v1"
_SHARE_CHUNK_SIZE = 256 * 1024
_SHARE_PBKDF2_ITERS = 100_000
_SHARE_MAX_AUTH_FAILURES = 5
_SHARE_LOCKOUT_SECONDS = 30.0


def _derive_share_key(code: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha256",
        code.strip().encode("utf-8"),
        salt,
        _SHARE_PBKDF2_ITERS,
        dklen=32,
    )


def _share_encrypted_wire_size(plaintext_size: int, chunk_size: int = _SHARE_CHUNK_SIZE) -> int:
    """Compute exact byte length of the AES-256-GCM framed stream without buffering."""
    full_chunks = (plaintext_size + chunk_size - 1) // chunk_size if plaintext_size > 0 else 0
    return 24 + full_chunks * (4 + 16) + plaintext_size + (4 + 16)


def iter_encrypted_share_chunks(
    source: BinaryIO,
    code: str,
    chunk_size: int = _SHARE_CHUNK_SIZE,
):
    """Yield framed AES-256-GCM encrypted chunks + authenticated EOF record."""
    salt = os.urandom(16)
    nonce_prefix = os.urandom(8)
    aes = AESGCM(_derive_share_key(code, salt))
    header = salt + nonce_prefix
    seq = 0
    while chunk := source.read(chunk_size):
        nonce = nonce_prefix + struct.pack(">I", seq)
        aad = struct.pack(">I", seq)
        ct = aes.encrypt(nonce, chunk, aad)
        rec = struct.pack(">I", len(ct)) + ct
        if seq == 0:
            rec = header + rec
        yield rec
        seq += 1
    eof_nonce = nonce_prefix + struct.pack(">I", seq)
    eof_aad = struct.pack(">I", seq | 0x80000000)
    eof_ct = aes.encrypt(eof_nonce, b"", eof_aad)
    eof_rec = struct.pack(">I", len(eof_ct)) + eof_ct
    if seq == 0:
        eof_rec = header + eof_rec
    yield eof_rec


def _read_exact(stream: BinaryIO, n: int, remaining_limit: int | None = None) -> bytes:
    chunks: list[bytes] = []
    read_so_far = 0
    while read_so_far < n:
        to_read = n - read_so_far
        if remaining_limit is not None and to_read > remaining_limit:
            raise ValueError("Encrypted stream exceeded declared Content-Length")
        part = stream.read(to_read)
        if not part:
            raise ConnectionError("Unexpected EOF during encrypted transfer")
        chunks.append(part)
        read_so_far += len(part)
        if remaining_limit is not None:
            remaining_limit -= len(part)
    return b"".join(chunks)


def decrypt_share_stream_to_file(
    source: BinaryIO,
    dest_file: BinaryIO,
    code: str,
    declared_wire_size: int | None = None,
) -> int:
    """Read, authenticate, and decrypt an AES-256-GCM framed stream to disk."""
    rem = declared_wire_size
    header = _read_exact(source, 24, rem)
    if rem is not None:
        rem -= 24
    salt, nonce_prefix = header[:16], header[16:24]
    aes = AESGCM(_derive_share_key(code, salt))
    seq = 0
    plaintext_bytes = 0
    while True:
        len_raw = _read_exact(source, 4, rem)
        if rem is not None:
            rem -= 4
        rec_len = struct.unpack(">I", len_raw)[0]
        if rec_len < 16 or rec_len > _SHARE_CHUNK_SIZE + 64:
            raise ValueError("Invalid encrypted record length")
        rec = _read_exact(source, rec_len, rem)
        if rem is not None:
            rem -= rec_len
        nonce = nonce_prefix + struct.pack(">I", seq)
        # First try authenticated EOF marker (rec_len == 16)
        if rec_len == 16:
            try:
                aes.decrypt(nonce, rec, struct.pack(">I", seq | 0x80000000))
                if rem is not None and rem != 0:
                    raise ValueError("Trailing bytes after encrypted EOF")
                return plaintext_bytes
            except InvalidTag:
                pass
        try:
            plain = aes.decrypt(nonce, rec, struct.pack(">I", seq))
        except InvalidTag as exc:
            raise ValueError("Encrypted stream authentication failed") from exc
        if not plain:
            raise ValueError("Unexpected empty encrypted data frame")
        dest_file.write(plain)
        plaintext_bytes += len(plain)
        seq += 1


MAX_FILE_BYTES = 500 * 1024 * 1024
SHARE_PORT = 8765
DISCOVERY_PORT = 8766
DISCOVERY_MAGIC = b"GESTUREFLOW_DISCOVER_V1"
APPROVAL_TIMEOUT_SECONDS = 120
APP_ROOT = get_app_root()
DEFAULT_RECEIVED_DIR = Path.home() / "Documents" / "GestureFlow AI" / "Received"
# Kept as an import-compatible default; each receiver uses its own destination.
RECEIVED_DIR = DEFAULT_RECEIVED_DIR

_WINDOWS_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def _enable_keepalive(sock) -> None:
    if sock is None:
        return
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except OSError:
        pass


class _ReusableHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def finish_request(self, request, client_address) -> None:
        _enable_keepalive(request)
        super().finish_request(request, client_address)


@dataclass
class IncomingShare:
    request_id: str
    filename: str
    size: int
    sender: str
    staged_path: Path
    created_at: float = field(default_factory=time.monotonic)
    decision: threading.Event = field(default_factory=threading.Event)
    accepted: bool = False
    saved_path: Path | None = None
    save_error: str = ""
    expired_or_stopped: bool = False


def sanitize_filename(raw_name: str) -> str:
    """Return a safe Windows/cross-platform filename or raise ValueError."""
    candidate = Path(raw_name.replace("\\", "/")).name
    candidate = _WINDOWS_INVALID_CHARS.sub("_", candidate)
    candidate = "".join(ch for ch in candidate if ch.isprintable()).strip().rstrip(". ")
    if not candidate or candidate in {".", ".."}:
        raise ValueError("Invalid filename")

    stem = Path(candidate).stem
    suffix = Path(candidate).suffix[:32]
    if stem.upper() in _WINDOWS_RESERVED_NAMES:
        stem = f"_{stem}"

    max_stem_len = max(16, 180 - len(suffix))
    if len(stem) > max_stem_len:
        stem = stem[:max_stem_len].rstrip(". ")
    safe_name = f"{stem}{suffix}".strip()
    if not safe_name or safe_name in {".", ".."}:
        raise ValueError("Invalid filename")
    return safe_name


def _normalize_target(host: str, port: int | str) -> tuple[str, int]:
    """Normalize host and port inputs, stripping accidental scheme or whitespace."""
    normalized_host = host.strip()
    if normalized_host.startswith(("http://", "https://")):
        normalized_host = normalized_host.split("://", 1)[1]
    normalized_host = normalized_host.rstrip("/")
    if not normalized_host or any(char in normalized_host for char in "/\\@ "):
        raise ValueError("Enter the receiving device's local IP address")

    # Allow user pasting "192.168.1.5:8765" into host if it has a single colon.
    if normalized_host.count(":") == 1 and not normalized_host.startswith("["):
        host_part, port_part = normalized_host.rsplit(":", 1)
        if port_part.isdigit():
            normalized_host = host_part
            if not str(port).strip():
                port = port_part

    try:
        port_num = int(str(port).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid receiver port") from exc
    if not 1 <= port_num <= 65535:
        raise ValueError("Invalid receiver port")
    return normalized_host, port_num


def _friendly_network_error(host: str, port: int, exc: Exception) -> str:
    if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
        return f"Timed out reaching {host}:{port}. Check Wi-Fi, IP address, and Windows Firewall."
    if isinstance(exc, ConnectionRefusedError):
        return f"Connection refused by {host}:{port}. Make sure 'Start receiving' is ON on the other device."
    if isinstance(exc, socket.gaierror):
        return f"Could not resolve '{host}'. Enter the exact IP shown on the receiving device."
    return f"Network error reaching {host}:{port}: {exc}"


class DeviceShareReceiver:
    """Small HTTP receiver with one-time pairing code and user approval."""

    def __init__(
        self,
        receive_directory: str | Path | None = None,
        port: int = SHARE_PORT,
        enable_discovery: bool = True,
        allow_auto_grab_discovery: bool = False,
    ):
        self.code = ""
        self.address = ""
        self.port = 0
        self._requested_port = int(port)
        self._enable_discovery = bool(enable_discovery)
        self._allow_auto_grab_discovery = bool(allow_auto_grab_discovery)
        self.receive_directory = Path(receive_directory or DEFAULT_RECEIVED_DIR).expanduser()
        self._server = None
        self._thread = None
        self._discovery_sock = None
        self._discovery_thread = None
        self._discovery_stop = threading.Event()
        self._pending: queue.Queue[IncomingShare] = queue.Queue()
        self._requests: dict[str, IncomingShare] = {}
        self._lock = threading.Lock()
        self._auth_failures: dict[str, list[float]] = {}
        self._remote_gesture: dict | None = None
        self._grabbed_item: dict | None = None

    def _is_rate_limited(self, client_ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            recent = [t for t in self._auth_failures.get(client_ip, []) if now - t < _SHARE_LOCKOUT_SECONDS]
            if recent:
                self._auth_failures[client_ip] = recent
            else:
                self._auth_failures.pop(client_ip, None)
            return len(recent) >= _SHARE_MAX_AUTH_FAILURES

    def _record_auth(self, client_ip: str, ok: bool) -> None:
        now = time.monotonic()
        with self._lock:
            if ok:
                self._auth_failures.pop(client_ip, None)
            else:
                recent = [t for t in self._auth_failures.get(client_ip, []) if now - t < _SHARE_LOCKOUT_SECONDS]
                recent.append(now)
                self._auth_failures[client_ip] = recent

    @property
    def running(self) -> bool:
        return self._server is not None

    def start(self, *, allow_port_fallback: bool = False) -> tuple[str, int, str]:
        if self.running:
            return self.address, self.port, self.code

        # Create the destination when receiving is enabled so the UI can point
        # to a folder that already exists on this laptop.
        self.receive_directory.mkdir(parents=True, exist_ok=True)
        self._cleanup_stale_staged_files()

        receiver = self

        class Handler(http.server.BaseHTTPRequestHandler):
            server_version = "GestureFlowAIShare/0.2"

            def log_message(self, _format, *_args):
                return

            def _reply(self, status: int, message: str, *, drain_body: bool = False):
                payload = message.encode("utf-8", errors="replace")
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Frame-Options", "DENY")
                    self.send_header("X-Share-Cipher", SHARE_CIPHER_HEADER)
                    self.send_header("Content-Length", str(len(payload)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(payload)
                    self.wfile.flush()
                    self.close_connection = True
                    if drain_body:
                        self._drain_small_body(limit=512 * 1024)
                except OSError:
                    pass

            def _drain_small_body(self, limit: int = 512 * 1024) -> None:
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return
                remaining = min(max(0, length), limit)
                if remaining <= 0:
                    return
                try:
                    self.connection.settimeout(0.15)
                    while remaining > 0:
                        chunk = self.rfile.read(min(65536, remaining))
                        if not chunk:
                            break
                        remaining -= len(chunk)
                except OSError:
                    pass

            def _build_sync_payload(self, peer_ip: str) -> dict:
                with receiver._lock:
                    grab = dict(receiver._grabbed_item) if receiver._grabbed_item else None
                payload = {
                    "app": "GestureFlow AI",
                    "name": socket.gethostname() or "GestureFlow Device",
                    "host": _address_for_peer(peer_ip),
                    "port": receiver.port,
                    "pairing_code": receiver.code,
                }
                if grab is not None:
                    payload["grab"] = {
                        "filename": grab["filename"],
                        "size": grab["size"],
                        "title": grab.get("title", grab["filename"]),
                        "auto_code": grab.get("code", ""),
                    }
                return payload

            def do_GET(self):
                if self.path == "/health":
                    self._reply(200, "GestureFlow AI receiver ready")
                    return
                if self.path == "/sync":
                    if not receiver._allow_auto_grab_discovery:
                        self._reply(403, "Auto-sync disabled on this receiver")
                        return
                    body = json.dumps(self._build_sync_payload(self.client_address[0])).encode("utf-8")
                    try:
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json; charset=utf-8")
                        self.send_header("Content-Length", str(len(body)))
                        self.send_header("Connection", "close")
                        self.end_headers()
                        self.wfile.write(body)
                        self.wfile.flush()
                        self.close_connection = True
                    except OSError:
                        pass
                    return
                if self.path == "/grab":
                    client_ip = str(self.client_address[0]) if self.client_address else "unknown"
                    if receiver._is_rate_limited(client_ip):
                        self._reply(429, "Too many failed pickup code attempts; retry shortly")
                        return
                    with receiver._lock:
                        grab = dict(receiver._grabbed_item) if receiver._grabbed_item else None
                    if grab is None:
                        self._reply(404, "No grabbed file is currently held on this device")
                        return
                    supplied_code = self.headers.get("X-Share-Code", "").strip()
                    if not hmac.compare_digest(supplied_code, grab["code"]):
                        receiver._record_auth(client_ip, False)
                        self._reply(401, "Pickup code was not accepted")
                        return
                    receiver._record_auth(client_ip, True)
                    src_path = Path(grab["path"])
                    if not src_path.is_file():
                        self._reply(404, "Grabbed file is no longer available")
                        return
                    try:
                        size = src_path.stat().st_size
                        if size <= 0 or size > MAX_FILE_BYTES:
                            self._reply(413, f"Grabbed file exceeds {MAX_FILE_BYTES // (1024 * 1024)} MB limit")
                            return
                        want_enc = (self.headers.get("X-Share-Encrypted") or "").strip().lower() == SHARE_CIPHER_HEADER
                        wire_size = _share_encrypted_wire_size(size) if want_enc else size
                        self.send_response(200)
                        self.send_header("Content-Type", "application/octet-stream")
                        self.send_header("Content-Length", str(wire_size))
                        self.send_header("X-File-Name", quote(grab["filename"], safe=""))
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.send_header("Cache-Control", "no-store")
                        if want_enc:
                            self.send_header("X-Share-Encrypted", SHARE_CIPHER_HEADER)
                        self.send_header("Connection", "close")
                        self.end_headers()
                        with src_path.open("rb") as src:
                            if want_enc:
                                for enc_chunk in iter_encrypted_share_chunks(src, grab["code"]):
                                    self.wfile.write(enc_chunk)
                            else:
                                while chunk := src.read(256 * 1024):
                                    self.wfile.write(chunk)
                        self.wfile.flush()
                        self.close_connection = True
                    except OSError:
                        pass
                    return
                self._reply(404, "Not found")

            def do_POST(self):
                client_ip = str(self.client_address[0]) if self.client_address else "unknown"
                if self.path == "/gesture":
                    if receiver._is_rate_limited(client_ip):
                        self._reply(429, "Too many failed pairing code attempts; retry shortly", drain_body=True)
                        return
                    supplied_code = self.headers.get("X-Share-Code", "")
                    if not hmac.compare_digest(supplied_code, receiver.code):
                        receiver._record_auth(client_ip, False)
                        self._reply(401, "Pairing code was not accepted", drain_body=True)
                        return
                    receiver._record_auth(client_ip, True)
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                        if not 1 <= length <= 4096:
                            raise ValueError
                        payload = json.loads(self.rfile.read(length).decode("utf-8"))
                        state = payload.get("state")
                        filename = Path(str(payload.get("filename", ""))).name[:180]
                        if state not in {"holding", "released", "cancelled"}:
                            raise ValueError
                    except (ValueError, UnicodeError, json.JSONDecodeError):
                        self._reply(400, "Invalid gesture status")
                        return
                    with receiver._lock:
                        receiver._remote_gesture = {
                            "state": state,
                            "filename": filename,
                            "sender": self.client_address[0],
                            "updated_at": time.monotonic(),
                        }
                    self._reply(200, "Gesture status received")
                    return

                if self.path != "/share":
                    self._reply(404, "Not found")
                    return
                if receiver._is_rate_limited(client_ip):
                    self._reply(429, "Too many failed pairing code attempts; retry shortly", drain_body=True)
                    return
                supplied_code = self.headers.get("X-Share-Code", "")
                if not hmac.compare_digest(supplied_code, receiver.code):
                    receiver._record_auth(client_ip, False)
                    self._reply(401, "Pairing code was not accepted", drain_body=True)
                    return
                receiver._record_auth(client_ip, True)
                enc_header = (self.headers.get("X-Share-Encrypted") or "").strip().lower()
                is_encrypted = enc_header == SHARE_CIPHER_HEADER
                max_wire_size = _share_encrypted_wire_size(MAX_FILE_BYTES) if is_encrypted else MAX_FILE_BYTES
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._reply(400, "Invalid file size", drain_body=True)
                    return
                if size <= 0 or size > max_wire_size:
                    self._reply(413, "File must be between 1 byte and 500 MB", drain_body=True)
                    return

                raw_name = unquote(self.headers.get("X-File-Name", "shared-file"))
                try:
                    filename = sanitize_filename(raw_name)
                except ValueError:
                    self._reply(400, "Invalid filename", drain_body=True)
                    return

                staged = receiver.receive_directory / f".incoming-{secrets.token_hex(12)}.part"
                try:
                    with staged.open("xb") as output:
                        if is_encrypted:
                            plain_bytes = decrypt_share_stream_to_file(
                                self.rfile,
                                output,
                                receiver.code,
                                declared_wire_size=size,
                            )
                        else:
                            remaining = size
                            while remaining:
                                chunk = self.rfile.read(min(1024 * 1024, remaining))
                                if not chunk:
                                    raise ConnectionError("Sender disconnected during transfer")
                                output.write(chunk)
                                remaining -= len(chunk)
                            plain_bytes = size
                except Exception:
                    staged.unlink(missing_ok=True)
                    self._reply(400, "Could not receive or authenticate the complete file")
                    return

                request = IncomingShare(
                    request_id=secrets.token_hex(12),
                    filename=filename,
                    size=plain_bytes,
                    sender=self.client_address[0],
                    staged_path=staged,
                )
                with receiver._lock:
                    receiver._requests[request.request_id] = request
                receiver._pending.put(request)

                if not request.decision.wait(timeout=APPROVAL_TIMEOUT_SECONDS) or not request.accepted:
                    staged.unlink(missing_ok=True)
                    with receiver._lock:
                        receiver._requests.pop(request.request_id, None)
                    if not request.decision.is_set():
                        request.expired_or_stopped = True
                    if request.save_error:
                        self._reply(500, f"Could not save the received file: {request.save_error}")
                    elif request.expired_or_stopped:
                        self._reply(403, "Transfer timed out or receiver stopped")
                    else:
                        self._reply(403, "Transfer declined on receiving device")
                    return

                with receiver._lock:
                    receiver._requests.pop(request.request_id, None)
                saved_name = request.saved_path.name if request.saved_path else filename
                self._reply(200, f"Saved on receiver: {saved_name}")

        self.code = f"{secrets.randbelow(100_000_000):08d}"
        ports_to_try = [self._requested_port]
        if allow_port_fallback and self._requested_port != 0:
            ports_to_try.extend(range(self._requested_port + 1, self._requested_port + 11))

        last_exc: OSError | None = None
        for candidate_port in ports_to_try:
            try:
                self._server = _ReusableHTTPServer(("0.0.0.0", candidate_port), Handler)
                break
            except OSError as exc:
                last_exc = exc
        if self._server is None:
            self.code = ""
            assert last_exc is not None
            raise last_exc

        self.port = int(self._server.server_address[1])
        self.address = _local_address()
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="GestureFlowShareHTTP",
            daemon=True,
        )
        self._thread.start()
        if self._enable_discovery:
            self._start_discovery_responder()
        return self.address, self.port, self.code

    def _start_discovery_responder(self) -> None:
        self._discovery_stop.clear()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", DISCOVERY_PORT))
            sock.settimeout(0.4)
            self._discovery_sock = sock
        except OSError:
            self._discovery_sock = None
            return

        hostname = socket.gethostname() or "GestureFlow Device"

        def _serve_discovery() -> None:
            while not self._discovery_stop.is_set():
                try:
                    data, addr = sock.recvfrom(512)
                except TimeoutError:
                    continue
                except OSError:
                    break
                if data.strip() == DISCOVERY_MAGIC and self.running:
                    with self._lock:
                        grab = dict(self._grabbed_item) if self._grabbed_item else None
                    payload = {
                        "app": "GestureFlow AI",
                        "name": hostname,
                        "host": _address_for_peer(addr[0]),
                        "port": self.port,
                    }
                    if self._allow_auto_grab_discovery and self.code:
                        payload["pairing_code"] = self.code
                    if grab is not None:
                        grab_payload = {
                            "filename": grab["filename"],
                            "size": grab["size"],
                            "title": grab.get("title", grab["filename"]),
                        }
                        if self._allow_auto_grab_discovery and grab.get("code"):
                            grab_payload["auto_code"] = grab["code"]
                        payload["grab"] = grab_payload
                    reply = json.dumps(payload).encode("utf-8")
                    try:
                        sock.sendto(reply, addr)
                    except OSError:
                        pass

        self._discovery_thread = threading.Thread(
            target=_serve_discovery,
            name="GestureFlowShareDiscovery",
            daemon=True,
        )
        self._discovery_thread.start()

    def _cleanup_stale_staged_files(self) -> None:
        try:
            for item in self.receive_directory.glob(".incoming-*.part"):
                item.unlink(missing_ok=True)
        except OSError:
            pass

    def next_request(self) -> IncomingShare | None:
        try:
            return self._pending.get_nowait()
        except queue.Empty:
            return None

    def remote_gesture_status(self) -> dict | None:
        with self._lock:
            status = self._remote_gesture
            if status is None:
                return None
            if time.monotonic() - status["updated_at"] > 30:
                self._remote_gesture = None
                return None
            return dict(status)

    def decide(self, request_id: str, accepted: bool) -> bool:
        with self._lock:
            request = self._requests.get(request_id)
            if request is None:
                return False
            if accepted:
                try:
                    self.receive_directory.mkdir(parents=True, exist_ok=True)
                    destination = _available_destination(
                        self.receive_directory / request.filename
                    )
                    # The staging file and final file share a directory, so the
                    # rename is atomic and the item appears only after approval.
                    os.replace(request.staged_path, destination)
                    request.saved_path = destination
                    request.accepted = True
                except OSError as exc:
                    request.save_error = str(exc)
                    request.accepted = False
            else:
                request.accepted = False
            request.decision.set()
            return True

    def hold_grabbed_file(
        self,
        path: str | Path,
        *,
        title: str = "",
        pickup_code: str | None = None,
    ) -> tuple[str, int, str, str]:
        """Stage a grabbed file for pickup by another laptop on LAN with a code."""
        file_path = Path(path).expanduser().resolve(strict=True)
        if not file_path.is_file():
            raise ValueError("Select or open a valid file to grab")
        size = file_path.stat().st_size
        if size <= 0 or size > MAX_FILE_BYTES:
            raise ValueError("Grabbed file must be between 1 byte and 100 MB")
        safe_name = sanitize_filename(file_path.name)

        if not self.running:
            self.start(allow_port_fallback=True)
        code = (
            pickup_code.strip()
            if pickup_code and pickup_code.strip()
            else f"{secrets.randbelow(1_000_000):06d}"
        )
        with self._lock:
            self._grabbed_item = {
                "path": str(file_path),
                "filename": safe_name,
                "size": size,
                "title": title.strip() or safe_name,
                "code": code,
            }
        return self.address, self.port, code, safe_name

    def clear_grabbed_file(self) -> None:
        with self._lock:
            self._grabbed_item = None

    def current_grabbed_info(self) -> dict | None:
        with self._lock:
            return dict(self._grabbed_item) if self._grabbed_item else None

    def stop(self) -> None:
        self._discovery_stop.set()
        sock, self._discovery_sock = self._discovery_sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        if self._discovery_thread is not None and self._discovery_thread.is_alive():
            self._discovery_thread.join(timeout=1.0)
        self._discovery_thread = None

        with self._lock:
            pending = list(self._requests.values())
            self._remote_gesture = None
            self._grabbed_item = None
        for request in pending:
            request.accepted = False
            request.expired_or_stopped = True
            request.decision.set()

        while True:
            try:
                self._pending.get_nowait()
            except queue.Empty:
                break

        server, self._server = self._server, None
        self.code = ""
        self.address = ""
        self.port = 0
        if server is not None:
            server.shutdown()
            server.server_close()
        self._thread = None
        self._cleanup_stale_staged_files()


def sync_peer_status(host: str, port: int | str = SHARE_PORT, timeout: float = 1.1) -> dict | None:
    """Query a connected peer via HTTP /sync (or unicast UDP fallback) for live port & codes."""
    try:
        normalized_host, port_num = _normalize_target(host, port or SHARE_PORT)
    except ValueError:
        return None

    connection = http.client.HTTPConnection(normalized_host, port_num, timeout=timeout)
    try:
        connection.request("GET", "/sync")
        response = connection.getresponse()
        raw = response.read(8192)
        if response.status == 200:
            info = json.loads(raw.decode("utf-8"))
            if isinstance(info, dict) and info.get("app") == "GestureFlow AI":
                info["host"] = normalized_host
                info["port"] = int(info.get("port", port_num))
                return info
        if response.status == 403:
            return None
    except Exception:
        pass
    finally:
        connection.close()

    # Unicast UDP fallback handles peers whose HTTP port changed (e.g. port fallback after restart).
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(min(0.6, max(0.2, timeout)))
        sock.sendto(DISCOVERY_MAGIC, (normalized_host, DISCOVERY_PORT))
        data, addr = sock.recvfrom(2048)
        info = json.loads(data.decode("utf-8"))
        if isinstance(info, dict) and info.get("app") == "GestureFlow AI":
            info["host"] = normalized_host if addr[0] == normalized_host else addr[0]
            info["port"] = int(info.get("port", port_num))
            return info
    except Exception:
        return None
    finally:
        sock.close()
    return None


def check_receiver(host: str, port: int | str, timeout: float = 3.0) -> tuple[bool, str]:
    """Check whether a GestureFlow AI receiver is reachable via /health."""
    normalized_host, port_num = _normalize_target(host, port)
    connection = http.client.HTTPConnection(normalized_host, port_num, timeout=timeout)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        message = response.read(512).decode("utf-8", errors="replace").strip()
        if response.status == 200:
            return True, message or f"Receiver ready at {normalized_host}:{port_num}"
        return False, message or f"Receiver returned HTTP {response.status}"
    except Exception as exc:
        return False, _friendly_network_error(normalized_host, port_num, exc)
    finally:
        connection.close()


def discover_receivers(timeout: float = 1.2) -> list[dict]:
    """Broadcast a lightweight LAN discovery probe across active interfaces."""
    devices: dict[tuple[str, int], dict] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.25)
        targets = {"255.255.255.255", "127.0.0.1"}
        for local_ip in _all_local_addresses():
            if "." in local_ip and not local_ip.startswith("127."):
                parts = local_ip.split(".")
                if len(parts) == 4:
                    targets.add(f"{parts[0]}.{parts[1]}.{parts[2]}.255")
        for target in targets:
            try:
                sock.sendto(DISCOVERY_MAGIC, (target, DISCOVERY_PORT))
            except OSError:
                continue

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, addr = sock.recvfrom(2048)
            except TimeoutError:
                continue
            except OSError:
                break
            try:
                info = json.loads(data.decode("utf-8"))
                if info.get("app") != "GestureFlow AI":
                    continue
                host = str(info.get("host") or addr[0])
                if host == "127.0.0.1" and addr[0] != "127.0.0.1":
                    host = addr[0]
                port = int(info.get("port", SHARE_PORT))
                name = str(info.get("name") or host)
                entry: dict = {"name": name, "host": host, "port": port}
                if info.get("pairing_code"):
                    entry["pairing_code"] = str(info["pairing_code"])
                if isinstance(info.get("grab"), dict):
                    entry["grab"] = info["grab"]
                devices[(host, port)] = entry
            except (ValueError, UnicodeError, json.JSONDecodeError):
                continue
    finally:
        sock.close()
    return sorted(devices.values(), key=lambda item: (item["name"], item["host"], item["port"]))


def send_file(host: str, port: int | str, code: str, path: str | Path, timeout: int = 150, *, encrypt: bool = True) -> str:
    """Send one user-selected file (AES-256-GCM encrypted by default) and wait for approval."""
    file_path = Path(path).expanduser().resolve(strict=True)
    if not file_path.is_file():
        raise ValueError("Select a file to share")
    size = file_path.stat().st_size
    if size <= 0 or size > MAX_FILE_BYTES:
        raise ValueError("Choose a file between 1 byte and 500 MB")
    normalized_host, port_num = _normalize_target(host, port)
    clean_code = code.strip()
    if not clean_code:
        raise ValueError("Enter the pairing code shown on the receiving device")

    wire_size = _share_encrypted_wire_size(size) if encrypt else size
    connection = http.client.HTTPConnection(normalized_host, port_num, timeout=timeout)
    try:
        connection.connect()
        _enable_keepalive(connection.sock)
        connection.putrequest("POST", "/share")
        connection.putheader("Host", f"{normalized_host}:{port_num}")
        connection.putheader("Content-Length", str(wire_size))
        connection.putheader("Content-Type", "application/octet-stream")
        connection.putheader("X-Share-Code", clean_code)
        connection.putheader("X-File-Name", quote(file_path.name, safe=""))
        if encrypt:
            connection.putheader("X-Share-Encrypted", SHARE_CIPHER_HEADER)
        write_error: OSError | None = None
        try:
            with file_path.open("rb") as source:
                if encrypt:
                    chunks = list(iter_encrypted_share_chunks(source, clean_code)) if size <= 4 * 1024 * 1024 else None
                    if chunks is not None:
                        first_payload = b"".join(chunks)
                        if len(first_payload) <= 512 * 1024:
                            connection.endheaders(message_body=first_payload)
                        else:
                            connection.endheaders()
                            for c in chunks:
                                connection.send(c)
                    else:
                        it = iter_encrypted_share_chunks(source, clean_code)
                        first_chunk = next(it, b"")
                        connection.endheaders(message_body=first_chunk or None)
                        for enc_chunk in it:
                            connection.send(enc_chunk)
                else:
                    first_chunk = source.read(1024 * 1024)
                    connection.endheaders(message_body=first_chunk or None)
                    while chunk := source.read(1024 * 1024):
                        connection.send(chunk)
        except OSError as exc:
            write_error = exc

        try:
            response = connection.getresponse()
            message = response.read(1024).decode("utf-8", errors="replace")
        except Exception as exc:
            raise RuntimeError(
                _friendly_network_error(normalized_host, port_num, write_error or exc)
            ) from exc

        if response.status != 200:
            raise RuntimeError(message or f"Receiver returned HTTP {response.status}")
        if write_error is not None:
            raise RuntimeError(_friendly_network_error(normalized_host, port_num, write_error))
        return message
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(_friendly_network_error(normalized_host, port_num, exc)) from exc
    finally:
        connection.close()


def send_gesture_state(
    host: str,
    port: int | str,
    code: str,
    state: str,
    filename: str,
    timeout: float = 1.5,
) -> None:
    """Notify a paired receiver that a selected file is being held or released."""
    if state not in {"holding", "released", "cancelled"}:
        raise ValueError("Invalid handoff state")
    normalized_host, port_num = _normalize_target(host, port)
    clean_code = code.strip()
    if not clean_code:
        raise ValueError("Enter the pairing code shown on the receiving device")

    body = json.dumps({"state": state, "filename": Path(filename).name}).encode("utf-8")
    connection = http.client.HTTPConnection(normalized_host, port_num, timeout=timeout)
    try:
        connection.request(
            "POST",
            "/gesture",
            body=body,
            headers={
                "Content-Type": "application/json",
                "Content-Length": str(len(body)),
                "X-Share-Code": clean_code,
            },
        )
        response = connection.getresponse()
        message = response.read(1024).decode("utf-8", errors="replace")
        if response.status != 200:
            raise RuntimeError(message or f"Receiver returned HTTP {response.status}")
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(_friendly_network_error(normalized_host, port_num, exc)) from exc
    finally:
        connection.close()


def pull_grabbed_file(
    host: str,
    port: int | str,
    code: str,
    destination_dir: str | Path,
    *,
    timeout: int = 120,
    encrypt: bool = True,
) -> Path:
    """Pull a grabbed file from another device over LAN (AES-256-GCM encrypted by default)."""
    normalized_host, port_num = _normalize_target(host, port)
    clean_code = code.strip()
    if not clean_code:
        raise ValueError("Enter the pickup code shown on the grabbing laptop")

    dest_root = Path(destination_dir).expanduser()
    dest_root.mkdir(parents=True, exist_ok=True)
    staged = dest_root / f".incoming-{secrets.token_hex(12)}.part"

    connection = http.client.HTTPConnection(normalized_host, port_num, timeout=timeout)
    try:
        connection.connect()
        _enable_keepalive(connection.sock)
        headers = {"X-Share-Code": clean_code}
        if encrypt:
            headers["X-Share-Encrypted"] = SHARE_CIPHER_HEADER
        connection.request("GET", "/grab", headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            msg = response.read(1024).decode("utf-8", errors="replace").strip()
            raise RuntimeError(msg or f"Remote device returned HTTP {response.status}")

        raw_name = unquote(response.getheader("X-File-Name", "grabbed-file"))
        safe_name = sanitize_filename(raw_name)
        resp_enc = (response.getheader("X-Share-Encrypted") or "").strip().lower() == SHARE_CIPHER_HEADER
        if encrypt and not resp_enc:
            raise RuntimeError("Remote receiver refused encrypted transfer")
        try:
            expected_size = int(response.getheader("Content-Length", "0"))
        except ValueError:
            expected_size = 0
        max_wire = _share_encrypted_wire_size(MAX_FILE_BYTES) if resp_enc else MAX_FILE_BYTES
        if expected_size > max_wire:
            raise RuntimeError(f"Grabbed file exceeds {MAX_FILE_BYTES // (1024 * 1024)} MB limit")

        if resp_enc:
            with staged.open("xb") as out:
                decrypt_share_stream_to_file(
                    response,
                    out,
                    clean_code,
                    declared_wire_size=expected_size if expected_size > 0 else None,
                )
        else:
            written = 0
            with staged.open("xb") as out:
                while chunk := response.read(256 * 1024):
                    written += len(chunk)
                    if written > MAX_FILE_BYTES:
                        raise RuntimeError(f"Grabbed file exceeds {MAX_FILE_BYTES // (1024 * 1024)} MB limit")
                    out.write(chunk)
            if written <= 0 or (expected_size > 0 and written != expected_size):
                raise RuntimeError("Incomplete file download during Air-Grab transfer")

        final_dest = _available_destination(dest_root / safe_name)
        os.replace(staged, final_dest)
        return final_dest
    except RuntimeError:
        staged.unlink(missing_ok=True)
        raise
    except Exception as exc:
        staged.unlink(missing_ok=True)
        raise RuntimeError(_friendly_network_error(normalized_host, port_num, exc)) from exc
    finally:
        connection.close()


def _available_destination(path: Path) -> Path:
    if not path.exists():
        return path
    for index in range(1, 10_000):
        candidate = path.with_name(f"{path.stem} ({index}){path.suffix}")
        if not candidate.exists():
            return candidate
    raise OSError("Too many files with this name already exist")


def _address_rank(ip: str) -> tuple[int, str]:
    """Rank LAN IPv4 addresses so real Wi-Fi/Ethernet subnets beat virtual NICs."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return (99, ip)
    if addr.is_loopback or addr.is_link_local or not isinstance(addr, ipaddress.IPv4Address):
        return (90, ip)
    if ip.startswith("192.168.56."):  # VirtualBox Host-Only adapter
        return (50, ip)
    if ip.startswith("192.168."):
        return (0, ip)
    if ip.startswith("10."):
        return (1, ip)
    if addr.is_private:
        return (2, ip)
    return (10, ip)


def _all_local_addresses() -> list[str]:
    ips: set[str] = set()
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 80))
        ip = str(probe.getsockname()[0])
        if ip and not ip.startswith("127."):
            ips.add(ip)
    except OSError:
        pass
    finally:
        probe.close()

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            try:
                addr = ipaddress.ip_address(ip)
            except ValueError:
                continue
            if not addr.is_loopback and not addr.is_link_local:
                ips.add(ip)
    except OSError:
        pass
    return sorted(ips, key=_address_rank)


def _address_for_peer(peer_ip: str) -> str:
    """Return the exact local NIC IP address that routes to ``peer_ip``."""
    if not peer_ip or peer_ip.startswith("127."):
        return _local_address()
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect((peer_ip, 9))
        ip = str(probe.getsockname()[0])
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        probe.close()
    return _local_address()


def _local_address() -> str:
    candidates = _all_local_addresses()
    if candidates:
        return candidates[0]
    return "127.0.0.1"


def has_windows_firewall_rules(port: int = SHARE_PORT) -> bool:
    """Return True if Windows Defender Firewall inbound rules exist for LAN sharing."""
    if os.name != "nt":
        return True
    import subprocess

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    rule_name = f"GestureFlow AI Share TCP {int(port)}"
    try:
        res = subprocess.run(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule_name}"],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=creation_flags,
        )
        return res.returncode == 0
    except Exception:
        return False


def allow_windows_firewall_rules(port: int = SHARE_PORT) -> tuple[bool, str]:
    """Request standard Windows UAC elevation to allow inbound LAN file receiving."""
    if os.name != "nt":
        return True, "Firewall rules are not needed on this OS."
    import subprocess

    tcp_rule = f"GestureFlow AI Share TCP {int(port)}"
    udp_rule = f"GestureFlow AI Share UDP {DISCOVERY_PORT}"
    cmd = (
        f'netsh advfirewall firewall delete rule name="{tcp_rule}" >nul 2>&1 & '
        f'netsh advfirewall firewall delete rule name="{udp_rule}" >nul 2>&1 & '
        f'netsh advfirewall firewall add rule name="{tcp_rule}" dir=in action=allow '
        f'protocol=TCP localport={int(port)} profile=any & '
        f'netsh advfirewall firewall add rule name="{udp_rule}" dir=in action=allow '
        f'protocol=UDP localport={DISCOVERY_PORT} profile=any'
    )
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    ps = (
        "$p = Start-Process -FilePath 'cmd.exe' "
        f"-ArgumentList '/c {cmd.replace(chr(39), chr(39)*2)}' "
        "-Verb RunAs -WindowStyle Hidden -Wait -PassThru; "
        "exit $p.ExitCode"
    )
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=creation_flags,
        )
        if res.returncode == 0 and has_windows_firewall_rules(port):
            return True, f"Windows Firewall now allows incoming LAN transfers on TCP {port} & UDP {DISCOVERY_PORT}."
        return False, "Firewall permission was cancelled or failed."
    except Exception as exc:
        return False, f"Could not update Windows Firewall: {exc}"
