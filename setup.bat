@echo off
title MAGI v2 - Setup
color 0B

echo.
echo  =============================================
echo   MAGI v2 - First Time Setup
echo  =============================================
echo.

:: ── Check Python ──────────────────────────────────────────────────────────
echo [1/4] Checking Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo  ERROR: Python not found.
    echo  Please install Python 3.11+ from https://python.org
    echo  Make sure to check "Add Python to PATH" during install.
    echo.
    pause
    exit /b 1
)
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo  Found Python %PYVER%

:: ── Create virtual environment ────────────────────────────────────────────
echo.
echo [2/4] Creating virtual environment...
if exist ".venv" (
    echo  Virtual environment already exists, skipping.
) else (
    python -m venv .venv
    if errorlevel 1 (
        echo  ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )
    echo  Created .venv
)

:: ── Install dependencies ──────────────────────────────────────────────────
echo.
echo [3/4] Installing dependencies (this may take a minute)...
call .venv\Scripts\activate.bat
pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo  ERROR: pip install failed. Check your internet connection.
    pause
    exit /b 1
)
echo  Dependencies installed.

:: ── Set up .env ───────────────────────────────────────────────────────────
echo.
echo [4/4] Configuring API key...
if exist ".env" (
    echo  .env file already exists, skipping.
) else (
    copy .env.example .env >nul
    echo.
    echo  +---------------------------------------------+
    echo  ^|  ACTION REQUIRED: Enter your OpenRouter key  ^|
    echo  +---------------------------------------------+
    echo.
    set /p APIKEY=" Paste your OpenRouter API key here: "
    :: Write the key into .env using Python (avoids encoding issues with batch)
    python -c "
import re, sys
key = sys.argv[1].strip()
with open('.env', 'r') as f:
    content = f.read()
content = re.sub(r'OPENROUTER_API_KEY=.*', f'OPENROUTER_API_KEY={key}', content)
with open('.env', 'w') as f:
    f.write(content)
print('  API key saved to .env')
" "%APIKEY%"
)

:: ── Done ──────────────────────────────────────────────────────────────────
echo.
echo  =============================================
echo   Setup complete! You can now run MAGI.bat
echo  =============================================
echo.
pause
