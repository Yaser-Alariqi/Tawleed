@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title توليد

set "PYTHON_CMD="
set "PYTHON_EXE="

rem 1) Reuse the project's local environment only when it is complete.
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys, streamlit, sqlglot, networkx, faker, numpy, pandas, pydantic; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
    if not errorlevel 1 set "PYTHON_EXE=%CD%\.venv\Scripts\python.exe"
)

rem 2) Prefer the currently active interpreter (for example, an activated Conda env).
if not defined PYTHON_EXE (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys, streamlit, sqlglot, networkx, faker, numpy, pandas, pydantic; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=python"
    )
)

rem 3) Fall back to the Python Launcher when no active interpreter is usable.
if not defined PYTHON_EXE if not defined PYTHON_CMD (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3.11 -c "import streamlit, sqlglot, networkx, faker, numpy, pandas, pydantic" >nul 2>&1
        if not errorlevel 1 set "PYTHON_CMD=py -3.11"
    )
)

if defined PYTHON_EXE (
    "%PYTHON_EXE%" -m streamlit run app.py
) else if defined PYTHON_CMD (
    %PYTHON_CMD% -m streamlit run app.py
) else (
    goto :missing
)

set "APP_EXIT=%ERRORLEVEL%"
if not "%APP_EXIT%"=="0" (
    echo.
    echo The application stopped or returned an error.
    pause
)
exit /b %APP_EXIT%

:missing
echo.
echo Python 3.11+ with the project libraries was not found.
echo This launcher does NOT install packages.
echo Activate the Python environment that already contains the libraries, then run this file again.
echo Or run manually: python -m streamlit run app.py
echo.
pause
exit /b 1
