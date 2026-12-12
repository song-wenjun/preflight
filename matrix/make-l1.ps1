# L1 fixture: copy the defective sample into an isolated work dir, record baseline
param(
  [Parameter(Mandatory=$true)][string]$Model,
  [int]$Run = 1,
  [string]$Repo = 'D:\preflight-repo'
)
$ErrorActionPreference = 'Stop'
$src  = Join-Path $Repo 'samples\lceda-555-min'
$work = Join-Path $Repo "matrix\work\$Model-$Run"
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Split-Path $work) | Out-Null
Copy-Item -LiteralPath $src -Destination $work -Recurse -Force
Write-Output "WORK=$work"

$net = Join-Path $work 'work\netlist\min-555.net'
$drc = Join-Path $work 'work\drc\drc-sch-raw.json'
$env:PYTHONIOENCODING = 'utf-8'
$gate = Join-Path $Repo 'g1\gate.py'
$spec = Join-Path $Repo 'spec\min.yaml'
$outj = Join-Path $work 'g1.json'
$pm = Join-Path $Repo 'out\pin_manifest-lceda-555-min.json'
$argv = @($gate, '--spec', $spec, '--netlist', $net, '--drc', $drc, '--out', $outj, '--sample', 'lceda-555-min')
if (Test-Path $pm) { $argv += @('--pinmanifest', $pm) }
$out = (& python @argv 2>&1 | Out-String)
$fail = ([regex]::Match($out, '"fail":\s*(\d+)')).Groups[1].Value
$pass = ([regex]::Match($out, '"pass":\s*(\d+)')).Groups[1].Value
Write-Output "BASELINE fail=$fail pass=$pass"
