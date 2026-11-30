@echo off
rem Double-click once. Sets up the hourly Instahoor sync and runs it now. No admin rights needed.
set SCRIPT=C:\Instahoor\Tools\instahoor-sync.ps1
if not exist "%SCRIPT%" (
  echo Can't find %SCRIPT%. Put instahoor-sync.ps1 in C:\Instahoor\Tools first.
  pause
  exit /b 1
)
schtasks /Create /F /SC HOURLY /TN "Instahoor sync" /TR "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"%SCRIPT%\"" >nul
if errorlevel 1 (
  echo Could not create the scheduled task.
  pause
  exit /b 1
)
echo Instahoor sync is set up: it checks GitHub every hour.
echo Running it once now...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%"
echo Done. Your models are in C:\Instahoor\Portfolios. Details: C:\Instahoor\Tools\sync.log
pause
