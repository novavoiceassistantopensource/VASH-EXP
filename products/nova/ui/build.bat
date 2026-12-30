@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================
echo  Nova Assistant Build System (Heart Edition)
echo ============================================================

:: ── Find Python in virtualenv if available ──────────────────────
set "PYTHON=python"
if exist "%~dp0..\venv\Scripts\python.exe" (
    set "PYTHON=%~dp0..\venv\Scripts\python.exe"
    echo Using Python from virtual environment: !PYTHON!
) else if exist "%~dp0..\.venv\Scripts\python.exe" (
    set "PYTHON=%~dp0..\.venv\Scripts\python.exe"
    echo Using Python from virtual environment: !PYTHON!
) else if exist "%~dp0venv\Scripts\python.exe" (
    set "PYTHON=%~dp0venv\Scripts\python.exe"
    echo Using Python from virtual environment: !PYTHON!
) else if exist "%~dp0.venv\Scripts\python.exe" (
    set "PYTHON=%~dp0.venv\Scripts\python.exe"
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

:: ── Step 1: Build Nova Normal ──────────────────────────────────
echo.
echo [1/6] Compiling Nova Normal python files to .pyd...
cd ..
"!PYTHON!" compile_all.py nova
if !errorlevel! neq 0 (
    echo Error: Cython compilation failed for Nova Normal.
    pause
    exit /b 1
)

echo.
echo [2/6] Bundling Nova Normal with PyInstaller...
cd Nova
"!PYTHON!" -m PyInstaller --clean --noconfirm --distpath dist --workpath build Nova.spec
if !errorlevel! neq 0 (
    echo Error: PyInstaller build failed for Nova Normal.
    cd ..
    "!PYTHON!" compile_all.py restore
    pause
    exit /b 1
)

echo.
echo [3/6] Restoring original source files...
cd ..
"!PYTHON!" compile_all.py restore

:: ── Step 2: Build Nova Custom ──────────────────────────────────
echo.
echo [4/6] Compiling Nova Custom python files to .pyd...
"!PYTHON!" compile_all.py nova_custom
if !errorlevel! neq 0 (
    echo Error: Cython compilation failed for Nova Custom.
    pause
    exit /b 1
)

echo.
echo [5/6] Bundling Nova Custom with PyInstaller...
cd Nova
"!PYTHON!" -m PyInstaller --clean --noconfirm --distpath dist --workpath build Nova_Custom.spec
if !errorlevel! neq 0 (
    echo Error: PyInstaller build failed for Nova Custom.
    cd ..
    "!PYTHON!" compile_all.py restore
    pause
    exit /b 1
)

echo.
echo [6/6] Restoring original source files...
cd ..
"!PYTHON!" compile_all.py restore

:: ── Step 3: Compile Installers ────────────────────────────────
if defined ISCC (
    echo.
    echo [Installer] Building Nova Normal Installer...
    "%ISCC%" Nova\setup_nova.iss
    
    echo.
    echo [Installer] Building Nova Custom Installer...
    "%ISCC%" Nova\setup_nova_custom.iss
) else (
    echo.
    echo Installers skipped because Inno Setup [ISCC.exe] was not found.
)

echo.
echo ============================================================
echo  Build Process Finished!
echo ============================================================
pause
