# Sets up the Instahoor sync: 9 AM and 9 PM every day, only when online, and catches up
# after the laptop was off or offline at those times. Re-run any time to change it.
$script = 'C:\Instahoor\Tools\instahoor-sync.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$triggers = @((New-ScheduledTaskTrigger -Daily -At 9am), (New-ScheduledTaskTrigger -Daily -At 9pm))
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName 'Instahoor sync' -Action $action -Trigger $triggers -Settings $settings -Force | Out-Null
Write-Host 'Instahoor sync is set up: 9 AM and 9 PM daily, whenever the laptop is online.'
