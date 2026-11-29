"""Run GestureFlow AI with: python -m gestureflow_ai"""

from __future__ import annotations

if __name__ == "__main__":
    print("Launching GestureFlow AI...", flush=True)

import os
import sys

# Suppress verbose C++ TensorFlow/LiteRT/MediaPipe startup logs in PowerShell.
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("GLOG_minloglevel", "3")
os.environ.setdefault("ABSL_MIN_LOG_LEVEL", "2")

from gestureflow_ai.ui.liquid_glass_window import main


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("GestureFlow AI closed.", flush=True)
        sys.exit(0)
