/**
 * GestureFlow AI — Authenticated Localhost & LAN Desktop/Mobile Cursor Bridge
 * Forwards MediaPipe hand landmarks or mobile touch delta to Windows/macOS
 * `python -m gestureflow_ai --bridge [--lan]` using session token auth.
 */
class DesktopBridgeClient {
  constructor() {
    this.baseUrl = "http://127.0.0.1:8765";
    this.token = "";
    this.connected = false;
    this.inFlight = false;
    this.seq = 0;
    this.lastStatus = "Disconnected";
    this.onStatusChange = null;
  }

  setBaseUrl(rawUrl) {
    let clean = String(rawUrl || "http://127.0.0.1:8765").trim().replace(/\/+$/, "");
    if (clean && !/^https?:\/\//i.test(clean)) {
      clean = `http://${clean}`;
    }
    this.baseUrl = clean || "http://127.0.0.1:8765";
    return this.baseUrl;
  }

  async checkHealth(baseUrl = null) {
    if (baseUrl) this.setBaseUrl(baseUrl);
    try {
      const res = await fetch(`${this.baseUrl}/v1/health`, { method: "GET" });
      if (!res.ok) return { ok: false, error: `HTTP ${res.status}` };
      return await res.json();
    } catch (_) {
      return { ok: false, error: `Backend offline (${this.baseUrl})` };
    }
  }

  async connect(token, baseUrl = null) {
    if (baseUrl) this.setBaseUrl(baseUrl);
    this.token = String(token || "").trim();
    if (!this.token) {
      this._setStatus("Enter Session Token from Desktop Bridge", false);
      return false;
    }

    const health = await this.checkHealth();
    if (!health.ok) {
      this._setStatus(health.error || "Desktop/Mac backend is not running", false);
      return false;
    }
    if (health.supported_os === false) {
      this._setStatus("OS cursor backend requires Windows or macOS.", false);
      return false;
    }

    try {
      const res = await fetch(`${this.baseUrl}/v1/release`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-GestureFlow-Token": this.token,
        },
        body: "{}",
      });
      if (res.status === 401) {
        this._setStatus("Invalid Session Token — check backend terminal", false);
        return false;
      }
      if (!res.ok) {
        this._setStatus(`Bridge error HTTP ${res.status}`, false);
        return false;
      }
      this.connected = true;
      this._setStatus(`Connected to ${this.baseUrl} — driving OS white dot cursor`, true);
      return true;
    } catch (_) {
      this._setStatus(`Could not reach ${this.baseUrl}`, false);
      return false;
    }
  }

  async disconnect() {
    const prevToken = this.token;
    this.connected = false;
    this._setStatus("Disconnected", false);
    if (prevToken) {
      try {
        await fetch(`${this.baseUrl}/v1/stop`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-GestureFlow-Token": prevToken,
          },
          body: "{}",
        });
      } catch (_) {}
    }
  }

  sendLandmarks(landmarks, worldLandmarks, gesture, handedness, isMirrored) {
    if (!this.connected || this.inFlight || !landmarks || landmarks.length < 21) return;
    this.inFlight = true;
    this.seq += 1;

    fetch(`${this.baseUrl}/v1/landmarks`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-GestureFlow-Token": this.token,
      },
      body: JSON.stringify({
        landmarks,
        worldLandmarks: worldLandmarks || null,
        gesture,
        handedness,
        mirror: isMirrored,
        seq: this.seq,
      }),
    })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data && data.status && this.onStatusChange && data.status !== this.lastStatus) {
          this.lastStatus = data.status;
          this.onStatusChange(data.status, true);
        }
      })
      .catch(() => {})
      .finally(() => {
        this.inFlight = false;
      });
  }

  sendPointer(dx = 0, dy = 0, click = "", scroll = 0) {
    if (!this.connected) return;
    fetch(`${this.baseUrl}/v1/pointer`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-GestureFlow-Token": this.token,
      },
      body: JSON.stringify({ dx, dy, click, scroll }),
    }).catch(() => {});
  }

  notifyNoHand() {
    if (!this.connected || this.inFlight) return;
    this.inFlight = true;
    fetch(`${this.baseUrl}/v1/release`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-GestureFlow-Token": this.token,
      },
      body: "{}",
    })
      .catch(() => {})
      .finally(() => {
        this.inFlight = false;
      });
  }

  _setStatus(text, isConnected) {
    this.lastStatus = text;
    if (this.onStatusChange) this.onStatusChange(text, isConnected);
  }
}

window.DesktopBridgeClient = DesktopBridgeClient;
