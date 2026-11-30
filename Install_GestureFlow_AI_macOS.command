#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec bash ./scripts/build_macos_app.sh
