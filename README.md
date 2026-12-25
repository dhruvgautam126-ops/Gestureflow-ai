# 🌊 GestureFlow AI (Windows, macOS, Android & iOS · CBSE Expo, Meerut)

### Powered by **G.E.S.T.R.A.** — *Gesture-Enabled System for Tracking, Recognition and Automation*
> **“Beyond Touch. Beyond Voice.”**  
> *"Hello, I'm GESTRA — your intelligent interaction assistant. I transform natural human gestures and commands into seamless digital actions."*

**Created by Dhruv Gautam ([@dhruvgautam126-ops](https://github.com/dhruvgautam126-ops)) & Vansh Chaudhary ([@VANSH-MONSTER](https://github.com/VANSH-MONSTER)) — Team Contributors & Presenters at the CBSE Expo, Meerut.**

**We have built GestureFlow AI across Windows, macOS, Android, and iOS** — officially **showcased at the CBSE Expo, Meerut** (with **Vansh Chaudhary**, classmate and team contributor, helping build the project and helping present Dhruv Gautam and GestureFlow AI at the exhibition) — a **100% offline-capable** hybrid 3D computer-vision desktop controller, voice-activated tray & OpenWhispr dictation suite, Wi-Fi Air-Grab file handoff system, and synchronized **Android & iOS mobile apps** powered by **MediaPipe** hand tracking with the **exact same hand, cursor, and voice controls** across every platform.

> 👥 **Team Contributors:** See [`CONTRIBUTORS.md`](CONTRIBUTORS.md) for full credit to **Dhruv Gautam** & **Vansh Chaudhary (`@VANSH-MONSTER`)**.

- **Android & iOS Mobile Apps (`mobile/android/`, `mobile/ios/`, & PWA [Live GitHub Pages App](https://dhruvgautam126-ops.github.io/Gestureflow-ai/)):** Native Android WebView + `BackgroundCursorService` app (`GestureFlowAI-Android-debug.apk`), native iOS Swift + `WKWebView` project (`mobile/ios/` + direct iOS Safari **Add to Home Screen** standalone install), **20px–22px pure white AUX-port dot cursor**, **Settings Background Mode** (`Allow Background Cursor & Service` → `Run in Background`), mobile **Touch Trackpad**, and matching hand + voice commands over local Wi-Fi (`--bridge --lan`).
- **Desktop App (`python -m gestureflow_ai`) — 100% Offline (No Internet Required):** Ultra-Clear Crystal **Aurora Liquid Glass UI** with translucent Windows DWM glass cards, a 2-stage vision pipeline (MediaPipe 21-point landmarks + calibrated 26-feature 3D pose MLP classifier), **Palm-Anchored 22px White AUX-Port Dot Cursor**, **Native Always-On-Top Bottom-Center Display Captions**, **Mini Floating PiP Video Window**, **OpenWhispr Voice Keyboard**, **Offline Windows System Tray + Voice Wake**, **Dual Scroll Engine**, and **Wi-Fi Air-Grab Handoff**.
- **Web 3D Companion (`web/`):** Self-hosted **Three.js *Particulate Medusae* 3D Jellyfish** shader canvas, in-browser MediaPipe Hands with **Header External/Integrated Camera Switcher (`📷 Camera ▾`)**, bottom-center live gesture captions, stabilized optical white-dot cursor with **Tick / Dwell auto-click**, voice command listener, and **Desktop Access Bridge** (`Run_Desktop_Bridge.bat`).

---

## ⚡ 100% Offline Operation & Privacy

- **Zero Internet Required for Core App:** Running the Windows Desktop App (`Run_GestureFlow_AI.bat` or `python -m gestureflow_ai`), all 12 hand gestures, native bottom display captions, tray background mode, offline speech recognition (`System.Speech` `MS-1033-80-DESK`), and local Wi-Fi Air-Grab transfer operate **completely offline on your CPU**. Zero video, frames, landmarks, or audio ever leave your computer.
- **Self-Hosted Web Assets (`web/`):** Google Fonts external dependencies were removed so `three.min.js`, `hands.js`, `camera_utils.js`, styles, and scripts are bundled directly inside [`web/`](web/). *(Note: live browser tracking fetches MediaPipe `.wasm`/`.tflite` binaries from jsDelivr once or serves from browser cache; the Desktop App bundles the full `.task` + `.npz` offline locally.)*

---

## 🧩 Modules & Things GestureFlow AI + GESTRA Can Do

| Module | File(s) | What It Does |
| --- | --- | --- |
| **GESTRA Intelligent AI Assistant** | [`__init__.py`](gestureflow_ai/__init__.py), [`liquid_glass_window.py`](gestureflow_ai/ui/liquid_glass_window.py), [`web/index.html`](web/index.html) | The intelligent interaction identity powering GestureFlow AI — calm, analytical, context-aware, and adaptive across Desktop, Android, iOS, and Web (*Beyond Touch. Beyond Voice.*). |
| **Gesture Module (Hybrid 3D Vision + MLP)** | [`hand_gesture_advanced.py`](gestureflow_ai/hand_gesture_advanced.py), [`pose_classifier.npz`](models/gesture/pose_classifier.npz) | Combines MediaPipe 21-landmark detection with calibrated 3D joint angles, shaft/blade geometry, beginner-tolerant pose thresholds, and an offline `26 -> 48 -> 10` neural pose classifier (`99.92%` held-out validation). |
| **Hand Control & Palm Pointer** | [`gesture_mouse_control.py`](gestureflow_ai/gesture_mouse_control.py) | Drives the real Windows mouse via `ctypes` / `user32` (`SendInput`), anchoring cursor aim at the center of the palm with anti-overlap debounce and 60 Hz ballistic smoothing. |
| **Desktop App (Clear Glass UI & Mini View)** | [`liquid_glass_window.py`](gestureflow_ai/ui/liquid_glass_window.py), [`water_effects.py`](gestureflow_ai/ui/water_effects.py) | Translucent crystal Liquid Glass dashboard, Dynamic Island status pill, live **Tune / Gestures / System** tabs, always-on-top **Mini PiP**, **Native Win32 Bottom-Center Display Captions** (visible above fullscreen apps even when minimized), and click-through optical reticle. |
| **Offline Voice Wake & System Tray** | [`tray_and_voice.py`](gestureflow_ai/tray_and_voice.py) | Runs silently in the Windows taskbar tray (near clock/battery overflow arrow). Say **`"GestureFlow arise"`** (or `"Gesture arise, GestureFlow"`) to pop open on display, or **`"GestureFlow close"`** to hide cleanly to background tray. Controlled offline via `Voice Wake` toggle & `Tray Hide` button in the **Tune** tab. |
| **Wi-Fi Air-Grab & LAN Sharing** | [`air_grab.py`](gestureflow_ai/air_grab.py), [`device_sharing.py`](gestureflow_ai/device_sharing.py), [`device_share_window.py`](gestureflow_ai/ui/device_share_window.py) | Grab an active document or webpage with an Open→Fist gesture on Laptop A (`6-digit` code) and release Fist→Open on Laptop B over local Wi-Fi—plus consent-gated 100 MB LAN file sharing. |
| **Web 3D Companion & External Camera Switcher** | [`web/index.html`](web/index.html), [`web/js/hand-tracker.js`](web/js/hand-tracker.js), [`web/js/gesture-engine.js`](web/js/gesture-engine.js) | Real-time 3D Jellyfish WebGL studio with a prominent **`📷 Camera ▾`** header selector for switching integrated or external USB webcams, plus an optional WebSocket **Desktop Bridge** (`--bridge`). |

---

## 🖐️ Full Hand Controls (Desktop App + Android + iOS + Web — Same Controls Everywhere)

All 12 core hand controls, the **white AUX-port circular dot cursor** (`22px` Desktop / `20px` Mobile), and voice hardware commands behave identically across **Windows, macOS, Android, and iOS**:

| Gesture | Control Action | How It Works (Desktop & Mobile Match) |
| --- | --- | --- |
| **Palm Center** | **Anchor & Stabilize Aim** | Cursor motion tracks the palm center average `(0, 5, 9, 13, 17)` while a crisp optical mark stays on the fingertip endpoint, so extending or tapping fingers never jerks the cursor. |
| **Point (`POINTING`)** | **Aim Cursor** | Index finger up aims the cursor smoothly across displays (plus **1.1s Tick / Dwell Auto-Click** ring on the Web app). |
| **Point Thumb (`THUMB TAP`)** | **Left Click** | Tap thumb onto the side/shaft of the upright 1st (index) finger (`[6]..[8]`) for zero-drift clicking without losing aim. |
| **Pinch (`PINCH`)** | **Grab / Drag & Tip-Click** | Pinch `[4]`–`[8]` tip-to-tip and move past `DRAG_DEADZONE_NORM` to grab & drag windows/objects (or spin the 3D jellyfish on Web), or quick-release to left-click. |
| **Victory Sign (`PEACE` V)** | **Right Click** | Swing open the index + middle fingers into a clean **V** shape for instant context-menu right click while palm anchor holds steady. |
| **Three Fingers (`THREE FINGERS`)** | **Middle Click** | Extend 3 fingers for middle click / open-in-new-tab (customizable in the **Tune** tab). |
| **Rock On (`ROCK ON`)** | **Double Click** | Index + pinky extended triggers an instant double click to open files or folders. |
| **Open Hand (`OPEN HAND`)** | **Slide / Scroll** | **Dual Scroll Engine**: move flat palm slightly up or down for **1-Slide / Page** presentation stepping or continuous **Smooth Scroll**. |
| **App Switch (`APP SWITCH`)** | **Switch Open Apps (L/R)** | Hold palm vertically as a sideways blade (4 fingers facing camera, thumb straight up) and swipe horizontally left/right for Windows `Alt+Tab` app switching. |
| **Shaka (`SHAKA`)** | **Play / Pause** | Thumb + pinky toggles media playback (or pauses tracking on Web). |
| **OK Sign (`OK SIGN`)** | **Mute / Unmute** | Thumb + index loop with 3 fingers open toggles system audio mute. |
| **Closed Fist (`CLOSED FIST`)** | **Lock Cursor / Air-Grab** | Safely locks pointer without accidental clicks, or triggers Open→Fist Air-Grab during cross-laptop transfer. |

---

## 🎙️ UI, Voice Wake & Taskbar Tray Settings

1. **Tune Tab (Desktop App):** Adjust **Open-Palm Scroll Mode** (`1-Slide / Page` vs `Smooth Scroll`), **Cursor Speed**, **Response**, **Scroll Step**, **AI Stability**, **Middle Click Action** (`3 Fingers` / `OK` / `Rock On`), and toggle **Offline Voice Wake (`ON`/`OFF`)** or click **Tray Hide**.
2. **Offline Voice Commands & OpenWhispr Voice Keyboard (Millisecond Vosk Streaming + Global Keybinds):**
   - **OpenWhispr Voice Keyboard:** Say **`"open wispr"`** or **`"wispr open"`** (or press **`Ctrl + Alt + W`** / click **Open Wispr**) → opens the monochrome black stadium-pill waveform HUD directly above bottom captions and dictates straight to your cursor without a keyboard. Say **`"close wispr"`** / **`"wispr close"`** (automatically strips the command words) or pause **6 seconds** (keeps your final words intact) to finish and type cleanly.
   - **Arise / Open:** Say **`"arise"`**, **`"GestureFlow arise"`**, **`"GestureFlow rise"`**, **`"open GestureFlow"`**, or **`"open"`** — or press **`Ctrl + Alt + A`** anywhere on Windows → pops the full GestureFlow AI window onto your screen and triggers an automatic **Find** camera scan.
   - **Camera, AI & Navigation Voice Controls:**
     - **`"find"`** → scans connected webcams and opens the camera selector menu.
     - **`"select the camera number 1"`** / **`"camera 0"`** → selects that detected camera index cleanly.
     - **`"activate camera"`** / **`"open camera"`** / **`"close camera"`** → turns the camera feed ON or OFF.
     - **`"switch on the ai"`** / **`"switch off the ai"`** (or **`"switch on and switch off the ai"`**) → enables, disables, or toggles AI hand tracking.
     - **`"switch on the mouse"`** / **`"enable the mouse"`** / **`"close the mouse"`** / **`"switch off the mouse"`** → enables, disables, or toggles OS pointer/mouse control with the **`22px` pure white AUX-port dot cursor**.
     - **`"full to full screen"`** / **`"exit full screen"`** / **`"expand"`** → enters fullscreen, exits fullscreen, or expands the full desktop dashboard window.
     - **`"display"`** / **`"show guide"`** → opens the interactive Exhibition & Gesture Guide.
     - **`"repository"`** / **`"open repositories"`** → opens the GestureFlow AI GitHub repository page.
   - **Shadow Sleep (Hide to Tray):** Say **`"shadow sleep"`**, **`"close"`**, or **`"GestureFlow close"`** — or press **`Ctrl + Alt + S`** anywhere on Windows → closes the window back into the taskbar tray icon (`^` near clock/battery).
   - **Mini View:** Say **`"mini"`**, **`"minimize"`**, or **`"GestureFlow mini"`** — or press **`Ctrl + Alt + M`** → switches to floating Mini PiP video view.
   - **Exit App:** Say **`"exit"`** or right-click tray icon → **Exit GestureFlow AI** → completely exits the application.
   - Click the tray icon anytime (or right-click → **Arise / Open** / **OpenWhispr Voice Keyboard** / **Mini Floating View** / **Shadow Sleep to Tray** / **Exit**).
3. **Always-On-Top Bottom Captions & Smart White Dot Cursor:** Shows `LIVE` and `PICKED` gesture + action natively on top of all windows at the bottom-center of your display. Uses the real native OS mouse arrow on desktops/laptops with a mouse connected, and automatically activates a crisp **`20px–22px` pure white AUX-port circular dot** only when no mouse is present (phones, iPhones, iPads/tablets, or mouseless screens).

---

## 🚀 Quick Start & Multi-Platform Downloads

### 1. Windows & macOS Desktop App (100% Offline)

Double-click **`Run_GestureFlow_AI.bat`** on Windows (or pass `--console`) or run:

```powershell
python -m gestureflow_ai
```

Install dependencies from [`requirements.txt`](requirements.txt) (`pip install -r requirements.txt`). For macOS Apple Silicon, see [`requirements-macos.txt`](requirements-macos.txt) and [`scripts/build_macos_app.sh`](scripts/build_macos_app.sh). Prebuilt packages (**Windows, macOS, Android Mobile/Tablet APK, iOS Mobile/iPad IPA, and Complete Archive**) are published in [GitHub Releases](https://github.com/dhruvgautam126-ops/Gestureflow-ai/releases/latest) and indexed in [`releases/README.md`](releases/README.md).

### 2. Android & iOS Mobile Apps (Same Controls + Background Cursor Mode)

- **Direct Install on iOS (iPhone & iPad) & Android PWA:** Open <https://dhruvgautam126-ops.github.io/Gestureflow-ai/> in Safari (iOS → **Share → Add to Home Screen**) or Chrome (Android → **Install App**).
- **Android Native App (`mobile/android/`):** Built via Gradle into `GestureFlowAI-Android-debug.apk` with `BackgroundCursorService` (foreground notification + partial WakeLock) downloadable from GitHub Releases.
- **iOS Native Project (`mobile/ios/`):** Native Swift + `WKWebView` project (`GestureFlowAI` with camera, mic, speech, local-network permissions & background audio keep-alive) ready for Xcode/XcodeGen and unsigned `.ipa` packaging in GitHub Actions.
- **Identical Mobile Controls:**
  - **Cursor:** High-contrast **`20px–22px` pure white circular AUX-port dot** controlled via front camera hand gestures, direct screen touch, or **Mobile Touch Trackpad**.
  - **Hand Gestures:** `POINTING` (Aim), `THUMB TAP` (Left Click), `PINCH` (Grab/Drag/Tap Click), `PEACE` (Right Click), `THREE FINGERS` (Middle Click), `ROCK ON` (Double Click), `OPEN HAND` (Scroll/Glide), `APP SWITCH` (Vertical Blade Swipe), `SHAKA` (Pause/Resume), `OK SIGN` (Mute/Unmute), and `CLOSED FIST` (Lock Cursor / Air-Grab).
  - **Voice Commands (Mobile + Desktop Sync):** Say **`"find"`**, **`"select the camera number 1"`** / **`"camera 0"`**, **`"activate camera"`** / **`"open camera"`**, **`"switch on the ai"`** / **`"switch off the ai"`**, **`"enable the mouse"`** / **`"close the mouse"`**, **`"full to full screen"`** / **`"exit full screen"`**, **`"expand"`**, **`"display"`** (Guide), **`"repository"`** / **`"open repositories"`**, **`"open wispr"`** / **`"close wispr"`**, **`"mini"`**, **`"arise"`**, or **`"shadow sleep"`** / **`"close"`**.
  - **Background Permission in Settings:** Open **⚙️ Settings & Apps**, toggle **Allow Background Cursor & Service**, and tap **Run in Background** to keep the mobile cursor and desktop backend active.
- **Control Windows / macOS Cursor from Mobile Over Wi-Fi:** Launch `Run_Desktop_Bridge.bat` (`python -m gestureflow_ai --bridge --lan`), open **🖥️ Desktop** on your Android or iPhone, enter your PC/Mac LAN URL (`http://<PC-IP>:8765`) + Session Token, and control your computer via hand gestures or the **Touch Trackpad**.

---

## 📦 Packaging, Training & Testing

- **Package portable Windows ZIP** (`dist\GestureFlow-AI-Portable\` and `dist\GestureFlow-AI-Portable.zip`):
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1
  ```
- **Retrain the 3D Pose MLP Classifier** (`26 -> 48 -> 10` exported to [`models/gesture/pose_classifier.npz`](models/gesture/pose_classifier.npz)):
  ```powershell
  python scripts/train_gesture_classifier.py
  ```
- **Run Pytest Verification Suite:**
  ```powershell
  python -m pytest tests -v --tb=short
  ```

---

## 🗂️ Repository Structure

```text
GestureFlow AI/
├── gestureflow_ai/          # Vision, palm pointer, Air-Grab, Clear Glass UI, Tray & Voice
├── models/gesture/          # Offline MediaPipe gesture_recognizer.task & 3D MLP pose_classifier.npz
├── scripts/                 # Portable/EXE builder (build_dist.ps1) & MLP trainer
├── tests/                   # Pytest suites (UI, captions, tray/voice, pipeline, Air-Grab, hand IDs)
├── mobile/                  # Native Android (Gradle/Kotlin) & iOS (XcodeGen/Swift) app wrappers
├── web/                     # Self-hosted 3D Jellyfish WebGL + PWA + Camera Switcher + Mobile UI
├── .github/workflows/       # Pages deploy + Windows/macOS/Android/iOS Release builds
├── EXHIBITION_PROJECT.md    # Complete HomeGuardAI -> GestureFlow AI exhibition dossier & script
├── GestureFlow_AI_Complete_Exhibition_Project.pdf # Complete merged Part 1 (HomeGuardAI) + Part 2 (GestureFlow AI) PDF
├── GUIDE.md                 # Feature & Air-Grab workflow quick guide
├── Install_GestureFlow_AI.bat
├── Run_Desktop_Bridge.bat   # Optional localhost bridge for browser -> Windows OS cursor
├── Run_GestureFlow_AI.bat
├── requirements.txt
├── requirements-macos.txt
└── SECURITY.md
```

## 📄 Model, License & Security

- Active vision bundle: [`models/gesture/gesture_recognizer.task`](models/gesture/gesture_recognizer.task) (Google MediaPipe FP16, Apache-2.0 — checksum and attribution documented in [`models/gesture/README.md`](models/gesture/README.md)) paired with custom weights in [`models/gesture/pose_classifier.npz`](models/gesture/pose_classifier.npz).
- Security disclosures and LAN sharing safety model: [`SECURITY.md`](SECURITY.md).
