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
    "open vesper",
    "vesper open",
    "open with spear",
    "open with severe",
    "open this per",
    "open whisp",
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
    "close vesper",
    "vesper close",
    "close with spear",
    "close with severe",
    "close this per",
    "close with her",
    "clothes whisper",
    "closed whisper",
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
        ("open", "vesper"),
        ("vesper", "open"),
        ("open", "whisp"),
        ("start", "wispr"),
        ("start", "whisper"),
    }
)

_LEADING_OPEN_TRIPLE_WORDS: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("open", "with", "spear"),
        ("open", "with", "severe"),
        ("open", "this", "per"),
        ("open", "with", "her"),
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
        ("close", "vesper"),
        ("vesper", "close"),
        ("close", "whisp"),
        ("close", "crisper"),
        ("close", "prosper"),
        ("clothes", "whisper"),
        ("closed", "whisper"),
        ("stop", "wispr"),
        ("stop", "whisper"),
        ("stop", "vesper"),
    }
)

_TRAILING_CLOSE_TRIPLE_WORDS: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("close", "with", "spear"),
        ("close", "with", "severe"),
        ("close", "this", "per"),
        ("close", "is", "per"),
        ("close", "with", "her"),
        ("close", "we", "spur"),
        ("clothes", "with", "spear"),
        ("clothes", "with", "severe"),
        ("closed", "with", "spear"),
        ("stop", "with", "spear"),
    }
)

_CONTRACTION_MAP: dict[str, str] = {
    "im": "I'm",
    "ive": "I've",
    "ill": "I'll",
    "id": "I'd",
    "dont": "don't",
    "cant": "can't",
    "wont": "won't",
    "didnt": "didn't",
    "doesnt": "doesn't",
    "isnt": "isn't",
    "wasnt": "wasn't",
    "werent": "weren't",
    "hasnt": "hasn't",
    "havent": "haven't",
    "hadnt": "hadn't",
    "couldnt": "couldn't",
    "wouldnt": "wouldn't",
    "shouldnt": "shouldn't",
    "youre": "you're",
    "youve": "you've",
    "youll": "you'll",
    "theyre": "they're",
    "theyve": "they've",
    "theyll": "they'll",
    "weve": "we've",
    "thats": "that's",
    "whats": "what's",
    "heres": "here's",
    "theres": "there's",
    "wheres": "where's",
    "lets": "let's",
}


_FORCE_CLOSE_TRAILING_PAIRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("close", "with"),
        ("close", "this"),
        ("close", "is"),
        ("clothes", "with"),
        ("closed", "with"),
        ("stop", "with"),
        ("with", "spear"),
        ("with", "severe"),
        ("this", "per"),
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
    """Return True if trailing tokens are 'close wispr' / 'wispr close' (or common Vosk phonetics)."""
    tokens = [_norm_token(w) for w in str(text or "").split()]
    tokens = [t for t in tokens if t]
    if len(tokens) >= 3 and (tokens[-3], tokens[-2], tokens[-1]) in _TRAILING_CLOSE_TRIPLE_WORDS:
        return True
    if len(tokens) >= 2 and (tokens[-2], tokens[-1]) in _TRAILING_CLOSE_PAIR_WORDS:
        return True
    return False


def polish_dictation_grammar(text: str) -> str:
    """Clean ASR casing, English contractions, pronoun 'I', and common tech terms."""
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        return ""

    # Strip hesitant noise fillers at utterance start/end when isolated
    tokens = cleaned.split(" ")
    while tokens and _norm_token(tokens[0]) in ("uh", "um", "erm"):
        tokens.pop(0)
    while tokens and _norm_token(tokens[-1]) in ("uh", "um", "erm"):
        tokens.pop()
    if not tokens:
        return ""

    cleaned = " ".join(tokens)
    cleaned = re.sub(r"\b(?:gesture\s*flow)\b", "GestureFlow", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:open\s+wispr|open\s+whisper)\b", "OpenWhispr", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:wispr)\b", "Wispr", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(open|on|in|from|to|check)\s+get\s+up\b", r"\1 GitHub", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bi\s+(am|have|will|would|had)\b", lambda m: f"I {m.group(1)}", cleaned)
    cleaned = re.sub(r"\bi\s+(m|ve|ll|d)\b", lambda m: f"I'{m.group(1)}", cleaned)

    out_words: list[str] = []
    for raw_w in cleaned.split(" "):
        m = re.match(r"^([^A-Za-z0-9']*)([A-Za-z0-9']+)([^A-Za-z0-9']*)$", raw_w)
        if not m:
            out_words.append(raw_w)
            continue
        pre, core, post = m.groups()
        low = core.lower()
        if low == "i":
            fixed = "I"
        elif low in ("i'm", "i've", "i'll", "i'd"):
            fixed = "I" + low[1:]
        elif low in _CONTRACTION_MAP:
            fixed = _CONTRACTION_MAP[low]
        elif low == "ok":
            fixed = "OK"
        else:
            fixed = core
        out_words.append(f"{pre}{fixed}{post}")

    result = " ".join(out_words).strip()
    if result and result[0].isalpha():
        result = result[0].upper() + result[1:]
    return result


def clean_dictation_transcript(
    text: str,
    *,
    force_close_strip: bool = False,
    apply_grammar: bool = False,
) -> tuple[str, bool]:
    """Remove leading 'open wispr' and trailing 'close wispr' / 'wispr close' commands.

    Crucially, if a recording ends via the 5-7s silence timeout without the stop command
    at the end, normal trailing words are preserved untouched unless ``force_close_strip``
    indicates the separate close-command grammar recognizer matched.

    Returns ``(cleaned_text, stopped_by_command)``.
    """
    raw_words = str(text or "").strip().split()
    if not raw_words:
        return "", False

    words = [w for w in raw_words if w]

    # Strip repeated/leading 'open wispr' / 'open with spear' commands captured at start
    while words:
        if len(words) >= 3:
            t0, t1, t2 = _norm_token(words[0]), _norm_token(words[1]), _norm_token(words[2])
            if (t0, t1, t2) in _LEADING_OPEN_TRIPLE_WORDS:
                words = words[3:]
                continue
            if t0 == "open" and (t1, t2) in _LEADING_OPEN_PAIR_WORDS:
                words = words[3:]
                continue
        if len(words) >= 2:
            t0, t1 = _norm_token(words[0]), _norm_token(words[1])
            if (t0, t1) in _LEADING_OPEN_PAIR_WORDS:
                words = words[2:]
                continue
        if len(words) >= 1 and _norm_token(words[0]) in ("wispr", "whisper", "whispr", "vesper"):
            words = words[1:]
            continue
        break

    # Check if the utterance ends with a close-wispr command before doing any stripping
    stopped_by_command = False
    while words:
        if len(words) >= 3:
            n1, n2, n3 = _norm_token(words[-3]), _norm_token(words[-2]), _norm_token(words[-1])
            if (n1, n2, n3) in _TRAILING_CLOSE_TRIPLE_WORDS:
                words = words[:-3]
                stopped_by_command = True
                continue
        if len(words) >= 2:
            n1, n2 = _norm_token(words[-2]), _norm_token(words[-1])
            if (n1, n2) in _TRAILING_CLOSE_PAIR_WORDS:
                words = words[:-2]
                stopped_by_command = True
                if words and words[-1].endswith(","):
                    words[-1] = words[-1].rstrip(",")
                continue
        if force_close_strip and not stopped_by_command:
            if len(words) >= 2 and (_norm_token(words[-2]), _norm_token(words[-1])) in _FORCE_CLOSE_TRAILING_PAIRS:
                words = words[:-2]
                stopped_by_command = True
                continue
            if _norm_token(words[-1]) in (
                "close",
                "stop",
                "wispr",
                "whisper",
                "vesper",
                "spear",
                "severe",
            ):
                words.pop()
                continue
        break

    if force_close_strip:
        stopped_by_command = True

    cleaned = re.sub(r"\s+", " ", " ".join(words)).strip()
    if apply_grammar and cleaned:
        cleaned = polish_dictation_grammar(cleaned)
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
