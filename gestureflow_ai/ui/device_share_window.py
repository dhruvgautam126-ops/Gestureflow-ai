"""Consent-first file sharing window for nearby GestureFlow AI devices."""

from __future__ import annotations

import os
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from gestureflow_ai.air_grab import (
    dismiss_foreground_window,
    inspect_active_foreground_target,
)
from gestureflow_ai.device_sharing import (
    APPROVAL_TIMEOUT_SECONDS,
    SHARE_PORT,
    DeviceShareReceiver,
    _all_local_addresses,
    allow_windows_firewall_rules,
    check_receiver,
    discover_receivers,
    has_windows_firewall_rules,
    pull_grabbed_file,
    send_file,
    send_gesture_state,
    sync_peer_status,
)


BG = "#070d18"
CARD = "#0f2038"
CARD_ALT = "#152c4a"
BORDER = "#3b6b99"
TEXT = "#f0f7ff"
MUTED = "#8fb3d4"
ACCENT = "#22d3ee"
GREEN = "#34d399"
AMBER = "#fbbf24"
RED = "#fb7185"
AUTO_SYNC_INTERVAL_MS = 2000
AUTO_GESTURE_COOLDOWN_SECONDS = 2.5


class DeviceShareWindow(tk.Toplevel):
    """UI for same-network Wi-Fi push transfer & MateBook-style Air-Grab handoff."""

    def __init__(self, parent, *, on_arm=None, on_caption=None):
        super().__init__(parent)
        self.parent = parent
        self._on_arm = on_arm
        self._on_caption = on_caption
        self.title("GestureFlow AI · Wi-Fi File Handoff")
        self.geometry("620x710")
        self.minsize(560, 640)
        self.configure(bg=BG)
        self.transient(parent)
        self.receiver = DeviceShareReceiver(allow_auto_grab_discovery=True)
        self.selected_file = tk.StringVar(value="No file selected")
        self.host = tk.StringVar()
        self.port = tk.StringVar(value=str(SHARE_PORT))
        self.code = tk.StringVar()
        self.status = tk.StringVar(
            value="Click Scan Wi-Fi once to connect IPs · Auto-sync (2s) & 2–3s Gesture Automation are ON."
        )
        self._show_code = tk.BooleanVar(value=True)
        self._auto_close_grabbed = tk.BooleanVar(value=False)
        self._auto_open_received = tk.BooleanVar(value=True)
        self._auto_gesture_handoff = tk.BooleanVar(value=True)
        self._poll_id = None
        self._sync_id = None
        self._closed = False
        self._sending = False
        self._send_results: queue.Queue[tuple[str, bool, str]] = queue.Queue()
        self._discovery_results: queue.Queue[list[dict]] = queue.Queue()
        self._discovered_devices: list[dict] = []
        self._connected_once = False
        self._last_connected_host = ""
        self._last_connected_port = SHARE_PORT
        self._last_connected_name = ""
        self._peer_has_grab = False
        self._peer_grab_filename = ""
        self._sync_in_flight = False
        self._sync_generation = 0
        self._sync_results: queue.Queue[tuple[int, str, int, dict | None]] = queue.Queue()
        self._force_code_reset = False
        self._gesture_jobs: queue.Queue[tuple] = queue.Queue()
        self._gesture_armed = False
        self._gesture_mode = "push"  # "push" | "grab" | "paste"
        self._armed_target: tuple[str, int, str, str] | None = None
        self._gesture_track_id = None
        self._gesture_waiting_for_open = False
        self._gesture_holding = False
        self._paste_waiting_for_fist = False
        self._direct_fist_hits = 0
        self._gesture_missing_since = None
        self._gesture_last_source_seq = None
        self._passive_last_gesture = "UNKNOWN"
        self._passive_last_action_at = 0.0
        self._pending_approval = None
        self.air_grab_arm_btn = None
        self.copy_details_button = None
        self.test_button = None
        self.toggle_code_btn = None
        self.gesture_button = None
        self.auto_handoff_button = None
        self.paste_gesture_button = None
        self._gesture_worker = threading.Thread(
            target=self._gesture_sender,
            name="GestureFlowShareSender",
            daemon=True,
        )
        self._gesture_worker.start()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._poll_id = self.after(150, self._poll_incoming)
        self.after(100, self._ensure_receiver_ready_for_auto)
        self._sync_id = self.after(AUTO_SYNC_INTERVAL_MS, self._auto_sync_tick)

    def _build(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("ShareOuter.TFrame", background=CARD)
        style.configure("ShareSub.TFrame", background=CARD_ALT)
        style.configure(
            "ShareTitle.TLabel",
            background=CARD,
            foreground=TEXT,
            font=("Segoe UI", 14, "bold"),
        )
        style.configure(
            "ShareSection.TLabel",
            background=CARD_ALT,
            foreground=ACCENT,
            font=("Segoe UI", 10, "bold"),
        )
        style.configure(
            "ShareText.TLabel",
            background=CARD,
            foreground=MUTED,
            font=("Segoe UI", 9),
        )
        style.configure(
            "ShareCardText.TLabel",
            background=CARD_ALT,
            foreground=TEXT,
            font=("Segoe UI", 9),
        )
        style.configure(
            "ShareCardMuted.TLabel",
            background=CARD_ALT,
            foreground=MUTED,
            font=("Segoe UI", 9),
        )
        style.configure(
            "ShareAccent.TLabel",
            background=CARD,
            foreground=ACCENT,
            font=("Segoe UI", 10, "bold"),
        )
        style.configure(
            "SharePrimary.TButton",
            background="#22d3ee",
            foreground="#051423",
            bordercolor="#a5f3fc",
            padding=(10, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "SharePrimary.TButton",
            background=[("active", "#67e8f9"), ("disabled", "#173252")],
            foreground=[("disabled", "#5c7d9e")],
        )
        style.configure(
            "ShareSecondary.TButton",
            background="#163050",
            foreground=TEXT,
            bordercolor=BORDER,
            padding=(9, 5),
            font=("Segoe UI", 9),
        )
        style.map(
            "ShareSecondary.TButton",
            background=[("active", "#20436e"), ("disabled", "#0e1d33")],
            foreground=[("disabled", "#4d6b8a")],
        )
        style.configure(
            "ShareAccept.TButton",
            background="#34d399",
            foreground="#052019",
            padding=(10, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map("ShareAccept.TButton", background=[("active", "#6ee7b7")])
        style.configure(
            "ShareDecline.TButton",
            background="#8e2438",
            foreground="#fff0f3",
            padding=(10, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map("ShareDecline.TButton", background=[("active", "#b32e47")])
        style.configure(
            "Share.TCheckbutton",
            background=CARD_ALT,
            foreground=MUTED,
            font=("Segoe UI", 8),
        )
        style.map(
            "Share.TCheckbutton",
            background=[("active", CARD_ALT)],
            foreground=[("active", TEXT)],
        )

        outer = ttk.Frame(self, style="ShareOuter.TFrame", padding=16)
        outer.pack(fill="both", expand=True, padx=12, pady=12)
        outer.columnconfigure(0, weight=1)

        ttk.Label(
            outer,
            text="Wi-Fi Air-Grab & File Handoff",
            style="ShareTitle.TLabel",
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            outer,
            text="Click Scan Wi-Fi once to connect laptops. Show Open Hand → Closed Fist to grab, then Closed Fist → Open Hand on the other laptop to auto-import (syncs every 2s).",
            style="ShareText.TLabel",
            wraplength=560,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(3, 10))

        # --- Air-Grab Pickup card (Zero-button automatic gesture grab) ---
        grab_card = ttk.Frame(outer, style="ShareSub.TFrame", padding=12)
        grab_card.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        grab_card.columnconfigure(0, weight=1)

        ttk.Label(
            grab_card,
            text="AIR-GRAB FROM THIS LAPTOP (OPEN HAND → CLOSED FIST)",
            style="ShareSection.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))
        ttk.Checkbutton(
            grab_card,
            text="Close grabbed app",
            variable=self._auto_close_grabbed,
            style="Share.TCheckbutton",
        ).grid(row=0, column=1, sticky="e")

        self.grab_details = ttk.Label(
            grab_card,
            text="Auto-armed every 2–3s. Switch to any open file/page (or choose one) and show Open Hand → Closed Fist.",
            style="ShareCardText.TLabel",
            wraplength=550,
            justify="left",
        )
        self.grab_details.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 2))

        # --- Receive / Auto-Import section ---
        recv_card = ttk.Frame(outer, style="ShareSub.TFrame", padding=12)
        recv_card.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        recv_card.columnconfigure(0, weight=1)

        ttk.Label(
            recv_card,
            text="RECEIVE / AUTO-IMPORT ON THIS LAPTOP",
            style="ShareSection.TLabel",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))

        self.receiver_details = ttk.Label(
            recv_card,
            text=(
                "Starting receiver…\n"
                f"Save folder: {self.receiver.receive_directory}"
            ),
            style="ShareCardText.TLabel",
            wraplength=550,
            justify="left",
        )
        self.receiver_details.grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(0, 6)
        )

        recv_btns = ttk.Frame(recv_card, style="ShareSub.TFrame")
        recv_btns.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.receiver_button = ttk.Button(
            recv_btns,
            text="Start receiving",
            command=self._toggle_receiver,
            style="SharePrimary.TButton",
        )
        self.receiver_button.pack(side="left")
        ttk.Button(
            recv_btns,
            text="Open received",
            command=self._open_received_folder,
            style="ShareSecondary.TButton",
        ).pack(side="left", padx=(8, 0))
        if os.name == "nt":
            self.firewall_button = ttk.Button(
                recv_btns,
                text="Allow Firewall",
                command=self._allow_firewall,
                style="ShareSecondary.TButton",
            )
            self.firewall_button.pack(side="left", padx=(8, 0))
        else:
            self.firewall_button = None
        ttk.Checkbutton(
            recv_btns,
            text="Auto-open file",
            variable=self._auto_open_received,
            style="Share.TCheckbutton",
        ).pack(side="right")

        self.remote_status = ttk.Label(
            recv_card,
            text="No remote handoff in progress.",
            style="ShareCardMuted.TLabel",
            wraplength=550,
        )
        self.remote_status.grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(6, 0)
        )

        # Inline non-blocking incoming file consent banner (hidden when idle)
        self.approval_frame = ttk.Frame(recv_card, style="ShareOuter.TFrame", padding=10)
        self.approval_frame.columnconfigure(0, weight=1)
        self.approval_label = ttk.Label(
            self.approval_frame,
            text="",
            style="ShareAccent.TLabel",
            wraplength=360,
            justify="left",
        )
        self.approval_label.grid(row=0, column=0, sticky="w")
        approval_btns = ttk.Frame(self.approval_frame, style="ShareOuter.TFrame")
        approval_btns.grid(row=0, column=1, sticky="e", padx=(8, 0))
        ttk.Button(
            approval_btns,
            text="Accept",
            command=lambda: self._decide_pending(True),
            style="ShareAccept.TButton",
        ).pack(side="left")
        ttk.Button(
            approval_btns,
            text="Decline",
            command=lambda: self._decide_pending(False),
            style="ShareDecline.TButton",
        ).pack(side="left", padx=(6, 0))

        # --- Connect / Wi-Fi Search & 2s Auto-Sync card ---
        send_card = ttk.Frame(outer, style="ShareSub.TFrame", padding=12)
        send_card.grid(row=4, column=0, sticky="ew", pady=(0, 8))
        send_card.columnconfigure(1, weight=1)

        ttk.Label(
            send_card,
            text="CONNECT OVER WI-FI (AUTO-SYNC EVERY 2s)",
            style="ShareSection.TLabel",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))

        ttk.Label(
            send_card,
            textvariable=self.selected_file,
            style="ShareCardText.TLabel",
            wraplength=340,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 6))
        file_btns = ttk.Frame(send_card, style="ShareSub.TFrame")
        file_btns.grid(row=1, column=2, sticky="e", pady=(0, 6))
        ttk.Button(
            file_btns,
            text="Choose file",
            command=self._choose_file,
            style="ShareSecondary.TButton",
        ).pack(side="left")
        self.send_button = ttk.Button(
            file_btns,
            text="Push file",
            command=self._send,
            style="ShareSecondary.TButton",
        )
        self.send_button.pack(side="left", padx=(6, 0))

        # Nearby Wi-Fi / LAN search row (kept!)
        self.discovered_var = tk.StringVar(value="Scan Wi-Fi or enter IP manually")
        self.discovered_combo = ttk.Combobox(
            send_card,
            textvariable=self.discovered_var,
            state="readonly",
            values=("Scan Wi-Fi or enter IP manually",),
        )
        self.discovered_combo.grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(0, 6)
        )
        self.discovered_combo.bind("<<ComboboxSelected>>", self._apply_discovered_device)
        self.scan_button = ttk.Button(
            send_card,
            text="Scan Wi-Fi",
            command=self._scan_lan,
            style="SharePrimary.TButton",
        )
        self.scan_button.grid(row=2, column=2, sticky="ew", padx=(8, 0), pady=(0, 6))

        ttk.Label(send_card, text="Device IP", style="ShareCardMuted.TLabel").grid(
            row=3, column=0, sticky="w", padx=(0, 10), pady=3
        )
        self.host_entry = ttk.Entry(send_card, textvariable=self.host)
        self.host_entry.grid(row=3, column=1, columnspan=2, sticky="ew", pady=3)
        self.host_entry.bind("<Return>", self._on_host_edited)
        self.host_entry.bind("<FocusOut>", self._on_host_edited)

        ttk.Label(send_card, text="Port", style="ShareCardMuted.TLabel").grid(
            row=4, column=0, sticky="w", padx=(0, 10), pady=3
        )
        self.port_entry = ttk.Entry(send_card, textvariable=self.port)
        self.port_entry.grid(row=4, column=1, columnspan=2, sticky="ew", pady=3)

        ttk.Label(send_card, text="Pairing / Pickup code", style="ShareCardMuted.TLabel").grid(
            row=5, column=0, sticky="w", padx=(0, 10), pady=3
        )
        self.code_entry = ttk.Entry(send_card, textvariable=self.code)
        self.code_entry.grid(row=5, column=1, columnspan=2, sticky="ew", pady=3)

        ttk.Label(
            send_card,
            text="Automation ON (2–3s): IP & pairing/pickup code reset automatically every 2s once connected.",
            style="ShareCardMuted.TLabel",
            wraplength=550,
            justify="left",
        ).grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))

        self.status_label = ttk.Label(
            outer,
            textvariable=self.status,
            style="ShareAccent.TLabel",
            wraplength=560,
            justify="left",
        )
        self.status_label.grid(row=5, column=0, sticky="ew", pady=(4, 0))

    def _toggle_code_visibility(self) -> None:
        visible = not self._show_code.get()
        self._show_code.set(visible)
        self.code_entry.configure(show="" if visible else "*")
        if self.toggle_code_btn is not None:
            self.toggle_code_btn.configure(text="Hide" if visible else "Show")

    def _copy_pairing_info(self) -> None:
        if not self.receiver.running:
            return
        details = f"IP: {self.receiver.address} | Port: {self.receiver.port} | Code: {self.receiver.code}"
        try:
            self.clipboard_clear()
            self.clipboard_append(details)
            self.status.set(f"Copied to clipboard: {details}")
        except tk.TclError:
            self.status.set(details)

    def _change_receive_folder(self) -> None:
        selected = filedialog.askdirectory(
            parent=self,
            title="Select folder for received files",
            initialdir=str(self.receiver.receive_directory),
        )
        if not selected:
            return
        self.receiver.receive_directory = Path(selected)
        if self.receiver.running:
            self.receiver_details.configure(
                text=(
                    f"Receiver READY · IP {self.receiver.address} · Port {self.receiver.port}\n"
                    f"Pairing code: {self.receiver.code}\n"
                    f"Save folder: {self.receiver.receive_directory}"
                )
            )
        else:
            self.receiver_details.configure(
                text=(
                    "Receiver is OFF.\n"
                    f"Save folder: {self.receiver.receive_directory}"
                )
            )
        self.status.set(f"Received files will save to: {self.receiver.receive_directory}")

    def _scan_lan(self) -> None:
        self.scan_button.configure(state="disabled", text="Scanning…")
        self.status.set("Scanning local Wi-Fi for active GestureFlow AI receivers…")

        def work():
            found = discover_receivers(timeout=1.2)
            self._discovery_results.put(found)

        threading.Thread(target=work, name="GestureFlowLANScan", daemon=True).start()

    def _on_host_edited(self, _event=None) -> None:
        host = self.host.get().strip()
        if not host:
            return
        self._sync_generation += 1
        self._sync_connected_peer(force_reset=True)

    def _apply_discovered_device(self, _event=None) -> None:
        selection = self.discovered_combo.current()
        if 0 <= selection < len(self._discovered_devices):
            dev = self._discovered_devices[selection]
            host = str(dev["host"]).strip()
            port = int(dev["port"])
            self._sync_generation += 1
            self._connected_once = True
            self._last_connected_host = host
            self._last_connected_port = port
            self._last_connected_name = str(dev.get("name") or host)
            self.host.set(host)
            self.port.set(str(port))
            self._apply_sync_info(dev, force_reset=True)

    def _apply_sync_info(self, info: dict, *, force_reset: bool = False) -> None:
        host = str(info.get("host") or self._last_connected_host or self.host.get().strip()).strip()
        port = int(info.get("port", self._last_connected_port or SHARE_PORT))
        name = str(info.get("name") or host).strip()
        if host:
            self._connected_once = True
            self._last_connected_host = host
            self._last_connected_port = port
            self._last_connected_name = name
            if not self.host.get().strip():
                self.host.set(host)
        try:
            focused = self.focus_get()
        except tk.TclError:
            focused = None
        if focused is not getattr(self, "port_entry", None):
            if self.port.get().strip() != str(port):
                self.port.set(str(port))

        grab = info.get("grab") if isinstance(info.get("grab"), dict) else None
        if grab:
            self._peer_has_grab = True
            self._peer_grab_filename = str(grab.get("filename", "")).strip()
            target_code = str(grab.get("auto_code") or info.get("pairing_code") or "").strip()
        else:
            self._peer_has_grab = False
            self._peer_grab_filename = ""
            target_code = str(info.get("pairing_code") or "").strip()

        code_changed = bool(target_code) and (self.code.get().strip() != target_code)
        if target_code and (force_reset or focused is not getattr(self, "code_entry", None)):
            if code_changed or force_reset:
                self.code.set(target_code)
        self._force_code_reset = False

        if self._sending:
            return
        if self._peer_has_grab and target_code:
            self.status.set(
                f"Auto-synced (2s) with {name} · Holding '{self._peer_grab_filename}' · Code {target_code} ready. Show Closed Fist → Open Hand to import!"
            )
            if force_reset or code_changed:
                self._emit_caption(
                    f"READY TO IMPORT · {self._peer_grab_filename}",
                    f"Open hand to import from {name}",
                    False,
                )
        elif target_code:
            self.status.set(
                f"Auto-synced (2s) with {name} ({host}:{port}) · Pairing code refreshed ({target_code})."
            )
        else:
            self.status.set(
                f"Connected to {name} ({host}:{port}). Open Hand → Closed Fist to Grab, Closed Fist → Open Hand to Import."
            )

    def _sync_connected_peer(self, *, force_reset: bool = False) -> None:
        if self._closed or self._sync_in_flight:
            return
        try:
            focused = self.focus_get()
        except tk.TclError:
            focused = None
        if focused is getattr(self, "host_entry", None) and not force_reset:
            return
        target_host = self.host.get().strip() or (
            self._last_connected_host if self._connected_once else ""
        )
        if not target_host:
            return
        try:
            target_port = int(self.port.get().strip() or str(self._last_connected_port or SHARE_PORT))
            if not 1 <= target_port <= 65535:
                target_port = SHARE_PORT
        except ValueError:
            target_port = self._last_connected_port or SHARE_PORT

        if force_reset:
            self._force_code_reset = True
        self._sync_in_flight = True
        gen = self._sync_generation

        def work():
            info = sync_peer_status(target_host, target_port, timeout=1.0)
            self._sync_results.put((gen, target_host, target_port, info))

        threading.Thread(target=work, name="GestureFlowAutoSync", daemon=True).start()

    def _auto_sync_tick(self) -> None:
        if self._closed or not self.winfo_exists():
            return
        self._sync_connected_peer(force_reset=False)
        self._sync_id = self.after(AUTO_SYNC_INTERVAL_MS, self._auto_sync_tick)

    def _test_connection(self) -> None:
        host = self.host.get().strip()
        port = self.port.get().strip()
        if not host:
            messagebox.showinfo("Enter IP", "Enter the receiving device's IP first.", parent=self)
            return
        if self.test_button is not None:
            self.test_button.configure(state="disabled", text="Testing…")
        self.status.set(f"Checking receiver at {host}:{port or SHARE_PORT}…")

        def work():
            try:
                ok, msg = check_receiver(host, port or str(SHARE_PORT), timeout=3.0)
            except Exception as exc:
                ok, msg = False, str(exc)
            self._send_results.put(("check", ok, msg))

        threading.Thread(target=work, name="GestureFlowLinkCheck", daemon=True).start()

    def _choose_file(self) -> None:
        path = filedialog.askopenfilename(parent=self, title="Choose a file to share")
        if path:
            self.selected_file.set(path)
            self.status.set(
                f"Selected {Path(path).name}. Connect over Scan Wi-Fi or click 'Push file'."
            )

    def _copy_grab_info(self) -> None:
        grab = self.receiver.current_grabbed_info()
        if not grab or not self.receiver.running:
            self.status.set("Nothing is currently held in Air-Grab.")
            return
        details = f"IP: {self.receiver.address} | Port: {self.receiver.port} | Pickup Code: {grab['code']} | File: {grab['filename']}"
        try:
            self.clipboard_clear()
            self.clipboard_append(details)
            self.status.set(f"Copied Air-Grab code to clipboard: {details}")
        except tk.TclError:
            self.status.set(details)

    def _toggle_air_grab_arm(self) -> None:
        if self._gesture_armed and self._gesture_mode == "grab":
            self._cancel_gesture_handoff("Air-Grab cancelled.")
            return
        if self._on_arm is not None and not self._on_arm():
            messagebox.showinfo(
                "Start camera detection",
                "Turn on the camera and start hand detection before arming Air-Grab.",
                parent=self,
            )
            return
        self._cancel_gesture_handoff("Arming Air-Grab…")
        self._gesture_mode = "grab"
        self._armed_target = ("", 0, "", "")
        self._gesture_armed = True
        self._gesture_track_id = None
        self._gesture_waiting_for_open = True
        self._gesture_holding = False
        self._paste_waiting_for_fist = False
        self._direct_fist_hits = 0
        self._gesture_missing_since = None
        self._gesture_last_source_seq = None
        self._passive_last_gesture = "UNKNOWN"
        self._passive_last_action_at = 0.0
        if self.air_grab_arm_btn is not None:
            self.air_grab_arm_btn.configure(text="Cancel Air-Grab")
        self.status.set(
            "Air-Grab armed! Switch to any open file/page and show OPEN HAND → CLOSED FIST."
        )

    def _perform_air_grab(self, *, prefer_selected: bool = False) -> None:
        sel = self.selected_file.get()
        selected_is_valid = sel != "No file selected" and Path(sel).is_file()
        if prefer_selected and selected_is_valid:
            target_path = Path(sel)
            target_title = target_path.name
            target_hwnd = 0
            can_close = False
        else:
            grabbed = inspect_active_foreground_target()
            if grabbed is None or (not grabbed.can_close_window and selected_is_valid):
                if selected_is_valid:
                    target_path = Path(sel)
                    target_title = target_path.name
                    target_hwnd = 0
                    can_close = False
                else:
                    self.status.set(
                        "Open a file/page or select a file first before grabbing."
                    )
                    return
            else:
                target_path = grabbed.path
                target_title = grabbed.title
                target_hwnd = grabbed.hwnd
                can_close = grabbed.can_close_window

        try:
            addr, port, code, fname = self.receiver.hold_grabbed_file(
                target_path, title=target_title
            )
        except Exception as exc:
            self.status.set(f"Could not hold grabbed file: {exc}")
            return

        if can_close and self._auto_close_grabbed.get():
            dismiss_foreground_window(target_hwnd)

        self.grab_details.configure(
            text=(
                f"HELD READY: {fname}\n"
                f"Pickup Code: {code}   ·   IP: {addr}:{port}\n"
                "Auto-sync (2s): Connected Wi-Fi laptop resets code automatically — open your fist there to import!"
            )
        )
        self.receiver_details.configure(
            text=(
                f"Receiver READY · IP {self.receiver.address} · Port {self.receiver.port}\n"
                f"Pairing code: {self.receiver.code}\n"
                f"Save folder: {self.receiver.receive_directory}"
            )
        )
        self.receiver_button.configure(text="Stop receiving")
        if self.copy_details_button is not None:
            self.copy_details_button.configure(state="normal")
        self.status.set(
            f"Grabbed '{fname}'! Code: {code} (IP {addr}:{port}). Open fist on Laptop B to import."
        )
        self._emit_caption(
            f"AIR-GRABBED · {fname}",
            f"Ready on {addr}:{port} · Open hand on Laptop B to import",
            True,
        )
        try:
            if self.winfo_exists() and self.winfo_viewable():
                self.lift()
        except tk.TclError:
            pass

    def _toggle_paste_gesture_arm(self) -> None:
        if self._gesture_armed and self._gesture_mode == "paste":
            self._cancel_gesture_handoff("Paste gesture cancelled.")
            return
        if self._sending:
            return
        try:
            port = int(self.port.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Check port", "Enter a valid port (1–65535).", parent=self)
            return
        host = self.host.get().strip()
        code = self.code.get().strip()
        if not host or not code:
            messagebox.showinfo(
                "Enter sender IP & code",
                "Scan Wi-Fi or enter the grabbing laptop's IP and Pickup Code first.",
                parent=self,
            )
            return
        if self._on_arm is not None and not self._on_arm():
            messagebox.showinfo(
                "Start camera detection",
                "Turn on the camera and start hand detection before arming paste.",
                parent=self,
            )
            return
        self._cancel_gesture_handoff("Arming paste gesture…")
        self._gesture_mode = "paste"
        self._armed_target = (host, port, code, "")
        self._gesture_armed = True
        self._gesture_track_id = None
        self._gesture_waiting_for_open = False
        self._gesture_holding = False
        self._paste_waiting_for_fist = True
        self._direct_fist_hits = 0
        self._gesture_missing_since = None
        self._gesture_last_source_seq = None
        self._passive_last_gesture = "UNKNOWN"
        self._passive_last_action_at = 0.0
        if self.paste_gesture_button is not None:
            self.paste_gesture_button.configure(text="Cancel Paste")
        self.status.set(
            "Paste armed! Show CLOSED FIST and open into OPEN HAND to download & open the file."
        )
        self._preflight_check_target(host, port)

    def _paste_now(self) -> None:
        if self._sending:
            return
        try:
            port = int(self.port.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Check port", "Enter a valid port (1–65535).", parent=self)
            return
        host = self.host.get().strip()
        code = self.code.get().strip()
        if not host or not code:
            messagebox.showinfo(
                "Enter sender IP & code",
                "Scan Wi-Fi to pick the holding laptop and enter its Pickup Code.",
                parent=self,
            )
            return
        self._start_pull_transfer(host, port, code)

    def _emit_caption(self, primary: str, secondary: str, picked: bool = False) -> None:
        if self._on_caption is not None:
            try:
                self._on_caption(primary, secondary, picked)
            except Exception:
                pass

    def _start_pull_transfer(self, host: str, port: int, code: str) -> None:
        if self._sending:
            return
        self._sending = True
        self.send_button.configure(state="disabled")
        self.status.set(f"Importing file from {host}:{port}…")
        self._emit_caption("IMPORTING FILE…", f"Receiving from {host}:{port}", True)

        def work():
            try:
                saved = pull_grabbed_file(
                    host, port, code, self.receiver.receive_directory
                )
                self._send_results.put(("pull", True, str(saved)))
            except Exception as exc:
                self._send_results.put(("pull", False, str(exc)))

        threading.Thread(target=work, name="GestureFlowAirPull", daemon=True).start()

    def _preflight_check_target(self, host: str, port: int) -> None:
        def work():
            try:
                ok, msg = check_receiver(host, port, timeout=1.5)
            except Exception as exc:
                ok, msg = False, str(exc)
            if not ok:
                self._send_results.put(("preflight_warn", False, msg))

        threading.Thread(target=work, name="GestureFlowPreflight", daemon=True).start()

    def _validated_target(self) -> tuple[str, int, str, str] | None:
        path = self.selected_file.get()
        if path == "No file selected" or not Path(path).is_file():
            messagebox.showinfo(
                "Choose a file",
                "Choose an existing file before sending or arming hand transfer.",
                parent=self,
            )
            return None
        try:
            port = int(self.port.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Check the port", "Enter a valid port (1–65535).", parent=self)
            return None
        host = self.host.get().strip()
        code = self.code.get().strip()
        if not host or not code:
            messagebox.showinfo(
                "Pair with a device",
                "Enter the receiving device IP and pairing code.",
                parent=self,
            )
            return None
        return host, port, code, path

    def _toggle_gesture_handoff(self) -> None:
        if self._gesture_armed and self._gesture_mode == "push":
            self._cancel_gesture_handoff("Gesture handoff cancelled.")
            return
        if self._sending:
            return
        target = self._validated_target()
        if target is None:
            return
        if self._on_arm is not None and not self._on_arm():
            messagebox.showinfo(
                "Start camera detection",
                "Turn on the camera and start hand detection before arming transfer.",
                parent=self,
            )
            return
        self._cancel_gesture_handoff("Arming push transfer…")
        self._gesture_mode = "push"
        self._armed_target = target
        self._gesture_armed = True
        self._gesture_track_id = None
        self._gesture_waiting_for_open = True
        self._gesture_holding = False
        self._paste_waiting_for_fist = False
        self._direct_fist_hits = 0
        self._gesture_missing_since = None
        self._gesture_last_source_seq = None
        self._passive_last_gesture = "UNKNOWN"
        self._passive_last_action_at = 0.0
        if self.gesture_button is not None:
            self.gesture_button.configure(text="Cancel hand push")
        self.status.set("Show OPEN HAND → close into CLOSED FIST to hold the file.")
        self._preflight_check_target(target[0], target[1])

    def _toggle_auto_handoff(self) -> None:
        enabled = not self._auto_gesture_handoff.get()
        self._auto_gesture_handoff.set(enabled)
        if self.auto_handoff_button is not None:
            self.auto_handoff_button.configure(
                text="Auto Fist→Open: ON" if enabled else "Auto Fist→Open: OFF"
            )
        self.status.set(
            "Automated Fist→Open handoff ON (every 2–3s)."
            if enabled
            else "Automated Fist→Open handoff paused."
        )

    def _ensure_receiver_ready_for_auto(self) -> bool:
        """Verify the File Receiver window is open and listening on the LAN."""
        try:
            if self._closed or not self.winfo_exists():
                return False
        except tk.TclError:
            return False
        if not self.receiver.running:
            try:
                address, port, code = self.receiver.start(allow_port_fallback=True)
                self.receiver_button.configure(text="Stop receiving")
                if self.copy_details_button is not None:
                    self.copy_details_button.configure(state="normal")
                all_ips = [ip for ip in _all_local_addresses() if ip != address]
                alt_line = f"\nOther LAN IPs: {', '.join(all_ips[:3])}" if all_ips else ""
                fw_ok = has_windows_firewall_rules(port)
                fw_line = (
                    ""
                    if fw_ok
                    else "\nFirewall note: Click 'Allow Firewall' if another laptop cannot reach this IP."
                )
                self.receiver_details.configure(
                    text=(
                        f"Receiver READY · IP {address} · Port {port}{alt_line}\n"
                        f"Pairing code: {code}\n"
                        f"Save folder: {self.receiver.receive_directory}{fw_line}"
                    )
                )
            except OSError:
                return False
        return True

    def _process_passive_auto_handoff(self, candidates, tracks) -> None:
        """Zero-button Open/Close hand automation every 2–3 seconds once connected."""
        if not self._auto_gesture_handoff.get() or self._sending:
            return
        pairs = list(zip(candidates or (), tracks or ()))
        if not pairs:
            return
        best = max(pairs, key=lambda pair: float(getattr(pair[0], "quality", 0.0)))
        gesture = self._normalized_pair_gesture(best)
        if gesture not in ("OPEN HAND", "CLOSED FIST"):
            return

        now = time.monotonic()
        prev = self._passive_last_gesture
        self._passive_last_gesture = gesture
        if (now - self._passive_last_action_at) < AUTO_GESTURE_COOLDOWN_SECONDS:
            return

        host = self.host.get().strip() or (
            self._last_connected_host if self._connected_once else ""
        )
        code = self.code.get().strip()
        try:
            port = int(self.port.get().strip() or str(self._last_connected_port or SHARE_PORT))
            if not 1 <= port <= 65535:
                port = SHARE_PORT
        except ValueError:
            port = SHARE_PORT

        # Laptop B (Connected to Laptop A holding a file): Closed Fist -> Open Hand
        # Verifies receiver is open, port is valid, and pickup/pairing code matches,
        # then imports automatically and opens the Received folder.
        if host and prev == "CLOSED FIST" and gesture == "OPEN HAND":
            if not self._ensure_receiver_ready_for_auto():
                self.status.set("Receiver not ready for automated import.")
                return
            if not code:
                for dev in self._discovered_devices:
                    if dev.get("host") == host and int(dev.get("port", SHARE_PORT)) == port:
                        grab = dev.get("grab") or {}
                        auto_code = str(grab.get("auto_code") or dev.get("pairing_code") or "").strip()
                        if auto_code:
                            code = auto_code
                            self.code.set(code)
                            break
            if not code:
                self._sync_connected_peer(force_reset=True)
                self.status.set(
                    f"Port {port} checked — syncing live Pickup/Pairing code from {host}…"
                )
                return
            self._passive_last_action_at = now
            self.status.set(
                f"Verified Receiver, Port {port} & Code — importing from {host}:{port}…"
            )
            self._start_pull_transfer(host, port, code)
            return

        # Laptop A (Source): Open Hand -> Closed Fist grabs active/selected file.
        # Skip local grab while connected peer is actively holding a file ready to import.
        if prev == "OPEN HAND" and gesture == "CLOSED FIST" and not (host and self._peer_has_grab):
            self._passive_last_action_at = now
            self._perform_air_grab(prefer_selected=True)

    @staticmethod
    def _normalized_pair_gesture(pair) -> str:
        candidate, track = pair
        gesture = str(getattr(track, "stable_gesture", "UNKNOWN") or "UNKNOWN").upper().replace("_", " ")
        if gesture == "UNKNOWN":
            gesture = str(getattr(candidate, "gesture", "UNKNOWN") or "UNKNOWN").upper().replace("_", " ")
        return gesture

    def process_hand_gestures(self, candidates, tracks, source_seq=None) -> None:
        """Consume gestures from one sticky hand track across push / grab / paste modes."""
        if source_seq is not None:
            if source_seq == self._gesture_last_source_seq:
                return
            self._gesture_last_source_seq = source_seq

        if not self._gesture_armed or self._armed_target is None:
            self._process_passive_auto_handoff(candidates, tracks)
            return

        host, port, code, path = self._armed_target
        pairs = list(zip(candidates or (), tracks or ()))
        waiting_for_initial = (
            self._gesture_waiting_for_open
            if self._gesture_mode in ("grab", "push")
            else self._paste_waiting_for_fist
        )
        expected_initial = {
            "grab": ("OPEN HAND", "CLOSED FIST"),
            "paste": ("CLOSED FIST",),
            "push": ("OPEN HAND",),
        }.get(self._gesture_mode, ("OPEN HAND",))

        selected = None
        if self._gesture_track_id is not None:
            selected = next(
                (
                    (candidate, track)
                    for candidate, track in pairs
                    if getattr(track, "track_id", None) == self._gesture_track_id
                ),
                None,
            )
            if (
                selected is not None
                and waiting_for_initial
                and self._normalized_pair_gesture(selected) not in expected_initial
            ):
                active_pref = [
                    pair
                    for pair in pairs
                    if self._normalized_pair_gesture(pair) in expected_initial
                ]
                if active_pref:
                    selected = max(
                        active_pref,
                        key=lambda pair: float(getattr(pair[0], "quality", 0.0)),
                    )
                    self._gesture_track_id = getattr(selected[1], "track_id", None)
            # Re-acquire seamlessly if the original hand vanished >1s and another appeared
            if selected is None and pairs and self._gesture_missing_since is not None:
                if time.monotonic() - self._gesture_missing_since >= 1.0:
                    pref_pairs = [
                        pair
                        for pair in pairs
                        if self._normalized_pair_gesture(pair) in expected_initial
                    ]
                    selected = max(
                        pref_pairs or pairs,
                        key=lambda pair: float(getattr(pair[0], "quality", 0.0)),
                    )
                    self._gesture_track_id = getattr(selected[1], "track_id", None)
        elif pairs:
            pref_pairs = [
                pair
                for pair in pairs
                if self._normalized_pair_gesture(pair) in expected_initial
            ]
            selected = max(
                pref_pairs or pairs,
                key=lambda pair: float(getattr(pair[0], "quality", 0.0)),
            )
            self._gesture_track_id = getattr(selected[1], "track_id", None)

        if selected is None:
            now = time.monotonic()
            if self._gesture_missing_since is None:
                self._gesture_missing_since = now
            else:
                elapsed = now - self._gesture_missing_since
                if waiting_for_initial:
                    if elapsed >= 1.0:
                        self._gesture_track_id = None
                    if elapsed >= 60.0:
                        self._reset_gesture_state(
                            "Timed out waiting for hand after 60s. Click Arm again when ready."
                        )
                elif elapsed >= 10.0:
                    if self._gesture_mode == "push" and self._gesture_holding:
                        self._gesture_jobs.put(("state", host, port, code, "cancelled", path))
                    self._reset_gesture_state(
                        "Hand lost mid-gesture (10s timeout). Click Arm again when ready."
                    )
            return

        self._gesture_missing_since = None
        gesture = self._normalized_pair_gesture(selected)

        if self._gesture_mode == "grab":
            trigger_grab = False
            if self._gesture_waiting_for_open and gesture == "OPEN HAND":
                self._gesture_waiting_for_open = False
                self._direct_fist_hits = 0
                self.status.set("Open hand seen! Now close into a CLOSED FIST to grab open file.")
            elif gesture == "CLOSED FIST":
                if not self._gesture_waiting_for_open:
                    trigger_grab = True
                else:
                    self._direct_fist_hits += 1
                    if self._direct_fist_hits >= 3:
                        trigger_grab = True
                    else:
                        self.status.set("Fist detected! Hold briefly (or open → fist) to grab.")
            elif gesture != "UNKNOWN":
                self._direct_fist_hits = 0

            if trigger_grab:
                self._direct_fist_hits = 0
                self._gesture_armed = False
                self._armed_target = None
                if self.air_grab_arm_btn is not None:
                    self.air_grab_arm_btn.configure(text="Arm Air-Grab (Fist)")
                self._perform_air_grab(prefer_selected=False)
            return

        if self._gesture_mode == "paste":
            if self._paste_waiting_for_fist and gesture == "CLOSED FIST":
                self._paste_waiting_for_fist = False
                self.status.set("Fist locked! Now open into OPEN HAND to paste & open the file.")
            elif not self._paste_waiting_for_fist and gesture == "OPEN HAND":
                self._gesture_armed = False
                self._armed_target = None
                if self.paste_gesture_button is not None:
                    self.paste_gesture_button.configure(text="Arm Fist→Open Paste")
                self._start_pull_transfer(host, port, code)
            return

        # Classic push mode: OPEN HAND -> CLOSED FIST (hold) -> OPEN HAND (send)
        if self._gesture_waiting_for_open and gesture == "OPEN HAND":
            self._gesture_waiting_for_open = False
            self.status.set("Hand locked. Close into a CLOSED FIST to hold the file.")
        elif not self._gesture_waiting_for_open and not self._gesture_holding and gesture == "CLOSED FIST":
            self._gesture_holding = True
            self._gesture_jobs.put(("state", host, port, code, "holding", path))
            self.status.set("File held! Open your hand (OPEN HAND) to send it now.")
        elif self._gesture_holding and gesture == "OPEN HAND":
            if self._sending:
                return
            self._gesture_holding = False
            self._gesture_armed = False
            self._armed_target = None
            if self.gesture_button is not None:
                self.gesture_button.configure(text="Arm hand push")
            self._sending = True
            self.send_button.configure(state="disabled")
            self._gesture_jobs.put(("state", host, port, code, "released", path))
            self._gesture_jobs.put(("transfer", host, port, code, path))
            self.status.set("Hand opened! Sending file… approve it on the receiving device.")

    def _gesture_sender(self) -> None:
        while True:
            job = self._gesture_jobs.get()
            if job[0] == "stop":
                return
            kind = job[0]
            try:
                if kind == "state":
                    _, host, port, code, state, path = job
                    send_gesture_state(host, port, code, state, path, timeout=1.5)
                else:
                    _, host, port, code, path = job
                    result = send_file(host, port, code, path)
                    self._send_results.put(("transfer", True, result))
            except Exception as exc:
                self._send_results.put((kind, False, str(exc)))

    def _reset_gesture_state(self, message: str) -> None:
        self._gesture_armed = False
        self._armed_target = None
        self._gesture_track_id = None
        self._gesture_waiting_for_open = False
        self._gesture_holding = False
        self._paste_waiting_for_fist = False
        self._direct_fist_hits = 0
        self._gesture_missing_since = None
        self._gesture_last_source_seq = None
        self._passive_last_gesture = "UNKNOWN"
        self._passive_last_action_at = 0.0
        if self.winfo_exists():
            if self.gesture_button is not None:
                self.gesture_button.configure(text="Arm hand push")
            if self.air_grab_arm_btn is not None:
                self.air_grab_arm_btn.configure(text="Arm Air-Grab (Fist)")
            if self.paste_gesture_button is not None:
                self.paste_gesture_button.configure(text="Arm Fist→Open Paste")
            self.status.set(message)

    def _cancel_gesture_handoff(self, message: str) -> None:
        if self._gesture_mode == "push" and self._gesture_holding and self._armed_target is not None:
            host, port, code, path = self._armed_target
            self._gesture_jobs.put(("state", host, port, code, "cancelled", path))
        self._reset_gesture_state(message)

    def _toggle_receiver(self) -> None:
        if self.receiver.running:
            self._clear_pending_approval()
            self.receiver.stop()
            self.receiver_button.configure(text="Start receiving")
            if self.copy_details_button is not None:
                self.copy_details_button.configure(state="disabled")
            self.receiver_details.configure(
                text=f"Receiver is OFF.\nSave folder: {self.receiver.receive_directory}"
            )
            self.remote_status.configure(text="No remote handoff in progress.")
            self.status.set("Receiver stopped.")
            return
        try:
            address, port, code = self.receiver.start(allow_port_fallback=True)
        except OSError as exc:
            messagebox.showerror("Could not start receiver", str(exc), parent=self)
            return
        self.receiver_button.configure(text="Stop receiving")
        if self.copy_details_button is not None:
            self.copy_details_button.configure(state="normal")
        all_ips = [ip for ip in _all_local_addresses() if ip != address]
        alt_line = f"\nOther LAN IPs: {', '.join(all_ips[:3])}" if all_ips else ""
        fw_ok = has_windows_firewall_rules(port)
        fw_line = (
            ""
            if fw_ok
            else "\nFirewall note: Click 'Allow Firewall' if another laptop cannot reach this IP."
        )
        self.receiver_details.configure(
            text=(
                f"Receiver READY · IP {address} · Port {port}{alt_line}\n"
                f"Pairing code: {code}\n"
                f"Save folder: {self.receiver.receive_directory}{fw_line}"
            )
        )
        self.status.set(
            f"Receiver ready at {address}:{port} (code {code})."
            + ("" if fw_ok else " Click 'Allow Firewall' if blocked on Wi-Fi.")
        )

    def _allow_firewall(self) -> None:
        port = self.receiver.port if self.receiver.running else 8765
        ok, msg = allow_windows_firewall_rules(port)
        self.status.set(msg)
        if ok:
            if self.firewall_button is not None:
                self.firewall_button.configure(text="Firewall OK")
            if self.receiver.running:
                all_ips = [ip for ip in _all_local_addresses() if ip != self.receiver.address]
                alt_line = f"\nOther LAN IPs: {', '.join(all_ips[:3])}" if all_ips else ""
                self.receiver_details.configure(
                    text=(
                        f"Receiver READY · IP {self.receiver.address} · Port {self.receiver.port}{alt_line}\n"
                        f"Pairing code: {self.receiver.code}\n"
                        f"Save folder: {self.receiver.receive_directory}"
                    )
                )
        else:
            messagebox.showwarning("Windows Firewall", msg, parent=self)

    def _open_received_folder(self) -> None:
        try:
            self.receiver.receive_directory.mkdir(parents=True, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(str(self.receiver.receive_directory))
            else:
                messagebox.showinfo(
                    "Received files folder",
                    str(self.receiver.receive_directory),
                    parent=self,
                )
        except OSError as exc:
            messagebox.showerror("Could not open folder", str(exc), parent=self)

    def _send(self) -> None:
        if self._sending:
            return
        target = self._validated_target()
        if target is None:
            return
        host, port, code, path = target
        self._sending = True
        self.send_button.configure(state="disabled")
        self.status.set("Sending file… approve it on the receiving device.")

        def work():
            try:
                result = send_file(host, port, code, path)
                outcome = ("transfer", True, result)
            except Exception as exc:
                outcome = ("transfer", False, str(exc))
            self._send_results.put(outcome)

        threading.Thread(target=work, name="GestureFlowFileSend", daemon=True).start()

    def _handle_async_result(self, kind: str, success: bool, message: str) -> None:
        if kind == "check":
            if self.test_button is not None:
                self.test_button.configure(state="normal", text="Test link")
            self.status.set(
                f"Connection OK: {message}" if success else f"Link check failed: {message}"
            )
            return
        if kind == "preflight_warn":
            self.status.set(f"Network notice: {message}")
            return
        if kind == "state":
            if not success:
                self.status.set(f"Gesture status warning: {message}")
            return
        self._sending = False
        self.send_button.configure(state="normal")
        if kind == "pull":
            if success:
                saved_path = Path(message)
                self.status.set(f"File imported & saved: {saved_path}")
                self._emit_caption(f"FILE IMPORTED · {saved_path.name}", "Saved to Received folder", True)
                self._open_received_folder()
                if self._auto_open_received.get() and hasattr(os, "startfile"):
                    try:
                        os.startfile(str(saved_path))
                    except OSError:
                        pass
            else:
                self.status.set(f"Import failed: {message} · Re-syncing live code…")
                self._emit_caption("IMPORT FAILED", message, False)
            self._sync_connected_peer(force_reset=True)
            return
        self.status.set(message if success else f"Transfer failed: {message}")
        self._sync_connected_peer(force_reset=True)

    def _clear_pending_approval(self) -> None:
        self._pending_approval = None
        self.approval_frame.grid_forget()

    def _decide_pending(self, accepted: bool) -> None:
        incoming = self._pending_approval
        if incoming is None:
            return
        self._clear_pending_approval()
        handled = self.receiver.decide(incoming.request_id, accepted)
        if not handled:
            self.status.set(
                f"Request for {incoming.filename} expired or sender disconnected."
            )
            return
        if not accepted:
            self.status.set(f"Declined {incoming.filename}.")
        elif incoming.accepted and incoming.saved_path:
            self.status.set(f"Saved: {incoming.saved_path}")
            self.remote_status.configure(text=f"Saved · {incoming.saved_path.name}")
            if self._auto_open_received.get() and hasattr(os, "startfile"):
                try:
                    os.startfile(str(incoming.saved_path))
                except OSError:
                    pass
        else:
            reason = incoming.save_error or "Could not finish saving the file."
            self.status.set(f"Save failed for {incoming.filename}: {reason}")

    def _poll_incoming(self) -> None:
        if self._closed or not self.winfo_exists():
            return
        try:
            while True:
                self._handle_async_result(*self._send_results.get_nowait())
        except queue.Empty:
            pass

        try:
            while True:
                gen, target_host, _target_port, info = self._sync_results.get_nowait()
                self._sync_in_flight = False
                if gen != self._sync_generation:
                    continue
                current_host = self.host.get().strip()
                if current_host and current_host != target_host:
                    continue
                if info is not None:
                    self._apply_sync_info(info, force_reset=self._force_code_reset)
                else:
                    self._peer_has_grab = False
                    self._peer_grab_filename = ""
                    self._force_code_reset = False
                    if self._connected_once and not self._sending:
                        self.status.set(
                            f"Waiting for {target_host} on Wi-Fi… retrying code sync every 2s."
                        )
        except queue.Empty:
            pass

        try:
            while True:
                devices = self._discovery_results.get_nowait()
                self._discovered_devices = devices
                self.scan_button.configure(state="normal", text="Scan Wi-Fi")
                if devices:
                    labels = []
                    for dev in devices:
                        grab = dev.get("grab")
                        if grab:
                            labels.append(f"{dev['name']} ({dev['host']}:{dev['port']}) · Holding: {grab['filename']}")
                        else:
                            labels.append(f"{dev['name']} ({dev['host']}:{dev['port']})")
                    self.discovered_combo.configure(values=labels)
                    self.discovered_combo.current(0)
                    self._apply_discovered_device()
                else:
                    self.discovered_combo.configure(values=("No receivers found on LAN",))
                    self.discovered_var.set("No receivers found on LAN")
                    if self._connected_once and self._last_connected_host:
                        self.status.set(
                            f"Auto-syncing with {self._last_connected_host} every 2s…"
                        )
                    else:
                        self.status.set(
                            "No Wi-Fi receivers replied. Ensure receiver or Air-Grab is ON and check Firewall."
                        )
        except queue.Empty:
            pass

        if self.receiver.running:
            remote = self.receiver.remote_gesture_status()
            if remote:
                labels = {
                    "holding": f"Remote hand holding: {remote['filename']} (from {remote['sender']})",
                    "released": f"Receiving {remote['filename']}…",
                    "cancelled": "Remote handoff cancelled.",
                }
                self.remote_status.configure(
                    text=labels.get(remote["state"], "Remote handoff active.")
                )
            else:
                self.remote_status.configure(text="No remote handoff in progress.")

            if self._pending_approval is None:
                incoming = self.receiver.next_request()
                if incoming is not None:
                    self._pending_approval = incoming
                    self.approval_frame.grid(
                        row=4, column=0, columnspan=3, sticky="ew", pady=(10, 0)
                    )
            if self._pending_approval is not None:
                incoming = self._pending_approval
                remaining = max(
                    0,
                    int(APPROVAL_TIMEOUT_SECONDS - (time.monotonic() - incoming.created_at)),
                )
                if remaining <= 0 or incoming.expired_or_stopped:
                    self._clear_pending_approval()
                    self.status.set(f"Incoming request for {incoming.filename} timed out.")
                else:
                    size_text = (
                        f"{incoming.size / (1024 * 1024):.2f} MB"
                        if incoming.size >= 1024 * 1024
                        else f"{max(1, incoming.size // 1024)} KB"
                    )
                    self.approval_label.configure(
                        text=(
                            f"Incoming: {incoming.filename} ({size_text}) from {incoming.sender}\n"
                            f"Click Accept within {remaining}s to save."
                        )
                    )

        self._poll_id = self.after(150, self._poll_incoming)

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for timer_attr in ("_poll_id", "_sync_id"):
            timer_id = getattr(self, timer_attr, None)
            if timer_id is not None:
                try:
                    self.after_cancel(timer_id)
                except tk.TclError:
                    pass
                setattr(self, timer_attr, None)
        self._clear_pending_approval()
        self._cancel_gesture_handoff("Device share window closed.")
        self.receiver.stop()
        self._gesture_jobs.put(("stop",))
        try:
            self.destroy()
        except tk.TclError:
            pass
