/**
 * GestureFlow AI — Optional Authenticated Localhost Desktop Cursor Bridge
 * Forwards browser MediaPipe hand landmarks to local `python -m gestureflow_ai --bridge`
 * on 127.0.0.1:8765 using a user-supplied session token so OS cursor control works globally.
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

  async checkHealth() {
    try {
      const res = await fetch(`${this.baseUrl}/v1/health`, { method: "GET" });
      if (!res.ok) return { ok: false, error: `HTTP ${res.status}` };
      return await res.json();
    } catch (_) {
      return { ok: false, error: "Bridge offline (start Run_Desktop_Bridge.bat)" };
    }
  }

  async connect(token) {
    this.token = String(token || "").trim();
    if (!this.token) {
      this._setStatus("Enter Session Token from Run_Desktop_Bridge.bat", false);
      return false;
    }

    const health = await this.checkHealth();
    if (!health.ok) {
      this._setStatus(health.error || "Desktop bridge is not running", false);
      return false;
    }
    if (health.supported_os === false) {
      this._setStatus("OS cursor injection requires Windows (bridge reached).", false);
      return false;
    }

    // Validate token cleanly with a release ping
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
        this._setStatus("Invalid Session Token — check bridge terminal", false);
        return false;
      }
      if (!res.ok) {
        this._setStatus(`Bridge error HTTP ${res.status}`, false);
        return false;
      }
      this.connected = true;
      this._setStatus("Connected — controlling full Windows desktop cursor", true);
      return true;
    } catch (_) {
      this._setStatus("Could not reach http://127.0.0.1:8765", false);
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
