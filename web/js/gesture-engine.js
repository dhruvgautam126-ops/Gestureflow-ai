/**
 * GestureFlow AI â€” Gesture Recognition Engine
 * Real-time mathematical analysis of MediaPipe 21 3D Hand Landmarks:
 * 1. POINTING     â€“ Index finger extended, others curled (cursor positioning)
 * 2. PINCH        â€“ Thumb tip & Index tip distance < 0.42 (grab, drag, draw)
 * 3. OPEN HAND    â€“ All 5 fingers extended flat (scroll page up/down)
 * 4. THUMBS UP    â€“ Thumb upright, 4 fingers curled into fist (Left Click)
 * 5. CLOSED FIST  â€“ All 5 fingers curled tight into palm (Right Click)
 * 6. VICTORY      â€“ Index & Middle extended in V shape (Double Click)
 * 7. THUMBS DOWN  â€“ Thumb pointing downwards, others curled (Extra action / back)
 * 8. I LOVE YOU   â€“ Thumb, Index, Pinky extended, Middle & Ring curled (Pause/Resume)
 * Plus Dwell Click countdown indicator!
 */

class GestureEngine {
  constructor() {
    // Tunable thresholds matching desktop app
    this.PINCH_DOWN_RATIO = 0.42;
    this.PINCH_UP_RATIO = 0.60;
    this.DWELL_RADIUS_PX = 18;
    this.DWELL_DURATION_SEC = 1.1;

    // State tracking
    this.isPinching = false;
    this.lastGesture = "UNKNOWN";
    this.stableGesture = "UNKNOWN";
    this.gestureHistory = [];
    this.historySize = 5;

    // Dwell click state
    this.dwellAnchor = null;
    this.dwellStartTime = null;
    this.dwellFired = false;
    this.dwellProgress = 0.0;
    this.dwellEnabled = true;

    // Scroll state for Open Hand
    this.prevScrollY = null;
    this.scrollAccumulator = 0;

    // Callback handlers
    this.onGestureDetected = null;
    this.onPinchChange = null;
    this.onClickAction = null;
    this.onScrollAction = null;
    this.onDwellProgress = null;
  }

  /**
   * Process 21 hand landmarks from MediaPipe
   * @param {Array<{x: number, y: number, z: number}>} landmarks
   * @param {string} handedness 'Left' or 'Right'
   * @returns {Object} gesture evaluation result
   */
  evaluate(landmarks, handedness = "Right") {
    if (!landmarks || landmarks.length < 21) {
      return { gesture: "UNKNOWN", pinchRatio: 1.0, isPinching: false };
    }

    const lm = landmarks;

    // 1. Compute Palm Scale (Wrist [0] to Middle MCP [9])
    const palmScale = Math.hypot(lm[9].x - lm[0].x, lm[9].y - lm[0].y, lm[9].z - lm[0].z) || 0.1;

    // 2. Compute Pinch Distance (Thumb Tip [4] to Index Tip [8])
    const pinchDist = Math.hypot(lm[4].x - lm[8].x, lm[4].y - lm[8].y, lm[4].z - lm[8].z);
    const pinchRatio = Math.max(0.0, Math.min(2.0, pinchDist / palmScale));

    // Update Hysteresis Pinch State
    if (!this.isPinching && pinchRatio < this.PINCH_DOWN_RATIO) {
      this.isPinching = true;
      if (this.onPinchChange) this.onPinchChange(true, pinchRatio);
    } else if (this.isPinching && pinchRatio > this.PINCH_UP_RATIO) {
      this.isPinching = false;
      if (this.onPinchChange) this.onPinchChange(false, pinchRatio);
    }

    // 3. Finger Extension States (Thumb, Index, Middle, Ring, Pinky)
    const isExtended = {
      thumb: this.isThumbExtended(lm, handedness),
      index: this.isFingerExtended(lm, 8, 6, 5),
      middle: this.isFingerExtended(lm, 12, 10, 9),
      ring: this.isFingerExtended(lm, 16, 14, 13),
      pinky: this.isFingerExtended(lm, 20, 18, 17),
    };

    // 4. Identify Raw Gesture
    let rawGesture = "UNKNOWN";

    // A. PINCH
    if (this.isPinching) {
      rawGesture = "PINCH";
    }
    // B. THUMBS UP: Thumb pointing up, all other 4 fingers curled into fist
    else if (
      this.isThumbUp(lm) &&
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "THUMBS UP";
    }
    // C. THUMBS DOWN: Thumb pointing down, all other 4 fingers curled into fist
    else if (
      this.isThumbDown(lm) &&
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "THUMBS DOWN";
    }
    // D. CLOSED FIST: All 5 fingers curled into palm
    else if (
      !isExtended.thumb &&
      !isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "CLOSED FIST";
    }
    // E. VICTORY / PEACE: Index & Middle extended, others curled
    else if (
      isExtended.index &&
      isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "VICTORY";
    }
    // F. I LOVE YOU: Thumb, Index, Pinky extended, Middle & Ring curled
    else if (
      isExtended.thumb &&
      isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      isExtended.pinky
    ) {
      rawGesture = "I LOVE YOU";
    }
    // G. OPEN HAND: All 5 fingers extended flat
    else if (
      isExtended.thumb &&
      isExtended.index &&
      isExtended.middle &&
      isExtended.ring &&
      isExtended.pinky
    ) {
      rawGesture = "OPEN HAND";
    }
    // H. POINTING: Index extended, Middle, Ring, Pinky curled
    else if (
      isExtended.index &&
      !isExtended.middle &&
      !isExtended.ring &&
      !isExtended.pinky
    ) {
      rawGesture = "POINTING";
    }

    // 5. History Smoothing (Debounce)
    this.gestureHistory.push(rawGesture);
    if (this.gestureHistory.length > this.historySize) {
      this.gestureHistory.shift();
    }

    // Majority vote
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

    // 6. Handle Scroll when OPEN HAND is active
    if (this.stableGesture === "OPEN HAND") {
      const palmY = lm[0].y;
      if (this.prevScrollY !== null) {
        const deltaY = (palmY - this.prevScrollY) * window.innerHeight * 2.2;
        if (Math.abs(deltaY) > 4 && this.onScrollAction) {
          this.onScrollAction(deltaY);
        }
      }
      this.prevScrollY = palmY;
    } else {
      this.prevScrollY = null;
    }

    // 7. Check Actions on Transition
    if (this.stableGesture !== this.lastGesture) {
      this.handleGestureTransition(this.stableGesture, this.lastGesture);
      this.lastGesture = this.stableGesture;
      if (this.onGestureDetected) {
        this.onGestureDetected(this.stableGesture);
      }
    }

    return {
      gesture: this.stableGesture,
      rawGesture: rawGesture,
      pinchRatio: pinchRatio,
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
    }
  }

  /**
   * Helper: Check if a finger (index, middle, ring, pinky) is extended
   * TIP y is significantly higher (lower y in screen coords) than PIP y and MCP y
   */
  isFingerExtended(lm, tipIdx, pipIdx, mcpIdx) {
    const tip = lm[tipIdx];
    const pip = lm[pipIdx];
    const mcp = lm[mcpIdx];
    const wrist = lm[0];

    // Distance from wrist to tip must be greater than distance from wrist to pip
    const dTip = Math.hypot(tip.x - wrist.x, tip.y - wrist.y);
    const dPip = Math.hypot(pip.x - wrist.x, pip.y - wrist.y);
    return dTip > dPip * 1.15 && tip.y < pip.y + 0.02;
  }

  /**
   * Helper: Check if thumb is extended away from palm
   */
  isThumbExtended(lm, handedness) {
    const thumbTip = lm[4];
    const thumbMcp = lm[2];
    const wrist = lm[0];
    const dTip = Math.hypot(thumbTip.x - wrist.x, thumbTip.y - wrist.y);
    const dMcp = Math.hypot(thumbMcp.x - wrist.x, thumbMcp.y - wrist.y);
    return dTip > dMcp * 1.2;
  }

  /**
   * Helper: Check if thumb is pointing upright (Thumbs Up)
   */
  isThumbUp(lm) {
    const thumbTip = lm[4];
    const thumbIp = lm[3];
    const thumbMcp = lm[2];
    const wrist = lm[0];
    // Thumb tip must be well above IP, MCP, and wrist
    return thumbTip.y < thumbIp.y && thumbIp.y < thumbMcp.y && thumbTip.y < wrist.y - 0.12;
  }

  /**
   * Helper: Check if thumb is pointing downwards (Thumbs Down)
   */
  isThumbDown(lm) {
    const thumbTip = lm[4];
    const thumbIp = lm[3];
    const wrist = lm[0];
    return thumbTip.y > thumbIp.y && thumbTip.y > wrist.y + 0.08;
  }

  /**
   * Dwell Click calculation
   * If cursor stays stationary within radius for DWELL_DURATION_SEC, fire click
   */
  updateDwell(cursorX, cursorY, nowSec) {
    if (!this.dwellEnabled) {
      this.dwellProgress = 0.0;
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
      // Moved outside anchor -> reset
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
      if (this.onClickAction) this.onClickAction("left");
      return true;
    }

    return false;
  }
}

// Global instance
window.GestureEngine = GestureEngine;
