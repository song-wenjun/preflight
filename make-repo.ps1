# 在有 git 的环境里执行一次即可建库
# 用法：powershell -ExecutionPolicy Bypass -File .\make-repo.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  Write-Error "未找到 git，请先安装 Git for Windows 并重开终端"
}

if (-not (Test-Path .git)) { git init | Out-Host }
git config user.name  "preflight" | Out-Null
git config user.email "preflight@localhost" | Out-Null
git add .
git commit -m "init: preflight G1 意图闸 R1-R6 + 8 例变异测试 + 两个真实样本" | Out-Host
git log --oneline -1 | Out-Host