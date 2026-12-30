@echo off
echo ============================================================
echo  Nova Update Installer Builder (Inno Setup Only)
echo ============================================================

:: ── Find ISCC.exe (Inno Setup Compiler) ───────────────────────
set "ISCC=iscc"
where iscc >nul 2>nul
if errorlevel 1 (
    set "ISCC="
    if exist "C:\Program Files\Inno Setup 7\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 7\ISCC.exe"
    if exist "C:\Program Files (x86)\Inno Setup 7\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 7\ISCC.exe"
    if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
    if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    
    if not defined ISCC (
        echo ERROR: Inno Setup compiler [ISCC.exe] not found.
        echo Please install Inno Setup or add it to your PATH.
        pause
        exit /b 1
    )
)

echo.
echo Found Inno Setup compiler: "%ISCC%"

:: Find Python in virtual environment
set "PYTHON=python"
if exist "%~dp0..\venv\Scripts\python.exe" (
    set "PYTHON=%~dp0..\venv\Scripts\python.exe"
) else if exist "%~dp0..\.venv\Scripts\python.exe" (
    set "PYTHON=%~dp0..\.venv\Scripts\python.exe"
)

echo.
echo [1/4] Compiling Nova Normal Python files to .pyd...
cd ..
"%PYTHON%" compile_all.py nova
if errorlevel 1 (
    echo Error: Cython compilation failed for Nova Normal.
    pause
    exit /b 1
)
cd Nova

echo.
echo [2/4] Building Nova Normal Update Installer...
"%ISCC%" setup_nova_update.iss
if errorlevel 1 (
    echo Error: Failed to compile setup_nova_update.iss
    cd ..
    "%PYTHON%" compile_all.py restore
    pause
    exit /b 1
)

echo.
echo [3/4] Restoring original source files...
cd ..
"%PYTHON%" compile_all.py restore
cd Nova

echo.
echo [4/4] Compiling Nova Custom Python files to .pyd...
cd ..
"%PYTHON%" compile_all.py nova_custom
if errorlevel 1 (
    echo Error: Cython compilation failed for Nova Custom.
    pause
    exit /b 1
)
cd Nova

echo.
echo [5/5] Building Nova Custom Update Installer...
"%ISCC%" setup_nova_custom_update.iss
if errorlevel 1 (
    echo Error: Failed to compile setup_nova_custom_update.iss
    cd ..
    "%PYTHON%" compile_all.py restore
    pause
    exit /b 1
)

echo.
echo [6/6] Restoring original source files...
cd ..
"%PYTHON%" compile_all.py restore
cd Nova

echo.
echo ============================================================
echo  Update Installers successfully built in Nova/dist/
echo  - Nova_Update.exe
echo  - Nova_Custom_Update.exe
echo ============================================================
pause
