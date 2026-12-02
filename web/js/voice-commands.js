/**
 * GestureFlow AI — Mobile & Web Voice Commands + OpenWhispr Dictation HUD
 * Matches the desktop voice vocabulary:
 *   "find", "select the camera number 1", "activate camera" / "open camera",
 *   "switch on/off the ai", "switch on/off the mouse", "display",
 *   "repository" / "open repositories", "open wispr" / "close wispr",
 *   "mini", "shadow sleep" / "close", "arise" / "open".
 */

(function () {
  const SPOKEN_DIGITS = {
    zero: "0",
    one: "1",
    two: "2",
    three: "3",
    four: "4",
    five: "5",
    six: "6",
    seven: "7",
    eight: "8",
    nine: "9",
    won: "1",
    to: "2",
    too: "2",
    for: "4",
  };

  function normalizeVoicePhrase(raw) {
    let text = String(raw || "").toLowerCase().trim();
    text = text.replace(/[^a-z0-9\s]/g, " ");
    text = text.replace(/\s+/g, " ").trim();
    text = text
      .replace(/\b(?:whisper|wispar|vesper|vissper|visper|whisp|with\s+spear|with\s+severe|this\s+per|with\s+her)\b/g, "wispr")
      .replace(/\b(?:gesture\s*flow|just\s*a\s*flow)\b/g, "gestureflow")
      .replace(/\b(?:a\s+i|eye)\b/g, "ai");
    return text;
  }

  function parseVoiceCommand(raw) {
    const clean = normalizeVoicePhrase(raw);
    if (!clean) return null;

    if (/\b(?:open wispr|wispr open|start wispr|wispr on|open keyboard|voice keyboard)\b/.test(clean)) {
      return "wispr_open";
    }
    if (/\b(?:close wispr|wispr close|stop wispr|wispr off|close keyboard)\b/.test(clean)) {
      return "wispr_close";
    }

    const withDigits = clean
      .split(" ")
      .map((w) => SPOKEN_DIGITS[w] || w)
      .join(" ");
    const camMatch = withDigits.match(/\b(?:select(?:\s+the)?\s+)?(?:camera|cam)(?:\s+number)?\s+(\d+)\b/);
    if (camMatch) {
      return `camera_select:${Number.parseInt(camMatch[1], 10)}`;
    }

    if (/\b(?:find|find camera|camera finder|open finder|scan camera|search camera)\b/.test(clean)) {
      return "camera_find";
    }
    if (/\b(?:activate camera|open camera|start camera|turn on camera|camera on)\b/.test(clean)) {
      return "camera_on";
    }
    if (/\b(?:deactivate camera|close camera|stop camera|turn off camera|camera off)\b/.test(clean)) {
      return "camera_off";
    }

    if (/\b(?:switch on and switch off|switch on off|toggle)\s+(?:the\s+)?ai\b/.test(clean)) {
      return "ai_toggle";
    }
    if (/\b(?:switch on|turn on|activate|enable)\s+(?:the\s+)?ai\b|\bai on\b/.test(clean)) {
      return "ai_on";
    }
    if (/\b(?:switch off|turn off|deactivate|disable)\s+(?:the\s+)?ai\b|\bai off\b/.test(clean)) {
      return "ai_off";
    }

    if (/\b(?:switch on and switch off|switch on off|toggle)\s+(?:the\s+)?(?:mouse|cursor)\b/.test(clean)) {
      return "mouse_toggle";
    }
    if (/\b(?:switch on|turn on|activate|enable)\s+(?:the\s+)?(?:mouse|cursor)\b|\b(?:mouse|cursor) on\b/.test(clean)) {
      return "mouse_on";
    }
    if (/\b(?:switch off|turn off|deactivate|disable|close)\s+(?:the\s+)?(?:mouse|cursor)\b|\b(?:mouse|cursor)\s+(?:off|close)\b/.test(clean)) {
      return "mouse_off";
    }

    if (/\b(?:full\s*to\s*full\s*screen|full\s*screen|fullscreen)\b/.test(clean)) {
      if (/\b(?:exit|leave|off|close|stop|disable|normal|restore)\b/.test(clean)) {
        return "fullscreen_off";
      }
      return "fullscreen_on";
    }
    if (/\b(?:expand|expanded|maximize|maximise)\b/.test(clean)) {
      return "expand";
    }

    if (/\b(?:display|show guide|open guide|display guide)\b/.test(clean)) {
      return "guide_open";
    }
    if (/\b(?:repository|repositories|open repository|open repositories|github repo)\b/.test(clean)) {
      return "repo_open";
    }

    if (/\b(?:mini|minimize|mini view|mini viewer|gestureflow mini)\b/.test(clean)) {
      return "mini";
    }
    if (/\b(?:shadow sleep|sleep|close|hide|gestureflow close)\b/.test(clean)) {
      return "hide";
    }
    if (/\b(?:arise|arises|a rise|uh rise|rise|arrive|arrived|her eyes|a rice|open|show|gestureflow arise|open gestureflow)\b/.test(clean)) {
      return "show";
    }
    return null;
  }

  function cleanDictationText(raw) {
    let text = String(raw || "").trim();
    text = text.replace(/^(?:open\s+(?:wispr|whisper|vesper|with\s+spear|with\s+severe|this\s+per)|(?:wispr|whisper|vesper)\s+open)\b[\s,.:;-]*/i, "");
    const closeMatch = text.match(/[\s,.:;-]*(?:(?:close|stop|clothes|closed)\s+(?:wispr|whisper|vesper|with\s+spear|with\s+severe|this\s+per|with\s+her)|(?:wispr|whisper)\s+close)[.!?]*$/i);
    let closedByCommand = false;
    if (closeMatch) {
      closedByCommand = true;
      text = text.slice(0, closeMatch.index).trim();
    }
    text = text
      .replace(/\bi\b/g, "I")
      .replace(/\b(im)\b/gi, "I'm")
      .replace(/\b(dont)\b/gi, "don't")
      .replace(/\b(cant)\b/gi, "can't")
      .replace(/\b(wont)\b/gi, "won't")
      .replace(/\s+/g, " ")
      .trim();
    return { text, closedByCommand };
  }

  class MobileVoiceController {
    constructor(handlers) {
      this.handlers = handlers || {};
      this.listening = false;
      this.wisprOpen = false;
      this.recognition = null;
      this.lastActionAt = 0;
      this.lastActionKey = "";
      this.wisprSilenceTimer = null;
      this.wisprBuffer = "";
    }

    isSupported() {
      return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition || window.GestureFlowAndroid?.startVoice || window.webkit?.messageHandlers?.gestureFlowiOS);
    }

    toggleListening() {
      if (this.listening) {
        this.stop();
        return false;
      }
      return this.start();
    }

    start() {
      if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.startVoice === "function") {
        this.listening = true;
        window.GestureFlowAndroid.startVoice();
        if (this.handlers.onStatus) this.handlers.onStatus("Android voice listening", true);
        return true;
      }
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        try {
          this.listening = true;
          window.webkit.messageHandlers.gestureFlowiOS.postMessage({ action: "startVoice" });
          if (this.handlers.onStatus) this.handlers.onStatus("iOS voice listening", true);
          return true;
        } catch (_) {}
      }
      const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!Rec) {
        this.listening = false;
        if (this.handlers.onStatus) {
          this.handlers.onStatus("Voice mic unavailable in this browser; native bridge ready", false);
        }
        return false;
      }
      if (this.listening && this.recognition) return true;
      try {
        const rec = new Rec();
        rec.lang = "en-US";
        rec.continuous = true;
        rec.interimResults = true;
        rec.maxAlternatives = 1;

        rec.onstart = () => {
          this.listening = true;
          if (this.handlers.onStatus) this.handlers.onStatus("Voice listening", true);
        };
        rec.onresult = (event) => {
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const res = event.results[i];
            const transcript = res && res[0] ? res[0].transcript : "";
            this.handleTranscript(transcript, Boolean(res.isFinal));
          }
        };
        rec.onerror = (err) => {
          if (err && (err.error === "not-allowed" || err.error === "service-not-allowed")) {
            this.listening = false;
            if (this.handlers.onStatus) this.handlers.onStatus("Mic permission blocked", false);
          }
        };
        rec.onend = () => {
          if (this.listening) {
            setTimeout(() => {
              if (this.listening) {
                try { rec.start(); } catch (_) {}
              }
            }, 220);
          } else if (this.handlers.onStatus) {
            this.handlers.onStatus("Voice off", false);
          }
        };
        this.recognition = rec;
        this.listening = true;
        rec.start();
        return true;
      } catch (_) {
        this.listening = false;
        return false;
      }
    }

    stop() {
      this.listening = false;
      clearTimeout(this.wisprSilenceTimer);
      if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.stopVoice === "function") {
        try { window.GestureFlowAndroid.stopVoice(); } catch (_) {}
      }
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        try { window.webkit.messageHandlers.gestureFlowiOS.postMessage({ action: "stopVoice" }); } catch (_) {}
      }
      if (this.recognition) {
        try { this.recognition.stop(); } catch (_) {}
        this.recognition = null;
      }
      if (this.handlers.onStatus) this.handlers.onStatus("Voice off", false);
    }

    openWispr() {
      this.wisprOpen = true;
      this.wisprBuffer = "";
      this._resetWisprSilenceTimer();
      if (!this.listening) this.start();
      if (this.handlers.onWisprState) this.handlers.onWisprState(true, "Listening for speech…");
    }

    closeWispr(commitText = true) {
      clearTimeout(this.wisprSilenceTimer);
      this.wisprSilenceTimer = null;
      const finalText = this.wisprBuffer.trim();
      this.wisprOpen = false;
      this.wisprBuffer = "";
      if (this.handlers.onWisprState) this.handlers.onWisprState(false, "");
      if (commitText && finalText && this.handlers.onWisprCommit) {
        this.handlers.onWisprCommit(finalText);
      }
    }

    _resetWisprSilenceTimer() {
      clearTimeout(this.wisprSilenceTimer);
      this.wisprSilenceTimer = setTimeout(() => {
        if (this.wisprOpen) this.closeWispr(true);
      }, 6000);
    }

    handleTranscript(rawTranscript, isFinal = true) {
      if (!rawTranscript || !String(rawTranscript).trim()) return null;

      if (this.wisprOpen) {
        this._resetWisprSilenceTimer();
        const { text, closedByCommand } = cleanDictationText(rawTranscript);
        if (text) this.wisprBuffer = text;
        if (this.handlers.onWisprState) {
          this.handlers.onWisprState(true, text || "Listening…");
        }
        if (closedByCommand) {
          this.closeWispr(true);
          return "wispr_close";
        }
        if (isFinal && text) {
          this.closeWispr(true);
        }
        return "wispr_dictation";
      }

      const norm = normalizeVoicePhrase(rawTranscript);
      if (
        !isFinal &&
        /^(?:open|close|exit|full|full\s+to|enable|disable|switch(?:\s+(?:on|off)(?:\s+and(?:\s+switch)?(?:\s+off)?)?)?|turn(?:\s+(?:on|off))?|activate|deactivate|select(?:\s+the)?(?:\s+camera(?:\s+number)?)?|camera(?:\s+number)?|gesture|gestureflow)$/.test(
          norm
        )
      ) {
        return null;
      }

      const cmd = parseVoiceCommand(rawTranscript);
      if (!cmd) return null;

      const now = performance.now();
      if (cmd === this.lastActionKey && now - this.lastActionAt < 900) {
        return null;
      }
      this.lastActionAt = now;
      this.lastActionKey = cmd;

      if (cmd === "wispr_open") {
        this.openWispr();
        return cmd;
      }
      if (this.handlers.onCommand) {
        this.handlers.onCommand(cmd, rawTranscript);
      }
      return cmd;
    }
  }

  window.GestureFlowVoice = {
    parseVoiceCommand,
    normalizeVoicePhrase,
    cleanDictationText,
    MobileVoiceController,
  };
})();
