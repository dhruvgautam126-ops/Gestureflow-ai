/**
 * GestureFlow AI — Virtual Cursor & Water Ripples (GPU-Composited + Mobile Pointer)
 * - Zero layout-reflow cursor movement via CSS translate3d()
 * - Compact mobile/tablet touch & hand pointer support
 * - Ballistic stabilization, pre-pinch damping, dwell ring sync & DOM drag synthesis
 */
class VirtualCursor {
  constructor() {
    this.cursorEl = document.getElementById("virtual-cursor");
    this.dwellCircle =
      document.getElementById("cursor-dwell-fill") ||
      document.querySelector(".cursor-dwell-fill") ||
      document.querySelector(".dwell-progress");
    this.cursorLabel = document.getElementById("cursor-label");

    const r = this.dwellCircle ? Number(this.dwellCircle.getAttribute("r")) || 18 : 18;
    this.circumference = 2 * Math.PI * r;
    if (this.dwellCircle) {
      this.dwellCircle.style.strokeDasharray = this.circumference.toFixed(2);
      this.dwellCircle.style.strokeDashoffset = this.circumference.toFixed(2);
    }

    // Cursor coordinates
    this.x = window.innerWidth / 2;
    this.y = window.innerHeight / 2;
    this.targetX = this.x;
    this.targetY = this.y;
    this.visible = false;
    this.enabled = true;
    this.physicalMouseSeen = false;
    this.visualDotEnabled = this.shouldShowWhiteDot();
    this.isTouchPointer = false;
    this.touchHideTimer = null;

    // Stabilization & smoothing parameters
    this.smoothing = 0.72;
    this.gain = 1.18;
    this.marginX = 0.12;
    this.marginY = 0.10;

    // Anchoring & transient gap state
    this.filteredNormX = 0.5;
    this.filteredNormY = 0.5;
    this.hasFilteredAnchor = false;
    this.lastHandSeenAt = 0;
    this.unknownGraceFrames = 0;

    // Gesture & drag states
    this.isPinching = false;
    this.wasPinching = false;
    this.pinchStartedAt = 0;
    this.pinchDragUnlocked = false;
    this.pinchAnchorX = 0.5;
    this.pinchAnchorY = 0.5;
    this.pinchRatio = 1.0;
    this.currentGesture = "NONE";
    this.followRate = 18.0;

    // DOM hit-test throttling
    this.dragTarget = null;
    this.dragStartX = 0;
    this.dragStartY = 0;
    this.lastHoverEl = null;
    this.lastDispatchedX = this.x;
    this.lastDispatchedY = this.y;
    this.lastHitTestAt = 0;
    this.clickFlashTimer = null;

    // Ripple canvas + silky white-circle cursor trail
    this.canvas = document.getElementById("water-ripples-canvas");
    this.ctx = this.canvas ? this.canvas.getContext("2d") : null;
    this.ripples = [];
    this.trailDots = [];
    this.hadRipples = false;
    this.lastWakeAt = 0;
    this.lastTrailAt = 0;
    this.lastTrailX = this.x;
    this.lastTrailY = this.y;
    this.whiteDotEl = document.getElementById("white-dot-cursor");
    this.dotX = window.innerWidth / 2;
    this.dotY = window.innerHeight / 2;
    this.dotTargetX = this.dotX;
    this.dotTargetY = this.dotY;
    this.dotActive = false;
    this.lastFrameTime = performance.now();

    this.initRipples();
    this.initMousePresenceDetection();
    this.initMobileTouchPointer();
    this.initWhiteDotTrail();

    this.update = this.update.bind(this);
    this._rafId = 0;
    this._ensureLoop();
  }

  _ensureLoop() {
    if (!this._rafId) {
      this.lastFrameTime = performance.now();
      this._rafId = requestAnimationFrame(this.update);
    }
  }

  /**
   * Show the white dot ONLY when no physical mouse / fine pointer is connected
   * (e.g., phones, iPhones, iPads, Android tablets, or mouseless desktops).
   */
  shouldShowWhiteDot() {
    if (this.physicalMouseSeen) return false;
    const fineQuery =
      window.matchMedia &&
      (window.matchMedia("(any-pointer: fine)").matches ||
        window.matchMedia("(pointer: fine)").matches);
    if (fineQuery) return false;
    return true;
  }

  syncVisualDotVisibility() {
    this.visualDotEnabled = this.shouldShowWhiteDot();
    if (this.cursorEl) {
      this.cursorEl.classList.toggle("cursor-dot-hidden", !this.visualDotEnabled);
    }
    return this.visualDotEnabled;
  }

  initMousePresenceDetection() {
    this.syncVisualDotVisibility();
    if (window.matchMedia) {
      try {
        const mq = window.matchMedia("(any-pointer: fine)");
        const onChange = () => this.syncVisualDotVisibility();
        if (mq.addEventListener) mq.addEventListener("change", onChange);
        else if (mq.addListener) mq.addListener(onChange);
      } catch (_) {}
    }
    window.addEventListener(
      "pointermove",
      (e) => {
        if (e && e.isTrusted && e.pointerType === "mouse") {
          this.physicalMouseSeen = true;
          this.syncVisualDotVisibility();
        }
      },
      { passive: true }
    );
  }

  initRipples() {
    if (!this.canvas) return;
    const resize = () => {
      this.canvas.width = window.innerWidth;
      this.canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", resize);
    resize();

    window.addEventListener("mousedown", (e) => {
      if (!e.isTrusted) return;
      this.createRipple(e.clientX, e.clientY, {
        radius: 8,
        maxRadius: 72,
        speed: 3.1,
        color: "#ffffff",
        alpha: 0.45,
      });
    });
  }

  /**
   * Compact responsive pointer feedback when interacting on mobile / tablet touchscreens
   */
  initMobileTouchPointer() {
    const isTouchEnv = () =>
      window.innerWidth <= 900 ||
      "ontouchstart" in window ||
      (window.matchMedia && window.matchMedia("(pointer: coarse)").matches);

    const onTouch = (tx, ty) => {
      if (!isTouchEnv() || window.handTrackingActive) return;
      this.isTouchPointer = true;
      this.followRate = 32.0;
      this.targetX = tx;
      this.targetY = ty;
      if (!this.visible) {
        this.x = tx;
        this.y = ty;
      }
      if (this.cursorLabel) this.cursorLabel.textContent = "TOUCH";
      if (this.cursorEl) {
        this.cursorEl.classList.add("mode-touch");
        this.cursorEl.classList.remove("mode-pointing", "mode-pinch", "mode-scroll", "mode-locked");
      }
      this.show();
      clearTimeout(this.touchHideTimer);
      this.touchHideTimer = setTimeout(() => {
        if (this.isTouchPointer && !window.handTrackingActive) {
          this.hide();
          this.isTouchPointer = false;
        }
      }, 1500);
    };

    window.addEventListener(
      "touchstart",
      (e) => {
        if (e.touches && e.touches[0]) {
          onTouch(e.touches[0].clientX, e.touches[0].clientY);
          this.createRipple(e.touches[0].clientX, e.touches[0].clientY, {
            radius: 6,
            maxRadius: 52,
            speed: 3.2,
            color: "#ffffff",
            alpha: 0.5,
          });
        }
      },
      { passive: true }
    );

    window.addEventListener(
      "touchmove",
      (e) => {
        if (e.touches && e.touches[0]) {
          onTouch(e.touches[0].clientX, e.touches[0].clientY);
        }
      },
      { passive: true }
    );
  }

  setHandTarget(normX, normY, isMirrored = true, pinchRatio = 1.0) {
    this.isTouchPointer = false;
    if (this.cursorEl) this.cursorEl.classList.remove("mode-touch");
    this.show();

    const mx = isMirrored ? 1.0 - normX : normX;
    const my = normY;

    const now = performance.now();
    if (!this.hasFilteredAnchor || now - this.lastHandSeenAt > 360) {
      this.filteredNormX = mx;
      this.filteredNormY = my;
      this.hasFilteredAnchor = true;
    }
    this.lastHandSeenAt = now;

    const dxNorm = mx - this.filteredNormX;
    const dyNorm = my - this.filteredNormY;
    const distNorm = Math.hypot(dxNorm, dyNorm);

    const prePinchDamp = !this.isPinching && pinchRatio < 0.62;
    const deadzone = prePinchDamp ? 0.0056 : 0.0018;

    let stepRate = 18.0;
    if (distNorm > deadzone) {
      const ratio = (distNorm - deadzone) / distNorm;
      const effDx = dxNorm * ratio;
      const effDy = dyNorm * ratio;

      const speedNorm = Math.hypot(effDx, effDy);
      let gainScale = 1.0;
      if (prePinchDamp) {
        gainScale = 0.44;
        stepRate = 7.5;
      } else if (speedNorm < 0.010) {
        gainScale = 0.74;
        stepRate = 13.0;
      } else if (speedNorm > 0.030) {
        gainScale = Math.min(1.40, 1.0 + (speedNorm - 0.030) * 6.5);
        stepRate = 28.0;
      } else {
        stepRate = 19.0;
      }

      this.filteredNormX = Math.max(0.0, Math.min(1.0, this.filteredNormX + effDx * gainScale));
      this.filteredNormY = Math.max(0.0, Math.min(1.0, this.filteredNormY + effDy * gainScale));
    } else if (prePinchDamp) {
      stepRate = 7.0;
    }
    this.followRate = stepRate;

    const activeW = 1.0 - 2.0 * this.marginX;
    const activeH = 1.0 - 2.0 * this.marginY;
    const boxX = (this.filteredNormX - this.marginX) / activeW;
    const boxY = (this.filteredNormY - this.marginY) / activeH;

    const scaledX = (boxX - 0.5) * this.gain + 0.5;
    const scaledY = (boxY - 0.5) * this.gain + 0.5;

    this.targetX = Math.max(4, Math.min(window.innerWidth - 4, scaledX * window.innerWidth));
    this.targetY = Math.max(4, Math.min(window.innerHeight - 4, scaledY * window.innerHeight));
  }

  setEnabled(flag) {
    this.enabled = Boolean(flag);
    if (!this.enabled) {
      this.hide();
    }
  }

  updateFromHand(landmarks, evalResult, isMirrored = true, now = performance.now()) {
    if (!this.enabled || !landmarks || landmarks.length < 21) return;

    // Aim exclusively from the middle point of the palm (landmarks 0, 5, 9, 13, 17)
    // so opening fingers to form V or tapping thumb never pulls the cursor off target.
    const palmAnchor =
      evalResult && evalResult.palmCenter
        ? evalResult.palmCenter
        : (() => {
            const idxs = [0, 5, 9, 13, 17];
            let sx = 0;
            let sy = 0;
            for (const i of idxs) {
              sx += landmarks[i].x;
              sy += landmarks[i].y;
            }
            return { x: sx / 5.0, y: sy / 5.0 };
          })();
    const anchorX = palmAnchor.x;
    const anchorY = palmAnchor.y;

    const gesture = evalResult ? evalResult.gesture : "UNKNOWN";
    const isPinching = Boolean(evalResult && evalResult.isPinching);
    const pinchRatio = evalResult && typeof evalResult.pinchRatio === "number" ? evalResult.pinchRatio : 1.0;
    const mirAnchorX = isMirrored ? 1.0 - anchorX : anchorX;

    // Keep cursor rock-steady on clicks/pinch-taps inside drag deadzone & non-pointing poses
    let pinchCanDrag = false;
    if (isPinching) {
      if (!this.wasPinching) {
        this.pinchDragUnlocked = false;
        this.pinchAnchorX = mirAnchorX;
        this.pinchAnchorY = anchorY;
      } else if (!this.pinchDragUnlocked) {
        const dragMove = Math.hypot(mirAnchorX - this.pinchAnchorX, anchorY - this.pinchAnchorY);
        if (dragMove >= 0.012) {
          this.pinchDragUnlocked = true;
        }
      }
      pinchCanDrag = this.pinchDragUnlocked;
    } else {
      this.pinchDragUnlocked = false;
    }

    const canMove = (gesture === "POINTING" && !isPinching) || pinchCanDrag;
    this.unknownGraceFrames = 0;

    if (canMove) {
      this.setHandTarget(anchorX, anchorY, isMirrored, pinchRatio);
    } else {
      // Silently track palm anchor without moving cursor target so resuming aim never jumps
      this.filteredNormX = mirAnchorX;
      this.filteredNormY = anchorY;
      this.hasFilteredAnchor = true;
      this.show();
      this.lastHandSeenAt = now;
    }

    this.setGestureState(gesture, isPinching, pinchRatio);
    this.syncPinchInteraction(isPinching, now);
  }

  setGestureState(gesture, isPinching, pinchRatio) {
    this.currentGesture = gesture;
    this.isPinching = isPinching;
    this.pinchRatio = pinchRatio;

    if (!this.cursorEl) return;

    this.cursorEl.classList.toggle("pinching", Boolean(isPinching));
    this.cursorEl.classList.toggle("mode-pointing", gesture === "POINTING" && !isPinching);
    this.cursorEl.classList.toggle("mode-pinch", Boolean(isPinching));
    this.cursorEl.classList.toggle("mode-scroll", gesture === "OPEN HAND" && !isPinching);
    this.cursorEl.classList.toggle("mode-switch", gesture === "APP SWITCH" && !isPinching);
    this.cursorEl.classList.toggle(
      "mode-locked",
      !isPinching && gesture !== "POINTING" && gesture !== "OPEN HAND" && gesture !== "APP SWITCH"
    );

    if (this.cursorLabel) {
      const labelMap = {
        POINTING: "PALM AIM",
        "THUMB TAP": "TAP CLICK",
        PINCH: "DRAG",
        PEACE: "RIGHT (V)",
        "OPEN HAND": "SCROLL",
        "APP SWITCH": "SWAP APPS",
        "THREE FINGERS": "MIDDLE",
        "ROCK ON": "DOUBLE",
        SHAKA: "PAUSE",
        "OK SIGN": "MUTE",
        "THUMBS UP": "LEFT",
        "THUMBS DOWN": "BACK",
        "CLOSED FIST": "LOCKED",
        UNKNOWN: "HOLD",
      };
      this.cursorLabel.textContent = labelMap[gesture] || gesture;
    }

    const innerRing = this.cursorEl.querySelector(".cursor-inner-ring");
    if (innerRing && !isPinching) {
      const clampedRatio = Math.max(0.4, Math.min(1.4, pinchRatio || 1.0));
      const scale = 0.74 + clampedRatio * 0.32;
      innerRing.style.transform = `scale(${scale.toFixed(2)})`;
    } else if (innerRing && isPinching) {
      innerRing.style.transform = "scale(0.68)";
    }
  }

  flashClickRing() {
    if (!this.cursorEl) return;
    this.cursorEl.classList.add("clicking");
    clearTimeout(this.clickFlashTimer);
    this.clickFlashTimer = setTimeout(() => {
      if (this.cursorEl) this.cursorEl.classList.remove("clicking");
    }, 220);
  }

  syncPinchInteraction(isPinching, now) {
    const cx = this.x;
    const cy = this.y;
    const elUnder = document.elementFromPoint(cx, cy) || document.body;

    if (isPinching && !this.wasPinching) {
      this.wasPinching = true;
      this.pinchStartedAt = now;
      this.dragTarget = elUnder;
      this.dragStartX = cx;
      this.dragStartY = cy;

      if (this.dragTarget) {
        this.dragTarget.dispatchEvent(
          new MouseEvent("mousedown", {
            bubbles: true,
            cancelable: true,
            view: window,
            clientX: cx,
            clientY: cy,
            button: 0,
            buttons: 1,
          })
        );
      }
      this.createRipple(cx, cy, { radius: 8, maxRadius: 56, speed: 3.4, color: "#00f0ff", alpha: 0.75 });
    } else if (!isPinching && this.wasPinching) {
      this.wasPinching = false;
      const target = this.dragTarget || elUnder;
      const movedDist = Math.hypot(cx - this.dragStartX, cy - this.dragStartY);
      const holdMs = now - this.pinchStartedAt;

      if (target) {
        target.dispatchEvent(
          new MouseEvent("mouseup", {
            bubbles: true,
            cancelable: true,
            view: window,
            clientX: cx,
            clientY: cy,
            button: 0,
            buttons: 0,
          })
        );

        const isCanvas = target.id === "jellyfish-canvas";
        if (!isCanvas && movedDist < 16 && holdMs < 480) {
          this.flashClickRing();
          target.dispatchEvent(
            new MouseEvent("click", {
              bubbles: true,
              cancelable: true,
              view: window,
              clientX: cx,
              clientY: cy,
              button: 0,
            })
          );
          this.createRipple(cx, cy, { radius: 10, maxRadius: 85, speed: 3.8, color: "#55ffbb", alpha: 0.8 });
        }
      }
      this.dragTarget = null;
    }
  }

  updateDwellCircle(progress) {
    if (!this.dwellCircle) return;
    if (progress <= 0) {
      this.dwellCircle.style.strokeDashoffset = this.circumference;
      return;
    }
    const clamped = Math.max(0, Math.min(1, progress));
    this.dwellCircle.style.strokeDashoffset = this.circumference * (1 - clamped);
  }

  dispatchClick(type = "left", x = null, y = null) {
    if (!this.enabled) return;
    const cx = x ?? this.x;
    const cy = y ?? this.y;

    const target = document.elementFromPoint(cx, cy) || document.body;
    this.flashClickRing();

    if (type === "left" || type === "double") {
      const rippleColor = type === "left" ? "#ffffff" : "#e2e8f0";
      this.createRipple(cx, cy, { radius: 10, maxRadius: 100, speed: 4.0, color: rippleColor, alpha: 0.85 });

      if (target) {
        target.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));
        target.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));
        target.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));

        if (type === "double") {
          target.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));
        }
      }
    } else if (type === "middle") {
      this.createRipple(cx, cy, { radius: 10, maxRadius: 88, speed: 3.6, color: "#a78bfa", alpha: 0.8 });
      if (target) {
        target.dispatchEvent(new MouseEvent("auxclick", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 1 }));
      }
    } else if (type === "right") {
      this.createRipple(cx, cy, { radius: 10, maxRadius: 90, speed: 3.6, color: "#fbbf24", alpha: 0.8 });
      if (target) {
        target.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 2 }));
      }
    }
  }

  show() {
    window.virtualCursorActive = true;
    const showDot = this.syncVisualDotVisibility();
    if (!this.visible && this.cursorEl) {
      this.visible = true;
      if (showDot) {
        this.cursorEl.classList.remove("hidden");
      }
    }
    if (this.cursorEl && !showDot) {
      this.cursorEl.classList.add("cursor-dot-hidden");
    }
    this._ensureLoop();
  }

  hide() {
    window.virtualCursorActive = false;
    if (this.visible && this.cursorEl) {
      this.visible = false;
      this.cursorEl.classList.add("hidden");
    }
    this.updateDwellCircle(0);
    this.hasFilteredAnchor = false;
    // Clear active pinch/drag state without triggering a synthetic DOM click on hand loss.
    this.isPinching = false;
    this.wasPinching = false;
    this.pinchDragUnlocked = false;
    if (this.cursorEl) this.cursorEl.classList.remove("pinching");
    if (this.dragTarget) {
      try {
        this.dragTarget.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true, view: window, clientX: this.x, clientY: this.y, button: 0 }));
      } catch (_) {}
      this.dragTarget = null;
    }
    if (this.lastHoverEl) {
      this.lastHoverEl.classList.remove("virtual-hover");
      this.lastHoverEl = null;
    }
  }

  initWhiteDotTrail() {
    const moveDot = (x, y) => {
      if (window.handTrackingActive) {
        if (this.whiteDotEl) this.whiteDotEl.classList.add("hidden");
        return;
      }
      if (!this.dotActive) {
        this.dotX = x;
        this.dotY = y;
        this.lastTrailX = x;
        this.lastTrailY = y;
        this.dotActive = true;
      }
      this.dotTargetX = x;
      this.dotTargetY = y;
      if (this.whiteDotEl) {
        this.whiteDotEl.classList.remove("hidden");
      }
      const dist = Math.hypot(x - this.lastTrailX, y - this.lastTrailY);
      if (dist >= 4) {
        this.spawnTrailDot(x, y, dist);
        this.lastTrailX = x;
        this.lastTrailY = y;
      }
      this._ensureLoop();
    };

    window.addEventListener(
      "pointermove",
      (e) => {
        if (e && typeof e.clientX === "number") moveDot(e.clientX, e.clientY);
      },
      { passive: true }
    );
    window.addEventListener(
      "touchmove",
      (e) => {
        if (e.touches && e.touches[0]) moveDot(e.touches[0].clientX, e.touches[0].clientY);
      },
      { passive: true }
    );
    document.addEventListener("mouseleave", () => {
      if (this.whiteDotEl && !window.handTrackingActive) {
        this.whiteDotEl.classList.add("hidden");
      }
    });
  }

  spawnTrailDot(x, y, speed = 6) {
    if (!this.ctx) return;
    const now = performance.now();
    if (now - this.lastTrailAt < 10) return;
    this.lastTrailAt = now;
    if (this.trailDots.length >= 36) this.trailDots.shift();
    this.trailDots.push({
      x,
      y,
      radius: Math.min(5.5, 3.2 + speed * 0.04),
      bornAt: now,
      lifeMs: 240,
    });
  }

  createRipple(x, y, options = {}) {
    if (!this.ctx) return;
    this.ripples.push({
      x,
      y,
      radius: options.radius || 8,
      maxRadius: options.maxRadius || 78,
      speed: options.speed || 3.0,
      color: options.color || "#ffffff",
      alpha: options.alpha || 0.75,
      lineWidth: options.lineWidth || 2.0,
    });
    this._ensureLoop();
  }

  update(now = performance.now()) {
    this._rafId = 0;

    const dt = Math.max(0.001, Math.min(0.05, (now - this.lastFrameTime) / 1000));
    this.lastFrameTime = now;

    if (this.dotActive && !window.handTrackingActive) {
      const dotAlpha = 1.0 - Math.exp(-32 * dt);
      this.dotX += (this.dotTargetX - this.dotX) * dotAlpha;
      this.dotY += (this.dotTargetY - this.dotY) * dotAlpha;
      if (this.whiteDotEl) {
        this.whiteDotEl.style.transform = `translate3d(${this.dotX.toFixed(1)}px, ${this.dotY.toFixed(1)}px, 0) translate(-50%, -50%)`;
      }
    } else if (this.whiteDotEl && window.handTrackingActive) {
      this.whiteDotEl.classList.add("hidden");
    }

    if (this.visible) {
      const alpha = 1.0 - Math.exp(-this.followRate * dt);
      const prevX = this.x;
      const prevY = this.y;
      this.x += (this.targetX - this.x) * alpha;
      this.y += (this.targetY - this.y) * alpha;

      const frameSpeed = Math.hypot(this.x - prevX, this.y - prevY);
      if (frameSpeed > 2.5) {
        this.spawnTrailDot(this.x, this.y, frameSpeed);
      }

      if (this.cursorEl) {
        // GPU-composited transform avoids triggering CSS layout reflow every frame
        this.cursorEl.style.transform = `translate3d(${this.x.toFixed(2)}px, ${this.y.toFixed(2)}px, 0) translate(-50%, -50%)`;
      }

      if (window.petDog && typeof window.petDog.setTarget === "function") {
        window.petDog.setTarget(this.x, this.y);
      }

      if (frameSpeed > 14 && now - this.lastWakeAt > 75 && !this.isTouchPointer) {
        this.lastWakeAt = now;
        this.createRipple(this.x, this.y, {
          radius: 5,
          maxRadius: 34,
          speed: 2.2,
          color: this.isPinching ? "#55ffbb" : "#00f0ff",
          alpha: 0.34,
          lineWidth: 1.4,
        });
      }

      if (!this.isTouchPointer) {
        const dispatchDist = Math.hypot(this.x - this.lastDispatchedX, this.y - this.lastDispatchedY);
        const canHitTest = now - this.lastHitTestAt >= 28 || this.wasPinching;
        if ((dispatchDist > 2.2 || this.wasPinching) && canHitTest) {
          this.lastHitTestAt = now;
          this.lastDispatchedX = this.x;
          this.lastDispatchedY = this.y;
          const hoverEl = document.elementFromPoint(this.x, this.y) || document.body;

          const interactive = hoverEl && hoverEl.closest
            ? hoverEl.closest("button, .btn, .win-btn, .pet-dog, .tech-stack-toggle, .tech-badge, .chip, select")
            : null;
          if (interactive !== this.lastHoverEl) {
            if (this.lastHoverEl) this.lastHoverEl.classList.remove("virtual-hover");
            this.lastHoverEl = interactive;
            if (this.lastHoverEl) this.lastHoverEl.classList.add("virtual-hover");
          }

          if (hoverEl) {
            hoverEl.dispatchEvent(
              new MouseEvent("mousemove", {
                bubbles: true,
                cancelable: false,
                view: window,
                clientX: this.x,
                clientY: this.y,
                buttons: this.wasPinching ? 1 : 0,
              })
            );
          }
        }
      }
    }

    this.renderRipples(now);
    const dotMoving = this.dotActive && Math.hypot(this.dotTargetX - this.dotX, this.dotTargetY - this.dotY) > 0.35;
    if (this.visible || this.ripples.length > 0 || this.trailDots.length > 0 || this.hadRipples || dotMoving) {
      this._rafId = requestAnimationFrame(this.update);
    }
  }

  renderRipples(now = performance.now()) {
    if (!this.ctx || !this.canvas) return;
    if (this.ripples.length === 0 && this.trailDots.length === 0) {
      if (this.hadRipples) {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        this.hadRipples = false;
      }
      return;
    }
    this.hadRipples = true;

    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

    // Crisp brief white-circle cursor traces fading smoothly one after the next
    for (let i = this.trailDots.length - 1; i >= 0; i--) {
      const d = this.trailDots[i];
      const age = now - d.bornAt;
      if (age >= d.lifeMs) {
        this.trailDots.splice(i, 1);
        continue;
      }
      const p = age / d.lifeMs;
      const r = d.radius * (1.0 + p * 0.55);
      const alpha = (1.0 - p) * (1.0 - p) * 0.72;
      this.ctx.beginPath();
      this.ctx.arc(d.x, d.y, r, 0, Math.PI * 2);
      this.ctx.fillStyle = "#ffffff";
      this.ctx.globalAlpha = alpha;
      this.ctx.fill();
    }

    for (let i = this.ripples.length - 1; i >= 0; i--) {
      const r = this.ripples[i];
      r.radius += r.speed;
      const progress = r.radius / r.maxRadius;
      const currentAlpha = r.alpha * (1 - progress);

      if (progress >= 1 || currentAlpha <= 0.01) {
        this.ripples.splice(i, 1);
        continue;
      }

      this.ctx.beginPath();
      this.ctx.arc(r.x, r.y, r.radius, 0, Math.PI * 2);
      this.ctx.strokeStyle = r.color;
      this.ctx.globalAlpha = currentAlpha;
      this.ctx.lineWidth = r.lineWidth * (1 - progress * 0.5);
      this.ctx.stroke();

      if (r.radius > 16) {
        this.ctx.beginPath();
        this.ctx.arc(r.x, r.y, r.radius * 0.65, 0, Math.PI * 2);
        this.ctx.globalAlpha = currentAlpha * 0.4;
        this.ctx.lineWidth = 1.0;
        this.ctx.stroke();
      }
    }
    this.ctx.globalAlpha = 1.0;
  }
}

window.VirtualCursor = VirtualCursor;
