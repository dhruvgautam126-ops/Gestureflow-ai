# GestureFlow AI â€” In-Browser Hand Gesture & Ambient 3D Experience

GestureFlow AI brings whole-desktop and web hand gesture control natively into the browser. It runs client-side on **Windows, macOS, iPad, iPhone, and Android**.

The only hardware requirement is a **physical camera** (built-in webcam, external USB camera, or phone camera).

---

## ðŸŒŸ Key Features

### 1. 100% In-Browser Native AI
- Powered by **Google MediaPipe Hands** via WebAssembly & WebGL.
- Tracks up to **4 hands** simultaneously with **21 3D landmarks** per hand at 30â€“60 FPS.
- Zero desktop installations, zero native drivers required.

### 2. Full 8-Gesture Recognition Suite
Matches the Windows/macOS desktop application:
1. **â˜ POINTING** â€” Index finger extended: Precision cursor targeting with index tip.
2. **ðŸ¤ PINCH** â€” Thumb + index finger pinch (proximity ratio < 0.42): Grab, drag, and draw on canvas.
3. **ðŸ– OPEN HAND** â€” Flat palm: Move hand up or down to scroll the webpage effortlessly.
4. **ðŸ‘ THUMBS UP** â€” Thumb upright, fist closed: Left-click target cards and buttons.
5. **âœŠ CLOSED FIST** â€” All fingers curled tight: Right-click / context menu action.
6. **âœŒ VICTORY** â€” Index + Middle extended in V-sign: Double-click action.
7. **ðŸ‘Ž THUMBS DOWN** â€” Thumb pointing down: Secondary toggle / navigation back.
8. **ðŸ¤Ÿ I LOVE YOU** â€” Thumb, Index, Pinky extended: Pause or resume tracking without stopping camera.
9. **â± DWELL CLICK** â€” Hold cursor stationary for 1.1s for automatic click with circular progress indicator.

### 3. Interactive 3D Bioluminescent Jellyfish Background
- Fullscreen WebGL / Three.js bioluminescent jellyfish swimming behind all UI panels.
- **Pulsating umbrella bell** with realistic sinusoidal vertex-wave contraction physics.
- **Flowing trailing tentacles** with multi-joint spring-lag hydrodynamics.
- **Continuous RGB color flow**: The jellyfish hue smoothly cycles across the RGB spectrum every second.
- **Flowing Ambient Lighting**: The website's background lighting, frosted glass glows, and edge highlights automatically synchronize with the jellyfish's flowing RGB colors!
- **Full 360Â° Cursor Rotation**: Click and drag anywhere on the background to inspect and spin the jellyfish in 360Â° across all angles with smooth inertia.

### 4. Micro Pet Dog AI Companion
- Tiny micro companion (approximately 10â€“20 pixels, about half cursor size).
- Follows your mouse cursor or the GestureFlow virtual hand pointer across the screen.
- Gently stops and sits down happily when reaching the cursor.
- **Click to Sleep**: Click on the pet dog to put it to sleep. It curls into a ball, stays at its current spot, and displays animated floating "Zzz" bubbles.
- **Click to Wake**: Click the sleeping dog again to wake it up with a happy alert pop and resume following your cursor!

---

## ðŸš€ How to Run

### Option 1: One-Click Launch (Windows)
Double-click `start_website.bat` in the project root. It starts a local server on port 8000 and opens `http://localhost:8000/web/index.html` in your default browser.

### Option 2: PowerShell
```powershell
.\start_website.ps1
```

### Option 3: Python Built-In Server
```bash
python -m http.server 8000
# Open http://localhost:8000/web/index.html in Chrome, Edge, Safari, or Firefox
```

---

## ðŸ“± Mobile & Tablet Support
- Tested on Safari iOS, Chrome Android, and iPadOS.
- Use the **Camera Source** selector in Settings to switch between front and rear cameras.
- Touch controls and gesture fallback modes allow complete testing even in camera-restricted environments.
