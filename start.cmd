@echo off
rem Single-file launcher: start.cmd  (stop: start.cmd -Stop)
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-local.ps1" %*
if errorlevel 1 pause
endlocal
