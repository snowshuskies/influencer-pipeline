@echo off
rem Double-click to pull the newest model kits from GitHub right now.
echo Checking GitHub for new or updated models...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Instahoor\Tools\instahoor-sync.ps1"
echo.
echo Last lines of the log:
powershell.exe -NoProfile -Command "if (Test-Path 'C:\Instahoor\Tools\sync.log') { Get-Content 'C:\Instahoor\Tools\sync.log' -Tail 5 } else { 'Nothing new yet.' }"
pause
