/**
 * GestureFlow AI â€” Virtual Cursor & Water Ripples
 * - Renders a sleek floating liquid bubble cursor over the website
 * - Smooth exponential interpolation (LERP) from index fingertip
 * - Maps normalized webcam coordinates to full screen with configurable Gain & Deadzone
 * - Dispatches synthetic DOM events (pointerdown, pointerup, click, contextmenu, wheel)
 * - Renders interactive water caustics and ripples canvas!
 */

class VirtualCursor {
  constructor() {
    this.cursorEl = document.getElementById("virtual-cursor");
    this.labelEl = document.getElementById("cursor-label");
    this.dwellFillEl = document.getElementById("cursor-dwell-fill");
    this.ripplesCanvas = document.getElementById("water-ripples-canvas");

    // Coordinates
    this.x = window.innerWidth / 2;
    this.y = window.innerHeight / 2;
    this.targetX = this.x;
    this.targetY = this.y;

    // Tuning Parameters
    this.gain = 1.8;
    this.smoothing = 0.45;
    this.isActive = false;
    this.isPinching = false;
    this.currentGesture = "UNKNOWN";

    // Ripples state
    this.ripples = [];
    this.initRipples();

    // Start Cursor Update Loop
    this.update = this.update.bind(this);
    requestAnimationFrame(this.update);
  }

  show() {
    this.isActive = true;
    window.virtualCursorActive = true;
    if (this.cursorEl) this.cursorEl.classList.remove("hidden");
  }

  hide() {
    this.isActive = false;
    window.virtualCursorActive = false;
    if (this.cursorEl) this.cursorEl.classList.add("hidden");
  }

  setHandTarget(normX, normY) {
    this.show();

    // Invert X because camera is mirrored
    const mirroredX = 1.0 - normX;

    // Apply cursor gain from center [0.5, 0.5]
    const centeredX = (mirroredX - 0.5) * this.gain + 0.5;
    const centeredY = (normY - 0.5) * this.gain + 0.5;

    // Clamp to window bounds
    const screenX = Math.max(0, Math.min(window.innerWidth, centeredX * window.innerWidth));
    const screenY = Math.max(0, Math.min(window.innerHeight, centeredY * window.innerHeight));

    this.targetX = screenX;
    this.targetY = screenY;

    // Also tell Pet Dog to follow the hand cursor!
    if (window.petDog) {
      window.petDog.setTarget(this.x, this.y);
    }
  }

  setGestureState(gesture, isPinching, pinchRatio) {
    this.currentGesture = gesture;
    this.isPinching = isPinching;

    if (this.labelEl) {
      this.labelEl.textContent = gesture;
    }

    if (this.cursorEl) {
      if (isPinching) this.cursorEl.classList.add("pinching");
      else this.cursorEl.classList.remove("pinching");
    }
  }

  updateDwellCircle(progress) {
    if (!this.dwellFillEl) return;
    const circumference = 113.1; // 2 * PI * 18
    const offset = circumference * (1.0 - progress);
    this.dwellFillEl.style.strokeDashoffset = offset;
  }

  /**
   * Dispatch synthetic DOM click on underlying element
   */
  dispatchClick(buttonType = "left") {
    if (!this.isActive) return;

    // Visual feedback
    if (this.cursorEl) {
      this.cursorEl.classList.add("clicking");
      setTimeout(() => this.cursorEl.classList.remove("clicking"), 200);
    }

    // Spawn water ripple
    this.createRipple(this.x, this.y);

    // Audio chime
    if (window.audioEngine) {
      if (buttonType === "right") window.audioEngine.playGestureTone("rightClick");
      else if (buttonType === "double") window.audioEngine.playGestureTone("doubleClick");
      else window.audioEngine.playGestureTone("click");
    }

    // Identify target element under virtual cursor
    const element = document.elementFromPoint(this.x, this.y);
    if (!element) return;

    if (buttonType === "left") {
      element.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, clientX: this.x, clientY: this.y }));
      element.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, clientX: this.x, clientY: this.y }));
      element.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, clientX: this.x, clientY: this.y }));
      element.click();
    } else if (buttonType === "right") {
      element.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, clientX: this.x, clientY: this.y }));
    } else if (buttonType === "double") {
      element.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, clientX: this.x, clientY: this.y }));
    }
  }

  /**
   * Main LERP Animation Loop
   */
  update() {
    requestAnimationFrame(this.update);

    // Exponential smoothing
    const factor = Math.max(0.05, Math.min(0.95, 1.0 - this.smoothing));
    this.x += (this.targetX - this.x) * factor;
    this.y += (this.targetY - this.y) * factor;

    if (this.cursorEl && this.isActive) {
      this.cursorEl.style.left = `${this.x}px`;
      this.cursorEl.style.top = `${this.y}px`;
    }

    this.renderRipples();
  }

  /* Water Ripples Simulation */
  initRipples() {
    if (!this.ripplesCanvas) return;
    this.rCtx = this.ripplesCanvas.getContext("2d");
    const resize = () => {
      this.ripplesCanvas.width = window.innerWidth;
      this.ripplesCanvas.height = window.innerHeight;
    };
    window.addEventListener("resize", resize);
    resize();
  }

  createRipple(x, y, maxRadius = 55) {
    this.ripples.push({
      x: x,
      y: y,
      radius: 4,
      maxRadius: maxRadius,
      opacity: 0.8,
      speed: 2.2,
    });
  }

  renderRipples() {
    if (!this.rCtx || this.ripples.length === 0) return;
    const ctx = this.rCtx;
    ctx.clearRect(0, 0, this.ripplesCanvas.width, this.ripplesCanvas.height);

    for (let i = this.ripples.length - 1; i >= 0; i--) {
      const r = this.ripples[i];
      r.radius += r.speed;
      r.opacity *= 0.94;

      ctx.beginPath();
      ctx.arc(r.x, r.y, r.radius, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(131, 232, 255, ${r.opacity})`;
      ctx.lineWidth = 1.8;
      ctx.stroke();

      if (r.opacity < 0.02 || r.radius >= r.maxRadius) {
        this.ripples.splice(i, 1);
      }
    }
  }
}

// Global instance
window.VirtualCursor = VirtualCursor;
