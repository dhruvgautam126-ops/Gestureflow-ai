"""Cross-platform single-instance wake signal for 24/7 tray residency."""

from __future__ import annotations

import ctypes
import os
import signal
import sys
from pathlib import Path

_WIN32_EVENT_NAME = "Local\\GestureFlowAI_WakeEvent_v1"
_ERROR_ALREADY_EXISTS = 183


class SingleInstanceGuard:
    """Ensures one active desktop/tray instance and wakes it on re-launch."""

    def __init__(self, name: str = _WIN32_EVENT_NAME) -> None:
        self._name = name
        self._win_handle = 0
        self.is_primary = True
        self._pid_file: Path | None = None
        self._posix_wake_requested = False

    def acquire_or_wake(self) -> bool:
        """Acquire primary instance lock, or signal running instance and return False."""
        if os.environ.get("PYTEST_CURRENT_TEST"):
            self.is_primary = True
            return True

        if sys.platform == "win32":
            return self._acquire_win32()
        return self._acquire_posix()

    def _acquire_win32(self) -> bool:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateEventW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_wchar_p,
        ]
        kernel32.CreateEventW.restype = ctypes.c_void_p
        kernel32.SetEvent.argtypes = [ctypes.c_void_p]
        kernel32.SetEvent.restype = ctypes.c_int

        handle = kernel32.CreateEventW(None, 0, 0, self._name)
        err = ctypes.get_last_error()
        if not handle:
            self.is_primary = True
            return True
        if err == _ERROR_ALREADY_EXISTS:
            kernel32.SetEvent(handle)
            kernel32.CloseHandle(handle)
            self.is_primary = False
            return False
        self._win_handle = int(handle)
        self.is_primary = True
        return True

    def _acquire_posix(self) -> bool:
        pid_dir = Path.home() / ".cache" / "gestureflow_ai"
        pid_dir.mkdir(parents=True, exist_ok=True)
        self._pid_file = pid_dir / "instance.pid"
        if self._pid_file.is_file():
            try:
                old_pid = int(self._pid_file.read_text(encoding="utf-8").strip())
                if old_pid > 0 and old_pid != os.getpid():
                    os.kill(old_pid, signal.SIGUSR1)
                    self.is_primary = False
                    return False
            except Exception:
                pass
        try:
            self._pid_file.write_text(str(os.getpid()), encoding="utf-8")
        except Exception:
            pass
        if hasattr(signal, "SIGUSR1"):
            try:
                signal.signal(signal.SIGUSR1, self._on_posix_usr1)
            except Exception:
                pass
        self.is_primary = True
        return True

    def _on_posix_usr1(self, _signum, _frame) -> None:
        self._posix_wake_requested = True

    def consume_wake_signal(self) -> bool:
        """Return True once if another shortcut/search launch asked us to show."""
        if sys.platform == "win32":
            if not self._win_handle:
                return False
            kernel32 = ctypes.windll.kernel32
            res = kernel32.WaitForSingleObject(ctypes.c_void_p(self._win_handle), 0)
            return res == 0
        if self._posix_wake_requested:
            self._posix_wake_requested = False
            return True
        return False

    def close(self) -> None:
        if sys.platform == "win32" and self._win_handle:
            try:
                ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self._win_handle))
            except Exception:
                pass
            self._win_handle = 0
        if self._pid_file is not None:
            try:
                if self._pid_file.is_file() and self._pid_file.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    self._pid_file.unlink(missing_ok=True)
            except Exception:
                pass
            self._pid_file = None
