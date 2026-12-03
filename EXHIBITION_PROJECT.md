# HomeGuardAI -> GestureFlow AI: Unified Exhibition Project Work

> **Team Contributors & Creators (CBSE Expo, Meerut):**  
> Built and presented by **Dhruv Gautam** (`@dhruvgautam126-ops`) & **Vansh Chaudhary** (`@VANSH-MONSTER`, classmate, team contributor, and key teammate who helped build GestureFlow AI and present Dhruv Gautam and GestureFlow AI at the **CBSE Expo, Meerut**). See [`CONTRIBUTORS.md`](CONTRIBUTORS.md).

> **Project Lineage & Scope Note:**  
> This document unifies all engineering milestones from our earlier **HomeGuardAI** computer-vision & security architecture archive (`HomeGuardAI — Complete Project History & Evidence Archive`, reconstructed 24 Nov 2026) with our current live **GestureFlow AI** desktop + web platform in `D:\GESTURE_FLOW.AI_ORG`.  
> - **Historical Archive Modules (`HomeGuardAI`):** Phase 1–3 architecture modules under `app/...` and Stage 1 isolated OpenCV **YuNet + SFace** face recognition worker (`face_detection_yunet_2023mar.onnx`, `face_recognition_sface_2021dec.onnx`, 11/11 archive unit tests) are preserved from the documented project history archive; `D:\HomeGuardAI` and the `.onnx` face model files are not bundled in this repository.  
> - **Live Exhibition Runtime (`GestureFlow AI`):** All modules under [`gestureflow_ai/`](gestureflow_ai/), [`web/`](web/), [`models/gesture/`](models/gesture/), and [`tests/`](tests/) are implemented, runnable offline on Windows CPU, and verified by our automated test suite.

---

## 1. Executive Summary & Core Vision

**Problem Statement:** Standard human-computer interfaces require physical contact (mouse/keyboard/flash drives), while cloud vision systems raise serious biometric privacy risks and network latency.

**Unified Solution:** Across **HomeGuardAI** (Stage 1–Phase 3) and **GestureFlow AI**, we built a **100% offline, privacy-first edge computer-vision platform** that evolves from secure identity/presence tracking into a **touchless desktop OS controller, presentation commander, Wi-Fi Air-Grab file handoff system, and interactive WebGL 3D companion**.

### Core Engineering Pillars
1. **Zero Disk Biometric Persistence & Zero-Trust LAN Boundaries:** Evolved from HomeGuardAI's strict RAM-only C-immutable face embeddings (`UNKNOWN` default fail-closed fallback) to GestureFlow AI's consent-gated Wi-Fi Air-Grab (8-digit pairing + 6-digit pickup codes, SHA-256 verification, localhost-only Desktop Bridge).
2. **Real-Time Multi-Thread Edge Pipeline:** Dedicated MJPG capture thread (`1280×720 @ 30 FPS`), lock-free `FrameCoordinator`, asynchronous MediaPipe + 3D Pose MLP inference, and `60 Hz` sub-frame UI/cursor smoothing.
3. **Zero-Drift Palm-Anchored Interaction:** Cursor movement tracks the **middle point of the palm** (centroid of landmarks `0, 5, 9, 13, 17`) with an on-screen palm anchor + fingertip endpoint reticle so extending fingers to click NEVER pulls the cursor off its resting target.

---

## 2. Project Evolution Timeline (Archive -> Live Platform)

### Part A — Early Foundations from HomeGuardAI Archive
*Recorded in `HomeGuardAI — Complete Project History & Evidence Archive` (24 Nov 2026):*

| Stage | Archived Components | Key Engineering & Security Breakthroughs |
| --- | --- | --- |
| **Phase 1: Core Runtime** | `app/camera/capture.py`, `app/coordinator.py`, `app/ui/main_window.py`, `app/__main__.py` | Lock-free asynchronous camera capture decoupled from Tkinter UI event loop so video preview stays responsive without stalling on heavy inference. |
| **Phase 2: Human Detection** | `app/human_detection.py`, `app/human_detection_advanced.py`, `app/run_advanced_detection_test.py` | Full-body + upper-body visual awareness and multi-person scene framing. |
| **Phase 3: Hand Tracking & Lifecycle Fixes** | `app/hand_gesture_advanced.py`, `app/run_advanced_hand_test.py` | Fixed `_best_one_to_one_matches` module scope; added **2-second grace hand Track ID persistence** across brief occlusion; removed 6 duplicate helpers from UI; fixed detector re-enable lifecycle bug. |
| **Stage 1: Ephemeral Face Security Worker** | `app/face_recognition_worker.py` (YuNet + SFace `.onnx`), `app/run_face_recognition_test.py` | **OpenCV YuNet + SFace** generating `128-D float32` L2-normalized embeddings held strictly in immutable RAM buffers (`np.frombuffer`). Enforced zero disk writes, strict `"UNKNOWN"` default fallback, and **SEC-01..SEC-04** hardening (shutdown race fix, frame sequence wrap reset threshold `100`, C-level read-only buffers, bounding-box clamping; 11/11 archive unit tests). |

### Part B — Current Live Platform: GestureFlow AI (`D:\GESTURE_FLOW.AI_ORG`)
Carrying forward the lock-free capture coordinator, persistent 2-second grace hand identity tracker, and strict security-first design into a complete interactive product:

1. **Hybrid 3D Landmark + MLP Gesture Engine** ([`gestureflow_ai/hand_gesture_advanced.py`](gestureflow_ai/hand_gesture_advanced.py), [`gestureflow_ai/pose_classifier.py`](gestureflow_ai/pose_classifier.py))
   - Google MediaPipe FP16 recognizer ([`models/gesture/gesture_recognizer.task`](models/gesture/gesture_recognizer.task)) + calibrated 26-feature 3D MLP ([`models/gesture/pose_classifier.npz`](models/gesture/pose_classifier.npz)) + metric 3D/2D segment geometry (`_classify_3d_hand_pose`).
   - Adaptive landmark EMA smoothing (`_landmark_smoothing = 0.45`) and 1-to-1 track continuity (`AdvancedHandDetectionWorker`).

2. **Palm-Anchored Desktop Mouse Control** ([`gestureflow_ai/gesture_mouse_control.py`](gestureflow_ai/gesture_mouse_control.py))
   - **Zero-Drift Palm Anchor (`_palm_anchor`):** Aims exclusively from the middle point of the palm `(0, 5, 9, 13, 17)` while immediately freezing `_target_cursor` during non-pointing/transition frames so extending or tapping fingers **never** drags the pointer off target.
   - **Exhibition Gesture Controls:**
     - `POINTING`: Smooth palm-anchored aim with radial deadzone (`0.0010`), non-linear precision/ballistic curve, and `60 Hz` sub-frame cursor glide.
     - `THUMB TAP` (Thumb tapping on the first/index finger): Instant **Left click** with 2-frame debounce, contact cooldown hysteresis, and hybrid transition bridging into `PINCH`.
     - `PINCH` (Tip-to-tip `[4]`–`[8]`): Hold & move past `DRAG_DEADZONE_NORM = 0.009` to **Grab & Drag** (or quick tip-tap & release without dragging for **Left click**).
     - `PEACE` (Swinging Victory **V** — opening index + middle fingers): Dedicated **Right click** while locking the palm cursor spot.
     - `OPEN HAND`: Releases drag cleanly and activates the **Dual Scroll Engine** (`1-Slide / Page` step or damped `Smooth Scroll`).
     - `APP SWITCH` (Vertical sideways blade palm — 4 fingers facing camera, thumb up): Swipe horizontally left/right to browse open Windows apps via `Alt+Tab`, then lower/open hand to switch directly into the chosen window.
     - `THREE FINGERS`: **Middle click** (customizable in the **Tune** tab).
     - `ROCK ON`: **Double click**.
     - `SHAKA`: **Play / Pause** media key.
     - `OK SIGN`: **Mute / Unmute** audio key.
     - `CLOSED FIST`: Safely locks cursor in place with zero accidental clicks.

3. **Smooth Aurora Liquid Glass UI & Optical Reticle** ([`gestureflow_ai/ui/liquid_glass_window.py`](gestureflow_ai/ui/liquid_glass_window.py), [`gestureflow_ai/ui/water_effects.py`](gestureflow_ai/ui/water_effects.py))
   - Pre-computed gradient textures + half-res card shadows (`WaterBackdrop`) and compact corner-only video masking (`MainWindow._show_frame`) eliminate window-resize & per-frame allocation stutter.
   - Live video HUD draws **both** the **middle-of-palm pointer anchor mark** (`0, 5, 9, 13, 17` centroid + tether) and the **fingertip endpoint mark** (`[8]`) so judges can visually verify palm stability live.
   - Includes `DynamicIslandPill`, **Tune / Gestures / System** tabs, **Fullscreen** expo toggle (`F11` / `Esc`), **Mini Floating PiP View**, and click-through optical cursor reticle (`WaterCursorOverlay`).

4. **Bidirectional Wi-Fi Air-Grab File & Webpage Handoff** ([`gestureflow_ai/device_sharing.py`](gestureflow_ai/device_sharing.py), [`gestureflow_ai/air_grab.py`](gestureflow_ai/air_grab.py), [`gestureflow_ai/ui/device_share_window.py`](gestureflow_ai/ui/device_share_window.py))
   - UDP LAN peer discovery (`Scan Wi-Fi`), `8-digit` pairing / `6-digit` pickup codes, consent-gated incoming transfer banner, SHA-256 verification, atomic `.part` file swap, and 64-bit safe Win32 clipboard + fast WSH/PowerShell foreground Explorer/document/browser resolution.
   - Supports both `OPEN HAND -> CLOSED FIST` and direct `CLOSED FIST` grabbing on **Laptop A**, followed by `CLOSED FIST -> OPEN HAND` paste & open on **Laptop B**.

5. **Interactive Web 3D Companion & Desktop Bridge** ([`web/`](web/), [`gestureflow_ai/desktop_bridge.py`](gestureflow_ai/desktop_bridge.py))
   - Pure browser MediaPipe Hands driving a custom WebGL **Particulate Medusae 3D Jellyfish** shader + micro pet companion + optional token-authenticated localhost Desktop Bridge (`Run_Desktop_Bridge.bat`).

---

## 3. System Architecture Diagram

```text
  [ Webcam (MJPG 1280x720@30fps) ]
                 |
                 v
     +-----------------------+        Lock-free latest frame
     |    CameraCapture      | ----------------------------------+
     +-----------------------+                                   |
                 |                                               v
                 v                                    +---------------------+
     +-----------------------+   Hand Candidates +    |  FrameCoordinator   |
     | AdvancedHandWorker    |   Track IDs (2s grace) | (compose_if_newer)  |
     | - MediaPipe FP16      | ---------------------> +---------------------+
     | - 26-feat 3D Pose MLP |                                   |
     | - 3D/2D Thumb Tap     |                                   v
     +-----------------------+                        +---------------------+
                                                      |  Liquid Glass UI    |
          +-------------------------------------------|  - Palm + Tip Mark  |
          |                                           |  - 60Hz Blit & HUD  |
          v                                           +---------------------+
  +---------------------------+                                  |
  |  GestureMouseController   |                                  v
  |  - Palm-center aiming     |                       +---------------------+
  |  - THUMB TAP -> Left Click|                       | DeviceShare / LAN   |
  |  - PEACE (V) -> Right Clik|                       | Air-Grab (SHA-256)  |
  |  - PINCH -> Drag / TipTap |                       +---------------------+
  +---------------------------+
```

---

## 4. Security & Privacy Hardening Matrix (Combined Project Work)

| Control Area | HomeGuardAI Archive Practice | GestureFlow AI Enforcement |
| --- | --- | --- |
| **On-Device Processing** | Offline local OpenCV YuNet/SFace inference | 100% offline local CPU MediaPipe + NumPy MLP ([`pose_classifier.py`](gestureflow_ai/pose_classifier.py)) |
| **Zero Biometric Storage** | Volatile RAM-only `128-D` embeddings, C read-only buffers (`SEC-03`), fail-closed `"UNKNOWN"` | Zero biometric storage; ephemeral hand coordinates kept strictly in volatile process memory |
| **Thread & State Safety** | `SEC-01` shutdown thread join, `SEC-02` frame sequence wrap threshold `100` | Thread-safe `FrameCoordinator`, bounded 2s grace track recovery, 64-bit Win32 `argtypes`/`restype` safety |
| **Network & Desktop Boundary** | Isolated worker execution | Explicit consent-gated LAN sharing, SHA-256 checksums, 6/8-digit codes, localhost-bound Desktop Bridge |

---

## 5. School Exhibition Live Demo Script (2-Minute Judging Flow)

1. **Launch App (`python -m gestureflow_ai`):** Show the **Aurora Liquid Glass** interface, **System** tab (offline CPU stats), and turn **Camera ON** -> **AI ON**.
2. **Demonstrate Palm-Anchored Cursor Stability (Highlight Improvement):**
   - Point index finger (`POINTING`) and show the **bright anchor mark locked in the middle of the palm** plus the **endpoint mark at the fingertip** on the live video.
   - Move the hand gently to park on a desktop icon/button.
   - **Tap thumb onto the side of the first finger (`THUMB TAP`)** -> clean **Left Click** without the cursor jumping away!
   - **Swing open the middle + first finger into a V (`PEACE`)** -> clean **Right Click** context menu while the palm dot stays locked at the exact spot!
   - **Close fist (`CLOSED FIST`)** -> show `"Cursor locked safely"`, proving zero accidental clicks while repositioning your hand!
3. **Dual Scroll & Slides (`OPEN HAND`):** Open your palm and raise/lower gently in `1-Slide / Page` mode (clean single-page/slide advance) or `Smooth Scroll` mode.
4. **Mini Floating Mode & Wi-Fi Air-Grab (Two-Laptop Wow Moment):**
   - Close main window -> transitions smoothly into the always-on-top **Mini View**.
   - Click **Share**, arm **Air-Grab (Fist)** over an exhibition slide/document on Laptop A, close fist -> 6-digit pickup code appears -> show `CLOSED FIST -> OPEN HAND` on Laptop B to beam and open the file over Wi-Fi!
5. **Show Evolution Story:** Summarize how HomeGuardAI's async pipeline, track persistence, and privacy hardening evolved directly into GestureFlow AI.

---

## 6. Quick Launch & Automated Verification Commands

```powershell
# Launch GestureFlow AI Desktop App (Aurora Liquid Glass)
python -m gestureflow_ai

# Launch optional localhost Desktop Bridge (drives OS cursor from Web Jellyfish Companion)
python -m gestureflow_ai --bridge

# Run full automated test suite
python -m pytest tests -v --tb=short

# Build standalone portable Windows package
powershell -ExecutionPolicy Bypass -File .\scripts\build_dist.ps1
```
