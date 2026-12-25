"""Desktop, Start Menu (Windows Search), 24/7 Startup, and macOS .app installers."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from gestureflow_ai.paths import get_app_root, get_resource_path

APP_NAME = "GestureFlow AI"
STARTUP_LINK_NAME = "GestureFlow AI (24-7 Tray).lnk"
ICON_REL_ICO = Path("gestureflow_ai") / "assets" / "GestureFlowAI.ico"
ICON_REL_PNG = Path("gestureflow_ai") / "assets" / "GestureFlowAI.png"


def generate_app_icons(root: Path | None = None) -> tuple[Path, Path]:
    """Generate crisp multi-resolution PNG and ICO app icons for Windows & macOS."""
    app_root = root or get_app_root()
    ico_path = app_root / ICON_REL_ICO
    png_path = app_root / ICON_REL_PNG
    try:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        size = 512
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Crystal obsidian-sapphire rounded squircle tile
        draw.rounded_rectangle((18, 18, 494, 494), radius=116, fill=(8, 22, 44, 255))
        draw.rounded_rectangle(
            (24, 24, 488, 488), radius=110, fill=(13, 38, 72, 248), outline=(92, 225, 250, 230), width=6
        )
        # Specular top glass highlight arc
        draw.rounded_rectangle(
            (38, 36, 474, 210), radius=88, fill=(56, 189, 248, 36)
        )
        # Outer cyan orbit ring
        draw.ellipse((96, 96, 416, 416), outline=(34, 211, 238, 255), width=20)
        # Inner mint emerald aura ring
        draw.ellipse((146, 146, 366, 366), outline=(52, 211, 153, 210), width=10)
        # Optical palm/cursor focal node + crosshair ticks
        draw.ellipse((202, 202, 310, 310), fill=(240, 253, 255, 255))
        draw.ellipse((220, 220, 292, 292), fill=(14, 165, 233, 255))
        draw.line((256, 68, 256, 134), fill=(186, 230, 253, 240), width=10)
        draw.line((256, 378, 256, 444), fill=(186, 230, 253, 240), width=10)
        draw.line((68, 256, 134, 256), fill=(186, 230, 253, 240), width=10)
        draw.line((378, 256, 444, 256), fill=(186, 230, 253, 240), width=10)

        img.save(png_path, format="PNG")
        img.save(
            ico_path,
            format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    except OSError:
        # Bundled read-only installations (Program Files / .app / frozen bundle)
        # already ship with pre-generated icons; fall back to bundled assets.
        if not ico_path.is_file() or not png_path.is_file():
            bundled_ico = get_resource_path(ICON_REL_ICO)
            bundled_png = get_resource_path(ICON_REL_PNG)
            return bundled_ico, bundled_png
    return ico_path, png_path


def resolve_pythonw_executable(root: Path | None = None) -> Path:
    """Resolve the windowless Python GUI executable for Desktop & Search launches."""
    app_root = root or get_app_root()
    venv_pyw = app_root / ".gestureflow_env" / "Scripts" / "pythonw.exe"
    if venv_pyw.is_file():
        return venv_pyw
    cur_pyw = Path(sys.executable).with_name("pythonw.exe")
    if cur_pyw.is_file():
        return cur_pyw
    return Path(sys.executable)


def resolve_launch_target(
    root: Path | None = None,
    extra_args: str = "",
) -> tuple[Path, str, Path]:
    """Return (executable, arguments, working_dir) preferring built GestureFlowAI.exe."""
    app_root = root or get_app_root()
    exe_candidates = [
        app_root / "dist" / "GestureFlowAI" / "GestureFlowAI.exe",
        app_root / "GestureFlowAI.exe",
    ]
    for candidate in exe_candidates:
        if candidate.is_file():
            return candidate, extra_args.strip(), candidate.parent

    pyw = resolve_pythonw_executable(app_root)
    base_args = "-m gestureflow_ai"
    if extra_args.strip():
        base_args = f"{base_args} {extra_args.strip()}"
    return pyw, base_args, app_root


def _startup_shortcut_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return (
        Path(appdata)
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
        / STARTUP_LINK_NAME
    )


def _create_windows_shortcut(
    *,
    shortcut_path: Path,
    target_path: Path,
    arguments: str,
    working_dir: Path,
    icon_path: Path,
    description: str,
    window_style: int = 1,
) -> None:
    if sys.platform != "win32":
        return
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    esc = lambda s: str(s).replace("'", "''")
    ps = (
        f"$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{esc(shortcut_path)}'); "
        f"$s.TargetPath = '{esc(target_path)}'; "
        f"$s.Arguments = '{esc(arguments)}'; "
        f"$s.WorkingDirectory = '{esc(working_dir)}'; "
        f"$s.IconLocation = '{esc(icon_path)},0'; "
        f"$s.Description = '{esc(description)}'; "
        f"$s.WindowStyle = {int(window_style)}; "
        f"$s.Save()"
    )
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
        check=True,
        capture_output=True,
        text=True,
        creationflags=creation_flags,
    )


def _resolve_windows_desktop() -> Path:
    if sys.platform == "win32":
        try:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            res = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-Command",
                    "[Environment]::GetFolderPath('Desktop')",
                ],
                capture_output=True,
                text=True,
                creationflags=creation_flags,
            )
            found = (res.stdout or "").strip()
            if found:
                return Path(found)
        except Exception:
            pass
    return Path.home() / "Desktop"


def is_windows_autostart_enabled() -> bool:
    """Return True if the 24/7 Startup tray shortcut currently exists."""
    return sys.platform == "win32" and _startup_shortcut_path().is_file()


def set_windows_autostart(enabled: bool, root: Path | None = None) -> bool:
    """Enable or disable 24/7 background tray auto-start on Windows login."""
    if sys.platform != "win32":
        return False
    app_root = root or get_app_root()
    startup_lnk = _startup_shortcut_path()
    if not enabled:
        startup_lnk.unlink(missing_ok=True)
        return False
    ico_path, _ = generate_app_icons(app_root)
    target_exe, target_args, target_cwd = resolve_launch_target(app_root, "--tray")
    _create_windows_shortcut(
        shortcut_path=startup_lnk,
        target_path=target_exe,
        arguments=target_args,
        working_dir=target_cwd,
        icon_path=ico_path,
        description="GestureFlow AI 24/7 Background Tray & Voice Wake",
        window_style=7,
    )
    return True


def install_windows_app(
    *,
    root: Path | None = None,
    enable_247_autostart: bool = True,
) -> dict[str, Path]:
    """Install Desktop shortcut, Windows Search Bar Start Menu shortcuts, and 24/7 Startup."""
    app_root = root or get_app_root()
    ico_path, png_path = generate_app_icons(app_root)
    created: dict[str, Path] = {"ico": ico_path, "png": png_path}
    if sys.platform != "win32":
        return created

    exe_normal, args_normal, cwd_normal = resolve_launch_target(app_root)
    exe_tray, args_tray, cwd_tray = resolve_launch_target(app_root, "--tray")
    exe_bridge, args_bridge, cwd_bridge = resolve_launch_target(app_root, "--bridge")
    desktop_dir = _resolve_windows_desktop()
    appdata = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    programs_dir = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    app_folder = programs_dir / APP_NAME

    targets = [
        (
            "desktop",
            desktop_dir / f"{APP_NAME}.lnk",
            exe_normal,
            args_normal,
            cwd_normal,
            "Launch GestureFlow AI Desktop & Voice Control",
            1,
        ),
        (
            "start_menu_root",
            programs_dir / f"{APP_NAME}.lnk",
            exe_normal,
            args_normal,
            cwd_normal,
            "GestureFlow AI — Offline Hand Gesture & Voice Control",
            1,
        ),
        (
            "start_menu_folder",
            app_folder / f"{APP_NAME}.lnk",
            exe_normal,
            args_normal,
            cwd_normal,
            "GestureFlow AI — Offline Hand Gesture & Voice Control",
            1,
        ),
        (
            "start_menu_tray",
            app_folder / "GestureFlow AI (24-7 Background Tray).lnk",
            exe_tray,
            args_tray,
            cwd_tray,
            "Start GestureFlow AI silently in the taskbar tray (24/7)",
            7,
        ),
        (
            "start_menu_bridge",
            app_folder / "GestureFlow AI (Web Desktop Bridge).lnk",
            exe_bridge,
            args_bridge,
            cwd_bridge,
            "Start localhost bridge for GestureFlow AI Web App",
            1,
        ),
    ]

    for key, lnk_path, target_exe, args, cwd, desc, win_style in targets:
        _create_windows_shortcut(
            shortcut_path=lnk_path,
            target_path=target_exe,
            arguments=args,
            working_dir=cwd,
            icon_path=ico_path,
            description=desc,
            window_style=win_style,
        )
        created[key] = lnk_path

    if enable_247_autostart:
        set_windows_autostart(True, app_root)
        created["startup"] = _startup_shortcut_path()

    # Register App Paths under HKCU so Win+R / Windows Search recognizes GestureFlowAI
    try:
        import winreg

        with winreg.CreateKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\App Paths\GestureFlow AI.exe",
        ) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(exe_normal))
            winreg.SetValueEx(key, "Path", 0, winreg.REG_SZ, str(cwd_normal))
    except Exception:
        pass

    return created


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install GestureFlow AI shortcuts & icons.")
    parser.add_argument("--install", action="store_true", help="Install Desktop, Start Menu Search & 24/7 Startup shortcuts")
    parser.add_argument("--no-autostart", action="store_true", help="Skip 24/7 login Startup shortcut")
    parser.add_argument("--icons-only", action="store_true", help="Generate PNG/ICO application icons only")
    args = parser.parse_args(argv)

    if args.icons_only and not args.install:
        ico, png = generate_app_icons()
        print(f"Icons generated: {ico} | {png}")
        return 0

    created = install_windows_app(enable_247_autostart=not args.no_autostart)
    for key, path in created.items():
        print(f"{key}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
