# Instahoor sync: copies every model's rebuild kit from GitHub into C:\Instahoor\Portfolios.
# Runs at 9 AM and 9 PM as a Windows scheduled task, or on demand with "Sync now.bat" (see "Install Instahoor sync.bat"). Free: no AI, no tokens.
# Only downloads a model's kit when it changed on GitHub. Log: C:\Instahoor\Tools\sync.log
$ErrorActionPreference = 'Stop'
$Root  = 'C:\Instahoor'
$Repo  = 'snowshuskies/influencer-pipeline'
$Api   = "https://api.github.com/repos/$Repo/contents"
$Tools = Join-Path $Root 'Tools'
$State = Join-Path $Tools 'sync-state.json'
$Log   = Join-Path $Tools 'sync.log'
$Dest  = Join-Path $Root 'Portfolios'
New-Item -ItemType Directory -Force -Path $Tools, $Dest | Out-Null
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$H = @{ 'User-Agent' = 'instahoor-sync'; 'Accept' = 'application/vnd.github+json' }

function Say($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm')  $m" | Add-Content -Path $Log }

$seen = @{}
if (Test-Path $State) { (Get-Content $State -Raw | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $seen[$_.Name] = $_.Value } }

try {
  $ids = (Invoke-RestMethod -Headers $H -Uri "$Api/persona") | Where-Object { $_.name -like '*.yaml' } | ForEach-Object { $_.name -replace '\.yaml$', '' }
} catch { Say "GitHub not reachable: $($_.Exception.Message)"; exit 0 }

foreach ($id in $ids) {
  try {
    $files = Invoke-RestMethod -Headers $H -Uri "$Api/persona/$id/portfolio"
  } catch { continue }   # no portfolio yet for this model
  # Photos with no background (for 3D tools): too big for the kit zip, so each PNG is copied on its own,
  # only when it changed. They go to Portfolios\<Name>\Pictures\No background.
  if ($files | Where-Object { $_.name -eq 'no-background' }) {
    try {
      $yaml = Invoke-WebRequest -Headers $H -Uri ((Invoke-RestMethod -Headers $H -Uri "$Api/persona/$id.yaml").download_url) -UseBasicParsing
      $name = if ($yaml.Content -match '(?m)^name:\s*"?([^\s"]+)') { $Matches[1] } else { $id }
      $nb = Join-Path $Dest "$name\Pictures\No background"
      New-Item -ItemType Directory -Force -Path $nb | Out-Null
      $n = 0
      foreach ($png in (Invoke-RestMethod -Headers $H -Uri "$Api/persona/$id/portfolio/no-background")) {
        $key = "$id/nb/$($png.name)"
        $out = Join-Path $nb $png.name
        if ($seen[$key] -eq $png.sha -and (Test-Path $out)) { continue }
        Invoke-WebRequest -Headers $H -Uri $png.download_url -OutFile $out -UseBasicParsing
        $seen[$key] = $png.sha; $n++
      }
      if ($n) { Say "Updated $n no-background photo(s) for $id" }
    } catch { Say "No-background photos for $id failed: $($_.Exception.Message)" }
  }
  $zip = $files | Where-Object { $_.name -eq "$id-portfolio.zip" }
  if (-not $zip -or $seen[$id] -eq $zip.sha) { continue }
  $tmp = Join-Path $env:TEMP "$id-portfolio.zip"
  try {
    Invoke-WebRequest -Headers $H -Uri $zip.download_url -OutFile $tmp -UseBasicParsing
    Expand-Archive -Path $tmp -DestinationPath $Dest -Force
    Remove-Item $tmp -Force
    $seen[$id] = $zip.sha
    Say "Updated $id"
  } catch { Say "Failed $id : $($_.Exception.Message)" }
}
$seen | ConvertTo-Json | Set-Content -Path $State
Say "Checked $($ids.Count) model(s)"
