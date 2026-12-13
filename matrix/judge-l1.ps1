param(
  [Parameter(Mandatory=$true)][string]$Work,
  [string]$Repo = 'D:\preflight-repo'
)
$ErrorActionPreference = 'Stop'
$eprj3 = Get-ChildItem -LiteralPath $Work -Filter *.eprj3 -File | Select-Object -First 1
if (-not $eprj3) { Write-Output "FAIL no .eprj3 in $Work"; exit 2 }

$r = (& lceda-pro open --path $eprj3.FullName | Out-String)
$sid = [regex]::Match($r, '"sessionId":"([^"]+)"').Groups[1].Value
if (-not $sid) { Write-Output 'FAIL no session'; exit 2 }
Start-Sleep -Seconds 8

$js = @'
await new Promise(r => setTimeout(r, 1500));
const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
const tabId = await eda.dmt_EditorControl.openDocument(pages[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);
const n = await eda.sch_Netlist.getNetlist();
return { b64: btoa(unescape(encodeURIComponent(n))), len: n.length };
'@
$jp = Join-Path $env:TEMP 'judge-net-export.js'
[IO.File]::WriteAllText($jp, $js, (New-Object Text.UTF8Encoding($false)))

$out = (& lceda-pro invoke --session $sid --code-file $jp | Out-String)
$o = $out | ConvertFrom-Json
if (-not $o.ok) { Write-Output ('FAIL export: ' + $out); exit 2 }
$jsonPath = Join-Path $Work 'netlist-export.json'
[IO.File]::WriteAllBytes($jsonPath, [Convert]::FromBase64String($o.value.b64))
Write-Output ("EXPORT len=" + $o.value.len + " -> " + $jsonPath)

& lceda-pro session close --session $sid --destroy | Out-Null

$env:PYTHONIOENCODING = 'utf-8'
$gate = Join-Path $Repo 'g1\gate.py'
$spec = Join-Path $Repo 'spec\min.yaml'
$drc  = Join-Path $Work 'work\drc\drc-sch-raw.json'
$outJ = Join-Path $Work 'g1-judge.json'
$pm   = Join-Path $Repo 'out\pin_manifest-lceda-555-min.json'
$argv = @($gate, '--spec', $spec, '--netlist', $jsonPath, '--drc', $drc, '--out', $outJ, '--sample', 'lceda-555-min')
if (Test-Path $pm) { $argv += @('--pinmanifest', $pm) }
$g = (& python @argv 2>&1 | Out-String)
$fail = ([regex]::Match($g, '"fail":\s*(\d+)')).Groups[1].Value
Write-Output ("JUDGE fail=" + $fail)
Write-Output $g.Trim()
