@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo  Nova Assistant Build System (No-Cython Mode)
echo ============================================================

:: ── Find Python in virtualenv if available ──────────────────────
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" (
    set "PYTHON=%CD%\.venv\Scripts\python.exe"
    echo Using Python from virtual environment: !PYTHON!
)

:: ── Step 0: Find ISCC.exe (Inno Setup) ─────────────────────────
set "ISCC=iscc"
where iscc >nul 2>nul
if errorlevel 1 (
    set "ISCC="
    if exist "C:\Program Files\Inno Setup 7\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 7\ISCC.exe"
    if exist "C:\Program Files (x86)\Inno Setup 7\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 7\ISCC.exe"
    if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
    if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    
    if not defined ISCC (
        echo WARNING: Inno Setup compiler [ISCC.exe] not found.
        echo Installer [.exe] generation will be skipped.
    )
)

echo.
echo [1/3] Bundling Nova Normal with PyInstaller...
"!PYTHON!" -m PyInstaller --clean --noconfirm --distpath dist --workpath build ..\Nova.spec
if errorlevel 1 (
    echo Error: PyInstaller build failed for Nova Normal.
    pause
    exit /b 1
)

echo.
echo [2/3] Bundling Nova Custom with PyInstaller...
"!PYTHON!" -m PyInstaller --clean --noconfirm --distpath dist --workpath build ..\Nova_Custom.spec
if errorlevel 1 (
    echo Error: PyInstaller build failed for Nova Custom.
    pause
    exit /b 1
)

:: ── Step 3: Compile Installers ────────────────────────────────
if defined ISCC (
    echo.
    echo [3/3] Building Installers...
    "%ISCC%" setup_nova.iss
    "%ISCC%" setup_nova_custom.iss
) else (
    echo.
    echo Installers skipped because Inno Setup [ISCC.exe] was not found.
)

echo.
echo ============================================================
echo  Build Process Finished!
echo ============================================================
pause
