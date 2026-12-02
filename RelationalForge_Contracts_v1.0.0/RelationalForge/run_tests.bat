@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title توليد - Tests

set "PYTHON_CMD="
set "PYTHON_EXE="

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys, pytest, sqlglot, streamlit, fastapi, uvicorn, httpx, pandas, numpy, pydantic, networkx, faker; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYTHON_EXE=%CD%\.venv\Scripts\python.exe"
)

if not defined PYTHON_EXE (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys, pytest, sqlglot, streamlit, fastapi, uvicorn, httpx, pandas, numpy, pydantic, networkx, faker; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=python"
    )
)

if not defined PYTHON_EXE if not defined PYTHON_CMD (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3.11 -c "import pytest, sqlglot, streamlit, fastapi, uvicorn, httpx, pandas, numpy, pydantic, networkx, faker" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=py -3.11"
    )
)

if defined PYTHON_EXE (
    "%PYTHON_EXE%" -m pytest -q
) else if defined PYTHON_CMD (
    %PYTHON_CMD% -m pytest -q
) else (
    echo Python 3.11+ with the project libraries and pytest was not found.
    echo No packages were installed. Activate the environment that already contains them.
    pause
    exit /b 1
)

set "TEST_EXIT=%ERRORLEVEL%"
echo.
if "%TEST_EXIT%"=="0" (
    echo All tests passed.
) else (
    echo Some tests failed. Copy the complete output when reporting the issue.
)
pause
exit /b %TEST_EXIT%
