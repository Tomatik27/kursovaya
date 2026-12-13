@echo off
setlocal
set "PYTHONPATH=%~dp0..\.."
"%~dp0..\..\venv\Scripts\python.exe" -m test_selector --repo "%~dp0." --base HEAD~1
