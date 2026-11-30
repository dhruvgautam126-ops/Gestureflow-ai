#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "============================================================"
echo "  GestureFlow AI — macOS .app, Desktop & 24/7 Tray Installer"
echo "============================================================"

PY_BIN="$(command -v python3 || true)"
if [[ -z "$PY_BIN" ]]; then
  echo "ERROR: python3 not found. Install Python 3.10–3.14 from https://www.python.org/downloads/macos/ or Homebrew."
  exit 1
fi

VENV_DIR="$ROOT_DIR/.gestureflow_env"
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  echo "Creating macOS virtual environment in $VENV_DIR ..."
  "$PY_BIN" -m venv "$VENV_DIR"
fi

VENV_PY="$VENV_DIR/bin/python"
"$VENV_PY" -m pip install --upgrade pip
"$VENV_PY" -m pip install -r "$ROOT_DIR/requirements-macos.txt"

echo "Generating app icon assets ..."
"$VENV_PY" -m gestureflow_ai.app_installer --icons-only
ICON_PNG="$ROOT_DIR/gestureflow_ai/assets/GestureFlowAI.png"

APP_TARGET="/Applications/GestureFlow AI.app"
if [[ ! -w "/Applications" ]]; then
  APP_TARGET="$HOME/Applications/GestureFlow AI.app"
  mkdir -p "$HOME/Applications"
fi

echo "Building macOS bundle at: $APP_TARGET"
rm -rf "$APP_TARGET"
mkdir -p "$APP_TARGET/Contents/MacOS" "$APP_TARGET/Contents/Resources"

# Convert PNG -> native macOS .icns when iconutil/sips exist
ICONSET_DIR="$(mktemp -d)/GestureFlowAI.iconset"
mkdir -p "$ICONSET_DIR"
if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1 && [[ -f "$ICON_PNG" ]]; then
  for sz in 16 32 128 256 512; do
    sips -z "$sz" "$sz" "$ICON_PNG" --out "$ICONSET_DIR/icon_${sz}x${sz}.png" >/dev/null
    sz2=$((sz * 2))
    sips -z "$sz2" "$sz2" "$ICON_PNG" --out "$ICONSET_DIR/icon_${sz}x${sz}@2x.png" >/dev/null
  done
  iconutil -c icns "$ICONSET_DIR" -o "$APP_TARGET/Contents/Resources/GestureFlowAI.icns" || cp "$ICON_PNG" "$APP_TARGET/Contents/Resources/GestureFlowAI.png"
fi
rm -rf "$(dirname "$ICONSET_DIR")"

cat > "$APP_TARGET/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>en</string>
  <key>CFBundleExecutable</key>
  <string>GestureFlowAI</string>
  <key>CFBundleIconFile</key>
  <string>GestureFlowAI</string>
  <key>CFBundleIdentifier</key>
  <string>com.gestureflow.ai</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>GestureFlow AI</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>2.0.0</string>
  <key>CFBundleVersion</key>
  <string>2.0.0</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSCameraUsageDescription</key>
  <string>GestureFlow AI uses your Mac camera offline to recognize hand gestures for cursor, scroll, and Air-Grab controls.</string>
  <key>NSMicrophoneUsageDescription</key>
  <string>GestureFlow AI uses optional local speech wake phrases ("GestureFlow arise" / "GestureFlow close").</string>
</dict>
</plist>
PLIST

cat > "$APP_TARGET/Contents/MacOS/GestureFlowAI" <<EOF
#!/usr/bin/env bash
cd "$ROOT_DIR"
exec "$VENV_PY" -m gestureflow_ai "\$@"
EOF
chmod +x "$APP_TARGET/Contents/MacOS/GestureFlowAI"

# Create Finder Desktop Alias & Refresh Spotlight
DESKTOP_ALIAS="$HOME/Desktop/GestureFlow AI"
rm -f "$DESKTOP_ALIAS" || true
if command -v osascript >/dev/null 2>&1; then
  osascript -e "tell application \"Finder\" to make alias file to POSIX file \"$APP_TARGET\" at POSIX file \"$HOME/Desktop\"" >/dev/null 2>&1 || ln -sf "$APP_TARGET" "$DESKTOP_ALIAS"
else
  ln -sf "$APP_TARGET" "$DESKTOP_ALIAS"
fi

# Register 24/7 Background LaunchAgent at login
LAUNCH_AGENTS="$HOME/Library/LaunchAgents"
PLIST_PATH="$LAUNCH_AGENTS/com.gestureflow.ai.tray.plist"
mkdir -p "$LAUNCH_AGENTS"
cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.gestureflow.ai.tray</string>
  <key>ProgramArguments</key>
  <array>
    <string>$APP_TARGET/Contents/MacOS/GestureFlowAI</string>
    <string>--tray</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$ROOT_DIR</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <false/>
</dict>
</plist>
EOF

launchctl unload "$PLIST_PATH" >/dev/null 2>&1 || true
launchctl load "$PLIST_PATH" >/dev/null 2>&1 || true

echo ""
echo "macOS Application installed cleanly:"
echo "  - App Bundle (Spotlight / Launchpad): $APP_TARGET"
echo "  - Desktop Shortcut Alias:             $DESKTOP_ALIAS"
echo "  - 24/7 Background LaunchAgent:        $PLIST_PATH"
echo "Launching GestureFlow AI ..."
open "$APP_TARGET"
