@echo off
setlocal
cd /d "%~dp0"
set "STARSEA_PYTHON=py -3.10"
%STARSEA_PYTHON% -c "import struct; raise SystemExit(struct.calcsize('P') != 8)" >nul 2>&1
if not errorlevel 1 goto create_venv
set "STARSEA_PYTHON=python"
%STARSEA_PYTHON% -c "import struct,sys; raise SystemExit(sys.version_info[:2] != (3,10) or struct.calcsize('P') != 8)" >nul 2>&1
if errorlevel 1 goto python_missing

:create_venv
%STARSEA_PYTHON% -m venv .venv
if errorlevel 1 goto install_failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto install_failed
".venv\Scripts\python.exe" scripts\download_model.py
if errorlevel 1 goto model_failed
echo Installation complete. Run run.bat to start Starsea.
pause
exit /b 0

:python_missing
echo Install 64-bit Python 3.10 from python.org, including the Python launcher.
pause
exit /b 1

:install_failed
echo Camera dependencies could not be installed. Mouse mode is available via run.bat.
pause
exit /b 1

:model_failed
echo See README.md for manual model setup. Mouse mode is available via run.bat.
pause
exit /b 1
