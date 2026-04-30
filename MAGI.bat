@echo off
title MAGI v2
color 0B

:: ── Check setup has been run ──────────────────────────────────────────────
if not exist ".venv" (
    echo.
    echo  ERROR: Virtual environment not found.
    echo  Please run setup.bat first.
    echo.
    pause
    exit /b 1
)

if not exist ".env" (
    echo.
    echo  ERROR: .env file not found.
    echo  Please run setup.bat first.
    echo.
    pause
    exit /b 1
)

:: ── Activate venv ─────────────────────────────────────────────────────────
call .venv\Scripts\activate.bat

:ask
cls
echo.
echo  =============================================
echo              M A G I   v 2
echo   Multi-Agent Reasoning System
echo  =============================================
echo.
echo  Agents: Melchior (science) - Balthasar (strategy) - Caspar (creative)
echo.
echo  Tip: Drop files into the data\ folder to give agents documents to debate on.
echo.
echo  Modes:
echo    [1] Vote mode   (fast, agents answer independently)
echo    [2] Judge mode  (slower, a judge synthesizes all answers)
echo    [3] War Room UI (web interface at localhost:7860)
echo    [4] Check models (validate agent model IDs against OpenRouter)
echo    [5] Exit
echo.
set /p MODE=" Choose mode (1/2/3/4/5): "

if "%MODE%"=="5" exit /b 0
if "%MODE%"=="4" (
    echo.
    python -m app.cli --check-models
    echo.
    pause
    goto ask
)
if "%MODE%"=="3" (
    echo.
    echo  Starting War Room UI at http://localhost:7860
    echo  Press Ctrl+C to stop the server.
    echo.
    chainlit run app/ui.py --port 7860
    set MODEARG=
    goto ask
)
if "%MODE%"=="1" set MODEARG=vote
if "%MODE%"=="2" set MODEARG=judge
if not defined MODEARG (
    echo  Invalid choice.
    timeout /t 1 >nul
    goto ask
)

echo.
set /p QUESTION=" Enter your question: "
if "%QUESTION%"=="" (
    echo  No question entered.
    timeout /t 1 >nul
    goto ask
)

set /p SHOWROUNDS=" Show debate rounds? (y/n): "
set ROUNDSARG=
if /i "%SHOWROUNDS%"=="y" set ROUNDSARG=--show-rounds

echo.
echo  ---------------------------------------------
echo   Running MAGI in %MODEARG% mode...
echo  ---------------------------------------------
echo.

python -m app.cli --question "%QUESTION%" --mode %MODEARG% %ROUNDSARG%

echo.
echo  ---------------------------------------------
set /p AGAIN=" Run another question? (y/n): "
if /i "%AGAIN%"=="y" (
    set MODEARG=
    goto ask
)

echo.
echo  Goodbye.
timeout /t 2 >nul
