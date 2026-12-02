@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found in PATH.
  pause
  exit /b 1
)
start "RelationalForge Web" cmd /c "timeout /t 3 /nobreak ^>nul ^& start http://127.0.0.1:8765"
python run_api.py
if errorlevel 1 pause
endlocal
