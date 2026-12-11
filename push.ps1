param([Parameter(Mandatory=$true)][string]$Message)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

# 1) syntax gate: every .py must compile before anything gets staged
Get-ChildItem -Recurse -Filter *.py | ForEach-Object {
    python -m py_compile $_.FullName
    if ($LASTEXITCODE -ne 0) { Write-Output "SYNTAX_ERROR: $($_.Name)"; exit 1 }
}

# 2) stage and commit
$msgFile = Join-Path $PWD '_msg.txt'
[System.IO.File]::WriteAllText($msgFile, $Message, (New-Object System.Text.UTF8Encoding($false)))

git add -A
$staged = git diff --cached --name-only
if (-not $staged) {
    Write-Host "No staged changes." -ForegroundColor Yellow
    Remove-Item $msgFile -Force
    exit 0
}

git commit -F $msgFile
Remove-Item $msgFile -Force
git push

Write-Host "`nLast commit:" -ForegroundColor Green
git log --oneline -1
