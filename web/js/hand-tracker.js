/**
 * GestureFlow AI â€” Hand Tracker & Camera Pipeline
 * - Connects to physical camera on PC, Mac, iPad, iPhone, and Android
 * - Runs MediaPipe Hands client-side in the browser at 30-60 FPS
 * - Extracts 21 3D landmarks for up to 4 hands
 * - Renders neon liquid-glass skeleton overlays on canvas
 * - Includes camera device switching, mirror toggle, and simulated testing mode
 */

class HandTracker {
  constructor() {
    this.video = document.getElementById("webcam-video");
    this.canvas = document.getElementById("landmark-canvas");
    this.cameraWindow = document.getElementById("camera-window");
    this.cameraPlaceholder = document.getElementById("camera-placeholder");
    this.handsDetectedEl = document.getElementById("cam-hands-detected");
    this.resolutionEl = document.getElementById("cam-resolution");
    this.cameraSelect = document.getElementById("camera-select");

    this.ctx = this.canvas ? this.canvas.getContext("2d") : null;

    this.stream = null;
    this.hands = null;
    this.cameraUtils = null;
    this.isActive = false;
    this.isMirror = true;
    this.isSimulating = false;

    this.selectedDeviceId = null;
    this.onResultsCallback = null;

    // Hand connections matching desktop app
    this.connections = [
      [0, 1], [1, 2], [2, 3], [3, 4],       // Thumb
      [0, 5], [5, 6], [6, 7], [7, 8],       // Index
      [5, 9], [9, 10], [10, 11], [11, 12],  // Middle
      [9, 13], [13, 14], [14, 15], [15, 16],// Ring
      [13, 17], [17, 18], [18, 19], [19, 20],// Pinky
      [0, 17]                               // Palm base
    ];

    this.initMediaPipe();
    this.populateCameraDevices();
  }

  /**
   * Initialize Google MediaPipe Hands
   */
  initMediaPipe() {
    if (!window.Hands) {
      console.warn("MediaPipe Hands script not yet available from CDN. Will retry upon start.");
      return;
    }

    try {
      this.hands = new window.Hands({
        locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`,
      });

      this.hands.setOptions({
        maxNumHands: 4,
        modelComplexity: 1, // Balanced speed & precision (60 FPS on modern devices)
        minDetectionConfidence: 0.45,
        minTrackingConfidence: 0.40,
      });

      this.hands.onResults((results) => {
        this.renderLandmarks(results);
        if (this.onResultsCallback) {
          this.onResultsCallback(results);
        }
      });
    } catch (e) {
      console.error("Failed to initialize MediaPipe Hands:", e);
    }
  }

  /**
   * Enumerate available video input devices (webcams / phone cameras)
   */
  async populateCameraDevices() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const videoDevices = devices.filter((d) => d.kind === "videoinput");

      if (this.cameraSelect) {
        this.cameraSelect.innerHTML = '<option value="">Default Front / Webcam</option>';
        videoDevices.forEach((device, index) => {
          const opt = document.createElement("option");
          opt.value = device.deviceId;
          opt.textContent = device.label || `Camera ${index + 1}`;
          this.cameraSelect.appendChild(opt);
        });

        this.cameraSelect.addEventListener("change", (e) => {
          this.selectedDeviceId = e.target.value;
          if (this.isActive) {
            this.stopCamera();
            this.startCamera();
          }
        });
      }
    } catch (e) {
      console.warn("Could not enumerate camera devices:", e);
    }
  }

  /**
   * Start camera stream
   */
  async startCamera() {
    if (this.isActive) return;

    if (!this.hands && window.Hands) {
      this.initMediaPipe();
    }

    const constraints = {
      video: {
        width: { ideal: 640 },
        height: { ideal: 480 },
        facingMode: "user",
      },
      audio: false,
    };

    if (this.selectedDeviceId) {
      constraints.video.deviceId = { exact: this.selectedDeviceId };
      delete constraints.video.facingMode;
    }

    try {
      this.stream = await navigator.mediaDevices.getUserMedia(constraints);
      this.video.srcObject = this.stream;
      await this.video.play();

      this.isActive = true;
      if (this.cameraPlaceholder) this.cameraPlaceholder.style.display = "none";

      // Setup CameraUtils frame sender
      if (window.Camera) {
        this.cameraUtils = new window.Camera(this.video, {
          onFrame: async () => {
            if (this.hands && this.isActive) {
              await this.hands.send({ image: this.video });
            }
          },
          width: 640,
          height: 480,
        });
        this.cameraUtils.start();
      } else {
        // Fallback requestVideoFrameCallback or requestAnimationFrame
        this.runCustomFrameLoop();
      }

      this.updateResolutionLabel();
      return true;
    } catch (err) {
      console.error("Camera access error:", err);
      alert(
        "Camera access was denied or is unavailable.\n\nPlease allow camera access in your browser settings to use hand gesture tracking."
      );
      return false;
    }
  }

  runCustomFrameLoop() {
    const loop = async () => {
      if (!this.isActive) return;
      if (this.video.readyState >= 2 && this.hands) {
        await this.hands.send({ image: this.video });
      }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }

  /**
   * Stop camera stream
   */
  stopCamera() {
    this.isActive = false;
    if (this.cameraUtils && this.cameraUtils.stop) {
      this.cameraUtils.stop();
    }
    if (this.stream) {
      this.stream.getTracks().forEach((track) => track.stop());
      this.stream = null;
    }
    if (this.video) {
      this.video.srcObject = null;
    }
    if (this.ctx) {
      this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    }
    if (this.cameraPlaceholder) this.cameraPlaceholder.style.display = "flex";
    if (this.handsDetectedEl) this.handsDetectedEl.textContent = "0 Hands Detected";
  }

  toggleCamera() {
    if (this.isActive) {
      this.stopCamera();
      return false;
    } else {
      return this.startCamera();
    }
  }

  toggleMirror() {
    this.isMirror = !this.isMirror;
    if (this.video) {
      if (this.isMirror) this.video.classList.remove("no-mirror");
      else this.video.classList.add("no-mirror");
    }
    return this.isMirror;
  }

  updateResolutionLabel() {
    if (this.video && this.resolutionEl) {
      const w = this.video.videoWidth || 640;
      const h = this.video.videoHeight || 480;
      this.resolutionEl.textContent = `${w}x${h}`;
      if (this.canvas) {
        this.canvas.width = w;
        this.canvas.height = h;
      }
    }
  }

  /**
   * Render glowing neon liquid-glass landmarks overlay
   */
  renderLandmarks(results) {
    if (!this.ctx || !this.canvas) return;
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;

    ctx.clearRect(0, 0, w, h);

    const hands = results.multiHandLandmarks || [];
    if (this.handsDetectedEl) {
      this.handsDetectedEl.textContent = `${hands.length} Hand${hands.length === 1 ? "" : "s"} Detected`;
    }

    if (hands.length === 0) return;

    ctx.save();
    if (this.isMirror) {
      ctx.translate(w, 0);
      ctx.scale(-1, 1);
    }

    hands.forEach((landmarks, idx) => {
      // 1. Draw Bones / Connections with neon glow
      ctx.lineWidth = 3;
      ctx.strokeStyle = "rgba(131, 232, 255, 0.75)";
      ctx.shadowColor = "#ffffff";
      ctx.shadowBlur = 8;

      this.connections.forEach(([p1, p2]) => {
        const pt1 = landmarks[p1];
        const pt2 = landmarks[p2];
        ctx.beginPath();
        ctx.moveTo(pt1.x * w, pt1.y * h);
        ctx.lineTo(pt2.x * w, pt2.y * h);
        ctx.stroke();
      });

      // 2. Draw Landmark Joints
      ctx.shadowBlur = 0;
      landmarks.forEach((pt, jIdx) => {
        const px = pt.x * w;
        const py = pt.y * h;

        // Fingertip highlights
        if (jIdx === 4 || jIdx === 8 || jIdx === 12 || jIdx === 16 || jIdx === 20) {
          ctx.fillStyle = jIdx === 8 ? "#ffffff" : "#ffffff"; // Index fingertip is green
          ctx.beginPath();
          ctx.arc(px, py, jIdx === 8 ? 6 : 4.5, 0, Math.PI * 2);
          ctx.fill();

          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 1.5;
          ctx.stroke();
        } else {
          ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
          ctx.beginPath();
          ctx.arc(px, py, 2.8, 0, Math.PI * 2);
          ctx.fill();
        }
      });
    });

    ctx.restore();
  }
}

// Global instance
window.HandTracker = HandTracker;
