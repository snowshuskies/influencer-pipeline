# Instahoor laptop helper. Runs by itself at 9 AM and 9 PM (Windows scheduled task "Instahoor sync"), hidden, and:
#  1. copies every model's rebuild kit from GitHub into C:\Instahoor\Portfolios\<Name>\,
#  2. keeps the laptop tools themselves up to date (this script, the Reel Maker and its .bat files),
#  3. repairs its own schedule when a newer version needs it,
#  4. makes the reels her posts are waiting for (Reel Maker), and the hub's Today page shows the laptop's check-in,
#  5. installs and updates the Model Builder app (only while it is closed),
#  6. pops up a Windows notice only when a person has to do something (at most twice a day per problem).
# "Sync now.bat" runs the same thing right away, with a window. Free: no AI, no tokens.
#
# Light on data:
#  - First a 40-byte check: has anything changed on GitHub since the last full sync? If not, no files are checked.
#  - Then it copies her kit file by file (map: persona/<id>/portfolio/kit/sync.json) and only downloads a file
#    when the copy on the laptop is missing or different (same check git uses), never the whole 29 MB zip.
#  - A cut-off run resumes where it stopped: files already copied are not downloaded again.
#  - On a metered connection (phone hotspot), the scheduled run only takes small files and leaves photos for
#    Wi-Fi. "Sync now.bat" asks before downloading photos on a hotspot.
# Logs: C:\Instahoor\Tools\sync.log (each run says how many MB it downloaded) and ReelMaker\reelmaker.log.
param([switch]$Ask, [switch]$NoReels)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # the progress bar makes Windows PowerShell downloads many times slower
$Root  = 'C:\Instahoor'
$Repo  = 'snowshuskies/influencer-pipeline'
$Tools = Join-Path $Root 'Tools'
$Reel  = Join-Path $Tools 'ReelMaker'
$State = Join-Path $Tools 'sync-state.json'
$Helper = Join-Path $Tools 'helper-state.json'
$ProblemsFile = Join-Path $Tools 'problems.txt'
$Log   = Join-Path $Tools 'sync.log'
$Dest  = Join-Path $Root 'Portfolios'
$SmallFile = 1MB                            # on a hotspot, files up to this size still download
# Laptop tools kept up to date from GitHub: repo folder -> laptop folder (only files directly in the folder).
$ToolFolders = @(@('tools/windows/', $Tools), @('tools/reelmaker/', $Reel))
New-Item -ItemType Directory -Force -Path $Tools, $Dest | Out-Null
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$H = @{ 'User-Agent' = 'instahoor-sync'; 'Accept' = 'application/vnd.github+json' }

function Say($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm')  $m" | Add-Content -Path $Log; if ($Ask) { Write-Host $m } }
function MB($b) { '{0:N1} MB' -f ($b / 1MB) }

# One run at a time (the scheduled run and "Sync now" never overlap).
$mutex = New-Object Threading.Mutex($false, 'Local\InstahoorHelper')
try { $free = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $free = $true }
if (-not $free) {
  if ($Ask) { Write-Host 'The laptop helper is running in the background right now. Try again in a few minutes.' -ForegroundColor Yellow }
  exit 0
}

# Keep the logs from growing forever (last 2000 lines each).
foreach ($f in $Log, (Join-Path $Reel 'reelmaker.log')) {
  try { if ((Test-Path $f) -and (Get-Item $f).Length -gt 400KB) { $keep = Get-Content $f -Tail 2000; Set-Content -Path $f -Value $keep } } catch { }
}

function Read-Json($path) { if (Test-Path $path) { try { return (Get-Content $path -Raw | ConvertFrom-Json) } catch { } } return $null }
$hs = Read-Json $Helper
if (-not $hs) { $hs = [pscustomobject]@{} }
foreach ($k in 'tasks', 'notices') { if (-not ($hs.PSObject.Properties.Name -contains $k)) { $hs | Add-Member -NotePropertyName $k -NotePropertyValue $null } }
if (-not $hs.notices) { $hs.notices = [pscustomobject]@{} }
function Save-Helper { try { $hs | ConvertTo-Json -Depth 5 | Set-Content -Path $Helper } catch { } }

# A Windows notice (bottom-right corner). Each problem at most once every 12 hours.
function Notify($text) {
  $last = $hs.notices.PSObject.Properties[$text]
  if ($last -and ((Get-Date) - [datetime]$last.Value).TotalHours -lt 12) { return }
  try {
    [void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
    [void][Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
    $x = New-Object Windows.Data.Xml.Dom.XmlDocument
    $e = [Security.SecurityElement]::Escape($text)
    $x.LoadXml("<toast duration='long'><visual><binding template='ToastGeneric'><text>Instahoor laptop needs you</text><text>$e</text></binding></visual></toast>")
    $app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show([Windows.UI.Notifications.ToastNotification]::new($x))
  } catch { }
  $hs.notices | Add-Member -NotePropertyName $text -NotePropertyValue (Get-Date).ToString('o') -Force
  Save-Helper
}

function Test-Metered {
  try {
    [void][Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
    $p = [Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()
    return ($p -and "$($p.GetConnectionCost().NetworkCostType)" -in @('Fixed', 'Variable'))
  } catch { return $false }
}

# Git's own fingerprint of a file, so a file already on the laptop is never downloaded again.
function Get-BlobSha($path) {
  $bytes = [IO.File]::ReadAllBytes($path)
  $head = [Text.Encoding]::ASCII.GetBytes("blob $($bytes.Length)`0")
  $sha = [Security.Cryptography.SHA1]::Create()
  [void]$sha.TransformBlock($head, 0, $head.Length, $null, 0)
  [void]$sha.TransformFinalBlock($bytes, 0, $bytes.Length)
  -join ($sha.Hash | ForEach-Object { $_.ToString('x2') })
}

# Text of a web address (works whether Windows PowerShell hands back text or bytes).
function Get-Text($uri, $accept) {
  $h = @{ 'User-Agent' = 'instahoor-sync' }
  if ($accept) { $h['Accept'] = $accept }
  $c = (Invoke-WebRequest -UseBasicParsing -Headers $h -Uri $uri).Content
  if ($c -is [byte[]]) { $c = [Text.Encoding]::UTF8.GetString($c) }
  "$c".Trim()
}

function Get-Raw($commit, $path) {
  "https://raw.githubusercontent.com/$Repo/$commit/" + (($path -split '/' | ForEach-Object { [Uri]::EscapeDataString($_) }) -join '/')
}

function Invoke-Sync {
  $last = (Read-Json $State).commit

  # 1. Tiny check: the newest commit id (about 40 bytes).
  try {
    $commit = Get-Text "https://api.github.com/repos/$Repo/commits/main" 'application/vnd.github.sha'
  } catch { Say "GitHub not reachable: $($_.Exception.Message)"; return }
  if ($commit -notmatch '^[0-9a-f]{40}$') { Say "GitHub gave an unexpected answer; will try again next time"; return }
  # "Sync now" always looks file by file (about 15 KB more), so it also puts back anything deleted on the laptop.
  if ($commit -eq $last -and -not $Ask) { return }   # nothing new: quiet, nothing logged

  # 2. Something changed: one list of every file with its fingerprint (about 15 KB).
  try {
    $tree = Invoke-RestMethod -Headers $H -Uri "https://api.github.com/repos/$Repo/git/trees/$($commit)?recursive=1"
  } catch { Say "GitHub not reachable: $($_.Exception.Message)"; return }
  $blobs = @{}
  foreach ($t in $tree.tree) { if ($t.type -eq 'blob') { $blobs[$t.path] = $t } }

  # 3. Work out which kit files and laptop tools are missing or different on the laptop.
  $todo = @()
  $models = 0
  foreach ($manifest in ($blobs.Keys | Where-Object { $_ -match '^persona/[^/]+/portfolio/kit/sync\.json$' })) {
    try {
      $kit = Get-Text (Get-Raw $commit $manifest) | ConvertFrom-Json
    } catch { Say "Could not read $manifest : $($_.Exception.Message)"; continue }
    $models++
    $home_ = Join-Path $Dest $kit.name
    $want = @{}
    foreach ($f in $kit.files) { if ($blobs.ContainsKey($f[0])) { $want[$f[0]] = $f[1] } }
    foreach ($d in $kit.folders) {
      $prefix = "$($d[0])/"
      foreach ($p in $blobs.Keys) {
        if ($p.StartsWith($prefix)) {
          $leaf = $p.Substring($prefix.Length)
          if ($leaf -notmatch '/' -and $leaf -like $d[2]) { $want[$p] = "$($d[1])/$leaf" }
        }
      }
    }
    foreach ($p in $want.Keys) {
      $b = $blobs[$p]
      $out = Join-Path $home_ ($want[$p] -replace '/', '\')
      if ((Test-Path -LiteralPath $out) -and (Get-Item -LiteralPath $out).Length -eq $b.size -and (Get-BlobSha $out) -eq $b.sha) { continue }
      $todo += [pscustomobject]@{ Path = $p; Out = $out; Size = [long]$b.size; Tool = $false }
    }
  }
  $toolFiles = 0
  foreach ($tf in $ToolFolders) {
    if (-not (Test-Path $tf[1])) { continue }   # e.g. Reel Maker not set up on this laptop
    foreach ($p in $blobs.Keys) {
      if (-not $p.StartsWith($tf[0])) { continue }
      $leaf = $p.Substring($tf[0].Length)
      if ($leaf -match '/') { continue }
      $b = $blobs[$p]
      $out = Join-Path $tf[1] $leaf
      if ((Test-Path -LiteralPath $out) -and (Get-Item -LiteralPath $out).Length -eq $b.size -and (Get-BlobSha $out) -eq $b.sha) { continue }
      $todo += [pscustomobject]@{ Path = $p; Out = $out; Size = [long]$b.size; Tool = $true }
    }
  }

  # 4. On a hotspot, leave big files (photos) for Wi-Fi unless the person says go. Tools are small: always.
  $big = @($todo | Where-Object { $_.Size -gt $SmallFile })
  $deferred = $false
  if ($big.Count -and (Test-Metered)) {
    $bigMB = MB (($big | Measure-Object Size -Sum).Sum)
    $go = $false
    if ($Ask) {
      Write-Host ''
      Write-Host "You're on a metered connection (like a phone hotspot)." -ForegroundColor Yellow
      $go = (Read-Host "$($big.Count) photo(s) are waiting ($bigMB). Download them now? Type Y for yes, or just press Enter to wait for Wi-Fi") -match '^\s*y'
    }
    if (-not $go) {
      $todo = @($todo | Where-Object { $_.Size -le $SmallFile })
      $deferred = $true
      Say "Metered connection: $($big.Count) photo(s) ($bigMB) left for Wi-Fi"
    }
  }

  # 5. Download, one file at a time, into place only once complete.
  $got = 0; $bytes = 0; $failed = 0
  foreach ($t in $todo) {
    $part = "$($t.Out).part"
    try {
      New-Item -ItemType Directory -Force -Path (Split-Path -Parent $t.Out) | Out-Null
      Invoke-WebRequest -UseBasicParsing -Headers @{ 'User-Agent' = 'instahoor-sync' } -Uri (Get-Raw $commit $t.Path) -OutFile $part
      if ((Get-Item -LiteralPath $part).Length -ne $t.Size) { throw 'download was cut off' }
      Move-Item -LiteralPath $part -Destination $t.Out -Force
      $got++; $bytes += $t.Size
      if ($t.Tool) { $toolFiles++ }
    } catch {
      $failed++
      Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
      Say "Could not copy $($t.Path): $($_.Exception.Message)"
    }
  }

  # Remember this commit only when everything is in place, so the next run can stop at step 1.
  if ($failed -eq 0 -and -not $deferred) { @{ commit = $commit } | ConvertTo-Json | Set-Content -Path $State }
  Say "Checked $models model(s): $got file(s) downloaded ($(MB $bytes))$(if ($toolFiles) { ", $toolFiles laptop tool file(s) updated" })$(if ($failed) { ", $failed failed (will retry next time)" })"
}

$problems = @()
try { Invoke-Sync } catch { Say "Sync stopped: $($_.Exception.Message)" }

# Repair the schedule when the tools say a newer one is due (install-sync.ps1 holds the schedule and its version).
$inst = Join-Path $Tools 'install-sync.ps1'
if ((Test-Path $inst) -and (Test-Path (Join-Path $Tools 'run-hidden.vbs'))) {
  $want = [regex]::Match((Get-Content $inst -Raw), '\$TasksVersion\s*=\s*(\d+)').Groups[1].Value
  if ($want -and "$want" -ne "$($hs.tasks)") {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $inst -Quiet
    if ($LASTEXITCODE -eq 0) { $hs.tasks = $want; Save-Helper; Say "Schedule updated (version $want)" }
    else { Say 'Could not update the schedule; will try again next run' }
  }
}

# Model Builder app: installs itself and stays up to date (hidden, for this Windows user only, no admin).
# Skips while the app is open (so a render is never interrupted) and waits for Wi-Fi when on a hotspot.
function Update-ModelBuilder {
  $dir = Join-Path $env:LOCALAPPDATA 'Programs\Instahoor Model Builder'
  $have = if (Test-Path (Join-Path $dir 'version.txt')) { (Get-Content (Join-Path $dir 'version.txt') -Raw).Trim() } else { '' }
  $rels = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases?per_page=20" -Headers $H -TimeoutSec 30
  $rel = $rels | Where-Object { $_.tag_name -like 'modelbuilder-v*' -and -not $_.draft -and -not $_.prerelease } | Select-Object -First 1
  if (-not $rel) { return }
  $want = $rel.tag_name -replace '^modelbuilder-v', ''
  if ($have -and ([version]$have -ge [version]$want)) { return }
  if (Get-Process -Name 'InstahoorModelBuilder' -ErrorAction SilentlyContinue) { Say "Model Builder $want is ready; it installs after the app is closed"; return }
  $asset = $rel.assets | Where-Object { $_.name -like '*.exe' } | Select-Object -First 1
  if (-not $asset) { return }
  if ((Test-Metered) -and -not $Ask) { Say "Model Builder $want waits for Wi-Fi ($(MB $asset.size))"; return }
  $exe = Join-Path $env:TEMP $asset.name
  Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $exe -UseBasicParsing
  $p = Start-Process -FilePath $exe -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
  Remove-Item $exe -Force -ErrorAction SilentlyContinue
  if ($p.ExitCode -eq 0) { Say "Model Builder $(if ($have) { "updated $have ->" } else { 'installed:' }) $want" }
  else { Say "Model Builder install failed (code $($p.ExitCode)); will try again next run" }
}
try { Update-ModelBuilder } catch { Say "Model Builder check skipped: $($_.Exception.Message)" }

# Free CC0 photo skins for the Model Builder (MakeHuman community "skins01" pack, ~99 MB). Downloaded once,
# then everything stays offline in C:\Instahoor\Assets\skins01. Waits for Wi-Fi when on a hotspot.
function Get-ModelBuilderSkins {
  $dest = Join-Path $Root 'Assets\skins01'
  if (Test-Path (Join-Path $dest '.complete')) { return }
  if ((Test-Metered) -and -not $Ask) { Say 'Model Builder skins (99 MB) wait for Wi-Fi'; return }
  $zip = Join-Path $env:TEMP 'skins01_cc0.zip'
  $urls = 'https://files.makehumancommunity.org/asset_packs/skins01/skins01_cc0.zip',
          'https://files2.makehumancommunity.org/asset_packs/skins01/skins01_cc0.zip'
  $ok = $false
  foreach ($u in $urls) {
    try { Invoke-WebRequest -Uri $u -OutFile $zip -UseBasicParsing -TimeoutSec 1800; $ok = $true; break }
    catch { Say "Skins download from $u failed: $($_.Exception.Message)" }
  }
  if (-not $ok) { return }
  if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
  New-Item -ItemType Directory -Path $dest -Force | Out-Null
  Expand-Archive -Path $zip -DestinationPath $dest -Force
  Remove-Item $zip -Force -ErrorAction SilentlyContinue
  $n = (Get-ChildItem $dest -Recurse -File | Measure-Object).Count
  Set-Content -Path (Join-Path $dest '.complete') -Value (Get-Date -Format s)
  Say "Model Builder skins downloaded ($n files) to $dest"
}
try { Get-ModelBuilderSkins } catch { Say "Model Builder skins skipped: $($_.Exception.Message)" }

# MB-Lab (free Blender character add-on with a more detailed base body and skin), downloaded once for a
# side-by-side realism test (Doc approved the download, 2026-12-07). Nothing uses it until Doc chooses to.
# Renders made with it may be used commercially; its 3D data is AGPL-3 (fine for use on this laptop).
function Get-MBLab {
  $dest = Join-Path $Root 'Assets\mblab'
  if (Test-Path (Join-Path $dest '.complete')) { return }
  if ((Test-Metered) -and -not $Ask) { Say 'MB-Lab test download waits for Wi-Fi'; return }
  $zip = Join-Path $env:TEMP 'mblab.zip'
  Invoke-WebRequest -Uri 'https://codeload.github.com/animate1978/MB-Lab/zip/refs/heads/master' -OutFile $zip -UseBasicParsing -TimeoutSec 3600
  if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
  New-Item -ItemType Directory -Path $dest -Force | Out-Null
  Expand-Archive -Path $zip -DestinationPath $dest -Force
  $size = (Get-Item $zip).Length
  Remove-Item $zip -Force -ErrorAction SilentlyContinue
  Set-Content -Path (Join-Path $dest '.complete') -Value (Get-Date -Format s)
  Say "MB-Lab downloaded ($(MB $size)) to $dest"
}
try { Get-MBLab } catch { Say "MB-Lab download skipped: $($_.Exception.Message)" }

# Reels: make whatever her posts are waiting for (the Reel Maker also reports the check-in to the hub).
if (-not $NoReels) {
  $mk = Join-Path $Reel 'make-reels.ps1'
  $rlog = Join-Path $Reel 'reelmaker.log'
  if (-not (Test-Path $mk)) {
    # Reel Maker never set up on this laptop: nothing to do.
  } elseif (-not (Test-Path (Join-Path $Reel 'models\depth_anything_v2_small.onnx')) -or -not (Test-Path (Join-Path $Reel 'pylibs'))) {
    $problems += "The Reel Maker isn't fully set up. Double-click 'Setup Reel Maker.bat' in C:\Instahoor\Tools\ReelMaker."
  } else {
    $before = if (Test-Path $rlog) { @(Get-Content $rlog).Count } else { 0 }
    if ($Ask) { Write-Host ''; Write-Host 'Making any reels that are waiting (a few minutes per reel)...' -ForegroundColor Cyan }
    $ErrorActionPreference = 'Continue'
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $mk -Quiet
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    $new = if (Test-Path $rlog) { @(Get-Content $rlog | Select-Object -Skip $before) } else { @() }
    if ($new -match 'Not signed in|Sign-in expired') {
      $problems += "Reels can't attach to her posts: the sign-in ran out. Double-click 'Sign in for reels.bat' in C:\Instahoor\Tools\ReelMaker."
    } elseif ($code -eq 1 -and -not $new) {   # make-reels.ps1 stops before Blender starts only when Blender is missing
      $problems += "Blender is missing. Double-click 'Setup Reel Maker.bat' in C:\Instahoor\Tools\ReelMaker."
    } else {
      $stop = @($new | Where-Object { $_ -match 'Stopped: ' }) | Select-Object -Last 1
      if ($stop) { $problems += "The Reel Maker stopped ($(($stop -replace '^.*Stopped: ', '').Trim())). It tries again next run; if this keeps coming back, run 'Setup Reel Maker.bat'." }
    }
  }
}

# Tell a person only when they need to do something. The next check-in also shows it in the hub.
if ($problems) {
  $problems | Set-Content -Path $ProblemsFile
  foreach ($p in $problems) { Say "Needs a person: $p"; Notify $p }
  if ($Ask) { Write-Host ''; $problems | ForEach-Object { Write-Host $_ -ForegroundColor Yellow } }
} elseif (Test-Path $ProblemsFile) { Remove-Item $ProblemsFile -Force -ErrorAction SilentlyContinue }
$mutex.ReleaseMutex()
