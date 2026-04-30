@echo off
title MAGI v2 — Uninstall
color 0C

echo.
echo  =============================================
echo         M A G I   v 2  —  Uninstall
echo  =============================================
echo.
echo  This will remove the virtual environment and optionally your .env file.
echo  Your config/, data/, and project files will NOT be deleted automatically.
echo.
set /p CONFIRM=" Are you sure you want to uninstall? (y/n): "
if /i not "%CONFIRM%"=="y" (
    echo.
    echo  Uninstall cancelled.
    pause
    exit /b 0
)

:: ── Remove virtual environment ─────────────────────────────────────────────
echo.
if exist ".venv" (
    echo  Removing virtual environment...
    rmdir /s /q ".venv"
    echo  Done.
) else (
    echo  No virtual environment found, skipping.
)

:: ── Offer to remove .env ───────────────────────────────────────────────────
echo.
if exist ".env" (
    echo  Your .env file contains your API keys.
    set /p REMOVE_ENV=" Delete .env as well? (y/n): "
    if /i "!REMOVE_ENV!"=="y" (
        del /f ".env"
        echo  .env deleted.
    ) else (
        echo  .env kept. Remember to delete it manually if you no longer need it.
    )
) else (
    echo  No .env file found.
)

:: ── Final instructions ─────────────────────────────────────────────────────
echo.
echo  =============================================
echo   Uninstall complete.
echo.
echo   To fully remove MAGI v2, delete this folder:
echo   %CD%
echo  =============================================
echo.
pause
