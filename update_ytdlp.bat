@echo off
setlocal
cd /d "%~dp0"

if not exist "backend\.venv\Scripts\python.exe" (
    echo [ERROR] Environment not initialized yet. Run start.bat first.
    pause
    exit /b 1
)

echo Updating yt-dlp to the latest release...
backend\.venv\Scripts\python.exe -m pip install -U yt-dlp
echo.
backend\.venv\Scripts\python.exe -c "import yt_dlp.version; print('Installed yt-dlp version:', yt_dlp.version.__version__)"
echo.
pause
