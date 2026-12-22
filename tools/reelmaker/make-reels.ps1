# Makes reels. No photos given: makes the reels her posts are waiting for, then everything in C:\Instahoor\Reels\Inbox,
# then tops up the ready-made reels from her portfolio photos (works with no internet).
# Photos given (dragged onto "Make reels.bat"): makes one reel from them into C:\Instahoor\Reels\Done.
param([switch]$Quiet, [Parameter(ValueFromRemainingArguments = $true)][string[]]$Photos)
. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'common.ps1')
$blender = Find-Blender
if (-not $blender) { Write-Host "Blender isn't installed: double-click 'Setup Reel Maker.bat' first." -ForegroundColor Red; if (-not $Quiet) { Read-Host 'Press Enter' }; exit 1 }
$script = Join-Path $Here 'reelmaker.py'
$base = @('-b', '--factory-startup', '--python-exit-code', '1', '-P', $script, '--')
if ($Photos) {
  $title = if ($Quiet) { '' } else { Read-Host 'Text to show at the start (or just press Enter for none)' }
  $model = if ($Quiet) { 'mara' } else { Read-Host 'Which model? (press Enter for mara)' }
  if (-not $model) { $model = 'mara' }
  $name = (Get-Date -Format 'yyyy-MM-dd HHmm') + ' reel.mp4'
  $out  = Join-Path "$Root\Reels\Done" $name
  Write-Host 'Making the reel. This takes a few minutes; you can keep using the laptop.' -ForegroundColor Cyan
  $extra = @('--model', $model, '--out', $out)
  if ($title) { $extra += @('--title', $title) }
  & $blender @base make @extra @Photos 2>&1 | Where-Object { $_ -match '^\d{4}-\d\d-\d\d ' }
  if (Test-Path $out) { Start-Process explorer.exe "/select,`"$out`"" }
} else {
  if (-not $Quiet) { Write-Host 'Making any reels that are waiting. This takes a few minutes per reel.' -ForegroundColor Cyan }
  & $blender @base auto 2>&1 | Where-Object { $_ -match '^\d{4}-\d\d-\d\d ' }
}
if (-not $Quiet) { Write-Host ''; Write-Host "Log: $Here\reelmaker.log"; Read-Host 'Press Enter to close' }
