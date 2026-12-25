/**
 * GestureFlow AI — Main Application Orchestrator
 * Optimized for smooth desktop + phone performance & optional Localhost Desktop Bridge.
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
  const bridge = window.DesktopBridgeClient ? new window.DesktopBridgeClient() : null;
  window.desktopBridge = bridge;

  let isTrackingPaused = false;
  let isAiEnabled = true;
  let isMouseEnabled = true;
  let dwellBadgeUntil = 0;
  let lastHudKey = "";
  let lastPinchDisplayed = "";
  let pickedGestureState = { gesture: "", action: "", until: 0 };
  let lastCaptionKey = "";

  // 1. Platform / Device Badge
  function detectPlatform() {
    const ua = navigator.userAgent || "";
    const isTablet = /iPad|Android/i.test(ua) && !/Mobile/i.test(ua);
    const isMobile = /iPhone|Android|webOS|BlackBerry|IEMobile|Opera Mini/i.test(ua) && !isTablet;
    const isMac = /Macintosh|Mac OS X/i.test(ua);
    const isWin = /Windows/i.test(ua);

    let label = "Desktop PC";
    if (isTablet) label = "Tablet";
    else if (isMobile) label = "Mobile";
    else if (isMac) label = "macOS";
    else if (isWin) label = "Windows PC";

    const deviceEl = document.getElementById("device-type-label");
    if (deviceEl) deviceEl.textContent = label;

    const currentUrlDisplay = document.getElementById("current-url-display");
    if (currentUrlDisplay) {
      currentUrlDisplay.textContent = window.location.href;
    }
  }
  detectPlatform();

  // 2. Lightweight Real-Time FPS Counter + Target FPS Toggle
  let frameCount = 0;
  let lastTime = performance.now();
  const fpsEl = document.getElementById("fps-counter");
  const fpsPill = document.getElementById("fps-pill");
  const fpsCapTag = document.getElementById("fps-cap-tag");
  const settingsFpsTag = document.getElementById("settings-fps-tag");
  const btnDockStartAll = document.getElementById("btn-dock-start-all");
  const btnDockCam = document.getElementById("btn-dock-cam");
  const btnDockAi = document.getElementById("btn-dock-ai");
  const btnDockMouse = document.getElementById("btn-dock-mouse");
  const btnDockFps = document.getElementById("btn-dock-fps");
  const btnDockWispr = document.getElementById("btn-dock-wispr");
  const btnDockSettings = document.getElementById("btn-dock-settings");

  function syncFpsCapUI() {
    const label = tracker.targetFps > 0 ? `${tracker.targetFps}Hz` : "Max";
    if (fpsCapTag) fpsCapTag.textContent = label;
    if (settingsFpsTag) settingsFpsTag.textContent = label;
    if (btnDockFps) {
      btnDockFps.textContent = tracker.targetFps > 0 ? `${tracker.targetFps} FPS` : "Max FPS";
    }
  }
  function cycleFpsCap() {
    const order = [30, 60, 15];
    const next = order[(order.indexOf(tracker.targetFps) + 1) % order.length];
    tracker.setTargetFps(next);
    syncFpsCapUI();
    updateBottomCaption("FPS", `Target FPS: ${next}`, true);
  }
  syncFpsCapUI();
  if (fpsPill) {
    fpsPill.addEventListener("click", cycleFpsCap);
  }

  function loopFPS() {
    if (!document.hidden) {
      frameCount++;
      const now = performance.now();
      if (now - lastTime >= 1000) {
        const fps = Math.max(1, Math.round((frameCount * 1000) / (now - lastTime)));
        if (fpsEl) fpsEl.textContent = fps;
        frameCount = 0;
        lastTime = now;
      }
    }
    requestAnimationFrame(loopFPS);
  }
  requestAnimationFrame(loopFPS);

  // 3. Hand Tracking Pipeline
  tracker.onResultsCallback = (results) => {
    const hands = results.multiHandLandmarks;
    const worldHands = results.multiHandWorldLandmarks;

    if (!hands || hands.length === 0) {
      updateGestureHUD(
        isTrackingPaused ? "Tracking paused" : "No hand detected",
        isTrackingPaused ? "Show Shaka to resume tracking" : "Show your hand to the camera",
        "",
        1.0
      );
      updateBottomCaption("GESTRA", "Ready — show one hand clearly", false);
      gestures.resetDwell();
      cursor.hide();
      if (bridge && bridge.connected) bridge.notifyNoHand();
      return;
    }

    const landmarks = hands[0];
    const worldLandmarks = worldHands && worldHands[0] ? worldHands[0] : null;
    const handedness =
      results.multiHandedness && results.multiHandedness[0]
        ? results.multiHandedness[0].label
        : "Right";

    if (!isAiEnabled) {
      cursor.hide();
      gestures.resetDwell();
      if (bridge && bridge.connected) bridge.notifyNoHand();
      updateGestureHUD(
        "AI OFF",
        "Say 'switch on the ai' to resume detection",
        "🛑",
        1.0,
        "UNKNOWN"
      );
      updateBottomCaption("AI OFF", "Say 'switch on the ai' to resume", true);
      return;
    }

    const evalResult = gestures.evaluate(landmarks, worldLandmarks, tracker.isMirror, handedness);
    const now = performance.now();

    if (isTrackingPaused) {
      cursor.hide();
      gestures.resetDwell();
      if (bridge && bridge.connected) bridge.notifyNoHand();
      updateGestureHUD(
        "TRACKING PAUSED",
        "Show 🤙 Shaka again to resume",
        "⏸️",
        evalResult.pinchRatio,
        "SHAKA"
      );
      updateBottomCaption("PAUSED", "Show Shaka 🤙 to resume", true);
      return;
    }

    if (isMouseEnabled) {
      cursor.updateFromHand(landmarks, evalResult, tracker.isMirror, now);
    } else {
      cursor.hide();
    }

    // Forward landmarks to local Desktop Bridge if user connected it
    if (bridge && bridge.connected && isMouseEnabled) {
      bridge.sendLandmarks(landmarks, worldLandmarks, evalResult.gesture, handedness, tracker.isMirror);
    }

    const canDwell = isMouseEnabled && evalResult.gesture === "POINTING" && !evalResult.isPinching;
    gestures.updateDwell(cursor.x, cursor.y, now * 0.001, canDwell);

    const gestureInfo = getGestureDisplayInfo(evalResult.gesture);
    const activeChip = now < dwellBadgeUntil ? "DWELL" : evalResult.gesture;
    updateGestureHUD(evalResult.gesture, gestureInfo.desc, gestureInfo.icon, evalResult.pinchRatio, activeChip);
    updateBottomCaption(evalResult.gesture, gestureInfo.desc, true);
  };

  function getGestureDisplayInfo(gesture) {
    const map = {
      POINTING: { icon: "☝️", desc: "Palm-centered aim · Keep target locked when clicking" },
      "THUMB TAP": { icon: "👍", desc: "Thumb tapped 1st finger · Left click" },
      PINCH: { icon: "🤏", desc: "Hold & move to drag · Tip-tap for click" },
      PEACE: { icon: "✌️", desc: "Victory V (2 fingers open) · Right click" },
      "OPEN HAND": { icon: "🖐️", desc: "Move palm up/down to scroll & glide" },
      "APP SWITCH": { icon: "✋", desc: "Vertical blade palm · Swipe L/R to switch views/apps" },
      "THREE FINGERS": { icon: "3️⃣", desc: "Middle click / propulsion burst" },
      "ROCK ON": { icon: "🤟", desc: "Double click action" },
      SHAKA: { icon: "🤙", desc: "Pause / Resume tracking" },
      "OK SIGN": { icon: "👌", desc: "Mute / Unmute chimes" },
      "THUMBS UP": { icon: "👍", desc: "Left-click target element (alt)" },
      "CLOSED FIST": { icon: "🔒", desc: "Cursor locked safely · Extend index to aim" },
      UNKNOWN: { icon: "✋", desc: "Form a clear gesture" },
    };
    return map[gesture] || { icon: "✋", desc: "Form a gesture" };
  }

  function updateBottomCaption(liveGesture, liveAction, cameraRunning) {
    const el = document.getElementById("bottom-gesture-caption");
    const dotEl = document.getElementById("bottom-caption-dot");
    const priEl = document.getElementById("bottom-caption-primary");
    const secEl = document.getElementById("bottom-caption-secondary");
    if (!el || !priEl || !secEl) return;

    if (!cameraRunning) {
      el.classList.add("hidden");
      return;
    }
    el.classList.remove("hidden");

    const now = performance.now();
    const isPickedFresh = pickedGestureState.gesture && now < pickedGestureState.until;
    el.classList.toggle("is-picked", Boolean(isPickedFresh));

    let primary = "";
    let secondary = "";
    if (isPickedFresh) {
      primary = `PICKED: ${pickedGestureState.gesture} · ${pickedGestureState.action}`;
      secondary = liveGesture && liveGesture !== "UNKNOWN" ? `Now: ${liveGesture} (${liveAction})` : "Ready for next gesture";
    } else if (liveGesture && liveGesture !== "UNKNOWN") {
      primary = `NOW: ${liveGesture} · ${liveAction}`;
      secondary = pickedGestureState.gesture ? `Last picked: ${pickedGestureState.gesture} (${pickedGestureState.action})` : "Unified palm-anchored gestures active";
    } else {
      primary = "GESTRA · READY · Show hand cleanly";
      secondary = pickedGestureState.gesture ? `Last picked: ${pickedGestureState.gesture} (${pickedGestureState.action})` : "Captions update live below";
    }

    const key = `${isPickedFresh}|${primary}|${secondary}`;
    if (key === lastCaptionKey) return;
    lastCaptionKey = key;

    if (dotEl) {
      dotEl.style.background = isPickedFresh ? "#34d399" : liveGesture === "APP SWITCH" ? "#22d3ee" : "#38bdf8";
    }
    priEl.textContent = primary;
    secEl.textContent = secondary;
    const miniCapEl = document.getElementById("mini-caption-strip");
    if (miniCapEl) {
      miniCapEl.textContent = primary;
      miniCapEl.style.color = isPickedFresh ? "#34d399" : "#38bdf8";
    }
  }

  function updateGestureHUD(name, desc, icon, pinchRatio, activeChipName = name) {
    const pinchStr = pinchRatio.toFixed(2);
    if (pinchStr !== lastPinchDisplayed) {
      lastPinchDisplayed = pinchStr;
      const pinchValEl = document.getElementById("pinch-value");
      const pinchFillEl = document.getElementById("pinch-fill");
      if (pinchValEl) pinchValEl.textContent = pinchStr;
      if (pinchFillEl) {
        const fillPct = Math.max(0, Math.min(100, (1.0 - Math.min(1.0, pinchRatio)) * 100));
        pinchFillEl.style.width = `${fillPct.toFixed(0)}%`;
      }
    }

    const hudKey = `${name}|${desc}|${icon}|${activeChipName}`;
    if (hudKey === lastHudKey) return;
    lastHudKey = hudKey;

    const nameEl = document.getElementById("gesture-name");
    const descEl = document.getElementById("gesture-action");
    const orbEl = document.getElementById("gesture-orb");

    if (nameEl) nameEl.textContent = name;
    if (descEl) descEl.textContent = desc;
    if (orbEl) orbEl.textContent = icon;

    document.querySelectorAll(".chip").forEach((chip) => {
      chip.classList.toggle("active", chip.dataset.gesture === activeChipName);
    });
  }

  // 4. Gesture Action Callbacks (paused automatically when Desktop Bridge is driving OS cursor)
  gestures.onPickedGesture = (gesture, actionText) => {
    pickedGestureState = { gesture, action: actionText, until: performance.now() + 1250 };
  };

  gestures.onClickAction = (type) => {
    if (!isAiEnabled || !isMouseEnabled || isTrackingPaused || (bridge && bridge.connected)) return;
    if (type === "dwell") {
      dwellBadgeUntil = performance.now() + 900;
      cursor.dispatchClick("left");
    } else if (type === "middle") {
      cursor.dispatchClick("middle");
      jellyfish.triggerPropulsionPulse();
    } else {
      cursor.dispatchClick(type);
    }
    if (audio) audio.playGestureTone(type === "right" ? "rightClick" : type === "double" ? "doubleClick" : "click");
  };

  gestures.onActionGesture = (action) => {
    if (action === "TOGGLE_PAUSE") {
      isTrackingPaused = !isTrackingPaused;
      if (audio) audio.playGestureTone("pause");
    } else if (action === "TOGGLE_MUTE") {
      const btnMute = document.getElementById("btn-toggle-audio");
      if (btnMute) btnMute.click();
    } else if (action === "BACK" && !isTrackingPaused && !(bridge && bridge.connected)) {
      const devicesModal = document.getElementById("devices-modal");
      const desktopModal = document.getElementById("desktop-modal");
      const techDrawer = document.getElementById("tech-stack-drawer");
      if (desktopModal && !desktopModal.classList.contains("hidden")) {
        desktopModal.classList.add("hidden");
      } else if (devicesModal && !devicesModal.classList.contains("hidden")) {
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

  gestures.onAppSwitchAction = (forward) => {
    if (isTrackingPaused || (bridge && bridge.connected)) return;
    // In standalone web mode, cycle tech drawer / camera window / 3D jellyfish impulse cleanly
    jellyfish.triggerPropulsionPulse();
    if (typeof jellyfish.nudgeDepth === "function") {
      jellyfish.nudgeDepth(forward ? -48 : 48);
    }
    if (audio) audio.playWaterDrop(forward ? 660 : 520);
  };

  gestures.onScrollAction = (deltaY) => {
    if (isTrackingPaused || (bridge && bridge.connected)) return;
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
  const btnStartAll = document.getElementById("btn-start-all");
  const btnStartAllText = document.getElementById("btn-start-all-text");

  function syncStartAllButton() {
    const allRunning = Boolean(tracker.isActive && isAiEnabled && isMouseEnabled);
    if (btnStartAllText) btnStartAllText.textContent = allRunning ? "Stop All" : "Start All";
    if (btnStartAll) btnStartAll.classList.toggle("btn-danger", allRunning);
    if (btnDockStartAll) {
      btnDockStartAll.textContent = allRunning ? "Stop All" : "Start All";
      btnDockStartAll.classList.toggle("danger", allRunning);
      btnDockStartAll.classList.toggle("primary", !allRunning);
    }
    if (btnDockCam) {
      btnDockCam.textContent = tracker.isActive ? "Cam ON" : "Cam OFF";
      btnDockCam.classList.toggle("active", Boolean(tracker.isActive));
    }
    if (btnDockAi) {
      btnDockAi.textContent = isAiEnabled ? "AI ON" : "AI OFF";
      btnDockAi.classList.toggle("active", Boolean(isAiEnabled));
    }
    if (btnDockMouse) {
      btnDockMouse.textContent = isMouseEnabled ? "Mouse ON" : "Mouse OFF";
      btnDockMouse.classList.toggle("active", Boolean(isMouseEnabled));
    }
    if (btnDockFps) {
      const cap = typeof tracker?.targetFps === "number" ? tracker.targetFps : 30;
      btnDockFps.textContent = `${cap} FPS`;
    }
  }

  function syncCamToggleUI(started) {
    if (jellyfish && typeof jellyfish.setCameraActive === "function") {
      jellyfish.setCameraActive(Boolean(started));
    }
    if (started) {
      if (btnCamText) btnCamText.innerHTML = '<span class="hide-xs">Stop Camera</span><span class="show-xs-inline">Stop</span>';
      if (btnToggleCam) btnToggleCam.classList.add("btn-danger");
      cursor.show();
      if (audio) audio.playWaterDrop(520);
    } else {
      if (btnCamText) btnCamText.innerHTML = '<span class="hide-xs">Start </span>Camera';
      if (btnToggleCam) btnToggleCam.classList.remove("btn-danger");
      updateBottomCaption("OFF", "", false);
      cursor.hide();
      if (bridge && bridge.connected) bridge.notifyNoHand();
    }
    syncStartAllButton();
  }

  async function handleCamToggle() {
    const started = await tracker.toggleCamera();
    syncCamToggleUI(started);
  }

  async function handleStartAllToggle() {
    const allRunning = Boolean(tracker.isActive && isAiEnabled && isMouseEnabled);
    const elAi = document.getElementById("setting-ai-enabled");
    const elMouse = document.getElementById("setting-mouse-enabled");
    if (allRunning) {
      isAiEnabled = false;
      isMouseEnabled = false;
      if (elAi) elAi.checked = false;
      if (elMouse) elMouse.checked = false;
      cursor.setEnabled(false);
      if (tracker.isActive) {
        tracker.stopCamera();
      }
      syncCamToggleUI(false);
    } else {
      isAiEnabled = true;
      isMouseEnabled = true;
      if (elAi) elAi.checked = true;
      if (elMouse) elMouse.checked = true;
      cursor.setEnabled(true);
      const started = tracker.isActive ? true : await tracker.startCamera();
      syncCamToggleUI(started);
    }
  }

  if (btnToggleCam) btnToggleCam.addEventListener("click", handleCamToggle);
  if (btnCamActivate) btnCamActivate.addEventListener("click", handleCamToggle);
  if (btnStartAll) btnStartAll.addEventListener("click", handleStartAllToggle);
  if (btnDockStartAll) btnDockStartAll.addEventListener("click", handleStartAllToggle);
  if (btnDockCam) btnDockCam.addEventListener("click", handleCamToggle);
  if (btnDockAi) {
    btnDockAi.addEventListener("click", () => {
      isAiEnabled = !isAiEnabled;
      const elAi = document.getElementById("setting-ai-enabled");
      if (elAi) elAi.checked = isAiEnabled;
      syncStartAllButton();
      updateBottomCaption("AI", isAiEnabled ? "AI detection ON" : "AI detection OFF", true);
    });
  }
  if (btnDockMouse) {
    btnDockMouse.addEventListener("click", () => {
      isMouseEnabled = !isMouseEnabled;
      cursor.setEnabled(isMouseEnabled);
      const elMouse = document.getElementById("setting-mouse-enabled");
      if (elMouse) elMouse.checked = isMouseEnabled;
      syncStartAllButton();
      updateBottomCaption("MOUSE", isMouseEnabled ? "Virtual mouse arrow ON" : "Virtual mouse arrow OFF", true);
    });
  }
  if (btnDockFps) {
    btnDockFps.addEventListener("click", () => {
      const fpsTrigger = document.getElementById("fps-pill") || document.getElementById("btn-settings-fps");
      if (fpsTrigger) fpsTrigger.click();
      syncStartAllButton();
    });
  }
  if (btnDockWispr) {
    btnDockWispr.addEventListener("click", () => {
      if (window.gestureFlowVoice) {
        if (window.gestureFlowVoice.wisprOpen) window.gestureFlowVoice.closeWispr(true);
        else window.gestureFlowVoice.openWispr();
      }
    });
  }
  if (btnDockSettings) {
    btnDockSettings.addEventListener("click", () => {
      const btnSettings = document.getElementById("btn-devices-modal");
      if (btnSettings) btnSettings.click();
    });
  }
  syncStartAllButton();

  const btnToggleAudio = document.getElementById("btn-toggle-audio");
  const iconSoundOn = document.getElementById("icon-sound-on");
  const iconSoundOff = document.getElementById("icon-sound-off");
  if (btnToggleAudio) {
    btnToggleAudio.addEventListener("click", () => {
      const isMuted = audio.toggleMute();
      if (iconSoundOn) iconSoundOn.classList.toggle("hidden", isMuted);
      if (iconSoundOff) iconSoundOff.classList.toggle("hidden", !isMuted);
      if (!isMuted) audio.playWaterDrop(620);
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

  // 6. Modals (Other Devices + Full Desktop Access Bridge)
  function wireModal(triggerId, modalId, closeIds = []) {
    const trigger = document.getElementById(triggerId);
    const modal = document.getElementById(modalId);
    if (!trigger || !modal) return null;
    const show = () => {
      modal.classList.remove("hidden");
      if (audio) audio.playWaterDrop(580);
    };
    const hide = () => modal.classList.add("hidden");
    trigger.addEventListener("click", show);
    closeIds.forEach((cid) => {
      const el = document.getElementById(cid);
      if (el) el.addEventListener("click", hide);
    });
    modal.addEventListener("click", (e) => {
      if (e.target === modal) hide();
    });
    return { show, hide, modal, trigger };
  }

  const devicesModalCtrl = wireModal("btn-devices-modal", "devices-modal", ["btn-close-devices", "btn-devices-done"]);
  const featuresModalCtrl = wireModal("btn-features-modal", "features-modal", ["btn-close-features", "btn-features-done"]);
  const desktopModalCtrl = wireModal("btn-desktop-modal", "desktop-modal", ["btn-close-desktop", "btn-desktop-done"]);

  // Auto-run non-intrusive Find scan on launch (matches Desktop startup Find scan)
  setTimeout(() => {
    tracker.populateCameraDevices(false).catch(() => {});
  }, 260);

  // Header Camera Switcher Pill + Menu (supports external / USB webcams)
  const btnSwitchCam = document.getElementById("btn-switch-camera");
  const camMenu = document.getElementById("cam-switcher-menu");
  const camNameEl = document.getElementById("cam-switcher-name");

  function syncCameraButtonUI(cameras, selectedId) {
    if (camNameEl) {
      const chosen = (cameras || []).find((c) => c.deviceId === selectedId);
      camNameEl.textContent = chosen
        ? chosen.label
        : (cameras && cameras.length ? cameras[0].label : "Default Camera");
    }
    if (!camMenu) return;
    camMenu.innerHTML = "";
    const list = cameras && cameras.length
      ? cameras
      : [{ deviceId: "", label: "Default Camera" }];
    list.forEach((cam) => {
      const item = document.createElement("button");
      item.type = "button";
      const isSelected = (selectedId || "") === (cam.deviceId || "");
      item.className = `cam-switcher-item${isSelected ? " active" : ""}`;
      const labelSpan = document.createElement("span");
      labelSpan.textContent = cam.label;
      const checkSpan = document.createElement("span");
      checkSpan.textContent = isSelected ? "✓" : "";
      item.appendChild(labelSpan);
      item.appendChild(checkSpan);
      item.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        camMenu.classList.add("hidden");
        if (btnSwitchCam) btnSwitchCam.setAttribute("aria-expanded", "false");
        const started = await tracker.selectCamera(cam.deviceId, true);
        syncCamToggleUI(started);
        if (audio) audio.playWaterDrop(640);
      });
      camMenu.appendChild(item);
    });

    const scanItem = document.createElement("button");
    scanItem.type = "button";
    scanItem.className = "cam-switcher-item refresh";
    scanItem.textContent = "Scan / Unlock Camera Names";
    scanItem.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      await tracker.populateCameraDevices(true);
    });
    camMenu.appendChild(scanItem);
  }

  tracker.onDevicesUpdated = (cameras, selectedId) => {
    syncCameraButtonUI(cameras, selectedId);
  };
  syncCameraButtonUI(tracker.cameras, tracker.selectedDeviceId);

  if (btnSwitchCam && camMenu) {
    btnSwitchCam.addEventListener("click", async (e) => {
      e.stopPropagation();
      const willOpen = camMenu.classList.contains("hidden");
      if (willOpen) {
        await tracker.populateCameraDevices(false);
        camMenu.classList.remove("hidden");
        btnSwitchCam.setAttribute("aria-expanded", "true");
      } else {
        camMenu.classList.add("hidden");
        btnSwitchCam.setAttribute("aria-expanded", "false");
      }
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest("#cam-switcher-wrap")) {
        camMenu.classList.add("hidden");
        btnSwitchCam.setAttribute("aria-expanded", "false");
      }
    });
  }

  const btnCopyUrl = document.getElementById("btn-copy-url");
  if (btnCopyUrl) {
    btnCopyUrl.addEventListener("click", () => {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(window.location.href).catch(() => {});
      }
      btnCopyUrl.textContent = "Copied";
      setTimeout(() => (btnCopyUrl.textContent = "Copy"), 2000);
    });
  }

  // Mobile PWA Service Worker, Install Prompt, Background Mode & Touchpad Backend Wiring
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }

  let deferredInstallPrompt = null;
  const btnInstallPwa = document.getElementById("btn-install-pwa");
  window.addEventListener("beforeinstallprompt", (ev) => {
    ev.preventDefault();
    deferredInstallPrompt = ev;
    if (btnInstallPwa) btnInstallPwa.textContent = "Install App Now";
  });
  if (btnInstallPwa) {
    btnInstallPwa.addEventListener("click", async () => {
      if (deferredInstallPrompt) {
        deferredInstallPrompt.prompt();
        await deferredInstallPrompt.userChoice.catch(() => {});
        deferredInstallPrompt = null;
      } else {
        btnInstallPwa.textContent = "Use Browser Menu → Install / Add Home";
        setTimeout(() => (btnInstallPwa.textContent = "Install App"), 2800);
      }
    });
  }

  const chkAllowBg = document.getElementById("setting-allow-bg");
  const btnRunBg = document.getElementById("btn-run-background");
  const bgStatusEl = document.getElementById("bg-service-status");
  let bgRunning = false;
  let bgWakeLock = null;
  let bgHeartbeatTimer = null;
  let resumeCameraOnVisible = false;

  // Hard security guard: stop camera tracks automatically when hidden/backgrounded
  // so no background tab or webview session can silently keep the camera sensor active.
  function lockCameraForBackground() {
    if (tracker && tracker.isActive) {
      resumeCameraOnVisible = true;
      tracker.stopCamera();
      syncCamToggleUI(false);
    }
  }
  window.gestureFlowPauseCameraBackground = lockCameraForBackground;
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      lockCameraForBackground();
    } else if (resumeCameraOnVisible) {
      resumeCameraOnVisible = false;
      tracker.startCamera().then((started) => syncCamToggleUI(started)).catch(() => {});
    }
  });
  window.addEventListener("pagehide", lockCameraForBackground);

  function syncBackgroundUI() {
    const allowed = Boolean(chkAllowBg && chkAllowBg.checked);
    try {
      localStorage.setItem("gestureflow_bg_allowed", allowed ? "1" : "0");
    } catch (_) {}
    if (!allowed && bgRunning) {
      stopBackgroundService();
    }
    if (btnRunBg) {
      btnRunBg.disabled = !allowed;
      btnRunBg.textContent = bgRunning ? "Stop Background" : "Run in Background";
    }
    if (bgStatusEl) {
      bgStatusEl.classList.toggle("active", bgRunning);
      if (bgRunning) {
        bgStatusEl.textContent = "Background Service: ACTIVE";
      } else if (allowed) {
        bgStatusEl.textContent = "Permitted in Settings · Ready";
      } else {
        bgStatusEl.textContent = "Disabled — enable in Settings above";
      }
    }
  }

  async function startBackgroundService() {
    if (!chkAllowBg || !chkAllowBg.checked) return;
    bgRunning = true;
    try {
      if ("wakeLock" in navigator && navigator.wakeLock) {
        bgWakeLock = await navigator.wakeLock.request("screen");
      }
    } catch (_) {}
    try {
      if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.setBackgroundEnabled === "function") {
        window.GestureFlowAndroid.setBackgroundEnabled(true);
      }
    } catch (_) {}
    const isIosWebKit = Boolean(window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS);
    if (isIosWebKit) {
      try {
        window.webkit.messageHandlers.gestureFlowiOS.postMessage({ action: "setBackgroundEnabled", enabled: true });
      } catch (_) {}
    }
    if (!bgHeartbeatTimer) {
      bgHeartbeatTimer = setInterval(() => {
        if (bridge && bridge.connected && cursor) {
          bridge.sendPointer(0, 0, "", 0);
        }
      }, 4000);
    }
    syncBackgroundUI();
  }

  function stopBackgroundService() {
    bgRunning = false;
    if (bgWakeLock) {
      try { bgWakeLock.release(); } catch (_) {}
      bgWakeLock = null;
    }
    if (bgHeartbeatTimer) {
      clearInterval(bgHeartbeatTimer);
      bgHeartbeatTimer = null;
    }
    try {
      if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.setBackgroundEnabled === "function") {
        window.GestureFlowAndroid.setBackgroundEnabled(false);
      }
    } catch (_) {}
    try {
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        window.webkit.messageHandlers.gestureFlowiOS.postMessage({ action: "setBackgroundEnabled", enabled: false });
      }
    } catch (_) {}
    syncBackgroundUI();
  }

  // Mobile & Web Voice Command + OpenWhispr Controller (Parity with Desktop)
  const btnToggleVoice = document.getElementById("btn-toggle-voice");
  const btnVoiceLabel = document.getElementById("btn-voice-label");
  const wisprPillEl = document.getElementById("mobile-wispr-pill");
  const wisprTextEl = document.getElementById("mobile-wispr-text");
  const miniWisprLangBtn = document.getElementById("btn-mini-wispr-lang");
  const miniWisprMicBtn = document.getElementById("btn-mini-wispr-mic");
  const miniWisprOutEl = document.getElementById("mini-wispr-output");

  const wisprLangSearchEl = document.getElementById("wispr-lang-search");
  const wisprLangResetBtn = document.getElementById("btn-wispr-lang-reset");
  const wisprLangListEl = document.getElementById("wispr-lang-list");
  const wisprActiveLangLabelEl = document.getElementById("wispr-active-lang-label");
  const wisprLangCountEl = document.getElementById("wispr-lang-count");

  function shortLangLabel(mode) {
    if (window.GestureFlowVoice?.getWisprLanguageLabel) {
      return window.GestureFlowVoice.getWisprLanguageLabel(mode, true);
    }
    if (mode === "hinglish") return "Hinglish";
    if (mode === "hi") return "हिन्दी";
    return "EN (IN)";
  }

  function fullLangLabel(mode) {
    if (window.GestureFlowVoice?.getWisprLanguageLabel) {
      return window.GestureFlowVoice.getWisprLanguageLabel(mode, false);
    }
    return shortLangLabel(mode);
  }

  function renderWisprLanguageList(query = "") {
    if (!wisprLangListEl || !window.GestureFlowVoice?.searchWisprLanguages) return;
    const items = window.GestureFlowVoice.searchWisprLanguages(query);
    const total = (window.GestureFlowVoice.WISPR_LANGUAGES || []).length;
    const activeCode = mobileVoice ? mobileVoice.languageMode : "en";
    if (wisprLangCountEl) {
      wisprLangCountEl.textContent = query.trim() ? `${items.length}/${total}` : `${total}`;
    }
    wisprLangListEl.innerHTML = "";
    if (items.length === 0) {
      const empty = document.createElement("div");
      empty.className = "wispr-lang-empty";
      empty.textContent = 'No matching language — click "All" to scan all languages.';
      wisprLangListEl.appendChild(empty);
      return;
    }
    for (const item of items) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `wispr-lang-btn${item.code === activeCode ? " active" : ""}`;
      btn.textContent = item.label;
      btn.title = `${item.label} (${item.code})`;
      btn.addEventListener("click", () => {
        if (mobileVoice) {
          mobileVoice.setLanguageMode(item.code);
          syncMiniWisprUI();
          updateBottomCaption("WISPR", `OpenWhispr: ${item.label}`, true);
        }
      });
      wisprLangListEl.appendChild(btn);
    }
  }

  function syncMiniWisprUI() {
    if (!mobileVoice) return;
    if (miniWisprLangBtn) miniWisprLangBtn.textContent = shortLangLabel(mobileVoice.languageMode);
    if (wisprActiveLangLabelEl) wisprActiveLangLabelEl.textContent = fullLangLabel(mobileVoice.languageMode);
    if (miniWisprMicBtn) {
      miniWisprMicBtn.textContent = mobileVoice.wisprOpen ? "Stop" : "Listener";
      miniWisprMicBtn.classList.toggle("active", Boolean(mobileVoice.wisprOpen));
    }
    renderWisprLanguageList(wisprLangSearchEl ? wisprLangSearchEl.value : "");
  }

  function openExternalDestination(url) {
    if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.openExternalUrl === "function") {
      window.GestureFlowAndroid.openExternalUrl(url);
      return;
    }
    if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
      try {
        window.webkit.messageHandlers.gestureFlowiOS.postMessage({ action: "openExternalUrl", url });
        return;
      } catch (_) {}
    }
    window.open(url, "_blank", "noopener");
  }

  const mobileVoice = window.GestureFlowVoice
    ? new window.GestureFlowVoice.MobileVoiceController({
        onStatus: (text, isActive) => {
          if (btnToggleVoice) btnToggleVoice.classList.toggle("btn-voice-active", Boolean(isActive));
          if (btnVoiceLabel) btnVoiceLabel.textContent = isActive ? "Listening" : "Voice";
          updateBottomCaption("VOICE", text, true);
        },
        onWisprState: (open, text) => {
          syncMiniWisprUI();
          if (miniWisprOutEl && text) miniWisprOutEl.textContent = text;
          if (!wisprPillEl) return;
          wisprPillEl.classList.toggle("hidden", !open);
          if (wisprTextEl) wisprTextEl.textContent = text || 'Listener active… end with "check" to finish';
        },
        onWisprCommit: (spokenText) => {
          syncMiniWisprUI();
          if (miniWisprOutEl && spokenText) miniWisprOutEl.textContent = spokenText;
          const active = document.activeElement;
          if (active && (active.tagName === "INPUT" || active.tagName === "TEXTAREA")) {
            const cur = active.value || "";
            active.value = cur ? `${cur} ${spokenText}` : spokenText;
            active.dispatchEvent(new Event("input", { bubbles: true }));
          } else if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(spokenText).catch(() => {});
          }
          updateBottomCaption("WISPR", `Typed: ${spokenText}`, true);
        },
        onCommand: async (action) => {
          if (action && action.startsWith("wispr_lang:")) {
            const mode = action.split(":")[1];
            if (mobileVoice && typeof mobileVoice.setLanguageMode === "function") {
              mobileVoice.setLanguageMode(mode);
            }
            syncMiniWisprUI();
            updateBottomCaption("WISPR", `OpenWhispr: ${mode.toUpperCase()}`, true);
          } else if (action === "camera_find") {
            await tracker.populateCameraDevices(true);
            if (camMenu && btnSwitchCam) {
              camMenu.classList.remove("hidden");
              btnSwitchCam.setAttribute("aria-expanded", "true");
            }
            updateBottomCaption("FIND", "Camera scan complete", true);
          } else if (action.startsWith("camera_select:")) {
            const idx = Number.parseInt(action.split(":")[1], 10);
            const list = await tracker.populateCameraDevices(false);
            if (list && list.length > 0) {
              const chosen = list[Math.max(0, Math.min(list.length - 1, idx))];
              await tracker.selectCamera(chosen.deviceId, true);
              updateBottomCaption("CAMERA", `Selected: ${chosen.label}`, true);
            }
          } else if (action === "camera_on") {
            if (!tracker.isActive) await handleCamToggle();
          } else if (action === "camera_off") {
            if (tracker.isActive) await handleCamToggle();
          } else if (action === "voice_on") {
            if (mobileVoice && !mobileVoice.listening) mobileVoice.start();
          } else if (action === "voice_off") {
            if (mobileVoice && mobileVoice.listening) mobileVoice.stop();
          } else if (action === "toggle_voice") {
            if (mobileVoice) mobileVoice.toggleListening();
          } else if (action === "mirror_on" || action === "mirror_off" || action === "mirror_toggle") {
            const wantMirror = action === "mirror_toggle" ? !tracker.isMirror : action === "mirror_on";
            if (tracker.isMirror !== wantMirror) tracker.toggleMirror();
            const chkM = document.getElementById("setting-mirror-enabled");
            if (chkM) chkM.checked = tracker.isMirror;
            const btnM = document.getElementById("btn-cam-mirror");
            if (btnM) btnM.classList.toggle("active", tracker.isMirror);
            updateBottomCaption("MIRROR", tracker.isMirror ? "Mirror ON" : "Mirror OFF", true);
          } else if (action === "ai_on" || action === "ai_off" || action === "ai_toggle") {
            isAiEnabled = action === "ai_toggle" ? !isAiEnabled : action === "ai_on";
            const elAi = document.getElementById("setting-ai-enabled");
            if (elAi) elAi.checked = isAiEnabled;
            syncStartAllButton();
            updateBottomCaption("AI", isAiEnabled ? "AI detection ON" : "AI detection OFF", true);
          } else if (action === "mouse_on" || action === "mouse_off" || action === "mouse_toggle") {
            isMouseEnabled = action === "mouse_toggle" ? !isMouseEnabled : action === "mouse_on";
            cursor.setEnabled(isMouseEnabled);
            const elMouse = document.getElementById("setting-mouse-enabled");
            if (elMouse) elMouse.checked = isMouseEnabled;
            syncStartAllButton();
            updateBottomCaption("MOUSE", isMouseEnabled ? "Virtual mouse arrow ON" : "Virtual mouse arrow OFF", true);
          } else if (action === "start_all" || action === "stop_all") {
            const wantOn = action === "start_all";
            const currentlyAll = Boolean(tracker.isActive && isAiEnabled && isMouseEnabled);
            if (wantOn !== currentlyAll) {
              await handleStartAllToggle();
            }
            updateBottomCaption("POWER", wantOn ? "Started Camera, AI & Mouse" : "Stopped Camera, AI & Mouse", true);
          } else if (action === "fullscreen_on") {
            document.body.classList.add("app-expanded");
            if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
              document.documentElement.requestFullscreen().catch(() => {});
            }
            updateBottomCaption("FULLSCREEN", "Fullscreen ON", true);
          } else if (action === "fullscreen_off") {
            document.body.classList.remove("app-expanded");
            if (document.fullscreenElement && document.exitFullscreen) {
              document.exitFullscreen().catch(() => {});
            }
            updateBottomCaption("SCREEN", "Exited fullscreen", true);
          } else if (action === "expand") {
            document.body.classList.remove("app-expanded");
            if (document.fullscreenElement && document.exitFullscreen) {
              document.exitFullscreen().catch(() => {});
            }
            isTrackingPaused = false;
            isAiEnabled = true;
            if (camWin) camWin.classList.remove("minimized");
            updateBottomCaption("EXPAND", "GESTRA · Expanded GestureFlow AI", true);
          } else if (action === "modal_close") {
            if (devicesModalCtrl) devicesModalCtrl.hide();
            if (featuresModalCtrl) featuresModalCtrl.hide();
            if (desktopModalCtrl) desktopModalCtrl.hide();
          } else if (action === "guide_open" || action === "tab_gestures") {
            if (devicesModalCtrl) devicesModalCtrl.hide();
            if (desktopModalCtrl) desktopModalCtrl.hide();
            if (featuresModalCtrl) featuresModalCtrl.show();
          } else if (action === "tab_specs" || action === "tab_tune") {
            if (featuresModalCtrl) featuresModalCtrl.hide();
            if (desktopModalCtrl) desktopModalCtrl.hide();
            if (devicesModalCtrl) devicesModalCtrl.show();
          } else if (action === "tab_privacy") {
            if (featuresModalCtrl) featuresModalCtrl.hide();
            if (desktopModalCtrl) desktopModalCtrl.hide();
            if (devicesModalCtrl) devicesModalCtrl.show();
            const privacyEl = document.getElementById("privacy-terms-card");
            if (privacyEl && typeof privacyEl.scrollIntoView === "function") {
              setTimeout(() => privacyEl.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
            }
          } else if (action === "tab_share") {
            if (devicesModalCtrl) devicesModalCtrl.hide();
            if (featuresModalCtrl) featuresModalCtrl.hide();
            if (desktopModalCtrl) desktopModalCtrl.show();
          } else if (action === "repo_open") {
            openExternalDestination("https://github.com/dhruvgautam126-ops/Gestureflow-ai");
          } else if (action === "mini") {
            if (camWin) camWin.classList.toggle("minimized");
          } else if (action === "exit") {
            if (tracker.isActive) await handleCamToggle();
            if (mobileVoice && mobileVoice.listening) mobileVoice.stop();
            isTrackingPaused = true;
            updateBottomCaption("EXIT", "GestureFlow AI paused", true);
          } else if (action === "hide") {
            isTrackingPaused = true;
            if (devicesModalCtrl) devicesModalCtrl.hide();
            if (featuresModalCtrl) featuresModalCtrl.hide();
            if (desktopModalCtrl) desktopModalCtrl.hide();
            if (chkAllowBg && chkAllowBg.checked) {
              startBackgroundService();
            }
            updateBottomCaption("SLEEP", "Shadow sleep active", true);
          } else if (action === "show") {
            isTrackingPaused = false;
            isAiEnabled = true;
            if (camWin) camWin.classList.remove("minimized");
            updateBottomCaption("ARISE", "GestureFlow AI active", true);
          }
        },
      })
    : null;

  if (mobileVoice) {
    window.gestureFlowVoice = mobileVoice;
    syncMiniWisprUI();
    const isNativeShell = Boolean(
      (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) ||
      (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.startVoice === "function")
    );
    if (isNativeShell) {
      mobileVoice.start();
    }
  }
  if (miniWisprLangBtn && mobileVoice) {
    miniWisprLangBtn.addEventListener("click", () => {
      const order = ["en", "hinglish", "hi"];
      const next = order[(order.indexOf(mobileVoice.languageMode) + 1) % order.length];
      mobileVoice.setLanguageMode(next);
      syncMiniWisprUI();
      updateBottomCaption("WISPR", `OpenWhispr: ${shortLangLabel(next)}`, true);
    });
  }
  if (wisprLangSearchEl) {
    wisprLangSearchEl.addEventListener("input", () => {
      renderWisprLanguageList(wisprLangSearchEl.value);
    });
    wisprLangSearchEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && window.GestureFlowVoice?.searchWisprLanguages && mobileVoice) {
        const matches = window.GestureFlowVoice.searchWisprLanguages(wisprLangSearchEl.value);
        if (matches.length > 0) {
          e.preventDefault();
          mobileVoice.setLanguageMode(matches[0].code);
          syncMiniWisprUI();
          updateBottomCaption("WISPR", `OpenWhispr: ${matches[0].label}`, true);
        }
      }
    });
  }
  if (wisprLangResetBtn && wisprLangSearchEl) {
    wisprLangResetBtn.addEventListener("click", () => {
      wisprLangSearchEl.value = "";
      renderWisprLanguageList("");
    });
  }
  if (miniWisprMicBtn && mobileVoice) {
    miniWisprMicBtn.addEventListener("click", () => {
      if (mobileVoice.wisprOpen) mobileVoice.closeWispr(true);
      else mobileVoice.openWispr();
      syncMiniWisprUI();
    });
  }
  if (miniWisprOutEl) {
    miniWisprOutEl.addEventListener("click", () => {
      const txt = miniWisprOutEl.textContent || "";
      if (txt && !txt.startsWith("Listener") && !txt.startsWith("OpenWhispr") && navigator.clipboard?.writeText) {
        navigator.clipboard.writeText(txt).catch(() => {});
        updateBottomCaption("COPIED", txt, true);
      }
    });
  }
  if (btnToggleVoice && mobileVoice) {
    btnToggleVoice.addEventListener("click", () => {
      mobileVoice.toggleListening();
    });
  }

  if (chkAllowBg) {
    try {
      chkAllowBg.checked = localStorage.getItem("gestureflow_bg_allowed") === "1";
    } catch (_) {}
    chkAllowBg.addEventListener("change", syncBackgroundUI);
  }
  if (btnRunBg) {
    btnRunBg.addEventListener("click", () => {
      if (bgRunning) stopBackgroundService();
      else startBackgroundService();
    });
  }
  syncBackgroundUI();

  // Cross-platform Settings parity toggles (AI, Virtual Mouse Arrow, 1.1s Dwell Click, 1-Slide Scroll, Mirror & Quick Actions)
  const chkAiEnabled = document.getElementById("setting-ai-enabled");
  const chkMouseEnabled = document.getElementById("setting-mouse-enabled");
  const chkDwellEnabled = document.getElementById("setting-dwell-enabled");
  const chkScrollPage = document.getElementById("setting-scroll-page");
  const chkMirrorEnabled = document.getElementById("setting-mirror-enabled");

  const wireSettingsButton = (id, handler) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("click", handler);
  };
  wireSettingsButton("btn-settings-fps", cycleFpsCap);
  const btnSettingsEco = document.getElementById("btn-settings-eco");
  function syncEcoButton() {
    if (!btnSettingsEco || !jellyfish) return;
    btnSettingsEco.textContent = jellyfish.ecoMode ? "Eco: ON" : "Eco: Auto";
  }
  syncEcoButton();
  if (btnSettingsEco && jellyfish && typeof jellyfish.setEcoMode === "function") {
    btnSettingsEco.addEventListener("click", () => {
      const next = jellyfish.setEcoMode(!jellyfish.ecoMode, true);
      if (next && tracker.targetFps > 15) {
        tracker.setTargetFps(15);
        syncFpsCapUI();
      }
      syncEcoButton();
      updateBottomCaption("ECO", next ? "Eco mode ON (low RAM / battery)" : "Eco mode OFF", true);
    });
  }
  wireSettingsButton("btn-settings-voice", () => {
    if (mobileVoice) mobileVoice.toggleListening();
  });
  wireSettingsButton("btn-settings-privacy", () => {
    const privacyEl = document.getElementById("privacy-terms-card");
    if (privacyEl && typeof privacyEl.scrollIntoView === "function") {
      privacyEl.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
  wireSettingsButton("btn-settings-wispr", () => {
    if (mobileVoice) {
      if (mobileVoice.wisprOpen) mobileVoice.closeWispr(true);
      else mobileVoice.openWispr();
      syncMiniWisprUI();
    }
  });
  wireSettingsButton("btn-settings-desktop", () => {
    if (devicesModalCtrl) devicesModalCtrl.hide();
    if (desktopModalCtrl) desktopModalCtrl.show();
  });
  wireSettingsButton("btn-settings-guide", () => {
    if (devicesModalCtrl) devicesModalCtrl.hide();
    if (featuresModalCtrl) featuresModalCtrl.show();
  });
  wireSettingsButton("btn-settings-audio", () => {
    if (btnToggleAudio) btnToggleAudio.click();
  });
  wireSettingsButton("btn-settings-fullscreen", () => {
    if (btnFullscreen) btnFullscreen.click();
  });

  if (chkMirrorEnabled) {
    chkMirrorEnabled.checked = tracker.isMirror;
    chkMirrorEnabled.addEventListener("change", () => {
      if (tracker.isMirror !== Boolean(chkMirrorEnabled.checked)) {
        tracker.toggleMirror();
      }
      const btnCamMirrorEl = document.getElementById("btn-cam-mirror");
      if (btnCamMirrorEl) btnCamMirrorEl.classList.toggle("active", tracker.isMirror);
    });
  }

  try {
    const savedDwell = localStorage.getItem("gestureflow_dwell_enabled");
    if (savedDwell !== null) gestures.dwellEnabled = savedDwell !== "0";
    const savedScroll = localStorage.getItem("gestureflow_scroll_mode");
    if (savedScroll === "page" || savedScroll === "smooth") gestures.scrollMode = savedScroll;
  } catch (_) {}

  if (chkAiEnabled) {
    chkAiEnabled.checked = isAiEnabled;
    chkAiEnabled.addEventListener("change", () => {
      isAiEnabled = Boolean(chkAiEnabled.checked);
      syncStartAllButton();
      updateBottomCaption("AI", isAiEnabled ? "AI detection ON" : "AI detection OFF", true);
    });
  }
  if (chkMouseEnabled) {
    chkMouseEnabled.checked = isMouseEnabled;
    chkMouseEnabled.addEventListener("change", () => {
      isMouseEnabled = Boolean(chkMouseEnabled.checked);
      cursor.setEnabled(isMouseEnabled);
      syncStartAllButton();
      updateBottomCaption("MOUSE", isMouseEnabled ? "Virtual mouse arrow ON" : "Virtual mouse arrow OFF", true);
    });
  }
  if (chkDwellEnabled) {
    chkDwellEnabled.checked = gestures.dwellEnabled;
    chkDwellEnabled.addEventListener("change", () => {
      gestures.dwellEnabled = Boolean(chkDwellEnabled.checked);
      try { localStorage.setItem("gestureflow_dwell_enabled", gestures.dwellEnabled ? "1" : "0"); } catch (_) {}
      updateBottomCaption("DWELL", gestures.dwellEnabled ? "Dwell 1.1s ON" : "Dwell OFF", true);
    });
  }
  if (chkScrollPage) {
    chkScrollPage.checked = gestures.scrollMode === "page";
    chkScrollPage.addEventListener("change", () => {
      gestures.scrollMode = chkScrollPage.checked ? "page" : "smooth";
      try { localStorage.setItem("gestureflow_scroll_mode", gestures.scrollMode); } catch (_) {}
      updateBottomCaption("SCROLL", gestures.scrollMode === "page" ? "Scroll: 1-Slide Page" : "Scroll: Smooth", true);
    });
  }

  // Desktop & Mobile Backend Bridge Modal Wiring
  if (bridge && desktopModalCtrl) {
    const btnDeskTrigger = desktopModalCtrl.trigger;
    const statusBadge = document.getElementById("bridge-status-text");
    const urlInput = document.getElementById("bridge-url-input");
    const tokenInput = document.getElementById("bridge-token-input");
    const btnConnect = document.getElementById("btn-bridge-connect");
    const btnDisconnect = document.getElementById("btn-bridge-disconnect");
    const touchpad = document.getElementById("mobile-touchpad");

    if (urlInput) {
      try {
        const savedUrl = localStorage.getItem("gestureflow_backend_url");
        if (savedUrl) urlInput.value = savedUrl;
      } catch (_) {}
    }

    bridge.onStatusChange = (text, isConnected) => {
      if (statusBadge) {
        statusBadge.textContent = text;
        statusBadge.classList.toggle("connected", Boolean(isConnected));
      }
      if (btnDeskTrigger) {
        btnDeskTrigger.classList.toggle("bridge-active", Boolean(isConnected));
        const label = document.getElementById("btn-desktop-label");
        if (label) {
          label.innerHTML = isConnected
            ? '<span class="hide-xs">Backend Live</span>'
            : '<span class="hide-xs">Desktop</span>';
        }
      }
      if (btnConnect) btnConnect.classList.toggle("hidden", Boolean(isConnected));
      if (btnDisconnect) btnDisconnect.classList.toggle("hidden", !isConnected);
    };

    if (btnConnect) {
      btnConnect.addEventListener("click", async () => {
        const rawUrl = urlInput ? urlInput.value.trim() : "http://127.0.0.1:8765";
        try { localStorage.setItem("gestureflow_backend_url", rawUrl); } catch (_) {}
        const ok = await bridge.connect(tokenInput ? tokenInput.value : "", rawUrl);
        if (ok && !tracker.isActive && !/Mobile|Android|iPhone/i.test(navigator.userAgent)) {
          await handleCamToggle();
        }
      });
    }
    if (btnDisconnect) {
      btnDisconnect.addEventListener("click", () => bridge.disconnect());
    }

    if (touchpad) {
      let lastX = null;
      let lastY = null;
      let movedDist = 0;
      const onMove = (cx, cy) => {
        if (lastX !== null && lastY !== null) {
          const dx = (cx - lastX) * 2.1;
          const dy = (cy - lastY) * 2.1;
          movedDist += Math.hypot(dx, dy);
          if (Math.abs(dx) >= 0.4 || Math.abs(dy) >= 0.4) {
            bridge.sendPointer(dx, dy, "", 0);
          }
        }
        lastX = cx;
        lastY = cy;
      };
      touchpad.addEventListener("pointerdown", (ev) => {
        lastX = ev.clientX;
        lastY = ev.clientY;
        movedDist = 0;
      });
      touchpad.addEventListener("pointermove", (ev) => {
        if (lastX === null) return;
        onMove(ev.clientX, ev.clientY);
      });
      touchpad.addEventListener("pointerup", () => {
        if (movedDist < 6) {
          bridge.sendPointer(0, 0, "left", 0);
        }
        lastX = null;
        lastY = null;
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

    camHandle.addEventListener("pointerdown", (e) => {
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

    window.addEventListener("pointermove", (e) => {
      if (!isDraggingWin) return;
      const rect = camWin.getBoundingClientRect();
      const maxX = Math.max(8, window.innerWidth - rect.width - 8);
      const maxY = Math.max(64, window.innerHeight - rect.height - 8);
      const nextX = Math.max(8, Math.min(maxX, e.clientX - offsetWinX));
      const nextY = Math.max(64, Math.min(maxY, e.clientY - offsetWinY));
      camWin.style.left = `${nextX}px`;
      camWin.style.top = `${nextY}px`;
    });

    window.addEventListener("pointerup", () => {
      isDraggingWin = false;
    });
  }
});
