@echo off
setlocal
cd /d "%~dp0"
call install_training.bat || exit /b 1
call npm ci || exit /b 1
call npm run build || exit /b 1
echo Build complete. Run launch_training.bat.

