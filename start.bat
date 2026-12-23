@echo off
title AutoShorts AI Studio (Local Server)

echo ================================================================
echo           AutoShorts AI - Local-First Studio Launch
echo ================================================================

cd /d "%~dp0"

:: Add bundled tools to PATH
set "PATH=%~dp0tools\ffmpeg;%~dp0tools\node;%~dp0tools\uv_dir;%PATH%"

:: Pick a working Python launcher (.venv if valid, otherwise uv Python 3.11 + .venv site-packages)
set "PY_EXE=%~dp0backend\.venv\Scripts\python.exe"
"%PY_EXE%" --version >nul 2>&1
if errorlevel 1 (
    echo [INFO] .venv launcher is invalid on this PC. Falling back to uv Python 3.11...
    for /f "usebackq delims=" %%I in (`uv.exe python find 3.11 2^>nul`) do set "PY_EXE=%%I"
    set "PYTHONPATH=%~dp0backend\.venv\Lib\site-packages;%~dp0backend"
)
"%PY_EXE%" --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] No working Python 3.11 found. Install Python 3.11 or recreate backend\.venv.
    pause
    exit /b 1
)
echo Using Python: "%PY_EXE%"

echo [1/4] Running Hardware ^& Environment Diagnostics...
"%PY_EXE%" ".\backend\check_env.py"
if errorlevel 1 (
    echo [ERROR] Environment check failed.
    pause
    exit /b 1
)

echo.
echo [2/4] Checking Frontend Build...
if not exist ".\frontend\dist\index.html" (
    echo Building frontend web dashboard...
    pushd frontend
    call npm run build
    popd
) else (
    echo Frontend build ready.
)

echo.
echo [3/4] Checking Port 8000...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"

echo.
echo [4/4] Starting Full-Stack Server on http://localhost:8000 ...
echo Keep this window open while using AutoShorts AI.
echo.

:: Wait until server responds, then open BOTH Frontend Studio and Backend Logic Monitor tabs
start /b powershell -NoProfile -ExecutionPolicy Bypass -Command "for($i=0;$i -lt 30;$i++){try{$r=Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/system/status' -UseBasicParsing -TimeoutSec 1;if($r.StatusCode -eq 200){Start-Process 'http://localhost:8000';Start-Sleep -Milliseconds 300;Start-Process 'http://localhost:8000/monitor.html';break}}catch{};Start-Sleep -Milliseconds 500}"

cd /d "%~dp0backend"
"%PY_EXE%" -m uvicorn main:app --host 127.0.0.1 --port 8000

echo.
echo Server stopped.
pause
