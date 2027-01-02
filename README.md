<p align="center">
  <img src="docs/screenshots/04_gestureflow_icon_1024.png" alt="GestureFlow AI Icon" width="110" />
</p>

# 🌊 GestureFlow AI (`v2.0.41`)

### Powered by **G.E.S.T.R.A.** — *Gesture-Enabled System for Tracking, Recognition and Automation*
> **“Beyond Touch. Beyond Voice.”**  
> *"Hello, I'm GESTRA — your intelligent interaction assistant. I transform natural human gestures and commands into seamless digital actions."*

**Cross-Platform:** Windows · macOS · Native Android (Phone & Tablet) · iOS (iPhone & iPad) · Web / PWA  
**Showcase:** CBSE Expo, Meerut · **Releases:** 42 tagged builds (`v2.0.0` → `v2.0.41`) · **License & Attributions:** [`LICENSES/ATTRIBUTIONS.md`](LICENSES/ATTRIBUTIONS.md)

**Created by Dhruv Gautam ([@dhruvgautam126-ops](https://github.com/dhruvgautam126-ops)) & Vansh Chaudhary ([@VANSH-MONSTER](https://github.com/VANSH-MONSTER)).** See [`CONTRIBUTORS.md`](CONTRIBUTORS.md) for full contributor credits from the **CBSE Expo, Meerut**.

**GestureFlow AI** is an **offline-first, privacy-focused computer-vision and voice interaction suite** spanning **Windows, macOS, native Android, iOS, and Web/PWA** — evolved from my earlier **HomeGuardAI** computer-vision prototypes into a unified 12-gesture hand controller, zero-drift palm-anchored pointer, **101-language offline Listener voice keyboard**, **AES-256-GCM encrypted Wi-Fi Air-Grab file handoff**, and interactive **Three.js 3D Medusae companion** with the **same hand, cursor, and voice controls across every platform**.

- **Live Web / PWA App:** <https://dhruvgautam126-ops.github.io/Gestureflow-ai/>
- **All Platform Downloads:** [GitHub Releases (`v2.0.41`)](https://github.com/dhruvgautam126-ops/Gestureflow-ai/releases/latest) · [`releases/README.md`](releases/README.md)
- **Exhibition Dossier:** [`EXHIBITION_PROJECT.md`](EXHIBITION_PROJECT.md) · [`GestureFlow_AI_Complete_Exhibition_Project.pdf`](GestureFlow_AI_Complete_Exhibition_Project.pdf)
- **Quick Guide & Security:** [`GUIDE.md`](GUIDE.md) · [`SECURITY.md`](SECURITY.md)

---

## 📸 Visual Walkthrough & Architecture Gallery

| 3D Web Companion (Desktop · *Particulate Medusae*) | 3D Web Companion (Compact / Mobile Layout) |
| :---: | :---: |
| ![GestureFlow AI 3D Web Companion Desktop](docs/screenshots/01_web_3d_companion_desktop.png) | ![GestureFlow AI 3D Web Companion Compact](docs/screenshots/02_web_3d_companion_compact.png) |

| Windows Desktop App (Aurora Liquid Glass UI) | Wi-Fi Air-Grab & LAN Transfer Architecture |
| :---: | :---: |
| ![GestureFlow AI Desktop Aurora Liquid Glass UI](docs/screenshots/03_desktop_aurora_liquid_glass_ui.png) | ![GestureFlow AI Wi-Fi Air-Grab Architecture](docs/screenshots/05_airgrab_wifi_architecture.png) |

> **Capture note:** Screenshots above were captured on `2026-12-03` from local verified builds (prior to the `v2.0.40–v2.0.41` **Listener / G.E.S.T.R.A.** rename, so older button text reads *"Open Wispr"*). No GestureFlow AI `.mp4`/`.webm` demo video file was present in the repository to embed yet.

---

## 🚀 What I Built at a Glance

### 🖥️ Windows & macOS Desktop App (`gestureflow_ai/`) — 100% Offline
- **Hybrid 3D Vision Engine:** Google MediaPipe FP16 (`gesture_recognizer.task`, 21-point landmarks) fused with a custom **36-feature, 3-layer NumPy MLP (`36 → 80 → 40 → 12`)** trained with AdamW, cosine scheduling, label smoothing, and full 3D SO(3) rotation augmentation, plus 2-second grace Track ID persistence and face-as-hand rejection.
- **Zero-Drift Palm-Anchored Pointer:** Tracks the palm centroid `(0, 5, 9, 13, 17)` instead of the fingertip so extending or tapping fingers never pulls the cursor off target, driven via Win32 `SendInput` (`ctypes`/`user32`) on Windows and **Core Graphics** (`mac_desktop_input.py`) on macOS.
- **Liquid Glass UI & Mini Floating PiP:** Crystal/monochrome translucent dashboard with **Start All**, **Listener**, **Share File**, **Settings**, and **Tune / Gestures / System** tabs, Dynamic Island status pill, click-through optical reticle, always-on-top **Mini PiP**, and **native bottom-center display captions** visible above fullscreen apps.
- **24/7 Tray Residency & Offline Voice:** Single-instance wake guard (`SingleInstanceGuard`), Windows system tray host, global hotkeys (`Ctrl+Alt+A/S/M/W`), millisecond offline **Vosk** command streaming, Windows `System.Speech` fallback, and **101-language Listener dictation** powered by offline **`faster-whisper` (`base`)**.
- **Encrypted Wi-Fi Air-Grab & LAN Share Drop:** Grab an active file or webpage with `OPEN HAND → CLOSED FIST` and paste/open it on another device with `CLOSED FIST → OPEN HAND` — supporting consent-gated transfers up to **500 MB** over private LAN with **AES-256-GCM** encryption, SHA-256 integrity checks, and atomic `.part` writes.

### 📱 Native Android App — Phones & Tablets (`mobile/android/`, `com.gestureflow.ai` v2.0.41)
- **Full Native Kotlin App (No WebView):** Built with **Gradle Kotlin DSL**, **AndroidX**, **CameraX `1.3.4`**, **Google MediaPipe Tasks Vision `0.10.14`** (CPU delegate), and **Vosk Android `0.3.47`** targeting **API 34 (`minSdk 24`, `targetSdk 34`)** across universal ABIs (`arm64-v8a`, `armeabi-v7a`, `x86`).
- **System-Level Touchless Control:**
  - `GestureFlowAccessibilityService`: System-wide touchless virtual mouse arrow (`VirtualMouseCursorView`), tap, drag, scroll, and media/app actions across Android.
  - `BackgroundCursorService`: Foreground service (`camera|microphone|dataSync` types) with partial WakeLock, notification controls, and seamless state sharing via `GestureFlowRuntime`.
  - Interactive **Floating Mini PiP**, desktop-style bottom captions, **101-language Listener dictation** with search, and camera/emulator resilience including a **BlueStacks bitmap preview fallback** and inference backpressure guards.
- **Encrypted LAN Sync & Offline Speech:** Bundled **offline Vosk EN-US, Indian English, and Hindi** speech models in CI releases, plus `LanAirGrabManager` with **AES-256-GCM** encrypted Air-Grab / Share Drop.
- **Production Packaging:** R8/ProGuard minification & obfuscation (with MediaPipe/Flogger/JNI keep rules), multi-density launcher icons, `zipalign` + **v1/v2/v3 `apksigner` signing**, crash recorder, and automated **Google Play Store App Bundle (`.aab`)** CI build.

### 🍏 iOS Native App & Universal Safari PWA (`mobile/ios/`)
- **Swift 5 + `WKWebView` Native Wrapper:** Targets both **iPhone & iPad** (`TARGETED_DEVICE_FAMILY: "1,2"`, iOS 15.0+) via XcodeGen (`project.yml`), embedding an offline `WebApp` bundle served over a built-in loopback **`LocalWebAppServer` (`127.0.0.1`)** for guaranteed secure-context camera/mic access without internet.
- **Permissions & Lifecycle:** Camera, microphone, speech recognition, local-network usage descriptions, `UIBackgroundModes: audio`, `NSAllowsArbitraryLoads: false` with `NSAllowsLocalNetworking: true`, and automatic camera stop on backgrounding.
- **Direct Install Option:** Works directly from Safari on iPhone/iPad (**Share → Add to Home Screen**) with full-screen standalone PWA support.

### 🌐 Web 3D Companion & Desktop Cursor Bridge (`web/`)
- **Self-Hosted *Particulate Medusae* 3D Jellyfish:** Custom **WebGL Fresnel `ShaderMaterial`** with 4 internal gastric pouches, 32 meridian ribs, 4 nerve rings, 8 undulating oral arms, 40 velocity-reactive tentacles, and **asymmetric bio-inspired jet-propulsion fluid physics** (fast contraction, slow glide recovery, buoyancy, drag, and ocean-current drift).
- **In-Browser MediaPipe Hands & Camera Switcher:** Tracks up to 2 hands (21 landmarks each) with cyan reticles, header **`📷 Camera ▾`** switcher for integrated/external USB/front-rear lenses, white-dot cursor trail, **1.1s dwell auto-click**, and bottom-center live captions.
- **Low-RAM & Battery Eco Mode:** Built-in **`Eco: Auto`** adaptive frame pacing (`20–30 FPS` when camera is active, `30–60 FPS` idle) for smooth performance on older laptops, phones, and tablets.
- **Companions & Offline PWA:** Self-hosted `three.min.js`, `hands.js`, and `camera_utils.js` (no external font CDN dependency), **Xpress / pixel pup companion** (`pet-dog.js`, `pixel-dog.js`), procedural Web Audio water chimes (`audio-engine.js`), service worker (`sw.js`), and **AES-256-GCM encrypted Desktop Cursor Bridge** (`desktop-bridge.js`) to control Windows/macOS from any phone or browser over Wi-Fi.

---

## 🧩 Architecture & Module Breakdown

| Component | Key File(s) | What I Built |
| --- | --- | --- |
| **GESTRA Identity & Metadata** | [`gestureflow_ai/__init__.py`](gestureflow_ai/__init__.py) | Unified assistant branding (`G.E.S.T.R.A.`), version source of truth (`2.0.41`), and intro messaging across platforms. |
| **3D Vision & 12-Gesture MLP** | [`hand_gesture_advanced.py`](gestureflow_ai/hand_gesture_advanced.py), [`pose_classifier.py`](gestureflow_ai/pose_classifier.py), [`train_gesture_classifier.py`](scripts/train_gesture_classifier.py) | MediaPipe FP16 recognizer + scale-invariant **36-feature** biomechanical extractor + **`36 → 80 → 40 → 12`** NumPy MLP (`pose_classifier.npz`), shaft/blade geometry, adaptive EMA smoothing, 2s grace Track IDs, and face-as-hand filtering. |
| **Capture & Frame Pipeline** | [`camera/capture.py`](gestureflow_ai/camera/capture.py), [`camera/noise_cleaner.py`](gestureflow_ai/camera/noise_cleaner.py), [`coordinator.py`](gestureflow_ai/coordinator.py) | Lock-free MJPG capture thread (`1280×720 @ 30 FPS`) with real first-frame backend verification and `FrameCoordinator` decoupling capture, inference, and UI loops. |
| **Cross-Platform Pointer** | [`gesture_mouse_control.py`](gestureflow_ai/gesture_mouse_control.py), [`mac_desktop_input.py`](gestureflow_ai/mac_desktop_input.py) | Palm-anchored aiming, transition freeze, radial deadzone, `60 Hz` ballistic cursor glide, anti-overlap debounce, Windows `SendInput`, and macOS Core Graphics `ctypes` input bridge. |
| **Desktop Liquid Glass UI** | [`liquid_glass_window.py`](gestureflow_ai/ui/liquid_glass_window.py), [`water_effects.py`](gestureflow_ai/ui/water_effects.py), [`monochrome_widgets.py`](gestureflow_ai/ui/monochrome_widgets.py), [`main_window.py`](gestureflow_ai/ui/main_window.py) | Clear/monochrome Liquid Glass dashboard, Dynamic Island pill, **Start All**, **Settings**, **Tune / Gestures / System**, floating Mini PiP, click-through optical reticle, and native bottom display captions. |
| **Voice Wake, Tray & Hotkeys** | [`tray_and_voice.py`](gestureflow_ai/tray_and_voice.py), [`single_instance.py`](gestureflow_ai/single_instance.py) | Offline **Vosk** Kaldi command streaming + `System.Speech` fallback, hardware mic auto-selection, Windows taskbar tray host, global `Ctrl+Alt+A/S/M/W` hotkeys, and single-instance wake signaling. |
| **Listener Voice Keyboard (101 Langs)** | [`voice_dictation.py`](gestureflow_ai/voice_dictation.py) | Offline **`faster-whisper` (`base`)** multilingual dictation (formerly OpenWhispr), **101 searchable language modes**, waveform HUD math, trailing **`"check"`** finish cue, silence timeout (`6.0s`), filler/contraction/name autocorrect, and direct OS typing. |
| **Air-Grab & LAN Share Drop** | [`air_grab.py`](gestureflow_ai/air_grab.py), [`device_sharing.py`](gestureflow_ai/device_sharing.py), [`device_share_window.py`](gestureflow_ai/ui/device_share_window.py) | Foreground Explorer/document/browser resolution, UDP LAN peer discovery, 8-digit pairing codes, **500 MB** max transfer limit, SHA-256 verification, atomic `.part` swap, and **AES-256-GCM** encrypted streaming. |
| **Desktop Cursor Bridge** | [`desktop_bridge.py`](gestureflow_ai/desktop_bridge.py), [`web/js/desktop-bridge.js`](web/js/desktop-bridge.js) | Remote control of Windows/macOS cursor from Android, iOS, or browser with 192-bit session tokens, constant-time auth, rate limiting, origin whitelisting, and AES-256-GCM envelopes. |
| **Native Android App** | [`mobile/android/app/`](mobile/android/app/build.gradle.kts) | `MainActivity.kt`, `GestureEngine.kt`, `GestureFlowRuntime.kt`, `GestureFlowAccessibilityService.kt`, `BackgroundCursorService.kt`, `VirtualMouseCursorView.kt`, `CameraOverlayView.kt`, `VoiceCommandManager.kt`, `LanAirGrabManager.kt`, `MonochromeTheme.kt`. |
| **Native iOS Wrapper** | [`mobile/ios/`](mobile/ios/project.yml) | `AppDelegate.swift`, `ViewController.swift` (with loopback `LocalWebAppServer`), `Info.plist`, multi-size `AppIcon` assets, and offline bundled `WebApp`. |
| **Web 3D Companion & PWA** | [`web/`](web/index.html) | `jellyfish3d.js`, `hand-tracker.js`, `gesture-engine.js`, `virtual-cursor.js`, `voice-commands.js`, `pet-dog.js`, `pixel-dog.js`, `audio-engine.js`, `desktop-bridge.js`, `app.js`, `sw.js`, `manifest.webmanifest`. |
| **Installer & Build Tooling** | [`app_installer.py`](gestureflow_ai/app_installer.py), [`paths.py`](gestureflow_ai/paths.py), [`scripts/`](scripts/) | Desktop/Start Menu/Startup/macOS `.app` installers, PyInstaller spec (`GestureFlowAI.spec`), `build_dist.ps1`, `build_macos_app.sh`, and `auto_push.ps1`. |

---

## 🖐️ Full Hand Controls (Unified Across All Platforms)

Desktop/laptop setups with a physical mouse use the native OS cursor arrow; mouseless, phone, and tablet devices automatically display a crisp **`20px–22px` pure white AUX-port dot / virtual mouse cursor**.

| Gesture | Action | How It Works |
| --- | --- | --- |
| **Palm Center** | **Anchor & Stabilize Aim** | Cursor motion tracks the palm centroid `(0, 5, 9, 13, 17)` while fingertip markers stay independent, preventing click drift. |
| **`POINTING`** | **Aim Cursor** | Index finger extended moves the cursor smoothly across displays (plus **1.1s dwell auto-click** on Web). |
| **`THUMB TAP`** | **Left Click** | Tap thumb onto the side/shaft of the upright index finger (`[6]..[8]`) for zero-drift clicking. |
| **`PINCH`** | **Grab / Drag & Tip-Click** | Pinch `[4]`–`[8]` tip-to-tip and move past deadzone to grab/drag windows or spin the 3D jellyfish; quick release clicks. |
| **`PEACE` (V)** | **Right Click** | Index + middle fingers in a clean **V** triggers context-menu right click while palm anchor holds steady. |
| **`THREE FINGERS`** | **Middle Click** | Extend 3 fingers for middle click / open-in-new-tab (customizable in the **Tune** tab). |
| **`ROCK ON`** | **Double Click** | Index + pinky extended triggers an instant double click. |
| **`OPEN HAND`** | **Slide / Scroll** | **Dual Scroll Engine:** flat palm up/down for deliberate **1-Slide / Page** steps or continuous **Smooth Scroll**. |
| **`APP SWITCH`** | **Switch Open Apps (L/R)** | Vertical sideways blade palm (4 fingers facing camera, thumb straight up) swiped left/right triggers Windows `Alt+Tab`. |
| **`SHAKA`** | **Play / Pause** | Thumb + pinky toggles media playback (or pauses tracking on Web). |
| **`OK SIGN`** | **Mute / Unmute** | Thumb + index loop with 3 fingers open toggles system audio mute (or Web chimes). |
| **`CLOSED FIST`** | **Lock Cursor / Air-Grab** | Locks pointer safely against accidental clicks, or triggers `OPEN → FIST` Air-Grab file handoff. |
| **`THUMBS UP`** | **Alternate Left Click** | Supported alternate click / confirmation pose (`THUMBS DOWN` closes dialogs/back on Web). |

---

## 🎙️ Listener Voice Keyboard (101 Languages), Voice Commands & Hotkeys

In `v2.0.40`, OpenWhispr was evolved and renamed to **Listener** (legacy `"wispr"` / `"whisper"` triggers remain supported as aliases so old habits keep working seamlessly).

### Listener Dictation Highlights
- **101 Searchable Languages** (`WISPR_LANGUAGE_MODES` in [`voice_dictation.py`](gestureflow_ai/voice_dictation.py)): English (`en`, default), Hinglish (`hinglish`), proper Devanagari Hindi (`hi`), Bengali (`bn`), Tamil (`ta`), Telugu (`te`), Marathi (`mr`), Punjabi (`pa`), Gujarati (`gu`), Kannada (`kn`), Malayalam (`ml`), Nepali (`ne`), Urdu (`ur`), Arabic (`ar`), Spanish (`es`), French (`fr`), German (`de`), Portuguese (`pt`), Italian (`it`), Dutch (`nl`), and 81 more.
- **Hands-Free Start & Finish:** Say **`"open listener"`** (or press **`Ctrl + Alt + W`**) to open the monochrome stadium-pill waveform HUD. Finish cleanly by saying trailing **`"check"`**, **`"close listener"`**, **`"stop listener"`**, or pausing **`6.0 seconds`**.
- **Smart Cleanup & Autocorrect:** Automatically strips command suffixes and filler words (`uh`, `um`, `erm`), removes accidental word stutter duplicates, expands contractions (`im → I'm`, `dont → don't`, `didnt → didn't`, etc.), and fixes common brand/technical/proper-noun speech recognition errors (`GestureFlow AI`, `MediaPipe`, `GitHub`, `WhatsApp`, `YouTube`, `BlueStacks`, `CursorFlow`, `Antigravity`, names, and more).

### Offline Voice Commands & Global Windows Hotkeys

| Action | Voice Phrase(s) | Global Hotkey |
| --- | --- | --- |
| **Arise / Open Window** | `"arise"`, `"gestureflow arise"`, `"open gestureflow"`, `"open"` | `Ctrl + Alt + A` |
| **Shadow Sleep (Hide to Tray)** | `"shadow sleep"`, `"gestureflow close"`, `"close"` | `Ctrl + Alt + S` |
| **Mini Floating PiP** | `"mini"`, `"minimize"`, `"gestureflow mini"` | `Ctrl + Alt + M` |
| **Listener Voice Keyboard** | `"open listener"`, `"listener open"`, `"open listener hindi"`, `"close listener"`, trailing `"check"` *(legacy `"wispr"`/`"whisper"` aliases supported)* | `Ctrl + Alt + W` |
| **Camera Scan & Selection** | `"find"`, `"select the camera number 1"`, `"camera 0"`, `"activate camera"`, `"open camera"`, `"close camera"` | — |
| **AI & Mouse Toggles** | `"switch on the ai"`, `"switch off the ai"`, `"switch on the mouse"`, `"enable the mouse"`, `"close the mouse"` | — |
| **Layout, Guide & Repo** | `"full to full screen"`, `"exit full screen"`, `"expand"`, `"display"`, `"show guide"`, `"repository"`, `"open repositories"` | — |
| **Exit Application** | `"exit"` (or tray menu → **Exit GestureFlow AI**) | — |

---

## 🔒 Security & Privacy Architecture

See [`SECURITY.md`](SECURITY.md) for full details.

- **100% Local Core Inference:** Camera frames, 21-point landmarks, and dictation audio are processed locally on-device with zero cloud analytics or frame storage.
- **Zero Silent Background Camera Access:** Minimizing/hiding Desktop to Shadow Sleep stops the camera hardware unless Mini PiP is visibly open; Android (`lockCameraForBackground()`), iOS (`didEnterBackgroundNotification`), and Web (`visibilitychange`) automatically release active cameras on backgrounding.
- **AES-256-GCM Encrypted LAN & Bridge:** Air-Grab, LAN Share Drop (up to 500 MB), and Desktop Cursor Bridge encrypt payloads with **AES-256-GCM** using **100,000-iteration PBKDF2-HMAC-SHA256** keys derived from 8-digit pairing codes (with 30s lockout after 5 invalid attempts), private-LAN-only checks, 192-bit session tokens (`secrets.token_urlsafe(24)`), and constant-time comparison (`hmac.compare_digest`).
- **Platform Hardening:** Android disables cloud/ADB backups (`android:allowBackup="false"`), blocks public cleartext HTTP (`network_security_config.xml`), and enables R8/ProGuard obfuscation + v1/v2/v3 APK signing. Web enforces CSP (`object-src 'none'`) and restricts `WKWebView` media permissions strictly to loopback and `dhruvgautam126-ops.github.io`.

---

## 📦 Downloads & Automated CI/CD Releases

Every tagged push triggers [`.github/workflows/build-releases.yml`](.github/workflows/build-releases.yml) across Windows, Ubuntu, and macOS runners, while [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml) publishes the Web/PWA companion to GitHub Pages:

| Artifact | Platform & Format |
| --- | --- |
| `GestureFlowAI-Windows-Desktop.zip` | Windows 10/11 PyInstaller `.exe` + bundled offline Vosk & Whisper models |
| `GestureFlowAI-macOS-Desktop.zip` | macOS `GestureFlow AI.app` bundle + offline models |
| `GestureFlowAI-Android-Mobile-and-Tablet.apk` | Universal signed APK (`arm64-v8a`, `armeabi-v7a`, `x86`, v1+v2+v3 signed, offline Vosk EN-US/EN-IN/HI) |
| `GestureFlowAI-Android-PlayStore` | Signed Google Play Store App Bundle (`.aab`) |
| `GestureFlowAI-iOS-Mobile-and-Tablet.ipa` | Universal iPhone & iPad unsigned IPA (`TARGETED_DEVICE_FAMILY 1,2`) |
| `GestureFlow-AI-Portable.zip` | Portable Desktop Python + Web + Offline Models bundle |
| `GestureFlowAI-Complete-Source-and-Web.zip` | Full source + Android + iOS + Web/PWA + build scripts |

Direct download links and install instructions: [`releases/README.md`](releases/README.md) · [Latest Release](https://github.com/dhruvgautam126-ops/Gestureflow-ai/releases/latest)

---

## 🏆 Everything I Built — Development Milestones (`HomeGuardAI` → `v2.0.41`)

| Phase / Version | Milestones Completed |
| --- | --- |
| **Foundations & HomeGuardAI** | Early camera test, body detection, and hand-tracking scripts; evolved into the **HomeGuardAI** archive (lock-free `FrameCoordinator`, human detection, 2s grace hand Track ID persistence, isolated YuNet+SFace RAM-only security worker). |
| **CBSE Expo Platform & Air-Grab** | Built GestureFlow AI desktop app, palm-anchored mouse controller, `THUMB TAP` / `PEACE` / `APP SWITCH` gestures, Aurora Liquid Glass UI, native bottom captions, offline Windows tray, WebGL *Particulate Medusae* 3D jellyfish, exhibition PDF (`EXHIBITION_PROJECT.md`), and Wi-Fi Air-Grab file handoff. |
| **Voice Wake & First Releases (`v2.0.0–v2.0.6`)** | Added offline millisecond **Vosk** command streaming, `Shadow Sleep` + `Ctrl+Alt+A/S/M/W` hotkeys, OpenWhispr monochrome waveform HUD, multi-platform release CI (`Windows`, `macOS`, `Android`, `iOS`), mouseless white-dot cursor gating, and tray/voice startup fixes. |
| **Native Mobile & Offline Multilingual (`v2.0.7–v2.0.19`)** | Rebuilt Android as a **100% native Kotlin app (no WebView)** with CameraX, MediaPipe, Vosk, `BackgroundCursorService`, `GestureFlowAccessibilityService`, floating Mini PiP, virtual mouse arrow, offline **`faster-whisper` (`base`)** multilingual dictation, iOS offline loopback `WebApp`, macOS overlay & Air-Grab parity, and CBSE Expo contributor recognition. |
| **101 Languages, Security & 36F AI (`v2.0.20–v2.0.23`)** | Expanded dictation to **101 searchable languages**, shipped **AES-256-GCM** encrypted LAN/Bridge transport, background camera locks, rate limiting, Android R8 obfuscation & `network_security_config.xml`, and upgraded the custom pose classifier to **`36 → 80 → 40 → 12`** across 12 gesture classes. |
| **Universal APK Signing & Stability (`v2.0.24–v2.0.38`)** | Solved universal ABI (`arm64-v8a`, `armeabi-v7a`, `x86`) packaging, multi-density icons, `zipalign` + v1/v2/v3 `apksigner` signing, Play Store `.aab` pipeline, R8 MediaPipe/Flogger rules, crash recorder, cross-platform freeze/race fixes, Desktop `cryptography` bundling, and Gaussian-shaded virtual-hand testing verification. |
| **Eco Mode, Fluid Physics & Listener (`v2.0.39–v2.0.40`)** | Added real first-frame camera backend verification, **low-RAM & battery Eco mode**, portfolio web polish, asymmetric **3D jellyfish jet-propulsion fluid physics**, Xpress/pup mascots, white-dot cursor trail, renamed dictation to **Listener** with trailing **`"check"`**, upgraded autocorrect, and fixed Android UI-thread, MediaPipe backpressure, and **BlueStacks bitmap preview** fallback issues. |
| **G.E.S.T.R.A. Rebrand (`v2.0.41`)** | Rebranded the intelligent interaction assistant across Windows, macOS, Android, iOS, Web, CI releases, tests, and docs as **G.E.S.T.R.A.** — *“Beyond Touch. Beyond Voice.”* |

---

## 🛠️ Quick Start, Packaging & Testing

### Desktop App (Windows & macOS — 100% Offline)
```powershell
pip install -r requirements.txt          # macOS Apple Silicon: pip install -r requirements-macos.txt
python -m gestureflow_ai                 # Windows shortcut: double-click Run_GestureFlow_AI.bat
```

### Desktop Cursor Bridge (Control PC/Mac from Mobile Over Wi-Fi)
```powershell
python -m gestureflow_ai --bridge --lan  # Windows shortcut: Run_Desktop_Bridge.bat
```
Open **Desktop** inside the Android, iOS, or Web app and enter your PC/Mac LAN URL and session token.

### Web 3D Companion Locally
```powershell
python -m http.server 8000
# Open http://localhost:8000/web/index.html (camera requires https:// or http://localhost)
```

### Package, Retrain & Verify
```powershell
# Portable Windows ZIP (dist\GestureFlow-AI-Portable.zip)
powershell -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1

# macOS .app bundle
bash ./scripts/build_macos_app.sh

# Retrain 36 -> 80 -> 40 -> 12 3D Pose MLP (outputs models/gesture/pose_classifier.npz)
python scripts/train_gesture_classifier.py

# Run full verification suite (83 tests across 5 modules)
python -m pytest tests -v --tb=short
```

Test suites in [`tests/`](tests/): `test_app_ui_and_video.py`, `test_desktop_bridge.py`, `test_device_sharing.py`, `test_frame_coordinator.py`, and `test_hand_identity_persistence.py`.

---

## 🗂️ Repository Structure

```text
GESTURE_FLOW.AI_ORG/
├── gestureflow_ai/          # Core Desktop engine (vision, 36F MLP, pointer, Air-Grab, Listener, tray, UI)
│   ├── camera/              # Lock-free MJPG capture & noise cleaning
│   └── ui/                  # Liquid Glass window, water effects, Mini PiP, captions, Share Drop UI
├── mobile/
│   ├── android/             # Native Kotlin app (CameraX, MediaPipe, Vosk, Accessibility & Foreground services)
│   └── ios/                 # Native Swift 5 + WKWebView + loopback offline WebApp server (XcodeGen)
├── web/                     # Self-hosted 3D Medusae WebGL companion, MediaPipe Hands, PWA, Bridge client
├── models/
│   ├── gesture/             # Offline MediaPipe gesture_recognizer.task & 36F MLP pose_classifier.npz
│   ├── vosk/                # Offline Vosk streaming command recognition model
│   └── whisper/             # Offline faster-whisper multilingual base model
├── scripts/                 # PyInstaller spec, Windows/macOS builders, 36F MLP trainer, auto_push.ps1
├── tests/                   # 83 automated pytest checks across UI, bridge, sharing, capture & tracking
├── docs/
│   └── screenshots/         # Verified Web, Desktop UI, App Icon & Air-Grab architecture images
├── releases/                # Release download index (releases/README.md)
├── .github/workflows/       # Multi-platform release & Play Store AAB CI + GitHub Pages deploy
├── LICENSES/                # Third-party attributions (MediaPipe Apache-2.0, OpenWhispr MIT)
├── CONTRIBUTORS.md          # Dhruv Gautam & Vansh Chaudhary credits (CBSE Expo, Meerut)
├── EXHIBITION_PROJECT.md    # HomeGuardAI -> GestureFlow AI exhibition dossier & script
├── GestureFlow_AI_Complete_Exhibition_Project.pdf
├── GUIDE.md                 # Feature & Air-Grab quick guide
├── SECURITY.md              # Security architecture & disclosure policy
├── Install_GestureFlow_AI.bat / Install_GestureFlow_AI_macOS.command
├── Run_Desktop_Bridge.bat / Run_GestureFlow_AI.bat
└── requirements.txt / requirements-macos.txt
```

---

## 📄 Models, Credits & Licenses

- **MediaPipe Gesture Recognizer:** [`models/gesture/gesture_recognizer.task`](models/gesture/gesture_recognizer.task) (Google MediaPipe FP16, Apache-2.0 — SHA-256 documented in [`models/gesture/README.md`](models/gesture/README.md)).
- **Custom 3D Pose Classifier:** [`models/gesture/pose_classifier.npz`](models/gesture/pose_classifier.npz) (`36 → 80 → 40 → 12` NumPy MLP trained via [`scripts/train_gesture_classifier.py`](scripts/train_gesture_classifier.py)).
- **Offline Speech Models:** Bundled Vosk (`models/vosk/model/`) and `faster-whisper` (`models/whisper/base/`), plus CI-bundled Android Vosk EN-US, Indian English, and Hindi models.
- **OpenWhispr Inspiration:** Dictation design patterns and waveform math credited under the MIT License in [`LICENSES/ATTRIBUTIONS.md`](LICENSES/ATTRIBUTIONS.md).
- **Contributors:** **Dhruv Gautam** ([@dhruvgautam126-ops](https://github.com/dhruvgautam126-ops)) & **Vansh Chaudhary** ([@VANSH-MONSTER](https://github.com/VANSH-MONSTER)) — [`CONTRIBUTORS.md`](CONTRIBUTORS.md).
