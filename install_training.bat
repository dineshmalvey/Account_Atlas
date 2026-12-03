@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python launcher not found. Install Python 3.11 for Windows with the py launcher.
  exit /b 1
)
py -3.11 -m venv .venv || exit /b 1
".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
echo Python dependencies installed. Run launch_training.bat.
