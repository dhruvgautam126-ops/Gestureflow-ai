# 🌊 GestureFlow AI — In-Browser Hand Gesture & 3D Medusae Experience

GestureFlow AI runs **100% client-side in your browser** on **Windows, macOS, iPad, iPhone, and Android** using WebAssembly and WebGL — no desktop install or backend server required. The only requirement is a **physical camera**.

- **Live Hosted Site:** <https://dhruvgautam126-ops.github.io/Gestureflow-ai/>

---

## 🌟 Key Features

### 1. Native In-Browser MediaPipe Tracking ([`js/hand-tracker.js`](js/hand-tracker.js))
- Powered by **Google MediaPipe Hands** tracking up to **2 hands** with **21 3D landmarks** per hand and cyan optical fingertip reticles.
- Automatic `loadedmetadata` resolution sync, camera mirror toggle (`🔄`), minimize/draggable webcam window, and multi-camera dropdown switcher when multiple cameras are available.

### 2. Stabilized Optical Pointer & 9 Interactions ([`js/virtual-cursor.js`](js/virtual-cursor.js), [`js/gesture-engine.js`](js/gesture-engine.js))
- Uses a hybrid index tip + PIP knuckle anchor (`0.72 * tip[8] + 0.28 * pip[6]`), radial micro-deadzone, pre-pinch jitter damping, `dt`-normalized smoothing, and pose-locking during click/scroll gestures:
  1. **☝️ Point (`POINTING`)** — Index extended (tilt-invariant): Move optical cursor & hover elements.
  2. **🤏 Pinch (`PINCH`)** — Thumb + index pinch (`ratio < 0.42`): Dispatch real DOM drag (`mousedown`/`mousemove`/`mouseup`) to spin the 3D jellyfish, drag panels, or quick tap-click buttons.
  3. **👍 Click (`THUMBS UP`)** — Thumb up, fingers curled: Left-click target element.
  4. **✊ Right (`CLOSED FIST`)** — All fingers curled: Context-menu / right-click trigger.
  5. **🖐️ Scroll (`OPEN HAND`)** — Flat palm up/down: Scroll modals/pages & gently glide 3D camera depth.
  6. **✌️ Double (`VICTORY`)** — Index + middle V-sign: Double-click trigger.
  7. **👎 Back (`THUMBS DOWN`)** — Thumb down: Close open modal/drawer, go back in history, or trigger jellyfish pulse.
  8. **🤟 Pause (`I LOVE YOU`)** — Thumb, index, pinky extended: Pause/resume cursor tracking without stopping the camera.
  9. **⏱️ Dwell (`DWELL`)** — Hold steady in `POINTING` mode for `1.1s` to auto-click using the synchronized SVG progress ring (`#cursor-dwell-fill`).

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
- Use the camera dropdown selector inside the tracker header when switching front/rear lenses.
- **Full Windows Desktop Access:** Click **🖥️ Desktop** in the header and connect to the authenticated localhost bridge (`Run_Desktop_Bridge.bat` / `python -m gestureflow_ai --bridge`) using its Session Token, or run `Run_GestureFlow_AI.bat` directly.
