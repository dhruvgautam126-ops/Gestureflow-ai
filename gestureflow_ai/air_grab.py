"""Foreground file / page resolver for Wi-Fi Air-Grab cross-laptop handoff."""

from __future__ import annotations

import ctypes
import html
import json
import os
import re
import subprocess
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from gestureflow_ai.paths import get_app_root


_FILE_EXTENSIONS = (
    "pdf", "pptx", "ppt", "docx", "doc", "xlsx", "xls", "csv",
    "txt", "md", "rtf", "json", "py", "js", "html", "htm",
    "png", "jpg", "jpeg", "webp", "bmp", "gif", "svg",
    "mp4", "mkv", "mov", "mp3", "wav", "zip",
)
_EXT_PATTERN = re.compile(
    r"([A-Za-z0-9 _.\-\(\)\[\]]+\.(?:" + "|".join(_FILE_EXTENSIONS) + r"))\b",
    re.IGNORECASE,
)
_SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


@dataclass(frozen=True)
class GrabbedTarget:
    path: Path
    title: str
    hwnd: int
    source_kind: str  # "clipboard" | "explorer" | "window_file" | "page_note"
    can_close_window: bool


def inspect_active_foreground_target(
    *,
    exclude_title_substring: str = "GestureFlow",
    outbox_dir: Path | None = None,
) -> GrabbedTarget | None:
    """Resolve the currently open file, selected Explorer item, or active page."""
    if os.name != "nt":
        return None

    hwnd, title, cls_name = _foreground_window_info()
    can_close = bool(
        hwnd
        and cls_name not in _SHELL_CLASSES
        and exclude_title_substring.lower() not in title.lower()
    )

    # 1. Check copied files in clipboard (CF_HDROP = 15)
    clip_files = _clipboard_file_paths()
    if clip_files:
        return GrabbedTarget(
            path=clip_files[0],
            title=clip_files[0].name,
            hwnd=hwnd if can_close else 0,
            source_kind="clipboard",
            can_close_window=can_close,
        )

    # 2. If File Explorer is active, read selected item via Shell COM
    if can_close and cls_name in {"CabinetWClass", "ExploreWClass"}:
        explorer_path = _explorer_focused_file()
        if explorer_path is not None and explorer_path.is_file():
            return GrabbedTarget(
                path=explorer_path,
                title=explorer_path.name,
                hwnd=hwnd,
                source_kind="explorer",
                can_close_window=True,
            )

    # 3. Try resolving a filename present in the active window title
    if can_close and title:
        resolved = _resolve_file_from_window_title(title)
        if resolved is not None and resolved.is_file():
            return GrabbedTarget(
                path=resolved,
                title=resolved.name,
                hwnd=hwnd,
                source_kind="window_file",
                can_close_window=True,
            )

    # 4. Open webpage / active viewer fallback -> create clean portable bookmark/note
    if can_close and title:
        note_path = _create_page_handoff_file(
            title=title,
            outbox_dir=outbox_dir
            or (Path.home() / "Documents" / "GestureFlow AI" / "Outbox"),
        )
        return GrabbedTarget(
            path=note_path,
            title=title,
            hwnd=hwnd,
            source_kind="page_note",
            can_close_window=True,
        )

    return None


def dismiss_foreground_window(hwnd: int) -> bool:
    """Ask a non-GestureFlow foreground window to close cleanly (WM_CLOSE)."""
    if os.name != "nt" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 256)
        if "gestureflow" in buf.value.lower():
            return False
        return bool(user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0))
    except Exception:
        return False


def _foreground_window_info() -> tuple[int, str, str]:
    try:
        user32 = ctypes.windll.user32
        hwnd = int(user32.GetForegroundWindow() or 0)
        if not hwnd:
            return 0, "", ""
        tbuf = ctypes.create_unicode_buffer(512)
        cbuf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(wintypes.HWND(hwnd), tbuf, 512)
        user32.GetClassNameW(wintypes.HWND(hwnd), cbuf, 256)
        return hwnd, tbuf.value.strip(), cbuf.value.strip()
    except Exception:
        return 0, "", ""


def _clipboard_file_paths() -> list[Path]:
    paths: list[Path] = []
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        shell32 = ctypes.windll.shell32
        if not user32.IsClipboardFormatAvailable(15):
            return paths
        if not user32.OpenClipboard(0):
            return paths
        try:
            hdrop = user32.GetClipboardData(15)
            if not hdrop:
                return paths
            ptr = kernel32.GlobalLock(hdrop)
            if not ptr:
                return paths
            try:
                count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                for idx in range(min(count, 4)):
                    length = shell32.DragQueryFileW(hdrop, idx, None, 0)
                    if length <= 0:
                        continue
                    buf = ctypes.create_unicode_buffer(length + 2)
                    shell32.DragQueryFileW(hdrop, idx, buf, length + 2)
                    p = Path(buf.value)
                    if p.is_file():
                        paths.append(p)
            finally:
                kernel32.GlobalUnlock(hdrop)
        finally:
            user32.CloseClipboard()
    except Exception:
        pass
    return paths


def _clipboard_text() -> str:
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        if not user32.IsClipboardFormatAvailable(13):  # CF_UNICODETEXT
            return ""
        if not user32.OpenClipboard(0):
            return ""
        try:
            handle = user32.GetClipboardData(13)
            if not handle:
                return ""
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return ""
            try:
                return ctypes.wstring_at(ptr) or ""
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()
    except Exception:
        return ""


def _explorer_focused_file() -> Path | None:
    script = (
        "$sh = New-Object -ComObject Shell.Application; "
        "foreach ($w in $sh.Windows()) { "
        "  try { "
        "    if ($w.HWND -eq [int]([System.Diagnostics.Process]::GetCurrentProcess().MainWindowHandle)) { continue }; "
        "    $sel = $w.Document.SelectedItems(); "
        "    if ($sel -and $sel.Count -gt 0) { $sel.Item(0).Path; break } "
        "    if ($w.Document.FocusedItem) { $w.Document.FocusedItem.Path; break } "
        "  } catch {} "
        "}"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=1.4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        candidate = res.stdout.strip().splitlines()
        if candidate:
            p = Path(candidate[0].strip())
            if p.is_file():
                return p
    except Exception:
        pass
    return None


def _resolve_file_from_window_title(title: str) -> Path | None:
    # Direct path embedded in title (e.g., Notepad++, terminal editors)
    win_path = re.search(r"([A-Za-z]:\\[^<>:\"|?*\r\n]+)", title)
    if win_path:
        direct = Path(win_path.group(1).strip())
        if direct.is_file():
            return direct

    matches = _EXT_PATTERN.findall(title)
    if not matches:
        return None

    home = Path.home()
    roots = [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Pictures",
        home / "Videos",
        get_app_root(),
    ]
    onedrive = os.environ.get("OneDrive")
    if onedrive:
        od = Path(onedrive)
        roots.extend([od / "Desktop", od / "Documents", od / "Pictures"])

    names = [m.strip() for m in matches if m.strip()]
    for name in names:
        for base in roots:
            if not base.is_dir():
                continue
            direct = base / name
            if direct.is_file():
                return direct
            try:
                for sub in base.iterdir():
                    if sub.is_dir():
                        nested = sub / name
                        if nested.is_file():
                            return nested
            except OSError:
                continue
    return None


def _create_page_handoff_file(*, title: str, outbox_dir: Path) -> Path:
    outbox_dir.mkdir(parents=True, exist_ok=True)
    # Keep Outbox clean (retain latest 12 items)
    try:
        existing = sorted(
            outbox_dir.glob("airgrab-*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in existing[12:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass

    clip = _clipboard_text().strip()
    url_match = re.match(r"^https?://\S+$", clip, re.IGNORECASE)
    safe_slug = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("_")[:48] or "page"
    stamp = int(time.time())

    if url_match:
        url = url_match.group(0)
        target = outbox_dir / f"airgrab-{safe_slug}-{stamp}.html"
        target.write_text(
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<meta http-equiv='refresh' content='0;url={html.escape(url)}'>"
            f"<title>{html.escape(title)}</title></head>"
            f"<body><p>Opening <a href='{html.escape(url)}'>{html.escape(url)}</a>...</p>"
            f"<script>location.href={json.dumps(url)};</script></body></html>",
            encoding="utf-8",
        )
        return target

    target = outbox_dir / f"airgrab-{safe_slug}-{stamp}.txt"
    body = f"GestureFlow AI · Air-Grab Note\nWindow Title: {title}\nCaptured At: {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
    if clip:
        body += f"\nClipboard Context:\n{clip[:4000]}\n"
    target.write_text(body, encoding="utf-8")
    return target
