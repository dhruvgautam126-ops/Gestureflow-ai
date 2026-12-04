"""OpenWhispr-compatible voice dictation, transcript cleanup, and Windows typing."""

from __future__ import annotations

import ctypes
import math
import os
import re
import sys
import threading
from ctypes import wintypes
from pathlib import Path

from gestureflow_ai.paths import get_app_root

# OpenWhispr waveform perceptual curve (from OpenWhispr waveformMath.ts)
WAVEFORM_LEVEL_GAIN = 8.0
WAVEFORM_LEVEL_EXPONENT = 0.75
DICTATION_SILENCE_TIMEOUT_SECONDS = 6.0

WISPR_LANGUAGE_MODES: dict[str, tuple[str | None, str, str]] = {
    "hinglish": (
        None,
        "Hinglish (Hindi + English)",
        "नमस्ते Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "en": (
        "en",
        "English (IN / Global)",
        "Hey, my name is Dhruv Gautam, creator of GestureFlow AI and OpenWhispr.",
    ),
    "hi": (
        "hi",
        "हिन्दी (Proper Hindi)",
        "नमस्ते, मेरा नाम ध्रुव गौतम है। यह शुद्ध हिन्दी देवनागरी है।",
    ),
    "bn": (
        "bn",
        "বাঙালি (Bengali)",
        "নমaste Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "ta": (
        "ta",
        "தமிழ் (Tamil)",
        "நமஸ்தே Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "te": (
        "te",
        "తెలుగు (Telugu)",
        "నమస్కారం Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "mr": (
        "mr",
        "मराठी (Marathi)",
        "नमस्कार Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "ur": (
        "ur",
        "اردو (Urdu)",
        "آداب dictators Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "ar": (
        "ar",
        "العربية (Arabic)",
        "مرحبا Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "es": (
        "es",
        "Español (Spanish)",
        "Hola, mi nombre es Dhruv Gautam, creador de GestureFlow AI y OpenWhispr.",
    ),
    "fr": (
        "fr",
        "Français (French)",
        "Bonjour, je m'appelle Dhruv Gautam, créateur de GestureFlow AI et OpenWhispr.",
    ),
    "de": (
        "de",
        "Deutsch (German)",
        "Hallo, ich bin Dhruv Gautam, Ersteller von GestureFlow AI und OpenWhispr.",
    ),
    "ja": (
        "ja",
        "日本語 (Japanese)",
        "こんにちは、Dhruv Gautam、GestureFlow AIとOpenWhisprの作成者です。",
    ),
    "ko": (
        "ko",
        "한국어 (Korean)",
        "안녕하세요, Dhruv Gautam,GestureFlow AI와 OpenWhispr의 제작자입니다.",
    ),
    "zh": (
        "zh",
        "中文 (Chinese Mandarin)",
        "你好，Dhruv Gautam，GestureFlow AI和OpenWhispr的创建者。",
    ),
    "ru": (
        "ru",
        "Русский (Russian)",
        "Привет, Dhruv Gautam, создатель GestureFlow AI и OpenWhispr.",
    ),
    "pt": (
        "pt",
        "Português (Portuguese)",
        "Olá, meu nome é Dhruv Gautam, criador do GestureFlow AI e OpenWhispr.",
    ),
    "id": (
        "id",
        "Bahasa Indonesia (Indonesian)",
        "Halo, nama saya Dhruv Gautam, pembuat GestureFlow AI dan OpenWhispr.",
    ),
    "it": (
        "it",
        "Italiano (Italian)",
        "Ciao, sono Dhruv Gautam, creatore di GestureFlow AI e OpenWhispr.",
    ),
    "tr": (
        "tr",
        "Türkçe (Turkish)",
        "Merhaba, Dhruv Gautam, GestureFlow AI ve OpenWhispr yaratıcısı.",
    ),
    "fa": (
        "fa",
        "فارسی (Persian/Farsi)",
        "سلام، Dhruv Gautam, Generator GestureFlow AI و OpenWhispr.",
    ),
}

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
        ("close", "it"),
        ("a", "clause"),
        ("the", "clause"),
        ("clothes", "with"),
        ("closed", "with"),
        ("stop", "with"),
        ("with", "spear"),
        ("with", "severe"),
        ("this", "per"),
        ("band", "karo"),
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


def polish_dictation_grammar(text: str, *, language_mode: str = "hinglish") -> str:
    """Clean ASR casing, Indian-English / Hinglish proper nouns, contractions, and punctuation."""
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
    # Repair frequent speech-to-text slurs for creator & project entities
    cleaned = re.sub(
        r"\b(?:drove\s+them|dhruv\s+gautham|dhruv\s+got\s*em|dhruv\s+got\s+them|bruce\s+goddamn)\b",
        "Dhruv Gautam",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\bdhruv\b", "Dhruv", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bgautam\b", "Gautam", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\b(?:vansh\s+chaudhary|once\s+chaudhary|vansh\s+choudhary|vansh\s+chaudhry)\b",
        "Vansh Chaudhary",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\bvansh\b", "Vansh", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bchaudhary\b", "Chaudhary", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\b(?:or\s+just\s+airflow(?:\s+a)?|of\s+just\s+airflow)\b",
        "of GestureFlow AI",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\b(?:gesture\s*flow\s*a\.?\s*i\.?|gesture\s+flowing|just\s+airflow(?:\s*a\.?\s*i\.?)?)\b",
        "GestureFlow AI",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\b(?:gesture\s*flow)\b", "GestureFlow", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"\b(?:open\s+wispr|open\s+whisper|open\s+visper|ओपन\s+विस्पर|ओपन\s+व्हिस्पर)\b",
        "OpenWhispr",
        cleaned,
        flags=re.IGNORECASE,
    )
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
    result = re.sub(r"^(Hey|Hi|Hello)\s+(?=my\s+name\s+is\b)", r"\1, ", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+([,.;!?।])", r"\1", result)
    # Capitalize only Latin starting letters cleanly without mangling Unicode Devanagari
    if result and "a" <= result[0] <= "z":
        result = result[0].upper() + result[1:]
    _ = language_mode
    return result


def clean_dictation_transcript(
    text: str,
    *,
    force_close_strip: bool = False,
    apply_grammar: bool = False,
    language_mode: str = "hinglish",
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
                "clause",
                "closed",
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
        cleaned = polish_dictation_grammar(cleaned, language_mode=language_mode)
    return cleaned, stopped_by_command


class WhisperDictationEngine:
    """Offline multilingual Whisper engine supporting Indian English, Devanagari Hindi, and Hinglish."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._load_failed = False

    @staticmethod
    def resolve_model_location() -> str | None:
        bundled = get_app_root() / "models" / "whisper" / "base"
        if bundled.is_dir() and (bundled / "model.bin").is_file():
            return str(bundled)
        if getattr(sys, "frozen", False):
            exe_rel = Path(sys.executable).resolve().parent / "models" / "whisper" / "base"
            if exe_rel.is_dir() and (exe_rel / "model.bin").is_file():
                return str(exe_rel)
        return "base"

    def is_available(self) -> bool:
        if self._load_failed:
            return False
        try:
            import faster_whisper  # noqa: F401
            import numpy  # noqa: F401

            return True
        except Exception:
            return False

    def _ensure_model(self):
        with self._lock:
            if self._model is not None:
                return self._model
            if self._load_failed:
                return None
            try:
                from faster_whisper import WhisperModel

                loc = self.resolve_model_location() or "base"
                local_only = loc != "base"
                try:
                    self._model = WhisperModel(
                        loc,
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=4,
                        local_files_only=True,
                    )
                except Exception:
                    if local_only:
                        raise
                    self._model = WhisperModel(
                        "base",
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=4,
                        local_files_only=False,
                    )
                return self._model
            except Exception:
                self._load_failed = True
                return None

    def warmup_async(self) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") or not self.is_available():
            return
        threading.Thread(
            target=self._ensure_model,
            name="GestureFlowWhisperWarmup",
            daemon=True,
        ).start()

    def transcribe_pcm(
        self,
        pcm_int16: bytes,
        *,
        language_mode: str = "hinglish",
        trim_tail_seconds: float = 0.0,
    ) -> str | None:
        """Transcribe raw 16 kHz mono PCM int16 bytes into clean English, Devanagari Hindi, or Hinglish."""
        if not pcm_int16 or len(pcm_int16) < 6400:
            return None
        model = self._ensure_model()
        if model is None:
            return None

        import numpy as np

        samples = np.frombuffer(pcm_int16, dtype=np.int16).astype(np.float32) / 32768.0
        if trim_tail_seconds > 0.0 and len(samples) > int(16000 * (trim_tail_seconds + 0.6)):
            samples = samples[: -int(16000 * trim_tail_seconds)]
        active_mask = np.abs(samples) > 0.008
        if active_mask.any():
            start_idx = max(0, int(np.argmax(active_mask)) - 1920)
            end_idx = min(len(samples), len(samples) - int(np.argmax(active_mask[::-1])) + 2400)
            if end_idx > start_idx:
                samples = samples[start_idx:end_idx]
        if len(samples) < 4000:
            return None

        mode_key = language_mode if language_mode in WISPR_LANGUAGE_MODES else "hinglish"
        lang_code, _label, prompt = WISPR_LANGUAGE_MODES[mode_key]

        decode_opts = dict(
            beam_size=1,
            condition_on_previous_text=False,
            vad_filter=False,
            max_new_tokens=112,
            repetition_penalty=1.2,
            no_repeat_ngram_size=3,
            compression_ratio_threshold=2.0,
            no_speech_threshold=0.55,
            hotwords="Dhruv Gautam, Vansh Chaudhary, GestureFlow AI, OpenWhispr",
        )

        with self._lock:
            segs, info = model.transcribe(
                samples,
                language=lang_code,
                initial_prompt=prompt,
                **decode_opts,
            )
            text = " ".join(s.text.strip() for s in segs if s.text and s.text.strip()).strip()
            # Guard against Urdu/Arabic script in Hinglish/Auto mode -> enforce Devanagari Hindi
            detected = getattr(info, "language", "") or ""
            if lang_code is None and (
                detected in ("ur", "ar", "ps", "sd", "fa")
                or re.search(r"[\u0600-\u06FF]", text)
            ):
                segs_hi, _ = model.transcribe(
                    samples,
                    language="hi",
                    initial_prompt=WISPR_LANGUAGE_MODES["hi"][2],
                    **decode_opts,
                )
                text = " ".join(s.text.strip() for s in segs_hi if s.text and s.text.strip()).strip()
        return text


def type_text_at_cursor(text: str) -> bool:
    """Type Unicode text directly at the currently active cursor without clipboard clutter."""
    payload = str(text or "")
    if not payload:
        return True
    if sys.platform == "darwin":
        try:
            import subprocess

            subprocess.run(["pbcopy"], input=payload.encode("utf-8"), check=True, timeout=2)
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    'tell application "System Events" to keystroke "v" using command down',
                ],
                check=False,
                timeout=3,
            )
            return True
        except Exception:
            return False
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
