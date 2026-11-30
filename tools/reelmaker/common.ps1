# Shared bits for the Reel Maker scripts.
$Here   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root   = 'C:\Instahoor'
$Repo   = 'snowshuskies/influencer-pipeline'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'

function Find-Blender {
  $saved = Join-Path $Here 'blender-path.txt'
  if (Test-Path $saved) { $p = (Get-Content $saved -Raw).Trim(); if (Test-Path $p) { return $p } }
  $hits = @()
  foreach ($base in @("$env:ProgramFiles\Blender Foundation", "${env:ProgramFiles(x86)}\Blender Foundation", "$env:LOCALAPPDATA\Programs\Blender Foundation")) {
    if (Test-Path $base) { $hits += Get-ChildItem $base -Recurse -Filter blender.exe -Depth 2 -ErrorAction SilentlyContinue }
  }
  $steam = "${env:ProgramFiles(x86)}\Steam\steamapps\common\Blender\blender.exe"
  if (Test-Path $steam) { $hits += Get-Item $steam }
  if (-not $hits) { return $null }
  $best = $hits | Sort-Object { [version]($_.VersionInfo.ProductVersion -replace '[^0-9.].*$', '') } -Descending | Select-Object -First 1
  $best.FullName | Set-Content $saved
  return $best.FullName
}

function Find-BlenderPython($blender) {
  $dir = Split-Path -Parent $blender
  Get-ChildItem $dir -Directory | Where-Object { $_.Name -match '^\d+\.\d+$' } |
    ForEach-Object { Join-Path $_.FullName 'python\bin\python.exe' } | Where-Object { Test-Path $_ } | Select-Object -First 1
}
