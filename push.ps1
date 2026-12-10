param([Parameter(Mandatory=$true)][string]$Message)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$msgFile = Join-Path $PWD '_msg.txt'
[System.IO.File]::WriteAllText($msgFile, $Message, (New-Object System.Text.UTF8Encoding($false)))

git add -A
$staged = git diff --cached --name-only
if (-not $staged) {
    Write-Host "没有改动可提交。" -ForegroundColor Yellow
    Remove-Item $msgFile -Force
    exit 0
}

git commit -F $msgFile
Remove-Item $msgFile -Force
git push

Write-Host "`n最近一次提交：" -ForegroundColor Green
git log --oneline -1