@echo off
rem Double-click once. Sets up the twice-daily Instahoor sync and runs it now. No admin rights needed.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Instahoor\Tools\install-sync.ps1"
if errorlevel 1 (
  echo Could not create the scheduled task.
  pause
  exit /b 1
)
echo Running it once now...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\Instahoor\Tools\instahoor-sync.ps1" -Ask
echo Done. Your models are in C:\Instahoor\Portfolios. Details: C:\Instahoor\Tools\sync.log
pause
