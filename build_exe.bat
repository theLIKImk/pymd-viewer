@echo off
setlocal
chcp 936 >nul
cd /d "%~dp0"

set "NOPAUSE="
if /i "%~1"=="--no-pause" set "NOPAUSE=1"

echo ============================================================
echo   pymd viewer - build single-file exe
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] python not found in PATH. Install Python 3.10+ first.
    goto :fail
)

python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo [ERROR] Python 3.10 or newer is required.
    goto :fail
)

python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
    echo [INFO] PyInstaller not found, installing: python -m pip install pyinstaller
    python -m pip install pyinstaller
    if errorlevel 1 (
        echo [ERROR] Failed to install PyInstaller.
        goto :fail
    )
)

echo [INFO] Cleaning build\ and dist\ ...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo [INFO] Running PyInstaller with "pymd viewer.spec" ...
python -m PyInstaller --noconfirm --clean "pymd viewer.spec"
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    goto :fail
)

if not exist "dist\pymd viewer.exe" (
    echo [ERROR] dist\pymd viewer.exe was not created.
    goto :fail
)

if exist "THIRD-PARTY-NOTICES.txt" (
    copy /y "THIRD-PARTY-NOTICES.txt" "dist\THIRD-PARTY-NOTICES.txt" >nul
    echo [OK] Copied THIRD-PARTY-NOTICES.txt to dist\ ^(ship it with the exe^)
)

echo.
echo [OK] Built: %~dp0dist\pymd viewer.exe
for %%F in ("dist\pymd viewer.exe") do echo      Size: %%~zF bytes
echo [OK] Run:   "dist\pymd viewer.exe"  [some.md ...]
goto :done

:fail
echo.
echo Build FAILED.
if not defined NOPAUSE pause
exit /b 1

:done
echo.
if not defined NOPAUSE pause
exit /b 0
