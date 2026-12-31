@echo off
setlocal
powershell.exe -NoProfile -File "%~dp0bootstrap.ps1" -Action Check
set "result=%errorlevel%"
if not "%~1"=="--quiet" pause
exit /b %result%
