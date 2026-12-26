@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "TEMP=%CD%"
set "TMP=%CD%"
".venv\Scripts\python.exe" run_demo.py
if errorlevel 1 pause
