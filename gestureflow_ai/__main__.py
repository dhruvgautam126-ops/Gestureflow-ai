"""Run GestureFlow AI with: python -m gestureflow_ai (--bridge | --tray)."""

from __future__ import annotations

import os
import sys

# Under windowless pythonw.exe / .app launches, stdout/stderr may be None.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Suppress verbose C++ TensorFlow/LiteRT/MediaPipe startup logs in PowerShell.
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("GLOG_minloglevel", "3")
os.environ.setdefault("ABSL_MIN_LOG_LEVEL", "2")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--bridge" in args:
        idx = args.index("--bridge")
        sys.argv = [sys.argv[0]] + args[:idx] + args[idx + 1 :]
        from gestureflow_ai.desktop_bridge import main as bridge_main

        bridge_main()
        sys.exit(0)

    start_in_tray = ("--tray" in args) or ("--background" in args)
    print("Launching GestureFlow AI...", flush=True)
    from gestureflow_ai.ui.liquid_glass_window import main

    try:
        main(start_in_tray=start_in_tray)
    except KeyboardInterrupt:
        print("GestureFlow AI closed.", flush=True)
        sys.exit(0)
