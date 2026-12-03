@echo off
setlocal
cd /d "%~dp0"
if not exist "frontend\dist\index.html" (
  echo React build missing. Run build_training.bat first.
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing. Run build_training.bat first.
  exit /b 1
)
".venv\Scripts\python.exe" -m desktop.main

