@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing. Run install_training.bat first.
  exit /b 1
)
if not exist "frontend\dist\index.html" (
  echo React build missing. Run build_training.bat first.
  exit /b 1
)
".venv\Scripts\python.exe" -m pytest -q || exit /b 1
set QT_QPA_PLATFORM=offscreen
set QTWEBENGINE_DISABLE_SANDBOX=1
".venv\Scripts\python.exe" -m tests.desktop_smoke || exit /b 1
".venv\Scripts\python.exe" -m tests.visual_smoke || exit /b 1
echo Automated verification passed. Complete the visible Windows checklist in VERIFICATION.md.
