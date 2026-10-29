@echo off
setlocal

echo ===================================
echo       Starting GPTora AI
echo ===================================

cd /d "%~dp0"

IF NOT EXIST "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

echo Activating virtual environment...
call venv\Scripts\activate

echo Installing dependencies...
pip install -r requirements.txt

echo.
echo Starting GPTora backend...
start "GPTora Backend" /b python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

echo.
echo Waiting for backend to initialize...
ping 127.0.0.1 -n 4 > nul

echo Opening GPTora AI in your browser...
start http://localhost:8000

echo.
echo GPTora is running. Close this window to stop the server.
echo Press any key to stop...
pause > NUL

echo Stopping server...
taskkill /F /IM uvicorn.exe /T > NUL 2>&1
echo Done.
