@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PY_EXE="
set "CON_EXE="

if exist ".gestureflow_env\Scripts\pythonw.exe" (
    ".gestureflow_env\Scripts\python.exe" -c "import mediapipe, cv2, numpy, PIL" >nul 2>&1
    if !errorlevel! equ 0 (
        set "PY_EXE=.gestureflow_env\Scripts\pythonw.exe"
        set "CON_EXE=.gestureflow_env\Scripts\python.exe"
    )
)

if not defined PY_EXE (
    where pythonw.exe >nul 2>&1
    if !errorlevel! equ 0 (
        python -c "import mediapipe, cv2, numpy, PIL" >nul 2>&1
        if !errorlevel! equ 0 (
            set "PY_EXE=pythonw.exe"
            set "CON_EXE=python.exe"
        )
    )
)

if not defined PY_EXE (
    for %%V in (3.14 3.13 3.12 3.11 3.10) do (
        if not defined PY_EXE (
            py -%%V -c "import mediapipe, cv2, numpy, PIL" >nul 2>&1
            if !errorlevel! equ 0 (
                for /f "delims=" %%P in ('py -%%V -c "import sys; print(sys.executable)"') do set "CON_EXE=%%P"
                for %%D in ("!CON_EXE!") do set "PY_EXE=%%~dpDpythonw.exe"
                if not exist "!PY_EXE!" set "PY_EXE=!CON_EXE!"
            )
        )
    )
)

if not defined PY_EXE (
    echo [GestureFlow AI] Python environment with required packages was not found.
    echo Run Install_GestureFlow_AI.bat first to install dependencies into .gestureflow_env.
    pause
    exit /b 1
)

if /I "%~1"=="--console" (
    "%CON_EXE%" -m gestureflow_ai
    exit /b %errorlevel%
)

start "" "%PY_EXE%" -m gestureflow_ai %*
exit /b 0
