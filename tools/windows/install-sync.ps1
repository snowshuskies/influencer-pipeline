# Sets up the Instahoor laptop helper (task "Instahoor sync"): every hour, hidden, also on battery, and it catches
# up after the laptop was off or asleep. Each run syncs the model kits, updates the laptop tools, makes waiting reels
# and checks in with the hub. Re-run any time; the hourly run re-runs it by itself when $TasksVersion goes up.
param([switch]$Quiet)
$TasksVersion = 2
$ErrorActionPreference = 'Stop'
$vbs = 'C:\Instahoor\Tools\run-hidden.vbs'
try {
  $action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "`"$vbs`""
  $trigger = New-ScheduledTaskTrigger -Daily -At 12:05am
  $trigger.Repetition = (New-ScheduledTaskTrigger -Once -At 12:05am -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Hours 23 -Minutes 55)).Repetition
  $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3)
  Register-ScheduledTask -TaskName 'Instahoor sync' -Description 'Instahoor laptop helper: model kits, tool updates, reels, hub check-in. Every hour.' -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
  # Reels are now made by the hourly helper, right after it syncs: the old separate reels task goes.
  if (Get-ScheduledTask -TaskName 'Instahoor reels' -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName 'Instahoor reels' -Confirm:$false }
} catch {
  if (-not $Quiet) { Write-Host "Could not set up the schedule: $($_.Exception.Message)" -ForegroundColor Red }
  exit 1
}
if (-not $Quiet) { Write-Host 'Instahoor laptop helper is set up: every hour, whenever the laptop is on and online.' }
exit 0
