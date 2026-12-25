# GestureFlow AI — Guide

> **Meet G.E.S.T.R.A.** — *Gesture-Enabled System for Tracking, Recognition and Automation*  
> **“Beyond Touch. Beyond Voice.”**  
> *"Hello, I'm GESTRA — your intelligent interaction assistant. I transform natural human gestures and commands into seamless digital actions."*

> **Creators & Team Contributors (CBSE Expo, Meerut):** **Dhruv Gautam** (`@dhruvgautam126-ops`) & **Vansh Chaudhary** (`@VANSH-MONSTER`, classmate & team contributor who helped build GestureFlow AI and present it at the **CBSE Expo, Meerut**).  
> Looking for the full school exhibition dossier (merging earlier **HomeGuardAI** engineering stages with **GestureFlow AI**)? See [`EXHIBITION_PROJECT.md`](EXHIBITION_PROJECT.md) and [`CONTRIBUTORS.md`](CONTRIBUTORS.md).

## What It Has

- **Hybrid 3D Vision Engine (100% Offline)**: Combines Google MediaPipe FP16 hand landmarks (`gesture_recognizer.task`) with a calibrated 26-feature 3D pose MLP classifier (`pose_classifier.npz`) running completely offline on CPU.
- **Zero-Drift Palm-Anchored Pointer**: Aims from the **middle point of the palm** (with both palm-anchor and fingertip-endpoint visual marks) so extending fingers or tapping thumb to click never pulls the cursor off target.
- **12 Distinct Hand Controls**: Every gesture triggers its own dedicated desktop, presentation, or media action with anti-overlap gating.
- **Dual Scroll Engine**: Switch cleanly in the **Tune** tab between **1-Slide / Page** step (deliberate single-slide/page advance without runaway scrolling) and damped **Smooth Scroll**.
- **Crystal Clear Liquid Glass UI, Mini View & Native Display Captions**: Translucent Windows DWM glass dashboard, fast always-on-top **Mini View**, and **Native Win32 Bottom-Center Captions** visible on top of all windows even when minimized.
- **Offline Voice Wake & Taskbar System Tray**: Toggle **Voice Wake** in the **Tune** tab (`"GestureFlow arise"` / `"Gesture arise, GestureFlow"` to open on screen; `"GestureFlow close"` to hide cleanly into the tray near the clock/battery arrow).
- **Cross-Laptop Wi-Fi Air-Grab Handoff**: Built-in local LAN server (`device_sharing.py`) + foreground file/page resolver (`air_grab.py`) with 6-digit pickup codes and inline receiver consent.

## What It Can Do

- **Hands-Free Desktop Mouse**:
  - `POINTING`: Aim cursor steadily from the middle of the palm (`60 Hz` smooth interpolation)
  - `THUMB TAP`: Tap thumb onto the side of the first finger for **Left click** (tip-tap `PINCH` also clicks on release)
  - `PEACE`: Swing open first + middle fingers into a **Victory V** for **Right click**
  - `PINCH`: Hold tip-to-tip & move past deadzone to **Grab & drag**
  - `THREE FINGERS`: **Middle click**
  - `ROCK ON`: **Double click**
  - `CLOSED FIST`: Lock / pause cursor safely
  - `THUMBS UP`: Alternate **Left click**
- **Presentations, Apps & Media**:
  - `OPEN HAND` (palm up / down): Move 1 slide/page at a time or scroll continuously
  - `APP SWITCH` (vertical sideways palm with 4 fingers toward camera + thumb up): Move hand horizontally left/right for Windows `Alt+Tab` app switching (drop pose to open selected app)
  - `SHAKA` (thumb + pinky): Play / Pause media
  - `OK SIGN`: Mute / unmute volume
- **Grab & Paste Files Across Two Wi-Fi Laptops**:
  1. On **Laptop A**, open a file or webpage, open **Share File**, click **Arm Air-Grab (Fist)** (or **Grab Active File Now**), and show `OPEN HAND` → `CLOSED FIST` (or a direct `CLOSED FIST`).
  2. The foreground file is picked up, the viewer closes (if checked), and a **6-digit Pickup Code** is generated over LAN.
  3. On **Laptop B** (same Wi-Fi), click **Scan Wi-Fi**, select Laptop A, enter the Pickup Code, and click **Arm Fist→Open Paste** (or **Paste & Open**). Show `CLOSED FIST` → `OPEN HAND` to save and open it for reading/editing.

## Launch in PowerShell

```powershell
python -m gestureflow_ai
```
