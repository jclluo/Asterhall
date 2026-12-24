@echo off
setlocal
python -B "%~dp0Workspace\headless.py" end
if errorlevel 1 (
  echo Asterhall could not finish shutting down.
  pause
  exit /b 1
)
exit /b 0
