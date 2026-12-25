"""Offline Windows System Tray and Speech Recognition wake/hide controller."""

from __future__ import annotations

import base64
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from gestureflow_ai.voice_dictation import (
    DEFAULT_WISPR_LANGUAGE,
    DICTATION_SILENCE_TIMEOUT_SECONDS,
    VOICE_WISPR_CLOSE_PHRASES,
    VOICE_WISPR_OPEN_PHRASES,
    WISPR_LANGUAGE_MODES,
    _WISPR_LANGUAGE_ALIASES,
    WhisperDictationEngine,
    clean_dictation_transcript,
    compute_rms_level,
    has_close_wispr_suffix,
    normalize_wispr_language,
)

VOICE_ARISE_PHRASES: tuple[str, ...] = (
    "gestureflow arise",
    "gesture arise gestureflow",
    "arise gestureflow",
    "gestureflow rise",
    "gesture flow rise",
    "gestureflow open",
    "open gestureflow",
    "open open",
    "open",
    "show gestureflow",
    # Short & natural wake phrases + phonetic near-matches for closed grammar
    "arise",
    "a rise",
    "rise",
    "a rice",
    "arrive",
    "arrived",
    "her eyes",
    "are eyes",
    "uh rise",
    "high rise",
    "in the mic arise",
    "arise now",
    "wake up",
    "wake up gestureflow",
    "gestureflow",
    "open app",
    "gesture flow arise",
    "gesture flow open",
    "open gesture flow",
    "show gesture flow",
)

VOICE_CLOSE_PHRASES: tuple[str, ...] = (
    "shadow sleep",
    "shadow",
    "sleep",
    "gestureflow shadow sleep",
    "gestureflow sleep",
    "gestureflow close",
    "close gestureflow",
    "close the gestureflow",
    "hide gestureflow",
    "gestureflow hide",
    "close gesture flow",
    "hide gesture flow",
    # Short & natural close-to-tray phrases + phonetic near-matches
    "close",
    "clothes",
    "closed",
    "close app",
    "close window",
    "close the window",
    "hide app",
    "hide window",
    "go to tray",
)

VOICE_MINI_PHRASES: tuple[str, ...] = (
    "gestureflow mini",
    "gestureflow min",
    "gesture flow min",
    "gestureflow minimize",
    "gesture flow minimize",
    "mini view gestureflow",
    "gestureflow mini view",
    "gesture flow mini",
    "mini gesture flow",
    "mini view",
    "minimize",
    "minimize window",
    "minimize gestureflow",
    "mini",
)

VOICE_EXIT_PHRASES: tuple[str, ...] = (
    "exit",
    "ex it",
    "exit gestureflow",
    "exit gesture flow",
    "exit app",
    "quit gestureflow",
    "quit gesture flow",
    "shut down gestureflow",
)

VOICE_CONTROL_PHRASES: tuple[str, ...] = (
    "find",
    "find camera",
    "find cameras",
    "search camera",
    "select camera zero",
    "select camera one",
    "select camera two",
    "select camera number zero",
    "select camera number one",
    "select camera number two",
    "select the camera number one",
    "select the camera number zero",
    "select the camera number two",
    "camera number zero",
    "camera number one",
    "camera number two",
    "camera zero",
    "camera one",
    "camera two",
    "activate camera",
    "activate the camera",
    "open camera",
    "open the camera",
    "close camera",
    "close the camera",
    "deactivate camera",
    "turn on camera",
    "turn on the camera",
    "turn off camera",
    "turn off the camera",
    "start camera",
    "start the camera",
    "stop camera",
    "stop the camera",
    "switch on the ai",
    "switch off the ai",
    "ai on",
    "ai off",
    "start ai",
    "start the ai",
    "stop ai",
    "stop the ai",
    "turn on ai",
    "turn off ai",
    "switch on the mouse",
    "switch off the mouse",
    "mouse on",
    "mouse off",
    "start mouse",
    "start the mouse",
    "stop mouse",
    "stop the mouse",
    "start all",
    "stop all",
    "turn on all",
    "turn off all",
    "camera on",
    "camera off",
    "voice on",
    "voice off",
    "turn on the ai",
    "turn off the ai",
    "enable the ai",
    "disable the ai",
    "switch on and off the ai",
    "switch on and switch off the ai",
    "switch on and switch off the mouse",
    "enable the mouse",
    "enable mouse",
    "turn on the mouse",
    "close the mouse",
    "close mouse",
    "disable the mouse",
    "turn off the mouse",
    "full to full screen",
    "full screen",
    "go full screen",
    "enter full screen",
    "exit full screen",
    "exit from full screen",
    "leave full screen",
    "close full screen",
    "normal screen",
    "expand",
    "expand window",
    "expand the window",
    "maximize",
    "maximize window",
    "display",
    "show guide",
    "open guide",
    "open gestures",
    "open specs",
    "open settings",
    "open tune",
    "open privacy",
    "show privacy",
    "open share",
    "open share drop",
    "open whisper english",
    "open whisper hindi",
    "open whisper hindi english",
    "hinglish",
    "hinglish mode",
    "use hinglish",
    "english mode",
    "hindi mode",
    "hindi english mode",
    "bilingual mode",
    "use english",
    "use proper hindi",
    "mini mode",
    "go mini",
    "open mini",
    "repository",
    "repositories",
    "open repositories",
    "open repository",
)


_VOSK_NOISE_FILTER_PHRASES: frozenset[str] = frozenset(
    {
        "gesture arise gestureflow",
        "a rise",
        "a rice",
        "her eyes",
        "are eyes",
        "uh rise",
        "high rise",
        "in the mic arise",
        "shadow",
        "sleep",
        "mini",
        "minimize",
        "closed",
        "clothes",
        "clothes whisper",
        "ex it",
        "shut down gestureflow",
        "open with spear",
        "open with severe",
        "open this per",
        "close with spear",
        "close with severe",
        "close this per",
        "close with her",
    }
)


def build_vosk_command_grammar() -> list[str]:
    """Return crisp, in-vocabulary command phrases + [unk] for Vosk KaldiRecognizer."""
    tokens_to_replace = {
        "gestureflow": "gesture flow",
        "wispr": "whisper",
        "whispr": "whisper",
        "wispar": "whisper",
        "vesper": "whisper",
        "vissper": "whisper",
        "visper": "whisper",
        "whisp": "whisper",
        "fullscreen": "full screen",
    }
    seen: set[str] = set()
    grammar: list[str] = []
    for raw in (
        "open listener",
        "listener open",
        "start listener",
        "close listener",
        "listener close",
        "stop listener",
        "open listener english",
        "open listener hindi",
        "open listener hindi english",
        "open whisper",
        "whisper open",
        "start whisper",
        "close whisper",
        "whisper close",
        "stop whisper",
        "gesture flow arise",
        "gesture flow close",
        "gesture flow mini",
        "gesture flow open",
        "open guide",
        "show guide",
        "display guide",
        "open display",
        *VOICE_CONTROL_PHRASES,
        *VOICE_ARISE_PHRASES,
        *VOICE_CLOSE_PHRASES,
        *VOICE_MINI_PHRASES,
        *VOICE_EXIT_PHRASES,
    ):
        if raw.lower().strip() in _VOSK_NOISE_FILTER_PHRASES:
            continue
        words = [tokens_to_replace.get(w, w) for w in raw.lower().split()]
        phrase = " ".join(words).strip()
        if phrase and phrase not in seen:
            seen.add(phrase)
            grammar.append(phrase)
    grammar.append("[unk]")
    return grammar

ALL_VOICE_PHRASES: tuple[str, ...] = (
    VOICE_WISPR_OPEN_PHRASES
    + VOICE_WISPR_CLOSE_PHRASES
    + VOICE_CONTROL_PHRASES
    + VOICE_ARISE_PHRASES
    + VOICE_CLOSE_PHRASES
    + VOICE_MINI_PHRASES
    + VOICE_EXIT_PHRASES
)

_SPOKEN_CAMERA_DIGITS: dict[str, int] = {
    "0": 0,
    "zero": 0,
    "oh": 0,
    "1": 1,
    "one": 1,
    "won": 1,
    "2": 2,
    "two": 2,
    "too": 2,
    "to": 2,
    "3": 3,
    "three": 3,
    "4": 4,
    "four": 4,
    "for": 4,
    "5": 5,
    "five": 5,
    "6": 6,
    "six": 6,
    "7": 7,
    "seven": 7,
    "8": 8,
    "eight": 8,
    "9": 9,
    "nine": 9,
}


def normalize_voice_phrase(phrase: str) -> str:
    """Normalize a recognized speech string for deterministic wake-phrase matching."""
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", str(phrase or "").lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"\bgesture\s+flow\b", "gestureflow", cleaned)
    cleaned = re.sub(r"\bfullscreen\b", "full screen", cleaned)
    cleaned = re.sub(r"\ba\s+i\b", "ai", cleaned)
    cleaned = re.sub(
        r"\b(switch\s+(?:on|off)(?:\s+and\s+(?:switch\s+)?off)?(?:\s+the)?|turn\s+(?:on|off)(?:\s+the)?)\s+eye\b",
        r"\1 ai",
        cleaned,
    )
    return cleaned


def parse_voice_phrase(
    phrase: str,
    confidence: float = 1.0,
    min_confidence: float = 0.48,
) -> str | None:
    """Map an offline recognized phrase + confidence to an internal UI/system action or None."""
    if confidence < min_confidence:
        return None
    normalized = normalize_voice_phrase(phrase)
    if not normalized:
        return None

    # 1. Check Wispr dictation & language triggers BEFORE generic "open" / "close" window commands
    if normalized in {normalize_voice_phrase(p) for p in VOICE_WISPR_OPEN_PHRASES}:
        return "wispr_open"
    if normalized in {normalize_voice_phrase(p) for p in VOICE_WISPR_CLOSE_PHRASES}:
        return "wispr_close"

    words = normalized.split()
    has_hindi = "hindi" in words
    has_english = "english" in words
    has_hinglish = ("hinglish" in words) or ("bilingual" in words) or (has_hindi and has_english)
    alias_lang: str | None = None
    if has_hinglish:
        alias_lang = "hinglish"
    elif has_hindi:
        alias_lang = "hi"
    elif has_english:
        alias_lang = "en"
    else:
        for tok in words:
            if len(tok) >= 3 and tok in _WISPR_LANGUAGE_ALIASES:
                alias_lang = _WISPR_LANGUAGE_ALIASES[tok]
                break

    if any(w in ("listener", "listner", "wispr", "whisper", "whispr", "vesper", "whisp") for w in words):
        if any(w in ("close", "clothes", "closed", "stop") for w in words):
            return "wispr_close"
        if any(w in ("open", "start", "switch") for w in words):
            if alias_lang is not None:
                return f"wispr_open:{alias_lang}"
            return "wispr_open"
    if alias_lang is not None and (
        "mode" in words
        or "use" in words
        or "proper" in words
        or "switch" in words
        or normalized == "hinglish"
    ):
        return f"wispr_lang:{alias_lang}"
    if any(p in normalized for p in ("open with spear", "open with severe", "open this per", "open with her")):
        return "wispr_open"
    if any(p in normalized for p in ("close with spear", "close with severe", "close this per", "close with her")):
        return "wispr_close"

    # 2. Camera selection ("select the camera number 1", "camera 0", "camera number one")
    if "camera" in words:
        cam_idx_pos = words.index("camera")
        tail_words = words[cam_idx_pos + 1 :]
        if tail_words and tail_words[0] in ("number", "no"):
            tail_words = tail_words[1:]
        for tok in tail_words[:2]:
            if tok in _SPOKEN_CAMERA_DIGITS:
                return f"camera_select:{_SPOKEN_CAMERA_DIGITS[tok]}"
        if any(w in ("find", "search", "scan") for w in words):
            return "camera_find"
        if any(w in ("activate", "open", "start", "on", "enable") for w in words):
            return "camera_on"
        if any(w in ("deactivate", "close", "stop", "off", "disable") for w in words):
            return "camera_off"

    # 3. Camera Find ("find")
    if "find" in words and len(words) <= 3:
        return "camera_find"
    if "search camera" in normalized or "scan camera" in normalized:
        return "camera_find"

    # 3b. Voice Wake & Mirror Preview controls
    if "voice" in words:
        has_on = any(w in ("on", "enable", "start", "activate", "unmute") for w in words)
        has_off = any(w in ("off", "disable", "stop", "deactivate", "mute") for w in words)
        if (has_on and has_off) or "toggle" in words:
            return "toggle_voice"
        if has_on:
            return "voice_on"
        if has_off:
            return "voice_off"
    if normalized in ("mute", "unmute"):
        return "voice_off" if normalized == "mute" else "voice_on"
    if "mirror" in words:
        if any(w in ("on", "enable", "activate") for w in words):
            return "mirror_on"
        if any(w in ("off", "disable", "deactivate") for w in words):
            return "mirror_off"
        return "mirror_toggle"

    # 4. AI Switch ("switch on the AI", "switch off the AI", "switch on and off the AI")
    if "ai" in words:
        has_on = any(w in ("on", "enable", "start", "activate", "resume") for w in words)
        has_off = any(w in ("off", "disable", "stop", "deactivate", "pause") for w in words)
        if (has_on and has_off) or "toggle" in words:
            return "ai_toggle"
        if has_on:
            return "ai_on"
        if has_off:
            return "ai_off"

    # 5. Mouse Switch ("enable the mouse", "close the mouse", "switch on/off the mouse")
    if "mouse" in words:
        has_on = any(w in ("on", "enable", "enabled", "start", "activate") for w in words)
        has_off = any(w in ("off", "disable", "disabled", "stop", "deactivate", "close") for w in words)
        if (has_on and has_off) or "toggle" in words:
            return "mouse_toggle"
        if has_on:
            return "mouse_on"
        if has_off:
            return "mouse_off"

    # 5b. Start All / Stop All master controls
    if "all" in words:
        if any(w in ("start", "on", "enable", "activate") for w in words):
            return "start_all"
        if any(w in ("stop", "off", "disable", "deactivate") for w in words):
            return "stop_all"

    # 6. Fullscreen & Expand (checked BEFORE generic "exit" / "close"!)
    if "full screen" in normalized or "fullscreen" in words or normalized == "normal screen":
        if normalized == "normal screen" or any(w in ("exit", "leave", "off", "close", "stop", "disable", "normal", "restore") for w in words):
            return "fullscreen_off"
        return "fullscreen_on"
    if any(w in ("expand", "expanded", "maximize", "maximise") for w in words):
        return "expand"

    # 7. Display / Guide, Tabs, Privacy, Share Drop & Repository
    if "display" in words or "guide" in words:
        return "guide_open"
    if "privacy" in words and ("open" in words or "show" in words):
        return "tab_privacy"
    if "gestures" in words and ("open" in words or "show" in words):
        return "tab_gestures"
    if any(w in ("specs", "settings") for w in words) and ("open" in words or "show" in words):
        return "tab_specs"
    if "tune" in words and ("open" in words or "show" in words):
        return "tab_tune"
    if "share" in words and ("open" in words or "drop" in words):
        return "share_open"
    if any(w in ("repository", "repositories", "repo") for w in words) or (
        "github" in words and ("open" in words or len(words) <= 2)
    ):
        return "repo_open"

    # 8. Exact wake / tray / mini / exit phrases
    if normalized in {normalize_voice_phrase(p) for p in VOICE_ARISE_PHRASES}:
        return "show"
    if normalized in {normalize_voice_phrase(p) for p in VOICE_CLOSE_PHRASES}:
        return "hide"
    if normalized in {normalize_voice_phrase(p) for p in VOICE_MINI_PHRASES}:
        return "mini"
    if normalized in {normalize_voice_phrase(p) for p in VOICE_EXIT_PHRASES}:
        return "exit"

    # Keyword fallback (strict multi-word / explicit intent only — prevent ambient auto-minimize)
    if (
        any(w in ("arise", "arises", "rise", "arrive", "arrived", "arisen") for w in words)
        or any(p in normalized for p in ("a rise", "uh rise", "a rice", "her eyes", "are eyes", "high rise"))
    ):
        return "show"
    if "shadow sleep" in normalized or "sleep gestureflow" in normalized or "hide gestureflow" in normalized:
        return "hide"
    if "open" in words and ("gestureflow" in words or normalized == "open" or normalized == "open open"):
        return "show"
    if (
        "mini view" in normalized
        or "mini mode" in normalized
        or normalized in ("go mini", "open mini")
        or "minimize window" in normalized
        or "minimize gestureflow" in normalized
        or ("mini" in words and "gestureflow" in words)
    ):
        return "mini"
    if ("exit" in words or "quit" in words) and ("gestureflow" in words or normalized in ("exit", "quit")):
        return "exit"
    if "close" in words and "gestureflow" in words:
        return "hide"
    return None


@dataclass(slots=True)
class TrayVoiceEvent:
    """Normalized UI/voice event received from the background host."""

    kind: str  # "action" | "voice" | "status" | "wispr"
    action: str | None = None
    phrase: str = ""
    confidence: float = 0.0
    voice_available: bool | None = None
    voice_listening: bool | None = None
    reason: str = ""
    text: str = ""
    stopped_by_command: bool = False


def build_powershell_host_script(
    *,
    app_title: str = "GestureFlow AI",
    enable_voice: bool = True,
    autostart_enabled: bool = False,
    icon_path: str | None = None,
    enable_sapi_engine: bool | None = None,
) -> str:
    """Return the self-contained Windows WinForms Tray + System.Speech PowerShell script."""
    title_escaped = app_title.replace("'", "''")
    icon_escaped = str(icon_path or "").replace("'", "''")
    use_sapi = bool(enable_voice) if enable_sapi_engine is None else bool(enable_sapi_engine)
    voice_init = "$true" if enable_voice else "$false"
    sapi_init = "$true" if use_sapi else "$false"
    auto_init = "$true" if autostart_enabled else "$false"
    choices_literal = ", ".join(f"'{p}'" for p in ALL_VOICE_PHRASES) if use_sapi else ""

    return f"""
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$voiceWanted = {voice_init}
$sapiEnabled = {sapi_init}
$autostartWanted = {auto_init}
$iconFile = '{icon_escaped}'
$voiceAvailable = $false
$voiceListening = $false
$engine = $null
$recognizing = $false

$appCtx = New-Object System.Windows.Forms.ApplicationContext

function Emit-Json($obj) {{
    try {{
        $line = ($obj | ConvertTo-Json -Compress)
        [Console]::Out.WriteLine($line)
        [Console]::Out.Flush()
    }} catch {{}}
}}

function New-TrayIcon {{
    if ($iconFile -and (Test-Path -LiteralPath $iconFile)) {{
        try {{
            return New-Object System.Drawing.Icon($iconFile)
        }} catch {{}}
    }}
    $bmp = New-Object System.Drawing.Bitmap(32, 32)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $bgBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 11, 23, 39))
    $ringPen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 56, 189, 248), 2.5)
    $coreBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 34, 211, 238))
    $g.FillEllipse($bgBrush, 1, 1, 30, 30)
    $g.DrawEllipse($ringPen, 2.5, 2.5, 27, 27)
    $g.FillEllipse($coreBrush, 11, 11, 10, 10)
    $g.Dispose()
    $bgBrush.Dispose()
    $ringPen.Dispose()
    $coreBrush.Dispose()
    $hicon = $bmp.GetHicon()
    return [System.Drawing.Icon]::FromHandle($hicon)
}}

$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = New-TrayIcon
$notify.Text = '{title_escaped} (Offline)'
$notify.Visible = $true

$menu = New-Object System.Windows.Forms.ContextMenuStrip
$itemOpen = $menu.Items.Add('Arise / Open GestureFlow AI (Ctrl+Alt+A)')
$itemMini = $menu.Items.Add('Mini Floating View (Ctrl+Alt+M)')
$itemHide = $menu.Items.Add('Shadow Sleep to Tray (Ctrl+Alt+S)')
$itemWispr = $menu.Items.Add('GESTRA · Listener Voice Keyboard (Ctrl+Alt+W)')
$null = $menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))
$itemVoice = New-Object System.Windows.Forms.ToolStripMenuItem('Voice Wake (Offline)')
$itemVoice.Checked = $voiceWanted
$null = $menu.Items.Add($itemVoice)
$itemAuto = New-Object System.Windows.Forms.ToolStripMenuItem('Run 24/7 at Windows Login')
$itemAuto.Checked = $autostartWanted
$null = $menu.Items.Add($itemAuto)
$null = $menu.Items.Add((New-Object System.Windows.Forms.ToolStripSeparator))
$itemExit = $menu.Items.Add('Exit GestureFlow AI')
$notify.ContextMenuStrip = $menu

$itemOpen.Add_Click({{ Emit-Json @{{ type='action'; action='show' }} }})
$itemMini.Add_Click({{ Emit-Json @{{ type='action'; action='mini' }} }})
$itemHide.Add_Click({{ Emit-Json @{{ type='action'; action='hide' }} }})
$itemWispr.Add_Click({{ Emit-Json @{{ type='action'; action='wispr_toggle' }} }})
$itemVoice.Add_Click({{ Emit-Json @{{ type='action'; action='toggle_voice' }} }})
$itemAuto.Add_Click({{ Emit-Json @{{ type='action'; action='toggle_autostart' }} }})
$itemExit.Add_Click({{ Emit-Json @{{ type='action'; action='exit' }} }})

$notify.Add_MouseUp({{
    param($s, $e)
    if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {{
        Emit-Json @{{ type='action'; action='show' }}
    }}
}})

function Set-VoiceState([bool]$on) {{
    $script:voiceWanted = $on
    $itemVoice.Checked = $on
    if (-not $script:sapiEnabled) {{
        return
    }}
    if (-not $script:voiceAvailable -or $null -eq $script:engine) {{
        $script:voiceListening = $false
        Emit-Json @{{ type='status'; voice_available=$script:voiceAvailable; voice_listening=$false; reason='Recognizer unavailable' }}
        return
    }}
    try {{
        if ($on -and -not $script:recognizing) {{
            $script:engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
            $script:recognizing = $true
            $script:voiceListening = $true
        }} elseif (-not $on -and $script:recognizing) {{
            $script:engine.RecognizeAsyncCancel()
            $script:recognizing = $false
            $script:voiceListening = $false
        }}
        Emit-Json @{{ type='status'; voice_available=$true; voice_listening=$script:voiceListening; reason='' }}
    }} catch {{
        $script:voiceListening = $false
        Emit-Json @{{ type='status'; voice_available=$false; voice_listening=$false; reason=$_.Exception.Message }}
    }}
}}

if ($sapiEnabled) {{
try {{
    Add-Type -AssemblyName System.Speech
    $installed = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()
    $chosen = $installed | Where-Object {{ $_.Culture.Name -eq 'en-US' }} | Select-Object -First 1
    if ($null -eq $chosen) {{ $chosen = $installed | Select-Object -First 1 }}
    if ($null -ne $chosen) {{
        $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($chosen)
        $choices = New-Object System.Speech.Recognition.Choices(@({choices_literal}))
        $gb = New-Object System.Speech.Recognition.GrammarBuilder
        $gb.Culture = $chosen.Culture
        $gb.Append($choices)
        $grammar = New-Object System.Speech.Recognition.Grammar($gb)
        $grammar.Priority = 10
        $engine.LoadGrammar($grammar)
        try {{
            # Require solid confidence so ambient noise / mumbling never triggers accidental minimize or close
            $engine.UpdateRecognizerSetting("CFGConfidenceRejectionThreshold", 52)
        }} catch {{}}
        $engine.SetInputToDefaultAudioDevice()
        $engine.BabbleTimeout = [TimeSpan]::FromSeconds(2.5)
        $engine.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(320)
        $engine.Add_SpeechRecognized({{
            param($sender, $args)
            if ($null -ne $args -and $null -ne $args.Result) {{
                Emit-Json @{{
                    type='voice'
                    phrase=$args.Result.Text
                    confidence=[Math]::Round([double]$args.Result.Confidence, 4)
                }}
            }}
        }})
        $engine.Add_RecognizeCompleted({{
            param($sender, $args)
            $script:recognizing = $false
            # If recognition stops while wanted and not errored, restart cleanly
            if ($script:voiceWanted -and ($null -eq $args -or (-not $args.Cancelled -and $null -eq $args.Error))) {{
                try {{
                    $script:engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
                    $script:recognizing = $true
                }} catch {{
                    $script:recognizing = $false
                    $script:voiceListening = $false
                    Emit-Json @{{ type='status'; voice_available=$false; voice_listening=$false; reason=$_.Exception.Message }}
                }}
            }}
        }})
        $voiceAvailable = $true
        Set-VoiceState $voiceWanted
    }} else {{
        Emit-Json @{{ type='status'; voice_available=$false; voice_listening=$false; reason='No offline speech recognizer installed' }}
    }}
}} catch {{
    $voiceAvailable = $false
    Emit-Json @{{ type='status'; voice_available=$false; voice_listening=$false; reason=$_.Exception.Message }}
}}
}}

$script:readTask = $null
try {{
    $script:readTask = [Console]::In.ReadLineAsync()
}} catch {{
    $script:readTask = $null
}}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 120
$timer.Add_Tick({{
    while ($null -ne $script:readTask -and $script:readTask.IsCompleted) {{
        $msg = $null
        try {{
            $msg = $script:readTask.GetAwaiter().GetResult()
        }} catch {{
            $msg = $null
        }}
        if ($null -eq $msg) {{
            $timer.Stop()
            $appCtx.ExitThread()
            return
        }}
        if ($msg -eq 'QUIT') {{
            $timer.Stop()
            $appCtx.ExitThread()
            return
        }} elseif ($msg -eq 'VOICE_ON') {{
            Set-VoiceState $true
        }} elseif ($msg -eq 'VOICE_OFF') {{
            Set-VoiceState $false
        }} elseif ($msg -eq 'AUTOSTART_ON') {{
            $itemAuto.Checked = $true
        }} elseif ($msg -eq 'AUTOSTART_OFF') {{
            $itemAuto.Checked = $false
        }} elseif ($msg.StartsWith('TRAY_STATUS:')) {{
            $txt = $msg.Substring(12)
            if ($txt.Length -gt 62) {{ $txt = $txt.Substring(0, 62) }}
            $notify.Text = $txt
        }} elseif ($msg.StartsWith('NOTIFY:')) {{
            $parts = $msg.Substring(7).Split('|', 2)
            if ($parts.Length -eq 2) {{
                $notify.ShowBalloonTip(2400, $parts[0], $parts[1], [System.Windows.Forms.ToolTipIcon]::Info)
            }}
        }}
        try {{
            $script:readTask = [Console]::In.ReadLineAsync()
        }} catch {{
            $script:readTask = $null
        }}
    }}
}})
$timer.Start()

try {{
    [System.Windows.Forms.Application]::Run($appCtx)
}} finally {{
    if ($null -ne $engine) {{
        try {{ $engine.RecognizeAsyncCancel() }} catch {{}}
        try {{ $engine.Dispose() }} catch {{}}
    }}
    $notify.Visible = $false
    $notify.Dispose()
    $menu.Dispose()
    $appCtx.Dispose()
}}
"""


class TrayVoiceController:
    """Manages an offline Windows system-tray + voice wake background helper."""

    def __init__(
        self,
        *,
        app_title: str = "GestureFlow AI",
        enable_voice: bool = True,
        autostart_enabled: bool = False,
        icon_path: str | None = None,
        min_confidence: float = 0.58,
        enabled: bool | None = None,
        cooldown_seconds: float = 1.4,
    ) -> None:
        self.app_title = app_title
        self.voice_enabled = bool(enable_voice)
        self.autostart_enabled = bool(autostart_enabled)
        self.icon_path = icon_path
        self.min_confidence = float(min_confidence)
        self.cooldown_seconds = float(cooldown_seconds)
        if enabled is None:
            enabled = sys.platform in ("win32", "darwin") and not os.environ.get("PYTEST_CURRENT_TEST")
        self.enabled = bool(enabled)

        self.voice_available = False
        self.voice_listening = False
        self.last_status_reason = ""
        self._proc: subprocess.Popen[str] | None = None
        self._script_path: Path | None = None
        self._events: queue.Queue[TrayVoiceEvent] = queue.Queue()
        self._reader_thread: threading.Thread | None = None
        self._vosk_thread: threading.Thread | None = None
        self._vosk_stop = threading.Event()
        self._using_vosk = False
        self._hotkey_thread: threading.Thread | None = None
        self._hotkey_tid: int = 0
        self._hotkey_stop = threading.Event()
        self._lock = threading.Lock()
        self._last_voice_action_time = 0.0
        self._last_restart_attempt = 0.0
        self._started = False
        self.dictation_silence_timeout = float(DICTATION_SILENCE_TIMEOUT_SECONDS)
        self.dictation_language = DEFAULT_WISPR_LANGUAGE
        self.dictation_active = False
        self._dictation_start_requested = False
        self._dictation_stop_requested = False
        self._dictation_emit_open_event = True
        self._current_rms_level = 0.0
        self._whisper = WhisperDictationEngine()

    @staticmethod
    def _resolve_vosk_model_dir() -> str | None:
        try:
            from gestureflow_ai.paths import get_resource_path

            model_dir = get_resource_path("models", "vosk", "model")
            if model_dir.is_dir():
                import vosk  # noqa: F401
                import sounddevice  # noqa: F401

                return str(model_dir)
        except Exception:
            pass
        return None

    def _ensure_background_workers(self, vosk_model_dir: str | None) -> None:
        """Start Vosk voice listener and global Win32 hotkeys independently of tray UI."""
        if self._using_vosk and vosk_model_dir is not None:
            if self._vosk_thread is None or not self._vosk_thread.is_alive():
                self._vosk_stop.clear()
                self._vosk_thread = threading.Thread(
                    target=self._run_vosk_listener,
                    args=(vosk_model_dir,),
                    name="GestureFlowVoskListener",
                    daemon=True,
                )
                self._vosk_thread.start()
        if self._hotkey_thread is None or not self._hotkey_thread.is_alive():
            self._hotkey_stop.clear()
            self._hotkey_thread = threading.Thread(
                target=self._run_global_hotkeys,
                name="GestureFlowGlobalHotkeys",
                daemon=True,
            )
            self._hotkey_thread.start()

    def start(self) -> bool:
        """Launch background offline Vosk/OpenWhispr + Windows Tray host if enabled."""
        if not self.enabled or sys.platform not in ("win32", "darwin"):
            return False

        vosk_model_dir = self._resolve_vosk_model_dir()
        self._using_vosk = vosk_model_dir is not None
        self._ensure_background_workers(vosk_model_dir)
        if sys.platform != "win32":
            self._started = bool(self._using_vosk)
            return self._started

        if self._started and self._proc is not None and self._proc.poll() is None:
            return True

        script = build_powershell_host_script(
            app_title=self.app_title,
            # Keep tray's "Voice Wake (Offline)" check synced with self.voice_enabled,
            # while disabling System.Speech SAPI whenever Vosk streaming STT handles voice.
            enable_voice=self.voice_enabled,
            autostart_enabled=self.autostart_enabled,
            icon_path=self.icon_path,
            enable_sapi_engine=not self._using_vosk,
        )
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        cmd: list[str]
        try:
            script_path = Path(tempfile.gettempdir()) / f"gestureflow_tray_{os.getpid()}.ps1"
            script_path.write_text(script, encoding="utf-8-sig")
            self._script_path = script_path
            cmd = [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-STA",
                "-WindowStyle",
                "Hidden",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
            ]
        except Exception:
            encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
            cmd = [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-STA",
                "-WindowStyle",
                "Hidden",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                encoded,
            ]

        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creation_flags,
            )
        except Exception as exc:
            self.last_status_reason = str(exc)
            self._proc = None
            return bool(self._using_vosk)

        self._started = True
        self._reader_thread = threading.Thread(
            target=self._read_stdout_loop,
            name="GestureFlowTrayVoiceReader",
            daemon=True,
        )
        self._reader_thread.start()
        return True

    def _run_global_hotkeys(self) -> None:
        """Listen globally for Ctrl+Alt+A (Arise), Ctrl+Alt+S (Shadow Sleep), Ctrl+Alt+M (Mini)."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._hotkey_tid = int(kernel32.GetCurrentThreadId())
            # MOD_ALT (0x1) | MOD_CONTROL (0x2) | MOD_NOREPEAT (0x4000)
            mods = 0x0001 | 0x0002 | 0x4000
            hotkeys = (
                (901, ord("A"), "show", "Ctrl+Alt+A (Arise)"),
                (902, ord("S"), "hide", "Ctrl+Alt+S (Shadow Sleep)"),
                (903, ord("M"), "mini", "Ctrl+Alt+M (Mini View)"),
                (904, ord("W"), "wispr_toggle", "Ctrl+Alt+W (OpenWhispr Keyboard)"),
            )
            registered: list[int] = []
            for hk_id, vk, _act, _lbl in hotkeys:
                if user32.RegisterHotKey(None, hk_id, mods, vk):
                    registered.append(hk_id)
            if not registered:
                return

            msg = wintypes.MSG()
            wm_hotkey = 0x0312
            id_map = {hk_id: (act, lbl) for hk_id, _vk, act, lbl in hotkeys}
            try:
                while not self._hotkey_stop.is_set():
                    res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if res <= 0:
                        break
                    if msg.message == wm_hotkey:
                        entry = id_map.get(int(msg.wParam))
                        if entry is not None:
                            act, lbl = entry
                            self._events.put(
                                TrayVoiceEvent(
                                    kind="action",
                                    action=act,
                                    phrase=lbl,
                                )
                            )
            finally:
                for hk_id in registered:
                    try:
                        user32.UnregisterHotKey(None, hk_id)
                    except Exception:
                        pass
                self._hotkey_tid = 0
        except Exception:
            pass

    @staticmethod
    def _select_vosk_input_device(sd) -> tuple[int | None, int]:
        """Pick an active physical microphone (skipping silent virtual Voicemeeter/loopback devices)."""
        virtual_keywords = (
            "voicemeeter",
            "vb-audio",
            "stereo mix",
            "wave out",
            "cable output",
            "virtual",
            "sound mapper",
        )
        hardware_keywords = ("microphone", "mic", "headset", "array", "usb", "webcam", "realtek")
        try:
            devices = sd.query_devices()
            default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else sd.default.device
        except Exception:
            return None, 16000

        def _usable_sr(dev_idx: int | None, info: dict) -> int | None:
            native_rate = int(round(float(info.get("default_samplerate", 44100) or 44100)))
            for rate in (native_rate, 48000, 44100, 16000):
                try:
                    sd.check_input_settings(device=dev_idx, samplerate=rate, channels=1, dtype="int16")
                    return rate
                except Exception:
                    continue
            return None

        scored: list[tuple[int, int, int]] = []
        for idx, info in enumerate(devices):
            if int(info.get("max_input_channels", 0) or 0) <= 0:
                continue
            # Prefer MME (hostapi 0) on Windows for reliable shared-mode mic capture
            hostapi = int(info.get("hostapi", 0) or 0)
            if sys.platform == "win32" and hostapi != 0:
                continue
            rate = _usable_sr(idx, info)
            if rate is None:
                continue
            name_low = str(info.get("name", "")).lower()
            score = 0
            if any(vk in name_low for vk in virtual_keywords):
                score -= 200
            if any(hk in name_low for hk in hardware_keywords):
                score += 60
            if idx == default_in:
                score += 100
            scored.append((score, idx, rate))

        if scored:
            scored.sort(key=lambda item: (-item[0], item[1]))
            _score, best_idx, best_rate = scored[0]
            return best_idx, best_rate

        if isinstance(default_in, int) and 0 <= default_in < len(devices):
            rate = _usable_sr(default_in, devices[default_in])
            if rate is not None:
                return default_in, rate
        return None, 16000

    @staticmethod
    def _winmm_default_input_name() -> str:
        """Query Windows WinMM default microphone name cleanly without touching PortAudio."""
        if sys.platform != "win32":
            return ""
        try:
            import ctypes

            class _WaveInCapsW(ctypes.Structure):
                _fields_ = [
                    ("wMid", ctypes.c_ushort),
                    ("wPid", ctypes.c_ushort),
                    ("vDriverVersion", ctypes.c_uint),
                    ("szPname", ctypes.c_wchar * 32),
                    ("dwFormats", ctypes.c_uint),
                    ("wChannels", ctypes.c_ushort),
                    ("wReserved1", ctypes.c_ushort),
                ]

            caps = _WaveInCapsW()
            if ctypes.windll.winmm.waveInGetDevCapsW(0, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
                return str(caps.szPname or "").strip()
        except Exception:
            pass
        return ""

    def _run_vosk_listener(self, model_dir: str) -> None:
        """Millisecond-latency offline streaming STT via Vosk + sounddevice."""
        try:
            import numpy as np
            import sounddevice as sd
            import vosk

            vosk.SetLogLevel(-1)
            model = vosk.Model(model_dir)
            grammar_json = json.dumps(build_vosk_command_grammar())
            cmd_rec = vosk.KaldiRecognizer(model, 16000, grammar_json)
            cmd_rec.SetWords(True)
            wispr_close_grammar = json.dumps(
                [
                    "check",
                    "close listener",
                    "listener close",
                    "stop listener",
                    "close whisper",
                    "whisper close",
                    "stop whisper",
                    "stop listening",
                    "[unk]",
                ]
            )
            wispr_close_rec = vosk.KaldiRecognizer(model, 16000, wispr_close_grammar)
            wispr_close_rec.SetWords(True)
            rec = vosk.KaldiRecognizer(model, 16000)
            self._whisper.warmup_async()
        except Exception as exc:
            self.voice_available = False
            self.voice_listening = False
            self.last_status_reason = str(exc)
            return

        audio_q: queue.Queue[bytes] = queue.Queue(maxsize=48)
        last_callback_at = time.monotonic()
        callback_status_errors = 0

        def _callback(indata, _frames, _time_info, status) -> None:
            nonlocal last_callback_at, callback_status_errors
            last_callback_at = time.monotonic()
            if status:
                callback_status_errors += 1
            else:
                callback_status_errors = 0
            if (not self.voice_enabled and not self.dictation_active) or self._vosk_stop.is_set():
                return
            try:
                audio_q.put_nowait(bytes(indata))
            except queue.Full:
                try:
                    audio_q.get_nowait()
                    audio_q.put_nowait(bytes(indata))
                except queue.Empty:
                    pass

        dictation_chunks: list[str] = []
        dictation_pcm_frames: list[bytes] = []
        dictation_pcm_bytes = 0
        last_partial = ""
        dictation_last_activity = 0.0
        dictation_bleed_guard_until = 0.0
        dictation_speech_hold_until = 0.0
        cmd_speech_hold_until = 0.0
        cmd_last_partial = ""
        cmd_partial_changed_at = 0.0
        status_emitted = False

        _grammar_phrases = build_vosk_command_grammar()
        _all_prefixes: set[str] = set()
        for _gp in _grammar_phrases:
            if _gp == "[unk]":
                continue
            _gw = _gp.split()
            for _k in range(1, len(_gw)):
                _all_prefixes.add(" ".join(_gw[:_k]))
        _incomplete_prefixes = {
            _px
            for _px in _all_prefixes
            if parse_voice_phrase(_px, confidence=1.0, min_confidence=0.1) is None
        }
        _ambiguous_complete_prefixes = _all_prefixes - _incomplete_prefixes
        _HIGH_CONF_SINGLE_WORDS = {"display", "exit", "quit", "repository", "repositories", "mini", "minimize", "close", "sleep", "shadow"}

        def _extract_result_text_and_conf(payload: dict, fallback_text: str = "") -> tuple[str, float]:
            text_raw = str(payload.get("text", "") or fallback_text).strip()
            text_clean = re.sub(r"\s+", " ", text_raw.replace("[unk]", " ")).strip()
            words_info = payload.get("result") or ()
            confs = [
                float(w.get("conf", 0.0) or 0.0)
                for w in words_info
                if str(w.get("word", "")).strip() not in ("", "[unk]")
            ]
            # Do not inflate missing word-confidence metadata to 0.70 — keep conservative 0.50
            # so background ambient guesses cannot slip past single-word / minimize safety gates.
            avg_conf = (sum(confs) / len(confs)) if confs else (0.50 if text_clean else 0.0)
            return text_clean, avg_conf

        def _commit_dictation(
            trailing: str = "",
            *,
            reason: str = "timeout",
            force_close_strip: bool = False,
        ) -> None:
            nonlocal last_partial, dictation_last_activity, dictation_bleed_guard_until, dictation_speech_hold_until, dictation_pcm_bytes
            vosk_combined = " ".join(part for part in (*dictation_chunks, trailing) if part).strip()
            pcm_blob = b"".join(dictation_pcm_frames)
            mode = self.dictation_language if self.dictation_language in WISPR_LANGUAGE_MODES else DEFAULT_WISPR_LANGUAGE
            stopped_flag = bool(force_close_strip or reason == "command")

            dictation_chunks.clear()
            dictation_pcm_frames.clear()
            dictation_pcm_bytes = 0
            last_partial = ""
            dictation_last_activity = 0.0
            dictation_bleed_guard_until = 0.0
            dictation_speech_hold_until = 0.0
            self.dictation_active = False
            self._dictation_start_requested = False
            self._dictation_stop_requested = False
            self._current_rms_level = 0.0
            self._last_voice_action_time = time.monotonic()
            wispr_close_rec.Reset()
            cmd_rec.Reset()
            rec.Reset()

            if self._whisper.is_available() and len(pcm_blob) >= 6400:
                self._events.put(
                    TrayVoiceEvent(
                        kind="wispr",
                        action="processing",
                        phrase=mode,
                    )
                )

                def _finish_whisper_commit() -> None:
                    try:
                        whisper_raw = self._whisper.transcribe_pcm(
                            pcm_blob,
                            language_mode=mode,
                            trim_tail_seconds=0.45 if stopped_flag else 0.0,
                        )
                    except Exception:
                        whisper_raw = ""
                    source_text = whisper_raw if whisper_raw else vosk_combined
                    cleaned, stopped_by_cmd = clean_dictation_transcript(
                        source_text,
                        force_close_strip=stopped_flag,
                        apply_grammar=True,
                        language_mode=mode,
                    )
                    self._events.put(
                        TrayVoiceEvent(
                            kind="wispr",
                            action="commit",
                            phrase=reason,
                            text=cleaned,
                            stopped_by_command=stopped_by_cmd or stopped_flag,
                        )
                    )

                threading.Thread(
                    target=_finish_whisper_commit,
                    name="GestureFlowWhisperCommit",
                    daemon=True,
                ).start()
                return

            cleaned, stopped_by_cmd = clean_dictation_transcript(
                vosk_combined,
                force_close_strip=stopped_flag,
                apply_grammar=True,
                language_mode=mode,
            )
            self._events.put(
                TrayVoiceEvent(
                    kind="wispr",
                    action="commit",
                    phrase=reason,
                    text=cleaned,
                    stopped_by_command=stopped_by_cmd or stopped_flag,
                )
            )

        last_winmm_name = self._winmm_default_input_name()
        last_mic_check = time.monotonic()

        while not self._vosk_stop.is_set():
            reopen_audio = False
            while not audio_q.empty():
                try:
                    audio_q.get_nowait()
                except queue.Empty:
                    break
            last_callback_at = time.monotonic()
            callback_status_errors = 0
            dev_idx, cap_rate = self._select_vosk_input_device(sd)
            block_frames = max(640, int(round(cap_rate * 0.08)))
            try:
                with sd.RawInputStream(
                    device=dev_idx,
                    samplerate=cap_rate,
                    blocksize=block_frames,
                    dtype="int16",
                    channels=1,
                    callback=_callback,
                ) as stream:
                    self.voice_available = True
                    self.voice_listening = self.voice_enabled
                    self.last_status_reason = ""
                    if not status_emitted:
                        status_emitted = True
                        self._events.put(
                            TrayVoiceEvent(
                                kind="status",
                                voice_available=True,
                                voice_listening=self.voice_enabled,
                                reason="",
                            )
                        )
                    cmd_last_partial = ""
                    cmd_partial_changed_at = 0.0
                    last_cmd_reset_at = time.monotonic()
                    cmd_rec.Reset()
                    while not self._vosk_stop.is_set():
                        now = time.monotonic()
                        # Auto-recover silently stalled WASAPI/PortAudio streams or driver glitches
                        if (now - last_callback_at) >= 4.0 or callback_status_errors >= 25 or not getattr(stream, "active", True):
                            reopen_audio = True
                            break
                        if (now - last_mic_check) >= 3.0 and not self.dictation_active:
                            last_mic_check = now
                            cur_winmm = self._winmm_default_input_name()
                            if cur_winmm and cur_winmm != last_winmm_name:
                                last_winmm_name = cur_winmm
                                reopen_audio = True
                                break

                        if self._dictation_start_requested:
                            self._dictation_start_requested = False
                            emit_open = self._dictation_emit_open_event
                            self._dictation_emit_open_event = True
                            dictation_chunks.clear()
                            dictation_pcm_frames.clear()
                            dictation_pcm_bytes = 0
                            last_partial = ""
                            dictation_last_activity = now
                            dictation_bleed_guard_until = now + 0.14
                            dictation_speech_hold_until = now + 0.40
                            self.dictation_active = True
                            self._dictation_stop_requested = False
                            self._current_rms_level = 0.0
                            cmd_rec.Reset()
                            wispr_close_rec.Reset()
                            rec.Reset()
                            if emit_open:
                                self._events.put(TrayVoiceEvent(kind="wispr", action="open"))

                        if self._dictation_stop_requested and self.dictation_active:
                            self._dictation_stop_requested = False
                            tail = str(json.loads(rec.FinalResult() or "{}").get("text", "")).strip()
                            _commit_dictation(tail or last_partial, reason="manual")
                            continue

                        try:
                            chunk = audio_q.get(timeout=0.09)
                        except queue.Empty:
                            if self.dictation_active and not self._dictation_start_requested:
                                self._current_rms_level *= 0.6
                                if dictation_last_activity > 0.0 and (time.monotonic() - dictation_last_activity) >= self.dictation_silence_timeout:
                                    tail = str(json.loads(rec.FinalResult() or "{}").get("text", "")).strip()
                                    _commit_dictation(tail or last_partial, reason="timeout")
                            continue

                        if not self.voice_enabled and not self.dictation_active:
                            continue
                        if len(chunk) >= 4:
                            arr = np.frombuffer(chunk, dtype=np.int16).astype(np.float32)
                            # Remove DC bias & only gently boost genuine speech (never amplify quiet room hum)
                            arr = arr - float(np.mean(arr))
                            rms_raw = float(np.sqrt(np.mean(arr * arr))) if len(arr) else 0.0
                            if 115.0 < rms_raw < 1500.0:
                                gain = min(2.6, 1550.0 / rms_raw)
                                arr = np.clip(arr * gain, -32767.0, 32767.0)
                            if cap_rate != 16000:
                                if cap_rate >= 32000 and len(arr) >= 4:
                                    filtered = arr.copy()
                                    filtered[1:-1] = 0.25 * arr[:-2] + 0.5 * arr[1:-1] + 0.25 * arr[2:]
                                    arr = filtered
                                out_len = max(1, int(round(len(arr) * 16000.0 / cap_rate)))
                                xp = np.linspace(0.0, 1.0, len(arr), endpoint=False)
                                fp = np.linspace(0.0, 1.0, out_len, endpoint=False)
                                arr = np.interp(fp, xp, arr)
                            chunk = np.clip(arr, -32767.0, 32767.0).astype(np.int16).tobytes()

                        now = time.monotonic()
                        if self.dictation_active:
                            if now < dictation_bleed_guard_until:
                                continue
                            if dictation_pcm_bytes < 1_920_000:
                                dictation_pcm_frames.append(chunk)
                                dictation_pcm_bytes += len(chunk)
                            rms = compute_rms_level(chunk)
                            self._current_rms_level = rms
                            if rms >= 0.020:
                                dictation_last_activity = now
                                dictation_speech_hold_until = now + 0.55

                            # Noise gate: feed true zero silence during quiet fan/room hum gaps
                            # so Kaldi doesn't hallucinate words the user never spoke.
                            dict_chunk = chunk if (rms >= 0.012 or now <= dictation_speech_hold_until) else (b"\x00" * len(chunk))

                            if rec.AcceptWaveform(dict_chunk):
                                res = json.loads(rec.Result() or "{}")
                                seg = str(res.get("text", "")).strip()
                                if seg:
                                    dictation_last_activity = now
                                    last_partial = ""
                                    if has_close_wispr_suffix(seg):
                                        _commit_dictation(seg, reason="command", force_close_strip=True)
                                        continue
                                    dictation_chunks.append(seg)
                                    live = " ".join(dictation_chunks).strip()
                                    if live:
                                        self._events.put(TrayVoiceEvent(kind="wispr", action="partial", text=live))
                            else:
                                part = json.loads(rec.PartialResult() or "{}")
                                ptxt = str(part.get("partial", "")).strip()
                                if ptxt:
                                    if ptxt != last_partial:
                                        last_partial = ptxt
                                        dictation_last_activity = now
                                        live = " ".join(p for p in (*dictation_chunks, ptxt) if p).strip()
                                        if live:
                                            self._events.put(TrayVoiceEvent(kind="wispr", action="partial", text=live))
                                    if has_close_wispr_suffix(ptxt):
                                        tail = str(json.loads(rec.FinalResult() or "{}").get("text", "")).strip()
                                        _commit_dictation(tail or ptxt, reason="command", force_close_strip=True)
                                        continue

                            # Parallel fast grammar check so "close wispr" works cleanly on first attempt
                            close_final = bool(wispr_close_rec.AcceptWaveform(chunk))
                            close_res = (
                                json.loads(wispr_close_rec.Result() or "{}")
                                if close_final
                                else json.loads(wispr_close_rec.PartialResult() or "{}")
                            )
                            close_txt = str(close_res.get("text" if close_final else "partial", "")).replace("[unk]", " ").strip()
                            if close_txt and parse_voice_phrase(close_txt, confidence=0.95, min_confidence=0.22) == "wispr_close":
                                tail = str(json.loads(rec.FinalResult() or "{}").get("text", "")).strip()
                                _commit_dictation(tail or last_partial, reason="command", force_close_strip=True)
                                continue

                            if dictation_last_activity > 0.0 and (now - dictation_last_activity) >= self.dictation_silence_timeout:
                                tail = str(json.loads(rec.FinalResult() or "{}").get("text", "")).strip()
                                _commit_dictation(tail or last_partial, reason="timeout")
                            continue

                        rms_cmd = compute_rms_level(chunk)
                        if rms_cmd >= 0.008:
                            cmd_speech_hold_until = now + 0.60
                        cmd_chunk = chunk if (rms_cmd >= 0.007 or now <= cmd_speech_hold_until) else (b"\x00" * len(chunk))

                        is_final = bool(cmd_rec.AcceptWaveform(cmd_chunk))
                        spoken_clean = ""
                        avg_conf = 0.0
                        if is_final:
                            res = json.loads(cmd_rec.Result() or "{}")
                            spoken_clean, avg_conf = _extract_result_text_and_conf(res)
                            cmd_last_partial = ""
                            last_cmd_reset_at = now
                        else:
                            part = json.loads(cmd_rec.PartialResult() or "{}")
                            raw_p = str(part.get("partial", "")).strip()
                            ptxt_clean = re.sub(r"\s+", " ", raw_p.replace("[unk]", " ")).strip()
                            if ptxt_clean:
                                if ptxt_clean != cmd_last_partial:
                                    cmd_last_partial = ptxt_clean
                                    cmd_partial_changed_at = now
                                elif ptxt_clean not in _incomplete_prefixes:
                                    hold_sec = 0.68 if ptxt_clean in _ambiguous_complete_prefixes else 0.16
                                    if (now - cmd_partial_changed_at) >= hold_sec:
                                        fin_res = json.loads(cmd_rec.FinalResult() or "{}")
                                        spoken_clean, avg_conf = _extract_result_text_and_conf(fin_res, fallback_text=ptxt_clean)
                                        cmd_last_partial = ""
                                        is_final = True
                                        last_cmd_reset_at = now
                                elif (now - cmd_partial_changed_at) >= 2.1:
                                    # Flush incomplete prefix partial cleanly rather than discarding a completed spoken word.
                                    fin_res = json.loads(cmd_rec.FinalResult() or "{}")
                                    cmd_rec.Reset()
                                    cmd_last_partial = ""
                                    last_cmd_reset_at = now
                                    flushed_clean, flushed_conf = _extract_result_text_and_conf(fin_res)
                                    if flushed_clean:
                                        spoken_clean, avg_conf = flushed_clean, flushed_conf
                                        is_final = True
                            elif cmd_last_partial and (now - cmd_partial_changed_at) >= 1.25:
                                cmd_rec.Reset()
                                cmd_last_partial = ""
                                last_cmd_reset_at = now
                            elif rms_cmd < 0.012 and (now - last_cmd_reset_at) >= 20.0:
                                cmd_rec.Reset()
                                last_cmd_reset_at = now
                        if not is_final:
                            continue
                        if not spoken_clean:
                            cmd_rec.Reset()
                            continue

                        word_cnt = len(spoken_clean.split())
                        pre_action = parse_voice_phrase(spoken_clean, confidence=1.0, min_confidence=0.1)
                        if pre_action in ("mini", "hide", "exit"):
                            min_conf = 0.74 if word_cnt == 1 else 0.60
                        elif spoken_clean in _HIGH_CONF_SINGLE_WORDS:
                            min_conf = 0.66
                        elif spoken_clean in _ambiguous_complete_prefixes:
                            min_conf = 0.54
                        elif word_cnt == 1:
                            min_conf = 0.48
                        else:
                            min_conf = 0.38

                        action = parse_voice_phrase(spoken_clean, confidence=avg_conf, min_confidence=min_conf)
                        if action is None:
                            cmd_rec.Reset()
                            continue
                        if action == "wispr_open" or (action and action.startswith("wispr_open:")):
                            if ":" in action:
                                self.set_dictation_language(action.split(":", 1)[1])
                            if (now - self._last_voice_action_time) < 0.45:
                                cmd_rec.Reset()
                                continue
                            self._last_voice_action_time = now
                            dictation_chunks.clear()
                            dictation_pcm_frames.clear()
                            dictation_pcm_bytes = 0
                            last_partial = ""
                            dictation_last_activity = now
                            dictation_bleed_guard_until = now + 0.10
                            dictation_speech_hold_until = now + 0.45
                            self.dictation_active = True
                            self._dictation_stop_requested = False
                            self._current_rms_level = 0.0
                            cmd_rec.Reset()
                            wispr_close_rec.Reset()
                            rec.Reset()
                            self._events.put(
                                TrayVoiceEvent(
                                    kind="wispr",
                                    action="open",
                                    phrase=spoken_clean,
                                    confidence=avg_conf,
                                )
                            )
                            continue
                        if action and action.startswith("wispr_lang:"):
                            new_mode = action.split(":", 1)[1]
                            self.set_dictation_language(new_mode)
                            self._last_voice_action_time = now
                            cmd_rec.Reset()
                            self._events.put(
                                TrayVoiceEvent(
                                    kind="voice",
                                    action=action,
                                    phrase=spoken_clean,
                                    confidence=avg_conf,
                                )
                            )
                            continue
                        if action == "wispr_close":
                            cmd_rec.Reset()
                            continue
                        # Fast responsiveness on clear wake/hide commands; normal cooldown elsewhere
                        cooldown = 0.50 if action in ("show", "hide") else self.cooldown_seconds
                        if (now - self._last_voice_action_time) < cooldown:
                            cmd_rec.Reset()
                            continue
                        self._last_voice_action_time = now
                        cmd_rec.Reset()
                        self._events.put(
                            TrayVoiceEvent(
                                kind="voice",
                                action=action,
                                phrase=spoken_clean,
                                confidence=avg_conf,
                            )
                        )
            except Exception as exc:
                was_dictating = self.dictation_active
                self.voice_available = False
                self.voice_listening = False
                self.dictation_active = False
                self.last_status_reason = str(exc)
                status_emitted = False
                self._events.put(
                    TrayVoiceEvent(
                        kind="status",
                        voice_available=False,
                        voice_listening=False,
                        reason=self.last_status_reason,
                    )
                )
                if was_dictating:
                    self._events.put(TrayVoiceEvent(kind="wispr", action="close", phrase="error"))
                reopen_audio = True
            if reopen_audio and not self._vosk_stop.is_set():
                try:
                    sd._terminate()
                    sd._initialize()
                except Exception:
                    pass
                if self._vosk_stop.wait(1.0):
                    break

    def _read_stdout_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                event = self._decode_event_line(line)
                if event is not None:
                    self._events.put(event)
        except Exception:
            pass
        # Mark process as dead so restart_if_dead() will revive it next poll cycle
        with self._lock:
            if self._proc is proc:
                self._started = False

    def _decode_event_line(self, line: str) -> TrayVoiceEvent | None:
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None

        kind = str(payload.get("type", "")).strip()
        if kind == "action":
            action = str(payload.get("action", "")).strip()
            if not action:
                return None
            return TrayVoiceEvent(kind="action", action=action)

        if kind == "voice":
            phrase = str(payload.get("phrase", ""))
            confidence = float(payload.get("confidence", 0.0) or 0.0)
            action = parse_voice_phrase(
                phrase,
                confidence=confidence,
                min_confidence=self.min_confidence,
            )
            now = time.monotonic()
            if action is not None and (now - self._last_voice_action_time) < self.cooldown_seconds:
                action = None
            elif action is not None:
                self._last_voice_action_time = now
            return TrayVoiceEvent(
                kind="voice",
                action=action,
                phrase=phrase,
                confidence=confidence,
            )

        if kind == "status":
            if self._using_vosk:
                return None
            avail = bool(payload.get("voice_available", False))
            listening = bool(payload.get("voice_listening", False))
            reason = str(payload.get("reason", ""))
            self.voice_available = avail
            self.voice_listening = listening
            self.last_status_reason = reason
            return TrayVoiceEvent(
                kind="status",
                voice_available=avail,
                voice_listening=listening,
                reason=reason,
            )
        return None

    def poll_events(self) -> list[TrayVoiceEvent]:
        """Drain all pending tray & voice events cleanly from the Tk UI loop."""
        items: list[TrayVoiceEvent] = []
        while True:
            try:
                items.append(self._events.get_nowait())
            except queue.Empty:
                break
        return items

    def _send_command(self, line: str) -> None:
        with self._lock:
            proc = self._proc
            if proc is None or proc.poll() is not None or proc.stdin is None:
                return
            try:
                proc.stdin.write(line.rstrip("\r\n") + "\n")
                proc.stdin.flush()
            except Exception:
                pass

    def set_voice_enabled(self, enabled: bool) -> None:
        self.voice_enabled = bool(enabled)
        if self._using_vosk:
            self.voice_listening = self.voice_enabled
        self._send_command("VOICE_ON" if self.voice_enabled else "VOICE_OFF")

    def set_dictation_language(self, mode: str) -> str:
        """Select OpenWhispr dictation language mode (defaults to 'en')."""
        key = normalize_wispr_language(mode)
        self.dictation_language = key
        return key

    def start_dictation(self, *, emit_event: bool = True) -> bool:
        """Activate free-form OpenWhispr voice typing mode."""
        if not self._using_vosk:
            return False
        self._dictation_emit_open_event = bool(emit_event)
        self._dictation_stop_requested = False
        self._dictation_start_requested = True
        self.dictation_active = True
        return True

    def stop_dictation(self) -> None:
        """Flush and close active OpenWhispr voice typing mode."""
        if self.dictation_active:
            self._dictation_stop_requested = True

    def current_audio_level(self) -> float:
        """Latest normalized 0..1 microphone RMS level for the Wispr waveform HUD."""
        return float(self._current_rms_level)

    def set_autostart_enabled(self, enabled: bool) -> None:
        self.autostart_enabled = bool(enabled)
        self._send_command("AUTOSTART_ON" if self.autostart_enabled else "AUTOSTART_OFF")

    def set_tooltip(self, text: str) -> None:
        clean = str(text or self.app_title).replace("\r", " ").replace("\n", " ")[:62]
        self._send_command(f"TRAY_STATUS:{clean}")

    def notify(self, title: str, body: str) -> None:
        t = str(title or self.app_title).replace("|", "-").replace("\n", " ")[:48]
        b = str(body or "").replace("|", "-").replace("\n", " ")[:180]
        self._send_command(f"NOTIFY:{t}|{b}")

    def restart_if_dead(self) -> bool:
        """Restart the tray/voice PowerShell host or Vosk listener if it exited unexpectedly."""
        if not self.enabled or sys.platform not in ("win32", "darwin"):
            return False
        if self._using_vosk and not self._vosk_stop.is_set():
            if self._vosk_thread is None or not self._vosk_thread.is_alive():
                vosk_dir = self._resolve_vosk_model_dir()
                if vosk_dir is not None:
                    self._ensure_background_workers(vosk_dir)
        if sys.platform != "win32":
            return False
        now = time.monotonic()
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return False  # Still alive — do nothing
            if (now - self._last_restart_attempt) < 4.0:
                return False  # Backoff prevents rapid spawn loops or icon storms
            self._last_restart_attempt = now
            # Reset inside the lock so _send_command won't see a stale dead proc
            self._proc = None
            self._started = False
        ok = self.start()
        if ok:
            # Re-sync voice + autostart state after a short spin so the PowerShell
            # host has time to init its message loop before we write to stdin.
            def _sync_after_start() -> None:
                self._send_command("VOICE_ON" if self.voice_enabled else "VOICE_OFF")
                self._send_command("AUTOSTART_ON" if self.autostart_enabled else "AUTOSTART_OFF")

            t = threading.Thread(target=lambda: (time.sleep(0.4), _sync_after_start()), daemon=True)
            t.start()
        return ok

    def stop(self) -> None:
        """Stop the voice engine and clean up the system tray icon immediately."""
        self._vosk_stop.set()
        self._hotkey_stop.set()
        if sys.platform == "win32" and self._hotkey_tid:
            try:
                import ctypes

                ctypes.windll.user32.PostThreadMessageW(int(self._hotkey_tid), 0x0012, 0, 0)
            except Exception:
                pass
        proc = self._proc
        self._started = False
        self.voice_listening = False
        if proc is None:
            return
        self._send_command("QUIT")
        try:
            proc.wait(timeout=1.6)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        self._proc = None
        self._started = False
        self.voice_listening = False
        script_path = self._script_path
        self._script_path = None
        if script_path is not None:
            try:
                script_path.unlink(missing_ok=True)
            except Exception:
                pass
