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

  // 2. Lightweight Real-Time FPS Counter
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
    const worldHands = results.multiHandWorldLandmarks;

    if (!hands || hands.length === 0) {
      updateGestureHUD(
        isTrackingPaused ? "Tracking paused" : "No hand detected",
        isTrackingPaused ? "Show Shaka to resume tracking" : "Show your hand to the camera",
        "",
        1.0
      );
      updateBottomCaption("READY", "Show one hand clearly", false);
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

    cursor.updateFromHand(landmarks, evalResult, tracker.isMirror, now);

    // Forward landmarks to local Desktop Bridge if user connected it
    if (bridge && bridge.connected) {
      bridge.sendLandmarks(landmarks, worldLandmarks, evalResult.gesture, handedness, tracker.isMirror);
    }

    const canDwell = evalResult.gesture === "POINTING" && !evalResult.isPinching;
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
      "THUMBS DOWN": { icon: "👎", desc: "Close popup or navigate back" },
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
      primary = "READY · Show hand cleanly";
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
    if (isTrackingPaused || (bridge && bridge.connected)) return;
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

  async function handleCamToggle() {
    const started = await tracker.toggleCamera();
    if (started) {
      if (btnCamText) btnCamText.innerHTML = '🛑 <span class="hide-xs">Stop Camera</span><span class="show-xs-inline">Stop</span>';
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
  }

  if (btnToggleCam) btnToggleCam.addEventListener("click", handleCamToggle);
  if (btnCamActivate) btnCamActivate.addEventListener("click", handleCamToggle);

  const btnToggleAudio = document.getElementById("btn-toggle-audio");
  const iconSoundOn = document.getElementById("icon-sound-on");
  const iconSoundOff = document.getElementById("icon-sound-off");
  if (btnToggleAudio) {
    btnToggleAudio.addEventListener("click", () => {
      const isMuted = audio.toggleMute();
      iconSoundOn.classList.toggle("hidden", isMuted);
      iconSoundOff.classList.toggle("hidden", !isMuted);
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

  wireModal("btn-devices-modal", "devices-modal", ["btn-close-devices", "btn-devices-done"]);
  wireModal("btn-features-modal", "features-modal", ["btn-close-features", "btn-features-done"]);
  const desktopModalCtrl = wireModal("btn-desktop-modal", "desktop-modal", ["btn-close-desktop", "btn-desktop-done"]);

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
      labelSpan.textContent = `📷 ${cam.label}`;
      const checkSpan = document.createElement("span");
      checkSpan.textContent = isSelected ? "✓" : "";
      item.appendChild(labelSpan);
      item.appendChild(checkSpan);
      item.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        camMenu.classList.add("hidden");
        if (btnSwitchCam) btnSwitchCam.setAttribute("aria-expanded", "false");
        const started = await tracker.selectCamera(cam.deviceId, true);
        if (started && btnCamText) {
          btnCamText.innerHTML = '<span class="hide-xs">Stop </span>Camera';
        }
        if (audio) audio.playWaterDrop(640);
      });
      camMenu.appendChild(item);
    });

    const scanItem = document.createElement("button");
    scanItem.type = "button";
    scanItem.className = "cam-switcher-item refresh";
    scanItem.textContent = "🔍 Scan / Unlock Camera Names";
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
      btnCopyUrl.textContent = "Copied! ✅";
      setTimeout(() => (btnCopyUrl.textContent = "📋 Copy"), 2000);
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
    syncBackgroundUI();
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
            ? '🖥️ <span class="hide-xs">Backend Live</span>'
            : '🖥️ <span class="hide-xs">Desktop</span>';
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
