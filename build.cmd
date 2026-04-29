@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [Halo] .venv not found. Create the virtual environment and install dependencies first.
    exit /b 1
)

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo [Halo] PyInstaller is not installed in .venv.
    echo [Halo] Run: .venv\Scripts\python.exe -m pip install pyinstaller
    exit /b 1
)

if not exist "Halo.spec" (
    echo [Halo] Halo.spec not found.
    exit /b 1
)

echo [Halo] Building dist\Halo.exe...
".venv\Scripts\pyinstaller.exe" --noconfirm --clean Halo.spec
if errorlevel 1 exit /b %errorlevel%

echo [Halo] Build complete: dist\Halo.exe
