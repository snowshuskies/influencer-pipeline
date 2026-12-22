# Sets up the Instahoor laptop helper (task "Instahoor sync"): at the times below, hidden, also on battery, and it
# catches up after the laptop was off or asleep. It also runs with no internet: then it only makes ready-made reels. Each run syncs the model kits, updates the laptop tools, makes waiting
# reels and checks in with the hub. Re-run any time; the helper re-runs it by itself when $TasksVersion goes up.
# To change how often it runs: edit $RunTimes and raise $TasksVersion by 1 (the laptop picks it up on its next run).
param([switch]$Quiet)
$TasksVersion = 4   # 4: also runs with no internet (ready-made reels are made offline)
$RunTimes = @('9:00am', '9:00pm')   # Doc, 2026-12-01: twice a day is plenty for now
$ErrorActionPreference = 'Stop'
$vbs = 'C:\Instahoor\Tools\run-hidden.vbs'
try {
  $action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "`"$vbs`""
  $trigger = @($RunTimes | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
  $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3)
  Register-ScheduledTask -TaskName 'Instahoor sync' -Description 'Instahoor laptop helper: model kits, tool updates, reels, hub check-in.' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
  # Reels are now made by the helper, right after it syncs: the old separate reels task goes.
  if (Get-ScheduledTask -TaskName 'Instahoor reels' -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName 'Instahoor reels' -Confirm:$false }
} catch {
  if (-not $Quiet) { Write-Host "Could not set up the schedule: $($_.Exception.Message)" -ForegroundColor Red }
  exit 1
}
if (-not $Quiet) { Write-Host "Instahoor laptop helper is set up: $($RunTimes -join ' and ') daily, whenever the laptop is on (online or not)." }
exit 0
