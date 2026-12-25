/**
 * GestureFlow AI — High-FPS Mobile & Desktop Hand Tracker Pipeline
 * - Uses Lite WASM modelComplexity=0 on mobile/fast mode for snappy 30-60 FPS
 * - Tracks 1 primary hand cleanly to cut WASM compute in half
 * - Replaces slow Canvas 2D shadowBlur with fast two-pass layered glow
 * - Supports requestVideoFrameCallback to avoid reprocessing identical frames
 */

class HandTracker {
  constructor() {
    this.video = document.getElementById("webcam-video");
    this.canvas = document.getElementById("landmark-canvas");
    this.cameraWindow = document.getElementById("camera-window");
    this.cameraBody = document.getElementById("camera-body");
    this.cameraPlaceholder = document.getElementById("camera-placeholder");
    this.placeholderTitle = document.getElementById("cam-placeholder-title");
    this.placeholderDesc = document.getElementById("cam-placeholder-desc");
    this.handsDetectedEl = document.getElementById("cam-hands-detected");
    this.resolutionEl = document.getElementById("cam-resolution");
    this.cameraSelect = document.getElementById("camera-select");

    this.ctx = this.canvas ? this.canvas.getContext("2d") : null;

    this.isLowRamDevice =
      (navigator.deviceMemory && navigator.deviceMemory <= 4) ||
      (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4);
    this.isMobileDevice =
      window.innerWidth <= 900 ||
      /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || "");

    this.stream = null;
    this.hands = null;
    this.cameraUtils = null;
    this.isActive = false;
    this.isMirror = true;
    this.sendingFrame = false;
    this.vfcHandle = null;
    this.targetFps = this.isLowRamDevice ? 15 : 30;
    this._lastSentAt = 0;

    this.selectedDeviceId = null;
    this.cameras = [];
    this.onResultsCallback = null;
    this.onDevicesUpdated = null;
    this.mediapipeBaseUrl = null;
    this._mpInitPromise = null;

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
      this.video.addEventListener("resize", () => this.updateResolutionLabel());
    }

    this._mpInitPromise = this.resolveMediaPipeBaseUrl().then(() => this.initMediaPipe());
    this.populateCameraDevices();
    if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
      navigator.mediaDevices.addEventListener("devicechange", () => {
        this.populateCameraDevices();
      });
    }
  }

  async resolveMediaPipeBaseUrl() {
    if (this.mediapipeBaseUrl) return this.mediapipeBaseUrl;
    try {
      const resp = await fetch("./mediapipe/hands/hands_solution_wasm_bin.js", { method: "HEAD" });
      if (resp && resp.ok) {
        this.mediapipeBaseUrl = "./mediapipe/hands";
        return this.mediapipeBaseUrl;
      }
    } catch (_) {}
    this.mediapipeBaseUrl = "https://cdn.jsdelivr.net/npm/@mediapipe/hands";
    return this.mediapipeBaseUrl;
  }

  initMediaPipe() {
    if (!window.Hands) {
      console.warn("MediaPipe Hands script not yet loaded. Will retry on camera start.");
      return;
    }

    try {
      this.hands = new window.Hands({
        locateFile: (file) => `${this.mediapipeBaseUrl || "https://cdn.jsdelivr.net/npm/@mediapipe/hands"}/${file}`,
      });

      this.hands.setOptions({
        maxNumHands: 1,
        // Lite model runs ~2x faster on phones and midrange laptops with smooth tracking
        modelComplexity: 0,
        minDetectionConfidence: 0.36,
        minTrackingConfidence: 0.42,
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

  async populateCameraDevices(requestPermissionProbe = false) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return [];
    try {
      let devices = await navigator.mediaDevices.enumerateDevices();
      let videoDevices = devices.filter((d) => d.kind === "videoinput");

      const needsLabels = videoDevices.some((d) => !d.label);
      if (requestPermissionProbe && needsLabels && navigator.mediaDevices.getUserMedia) {
        try {
          const probe = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
          probe.getTracks().forEach((t) => t.stop());
          devices = await navigator.mediaDevices.enumerateDevices();
          videoDevices = devices.filter((d) => d.kind === "videoinput");
        } catch (probeErr) {
          console.warn("Camera label probe declined:", probeErr);
        }
      }

      this.cameras = videoDevices.map((device, index) => ({
        deviceId: device.deviceId,
        label: device.label || `Camera ${index + 1}`,
      }));

      if (this.cameraSelect) {
        this.cameraSelect.innerHTML = '<option value="">Default Camera</option>';
        this.cameras.forEach((cam) => {
          const opt = document.createElement("option");
          opt.value = cam.deviceId;
          opt.textContent = cam.label;
          this.cameraSelect.appendChild(opt);
        });
        this.cameraSelect.value = this.selectedDeviceId || "";
        this.cameraSelect.classList.remove("hidden");

        if (!this.cameraSelect.dataset.bound) {
          this.cameraSelect.dataset.bound = "1";
          this.cameraSelect.addEventListener("change", (e) => {
            this.selectCamera(e.target.value, this.isActive);
          });
        }
      }

      if (this.onDevicesUpdated) {
        this.onDevicesUpdated(this.cameras, this.selectedDeviceId);
      }
      return this.cameras;
    } catch (e) {
      console.warn("Could not enumerate camera devices:", e);
      return [];
    }
  }

  async selectCamera(deviceId, startIfStopped = false) {
    this.selectedDeviceId = deviceId || null;
    if (this.cameraSelect) {
      this.cameraSelect.value = this.selectedDeviceId || "";
    }
    if (this.onDevicesUpdated) {
      this.onDevicesUpdated(this.cameras, this.selectedDeviceId);
    }
    if (this.isActive) {
      this.stopCamera();
      return await this.startCamera();
    }
    if (startIfStopped) {
      return await this.startCamera();
    }
    return true;
  }

  async startCamera() {
    if (this.isActive) return true;
    if (this._startPromise) return await this._startPromise;

    this._startPromise = (async () => {
      try {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
          this.showPlaceholderMessage(
            "Camera API Unavailable",
            "Use HTTPS or localhost in Chrome, Edge, or Safari to enable webcam access."
          );
          return false;
        }

        if (this._mpInitPromise) {
          await this._mpInitPromise;
        } else {
          await this.resolveMediaPipeBaseUrl();
        }
        if (!this.hands && window.Hands) {
          this.initMediaPipe();
        }
        if (!this.hands) {
          this.showPlaceholderMessage(
            "AI Model Not Loaded",
            "Hand-tracking runtime could not initialize. Reload or check offline assets."
          );
          return false;
        }

        const reqW = this.isLowRamDevice ? (this.isMobileDevice ? 320 : 480) : (this.isMobileDevice ? 480 : 640);
        const reqH = this.isLowRamDevice ? (this.isMobileDevice ? 240 : 360) : (this.isMobileDevice ? 360 : 480);

        const buildConstraints = (deviceId) => {
          const video = {
            width: { ideal: reqW },
            height: { ideal: reqH },
            frameRate: { ideal: 30, max: 60 },
          };
          if (deviceId) {
            video.deviceId = { exact: deviceId };
          } else {
            video.facingMode = "user";
          }
          return { video, audio: false };
        };

        try {
          try {
            this.stream = await navigator.mediaDevices.getUserMedia(buildConstraints(this.selectedDeviceId));
          } catch (firstErr) {
            if (this.selectedDeviceId && (firstErr.name === "OverconstrainedError" || firstErr.name === "NotFoundError")) {
              this.selectedDeviceId = "";
              this.stream = await navigator.mediaDevices.getUserMedia(buildConstraints(""));
            } else {
              throw firstErr;
            }
          }
          this.video.srcObject = this.stream;
          await this.video.play();

          this._sessionGen = (this._sessionGen || 0) + 1;
          this.isActive = true;
          window.handTrackingActive = true;
          if (this.cameraPlaceholder) this.cameraPlaceholder.style.display = "none";
          this.updateResolutionLabel();
          this.populateCameraDevices();

          this.startFramePump(this._sessionGen);
          return true;
        } catch (err) {
          console.error("Camera access error:", err);
          this.showPlaceholderMessage(
            "Camera Permission Needed",
            "Allow browser camera access or connect a webcam, then tap Allow Camera again."
          );
          return false;
        }
      } finally {
        this._startPromise = null;
      }
    })();

    return await this._startPromise;
  }

  setTargetFps(fps) {
    this.targetFps = Number(fps) || 0;
    return this.targetFps;
  }

  startFramePump(sessionGen = this._sessionGen || 0) {
    const processFrame = async () => {
      if (!this.isActive || !this.hands || sessionGen !== this._sessionGen) return;
      const now = performance.now();
      const minInterval = this.targetFps > 0 ? 1000 / this.targetFps : 0;
      if (
        this.video.readyState >= 2 &&
        !this.sendingFrame &&
        (minInterval <= 0 || now - this._lastSentAt >= minInterval)
      ) {
        this._lastSentAt = now;
        this.sendingFrame = true;
        try {
          await this.hands.send({ image: this.video });
        } catch (err) {
          console.warn("Hand frame skipped:", err);
        } finally {
          this.sendingFrame = false;
        }
      }
      if (!this.isActive || sessionGen !== this._sessionGen) return;
      if (typeof this.video.requestVideoFrameCallback === "function") {
        this.vfcHandle = this.video.requestVideoFrameCallback(processFrame);
      } else {
        this.rafHandle = requestAnimationFrame(processFrame);
      }
    };

    if (typeof this.video.requestVideoFrameCallback === "function") {
      this.vfcHandle = this.video.requestVideoFrameCallback(processFrame);
    } else {
      this.rafHandle = requestAnimationFrame(processFrame);
    }
  }

  showPlaceholderMessage(title, desc) {
    if (this.placeholderTitle) this.placeholderTitle.textContent = title;
    if (this.placeholderDesc) this.placeholderDesc.textContent = desc;
    if (this.cameraPlaceholder) this.cameraPlaceholder.style.display = "flex";
  }

  stopCamera() {
    this._sessionGen = (this._sessionGen || 0) + 1;
    this.isActive = false;
    window.handTrackingActive = false;
    this.sendingFrame = false;
    if (this.vfcHandle && typeof this.video?.cancelVideoFrameCallback === "function") {
      try { this.video.cancelVideoFrameCallback(this.vfcHandle); } catch (_) {}
      this.vfcHandle = null;
    }
    if (this.rafHandle) {
      try { cancelAnimationFrame(this.rafHandle); } catch (_) {}
      this.rafHandle = null;
    }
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
      "Camera inactive",
      'Click "Start Camera" to track 21 hand landmarks locally in the browser.'
    );
    if (this.handsDetectedEl) this.handsDetectedEl.textContent = "0 hands";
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
      this.resolutionEl.textContent = `${w}×${h}`;
    }
    if (this.cameraBody && w > 0 && h > 0) {
      this.cameraBody.style.aspectRatio = `${w} / ${h}`;
    } else if (this.cameraWindow && w > 0 && h > 0) {
      this.cameraWindow.style.aspectRatio = `${w} / ${h}`;
    }
    if (this.canvas) {
      this.canvas.width = w;
      this.canvas.height = h;
    }
  }

  renderLandmarks(results) {
    if (!this.ctx || !this.canvas) return;
    if (this.video && this.video.videoWidth > 0 && this.video.videoHeight > 0) {
      if (this.canvas.width !== this.video.videoWidth || this.canvas.height !== this.video.videoHeight) {
        this.updateResolutionLabel();
      }
    }
    const ctx = this.ctx;
    const w = this.canvas.width;
    const h = this.canvas.height;

    ctx.clearRect(0, 0, w, h);

    const hands = results.multiHandLandmarks || [];
    if (this.handsDetectedEl) {
      this.handsDetectedEl.textContent = `${hands.length} hand${hands.length === 1 ? "" : "s"}`;
    }

    if (hands.length === 0) return;

    ctx.save();
    if (this.isMirror) {
      ctx.translate(w, 0);
      ctx.scale(-1, 1);
    }

    hands.forEach((landmarks) => {
      // Fast dual-pass Canvas 2D stroke avoids costly CPU shadowBlur
      ctx.beginPath();
      for (let i = 0; i < this.connections.length; i++) {
        const [p1, p2] = this.connections[i];
        ctx.moveTo(landmarks[p1].x * w, landmarks[p1].y * h);
        ctx.lineTo(landmarks[p2].x * w, landmarks[p2].y * h);
      }
      ctx.lineWidth = 5;
      ctx.strokeStyle = "rgba(0, 229, 255, 0.22)";
      ctx.stroke();

      ctx.lineWidth = 2.2;
      ctx.strokeStyle = "rgba(0, 229, 255, 0.88)";
      ctx.stroke();

      for (let jIdx = 0; jIdx < landmarks.length; jIdx++) {
        const px = landmarks[jIdx].x * w;
        const py = landmarks[jIdx].y * h;

        if (jIdx === 8) {
          ctx.beginPath();
          ctx.arc(px, py, 8, 0, Math.PI * 2);
          ctx.strokeStyle = "#55ffbb";
          ctx.lineWidth = 1.8;
          ctx.stroke();

          ctx.fillStyle = "#00f0ff";
          ctx.beginPath();
          ctx.arc(px, py, 4, 0, Math.PI * 2);
          ctx.fill();
        } else if (jIdx === 4) {
          ctx.fillStyle = "#b84dff";
          ctx.beginPath();
          ctx.arc(px, py, 4.5, 0, Math.PI * 2);
          ctx.fill();
        } else if (jIdx === 12 || jIdx === 16 || jIdx === 20) {
          ctx.fillStyle = "#00e5ff";
          ctx.beginPath();
          ctx.arc(px, py, 3.6, 0, Math.PI * 2);
          ctx.fill();
        } else {
          ctx.fillStyle = "rgba(255, 255, 255, 0.85)";
          ctx.beginPath();
          ctx.arc(px, py, 2.2, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // Draw middle-of-palm pointer origin mark + subtle link to fingertip endpoint
      const palmIdxs = [0, 5, 9, 13, 17];
      let pmx = 0;
      let pmy = 0;
      for (let k = 0; k < palmIdxs.length; k++) {
        pmx += landmarks[palmIdxs[k]].x * w;
        pmy += landmarks[palmIdxs[k]].y * h;
      }
      pmx /= 5.0;
      pmy /= 5.0;
      ctx.beginPath();
      ctx.moveTo(pmx, pmy);
      ctx.lineTo(landmarks[8].x * w, landmarks[8].y * h);
      ctx.strokeStyle = "rgba(120, 210, 240, 0.45)";
      ctx.lineWidth = 1.2;
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(pmx, pmy, 9, 0, Math.PI * 2);
      ctx.strokeStyle = "#34d399";
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(pmx, pmy, 3.2, 0, Math.PI * 2);
      ctx.fill();
    });

    ctx.restore();
  }
}

window.HandTracker = HandTracker;
