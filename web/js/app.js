/**
 * GestureFlow AI â€” Main Application Orchestrator
 * Clean, Optimized, Pure-Browser Hand Gesture Experience.
 */

document.addEventListener("DOMContentLoaded", () => {
  // 1. Initialize Subsystems
  const audio = window.audioEngine;
  const jellyfish = new window.Jellyfish3D("jellyfish-canvas");
  const petDog = new window.PetDogCompanion();
  window.petDog = petDog;

  const cursor = new window.VirtualCursor();
  window.virtualCursor = cursor;

  const gestures = new window.GestureEngine();
  const tracker = new window.HandTracker();

  // 2. Platform / Device Detection (Mobile, Tablet, PC, Mac)
  function detectPlatform() {
    const ua = navigator.userAgent || "";
    const isMobile = /iPhone|Android|webOS|BlackBerry|IEMobile|Opera Mini/i.test(ua);
    const isTablet = /iPad|Android/i.test(ua) && !/Mobile/i.test(ua);
    const isMac = /Macintosh|Mac OS X/i.test(ua);
    const isWin = /Windows/i.test(ua);

    let label = "Desktop PC";
    if (isTablet) label = "Tablet Device";
    else if (isMobile) label = "Mobile Device";
    else if (isMac) label = "macOS";
    else if (isWin) label = "Windows PC";

    const deviceEl = document.getElementById("device-type-label");
    if (deviceEl) deviceEl.textContent = label;

    // Display current URL in the Other Devices modal
    const currentUrlDisplay = document.getElementById("current-url-display");
    if (currentUrlDisplay) {
      currentUrlDisplay.textContent = window.location.href;
    }
  }
  detectPlatform();

  // 3. High-Performance Real-Time FPS Counter
  let frameCount = 0;
  let lastTime = performance.now();
  const fpsEl = document.getElementById("fps-counter");

  function loopFPS() {
    frameCount++;
    const now = performance.now();
    if (now - lastTime >= 1000) {
      const fps = Math.round((frameCount * 1000) / (now - lastTime));
      if (fpsEl) fpsEl.textContent = fps;
      frameCount = 0;
      lastTime = now;
    }
    requestAnimationFrame(loopFPS);
  }
  requestAnimationFrame(loopFPS);

  // 4. Connect MediaPipe Hand Tracker -> Gesture Engine & Virtual Cursor
  tracker.onResultsCallback = (results) => {
    const hands = results.multiHandLandmarks;

    if (!hands || hands.length === 0) {
      updateGestureHUD("NO HAND DETECTED", "Show your hand to camera", "âœ‹", 1.0);
      cursor.hide();
      return;
    }

    const landmarks = hands[0];
    const handedness =
      results.multiHandedness && results.multiHandedness[0]
        ? results.multiHandedness[0].label
        : "Right";

    // A. Evaluate Gestures (Pointing, Pinch, Thumbs Up, Fist, Open Hand, Victory, etc.)
    const evalResult = gestures.evaluate(landmarks, handedness);

    // B. Move Virtual Liquid Cursor from Index Fingertip [8]
    const indexTip = landmarks[8];
    cursor.setHandTarget(indexTip.x, indexTip.y);
    cursor.setGestureState(evalResult.gesture, evalResult.isPinching, evalResult.pinchRatio);

    // C. Dwell Click Processing
    gestures.updateDwell(cursor.x, cursor.y, performance.now() * 0.001);

    // D. Update Floating Gesture Status HUD
    const gestureInfo = getGestureDisplayInfo(evalResult.gesture);
    updateGestureHUD(evalResult.gesture, gestureInfo.desc, gestureInfo.icon, evalResult.pinchRatio);
  };

  function getGestureDisplayInfo(gesture) {
    const map = {
      POINTING: { icon: "â˜", desc: "Aim with index tip to move cursor" },
      PINCH: { icon: "ðŸ¤", desc: "Hold to drag / interact" },
      "THUMBS UP": { icon: "ðŸ‘", desc: "Left-click target element" },
      "CLOSED FIST": { icon: "âœŠ", desc: "Right-click / context menu" },
      "OPEN HAND": { icon: "ðŸ–", desc: "Move hand up/down to scroll" },
      VICTORY: { icon: "âœŒ", desc: "Double-click action" },
      "THUMBS DOWN": { icon: "ðŸ‘Ž", desc: "Toggle navigation back" },
      "I LOVE YOU": { icon: "ðŸ¤Ÿ", desc: "Pause / Resume tracking" },
      UNKNOWN: { icon: "âœ‹", desc: "Form a clear gesture" },
    };
    return map[gesture] || { icon: "âœ‹", desc: "Form a gesture" };
  }

  function updateGestureHUD(name, desc, icon, pinchRatio) {
    const nameEl = document.getElementById("gesture-name");
    const descEl = document.getElementById("gesture-action");
    const orbEl = document.getElementById("gesture-orb");
    const pinchValEl = document.getElementById("pinch-value");
    const pinchFillEl = document.getElementById("pinch-fill");

    if (nameEl) nameEl.textContent = name;
    if (descEl) descEl.textContent = desc;
    if (orbEl) orbEl.textContent = icon;

    if (pinchValEl) pinchValEl.textContent = pinchRatio.toFixed(2);
    if (pinchFillEl) {
      const fillPct = Math.max(0, Math.min(100, (1.0 - Math.min(1.0, pinchRatio)) * 100));
      pinchFillEl.style.width = `${fillPct}%`;
    }

    document.querySelectorAll(".chip").forEach((chip) => {
      if (chip.dataset.gesture === name) chip.classList.add("active");
      else chip.classList.remove("active");
    });
  }

  // 5. Gesture Action Callbacks
  gestures.onClickAction = (type) => {
    cursor.dispatchClick(type);
  };

  gestures.onScrollAction = (deltaY) => {
    window.scrollBy({ top: deltaY, behavior: "auto" });
  };

  gestures.onDwellProgress = (progress) => {
    cursor.updateDwellCircle(progress);
  };

  // 6. Header Buttons
  const btnToggleCam = document.getElementById("btn-toggle-camera");
  const btnCamText = document.getElementById("btn-camera-text");
  const btnCamActivate = document.getElementById("btn-cam-activate");

  async function handleCamToggle() {
    const started = await tracker.toggleCamera();
    if (started) {
      if (btnCamText) btnCamText.textContent = "Stop Camera";
      if (btnToggleCam) btnToggleCam.classList.add("btn-danger");
      cursor.show();
      if (audio) audio.playWaterDrop(520);
    } else {
      if (btnCamText) btnCamText.textContent = "Start Camera";
      if (btnToggleCam) btnToggleCam.classList.remove("btn-danger");
      cursor.hide();
    }
  }

  if (btnToggleCam) btnToggleCam.addEventListener("click", handleCamToggle);
  if (btnCamActivate) btnCamActivate.addEventListener("click", handleCamToggle);

  // Sound Toggle
  const btnToggleAudio = document.getElementById("btn-toggle-audio");
  const iconSoundOn = document.getElementById("icon-sound-on");
  const iconSoundOff = document.getElementById("icon-sound-off");
  if (btnToggleAudio) {
    btnToggleAudio.addEventListener("click", () => {
      const isMuted = audio.toggleMute();
      if (isMuted) {
        iconSoundOn.classList.add("hidden");
        iconSoundOff.classList.remove("hidden");
      } else {
        iconSoundOn.classList.remove("hidden");
        iconSoundOff.classList.add("hidden");
        audio.playWaterDrop(620);
      }
    });
  }

  // Fullscreen Toggle
  const btnFullscreen = document.getElementById("btn-fullscreen");
  if (btnFullscreen) {
    btnFullscreen.addEventListener("click", () => {
      if (!document.fullscreenElement) {
        document.documentElement.requestFullscreen().catch(() => {});
      } else {
        document.exitFullscreen().catch(() => {});
      }
    });
  }

  // Connect Other Devices Modal
  const btnDevices = document.getElementById("btn-devices-modal");
  const devicesModal = document.getElementById("devices-modal");
  const btnCloseDevices = document.getElementById("btn-close-devices");
  const btnDevicesDone = document.getElementById("btn-devices-done");
  const btnCopyUrl = document.getElementById("btn-copy-url");

  if (btnDevices && devicesModal) {
    const showModal = () => {
      devicesModal.classList.remove("hidden");
      if (audio) audio.playWaterDrop(580);
    };
    const hideModal = () => devicesModal.classList.add("hidden");

    btnDevices.addEventListener("click", showModal);
    if (btnCloseDevices) btnCloseDevices.addEventListener("click", hideModal);
    if (btnDevicesDone) btnDevicesDone.addEventListener("click", hideModal);

    if (btnCopyUrl) {
      btnCopyUrl.addEventListener("click", () => {
        navigator.clipboard.writeText(window.location.href);
        btnCopyUrl.textContent = "Copied! âœ“";
        setTimeout(() => (btnCopyUrl.textContent = "Copy"), 2000);
      });
    }
  }

  // Camera Mirror and Minimize
  const btnCamMirror = document.getElementById("btn-cam-mirror");
  if (btnCamMirror) {
    btnCamMirror.addEventListener("click", () => {
      tracker.toggleMirror();
      if (audio) audio.playWaterDrop(700);
    });
  }

  const btnCamMin = document.getElementById("btn-cam-minimize");
  const camWin = document.getElementById("camera-window");
  if (btnCamMin && camWin) {
    btnCamMin.addEventListener("click", () => {
      camWin.classList.toggle("minimized");
      btnCamMin.textContent = camWin.classList.contains("minimized") ? "+" : "âˆ’";
    });
  }

  // Draggable Floating Camera Window
  const camHandle = document.getElementById("camera-window-handle");
  if (camHandle && camWin) {
    let isDraggingWin = false;
    let offsetWinX = 0;
    let offsetWinY = 0;

    camHandle.addEventListener("mousedown", (e) => {
      isDraggingWin = true;
      const rect = camWin.getBoundingClientRect();
      offsetWinX = e.clientX - rect.left;
      offsetWinY = e.clientY - rect.top;
      camWin.style.bottom = "auto";
      camWin.style.right = "auto";
    });

    window.addEventListener("mousemove", (e) => {
      if (!isDraggingWin) return;
      camWin.style.left = `${e.clientX - offsetWinX}px`;
      camWin.style.top = `${e.clientY - offsetWinY}px`;
    });

    window.addEventListener("mouseup", () => {
      isDraggingWin = false;
    });
  }
});
