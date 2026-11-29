/**
 * GestureFlow AI — Main Application Orchestrator
 * Connects HandTracker, GestureEngine, VirtualCursor, Jellyfish3D & PetDogCompanion.
 */

document.addEventListener("DOMContentLoaded", () => {
  const audio = window.audioEngine;
  const jellyfish = new window.Jellyfish3D("jellyfish-canvas");
  window.jellyfish3d = jellyfish;

  const petDog = new window.PetDogCompanion();
  window.petDog = petDog;

  const cursor = new window.VirtualCursor();
  window.virtualCursor = cursor;

  const gestures = new window.GestureEngine();
  const tracker = new window.HandTracker();

  let isTrackingPaused = false;
  let dwellBadgeUntil = 0;

  // 1. Platform / Device Badge with clean emojis
  function detectPlatform() {
    const ua = navigator.userAgent || "";
    const isMobile = /iPhone|Android|webOS|BlackBerry|IEMobile|Opera Mini/i.test(ua);
    const isTablet = /iPad|Android/i.test(ua) && !/Mobile/i.test(ua);
    const isMac = /Macintosh|Mac OS X/i.test(ua);
    const isWin = /Windows/i.test(ua);

    let label = "🖥️ Desktop PC";
    if (isTablet) label = "📲 Tablet Device";
    else if (isMobile) label = "📱 Mobile Device";
    else if (isMac) label = "🍎 macOS";
    else if (isWin) label = "💻 Windows PC";

    const deviceEl = document.getElementById("device-type-label");
    if (deviceEl) deviceEl.textContent = label;

    const currentUrlDisplay = document.getElementById("current-url-display");
    if (currentUrlDisplay) {
      currentUrlDisplay.textContent = window.location.href;
    }
  }
  detectPlatform();

  // 2. Real-time FPS Counter
  let frameCount = 0;
  let lastTime = performance.now();
  const fpsEl = document.getElementById("fps-counter");

  function loopFPS() {
    frameCount++;
    const now = performance.now();
    if (now - lastTime >= 1000) {
      const fps = Math.max(1, Math.round((frameCount * 1000) / (now - lastTime)));
      if (fpsEl) fpsEl.textContent = fps;
      frameCount = 0;
      lastTime = now;
    }
    requestAnimationFrame(loopFPS);
  }
  requestAnimationFrame(loopFPS);

  // 3. Hand Tracking Pipeline
  tracker.onResultsCallback = (results) => {
    const hands = results.multiHandLandmarks;

    if (!hands || hands.length === 0) {
      updateGestureHUD(
        isTrackingPaused ? "TRACKING PAUSED" : "NO HAND DETECTED",
        isTrackingPaused ? "Show 🤟 to resume tracking" : "Show your hand to the camera",
        isTrackingPaused ? "⏸️" : "🖐️",
        1.0
      );
      gestures.resetDwell();
      cursor.hide();
      return;
    }

    const landmarks = hands[0];
    const handedness =
      results.multiHandedness && results.multiHandedness[0]
        ? results.multiHandedness[0].label
        : "Right";

    const evalResult = gestures.evaluate(landmarks, handedness);
    const now = performance.now();

    if (isTrackingPaused) {
      cursor.hide();
      gestures.resetDwell();
      updateGestureHUD(
        "TRACKING PAUSED",
        "Show 🤟 again or move hand away to resume",
        "⏸️",
        evalResult.pinchRatio,
        "I LOVE YOU"
      );
      return;
    }

    cursor.updateFromHand(landmarks, evalResult, tracker.isMirror, now);

    // Only allow dwell progression during steady pointing without pinch
    const canDwell = evalResult.gesture === "POINTING" && !evalResult.isPinching;
    gestures.updateDwell(cursor.x, cursor.y, now * 0.001, canDwell);

    const gestureInfo = getGestureDisplayInfo(evalResult.gesture);
    const activeChip = now < dwellBadgeUntil ? "DWELL" : evalResult.gesture;
    updateGestureHUD(evalResult.gesture, gestureInfo.desc, gestureInfo.icon, evalResult.pinchRatio, activeChip);
  };

  function getGestureDisplayInfo(gesture) {
    const map = {
      POINTING: { icon: "☝️", desc: "Aim with index tip to move cursor" },
      PINCH: { icon: "🤏", desc: "Hold to drag or tap-pinch to click" },
      "THUMBS UP": { icon: "👍", desc: "Left-click target element" },
      "CLOSED FIST": { icon: "✊", desc: "Right-click / context menu" },
      "OPEN HAND": { icon: "🖐️", desc: "Move hand up/down to scroll & glide" },
      VICTORY: { icon: "✌️", desc: "Double-click action" },
      "THUMBS DOWN": { icon: "👎", desc: "Close popup or navigate back" },
      "I LOVE YOU": { icon: "🤟", desc: "Pause / Resume tracking" },
      UNKNOWN: { icon: "✋", desc: "Form a clear gesture" },
    };
    return map[gesture] || { icon: "✋", desc: "Form a clear gesture" };
  }

  function updateGestureHUD(name, desc, icon, pinchRatio, activeChipName = name) {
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
      chip.classList.toggle("active", chip.dataset.gesture === activeChipName);
    });
  }

  // 4. Gesture Action Callbacks
  gestures.onClickAction = (type) => {
    if (isTrackingPaused) return;
    if (type === "dwell") {
      dwellBadgeUntil = performance.now() + 900;
      cursor.dispatchClick("left");
    } else {
      cursor.dispatchClick(type);
    }
    if (audio) audio.playGestureTone(type === "right" ? "rightClick" : type === "double" ? "doubleClick" : "click");
  };

  gestures.onActionGesture = (action) => {
    if (action === "TOGGLE_PAUSE") {
      isTrackingPaused = !isTrackingPaused;
      if (audio) audio.playGestureTone("pause");
    } else if (action === "BACK" && !isTrackingPaused) {
      const devicesModal = document.getElementById("devices-modal");
      const techDrawer = document.getElementById("tech-stack-drawer");
      if (devicesModal && !devicesModal.classList.contains("hidden")) {
        devicesModal.classList.add("hidden");
      } else if (techDrawer && !techDrawer.hasAttribute("hidden")) {
        techDrawer.setAttribute("hidden", "");
      } else if (window.history.length > 1) {
        window.history.back();
      } else {
        jellyfish.triggerPropulsionPulse();
      }
    }
  };

  gestures.onScrollAction = (deltaY) => {
    if (isTrackingPaused) return;
    const modalBody = document.querySelector(".modal-backdrop:not(.hidden) .modal-card");
    if (modalBody && modalBody.scrollHeight > modalBody.clientHeight) {
      modalBody.scrollBy({ top: deltaY, behavior: "auto" });
    } else if (document.documentElement.scrollHeight > window.innerHeight + 2) {
      window.scrollBy({ top: deltaY, behavior: "auto" });
    }
    jellyfish.nudgeDepth(deltaY);
  };

  gestures.onDwellProgress = (progress) => {
    cursor.updateDwellCircle(progress);
  };

  // 5. Header Controls
  const btnToggleCam = document.getElementById("btn-toggle-camera");
  const btnCamText = document.getElementById("btn-camera-text");
  const btnCamActivate = document.getElementById("btn-cam-activate");

  async function handleCamToggle() {
    const started = await tracker.toggleCamera();
    if (started) {
      if (btnCamText) btnCamText.textContent = "🛑 Stop Camera";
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

  // 6. Connect Other Devices Modal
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
    devicesModal.addEventListener("click", (e) => {
      if (e.target === devicesModal) hideModal();
    });

    if (btnCopyUrl) {
      btnCopyUrl.addEventListener("click", () => {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(window.location.href).catch(() => {});
        }
        btnCopyUrl.textContent = "Copied! ✅";
        setTimeout(() => (btnCopyUrl.textContent = "Copy"), 2000);
      });
    }
  }

  // 7. Camera Mirror, Minimize, and Clamped Dragging
  const btnCamMirror = document.getElementById("btn-cam-mirror");
  if (btnCamMirror) {
    btnCamMirror.classList.toggle("active", tracker.isMirror);
    btnCamMirror.addEventListener("click", () => {
      const mirrored = tracker.toggleMirror();
      btnCamMirror.classList.toggle("active", mirrored);
      if (audio) audio.playWaterDrop(700);
    });
  }

  const btnCamMin = document.getElementById("btn-cam-minimize");
  const camWin = document.getElementById("camera-window");
  if (btnCamMin && camWin) {
    btnCamMin.addEventListener("click", () => {
      camWin.classList.toggle("minimized");
      btnCamMin.textContent = camWin.classList.contains("minimized") ? "+" : "−";
    });
  }

  const camHandle = document.getElementById("camera-window-handle");
  if (camHandle && camWin) {
    let isDraggingWin = false;
    let offsetWinX = 0;
    let offsetWinY = 0;

    camHandle.addEventListener("mousedown", (e) => {
      if (e.target.closest("button, select")) return;
      isDraggingWin = true;
      const rect = camWin.getBoundingClientRect();
      offsetWinX = e.clientX - rect.left;
      offsetWinY = e.clientY - rect.top;
      camWin.style.bottom = "auto";
      camWin.style.right = "auto";
      camWin.style.left = `${rect.left}px`;
      camWin.style.top = `${rect.top}px`;
    });

    window.addEventListener("mousemove", (e) => {
      if (!isDraggingWin) return;
      const rect = camWin.getBoundingClientRect();
      const maxX = Math.max(12, window.innerWidth - rect.width - 12);
      const maxY = Math.max(84, window.innerHeight - rect.height - 12);
      const nextX = Math.max(12, Math.min(maxX, e.clientX - offsetWinX));
      const nextY = Math.max(84, Math.min(maxY, e.clientY - offsetWinY));
      camWin.style.left = `${nextX}px`;
      camWin.style.top = `${nextY}px`;
    });

    window.addEventListener("mouseup", () => {
      isDraggingWin = false;
    });
  }
});
