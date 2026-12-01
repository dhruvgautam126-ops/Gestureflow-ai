@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PY_EXE="
if exist ".gestureflow_env\Scripts\python.exe" (
    ".gestureflow_env\Scripts\python.exe" -c "import numpy" >nul 2>&1
    if !errorlevel! equ 0 set "PY_EXE=.gestureflow_env\Scripts\python.exe"
)

if not defined PY_EXE (
    where python.exe >nul 2>&1
    if !errorlevel! equ 0 set "PY_EXE=python.exe"
)

if not defined PY_EXE (
    for %%V in (3.14 3.13 3.12 3.11 3.10) do (
        if not defined PY_EXE (
            py -%%V -c "import numpy" >nul 2>&1
            if !errorlevel! equ 0 (
                for /f "delims=" %%P in ('py -%%V -c "import sys; print(sys.executable)"') do set "PY_EXE=%%P"
            )
        )
    )
)

if not defined PY_EXE (
    echo [GestureFlow AI] Python environment not found. Run Install_GestureFlow_AI.bat first.
    pause
    exit /b 1
)

"%PY_EXE%" -m gestureflow_ai --bridge --lan %*
pause
