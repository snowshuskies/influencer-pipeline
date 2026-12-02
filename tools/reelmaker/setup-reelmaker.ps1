# Installs everything the Reel Maker needs. Safe to run again any time (it also updates the Reel Maker).
. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'common.ps1')
$ErrorActionPreference = 'Stop'
function Step($n, $t) { Write-Host ""; Write-Host "Step $n of 6: $t" -ForegroundColor Cyan }
function Fail($t) { Write-Host ""; Write-Host $t -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }

Step 1 'Getting the newest Reel Maker from GitHub'
foreach ($f in 'reelmaker.py', 'common.ps1', 'make-reels.ps1', 'sign-in.ps1', 'setup-reelmaker.ps1', 'Make reels.bat', 'Sign in for reels.bat', 'Setup Reel Maker.bat', 'Test reel.bat', 'README.txt') {
  try {
    $u = "https://raw.githubusercontent.com/$Repo/main/tools/reelmaker/" + [uri]::EscapeDataString($f)
    Invoke-WebRequest -Uri $u -OutFile (Join-Path $Here "$f.new") -UseBasicParsing
    Move-Item -Force (Join-Path $Here "$f.new") (Join-Path $Here $f)
  } catch { Remove-Item (Join-Path $Here "$f.new") -ErrorAction SilentlyContinue }   # offline: keep what we have
}
Write-Host '  ok'

Step 2 'Blender (free 3D app that does the rendering)'
$blender = Find-Blender
if (-not $blender) {
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    Write-Host '  Installing Blender with winget. Windows may ask "Do you want to allow this app to make changes?": click Yes.'
    winget install --id BlenderFoundation.Blender -e --accept-package-agreements --accept-source-agreements
    $blender = Find-Blender
  }
  if (-not $blender) {
    Start-Process 'https://www.blender.org/download/'
    Fail "Blender isn't installed yet. A browser page opened: click the big blue Download button, run the installer with the normal options, then double-click 'Setup Reel Maker.bat' again."
  }
}
Write-Host "  ok: $blender"

Step 3 'Add-ons for Blender (depth and face finder libraries, about 60 MB)'
$py = Find-BlenderPython $blender
if (-not $py) { Fail "Couldn't find Blender's built-in Python next to $blender." }
$libs = Join-Path $Here 'pylibs'
$ErrorActionPreference = 'Continue'   # pip prints notices on the error stream
& $py -m pip --version *> $null
if ($LASTEXITCODE -ne 0) { & $py -m ensurepip --user *> $null }
& $py -m pip install --upgrade --no-deps --target $libs --disable-pip-version-check onnxruntime opencv-python-headless
$ErrorActionPreference = 'Stop'
if ($LASTEXITCODE -ne 0) { Fail 'Could not download the add-ons. Check the internet connection and run setup again.' }
Write-Host '  ok'

Step 4 'AI models that run on this laptop (about 100 MB, one time)'
$models = Join-Path $Here 'models'
New-Item -ItemType Directory -Force -Path $models | Out-Null
$minSize = @{ 'depth_anything_v2_small.onnx' = 90MB; 'face_detection_yunet.onnx' = 200KB }   # a cut-off download is smaller
$need = @{
  'depth_anything_v2_small.onnx' = @('https://github.com/fabio-sim/Depth-Anything-ONNX/releases/download/v2.0.0/depth_anything_v2_vits.onnx')
  'face_detection_yunet.onnx'    = @('https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx',
                                     'https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx')
}
foreach ($name in $need.Keys) {
  $dest = Join-Path $models $name
  if ((Test-Path $dest) -and (Get-Item $dest).Length -ge $minSize[$name]) { continue }
  $ok = $false
  foreach ($try in 1..3) {
    foreach ($u in $need[$name]) {
      try { Write-Host "  downloading $name (try $try)"; Invoke-WebRequest -Uri $u -OutFile $dest -UseBasicParsing; $ok = (Get-Item $dest).Length -ge $minSize[$name] } catch {}
      if ($ok) { break }
    }
    if ($ok) { break }
    Start-Sleep -Seconds 5
  }
  if (-not $ok) { Remove-Item $dest -ErrorAction SilentlyContinue; Fail "Could not download $name completely. Check the internet connection and run setup again." }
}
Write-Host '  ok'

Step 5 'Picking the fastest render engine for this laptop'
$ErrorActionPreference = 'Continue'   # Blender writes normal progress to the error stream
$out = & $blender -b --factory-startup --python-exit-code 1 -P (Join-Path $Here 'reelmaker.py') -- probe 2>&1 | Out-String
$ErrorActionPreference = 'Stop'
$engine = if ($out -match 'PROBE_OK') { 'eevee' } else { 'cycles' }
$sf = Join-Path $Here 'settings.json'
$s = if (Test-Path $sf) { Get-Content $sf -Raw | ConvertFrom-Json } else { [pscustomobject]@{} }
$s | Add-Member -NotePropertyName engine -NotePropertyValue $engine -Force
$s | ConvertTo-Json -Depth 5 | Set-Content $sf
Write-Host "  ok: $engine"

Step 6 'Folders and the twice-daily automatic run'
New-Item -ItemType Directory -Force -Path "$Root\Music", "$Root\Reels\Inbox", "$Root\Reels\Done" | Out-Null
$helper = Join-Path (Split-Path -Parent $Here) 'install-sync.ps1'
if (Test-Path $helper) {
  # The laptop helper (Tools\instahoor-sync.ps1) makes the reels right after it syncs.
  & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $helper -Quiet
  Write-Host '  ok: at 9 AM and 9 PM the laptop helper makes the reels her posts are waiting for (and catches up after the laptop was off)'
} else {
  $action  = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Here\make-reels.ps1`" -Quiet"
  $trigger = @((New-ScheduledTaskTrigger -Daily -At 9:15am), (New-ScheduledTaskTrigger -Daily -At 9:15pm))
  $opts    = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2)
  Register-ScheduledTask -TaskName 'Instahoor reels' -Action $action -Trigger $trigger -Settings $opts -Force | Out-Null
  Write-Host '  ok: reels are made at 9:15 AM and 9:15 PM (and when the laptop wakes up if it was off)'
}

Write-Host ""
Write-Host "All set." -ForegroundColor Green
if (-not (Test-Path (Join-Path $Here 'login.json'))) { Write-Host "Last thing: double-click 'Sign in for reels.bat' once, so reels can attach to her posts." -ForegroundColor Yellow }
Write-Host "Put free music (mp3) in C:\Instahoor\Music."
Read-Host "Press Enter to close"
