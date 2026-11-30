# 🌊 GestureFlow AI

GestureFlow AI is a hybrid 3D computer-vision desktop controller, Wi-Fi cross-device file handoff tool, and interactive browser experience powered by on-device **MediaPipe** hand tracking.

- **Desktop App (`python -m gestureflow_ai`)**: **Aurora Liquid Glass UI** with a 2-stage vision pipeline (MediaPipe 21-point landmarks + calibrated 26-feature 3D pose MLP classifier), 10 distinct touchless desktop controls, hollow optical pointer reticle, Dual Scroll Engine, **Mini Floating Video Window**, and **Wi-Fi File Handoff & Air-Grab**.
- **Web App (`web/` · [Live Demo](https://dhruvgautam126-ops.github.io/Gestureflow-ai/))**: 100% client-side MediaPipe Hands + **Three.js Lively-style *Particulate Medusae* 3D Jellyfish** shader background, stabilized optical browser cursor with pinch-to-spin/drag and dwell click, and a follow-along Micro Pet Dog companion.

---

## 🚀 Quick Start

### 1. Desktop App (Windows / Python 3.10–3.14)

Double-click **`Run_GestureFlow_AI.bat`** (auto-detects `.gestureflow_env` or system Python; pass `--console` for terminal output) or run from PowerShell:

```powershell
python -m gestureflow_ai
```

If using a local `.gestureflow_env` virtual environment:

```powershell
.\.gestureflow_env\Scripts\python.exe -m gestureflow_ai
```

Install Python runtime dependencies from [`requirements.txt`](requirements.txt) (or [`requirements-macos.txt`](requirements-macos.txt) on Apple Silicon):

```powershell
pip install -r requirements.txt
```

See also [`GestureFlow_AI_Complete_Exhibition_Project.pdf`](GestureFlow_AI_Complete_Exhibition_Project.pdf) (65-page merged HomeGuardAI archive + GestureFlow AI continuation PDF), [`EXHIBITION_PROJECT.md`](EXHIBITION_PROJECT.md), and [`GUIDE.md`](GUIDE.md) for a quick feature & gesture walkthrough.

### 2. In-Browser Web App (`web/`)

- **GitHub Pages (Live):** <https://dhruvgautam126-ops.github.io/Gestureflow-ai/> (auto-deployed from `web/` via [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml)).
- **Run Locally:**
  ```powershell
  python -m http.server 8000
  # Open http://localhost:8000/web/index.html in Chrome, Edge, or Safari
  ```
- **Optional Full Desktop Cursor From Website:** Launch **`Run_Desktop_Bridge.bat`** (or `python -m gestureflow_ai --bridge`), click **🖥️ Desktop** in the website navbar, paste the Session Token, and connect to drive the full Windows OS cursor from the browser camera.

---

## 🖐️ Desktop Hand Controls (Palm-Anchored Precision)

Powered by Google MediaPipe Gesture Recognizer ([`gesture_recognizer.task`](models/gesture/gesture_recognizer.task)), calibrated 3D pose MLP ([`pose_classifier.npz`](models/gesture/pose_classifier.npz)), and palm-origin stabilization:

| Hand Sign | Action | Notes |
| --- | --- | --- |
| `POINTING` | Aim cursor | Tracks the **middle point of the palm** `(0, 5, 9, 13, 17)` with ballistic curve & `60 Hz` sub-frame interpolation so extending fingers never pulls the pointer |
| `THUMB TAP` | Left click | Tap thumb onto the side of the first finger (`[6]..[8]`) for zero-drift clicking |
| `PINCH` | Grab & drag / Tip click | Hold `[4]`–`[8]` and move past `DRAG_DEADZONE_NORM` to drag, or quick tip-tap & release to left-click |
| `PEACE` | Right click | Swing open first + middle fingers into a **Victory V** while palm anchor locks cursor in place |
| `THREE FINGERS` | Middle click | Configurable in the **Tune** tab |
| `ROCK ON` | Double click | Quick open / double-click trigger |
| `OPEN HAND` | Scroll / slide | **Dual Scroll Engine**: choose **1-Slide / Page** or continuous **Smooth Scroll** |
| `APP SWITCH` | Switch Windows apps | Hold vertical sideways blade palm (4 fingers facing camera, thumb straight up) & move horizontally left/right for `Alt+Tab` |
| `THUMBS UP` | Left click (alt) | Alternate pose-locked left click |
| `SHAKA` | Play / pause | Media play/pause toggle |
| `OK SIGN` | Mute / unmute | System volume mute toggle |
| `CLOSED FIST` | Lock cursor | Safely freezes pointer without accidental clicks |

> **Note:** Active OS pointer injection in [`GestureMouseController`](gestureflow_ai/gesture_mouse_control.py) targets Windows (`ctypes` / `user32`). A CoreGraphics Quartz input bridge is also included in [`gestureflow_ai/mac_desktop_input.py`](gestureflow_ai/mac_desktop_input.py).

---

## ✨ Desktop App Features

- **Aurora Liquid Glass Dashboard ([`liquid_glass_window.py`](gestureflow_ai/ui/liquid_glass_window.py)):** Dynamic Island status header, multi-color 21-point hand skeletons, 3 workspace tabs (**Tune** | **Gestures** | **System**), live tuning sliders (`Cursor Speed`, response/smoothing, and palm scroll), **Expo Mode** (`F11` / `Esc`), **Expo Info** guide, and an always-on-top **Mini View** when closing the main window.
- **Optical Pointer Reticle ([`water_effects.py`](gestureflow_ai/ui/water_effects.py)):** Transparent click-through reticle with precision crosshair ticks and mode state colors.
- **30 FPS Capture & Frame Coordinator ([`coordinator.py`](gestureflow_ai/coordinator.py), [`capture.py`](gestureflow_ai/camera/capture.py), [`noise_cleaner.py`](gestureflow_ai/camera/noise_cleaner.py)):** Hardware MJPG webcam capture, persistent multi-hand ID tracking, velocity-adaptive smoothing, mirror toggle, and optional bilateral noise cleaner.
- **Wi-Fi File Handoff & Bidirectional Air-Grab ([`device_sharing.py`](gestureflow_ai/device_sharing.py), [`air_grab.py`](gestureflow_ai/air_grab.py), [`device_share_window.py`](gestureflow_ai/ui/device_share_window.py)):**
  - Direct LAN sharing up to 100 MB with UDP discovery (`Scan Wi-Fi`), `/health` connection testing, 8-digit pairing code, inline non-blocking consent banner, and saves to `Documents\GestureFlow AI\Received` (or a custom directory).
  - **Air-Grab Cross-Laptop Transfer:** Arm on **Laptop A**, show `OPEN HAND` → `CLOSED FIST` over an active file or webpage to stage it with a **6-digit pickup code** (optionally closing the foreground viewer), then on **Laptop B** on the same Wi-Fi show `CLOSED FIST` → `OPEN HAND` (or paste with code) to download and open it immediately.

---

## 🌐 Web App Features (`web/`)

- **Lively *Particulate Medusae* 3D Jellyfish ([`web/js/jellyfish3d.js`](web/js/jellyfish3d.js)):** Custom WebGL Fresnel GLSL bell shader with scalloped margin ripples, 4 internal gastric pouches, 32 meridian ribs, 8 oral-arm ribbons, 40 spin-velocity-reactive tentacles, and flowing ocean RGB lighting; drag or pinch anywhere to rotate 360° and click for propulsion pulses.
- **Stabilized Browser Pointer & 9 Interactions ([`web/js/virtual-cursor.js`](web/js/virtual-cursor.js), [`web/js/gesture-engine.js`](web/js/gesture-engine.js)):** Tilt-invariant landmark recognizer (`☝️ Point`, `🤏 Pinch` drag/tap-click, `👍 Click`, `✊ Right`, `🖐️ Scroll`, `✌️ Double`, `👎 Back`, `🤟 Pause`, `⏱️ Dwell` `1.1s` auto-click ring) plus water-ripple wake particles.
- **Micro Pet Dog & Procedural Audio ([`web/js/pet-dog.js`](web/js/pet-dog.js), [`web/js/audio-engine.js`](web/js/audio-engine.js)):** Pixel-art puppy following the cursor (click to curl up asleep/wake up) and Web Audio UI chimes.

---

## 📦 Packaging, Training & Testing

- **Package portable Windows ZIP** (`dist\GestureFlow-AI-Portable\` and `dist\GestureFlow-AI-Portable.zip`):
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1
  ```
  Target Windows 10/11 PCs unzip and run **`Install_GestureFlow_AI.bat`** to create `.gestureflow_env`, install dependencies, verify the model, create a Desktop shortcut, and launch the app. Add `-BuildExe` to build via [`scripts/GestureFlowAI.spec`](scripts/GestureFlowAI.spec) (`PyInstaller` required).

- **Retrain the 3D Pose MLP Classifier** (`26 -> 48 -> 10`, exported to [`models/gesture/pose_classifier.npz`](models/gesture/pose_classifier.npz)):
  ```powershell
  python scripts/train_gesture_classifier.py
  ```

- **Run Test Suite:**
  ```powershell
  python -m pytest tests -v --tb=short
  ```

---

## 🗂️ Repository Structure

```text
GestureFlow AI/
├── gestureflow_ai/          # Core Python package (vision, pointer, Air-Grab, Liquid Glass UI)
├── models/gesture/          # MediaPipe gesture_recognizer.task & 3D MLP pose_classifier.npz
├── scripts/                 # Portable/EXE builder (build_dist.ps1) & MLP trainer
├── tests/                   # Pytest suites (UI, pipeline, Wi-Fi Air-Grab, coordinator, hand IDs)
├── web/                     # Pure-browser 3D Jellyfish + MediaPipe Hands web experience
├── EXHIBITION_PROJECT.md    # Complete HomeGuardAI -> GestureFlow AI exhibition dossier & script
├── GestureFlow_AI_Complete_Exhibition_Project.pdf # 65-page merged HomeGuardAI + GestureFlow AI PDF
├── GUIDE.md                 # Feature & Air-Grab workflow quick guide
├── Install_GestureFlow_AI.bat
├── Run_Desktop_Bridge.bat   # Optional localhost bridge for browser -> Windows OS cursor
├── Run_GestureFlow_AI.bat
├── requirements.txt         # Runtime Python dependencies
├── requirements-macos.txt   # macOS Apple Silicon pinned runtime dependencies
└── SECURITY.md              # Security & disclosure policy
```

## 📄 Model, License & Security

- Active vision bundle: [`models/gesture/gesture_recognizer.task`](models/gesture/gesture_recognizer.task) (Google MediaPipe FP16, Apache-2.0 — checksum and attribution documented in [`models/gesture/README.md`](models/gesture/README.md)) paired with custom weights in [`models/gesture/pose_classifier.npz`](models/gesture/pose_classifier.npz).
- Security disclosures and LAN sharing safety model: [`SECURITY.md`](SECURITY.md).
