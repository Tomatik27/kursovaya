@echo off
setlocal
set "PYTHONPATH=%~dp0..\.."
if exist "%~dp0..\..\venv\Scripts\python.exe" (
    set "PY=%~dp0..\..\venv\Scripts\python.exe"
) else (
    set "PY=python"
)
"%PY%" -m test_selector --repo "%~dp0." --base HEAD~1
