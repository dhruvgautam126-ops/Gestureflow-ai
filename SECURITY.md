# Security Architecture & Reporting

GestureFlow AI runs 100% locally on your device — camera tracking, hand gesture inference, Virtual Mouse control, and OpenWhispr speech recognition operate without cloud servers or analytics.

## Built-In Protections

- **Zero Silent Background Camera Access:**
  - **Windows / macOS Desktop:** Minimizing to taskbar or hiding to Shadow Sleep tray immediately stops the camera hardware and disables AI capture unless Mini PiP is explicitly open on screen.
  - **Android Mobile & Tablet:** Entering Shadow Sleep or backgrounding `MainActivity` automatically stops CameraX (`lockCameraForBackground()`), keeping only optional offline voice wake active until you return or explicitly open the visible Mini View overlay.
  - **iOS & Web / PWA:** Switching tabs, hiding the window, or backgrounding the iOS app (`UIApplication.didEnterBackgroundNotification` / `visibilitychange`) automatically stops active webcam tracks. `WKWebView` media permissions are strictly restricted to loopback (`127.0.0.1` / `localhost`) and `dhruvgautam126-ops.github.io`.
- **AES-256-GCM Encryption & Brute-Force Lockout:**
  - **LAN Share Drop & Air-Grab:** Streams are encrypted end-to-end with **AES-256-GCM** + per-transfer 100,000-iteration PBKDF2-HMAC-SHA256 keys derived from the 8-digit pairing/pickup code (`aes-256-gcm-v1`), with per-chunk authentication + EOF sentinel tags, private-LAN-only target checks, and automatic 30-second rate-limit lockouts after 5 invalid code attempts. Android UDP discovery never broadcasts pairing secrets.
  - **Desktop Cursor Bridge:** Uses a 192-bit session token (`secrets.token_urlsafe(24)`), constant-time verification (`hmac.compare_digest`), brute-force lockout (`429`), origin whitelisting, finite coordinate bounds validation, and **AES-256-GCM** encrypted payload envelopes (`X-GestureFlow-Encrypted: aes-256-gcm-v1`) across Desktop, Android, and Web.
- **App & Binary Hardening:**
  - Android disables ADB/cloud backups (`android:allowBackup="false"`), enforces a strict `network_security_config.xml` denying public internet cleartext HTTP, and enables R8/ProGuard code minification & obfuscation in release builds.
  - Web enforces Content Security Policy (`object-src 'none'`, restricted `script-src` / `connect-src`) and zero frame storage on disk.

## Reporting a Vulnerability

Report security issues privately to the repository owner before publishing details or sharing a PoC. Never commit passwords, API keys, pairing tokens, or private credentials into source files, issues, or screenshots.
