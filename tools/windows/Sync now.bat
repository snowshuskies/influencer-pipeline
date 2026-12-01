@echo off
rem Double-click to pull the newest model files from GitHub right now. Only new or changed files download.
echo Checking GitHub for new or changed model files...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Instahoor\Tools\instahoor-sync.ps1" -Ask
echo.
pause
