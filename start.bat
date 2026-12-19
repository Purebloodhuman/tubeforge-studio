@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PORT="
set "BROWSER_FLAG="

for %%A in (%*) do (
    if /i "%%~A"=="--browser" (
        set "BROWSER_FLAG=--browser"
    ) else if not defined PORT (
        set "PORT=%%~A"
    )
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo First-time launch detected. Running smart setup...
    powershell -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
    if errorlevel 1 (
        echo.
        echo [ERROR] Setup did not complete. Please review the message above.
        pause
        exit /b 1
    )
)

if not exist "frontend\dist\index.html" (
    echo Frontend bundle not found. Running setup to build it...
    powershell -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
    if errorlevel 1 (
        pause
        exit /b 1
    )
)

if "%PORT%"=="" (
    for /f %%P in ('backend\.venv\Scripts\python.exe backend\find_port.py') do set "PORT=%%P"
)
if "%PORT%"=="" set "PORT=8000"

set "APP_URL=http://127.0.0.1:%PORT%"

echo.
echo ============================================================
echo   TubeForge Studio (YouTube Downloader + GPU Subtitle Studio)
echo   URL: %APP_URL%
echo   Keep this terminal open while using the app.
echo ============================================================
echo.

start "" /b backend\.venv\Scripts\python.exe backend\launch_window.py "%APP_URL%" %BROWSER_FLAG%
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port %PORT%
