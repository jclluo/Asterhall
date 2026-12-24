@echo off
setlocal
python -B "%~dp0Workspace\headless.py" start
if errorlevel 1 (
  echo Asterhall could not start.
  pause
  exit /b 1
)
exit /b 0
