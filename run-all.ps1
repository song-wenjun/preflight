# run-all.ps1 - P3 end-to-end: G0 -> G1 -> G5 -> G6 for one sample.
#
# Reuses the existing gates without reimplementing any judgement:
#   g0/gate0.py, g1/gate.py, g5/gate5.py, g6/run-g6.ps1
# Every gate is executed even when an earlier one fails; the verdict is settled
# at the end (exit 0 = all pass, exit 2 = any fail).
#
# ASCII only on purpose (PowerShell 5.1 reads non-BOM .ps1 as ANSI).
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File run-all.ps1 -Sample lceda-555-breath
#   powershell -NoProfile -ExecutionPolicy Bypass -File run-all.ps1 -Sample lceda-555-breath `
#       -Spec spec\breath.yaml -Netlist samples\...\work\555breath.net -Drc samples\...\work\drc-sch-raw.json
#
# Input discovery (when an explicit argument is not given):
#   spec    : spec/*.yaml whose project.name equals -Sample (via g5.gate5.load_specs)
#   netlist : the only *.net under samples/<sample>/work
#   drc     : the only *drc*sch*.json under samples/<sample>/work
# Zero or more than one candidate stops the run instead of guessing.
#
# Scope:
#   G0 is a repository/global environment gate (no --sample interface).
#   G1 and G6 are sample-scoped. G5 prints all samples; its table row counts the
#   -Sample subset, while the gate verdict still follows the G5 process exit code.
#   G5 results for every sample are kept in out/run-all.json under details.g5.

param(
  [Parameter(Mandatory=$true)][string]$Sample,
  [string]$Repo,
  [string]$Spec,
  [string]$Netlist,
  [string]$Drc
)

$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding -ArgumentList $false } catch { }

# PowerShell 5.1 leaves $PSScriptRoot empty in a param default when the first
# parameter is Mandatory; resolve it after binding instead.
if ([string]::IsNullOrWhiteSpace($Repo)) {
  if ([string]::IsNullOrWhiteSpace($PSScriptRoot)) {
    $Repo = (Get-Location).Path
  } else {
    $Repo = $PSScriptRoot
  }
}

function Stop-Run {
  param([string]$Message)
  Write-Output ('ERROR: ' + $Message)
  exit 2
}

function Test-File {
  param([string]$Path)
  return (Test-Path -LiteralPath $Path -PathType Leaf)
}

function Resolve-Abs {
  param([string]$Path)
  return (Resolve-Path -LiteralPath $Path).Path
}

# Run a native command, redirect all streams to a log file, return its exit code.
function Invoke-Native {
  param(
    [string]$Exe,
    [string[]]$Argv,
    [string]$LogPath
  )
  $old = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    & $Exe @Argv *> $LogPath
    $code = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $old
  }
  if ($null -eq $code) { $code = 0 }
  return [int]$code
}

function Read-JsonFile {
  param([string]$Path)
  if (-not (Test-File $Path)) { return $null }
  try {
    return (Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json)
  } catch {
    return $null
  }
}

# Copy one sample to a staging dir and verify every file by SHA256 against the
# source. Any unreadable file or mismatch leaves verified=false; G6 then refuses
# to run on a snapshot that is not proven identical to the repo sample.
function New-SampleSnapshot {
  param([string]$SrcDir, [string]$StageSample)
  $snap = [ordered]@{
    taken_at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
    source = $SrcDir
    staged = $StageSample
    verified = $false
    file_count = 0
    files = @()
    mismatches = @()
    error = $null
    recovery = $null
  }
  try {
    $parent = Split-Path -Parent $StageSample
    if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
      New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    if (Test-Path -LiteralPath $StageSample) {
      Remove-Item -LiteralPath $StageSample -Recurse -Force -ErrorAction SilentlyContinue
    }
    Copy-Item -LiteralPath $SrcDir -Destination $StageSample -Recurse -Force

    $srcFiles = @(Get-ChildItem -LiteralPath $SrcDir -Recurse -File -Force)
    $dstFiles = @(Get-ChildItem -LiteralPath $StageSample -Recurse -File -Force)
    $manifest = @()
    $bad = @()
    if ($srcFiles.Count -ne $dstFiles.Count) {
      $bad += [ordered]@{ path = '(tree)'; reason = 'file count mismatch' }
    }
    foreach ($f in $srcFiles) {
      $rel = ($f.FullName.Substring($SrcDir.Length) -replace '^[\\/]+', '')
      $dstFile = Join-Path $StageSample $rel
      if (-not (Test-File $dstFile)) {
        $bad += [ordered]@{ path = $rel; reason = 'missing in snapshot' }
        continue
      }
      $h1 = ''
      $h2 = ''
      try {
        $h1 = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash
        $h2 = (Get-FileHash -LiteralPath $dstFile -Algorithm SHA256).Hash
      } catch {
        $bad += [ordered]@{ path = $rel; reason = $_.Exception.Message }
        continue
      }
      if ($h1 -ne $h2) {
        $bad += [ordered]@{ path = $rel; reason = 'sha256 mismatch'; source = $h1; snapshot = $h2 }
      } else {
        $manifest += [ordered]@{ path = $rel; bytes = $f.Length; sha256 = $h1 }
      }
    }
    $snap.files = $manifest
    $snap.file_count = $manifest.Count
    $snap.mismatches = $bad
    if ($bad.Count -eq 0 -and $srcFiles.Count -gt 0) {
      $snap.verified = $true
    } else {
      $snap.error = 'snapshot verification failed'
    }
  } catch {
    $snap.error = $_.Exception.Message
  }
  return $snap
}

function Get-LockedFiles {
  param([string]$Dir)
  $locked = @()
  foreach ($f in @(Get-ChildItem -LiteralPath $Dir -Recurse -File -Force)) {
    try {
      $h = [System.IO.File]::Open($f.FullName, 'Open', 'Read', 'Read')
      $h.Close()
    } catch {
      $locked += $f.FullName
    }
  }
  return $locked
}

# Number of alive origin=user sessions, or -1 when the list cannot be read.
function Get-AliveUserSessions {
  try {
    $text = (& lceda-pro session list 2>&1 | Out-String)
  } catch {
    return -1
  }
  if ([string]::IsNullOrWhiteSpace($text)) { return -1 }
  $n = 0
  foreach ($m in [regex]::Matches($text, '\{[^{}]*\}')) {
    if ($m.Value -match '"origin"\s*:\s*"user"' -and $m.Value -match '"status"\s*:\s*"alive"') {
      $n++
    }
  }
  return $n
}

function Stop-Editor {
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  try { & lceda-pro stop *> $null } catch { }
  for ($i = 0; $i -lt 40; $i++) {
    if (@(Get-Process lceda-pro -ErrorAction SilentlyContinue).Count -eq 0) { break }
    Start-Sleep -Milliseconds 250
  }
  return [int]$sw.ElapsedMilliseconds
}

function New-Row {
  param(
    [string]$Id,
    [string]$Scope,
    [int]$Pass,
    [int]$Fail,
    [int]$Skip,
    [int]$Exit,
    [bool]$Ok,
    [string]$Metrics,
    [string]$Log
  )
  return [pscustomobject]@{
    Id = $Id
    Scope = $Scope
    Pass = $Pass
    Fail = $Fail
    Skip = $Skip
    Exit = $Exit
    Ok = $Ok
    Metrics = $Metrics
    Log = $Log
  }
}

function Resolve-Input {
  param(
    [string]$Label,
    [string]$Explicit,
    [string[]]$Candidates
  )
  if (-not [string]::IsNullOrWhiteSpace($Explicit)) {
    $p = $Explicit
    if (-not [System.IO.Path]::IsPathRooted($p)) { $p = Join-Path $Repo $p }
    if (-not (Test-File $p)) { Stop-Run ($Label + ' not found: ' + $p) }
    return (Resolve-Abs $p)
  }
  $list = @($Candidates | Where-Object { -not [string]::IsNullOrWhiteSpace([string]$_) })
  if ($list.Count -eq 0) {
    Stop-Run ($Label + ' not found; pass it explicitly with -' + $Label)
  }
  if ($list.Count -gt 1) {
    Stop-Run ($Label + ' is ambiguous (' + $list.Count + ' candidates): ' + ($list -join '; '))
  }
  return [string]$list[0]
}

# ------------------------------------------------------------------ setup

if ([string]::IsNullOrWhiteSpace($Sample)) { Stop-Run 'sample name is empty' }
if ($Sample -match '[\\/]') { Stop-Run ('invalid sample name: ' + $Sample) }
if (-not (Test-Path -LiteralPath $Repo -PathType Container)) { Stop-Run ('repo not found: ' + $Repo) }
$Repo = (Resolve-Abs $Repo)

$sampleDir = Join-Path (Join-Path $Repo 'samples') $Sample
if (-not (Test-Path -LiteralPath $sampleDir -PathType Container)) {
  Stop-Run ('sample not found: ' + $sampleDir)
}

$outDir = Join-Path $Repo 'out'
$logDir = Join-Path $outDir 'run-all'
if (-not (Test-Path -LiteralPath $logDir -PathType Container)) {
  New-Item -ItemType Directory -Path $logDir -Force | Out-Null
}

$g0Script = Join-Path $Repo 'g0\gate0.py'
$g1Script = Join-Path $Repo 'g1\gate.py'
$g5Script = Join-Path $Repo 'g5\gate5.py'
$g6Script = Join-Path $Repo 'g6\run-g6.ps1'
foreach ($p in @($g0Script, $g1Script, $g5Script, $g6Script)) {
  if (-not (Test-File $p)) { Stop-Run ('gate script not found: ' + $p) }
}

$psExe = 'powershell'
if (-not (Get-Command powershell -ErrorAction SilentlyContinue)) { $psExe = 'pwsh' }

# ------------------------------------------------------- input discovery

$discoveryPy = @'
import json, os, sys

repo, sample = sys.argv[1], sys.argv[2]
work = os.path.join(repo, "samples", sample, "work")
res = {"specs": [], "netlists": [], "drcs": [], "error": None}

specdir = os.path.join(repo, "spec")
try:
    sys.path.insert(0, os.path.join(repo, "g5"))
    import gate5
    m = gate5.load_specs(repo)
    for k, v in m.items():
        if isinstance(v, tuple) and len(v) == 3 and v[2]:
            res["specs"].append({"name": k, "path": v[0]})
except Exception as e:
    res["error"] = "spec scan failed: %s" % e

for base, dirs, names in os.walk(work):
    dirs.sort()
    for n in sorted(names):
        p = os.path.join(base, n)
        low = n.lower()
        if low.endswith(".net"):
            res["netlists"].append(p)
        elif low.endswith(".json") and "drc" in low and "sch" in low:
            res["drcs"].append(p)

print(json.dumps(res, ensure_ascii=True))
'@

$discPath = Join-Path $env:TEMP ('run-all-discovery-' + [guid]::NewGuid().ToString('N') + '.py')
[System.IO.File]::WriteAllText($discPath, $discoveryPy, (New-Object System.Text.UTF8Encoding -ArgumentList $false))
$discCode = 0
try {
  $discRaw = (& python $discPath $Repo $Sample | Out-String)
  $discCode = $LASTEXITCODE
} finally {
  Remove-Item -LiteralPath $discPath -Force -ErrorAction SilentlyContinue
}
if ($discCode -ne 0) { Stop-Run ('input discovery failed (python exit ' + $discCode + ')') }
try {
  $disc = $discRaw | ConvertFrom-Json
} catch {
  Stop-Run ('input discovery returned invalid JSON: ' + $discRaw)
}
if ($disc.error) { Stop-Run ([string]$disc.error) }

$specCandidates = @($disc.specs | Where-Object { $_.name -eq $Sample } | ForEach-Object { [string]$_.path })
$specPath = Resolve-Input 'Spec' $Spec $specCandidates
$netlistPath = Resolve-Input 'Netlist' $Netlist @($disc.netlists | ForEach-Object { [string]$_ })
$drcPath = Resolve-Input 'Drc' $Drc @($disc.drcs | ForEach-Object { [string]$_ })

$pinManifest = Join-Path $outDir ('pin_manifest-' + $Sample + '.json')

Write-Output '== RUN-ALL =='
Write-Output ('sample      : ' + $Sample)
Write-Output ('repo        : ' + $Repo)
Write-Output ('spec        : ' + $specPath)
Write-Output ('netlist     : ' + $netlistPath)
Write-Output ('drc         : ' + $drcPath)
if (Test-File $pinManifest) {
  Write-Output ('pinmanifest : ' + $pinManifest)
} else {
  Write-Output ('pinmanifest : (missing, gate.py falls back to DRC channel) ' + $pinManifest)
}

# --------------------------------------------------------- sample snapshot
# G5 opens samples/<sample> headless and the editor can keep a lock on
# eprj3-intro.md even after session close --destroy (server-level project cache).
# Snapshot the sample before G1/G5 and let G6 copy this byte-verified snapshot.
# Every file is checked against the source; a mismatch fails G6. If files are
# locked at run start, retry after G0 (read-only) once the editor can be stopped.
$stageRoot = Join-Path $env:TEMP ('run-all-snapshot-' + [guid]::NewGuid().ToString('N'))
$stageSample = Join-Path (Join-Path $stageRoot 'samples') $Sample
$snapshot = New-SampleSnapshot -SrcDir $sampleDir -StageSample $stageSample
$snapshotLockedAtStart = @()
if (-not $snapshot.verified) {
  $snapshotLockedAtStart = @(Get-LockedFiles -Dir $sampleDir)
}
if ($snapshot.verified) {
  Write-Output ('snapshot    : ' + $snapshot.file_count + ' files verified')
} elseif ($snapshotLockedAtStart.Count -gt 0) {
  Write-Output ('snapshot    : ' + $snapshotLockedAtStart.Count + ' file(s) locked at run start; retry after G0')
} else {
  Write-Output ('snapshot    : FAILED (' + $snapshot.error + '); G6 will not run')
}

$rows = @()
$g0Detail = $null
$g1Detail = $null
$g5Detail = $null
$g6Detail = $null

# -------------------------------------------------------------------- G0
Write-Output ''
Write-Output '-- G0 environment gate (global) --'
$g0Json = Join-Path $outDir 'g0.json'
Remove-Item -LiteralPath $g0Json -Force -ErrorAction SilentlyContinue
$g0LogRel = 'out/run-all/g0.log'
$g0Log = Join-Path $logDir 'g0.log'
$g0Exit = Invoke-Native 'python' @($g0Script, '--check', '--root', $Repo) $g0Log
try {
  $g0 = Read-JsonFile $g0Json
  if ($null -eq $g0) { throw ('out\g0.json not produced (python exit ' + $g0Exit + '); see ' + $g0LogRel) }
  $g0Mode = ''
  $g03 = @($g0.items | Where-Object { $_.id -eq 'G0.3' })[0]
  if ($null -ne $g03) {
    $mm = [regex]::Match([string]$g03.evidence.stdout, '"mode"\s*:\s*"([^"]+)"')
    if ($mm.Success) { $g0Mode = $mm.Groups[1].Value }
  }
  $g0FailIds = @($g0.items | Where-Object { $_.status -eq 'fail' } | ForEach-Object { [string]$_.id })
  $g0Metrics = 'client=' + [string]$g0.client.version + ' mode=' + $g0Mode + ' warn=' + [int]$g0.summary.warn
  if ($g0FailIds.Count -gt 0) { $g0Metrics += ' fail_items=' + ($g0FailIds -join ',') }
  $g0Ok = ($g0Exit -eq 0 -and [bool]$g0.ok)
  $rows += New-Row 'G0' 'global' ([int]$g0.summary.pass) ([int]$g0.summary.fail) ([int]$g0.summary.skip) $g0Exit $g0Ok $g0Metrics $g0LogRel
  $g0Detail = [ordered]@{
    ok = [bool]$g0.ok
    summary = $g0.summary
    client = $g0.client
    project_path = $g0.project_path
    failed_items = @($g0.items | Where-Object { $_.status -eq 'fail' } | ForEach-Object {
      [ordered]@{ id = $_.id; detail = $_.detail; remedy = $_.remedy }
    })
    warn_items = @($g0.items | Where-Object { $_.status -eq 'warn' } | ForEach-Object {
      [ordered]@{ id = $_.id; detail = $_.detail }
    })
    output = 'out/g0.json'
    log = $g0LogRel
  }
} catch {
  $rows += New-Row 'G0' 'global' 0 1 0 $g0Exit $false ('error: ' + $_.Exception.Message) $g0LogRel
}

# Snapshot retry after G0. G0 is read-only, so the sample content is unchanged.
# Stop the editor only when files are locked AND no origin=user session is
# alive; a user session is never closed by this script.
if (-not $snapshot.verified -and $snapshotLockedAtStart.Count -gt 0) {
  $userAlive = Get-AliveUserSessions
  if ($userAlive -eq 0) {
    Write-Output ('snapshot    : no live user session; stopping editor to release the lock')
    $stopMs = Stop-Editor
    $stillLocked = @(Get-LockedFiles -Dir $sampleDir)
    $snapshot = New-SampleSnapshot -SrcDir $sampleDir -StageSample $stageSample
    $snapshot.recovery = [ordered]@{
      reason = 'sample files locked at run start'
      locked_files = $snapshotLockedAtStart
      user_sessions_alive = 0
      action = 'lceda-pro stop'
      stop_ms = $stopMs
      locked_after_stop = $stillLocked.Count
      verified_after_retry = [bool]$snapshot.verified
    }
    if ($snapshot.verified) {
      Write-Output ('snapshot    : ' + $snapshot.file_count + ' files verified after stopping the editor (' + $stopMs + ' ms)')
    } else {
      Write-Output ('snapshot    : still FAILED after stop (' + $snapshot.error + '); G6 will not run')
    }
  } else {
    $why = 'origin=user session alive'
    if ($userAlive -lt 0) { $why = 'session list unreadable' }
    $snapshot.recovery = [ordered]@{
      reason = 'sample files locked at run start'
      locked_files = $snapshotLockedAtStart
      user_sessions_alive = $userAlive
      action = 'none'
      verified_after_retry = $false
    }
    $snapshot.error = 'sample locked and ' + $why + '; refusing to stop the editor'
    Write-Output ('snapshot    : locked and ' + $why + '; not stopping the editor')
    Write-Output ('snapshot    : FAILED (' + $snapshot.error + '); G6 will not run')
  }
}

# -------------------------------------------------------------------- G1
Write-Output ''
Write-Output '-- G1 intent gate (sample) --'
$g1Prefix = Join-Path $logDir ($Sample + '-g1')
$g1LogRel = 'out/run-all/g1.log'
$g1Log = Join-Path $logDir 'g1.log'
foreach ($suffix in @('.json', '.md', '.bom.csv')) {
  Remove-Item -LiteralPath ($g1Prefix + $suffix) -Force -ErrorAction SilentlyContinue
}
$g1Argv = @($g1Script, '--spec', $specPath, '--netlist', $netlistPath,
            '--drc', $drcPath, '--out', $g1Prefix, '--sample', $Sample)
$g1Exit = Invoke-Native 'python' $g1Argv $g1Log
try {
  $g1 = Read-JsonFile ($g1Prefix + '.json')
  if ($null -eq $g1) { throw ('G1 json not produced (python exit ' + $g1Exit + '); see ' + $g1LogRel) }
  $g1FailRules = @($g1.summary.by_rule.PSObject.Properties | Where-Object { $_.Value -eq 'fail' } | ForEach-Object { [string]$_.Name })
  $g1RulesText = '-'
  if ($g1FailRules.Count -gt 0) { $g1RulesText = $g1FailRules -join ',' }
  $g1Metrics = 'fail=' + [int]$g1.summary.fail + ' violation=' + [int]$g1.summary.violation +
               ' missing_data=' + [int]$g1.summary.missing_data + ' rules=' + $g1RulesText
  $g1Ok = ($g1Exit -eq 0 -and [int]$g1.summary.fail -eq 0)
  $rows += New-Row 'G1' 'sample' ([int]$g1.summary.pass) ([int]$g1.summary.fail) 0 $g1Exit $g1Ok $g1Metrics $g1LogRel
  $g1Detail = [ordered]@{
    ok = [bool]$g1Ok
    summary = $g1.summary
    r2_channel = $g1.r2_channel
    failed_rules = $g1FailRules
    inputs = $g1.inputs
    output_prefix = 'out/run-all/' + $Sample + '-g1'
    log = $g1LogRel
  }
} catch {
  $rows += New-Row 'G1' 'sample' 0 1 0 $g1Exit $false ('error: ' + $_.Exception.Message) $g1LogRel
}

# -------------------------------------------------------------------- G5
Write-Output ''
Write-Output '-- G5 DRC/PCB review (all samples; table row = target sample) --'
$g5Json = Join-Path $outDir 'g5.json'
Remove-Item -LiteralPath $g5Json -Force -ErrorAction SilentlyContinue
$g5LogRel = 'out/run-all/g5.log'
$g5Log = Join-Path $logDir 'g5.log'
$g5Exit = Invoke-Native 'python' @($g5Script, '--check', '--root', $Repo) $g5Log
try {
  $g5 = Read-JsonFile $g5Json
  if ($null -eq $g5) { throw ('out\g5.json not produced (python exit ' + $g5Exit + '); see ' + $g5LogRel) }
  $g5Target = @($g5.samples | Where-Object { $_.sample -eq $Sample })[0]
  if ($null -eq $g5Target) { throw ('sample ' + $Sample + ' not present in out\g5.json') }
  $g5Items = @($g5Target.items | ForEach-Object { [string]$_.id + '=' + ([string]$_.status).ToUpper() })
  $g5OtherRed = @($g5.samples | Where-Object { $_.sample -ne $Sample -and [int]$_.summary.fail -gt 0 } | ForEach-Object { [string]$_.sample })
  $g5Metrics = ($g5Items -join ' ') + ' warn=' + [int]$g5Target.summary.warn + ' gate_exit=' + $g5Exit
  if ($g5OtherRed.Count -gt 0) { $g5Metrics += ' other_fail=' + ($g5OtherRed -join ',') }
  $g5Ok = ($g5Exit -eq 0 -and [int]$g5Target.summary.fail -eq 0)
  $rows += New-Row 'G5' 'sample' ([int]$g5Target.summary.pass) ([int]$g5Target.summary.fail) ([int]$g5Target.summary.skip) $g5Exit $g5Ok $g5Metrics $g5LogRel
  $g5Samples = @()
  foreach ($s in $g5.samples) {
    $it = @($s.items | ForEach-Object {
      [ordered]@{ id = $_.id; status = $_.status; title = $_.title; detail = $_.detail }
    })
    $g5Samples += [ordered]@{
      sample = $s.sample
      spec = $s.spec
      pcbProject = $s.pcbProject
      summary = $s.summary
      items = $it
    }
  }
  $g5Detail = [ordered]@{
    ok = [bool]$g5.ok
    overall = $g5.summary
    target = $Sample
    target_summary = $g5Target.summary
    samples = $g5Samples
    output = 'out/g5.json'
    log = $g5LogRel
  }
} catch {
  $rows += New-Row 'G5' 'sample' 0 1 0 $g5Exit $false ('error: ' + $_.Exception.Message) $g5LogRel
}

# -------------------------------------------------------------------- G6
Write-Output ''
Write-Output '-- G6 delivery gate (sample, snapshot from run start) --'
$g6LogRel = 'out/run-all/g6.log'
$g6Log = Join-Path $logDir 'g6.log'
if (-not $snapshot.verified) {
  $g6Exit = 2
  $msg = 'G6 not run: sample snapshot verification failed (' + [string]$snapshot.error + ')'
  [System.IO.File]::WriteAllText($g6Log, $msg + [Environment]::NewLine,
    (New-Object System.Text.UTF8Encoding -ArgumentList $false))
  $rows += New-Row 'G6' 'sample' 0 1 0 $g6Exit $false ('snapshot_verify=FAIL files=' + $snapshot.file_count + ' snapshot=run-start') $g6LogRel
  $g6Detail = [ordered]@{
    ok = $false
    snapshot_verified = $false
    snapshot_file_count = $snapshot.file_count
    snapshot_error = $snapshot.error
    snapshot_mismatches = $snapshot.mismatches
    output = 'out/run-all/g6.log'
  }
} else {
  $g6Exit = Invoke-Native $psExe @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $g6Script,
                                  '-Sample', $Sample, '-Repo', $stageRoot) $g6Log
  try {
    $g6Text = ''
    if (Test-File $g6Log) { $g6Text = [string](Get-Content -LiteralPath $g6Log -Raw) }
    $g6Files = 0
    $g6Bad = 0
    $g6Alive = 'unknown'
    $mc = [regex]::Match($g6Text, 'COPY:\s*files=(\d+)\s+bad=(\d+)')
    if ($mc.Success) {
      $g6Files = [int]$mc.Groups[1].Value
      $g6Bad = [int]$mc.Groups[2].Value
    }
    $ma = [regex]::Match($g6Text, 'OPEN:\s*alive=(\w+)')
    if ($ma.Success) { $g6Alive = $ma.Groups[1].Value }
    $g6Ok = ($g6Exit -eq 0 -and $g6Text -match 'G6 PASS')
    $g6Pass = 0
    $g6Fail = 1
    if ($g6Ok) { $g6Pass = 1; $g6Fail = 0 }
    $g6Metrics = 'files=' + $g6Files + ' bad=' + $g6Bad + ' alive=' + $g6Alive + ' snapshot=run-start'
    $rows += New-Row 'G6' 'sample' $g6Pass $g6Fail 0 $g6Exit $g6Ok $g6Metrics $g6LogRel
    $g6Detail = [ordered]@{
      ok = [bool]$g6Ok
      source = 'snapshot at run start'
      snapshot_verified = $true
      snapshot_file_count = $snapshot.file_count
      copy_files = $g6Files
      copy_bad = $g6Bad
      open_alive = $g6Alive
      output = 'out/run-all/g6.log'
    }
  } catch {
    $rows += New-Row 'G6' 'sample' 0 1 0 $g6Exit $false ('error: ' + $_.Exception.Message + ' snapshot=run-start') $g6LogRel
    $g6Detail = [ordered]@{
      ok = $false
      snapshot_verified = $true
      snapshot_file_count = $snapshot.file_count
      error = $_.Exception.Message
      output = 'out/run-all/g6.log'
    }
  }
}

# ----------------------------------------------------------------- settle
$allPass = $true
foreach ($r in $rows) {
  if (-not $r.Ok) { $allPass = $false }
}
$exitCode = 0
if (-not $allPass) { $exitCode = 2 }

$doc = [ordered]@{
  gate = 'RUN-ALL'
  version = '1'
  generated_at = (Get-Date).ToString('yyyy-MM-ddTHH:mm:sszzz')
  root = $Repo
  sample = $Sample
  inputs = [ordered]@{
    spec = $specPath
    netlist = $netlistPath
    drc = $drcPath
    pinmanifest = $pinManifest
    pinmanifest_exists = (Test-File $pinManifest)
  }
  snapshot = $snapshot
  gates = $rows
  details = [ordered]@{
    g0 = $g0Detail
    g1 = $g1Detail
    g5 = $g5Detail
    g6 = $g6Detail
  }
  scope_note = 'G0 is global; G1/G5/G6 are sample-scoped. G5 executes all samples (verdict follows the G5 process exit); its table row counts only the target sample.'
  ok = $allPass
  exit_code = $exitCode
}

$runAllJson = Join-Path $outDir 'run-all.json'
$jsonText = $doc | ConvertTo-Json -Depth 12
[System.IO.File]::WriteAllText($runAllJson, $jsonText + [Environment]::NewLine,
  (New-Object System.Text.UTF8Encoding -ArgumentList $false))

Remove-Item -LiteralPath $stageRoot -Recurse -Force -ErrorAction SilentlyContinue

Write-Output ''
Write-Output ('{0,-5}{1,-9}{2,5}{3,6}{4,6}{5,6}  {6,-8}{7}' -f 'GATE', 'SCOPE', 'PASS', 'FAIL', 'SKIP', 'EXIT', 'VERDICT', 'KEY METRICS')
foreach ($r in $rows) {
  $verdict = 'FAIL'
  if ($r.Ok) { $verdict = 'PASS' }
  Write-Output ('{0,-5}{1,-9}{2,5}{3,6}{4,6}{5,6}  {6,-8}{7}' -f $r.Id, $r.Scope, $r.Pass, $r.Fail, $r.Skip, $r.Exit, $verdict, $r.Metrics)
}
Write-Output ''
Write-Output 'note: G6 verifies the SHA256-verified sample snapshot (taken before G1/G5; G0 is read-only), not the live sample dir. Manifest: out/run-all.json snapshot.files.'
Write-Output ('json: ' + $runAllJson)
if ($allPass) {
  Write-Output 'RESULT: PASS (exit 0)'
} else {
  Write-Output 'RESULT: FAIL (exit 2)'
}
exit $exitCode
