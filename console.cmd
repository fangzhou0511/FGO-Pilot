@echo off
setlocal
powershell.exe -NoProfile -File "%~dp0bootstrap.ps1" -Action Console
if errorlevel 1 (
  echo Console failed. Check bootstrap.ps1 and PILOT_PYTHON.
  pause
  exit /b 1
)
