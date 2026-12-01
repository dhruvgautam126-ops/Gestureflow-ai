"""OpenWhispr-compatible voice dictation, transcript cleanup, and Windows typing."""

from __future__ import annotations

import ctypes
import math
import os
import re
import sys
from ctypes import wintypes
from pathlib import Path

from gestureflow_ai.paths import get_app_root

# OpenWhispr waveform perceptual curve (from OpenWhispr waveformMath.ts)
WAVEFORM_LEVEL_GAIN = 8.0
WAVEFORM_LEVEL_EXPONENT = 0.75
DICTATION_SILENCE_TIMEOUT_SECONDS = 6.0

VOICE_WISPR_OPEN_PHRASES: tuple[str, ...] = (
    "open wispr",
    "wispr open",
    "open open wispr",
    "open whisper",
    "whisper open",
    "open open whisper",
    "open whispr",
    "whispr open",
    "start wispr",
    "start whisper",
)

VOICE_WISPR_CLOSE_PHRASES: tuple[str, ...] = (
    "close wispr",
    "wispr close",
    "close whisper",
    "whisper close",
    "close whispr",
    "whispr close",
    "stop wispr",
    "stop whisper",
)

_LEADING_OPEN_PAIR_WORDS: frozenset[tuple[str, str]] = frozenset(
    {
        ("open", "wispr"),
        ("wispr", "open"),
        ("open", "whisper"),
        ("whisper", "open"),
        ("open", "whispr"),
        ("whispr", "open"),
        ("start", "wispr"),
        ("start", "whisper"),
    }
)

_TRAILING_CLOSE_PAIR_WORDS: frozenset[tuple[str, str]] = frozenset(
    {
        ("close", "wispr"),
        ("wispr", "close"),
        ("close", "whisper"),
        ("whisper", "close"),
        ("close", "whispr"),
        ("whispr", "close"),
        ("stop", "wispr"),
        ("stop", "whisper"),
    }
)


def _norm_token(word: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", word.lower())


def find_openwhispr_repo_dir() -> Path | None:
    """Locate the downloaded OpenWhispr GitHub repository if present on disk."""
    candidates: list[Path] = []
    app_root = get_app_root()
    candidates.append(app_root / "openwhispr")
    home = Path.home()
    one_drive = os.environ.get("OneDrive")
    if one_drive:
        candidates.append(Path(one_drive) / "Desktop" / "HomeGuard" / "GestureFlow AI" / "openwhispr")
    candidates.append(home / "OneDrive" / "Desktop" / "HomeGuard" / "GestureFlow AI" / "openwhispr")
    candidates.append(home / "Desktop" / "HomeGuard" / "GestureFlow AI" / "openwhispr")
    for path in candidates:
        try:
            if path.is_dir() and (path / "package.json").is_file():
                return path
        except OSError:
            continue
    return None


def compute_rms_level(pcm_int16: bytes) -> float:
    """Map raw 16-bit PCM audio bytes to a normalized 0..1 waveform amplitude."""
    if not pcm_int16 or len(pcm_int16) < 2:
        return 0.0
    sample_count = len(pcm_int16) // 2
    if sample_count <= 0:
        return 0.0
    try:
        import numpy as np

        samples = np.frombuffer(pcm_int16[: sample_count * 2], dtype=np.int16).astype(np.float32)
        samples /= 32768.0
        rms = float(np.sqrt(np.mean(samples * samples)))
    except Exception:
        total_sq = 0.0
        for idx in range(0, sample_count * 2, 2):
            val = int.from_bytes(pcm_int16[idx : idx + 2], "little", signed=True) / 32768.0
            total_sq += val * val
        rms = math.sqrt(total_sq / sample_count)

    if rms < 0.0025:
        return 0.0
    return min(1.0, (max(0.0, rms) * WAVEFORM_LEVEL_GAIN) ** WAVEFORM_LEVEL_EXPONENT)


def has_close_wispr_suffix(text: str) -> bool:
    """Return True if the last two spoken words are 'close wispr' / 'wispr close' (or whisper)."""
    tokens = [_norm_token(w) for w in str(text or "").split()]
    tokens = [t for t in tokens if t]
    if len(tokens) < 2:
        return False
    return (tokens[-2], tokens[-1]) in _TRAILING_CLOSE_PAIR_WORDS


def clean_dictation_transcript(text: str) -> tuple[str, bool]:
    """Remove leading 'open wispr' and trailing 'close wispr' / 'wispr close' commands.

    Crucially, if a recording ends via the 5-7s silence timeout without the stop command
    at the end, normal trailing words are preserved untouched. Only a matching trailing
    stop phrase ('close wispr' / 'wispr close' / 'close whisper' / 'whisper close')
    is removed.

    Returns ``(cleaned_text, stopped_by_command)``.
    """
    raw_words = str(text or "").strip().split()
    if not raw_words:
        return "", False

    # Build filtered list of non-empty normalized tokens paired with raw words
    words = [w for w in raw_words if w]

    # Strip repeated/leading 'open wispr' / 'wispr open' commands captured at utterance start
    while len(words) >= 2:
        t0, t1 = _norm_token(words[0]), _norm_token(words[1])
        if (t0, t1) in _LEADING_OPEN_PAIR_WORDS:
            words = words[2:]
            continue
        if len(words) >= 3 and t0 == "open" and (t1, _norm_token(words[2])) in _LEADING_OPEN_PAIR_WORDS:
            words = words[3:]
            continue
        break

    # Check if the utterance ends with a close-wispr command before doing any stripping
    stopped_by_command = False
    while len(words) >= 2:
        n1, n2 = _norm_token(words[-2]), _norm_token(words[-1])
        if (n1, n2) in _TRAILING_CLOSE_PAIR_WORDS:
            words = words[:-2]
            stopped_by_command = True
            # Also trim stray trailing punctuation on the newly exposed final word if only a comma
            if words and words[-1].endswith(","):
                words[-1] = words[-1].rstrip(",")
            continue
        break

    cleaned = re.sub(r"\s+", " ", " ".join(words)).strip()
    return cleaned, stopped_by_command


def type_text_at_cursor(text: str) -> bool:
    """Type Unicode text directly at the currently active cursor without clipboard clutter."""
    payload = str(text or "")
    if not payload:
        return True
    if sys.platform != "win32":
        return False

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)

        class _MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", wintypes.LONG),
                ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", wintypes.WORD),
                ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _HARDWAREINPUT(ctypes.Structure):
            _fields_ = [
                ("uMsg", wintypes.DWORD),
                ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD),
            ]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [
                ("mi", _MOUSEINPUT),
                ("ki", _KEYBDINPUT),
                ("hi", _HARDWAREINPUT),
            ]

        class _INPUT(ctypes.Structure):
            _fields_ = [
                ("type", wintypes.DWORD),
                ("union", _INPUTUNION),
            ]

        user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        user32.SendInput.restype = wintypes.UINT

        input_keyboard = 1
        keyeventf_keyup = 0x0002
        keyeventf_unicode = 0x0004
        vk_return = 0x0D

        events: list[_INPUT] = []
        for ch in payload:
            if ch == "\r":
                continue
            if ch == "\n":
                down = _INPUT(type=input_keyboard)
                down.union.ki = _KEYBDINPUT(wVk=vk_return, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
                up = _INPUT(type=input_keyboard)
                up.union.ki = _KEYBDINPUT(
                    wVk=vk_return, wScan=0, dwFlags=keyeventf_keyup, time=0, dwExtraInfo=0
                )
                events.extend((down, up))
                continue

            code_units = ch.encode("utf-16-le")
            for pos in range(0, len(code_units), 2):
                unit = int.from_bytes(code_units[pos : pos + 2], "little")
                down = _INPUT(type=input_keyboard)
                down.union.ki = _KEYBDINPUT(
                    wVk=0, wScan=unit, dwFlags=keyeventf_unicode, time=0, dwExtraInfo=0
                )
                up = _INPUT(type=input_keyboard)
                up.union.ki = _KEYBDINPUT(
                    wVk=0,
                    wScan=unit,
                    dwFlags=keyeventf_unicode | keyeventf_keyup,
                    time=0,
                    dwExtraInfo=0,
                )
                events.extend((down, up))

        if not events:
            return True
        arr = (_INPUT * len(events))(*events)
        sent = int(user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT)))
        return sent == len(events)
    except Exception:
        return False
