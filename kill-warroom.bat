@echo off
title Kill MAGI War Room
echo.
echo  Stopping MAGI War Room (port 7860)...
echo.

:: Kill by port
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":7860 "') do (
    if not "%%a"=="0" (
        taskkill /PID %%a /F >nul 2>&1
    )
)

:: Kill any chainlit process by name as fallback
taskkill /IM chainlit.exe /F >nul 2>&1

:: Verify
netstat -aon | findstr ":7860 " >nul 2>&1
if errorlevel 1 (
    echo  Done. Port 7860 is now free.
) else (
    echo  Warning: port 7860 may still be in use.
    echo  Run: netstat -ano ^| findstr :7860
)

echo.
pause
