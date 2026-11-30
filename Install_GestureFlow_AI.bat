@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

echo ==============================================================
echo   GestureFlow AI - Windows App, Search Bar & 24/7 Tray Setup
echo ==============================================================
echo.

set "BASE_PY="
where python.exe >nul 2>&1
if %errorlevel% equ 0 (
    for /f "delims=" %%P in ('where python.exe') do (
        if not defined BASE_PY set "BASE_PY=%%P"
    )
)

if not defined BASE_PY (
    for %%V in (3.14 3.13 3.12 3.11 3.10) do (
        if not defined BASE_PY (
            py -%%V -c "import sys; print(sys.executable)" >nul 2>&1
            if !errorlevel! equ 0 (
                for /f "delims=" %%P in ('py -%%V -c "import sys; print(sys.executable)"') do set "BASE_PY=%%P"
            )
        )
    )
)

if not defined BASE_PY (
    echo ERROR: Python 3.10 - 3.14 was not found on this PC.
    echo Install Python from https://www.python.org/downloads/ with "Add python.exe to PATH" enabled.
    pause
    exit /b 1
)

echo Using Python: "%BASE_PY%"

if not exist ".gestureflow_env\Scripts\python.exe" (
    echo Creating local virtual environment in .gestureflow_env ...
    "%BASE_PY%" -m venv ".gestureflow_env"
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )
)

echo Installing required packages from requirements.txt ...
".gestureflow_env\Scripts\python.exe" -m pip install --upgrade pip
".gestureflow_env\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Package installation failed. Check internet access and retry.
    pause
    exit /b 1
)

echo Verifying GestureFlow AI installation ...
".gestureflow_env\Scripts\python.exe" -c "import gestureflow_ai, mediapipe, cv2, numpy, PIL; from gestureflow_ai.hand_gesture_advanced import HAND_MODEL; assert HAND_MODEL.is_file(), f'Missing model: {HAND_MODEL}'; print('Verification PASSED')"
if errorlevel 1 (
    echo ERROR: Verification failed.
    pause
    exit /b 1
)

echo Installing Desktop shortcut, Windows Search Bar Start Menu app, and 24/7 Tray Startup ...
".gestureflow_env\Scripts\python.exe" -m gestureflow_ai.app_installer --install
if errorlevel 1 (
    echo WARNING: Some shortcuts could not be created cleanly.
)

echo.
echo Setup complete!
echo  - Desktop Shortcut: "GestureFlow AI"
echo  - Windows Search Bar: Type "GestureFlow AI" to launch directly
echo  - 24/7 Background Mode: Starts in your taskbar tray on Windows login
echo.
echo Launching GestureFlow AI ...
call "%~dp0Run_GestureFlow_AI.bat"
exit /b 0
