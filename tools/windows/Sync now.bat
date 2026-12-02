@echo off
rem Double-click to run the laptop helper right now: newest model files and tools from GitHub (only new or
rem changed files download), then any reels her posts are waiting for. It also runs by itself at 9 AM and 9 PM.
echo Checking GitHub for new or changed files...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Instahoor\Tools\instahoor-sync.ps1" -Ask
echo.
pause
