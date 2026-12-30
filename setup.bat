@echo off
setlocal EnableDelayedExpansion
title VASH-EXP Setup

cd /d "%~dp0"
echo ============================================
echo   VASH-EXP AI Assistants - Setup Installer
echo ============================================
echo.

set "PY_CMD="
where python >nul 2>&1 && set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>&1 && set "PY_CMD=py -3"
)

if not defined PY_CMD (
    echo [!] Python was not found on this system.
    where winget >nul 2>&1
    if %errorlevel% equ 0 (
        echo [*] Installing Python 3 via winget...
        winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
        echo.
        echo [*] Please close this window, open a new terminal or double-click setup.bat again so PATH updates.
        pause
        exit /b 0
    ) else (
        echo [X] Automatic install requires winget.
        echo Please download and install Python from https://www.python.org/downloads/
        echo Make sure to check "Add Python to PATH" during installation, then re-run setup.bat.
        pause
        exit /b 1
    )
)

echo [*] Using Python command: %PY_CMD%
%PY_CMD% --version
echo.

echo [*] Upgrading pip...
%PY_CMD% -m pip install --upgrade pip
echo.

echo [*] Installing core required Python modules...
%PY_CMD% -m pip install google-genai groq pydantic sounddevice vosk PyQt5 pyautogui mss pyperclip uiautomation pywin32 Send2Trash psutil websockets opencv-python pillow numpy scipy beautifulsoup4 python-docx python-pptx pypdf PyPDF2

if %errorlevel% neq 0 (
    echo.
    echo [!] Some core packages failed to install. Check the error messages above.
    pause
    exit /b 1
)

echo.
echo [*] Attempting webrtcvad-wheels (optional/C-extension package)...
%PY_CMD% -m pip install webrtcvad-wheels
if %errorlevel% neq 0 (
    echo [!] webrtcvad-wheels requires Microsoft C++ Build Tools on this Python version. Skipping without failing setup.
)

echo.
echo ============================================
echo   Setup complete!
echo ============================================
choice /C YN /M "Do you want to run run.py now"
if %errorlevel% equ 1 (
    %PY_CMD% run.py
)
pause