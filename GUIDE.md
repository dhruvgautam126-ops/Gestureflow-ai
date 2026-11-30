# GestureFlow AI — Guide

## What It Has

- **Hybrid 3D Vision Engine**: Combines Google MediaPipe FP16 hand landmarks (`gesture_recognizer.task`) with a calibrated 26-feature 3D pose MLP classifier (`pose_classifier.npz`) running 100% offline on CPU.
- **10 Distinct Hand Controls**: Each gesture triggers its own dedicated desktop, presentation, or media action with zero overlap.
- **Dual Scroll Engine**: Switch cleanly in the **Tune** tab between **1-Slide / Page** step (deliberate single-slide/page advance without runaway scrolling) and damped **Smooth Scroll**.
- **Minimal Aurora Liquid Glass UI & Mini View**: Clean glass dashboard with custom capsule controls, 60 Hz sub-frame pointer interpolation, and an always-on-top **Mini Floating Video Window** when closing the main window.
- **Cross-Laptop Wi-Fi Air-Grab Handoff**: Built-in local LAN server (`device_sharing.py`) + foreground file/page resolver (`air_grab.py`) with pickup codes and inline receiver consent.

## What It Can Do

- **Hands-Free Desktop Mouse**:
  - `POINTING`: Aim cursor (`60 Hz` smooth interpolation)
  - `PINCH`: Grab & drag
  - `THUMBS UP`: Left click
  - `PEACE`: Right click (2 fingers open)
  - `THREE FINGERS`: Middle click
  - `ROCK ON`: Double click
  - `CLOSED FIST`: Lock / pause cursor safely
- **Presentations & Media**:
  - `OPEN HAND` (palm up / down): Move 1 slide/page at a time or scroll continuously
  - `SHAKA` (thumb + pinky): Play / Pause media
  - `OK SIGN`: Mute / unmute volume
- **Grab & Paste Files Across Two Wi-Fi Laptops**:
  1. On **Laptop A**, open a file or webpage, open **Share File**, click **Arm Air-Grab (Fist)** (or **Grab Active File Now**), and show `OPEN HAND` → `CLOSED FIST`.
  2. The foreground file is picked up, the viewer closes (if checked), and a **6-digit Pickup Code** is generated over LAN.
  3. On **Laptop B** (same Wi-Fi), click **Scan Wi-Fi**, select Laptop A, enter the Pickup Code, and click **Arm Fist→Open Paste** (or **Paste & Open**). Show `CLOSED FIST` → `OPEN HAND` to save and open it for reading/editing.

## Launch in PowerShell

```powershell
cd "D:\download\GestureFlow AI"; python -m gestureflow_ai
```
