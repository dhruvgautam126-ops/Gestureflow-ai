# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for standalone GestureFlow AI Windows distribution."""

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

project_root = Path(SPECPATH).resolve().parent
mp_datas, mp_binaries, mp_hiddenimports = collect_all("mediapipe")
cv2_datas, cv2_binaries, cv2_hiddenimports = collect_all("cv2")
vosk_datas, vosk_binaries, vosk_hiddenimports = collect_all("vosk")
sd_datas, sd_binaries, sd_hiddenimports = collect_all("sounddevice")
fw_datas, fw_binaries, fw_hiddenimports = collect_all("faster_whisper")
ct2_datas, ct2_binaries, ct2_hiddenimports = collect_all("ctranslate2")
crypto_datas, crypto_binaries, crypto_hiddenimports = collect_all("cryptography")

vosk_model_dir = project_root / "models" / "vosk" / "model"
whisper_model_dir = project_root / "models" / "whisper" / "base"

datas = [
    (str(project_root / "models" / "gesture" / "gesture_recognizer.task"), "models/gesture"),
    (str(project_root / "models" / "gesture" / "pose_classifier.npz"), "models/gesture"),
    (str(project_root / "models" / "gesture" / "README.md"), "models/gesture"),
    (str(project_root / "gestureflow_ai" / "assets"), "gestureflow_ai/assets"),
    (str(project_root / "LICENSES"), "LICENSES"),
    (str(project_root / "README.md"), "."),
    (str(project_root / "GUIDE.md"), "."),
    (str(project_root / "CONTRIBUTORS.md"), "."),
] + mp_datas + cv2_datas + vosk_datas + sd_datas + fw_datas + ct2_datas + crypto_datas
if vosk_model_dir.is_dir():
    datas.append((str(vosk_model_dir), "models/vosk/model"))
if whisper_model_dir.is_dir():
    datas.append((str(whisper_model_dir), "models/whisper/base"))

a = Analysis(
    [str(project_root / "gestureflow_ai" / "__main__.py")],
    pathex=[str(project_root)],
    binaries=mp_binaries + cv2_binaries + vosk_binaries + sd_binaries + fw_binaries + ct2_binaries + crypto_binaries,
    datas=datas,
    hiddenimports=mp_hiddenimports + cv2_hiddenimports + vosk_hiddenimports + sd_hiddenimports + fw_hiddenimports + ct2_hiddenimports + crypto_hiddenimports + [
        "gestureflow_ai.pose_classifier",
        "gestureflow_ai.air_grab",
        "gestureflow_ai.tray_and_voice",
        "gestureflow_ai.voice_dictation",
        "gestureflow_ai.app_installer",
        "gestureflow_ai.single_instance",
        "gestureflow_ai.mac_desktop_input",
        "gestureflow_ai.desktop_bridge",
        "gestureflow_ai.ui.liquid_glass_window",
        "gestureflow_ai.ui.device_share_window",
        "gestureflow_ai.ui.water_effects",
        "PIL._tkinter_finder",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

ico_file = project_root / "gestureflow_ai" / "assets" / "GestureFlowAI.ico"

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GestureFlowAI",
    icon=str(ico_file) if ico_file.is_file() else None,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
icns_file = project_root / "gestureflow_ai" / "assets" / "GestureFlowAI.icns"
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="GestureFlowAI",
)
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="GestureFlow AI.app",
        icon=str(icns_file) if icns_file.is_file() else None,
        bundle_identifier="com.gestureflow.ai",
        info_plist={
            "CFBundleDisplayName": "GestureFlow AI",
            "CFBundleShortVersionString": "2.0.36",
            "NSHumanReadableCopyright": "Copyright © 2026 Dhruv Gautam & Vansh Chaudhary (@VANSH-MONSTER) · CBSE Expo, Meerut",
            "NSHighResolutionCapable": True,
            "NSCameraUsageDescription": "GestureFlow AI uses your Mac camera for hand-gesture control and Air-Grab.",
            "NSMicrophoneUsageDescription": "GestureFlow AI uses microphone audio for voice commands and OpenWhispr.",
        },
    )
