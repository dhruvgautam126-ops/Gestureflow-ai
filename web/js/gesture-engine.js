/**
 * GestureFlow AI — Unified Web Gesture Recognition Engine
 * Synced with Desktop 3D pose controls: palm-anchored pointing, Thumb-Tap Left Click,
 * Victory V (PEACE) Right Click, Vertical Blade APP SWITCH, anti-overlap cooldowns & Dwell Click.
 */

class GestureEngine {
  constructor() {
    this.PINCH_DOWN_RATIO = 0.40;
    this.PINCH_UP_RATIO = 0.58;
    this.DWELL_RADIUS_PX = 18;
    this.DWELL_DURATION_SEC = 1.1;

    this.ACTION_COOLDOWN_MS = 280;
    this.NEUTRAL_RESET_FRAMES = 2;
    this.CONFIRM_FRAMES = 3;
    this.THUMB_TAP_CONFIRM_FRAMES = 2;
    this.APP_SWITCH_TRIGGER_NORM = 0.068;
    this.APP_SWITCH_COOLDOWN_MS = 260;

    this.isPinching = false;
    this.lastGesture = "UNKNOWN";
    this.stableGesture = "UNKNOWN";
    this.gestureHistory = [];
    this.historySize = 4;

    this.pendingActionGesture = "UNKNOWN";
    this.pendingActionHits = 0;
    this.firedActionGesture = "UNKNOWN";
    this.neutralResetHits = this.NEUTRAL_RESET_FRAMES;
    this.lastActionAt = 0;

    this.appSwitchHits = 0;
    this.appSwitchAnchorX = null;
    this.lastAppSwitchAt = 0;

    this.dwellAnchor = null;
    this.dwellStartTime = null;
    this.dwellFired = false;
    this.dwellProgress = 0.0;
    this.dwellEnabled = true;

    this.scrollMode = "page";
    this.pageScrollAccum = 0.0;
    this.lastPageScrollAt = 0;
    this.prevScrollY = null;

    this.onGestureDetected = null;
    this.onPinchChange = null;
    this.onClickAction = null;
    this.onScrollAction = null;
    this.onDwellProgress = null;
    this.onActionGesture = null;
    this.onAppSwitchAction = null;
    this.onPickedGesture = null;
  }

  evaluate(landmarks, worldLandmarks = null, isMirrored = true, handedness = "Right") {
    if (!landmarks || landmarks.length < 21) {
      this._resetTransient();
      return { gesture: "UNKNOWN", rawGesture: "UNKNOWN", pinchRatio: 1.0, isPinching: false };
    }

    const now = performance.now();
    const lm = landmarks;
    const pts3d = worldLandmarks && worldLandmarks.length >= 21 ? worldLandmarks : lm;
    const palmWidth =
      Math.hypot(pts3d[5].x - pts3d[17].x, pts3d[5].y - pts3d[17].y, (pts3d[5].z || 0) - (pts3d[17].z || 0)) || 0.1;
    const palmScale = Math.hypot(lm[9].x - lm[0].x, lm[9].y - lm[0].y, (lm[9].z || 0) - (lm[0].z || 0)) || 0.1;

    const pinchDist = Math.hypot(pts3d[4].x - pts3d[8].x, pts3d[4].y - pts3d[8].y, (pts3d[4].z || 0) - (pts3d[8].z || 0));
    const pinchRatio = Math.max(0.0, Math.min(2.5, pinchDist / palmWidth));

    if (!this.isPinching && pinchRatio <= this.PINCH_DOWN_RATIO) {
      this.isPinching = true;
      if (this.onPinchChange) this.onPinchChange(true, pinchRatio);
    } else if (this.isPinching && pinchRatio >= this.PINCH_UP_RATIO) {
      this.isPinching = false;
      this.lastActionAt = now;
      if (this.onPinchChange) this.onPinchChange(false, pinchRatio);
    }

    const isExtended = {
      thumb: this.isThumbExtended(lm, pts3d, palmWidth),
      index: this.isFingerExtended(pts3d, 8, 6, 5),
      middle: this.isFingerExtended(pts3d, 12, 10, 9),
      ring: this.isFingerExtended(pts3d, 16, 14, 13),
      pinky: this.isFingerExtended(pts3d, 20, 18, 17),
    };

    const palm2d = Math.hypot(lm[5].x - lm[17].x, lm[5].y - lm[17].y);
    const thumbUp = lm[4].y <= lm[2].y - 0.04 && lm[4].y <= lm[5].y - 0.03;
    const knuckleDy = lm[17].y - lm[5].y;
    const knuckleDx = Math.abs(lm[17].x - lm[5].x);
    const knucklesVertical = knuckleDy >= Math.max(0.05, knuckleDx * 1.25);

    const v1x = pts3d[5].x - pts3d[0].x;
    const v1y = pts3d[5].y - pts3d[0].y;
    const v1z = (pts3d[5].z || 0) - (pts3d[0].z || 0);
    const v2x = pts3d[17].x - pts3d[0].x;
    const v2y = pts3d[17].y - pts3d[0].y;
    const v2z = (pts3d[17].z || 0) - (pts3d[0].z || 0);
    const nx = v1y * v2z - v1z * v2y;
    const ny = v1z * v2x - v1x * v2z;
    const nz = v1x * v2y - v1y * v2x;
    const nLen = Math.hypot(nx, ny, nz) || 1e-6;
    const sidewaysPalm = Math.abs(nx / nLen) >= 0.58;
    const tipsTowardCam = ((pts3d[12].z || 0) - (pts3d[9].z || 0)) <= -0.020;

    let rawGesture = "UNKNOWN";

    if (pinchRatio <= 0.44 && isExtended.middle && isExtended.ring && isExtended.pinky) {
      rawGesture = "OK SIGN";
    } else if (this.isPinching && !isExtended.middle && !isExtended.ring && !isExtended.pinky) {
      rawGesture = "PINCH";
    } else if (
      isExtended.index &&
      isExtended.middle &&
      isExtended.ring &&
      isExtended.pinky &&
      isExtended.thumb &&
      thumbUp &&
      knucklesVertical &&
      (sidewaysPalm || tipsTowardCam)
    ) {
      rawGesture = "APP SWITCH";
    } else if (isExtended.index && isExtended.middle && isExtended.ring && isExtended.pinky) {
      rawGesture = "OPEN HAND";
    } else if (isExtended.index && isExtended.middle && isExtended.ring && !isExtended.pinky) {
      rawGesture = "THREE FINGERS";
    } else if (isExtended.index && isExtended.middle && !isExtended.ring && !isExtended.pinky) {
      rawGesture = "PEACE";
    } else if (isExtended.index && !isExtended.middle && !isExtended.ring && isExtended.pinky) {
      rawGesture = "ROCK ON";
    } else if (!isExtended.index && !isExtended.middle && !isExtended.ring && isExtended.pinky && isExtended.thumb) {
      rawGesture = "SHAKA";
    } else if (
      this.isThumbTapOnIndex(lm, pts3d, palmWidth, palm2d, isExtended) &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "THUMB TAP";
    } else if (isExtended.index && !isExtended.middle && !isExtended.ring && !isExtended.pinky) {
      rawGesture = "POINTING";
    } else if (
      this.isThumbUp(lm, palmScale) &&
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "THUMBS UP";
    } else if (
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "CLOSED FIST";
    }

    this.gestureHistory.push(rawGesture);
    if (this.gestureHistory.length > this.historySize) {
      this.gestureHistory.shift();
    }

    const counts = {};
    for (const g of this.gestureHistory) {
      counts[g] = (counts[g] || 0) + 1;
    }
    let mostFrequent = "UNKNOWN";
    let maxCount = 0;
    for (const [g, count] of Object.entries(counts)) {
      if (count > maxCount) {
        maxCount = count;
        mostFrequent = g;
      }
    }

    if (maxCount >= 2) {
      this.stableGesture = mostFrequent;
    }

    const immediateGesture =
      rawGesture === "POINTING" || rawGesture === "PINCH" || rawGesture === "THUMB TAP" || rawGesture === "APP SWITCH"
        ? rawGesture
        : this.stableGesture;

    const palmAnchor = this.palmCenter(lm);

    // Horizontal App Switcher (Vertical sideways blade palm)
    if (!this.isPinching && rawGesture === "APP SWITCH") {
      this.appSwitchHits += 1;
      const anchorX = isMirrored ? 1.0 - palmAnchor.x : palmAnchor.x;
      if (this.appSwitchHits >= 2) {
        if (this.appSwitchAnchorX === null) {
          this.appSwitchAnchorX = anchorX;
        } else {
          const dx = anchorX - this.appSwitchAnchorX;
          if (Math.abs(dx) >= this.APP_SWITCH_TRIGGER_NORM && now - this.lastAppSwitchAt >= this.APP_SWITCH_COOLDOWN_MS) {
            this.lastAppSwitchAt = now;
            this.lastActionAt = now;
            this.appSwitchAnchorX = anchorX;
            const forward = dx > 0;
            this._emitPicked("APP SWITCH", forward ? "Switch Right ->" : "<- Switch Left");
            if (this.onAppSwitchAction) this.onAppSwitchAction(forward);
          }
        }
      }
    } else {
      this.appSwitchHits = 0;
      this.appSwitchAnchorX = null;
    }

    // Open-hand vertical palm scroll (1-Slide page step OR smooth continuous)
    if (this.stableGesture === "OPEN HAND" && rawGesture !== "APP SWITCH") {
      const palmY = palmAnchor.y;
      if (this.prevScrollY !== null) {
        const dyNorm = palmY - this.prevScrollY;
        if (this.scrollMode === "page") {
          this.pageScrollAccum += dyNorm;
          if (Math.abs(this.pageScrollAccum) >= 0.048 && now - this.lastPageScrollAt >= 260) {
            const stepY = Math.round(window.innerHeight * 0.72) * (this.pageScrollAccum < 0 ? -1 : 1);
            this.pageScrollAccum = 0.0;
            this.lastPageScrollAt = now;
            if (this.onScrollAction) {
              this.onScrollAction(stepY);
              this._emitPicked("OPEN HAND", stepY < 0 ? "Scroll Up (1 Slide)" : "Scroll Down (1 Slide)");
            }
          }
        } else {
          const rawDelta = dyNorm * window.innerHeight * 2.0;
          const deltaY = Math.max(-110, Math.min(110, rawDelta));
          if (Math.abs(deltaY) > 3.5 && this.onScrollAction) {
            this.onScrollAction(deltaY);
            this._emitPicked("OPEN HAND", deltaY < 0 ? "Scroll Up" : "Scroll Down");
          }
        }
      }
      this.prevScrollY = palmY;
    } else {
      this.prevScrollY = null;
      this.pageScrollAccum = 0.0;
    }

    // Discrete anti-overlap click & action state machine
    const clickCandidate =
      rawGesture === "THUMB TAP" ? "THUMB TAP" : this.stableGesture;
    const neutralSet = new Set(["POINTING", "OPEN HAND", "CLOSED FIST", "APP SWITCH"]);

    if (neutralSet.has(clickCandidate)) {
      this.neutralResetHits += 1;
      if (this.neutralResetHits >= this.NEUTRAL_RESET_FRAMES) {
        this.firedActionGesture = "UNKNOWN";
      }
      this.pendingActionGesture = clickCandidate;
      this.pendingActionHits = 0;
    } else if (clickCandidate !== "UNKNOWN" && clickCandidate !== "PINCH") {
      this.neutralResetHits = 0;
      if (clickCandidate === this.pendingActionGesture) {
        this.pendingActionHits += 1;
      } else {
        this.pendingActionGesture = clickCandidate;
        this.pendingActionHits = 1;
      }

      const requiredHits = clickCandidate === "THUMB TAP" ? this.THUMB_TAP_CONFIRM_FRAMES : this.CONFIRM_FRAMES;
      const cooldownOk = now - this.lastActionAt >= this.ACTION_COOLDOWN_MS;
      if (
        this.pendingActionHits >= requiredHits &&
        cooldownOk &&
        this.firedActionGesture === "UNKNOWN" &&
        !this.isPinching
      ) {
        this.firedActionGesture = clickCandidate;
        this.lastActionAt = now;
        this._dispatchAction(clickCandidate);
      }
    }

    if (immediateGesture !== this.lastGesture) {
      this.lastGesture = immediateGesture;
      if (this.onGestureDetected) {
        this.onGestureDetected(immediateGesture);
      }
    }

    return {
      gesture: immediateGesture,
      stableGesture: this.stableGesture,
      rawGesture,
      pinchRatio,
      isPinching: this.isPinching,
      indexTip: lm[8],
      palmCenter: palmAnchor,
      wrist: lm[0],
    };
  }

  _dispatchAction(gesture) {
    if (gesture === "THUMB TAP" || gesture === "THUMBS UP") {
      this._emitPicked(gesture, "Left click");
      if (this.onClickAction) this.onClickAction("left");
    } else if (gesture === "PEACE") {
      this._emitPicked("PEACE", "Right click (V)");
      if (this.onClickAction) this.onClickAction("right");
    } else if (gesture === "THREE FINGERS") {
      this._emitPicked("THREE FINGERS", "Middle click");
      if (this.onClickAction) this.onClickAction("middle");
    } else if (gesture === "ROCK ON") {
      this._emitPicked("ROCK ON", "Double click");
      if (this.onClickAction) this.onClickAction("double");
    } else if (gesture === "SHAKA") {
      this._emitPicked("SHAKA", "Pause / Resume");
      if (this.onActionGesture) this.onActionGesture("TOGGLE_PAUSE");
    } else if (gesture === "OK SIGN") {
      this._emitPicked("OK SIGN", "Mute / Unmute");
      if (this.onActionGesture) this.onActionGesture("TOGGLE_MUTE");
    }
  }

  _emitPicked(gesture, actionText) {
    if (this.onPickedGesture) {
      this.onPickedGesture(gesture, actionText);
    }
  }

  _resetTransient() {
    this.gestureHistory = [];
    this.pendingActionHits = 0;
    this.pendingActionGesture = "UNKNOWN";
    this.firedActionGesture = "UNKNOWN";
    this.neutralResetHits = this.NEUTRAL_RESET_FRAMES;
    this.appSwitchHits = 0;
    this.appSwitchAnchorX = null;
    this.prevScrollY = null;
    this.pageScrollAccum = 0.0;
  }

  palmCenter(lm) {
    const idxs = [0, 5, 9, 13, 17];
    let sx = 0;
    let sy = 0;
    for (const i of idxs) {
      sx += lm[i].x;
      sy += lm[i].y;
    }
    return { x: sx / 5.0, y: sy / 5.0 };
  }

  _pointSegmentDistAndT(px, py, pz, ax, ay, az, bx, by, bz) {
    const sx = bx - ax;
    const sy = by - ay;
    const sz = bz - az;
    const lenSq = sx * sx + sy * sy + sz * sz;
    if (lenSq < 1e-9) {
      return { dist: Math.hypot(px - ax, py - ay, pz - az), t: 0 };
    }
    const rawT = ((px - ax) * sx + (py - ay) * sy + (pz - az) * sz) / lenSq;
    const t = Math.max(0, Math.min(1, rawT));
    const cx = ax + t * sx;
    const cy = ay + t * sy;
    const cz = az + t * sz;
    return { dist: Math.hypot(px - cx, py - cy, pz - cz), t };
  }

  isThumbTapOnIndex(lm, pts3d, palmWidth, palm2d, isExtended) {
    if (!isExtended.index) return false;
    const seg3 = this._pointSegmentDistAndT(
      pts3d[4].x, pts3d[4].y, pts3d[4].z || 0,
      pts3d[6].x, pts3d[6].y, pts3d[6].z || 0,
      pts3d[8].x, pts3d[8].y, pts3d[8].z || 0
    );
    const ratio3 = seg3.dist / palmWidth;
    const d7_3 = Math.hypot(pts3d[4].x - pts3d[7].x, pts3d[4].y - pts3d[7].y, (pts3d[4].z || 0) - (pts3d[7].z || 0));
    const d9_3 = Math.hypot(pts3d[4].x - pts3d[9].x, pts3d[4].y - pts3d[9].y, (pts3d[4].z || 0) - (pts3d[9].z || 0));
    const tap3d = ratio3 <= 0.38 && seg3.t >= 0.12 && d7_3 <= d9_3 * 1.12;
    if (tap3d) return true;

    if (palm2d >= 0.04 && ratio3 <= 0.52) {
      const seg2 = this._pointSegmentDistAndT(
        lm[4].x, lm[4].y, 0,
        lm[6].x, lm[6].y, 0,
        lm[8].x, lm[8].y, 0
      );
      const ratio2 = seg2.dist / palm2d;
      const d7_2 = Math.hypot(lm[4].x - lm[7].x, lm[4].y - lm[7].y);
      const d9_2 = Math.hypot(lm[4].x - lm[9].x, lm[4].y - lm[9].y);
      return ratio2 <= 0.30 && seg2.t >= 0.12 && d7_2 <= d9_2 * 1.15;
    }
    return false;
  }

  /**
   * Tilt-invariant 3D finger extension test using joint straightness + radial reach
   */
  isFingerExtended(lm, tipIdx, pipIdx, mcpIdx) {
    const tip = lm[tipIdx];
    const pip = lm[pipIdx];
    const dip = lm[tipIdx - 1];
    const mcp = lm[mcpIdx];
    const wrist = lm[0];

    const v1x = pip.x - mcp.x;
    const v1y = pip.y - mcp.y;
    const v1z = (pip.z || 0) - (mcp.z || 0);
    const v2x = tip.x - pip.x;
    const v2y = tip.y - pip.y;
    const v2z = (tip.z || 0) - (pip.z || 0);
    const mag1 = Math.hypot(v1x, v1y, v1z) || 1e-6;
    const mag2 = Math.hypot(v2x, v2y, v2z) || 1e-6;
    const cosAngle = (v1x * v2x + v1y * v2y + v1z * v2z) / (mag1 * mag2);

    const dipCos = (() => {
      const a1x = pip.x - dip.x;
      const a1y = pip.y - dip.y;
      const a1z = (pip.z || 0) - (dip.z || 0);
      const a2x = tip.x - dip.x;
      const a2y = tip.y - dip.y;
      const a2z = (tip.z || 0) - (dip.z || 0);
      const am1 = Math.hypot(a1x, a1y, a1z) || 1e-6;
      const am2 = Math.hypot(a2x, a2y, a2z) || 1e-6;
      return -(a1x * a2x + a1y * a2y + a1z * a2z) / (am1 * am2);
    })();

    const dTip = Math.hypot(tip.x - wrist.x, tip.y - wrist.y, (tip.z || 0) - (wrist.z || 0));
    const dPip = Math.hypot(pip.x - wrist.x, pip.y - wrist.y, (pip.z || 0) - (wrist.z || 0));
    return dTip > dPip * 1.04 && cosAngle > 0.25 && dipCos > 0.15;
  }

  isThumbExtended(lm, pts3d, palmWidth) {
    const dPinky = Math.hypot(pts3d[4].x - pts3d[17].x, pts3d[4].y - pts3d[17].y, (pts3d[4].z || 0) - (pts3d[17].z || 0));
    const dIndex = Math.hypot(pts3d[4].x - pts3d[5].x, pts3d[4].y - pts3d[5].y, (pts3d[4].z || 0) - (pts3d[5].z || 0));
    const dIpPinky = Math.hypot(pts3d[3].x - pts3d[17].x, pts3d[3].y - pts3d[17].y, (pts3d[3].z || 0) - (pts3d[17].z || 0));
    return dPinky > palmWidth * 0.68 && dPinky > dIpPinky && dIndex > palmWidth * 0.42;
  }

  isThumbUp(lm, palmScale) {
    return (
      lm[4].y < lm[3].y &&
      lm[3].y < lm[2].y &&
      lm[4].y < lm[0].y - palmScale * 0.50
    );
  }

  resetDwell() {
    this.dwellAnchor = null;
    this.dwellStartTime = null;
    this.dwellFired = false;
    if (this.dwellProgress !== 0.0) {
      this.dwellProgress = 0.0;
      if (this.onDwellProgress) this.onDwellProgress(0.0);
    }
  }

  updateDwell(cursorX, cursorY, nowSec, canDwell = true) {
    if (!this.dwellEnabled || !canDwell) {
      this.resetDwell();
      return false;
    }

    if (!this.dwellAnchor) {
      this.dwellAnchor = { x: cursorX, y: cursorY };
      this.dwellStartTime = nowSec;
      this.dwellFired = false;
      this.dwellProgress = 0.0;
      return false;
    }

    const dist = Math.hypot(cursorX - this.dwellAnchor.x, cursorY - this.dwellAnchor.y);
    if (dist > this.DWELL_RADIUS_PX) {
      this.dwellAnchor = { x: cursorX, y: cursorY };
      this.dwellStartTime = nowSec;
      this.dwellFired = false;
      this.dwellProgress = 0.0;
      if (this.onDwellProgress) this.onDwellProgress(0.0);
      return false;
    }

    const elapsed = nowSec - this.dwellStartTime;
    this.dwellProgress = Math.min(1.0, elapsed / this.DWELL_DURATION_SEC);
    if (this.onDwellProgress) this.onDwellProgress(this.dwellProgress);

    if (this.dwellProgress >= 1.0 && !this.dwellFired) {
      this.dwellFired = true;
      this._emitPicked("DWELL", "Auto left click");
      if (this.onClickAction) this.onClickAction("dwell");
      return true;
    }

    return false;
  }
}

window.GestureEngine = GestureEngine;
