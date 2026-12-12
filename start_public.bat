@echo off
setlocal EnableExtensions
title Sip ^& Chaos - Party Server + Always-On Public 4G/5G Link
cd /d "%~dp0"

echo ============================================================
echo   Checking requirements for Sip ^& Chaos...
echo ============================================================

REM 1. Check Python 3
set "PY_CMD="
set "PY_ARGS="
python --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    set "PY_CMD=python"
) else (
    py -3 --version >nul 2>&1
    if %ERRORLEVEL% EQU 0 (
        set "PY_CMD=py"
        set "PY_ARGS=-3"
    )
)

if "%PY_CMD%"=="" (
    echo [Setup] Python 3 not found. Installing Python 3.12 via winget...
    where winget >nul 2>&1
    if %ERRORLEVEL% NEQ 0 (
        echo [Error] Neither Python nor winget was found. Please install Python 3 from https://www.python.org/downloads/
        pause
        exit /b 1
    )
    winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
    for %%D in ("%LOCALAPPDATA%\Programs\Python\Python312" "C:\Program Files\Python312") do (
        if exist "%%~D\python.exe" set "PY_CMD=%%~D\python.exe"
    )
    if "%PY_CMD%"=="" (
        echo [Setup] Python installed! Please close this window and double-click start_public.bat again.
        pause
        exit /b 0
    )
) else (
    echo [OK] Python found.
)

REM 2. Check cloudflared (free, zero-email 4G/5G QR links, no admin/UAC needed)
set "CF_FOUND="
if exist "%~dp0bin\cloudflared.exe" set "CF_FOUND=1"
where cloudflared >nul 2>&1
if %ERRORLEVEL% EQU 0 set "CF_FOUND=1"
if exist "C:\Program Files (x86)\cloudflared\cloudflared.exe" set "CF_FOUND=1"
if exist "C:\Program Files\cloudflared\cloudflared.exe" set "CF_FOUND=1"
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe" set "CF_FOUND=1"

if "%CF_FOUND%"=="" (
    echo [Setup] Downloading standalone cloudflared into bin\cloudflared.exe ...
    if not exist "%~dp0bin" mkdir "%~dp0bin"
    curl -L -s -o "%~dp0bin\cloudflared.exe" "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
    if exist "%~dp0bin\cloudflared.exe" (
        echo [OK] cloudflared downloaded - 4G/5G QR links ready.
    ) else (
        echo [Warn] Could not pre-download cloudflared - server will retry automatically when needed.
    )
) else (
    echo [OK] cloudflared found - 4G/5G QR links ready.
)

echo.
echo Starting Sip ^& Chaos with Always-On Public 4G/5G Link on http://localhost:8080 ...
"%PY_CMD%" %PY_ARGS% -u server.py --port 8080 --public
pause
