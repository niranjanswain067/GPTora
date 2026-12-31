@echo off
setlocal

echo ===================================
echo       Starting GPTora AI
echo ===================================

cd /d "%~dp0"

IF EXIST "venv" (
    venv\Scripts\python.exe --version > NUL 2>&1
    if errorlevel 1 (
        echo Existing virtual environment is broken. Recreating...
        rmdir /s /q venv
    )
)

IF NOT EXIST "venv" (
    echo Creating virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo ERROR: Failed to create virtual environment. Ensure Python is installed and on PATH.
        pause
        exit /b 1
    )
)

echo Activating virtual environment...
call venv\Scripts\activate.bat

echo Installing dependencies...
venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: Failed to install dependencies.
    pause
    exit /b 1
)

echo.
echo Starting GPTora backend...
start "GPTora Backend" /b venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

echo Waiting for backend to initialize...
powershell -NoProfile -Command "for ($i=0; $i -lt 20; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }"

echo Opening GPTora AI in your browser...
start http://localhost:8000

echo.
echo GPTora is running. Close this window to stop the server.
echo Press any key to stop...
pause > NUL

echo Stopping server...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000 " ^| findstr "LISTENING"') do taskkill /F /PID %%a > NUL 2>&1
echo Done.
