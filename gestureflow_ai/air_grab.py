"""Foreground file / page resolver for Wi-Fi Air-Grab cross-laptop handoff."""

from __future__ import annotations

import ctypes
import functools
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from gestureflow_ai.paths import get_app_root


_FILE_EXTENSIONS = (
    "pdf", "pptx", "ppt", "docx", "doc", "xlsx", "xls", "csv",
    "txt", "md", "rtf", "json", "py", "js", "html", "htm",
    "png", "jpg", "jpeg", "webp", "bmp", "gif", "svg",
    "mp4", "mkv", "mov", "mp3", "wav", "zip",
)
_EXT_PATTERN = re.compile(
    r"([A-Za-z0-9 _.\-\(\)\[\]+',&@#]+\.(?:" + "|".join(_FILE_EXTENSIONS) + r"))(?=\s|$|[\"')\]>])",
    re.IGNORECASE,
)
_TITLE_SPLIT_PATTERN = re.compile(r"\s+[-–—|•·]\s+|:\s+")
_SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


@functools.lru_cache(maxsize=1)
def _win32_clipboard_apis():
    """Configure 64-bit-safe argtypes/restype for Windows clipboard & window APIs."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL

    user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE

    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
    shell32.DragQueryFileW.restype = wintypes.UINT
    return user32, kernel32, shell32


@dataclass(frozen=True)
class GrabbedTarget:
    path: Path
    title: str
    hwnd: int
    source_kind: str  # "clipboard" | "explorer" | "window_file" | "page_note"
    can_close_window: bool


def _mac_frontmost_info() -> tuple[str, str]:
    try:
        res = subprocess.run(
            [
                "osascript",
                "-e",
                'tell application "System Events" to set p to first application process whose frontmost is true\n'
                'set appName to name of p\n'
                'set winTitle to ""\n'
                'try\nset winTitle to name of front window of p\nend try\n'
                'return appName & linefeed & winTitle',
            ],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if res.returncode == 0:
            lines = res.stdout.splitlines()
            return (lines[0].strip() if lines else ""), (lines[1].strip() if len(lines) > 1 else "")
    except Exception:
        pass
    return "", ""


def _mac_finder_selected_file() -> Path | None:
    try:
        res = subprocess.run(
            [
                "osascript",
                "-e",
                'tell application "Finder"\n'
                'set sel to selection\n'
                'if (count of sel) > 0 then return POSIX path of (item 1 of sel as alias)\n'
                'end tell',
            ],
            capture_output=True,
            text=True,
            timeout=1.5,
        )
        if res.returncode == 0 and res.stdout.strip():
            p = Path(res.stdout.strip())
            if p.is_file():
                return p
    except Exception:
        pass
    return None


def _mac_clipboard_text() -> str:
    try:
        res = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=1.0)
        if res.returncode == 0:
            return res.stdout or ""
    except Exception:
        pass
    return ""


def inspect_active_foreground_target(
    *,
    exclude_title_substring: str = "GestureFlow",
    outbox_dir: Path | None = None,
) -> GrabbedTarget | None:
    """Resolve the currently open file, selected Explorer/Finder item, or active page."""
    if sys.platform == "darwin":
        app_name, win_title = _mac_frontmost_info()
        combined = f"{app_name} {win_title}".strip()
        if not combined or exclude_title_substring.lower() in combined.lower():
            return None
        if app_name.lower() == "finder":
            finder_file = _mac_finder_selected_file()
            if finder_file is not None:
                return GrabbedTarget(
                    path=finder_file,
                    title=finder_file.name,
                    hwnd=1,
                    source_kind="explorer",
                    can_close_window=True,
                )
        if win_title:
            resolved = _resolve_file_from_window_title(win_title)
            if resolved is not None and resolved.is_file():
                return GrabbedTarget(
                    path=resolved,
                    title=resolved.name,
                    hwnd=1,
                    source_kind="window_file",
                    can_close_window=True,
                )
        note_title = win_title or app_name
        note_path = _create_page_handoff_file(
            title=note_title,
            outbox_dir=outbox_dir or (Path.home() / "Documents" / "GestureFlow AI" / "Outbox"),
            clip_text=_mac_clipboard_text().strip(),
        )
        return GrabbedTarget(
            path=note_path,
            title=note_title,
            hwnd=1,
            source_kind="page_note",
            can_close_window=True,
        )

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
        explorer_path = _explorer_focused_file(hwnd)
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
    """Ask a non-GestureFlow foreground window to close cleanly."""
    if sys.platform == "darwin":
        app_name, win_title = _mac_frontmost_info()
        if not app_name or "gestureflow" in f"{app_name} {win_title}".lower():
            return False
        try:
            subprocess.run(
                ["osascript", "-e", 'tell application "System Events" to keystroke "w" using command down'],
                check=False,
                timeout=1.5,
            )
            return True
        except Exception:
            return False
    if os.name != "nt" or not hwnd:
        return False
    try:
        user32, _, _ = _win32_clipboard_apis()
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(wintypes.HWND(hwnd), buf, 256)
        if "gestureflow" in buf.value.lower():
            return False
        return bool(user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0))
    except Exception:
        return False


def _foreground_window_info() -> tuple[int, str, str]:
    try:
        user32, _, _ = _win32_clipboard_apis()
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
        user32, kernel32, shell32 = _win32_clipboard_apis()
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
        user32, kernel32, _ = _win32_clipboard_apis()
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


def _first_valid_file(lines: list[str]) -> Path | None:
    for line in lines:
        cleaned = line.strip()
        if not cleaned:
            continue
        p = Path(cleaned)
        if p.is_file():
            return p
    return None


def _explorer_focused_file(target_hwnd: int = 0) -> Path | None:
    """Query File Explorer's active window selection quickly via WSH JScript, with PS fallback."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    target = int(target_hwnd or 0)
    js_script = (
        f"var target = {target};\n"
        "var sh = new ActiveXObject('Shell.Application');\n"
        "var wins = sh.Windows();\n"
        "var exact = [], other = [];\n"
        "for (var i = 0; i < wins.Count; i++) {\n"
        "  try {\n"
        "    var w = wins.Item(i);\n"
        "    var doc = w.Document;\n"
        "    if (!doc) continue;\n"
        "    var bucket = (target && w.HWND == target) ? exact : other;\n"
        "    var sel = doc.SelectedItems();\n"
        "    if (sel && sel.Count > 0) {\n"
        "      for (var k = 0; k < Math.min(sel.Count, 5); k++) { bucket.push(sel.Item(k).Path); }\n"
        "    } else if (doc.FocusedItem) {\n"
        "      bucket.push(doc.FocusedItem.Path);\n"
        "    }\n"
        "  } catch (e) {}\n"
        "}\n"
        "var out = exact.concat(other);\n"
        "for (var j = 0; j < out.length; j++) { WScript.Echo(out[j]); }\n"
    )
    js_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".js", encoding="utf-8", delete=False
        ) as tmp:
            tmp.write(js_script)
            js_path = tmp.name
        res = subprocess.run(
            ["cscript", "//NoLogo", "//B", "//E:JScript", js_path],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=1.5,
            creationflags=flags,
        )
        if res.returncode == 0:
            return _first_valid_file(res.stdout.splitlines())
    except Exception:
        pass
    finally:
        if js_path:
            try:
                os.unlink(js_path)
            except OSError:
                pass

    ps_script = (
        f"$target = {target}; "
        "$sh = New-Object -ComObject Shell.Application; "
        "$exact = @(); $other = @(); "
        "foreach ($w in $sh.Windows()) { "
        "  try { "
        "    if ($w.HWND -eq [int]([System.Diagnostics.Process]::GetCurrentProcess().MainWindowHandle)) { continue }; "
        "    $sel = $w.Document.SelectedItems(); "
        "    $p = $null; "
        "    if ($sel -and $sel.Count -gt 0) { $p = $sel.Item(0).Path } "
        "    elseif ($w.Document.FocusedItem) { $p = $w.Document.FocusedItem.Path } "
        "    if ($p) { if ($target -and [int]$w.HWND -eq $target) { $exact += $p } else { $other += $p } } "
        "  } catch {} "
        "} "
        "($exact + $other) | ForEach-Object { $_ }"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=6.0,
            creationflags=flags,
        )
        found = _first_valid_file(res.stdout.splitlines())
        if found is not None:
            return found
    except Exception:
        pass
    return None


def _extract_title_filenames(title: str) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()
    parts = [part.strip() for part in _TITLE_SPLIT_PATTERN.split(title) if part.strip()]
    parts.append(title)
    for part in parts:
        for match in _EXT_PATTERN.findall(part):
            cleaned = match.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                candidates.append(cleaned)
    return candidates


def _resolve_file_from_window_title(title: str) -> Path | None:
    # Direct path embedded in title (e.g., Notepad++, terminal editors)
    win_path = re.search(r"([A-Za-z]:\\[^<>:\"|?*\r\n]+)", title)
    if win_path:
        direct = Path(win_path.group(1).strip())
        if direct.is_file():
            return direct

    names = _extract_title_filenames(title)
    if not names:
        return None

    home = Path.home()
    roots = [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Pictures",
        home / "Videos",
        get_app_root(),
        Path.cwd(),
    ]
    onedrive = os.environ.get("OneDrive")
    if onedrive:
        od = Path(onedrive)
        roots.extend([od / "Desktop", od / "Documents", od / "Downloads", od / "Pictures"])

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


def _create_page_handoff_file(*, title: str, outbox_dir: Path, clip_text: str | None = None) -> Path:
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

    clip = (_clipboard_text().strip() if clip_text is None else str(clip_text).strip())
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
