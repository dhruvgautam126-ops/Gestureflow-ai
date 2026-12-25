# 🌊 GestureFlow AI — Powered by GESTRA · 3D Medusae Web Experience

**GestureFlow AI** runs **100% client-side in your browser** on **Windows, macOS, iPad, iPhone, and Android** using WebAssembly and WebGL — powered by **G.E.S.T.R.A.** (*Gesture-Enabled System for Tracking, Recognition and Automation*, **“Beyond Touch. Beyond Voice.”**). No desktop install or backend server required — the only requirement is a **physical camera**.

- **Live Hosted Site:** <https://dhruvgautam126-ops.github.io/Gestureflow-ai/>

---

## 🌟 Key Features

### 1. Native In-Browser MediaPipe Tracking ([`js/hand-tracker.js`](js/hand-tracker.js))
- Powered by **Google MediaPipe Hands** tracking up to **2 hands** with **21 3D landmarks** per hand and cyan optical fingertip reticles.
- Automatic `loadedmetadata` resolution sync, camera mirror toggle (`🔄`), minimize/draggable webcam window, and an always-visible header **External / Integrated Camera Switcher (`📷 Camera ▾`)** with live USB plug-and-play detection + device label unlock (`Scan`).

### 2. Stabilized Palm-Anchored Pointer & Unified Interactions ([`js/virtual-cursor.js`](js/virtual-cursor.js), [`js/gesture-engine.js`](js/gesture-engine.js))
- Anchors aiming on the **middle point of the palm** (`0, 5, 9, 13, 17`), locks cursor during non-pointing/transition frames, enforces anti-overlap neutral/cooldown gating (`280 ms`), and shows centered **bottom-of-screen `PICKED` / `NOW` live captions**:
  1. **☝️ Palm Aim (`POINTING`)** — Index extended: Aim cursor from palm center without fingertip drift when opening fingers to click.
  2. **👍 Tap Click (`THUMB TAP`)** — Tap thumb onto the side of the first finger: Crisp Left-click.
  3. **✌️ Right (`PEACE` V)** — Swing open index + middle fingers (V-sign): Dedicated Right-click.
  4. **🤏 Drag (`PINCH`)** — Thumb + index pinch (`ratio <= 0.40`): Dispatch real DOM drag (`mousedown`/`mousemove`/`mouseup`) to spin the 3D jellyfish or quick tap-click.
  5. **🖐️ Scroll (`OPEN HAND`)** — Flat palm up/down: Scroll modals/pages & glide 3D camera depth.
  6. **✋ Swap (`APP SWITCH`)** — Vertical sideways blade palm (4 fingers facing camera + thumb straight up) moved left/right: Pulse/glide 3D view or switch Windows apps via `Alt+Tab` when Desktop Bridge is active.
  7. **3️⃣ Middle (`THREE FINGERS`)** — Middle-click & jellyfish propulsion burst.
  8. **🤟 Double (`ROCK ON`)** — Double-click action.
  9. **🤙 Pause (`SHAKA`)** — Pause/resume cursor tracking cleanly.
  10. **👌 Mute (`OK SIGN`)** — Toggle Web Audio chimes.
  11. **🔒 Lock (`CLOSED FIST`)** — Freeze cursor safely with zero accidental clicks (`THUMBS DOWN` closes dialogs / goes back).
  12. **⏱️ Dwell (`DWELL`)** — Hold steady `1.1s` while `POINTING` for auto-click.

### 3. Lively Wallpaper *Particulate Medusae* 3D Jellyfish ([`js/jellyfish3d.js`](js/jellyfish3d.js))
- Sculpted scalloped umbrella bell rendered with a custom **WebGL Fresnel `ShaderMaterial`**.
- 4 internal bioluminescent gastric pouches, 32 meridian ribs, 4 nerve rings, and soft bokeh rim nodes.
- 8 undulating oral-arm ribbons + 40 spin-velocity-reactive tentacles with custom head-to-tail alpha fadeout.
- Continuous flowing deep-ocean RGB bioluminescence driving CSS glass glow accents and `#ambient-lighting`.
- Full 360° mouse/touch/pinch rotation with inertia and quick-click propulsion shockwaves.

### 4. Micro Pet Dog Companion & Procedural Audio ([`js/pet-dog.js`](js/pet-dog.js), [`js/audio-engine.js`](js/audio-engine.js))
- Pixel-art companion pup follows the mouse or active hand pointer and sits when idle.
- Click the pup to curl up asleep (`💤`) or wake up (`❤️`), accompanied by zero-asset Web Audio API water drops & chimes.

---

## 🚀 How to Run Locally

From the repository root:

```powershell
python -m http.server 8000
# Open http://localhost:8000/web/index.html in Chrome, Edge, or Safari
```

Or from inside `web/`:

```powershell
cd web
python -m http.server 8000
# Open http://localhost:8000/index.html
```

> Camera permissions in modern browsers require `https://` or `http://localhost` / `http://127.0.0.1`.

---

## 📱 Mobile, Tablet & Full Desktop Bridge
- Responsive phone & tablet layout with GPU-deformed bell/plankton shaders, fast `modelComplexity: 0` WASM tracking, `touch-action: none` 360° swipe canvas, and a compact **`28×28px` touch & hand pointer**.
- Use the header **`📷 Default Camera ▾`** switcher pill (or the dropdown inside the tracker card) to switch integrated, external USB, or phone front/rear lenses anytime.
- **Full Windows Desktop Access (100% Offline):** Click **🖥️ Desktop** in the header and connect to the authenticated localhost bridge (`Run_Desktop_Bridge.bat` / `python -m gestureflow_ai --bridge`) using its Session Token, or run `Run_GestureFlow_AI.bat` directly for zero-internet CPU hand gestures + offline voice wake (`"GestureFlow arise"` / `"GestureFlow close"`) + System Tray mode.
