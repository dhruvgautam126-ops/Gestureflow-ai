"""Run GestureFlow AI with: python -m gestureflow_ai (or --bridge for Desktop Bridge)."""

from __future__ import annotations

import os
import sys

# Suppress verbose C++ TensorFlow/LiteRT/MediaPipe startup logs in PowerShell.
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("GLOG_minloglevel", "3")
os.environ.setdefault("ABSL_MIN_LOG_LEVEL", "2")


if __name__ == "__main__":
    if "--bridge" in sys.argv[1:]:
        idx = sys.argv.index("--bridge")
        bridge_args = sys.argv[1:idx] + sys.argv[idx + 1 :]
        sys.argv = [sys.argv[0]] + bridge_args
        from gestureflow_ai.desktop_bridge import main as bridge_main

        bridge_main()

    print("Launching GestureFlow AI...", flush=True)
    from gestureflow_ai.ui.liquid_glass_window import main

    try:
        main()
    except KeyboardInterrupt:
        print("GestureFlow AI closed.", flush=True)
        sys.exit(0)
