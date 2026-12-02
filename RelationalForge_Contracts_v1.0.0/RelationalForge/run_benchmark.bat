@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_benchmark.ps1"
if errorlevel 1 (
    echo.
    echo Benchmark did not complete successfully.
    pause
)
