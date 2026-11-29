"""Shared path helpers that work from source checkouts and frozen bundles."""

from __future__ import annotations

import sys
from pathlib import Path


def get_app_root() -> Path:
    """Return the package parent directory, supporting PyInstaller bundles."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def get_resource_path(*parts: str) -> Path:
    """Resolve a bundled asset path relative to the application root."""
    candidate = get_app_root().joinpath(*parts)
    if candidate.exists():
        return candidate
    if getattr(sys, "frozen", False):
        exe_relative = Path(sys.executable).resolve().parent.joinpath(*parts)
        if exe_relative.exists():
            return exe_relative
    return candidate
