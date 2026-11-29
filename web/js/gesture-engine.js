/**
 * GestureFlow AI — Gesture Recognition Engine
 * Tilt-invariant analysis of MediaPipe 21 3D Hand Landmarks + gated Dwell Click.
 */

class GestureEngine {
  constructor() {
    this.PINCH_DOWN_RATIO = 0.42;
    this.PINCH_UP_RATIO = 0.60;
    this.DWELL_RADIUS_PX = 18;
    this.DWELL_DURATION_SEC = 1.1;

    this.isPinching = false;
    this.lastGesture = "UNKNOWN";
    this.stableGesture = "UNKNOWN";
    this.gestureHistory = [];
    this.historySize = 5;

    this.dwellAnchor = null;
    this.dwellStartTime = null;
    this.dwellFired = false;
    this.dwellProgress = 0.0;
    this.dwellEnabled = true;

    this.prevScrollY = null;

    this.onGestureDetected = null;
    this.onPinchChange = null;
    this.onClickAction = null;
    this.onScrollAction = null;
    this.onDwellProgress = null;
    this.onActionGesture = null;
  }

  evaluate(landmarks, handedness = "Right") {
    if (!landmarks || landmarks.length < 21) {
      return { gesture: "UNKNOWN", pinchRatio: 1.0, isPinching: false };
    }

    const lm = landmarks;
    const palmScale = Math.hypot(lm[9].x - lm[0].x, lm[9].y - lm[0].y, lm[9].z - lm[0].z) || 0.1;

    const pinchDist = Math.hypot(lm[4].x - lm[8].x, lm[4].y - lm[8].y, lm[4].z - lm[8].z);
    const pinchRatio = Math.max(0.0, Math.min(2.0, pinchDist / palmScale));

    if (!this.isPinching && pinchRatio < this.PINCH_DOWN_RATIO) {
      this.isPinching = true;
      if (this.onPinchChange) this.onPinchChange(true, pinchRatio);
    } else if (this.isPinching && pinchRatio > this.PINCH_UP_RATIO) {
      this.isPinching = false;
      if (this.onPinchChange) this.onPinchChange(false, pinchRatio);
    }

    const isExtended = {
      thumb: this.isThumbExtended(lm, palmScale),
      index: this.isFingerExtended(lm, 8, 6, 5),
      middle: this.isFingerExtended(lm, 12, 10, 9),
      ring: this.isFingerExtended(lm, 16, 14, 13),
      pinky: this.isFingerExtended(lm, 20, 18, 17),
    };

    let rawGesture = "UNKNOWN";

    if (this.isPinching) {
      rawGesture = "PINCH";
    } else if (
      this.isThumbUp(lm, palmScale) &&
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "THUMBS UP";
    } else if (
      this.isThumbDown(lm, palmScale) &&
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "THUMBS DOWN";
    } else if (
      !isExtended.thumb &&
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "CLOSED FIST";
    } else if (
      isExtended.index &&
      isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "VICTORY";
    } else if (
      isExtended.thumb &&
      isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      isExtended.pinky
    ) {
      rawGesture = "I LOVE YOU";
    } else if (
      isExtended.thumb &&
      isExtended.index &&
      isExtended.middle &&
      isExtended.ring &&
      isExtended.pinky
    ) {
      rawGesture = "OPEN HAND";
    } else if (
      isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "POINTING";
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

    if (maxCount >= 3) {
      this.stableGesture = mostFrequent;
    }

    // Open-hand vertical palm scroll (clamped to prevent jumps)
    if (this.stableGesture === "OPEN HAND") {
      const palmY = lm[9].y;
      if (this.prevScrollY !== null) {
        const rawDelta = (palmY - this.prevScrollY) * window.innerHeight * 2.0;
        const deltaY = Math.max(-110, Math.min(110, rawDelta));
        if (Math.abs(deltaY) > 3.5 && this.onScrollAction) {
          this.onScrollAction(deltaY);
        }
      }
      this.prevScrollY = palmY;
    } else {
      this.prevScrollY = null;
    }

    if (this.stableGesture !== this.lastGesture) {
      this.handleGestureTransition(this.stableGesture, this.lastGesture);
      this.lastGesture = this.stableGesture;
      if (this.onGestureDetected) {
        this.onGestureDetected(this.stableGesture);
      }
    }

    return {
      gesture: this.stableGesture,
      rawGesture,
      pinchRatio,
      isPinching: this.isPinching,
      indexTip: lm[8],
      wrist: lm[0],
    };
  }

  handleGestureTransition(newGesture, prevGesture) {
    if (newGesture === "THUMBS UP" && prevGesture !== "THUMBS UP") {
      if (this.onClickAction) this.onClickAction("left");
    } else if (newGesture === "CLOSED FIST" && prevGesture !== "CLOSED FIST") {
      if (this.onClickAction) this.onClickAction("right");
    } else if (newGesture === "VICTORY" && prevGesture !== "VICTORY") {
      if (this.onClickAction) this.onClickAction("double");
    } else if (newGesture === "THUMBS DOWN" && prevGesture !== "THUMBS DOWN") {
      if (this.onActionGesture) this.onActionGesture("BACK");
    } else if (newGesture === "I LOVE YOU" && prevGesture !== "I LOVE YOU") {
      if (this.onActionGesture) this.onActionGesture("TOGGLE_PAUSE");
    }
  }

  /**
   * Tilt-invariant finger extension test using joint straightness + radial extension
   */
  isFingerExtended(lm, tipIdx, pipIdx, mcpIdx) {
    const tip = lm[tipIdx];
    const pip = lm[pipIdx];
    const mcp = lm[mcpIdx];
    const wrist = lm[0];

    const v1x = pip.x - mcp.x;
    const v1y = pip.y - mcp.y;
    const v2x = tip.x - pip.x;
    const v2y = tip.y - pip.y;
    const mag1 = Math.hypot(v1x, v1y) || 1e-6;
    const mag2 = Math.hypot(v2x, v2y) || 1e-6;
    const cosAngle = (v1x * v2x + v1y * v2y) / (mag1 * mag2);

    const dTip = Math.hypot(tip.x - wrist.x, tip.y - wrist.y);
    const dPip = Math.hypot(pip.x - wrist.x, pip.y - wrist.y);
    return dTip > dPip * 1.07 && cosAngle > 0.32;
  }

  /**
   * Thumb abduction test: must clear both palm center [5] and pinky knuckle [17]
   */
  isThumbExtended(lm, palmScale) {
    const thumbTip = lm[4];
    const thumbIp = lm[3];
    const indexMcp = lm[5];
    const pinkyMcp = lm[17];

    const dPinky = Math.hypot(thumbTip.x - pinkyMcp.x, thumbTip.y - pinkyMcp.y);
    const dIndex = Math.hypot(thumbTip.x - indexMcp.x, thumbTip.y - indexMcp.y);
    const dIpPinky = Math.hypot(thumbIp.x - pinkyMcp.x, thumbIp.y - pinkyMcp.y);
    return dPinky > palmScale * 0.72 && dPinky > dIpPinky && dIndex > palmScale * 0.40;
  }

  isThumbUp(lm, palmScale) {
    const thumbTip = lm[4];
    const thumbIp = lm[3];
    const thumbMcp = lm[2];
    const wrist = lm[0];
    return (
      thumbTip.y < thumbIp.y &&
      thumbIp.y < thumbMcp.y &&
      thumbTip.y < wrist.y - palmScale * 0.55
    );
  }

  isThumbDown(lm, palmScale) {
    const thumbTip = lm[4];
    const thumbIp = lm[3];
    const wrist = lm[0];
    return thumbTip.y > thumbIp.y && thumbTip.y > wrist.y + palmScale * 0.35;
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

  /**
   * Dwell click only progresses while hovering cleanly in POINTING mode
   */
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
      if (this.onClickAction) this.onClickAction("dwell");
      return true;
    }

    return false;
  }
}

window.GestureEngine = GestureEngine;
