@echo off
REM Start Command-AI Project - Opens all services in separate terminals

setlocal enabledelayedexpansion

set "PROJECT_ROOT=C:\Users\Srika\Projects\PythonProjects\command-ai"
set "VENV_PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"

cls
echo ========================================
echo Starting Command-AI Project Services
echo ========================================
echo.

REM Start Text Service
echo Starting Text Service...
start "Text Service" /MIN "%VENV_PYTHON%" "%PROJECT_ROOT%\services\text_service.py"
timeout /t 1 /nobreak >nul

REM Start Audio Service
echo Starting Audio Service...
start "Audio Service" /MIN "%VENV_PYTHON%" "%PROJECT_ROOT%\services\audio_service.py"
timeout /t 1 /nobreak >nul

REM Start Video Service
echo Starting Video Service...
start "Video Service" /MIN "%VENV_PYTHON%" "%PROJECT_ROOT%\services\video_service.py"
timeout /t 1 /nobreak >nul

REM Start Vision Service
echo Starting Vision Service...
start "Vision Service" /MIN "%VENV_PYTHON%" "%PROJECT_ROOT%\services\vision_service.py"
timeout /t 1 /nobreak >nul

REM Start Main Application (Async - stays running for multiple requests)
echo Starting Main Application (Async orchestrator)...
start "Main Application" "%VENV_PYTHON%" "%PROJECT_ROOT%\main.py"

echo.
echo ========================================
echo All services started!
echo ========================================
echo.
echo Services running in separate terminals:
echo   1. Text Service (services/text_service.py)
echo   2. Audio Service (services/audio_service.py)
echo   3. Video Service (services/video_service.py)
echo   4. Vision Service (services/vision_service.py)
echo   5. Main Application (main.py)
echo.
echo Close each terminal window to stop individual services.
echo Press Ctrl+C in any terminal to stop that service.
echo.
pause
