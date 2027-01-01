@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto system_python
".venv\Scripts\python.exe" main.py
goto check_result

:system_python
py -3.10 -V >nul 2>&1
if errorlevel 1 (
    python main.py
) else (
    py -3.10 main.py
)

:check_result
if errorlevel 1 (
    echo Starsea could not start. See README.md.
    pause
    exit /b 1
)
