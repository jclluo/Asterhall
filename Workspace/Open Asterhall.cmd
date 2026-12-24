@echo off
setlocal
python -B "%~dp0headless.py" open
if errorlevel 1 pause
