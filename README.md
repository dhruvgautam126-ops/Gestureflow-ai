# GestureFlow AI

GestureFlow AI is a Windows desktop application featuring a **Monochrome iPhone Liquid Glass UI** for **touchless hand-sign desktop control (9 hand signs)** and **consent-first Wi-Fi file sharing**, powered by on-device MediaPipe vision AI.

## Quick Run (This PC)

Double-click **`Run_GestureFlow_AI.bat`** or open PowerShell in this folder and run:

```powershell
python -m gestureflow_ai
```

If using a local virtual environment (`.gestureflow_env`):

```powershell
.\.gestureflow_env\Scripts\python.exe -m gestureflow_ai
```

## Distribution & Installing on Another PC

1. **Package a portable ZIP** (excludes temporary caches and dev files):
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1
   ```
   This creates `dist\GestureFlow-AI-Portable\` and `dist\GestureFlow-AI-Portable.zip`.
2. **On the target Windows 10/11 PC** (with Python 3.10–3.14 installed):
   Unzip the folder and double-click **`Install_GestureFlow_AI.bat`**. It automatically creates `.gestureflow_env`, installs `requirements.txt`, verifies the bundled AI model, creates a Desktop shortcut, and launches the app.
3. **Optional standalone `.exe` build** (requires `pip install pyinstaller`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1 -BuildExe
   ```

## Included Features

- **Monochrome iPhone Liquid Glass UI:** Frosted Gaussian-blurred glass cards, Dynamic Island telemetry pill, Expo Fullscreen (`F11`/`Esc`), and live tuning sliders for **Cursor Speed**, **Response**, **Palm Scroll**, and **AI Smoothing**.
- **9 Hand Signs & Middle-Click Support:**
  - `POINTING`: Aim cursor · `PINCH`: Hold & drag · `OPEN HAND`: Move palm up/down to scroll
  - `THUMBS UP`: Left click · `CLOSED FIST`: Right click · `PEACE`: Middle click (configurable + **Middle Click** button)
  - `THUMBS DOWN`: Double click · `OK SIGN`: Volume mute · `I LOVE YOU`: Media play/pause
- **Smooth 30 FPS Live Stage:** Hardware MJPG capture, velocity-adaptive 21-point landmark smoothing, mirror toggle, and optional bilateral noise cleaner.
- **Wi-Fi File Handoff:** Send files up to 100 MB on the same Wi-Fi with LAN discovery (`Scan Wi-Fi`), `/health` connection testing (`Test link`), 8-digit pairing code, inline non-blocking consent banner, and optional open → fist → open gesture trigger. Received files save under `Documents\GestureFlow AI\Received` (or any custom folder you choose).

## CBSE Expo Presentation

- See [`CBSE_EXPO_GUIDE.md`](CBSE_EXPO_GUIDE.md) or click **Expo Info** inside the app for the 60-second judge demo script and technical specs table.

## Model and license

The active hand model is `models/gesture/gesture_recognizer.task`. Its source,
checksum, and license are recorded in
[`models/gesture/README.md`](models/gesture/README.md). The model is licensed
under Apache 2.0. Runtime packages are listed in [`requirements.txt`](requirements.txt).
