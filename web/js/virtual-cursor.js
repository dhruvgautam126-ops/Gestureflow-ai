/**
 * GestureFlow AI — Virtual Cursor & Water Ripples
 * Precision stabilized browser cursor with ballistic response, pre-pinch
 * stabilization, real DOM hover/drag synthesis, and concentric ripples.
 */
class VirtualCursor {
  constructor() {
    this.cursorEl = document.getElementById("virtual-cursor");
    this.dwellCircle = document.querySelector(".dwell-progress");
    this.circumference = 2 * Math.PI * 16; // r=16 => 100.53

    // Cursor state
    this.x = window.innerWidth / 2;
    this.y = window.innerHeight / 2;
    this.targetX = this.x;
    this.targetY = this.y;
    this.visible = false;

    // Stabilization & smoothing parameters
    this.smoothing = 0.72; // kept for compatibility; dt-normalized curve used below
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
    this.pinchRatio = 1.0;
    this.currentGesture = "NONE";
    this.followRate = 14.0;

    // DOM hover / drag synthesis
    this.dragTarget = null;
    this.dragStartX = 0;
    this.dragStartY = 0;
    this.lastHoverEl = null;
    this.lastDispatchedX = this.x;
    this.lastDispatchedY = this.y;

    // Ripple & wake particle canvas
    this.canvas = document.getElementById("water-ripples-canvas");
    this.ctx = this.canvas ? this.canvas.getContext("2d") : null;
    this.ripples = [];
    this.lastWakeAt = 0;
    this.lastFrameTime = performance.now();

    this.initRipples();

    this.update = this.update.bind(this);
    requestAnimationFrame(this.update);
  }

  initRipples() {
    if (!this.canvas) return;
    const resize = () => {
      this.canvas.width = window.innerWidth;
      this.canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", resize);
    resize();

    // Also add subtle ripples on real mouse clicks
    window.addEventListener("mousedown", (e) => {
      if (!e.isTrusted) return;
      this.createRipple(e.clientX, e.clientY, { radius: 8, maxRadius: 72, speed: 3.1, alpha: 0.55 });
    });
  }

  /**
   * Maps stabilized normalized camera coords into viewport coordinates.
   * Compatible fallback if called directly without full landmark array.
   */
  setHandTarget(normX, normY, isMirrored = true, pinchRatio = 1.0) {
    this.show();

    const mx = isMirrored ? 1.0 - normX : normX;
    const my = normY;

    // Initialize anchor cleanly after hand re-entry
    const now = performance.now();
    if (!this.hasFilteredAnchor || now - this.lastHandSeenAt > 360) {
      this.filteredNormX = mx;
      this.filteredNormY = my;
      this.hasFilteredAnchor = true;
    }
    this.lastHandSeenAt = now;

    // Radial micro-deadzone + pre-pinch stabilization during thumb-index squeeze
    const dxNorm = mx - this.filteredNormX;
    const dyNorm = my - this.filteredNormY;
    const distNorm = Math.hypot(dxNorm, dyNorm);

    const prePinchDamp = !this.isPinching && pinchRatio < 0.62;
    const deadzone = prePinchDamp ? 0.0058 : 0.0020;

    let stepRate = 16.0;
    if (distNorm > deadzone) {
      // Excess beyond deadzone avoids sudden edge jump
      const ratio = (distNorm - deadzone) / distNorm;
      const effDx = dxNorm * ratio;
      const effDy = dyNorm * ratio;

      // Ballistic gain: fine micro-aim (< 0.015) vs fast sweep (> 0.03)
      const speedNorm = Math.hypot(effDx, effDy);
      let gainScale = 1.0;
      if (prePinchDamp) {
        gainScale = 0.44;
        stepRate = 6.5;
      } else if (speedNorm < 0.010) {
        gainScale = 0.72;
        stepRate = 10.5;
      } else if (speedNorm > 0.030) {
        gainScale = Math.min(1.38, 1.0 + (speedNorm - 0.030) * 6.5);
        stepRate = 24.0;
      } else {
        stepRate = 16.5;
      }

      this.filteredNormX = Math.max(0.0, Math.min(1.0, this.filteredNormX + effDx * gainScale));
      this.filteredNormY = Math.max(0.0, Math.min(1.0, this.filteredNormY + effDy * gainScale));
    } else if (prePinchDamp) {
      stepRate = 6.0;
    }
    this.followRate = stepRate;

    // Remap active comfort box [margin .. 1 - margin] -> [0 .. 1]
    const activeW = 1.0 - 2.0 * this.marginX;
    const activeH = 1.0 - 2.0 * this.marginY;
    const boxX = (this.filteredNormX - this.marginX) / activeW;
    const boxY = (this.filteredNormY - this.marginY) / activeH;

    // Subtle overall sensitivity curve around center
    const scaledX = (boxX - 0.5) * this.gain + 0.5;
    const scaledY = (boxY - 0.5) * this.gain + 0.5;

    const screenX = Math.max(4, Math.min(window.innerWidth - 4, scaledX * window.innerWidth));
    const screenY = Math.max(4, Math.min(window.innerHeight - 4, scaledY * window.innerHeight));

    this.targetX = screenX;
    this.targetY = screenY;
  }

  /**
   * Full MediaPipe hand update: hybrid tip+knuckle anchor + pose lock.
   */
  updateFromHand(landmarks, evalResult, isMirrored = true, now = performance.now()) {
    if (!landmarks || landmarks.length < 21) return;

    // Hybrid index anchor eliminates last-joint flexion jitter when aiming/pinching
    const tip = landmarks[8];
    const pip = landmarks[6];
    const anchorX = tip.x * 0.72 + pip.x * 0.28;
    const anchorY = tip.y * 0.72 + pip.y * 0.28;

    const gesture = evalResult ? evalResult.gesture : "UNKNOWN";
    const isPinching = Boolean(evalResult && evalResult.isPinching);
    const pinchRatio = evalResult && typeof evalResult.pinchRatio === "number" ? evalResult.pinchRatio : 1.0;

    // Lock cursor during click/scroll poses so fingers curling doesn't yank aim off target
    let canMove = false;
    if (gesture === "POINTING" || isPinching) {
      canMove = true;
      this.unknownGraceFrames = 0;
    } else if (gesture === "UNKNOWN" && this.unknownGraceFrames < 1 && now - this.lastHandSeenAt < 180) {
      // 1-frame grace keeps rapid sweep continuity if classifier blinks
      canMove = true;
      this.unknownGraceFrames += 1;
    } else {
      this.unknownGraceFrames = 0;
    }

    if (canMove) {
      this.setHandTarget(anchorX, anchorY, isMirrored, pinchRatio);
    } else {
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
    this.cursorEl.classList.toggle(
      "mode-locked",
      !isPinching && gesture !== "POINTING" && gesture !== "OPEN HAND"
    );

    const innerRing = this.cursorEl.querySelector(".cursor-inner-ring");
    if (innerRing && !isPinching) {
      const clampedRatio = Math.max(0.4, Math.min(1.4, pinchRatio || 1.0));
      const scale = 0.74 + clampedRatio * 0.32;
      innerRing.style.transform = `scale(${scale.toFixed(2)})`;
    } else if (innerRing && isPinching) {
      innerRing.style.transform = "scale(0.68)";
    }
  }

  /**
   * Emits mousedown -> mousemove -> mouseup (+ tap-pinch click) for native 3D orbit & window dragging.
   */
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

        // Quick stationary pinch counts as an intentional tap-click on buttons/cards
        const isCanvas = target.id === "jellyfish-canvas";
        if (!isCanvas && movedDist < 16 && holdMs < 480) {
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
    const offset = this.circumference * (1 - clamped);
    this.dwellCircle.style.strokeDashoffset = offset;
  }

  dispatchClick(type = "left", x = null, y = null) {
    const cx = x ?? this.x;
    const cy = y ?? this.y;

    const target = document.elementFromPoint(cx, cy) || document.body;

    if (type === "left" || type === "double") {
      const rippleColor = type === "left" ? "#00f0ff" : "#b84dff";
      this.createRipple(cx, cy, { radius: 10, maxRadius: 100, speed: 4.0, color: rippleColor, alpha: 0.85 });

      if (target) {
        target.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));
        target.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));
        target.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));

        if (type === "double") {
          target.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 0 }));
        }
      }
    } else if (type === "right") {
      this.createRipple(cx, cy, { radius: 10, maxRadius: 90, speed: 3.6, color: "#0088ff", alpha: 0.8 });
      if (target) {
        target.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy, button: 2 }));
      }
    }
  }

  show() {
    if (!this.visible && this.cursorEl) {
      this.visible = true;
      this.cursorEl.classList.remove("hidden");
    }
  }

  hide() {
    if (this.visible && this.cursorEl) {
      this.visible = false;
      this.cursorEl.classList.add("hidden");
    }
    this.hasFilteredAnchor = false;
    if (this.wasPinching) {
      this.syncPinchInteraction(false, performance.now());
    }
    if (this.lastHoverEl) {
      this.lastHoverEl.classList.remove("virtual-hover");
      this.lastHoverEl = null;
    }
  }

  createRipple(x, y, options = {}) {
    if (!this.ctx) return;
    this.ripples.push({
      x,
      y,
      radius: options.radius || 8,
      maxRadius: options.maxRadius || 78,
      speed: options.speed || 3.0,
      color: options.color || "#00f0ff",
      alpha: options.alpha || 0.75,
      lineWidth: options.lineWidth || 2.0,
    });
  }

  update(now = performance.now()) {
    requestAnimationFrame(this.update);

    const dt = Math.max(0.001, Math.min(0.05, (now - this.lastFrameTime) / 1000));
    this.lastFrameTime = now;

    // Frame-rate independent exponential smoothing
    const alpha = 1.0 - Math.exp(-this.followRate * dt);
    const prevX = this.x;
    const prevY = this.y;
    this.x += (this.targetX - this.x) * alpha;
    this.y += (this.targetY - this.y) * alpha;

    const frameSpeed = Math.hypot(this.x - prevX, this.y - prevY);

    if (this.cursorEl && this.visible) {
      this.cursorEl.style.left = `${this.x}px`;
      this.cursorEl.style.top = `${this.y}px`;

      // Subtle wake droplet when gliding fast across screen
      if (frameSpeed > 14 && now - this.lastWakeAt > 65) {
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

      // Emit synthetic mousemove on real DOM changes so hover + 3D orbit + dog follow seamlessly
      const dispatchDist = Math.hypot(this.x - this.lastDispatchedX, this.y - this.lastDispatchedY);
      if (dispatchDist > 0.6 || this.wasPinching) {
        this.lastDispatchedX = this.x;
        this.lastDispatchedY = this.y;
        const hoverEl = document.elementFromPoint(this.x, this.y) || document.body;

        const interactive = hoverEl && hoverEl.closest
          ? hoverEl.closest("button, .btn, .win-btn, .pet-dog, .stack-header, .tech-item, .chip")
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

    this.renderRipples();
  }

  renderRipples() {
    if (!this.ctx || !this.canvas) return;

    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);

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
