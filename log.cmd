@echo off
setlocal
set "PILOT_LOG_PATH=%~dp0grind.log"
powershell.exe -NoProfile -Command "while (-not (Test-Path -LiteralPath $env:PILOT_LOG_PATH)) { Start-Sleep 1 }; Get-Content -LiteralPath $env:PILOT_LOG_PATH -Encoding UTF8 -Tail 15 -Wait"
