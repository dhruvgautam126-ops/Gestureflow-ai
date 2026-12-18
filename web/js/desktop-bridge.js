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
    this.pointerInFlight = false;
    this.seq = 0;
    this.lastStatus = "Disconnected";
    this.onStatusChange = null;
    this._aesKey = null;
    this._aesKeyToken = "";
  }

  _isAllowedBridgeHost(hostname) {
    const h = String(hostname || "").toLowerCase();
    if (h === "127.0.0.1" || h === "localhost" || h === "::1" || h.endsWith(".local")) {
      return true;
    }
    const ipv4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(h);
    if (!ipv4) return false;
    const a = Number(ipv4[1]);
    const b = Number(ipv4[2]);
    if (a === 10 || a === 127) return true;
    if (a === 192 && b === 168) return true;
    if (a === 172 && b >= 16 && b <= 31) return true;
    if (a === 169 && b === 254) return true;
    return false;
  }

  async _getAesKey() {
    if (!this.token || !window.isSecureContext || !window.crypto || !window.crypto.subtle) {
      return null;
    }
    if (this._aesKey && this._aesKeyToken === this.token) {
      return this._aesKey;
    }
    try {
      const enc = new TextEncoder();
      const baseKey = await window.crypto.subtle.importKey(
        "raw",
        enc.encode(this.token),
        "PBKDF2",
        false,
        ["deriveKey"]
      );
      const aesKey = await window.crypto.subtle.deriveKey(
        {
          name: "PBKDF2",
          salt: enc.encode("GestureFlowBridge-Salt-v1"),
          iterations: 200000,
          hash: "SHA-256",
        },
        baseKey,
        { name: "AES-GCM", length: 256 },
        false,
        ["encrypt"]
      );
      this._aesKey = aesKey;
      this._aesKeyToken = this.token;
      return aesKey;
    } catch (_) {
      return null;
    }
  }

  async _encodePost(payload) {
    const key = await this._getAesKey();
    const rawJson = JSON.stringify(payload || {});
    if (!key) {
      return {
        body: rawJson,
        headers: {
          "Content-Type": "application/json",
          "X-GestureFlow-Token": this.token,
        },
      };
    }
    const enc = new TextEncoder();
    const nonce = window.crypto.getRandomValues(new Uint8Array(12));
    const ctBuf = await window.crypto.subtle.encrypt(
      {
        name: "AES-GCM",
        iv: nonce,
        additionalData: enc.encode("gestureflow-bridge-v1"),
      },
      key,
      enc.encode(rawJson)
    );
    const toB64 = (bytes) => {
      let s = "";
      for (let i = 0; i < bytes.length; i += 1) s += String.fromCharCode(bytes[i]);
      return btoa(s);
    };
    return {
      body: JSON.stringify({
        v: 1,
        alg: "aes-256-gcm-v1",
        nonce: toB64(nonce),
        ct: toB64(new Uint8Array(ctBuf)),
      }),
      headers: {
        "Content-Type": "application/json",
        "X-GestureFlow-Token": this.token,
        "X-GestureFlow-Encrypted": "aes-256-gcm-v1",
      },
    };
  }

  setBaseUrl(rawUrl) {
    let clean = String(rawUrl || "http://127.0.0.1:8765").trim().replace(/\/+$/, "");
    if (clean && !/^https?:\/\//i.test(clean)) {
      clean = `http://${clean}`;
    }
    try {
      const parsed = new URL(clean || "http://127.0.0.1:8765");
      if (!this._isAllowedBridgeHost(parsed.hostname)) {
        this.baseUrl = "http://127.0.0.1:8765";
        return this.baseUrl;
      }
      this.baseUrl = `${parsed.protocol}//${parsed.host}`;
    } catch (_) {
      this.baseUrl = "http://127.0.0.1:8765";
    }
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

    this._encodePost({
      landmarks,
      worldLandmarks: worldLandmarks || null,
      gesture,
      handedness,
      mirror: isMirrored,
      seq: this.seq,
    })
      .then((packet) => {
        if (!this.connected) return null;
        return fetch(`${this.baseUrl}/v1/landmarks`, {
          method: "POST",
          headers: packet.headers,
          body: packet.body,
        });
      })
      .then((r) => (r && r.ok ? r.json() : null))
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
    if (this.pointerInFlight && !click && !scroll) return;
    this.pointerInFlight = true;
    this._encodePost({ dx, dy, click, scroll })
      .then((packet) => {
        if (!this.connected) return null;
        return fetch(`${this.baseUrl}/v1/pointer`, {
          method: "POST",
          headers: packet.headers,
          body: packet.body,
        });
      })
      .catch(() => {})
      .finally(() => {
        this.pointerInFlight = false;
      });
  }

  notifyNoHand() {
    if (!this.connected || this.inFlight) return;
    this.inFlight = true;
    this._encodePost({})
      .then((packet) =>
        fetch(`${this.baseUrl}/v1/release`, {
          method: "POST",
          headers: packet.headers,
          body: packet.body,
        })
      )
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
