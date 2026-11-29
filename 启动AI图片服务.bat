@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_service.ps1" %*
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%

