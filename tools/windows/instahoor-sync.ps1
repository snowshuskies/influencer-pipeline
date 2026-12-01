# Instahoor sync: copies every model's rebuild kit from GitHub into C:\Instahoor\Portfolios\<Name>\.
# Runs at 9 AM and 9 PM as a Windows scheduled task, or on demand with "Sync now.bat". Free: no AI, no tokens.
#
# Light on data:
#  - First a 40-byte check: has anything changed on GitHub since the last full sync? If not, it stops there.
#  - Then it copies her kit file by file (map: persona/<id>/portfolio/kit/sync.json) and only downloads a file
#    when the copy on the laptop is missing or different (same check git uses), never the whole 29 MB zip.
#  - A cut-off run resumes where it stopped: files already copied are not downloaded again.
#  - On a metered connection (phone hotspot), the scheduled run only takes small files and leaves photos for
#    Wi-Fi. "Sync now.bat" asks before downloading photos on a hotspot.
# Log: C:\Instahoor\Tools\sync.log (each run says how many MB it downloaded).
param([switch]$Ask)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # the progress bar makes Windows PowerShell downloads many times slower
$Root  = 'C:\Instahoor'
$Repo  = 'snowshuskies/influencer-pipeline'
$Tools = Join-Path $Root 'Tools'
$State = Join-Path $Tools 'sync-state.json'
$Log   = Join-Path $Tools 'sync.log'
$Dest  = Join-Path $Root 'Portfolios'
$SmallFile = 1MB                            # on a hotspot, files up to this size still download
New-Item -ItemType Directory -Force -Path $Tools, $Dest | Out-Null
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$H = @{ 'User-Agent' = 'instahoor-sync'; 'Accept' = 'application/vnd.github+json' }

function Say($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm')  $m" | Add-Content -Path $Log; if ($Ask) { Write-Host $m } }
function MB($b) { '{0:N1} MB' -f ($b / 1MB) }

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

$last = $null
if (Test-Path $State) { try { $last = (Get-Content $State -Raw | ConvertFrom-Json).commit } catch { } }

# 1. Tiny check: the newest commit id (about 40 bytes).
try {
  $commit = Get-Text "https://api.github.com/repos/$Repo/commits/main" 'application/vnd.github.sha'
} catch { Say "GitHub not reachable: $($_.Exception.Message)"; exit 0 }
if ($commit -notmatch '^[0-9a-f]{40}$') { Say "GitHub gave an unexpected answer; will try again next time"; exit 0 }
# "Sync now" always looks file by file (about 15 KB more), so it also puts back anything deleted on the laptop.
if ($commit -eq $last -and -not $Ask) { Say 'Nothing new on GitHub (0 MB downloaded)'; exit 0 }

# 2. Something changed: one list of every file with its fingerprint (about 15 KB).
try {
  $tree = Invoke-RestMethod -Headers $H -Uri "https://api.github.com/repos/$Repo/git/trees/$($commit)?recursive=1"
} catch { Say "GitHub not reachable: $($_.Exception.Message)"; exit 0 }
$blobs = @{}
foreach ($t in $tree.tree) { if ($t.type -eq 'blob') { $blobs[$t.path] = $t } }

# 3. Work out which kit files are missing or different on the laptop.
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
    $todo += [pscustomobject]@{ Path = $p; Out = $out; Size = [long]$b.size; Model = $kit.name }
  }
}

# 4. On a hotspot, leave big files (photos) for Wi-Fi unless the person says go.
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
  } catch {
    $failed++
    Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
    Say "Could not copy $($t.Path): $($_.Exception.Message)"
  }
}

# Remember this commit only when everything is in place, so the next run can stop at step 1.
if ($failed -eq 0 -and -not $deferred) { @{ commit = $commit } | ConvertTo-Json | Set-Content -Path $State }
Say "Checked $models model(s): $got file(s) downloaded ($(MB $bytes))$(if ($failed) { ", $failed failed (will retry next time)" })"
