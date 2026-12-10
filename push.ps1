param([Parameter(Mandatory=$true)][string]$Message)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$msgFile = Join-Path $env:TEMP 'preflight-msg.txt'
[System.IO.File]::WriteAllText($msgFile, $Message, (New-Object System.Text.UTF8Encoding($false)))
git add -A
$staged = git diff --cached --name-only
if (-not $staged) { Remove-Item $msgFile -Force -EA SilentlyContinue; Write-Output 'NOTHING_TO_COMMIT'; exit 0 }
git commit -F $msgFile
Remove-Item $msgFile -Force -EA SilentlyContinue
git push
git log --oneline -1
