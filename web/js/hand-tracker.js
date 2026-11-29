/**
 * GestureFlow AI — Hand Tracker & Camera Pipeline
 * Connects to webcam/phone camera, runs MediaPipe Hands at 2-hand balance,
 * resizes overlay canvas accurately on loadedmetadata, and renders cyan reticle landmarks.
 */

class HandTracker {
  constructor() {
    this.video = document.getElementById("webcam-video");
    this.canvas = document.getElementById("landmark-canvas");
    this.cameraWindow = document.getElementById("camera-window");
    this.cameraPlaceholder = document.getElementById("camera-placeholder");
    this.placeholderTitle = document.getElementById("cam-placeholder-title");
    this.placeholderDesc = document.getElementById("cam-placeholder-desc");
    this.handsDetectedEl = document.getElementById("cam-hands-detected");
    this.resolutionEl = document.getElementById("cam-resolution");
    this.cameraSelect = document.getElementById("camera-select");

    this.ctx = this.canvas ? this.canvas.getContext("2d") : null;

    this.stream = null;
    this.hands = null;
    this.cameraUtils = null;
    this.isActive = false;
    this.isMirror = true;
    this.sendingFrame = false;

    this.selectedDeviceId = null;
    this.onResultsCallback = null;

    this.connections = [
      [0, 1], [1, 2], [2, 3], [3, 4],
      [0, 5], [5, 6], [6, 7], [7, 8],
      [5, 9], [9, 10], [10, 11], [11, 12],
      [9, 13], [13, 14], [14, 15], [15, 16],
      [13, 17], [17, 18], [18, 19], [19, 20],
      [0, 17],
    ];

    if (this.video) {
      this.video.addEventListener("loadedmetadata", () => this.updateResolutionLabel());
    }

    this.initMediaPipe();
    this.populateCameraDevices();
  }

  initMediaPipe() {
    if (!window.Hands) {
      console.warn("MediaPipe Hands script not yet loaded. Will retry on camera start.");
      return;
    }

    try {
      this.hands = new window.Hands({
        locateFile: (file) => `https://cdn.jsdelivr.net/npm/@mediapipe/hands/${file}`,
      });

      this.hands.setOptions({
        maxNumHands: 2,
        modelComplexity: 1,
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

  async populateCameraDevices() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      const videoDevices = devices.filter((d) => d.kind === "videoinput");

      if (this.cameraSelect) {
        this.cameraSelect.innerHTML = '<option value="">🎥 Default Camera</option>';
        videoDevices.forEach((device, index) => {
          const opt = document.createElement("option");
          opt.value = device.deviceId;
          opt.textContent = device.label || `Camera ${index + 1}`;
          this.cameraSelect.appendChild(opt);
        });
        this.cameraSelect.classList.toggle("hidden", videoDevices.length <= 1);

        if (!this.cameraSelect.dataset.bound) {
          this.cameraSelect.dataset.bound = "1";
          this.cameraSelect.addEventListener("change", (e) => {
            this.selectedDeviceId = e.target.value;
            if (this.isActive) {
              this.stopCamera();
              this.startCamera();
            }
          });
        }
      }
    } catch (e) {
      console.warn("Could not enumerate camera devices:", e);
    }
  }

  async startCamera() {
    if (this.isActive) return true;

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      this.showPlaceholderMessage(
        "Camera API Unavailable",
        "Use HTTPS or localhost in Chrome, Edge, or Safari to enable webcam access."
      );
      return false;
    }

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
      this.updateResolutionLabel();
      this.populateCameraDevices();

      if (window.Camera) {
        this.cameraUtils = new window.Camera(this.video, {
          onFrame: async () => {
            if (!this.hands || !this.isActive || this.sendingFrame) return;
            if (this.video.readyState < 2) return;
            this.sendingFrame = true;
            try {
              await this.hands.send({ image: this.video });
            } catch (err) {
              console.warn("Hand frame skipped:", err);
            } finally {
              this.sendingFrame = false;
            }
          },
          width: 640,
          height: 480,
        });
        this.cameraUtils.start();
      } else {
        this.runCustomFrameLoop();
      }

      return true;
    } catch (err) {
      console.error("Camera access error:", err);
      this.showPlaceholderMessage(
        "Camera Permission Needed",
        "Allow browser camera access or connect a webcam, then click Allow Camera again."
      );
      return false;
    }
  }

  showPlaceholderMessage(title, desc) {
    if (this.placeholderTitle) this.placeholderTitle.textContent = title;
    if (this.placeholderDesc) this.placeholderDesc.textContent = desc;
    if (this.cameraPlaceholder) this.cameraPlaceholder.style.display = "flex";
  }

  runCustomFrameLoop() {
    const loop = async () => {
      if (!this.isActive) return;
      if (this.video.readyState >= 2 && this.hands && !this.sendingFrame) {
        this.sendingFrame = true;
        try {
          await this.hands.send({ image: this.video });
        } catch (err) {
          console.warn("Custom loop frame error:", err);
        } finally {
          this.sendingFrame = false;
        }
      }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }

  stopCamera() {
    this.isActive = false;
    this.sendingFrame = false;
    if (this.cameraUtils && this.cameraUtils.stop) {
      try { this.cameraUtils.stop(); } catch (_) {}
    }
    if (this.stream) {
      this.stream.getTracks().forEach((track) => track.stop());
      this.stream = null;
    }
    if (this.video) {
      this.video.srcObject = null;
    }
    if (this.ctx && this.canvas) {
      this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    }
    this.showPlaceholderMessage(
      "Physical Camera Required",
      'Click "Start Camera" to enable native browser gesture control.'
    );
    if (this.handsDetectedEl) this.handsDetectedEl.textContent = "🙌 0 Hands Detected";
  }

  toggleCamera() {
    if (this.isActive) {
      this.stopCamera();
      return Promise.resolve(false);
    }
    return this.startCamera();
  }

  toggleMirror() {
    this.isMirror = !this.isMirror;
    if (this.video) {
      this.video.classList.toggle("no-mirror", !this.isMirror);
    }
    return this.isMirror;
  }

  updateResolutionLabel() {
    if (!this.video) return;
    const w = this.video.videoWidth || 640;
    const h = this.video.videoHeight || 480;
    if (this.resolutionEl) {
      this.resolutionEl.textContent = `📐 ${w}×${h}`;
    }
    if (this.canvas) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
  }

  renderLandmarks(results) {
    if (!this.ctx || !this.canvas) return;
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;

    ctx.clearRect(0, 0, w, h);

    const hands = results.multiHandLandmarks || [];
    if (this.handsDetectedEl) {
      this.handsDetectedEl.textContent = `🙌 ${hands.length} Hand${hands.length === 1 ? "" : "s"} Detected`;
    }

    if (hands.length === 0) return;

    ctx.save();
    if (this.isMirror) {
      ctx.translate(w, 0);
      ctx.scale(-1, 1);
    }

    hands.forEach((landmarks) => {
      ctx.lineWidth = 2.6;
      ctx.strokeStyle = "rgba(0, 229, 255, 0.78)";
      ctx.shadowColor = "#00f0ff";
      ctx.shadowBlur = 8;

      this.connections.forEach(([p1, p2]) => {
        const pt1 = landmarks[p1];
        const pt2 = landmarks[p2];
        ctx.beginPath();
        ctx.moveTo(pt1.x * w, pt1.y * h);
        ctx.lineTo(pt2.x * w, pt2.y * h);
        ctx.stroke();
      });

      ctx.shadowBlur = 0;
      landmarks.forEach((pt, jIdx) => {
        const px = pt.x * w;
        const py = pt.y * h;

        if (jIdx === 8) {
          // Index fingertip optical targeting halo
          ctx.beginPath();
          ctx.arc(px, py, 8.5, 0, Math.PI * 2);
          ctx.strokeStyle = "#55ffbb";
          ctx.lineWidth = 1.8;
          ctx.stroke();

          ctx.fillStyle = "#00f0ff";
          ctx.beginPath();
          ctx.arc(px, py, 4.2, 0, Math.PI * 2);
          ctx.fill();
        } else if (jIdx === 4) {
          ctx.fillStyle = "#b84dff";
          ctx.beginPath();
          ctx.arc(px, py, 5, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 1.2;
          ctx.stroke();
        } else if (jIdx === 12 || jIdx === 16 || jIdx === 20) {
          ctx.fillStyle = "#00e5ff";
          ctx.beginPath();
          ctx.arc(px, py, 4, 0, Math.PI * 2);
          ctx.fill();
        } else {
          ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
          ctx.beginPath();
          ctx.arc(px, py, 2.5, 0, Math.PI * 2);
          ctx.fill();
        }
      });
    });

    ctx.restore();
  }
}

window.HandTracker = HandTracker;
