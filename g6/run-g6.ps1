# G6 delivery gate: copy -> hash -> open at new location -> close
# ASCII only on purpose (PowerShell 5.1 reads non-BOM .ps1 as ANSI)
param(
  [string]$Sample = 'lceda-555-breath',
  [string]$Repo   = 'D:\preflight-repo',
  [string]$Cli    = 'lceda-pro'
)
$ErrorActionPreference = 'Stop'
$src = Join-Path $Repo "samples\$Sample"
$dst = Join-Path $env:TEMP ('g6-' + (Get-Date -f HHmmss))

Write-Output "== G6 delivery gate =="
Write-Output "src=$src"
Write-Output "dst=$dst"

Copy-Item -LiteralPath $src -Destination $dst -Recurse -Force

$bad = 0; $n = 0
Get-ChildItem -LiteralPath $src -Recurse -File | ForEach-Object {
  $rel = $_.FullName.Substring($src.Length); $n++
  try {
    $h1 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash
    $h2 = (Get-FileHash -LiteralPath (Join-Path $dst $rel) -Algorithm SHA256).Hash
    if ($h1 -ne $h2) { $bad++; Write-Output "MISMATCH $rel" }
  } catch { $bad++; Write-Output ("LOCKED $rel :: " + $_.Exception.Message) }
}
Write-Output "COPY: files=$n bad=$bad"

$eprj3 = Get-ChildItem -LiteralPath $dst -Filter *.eprj3 -File | Select-Object -First 1
if (-not $eprj3) { Write-Output 'FAIL: no .eprj3 in copy'; exit 2 }
Write-Output ("ENTRY: " + $eprj3.Name + " (" + $eprj3.Length + " B)")

$r   = (& $Cli open --path $eprj3.FullName --headless true | Out-String)
$sid = [regex]::Match($r, '"sessionId":"([^"]+)"').Groups[1].Value
if (-not $sid) { Write-Output 'FAIL: no sessionId'; Write-Output $r; exit 2 }

$row = ((& $Cli session list | Out-String) -split '},') |
       Where-Object { $_ -match [regex]::Escape($sid) }
Write-Output ("SESSION=$sid")
Write-Output ("ROW: " + ($row -join ''))

$alive = ($row -join '') -match '"status":"alive"'
Write-Output ("OPEN: alive=$alive")

& $Cli session close --session $sid --destroy | Out-Null
Remove-Item -LiteralPath $dst -Recurse -Force -ErrorAction SilentlyContinue

if ($bad -eq 0 -and $alive) { Write-Output 'G6 PASS'; exit 0 }
Write-Output 'G6 FAIL'; exit 2
