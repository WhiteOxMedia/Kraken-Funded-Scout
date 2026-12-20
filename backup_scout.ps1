# backup_scout.ps1 - one dated local zip of the Scout's state and configs.
#
# What goes in:
#   state\    paper_*_state.json, paper_*_results.json, paper_daily.jsonl,
#             watchdog_state.json, contest_book_state.json, discipline_state.json,
#             survival_guard_state.json, new_coin_history.json
#   config\   the runner, alert, collector, start, backup and calibration scripts,
#             ops\*.json, calibrations\*.json, push_topic.txt
#   sandbox\  progress.json, REPORT.md, INVENTORY.md, windows.json, backfill.pid,
#             sandbox_cursor.json (a copy of the cursor table)
#   db_sizes.txt (inside sandbox\) - sizes only, the big databases are not copied
#
# The zip goes to backups\daily\. The last 7 zips are kept.
# Every run extracts the zip to a temp folder and compares three files, so a
# backup that cannot be restored is reported as FAIL.
#
# Usage:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File backup_scout.ps1
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File backup_scout.ps1 -NoVerify
#
param(
    [switch]$NoVerify,
    [int]$Keep = 7
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$ConfigPath = Join-Path $Root "ops\scout_jobs.json"
$doc = Get-Content -Raw -Path $ConfigPath | ConvertFrom-Json
$SandboxRoot = $doc.jobs.backfill.cwd
if (-not $SandboxRoot) { $SandboxRoot = "C:\Users\birds\Workspace\scout_sandbox" }
$Sandbox = Join-Path $SandboxRoot "sandbox"
$Py = $doc.jobs.backfill.python
if (-not $Py -or -not (Test-Path $Py)) { $Py = "C:\Python314\python.exe" }
$OutDir = Join-Path $Root "backups\daily"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$day = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd")
$zip = Join-Path $OutDir "scout_backup_$day.zip"
$stage = Join-Path $env:TEMP ("scout_backup_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $stage | Out-Null
foreach ($sub in @("state", "config", "sandbox")) {
    New-Item -ItemType Directory -Force -Path (Join-Path $stage $sub) | Out-Null
}

function Copy-One([string]$src, [string]$dstDir) {
    if (Test-Path $src) {
        Copy-Item -Path $src -Destination $dstDir -Force
        return 1
    }
    return 0
}

$copied = 0
# State files.
Get-ChildItem -Path $Root -Filter "paper_*_state.json" -File |
    ForEach-Object { $copied += Copy-One $_.FullName (Join-Path $stage "state") }
Get-ChildItem -Path $Root -Filter "paper_*_results.json" -File |
    ForEach-Object { $copied += Copy-One $_.FullName (Join-Path $stage "state") }
foreach ($f in @("paper_daily.jsonl", "watchdog_state.json", "contest_book_state.json",
                 "discipline_state.json", "survival_guard_state.json",
                 "new_coin_history.json")) {
    $copied += Copy-One (Join-Path $Root $f) (Join-Path $stage "state")
}
# Configs and tools.
foreach ($f in @("paper_books.py", "push_rule.py", "config.py", "watchdog_jobs.py",
                 "collect_new_coins.py", "collect_1m.py", "wick_paper.py", "nightly_selfcheck.py",
                 "start_scout_jobs.ps1", "backup_scout.ps1", "tier_calibration.py",
                 "h_refusals.py", "restart_h.ps1", "push_topic.txt")) {
    $copied += Copy-One (Join-Path $Root $f) (Join-Path $stage "config")
}
Get-ChildItem -Path (Join-Path $Root "ops") -Filter "*.json" -File |
    ForEach-Object { $copied += Copy-One $_.FullName (Join-Path $stage "config") }
$errNotes = Join-Path $Root "ops\err_notes.txt"
if (Test-Path $errNotes) { $copied += Copy-One $errNotes (Join-Path $stage "config") }
$calDir = Join-Path $Root "calibrations"
if (Test-Path $calDir) {
    Get-ChildItem -Path $calDir -Filter "*.json" -File |
        ForEach-Object { $copied += Copy-One $_.FullName (Join-Path $stage "config") }
}
# Sandbox cursor and reports.
foreach ($f in @("progress.json", "REPORT.md", "INVENTORY.md", "windows.json",
                 "logs\backfill.pid")) {
    $copied += Copy-One (Join-Path $Sandbox $f) (Join-Path $stage "sandbox")
}

# Cursor table as JSON, so the resumable position is in the zip without the DB.
$db = Join-Path $Sandbox "sandbox.db"
$cursorJson = Join-Path $stage "sandbox\sandbox_cursor.json"
if (-not (Test-Path $db)) {
    # The backfill job was retired and its sandbox.db is gone.  The Scout
    # state/config backup must still run; only the cursor table is skipped.
    Write-Output "WARN sandbox.db not found: $db - cursor skipped"
    @{ cursor = @(); note = "sandbox.db not found: $db" } |
        ConvertTo-Json | Set-Content -Path $cursorJson -Encoding ascii
    $copied += 1
} else {
    $cursorPy = @'
import json, sqlite3, sys
p = sys.argv[1].replace("\\", "/")
con = sqlite3.connect("file:" + p + "?mode=ro", uri=True)
cols = [r[1] for r in con.execute("pragma table_info(cursor)")]
rows = [dict(zip(cols, r)) for r in con.execute("select * from cursor")]
doc = {"cursor": rows,
       "bars": con.execute("select count(*) from ohlcv1m").fetchone()[0],
       "pairs": con.execute("select count(distinct pair) from ohlcv1m").fetchone()[0]}
print(json.dumps(doc, indent=1))
'@
    $cursorPy | & $Py - $db | Set-Content -Path $cursorJson -Encoding ascii
    if ($LASTEXITCODE -ne 0) {
        Write-Output "FAIL cursor dump (exit $LASTEXITCODE)"
        exit 1
    }
    $copied += 1
}

# Sizes only. The databases are not copied.
$sizes = Join-Path $stage "sandbox\db_sizes.txt"
$lines = @("Database sizes at $(Get-Date -Format s). Not copied into the zip.")
foreach ($d in @($db, (Join-Path $Root "ohlcv_cache.db"),
                 (Join-Path $Root "signals.db"), (Join-Path $Root "scout_local.db"))) {
    if (Test-Path $d) {
        $len = (Get-Item $d).Length
        $lines += ("{0}  {1} bytes  {2:N1} MB" -f (Split-Path -Leaf $d), $len, ($len / 1MB))
    }
}
$lines | Set-Content -Path $sizes -Encoding ascii
$copied += 1

# Zip: build a real .zip beside the target, then replace in one move.
$tmpZip = Join-Path $OutDir "scout_backup_$day.new.zip"
if (Test-Path $tmpZip) { Remove-Item $tmpZip -Force }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $tmpZip -Force
if (Test-Path $zip) { Remove-Item $zip -Force }
Move-Item -Force $tmpZip $zip
Write-Output "ZIP $zip"
Write-Output "COPIED $copied files"

# Keep the newest N.
$old = Get-ChildItem -Path $OutDir -Filter "scout_backup_*.zip" -File |
       Sort-Object LastWriteTime -Descending | Select-Object -Skip $Keep
foreach ($f in $old) { Remove-Item $f.FullName -Force }

# Restore test: extract and compare three files.
if (-not $NoVerify) {
    $verify = Join-Path $env:TEMP ("scout_verify_" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $verify | Out-Null
    try {
        Expand-Archive -Path $zip -DestinationPath $verify -Force
        $checks = @(
            @{ Zip = "state\paper_h_state.json"; Src = Join-Path $stage "state\paper_h_state.json" },
            @{ Zip = "config\paper_books.py";   Src = Join-Path $stage "config\paper_books.py" },
            @{ Zip = "sandbox\sandbox_cursor.json"; Src = Join-Path $stage "sandbox\sandbox_cursor.json" }
        )
        $bad = 0
        foreach ($c in $checks) {
            $zp = Join-Path $verify $c.Zip
            if (-not (Test-Path $zp) -or -not (Test-Path $c.Src)) { $bad++; continue }
            $h1 = (Get-FileHash $zp -Algorithm SHA256).Hash
            $h2 = (Get-FileHash $c.Src -Algorithm SHA256).Hash
            if ($h1 -ne $h2) { $bad++ }
        }
        if ($bad -eq 0) {
            Write-Output "RESTORE OK (3 files match)"
        } else {
            Write-Output "RESTORE FAIL ($bad of 3 files differ)"
            Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
            exit 1
        }
    } finally {
        Remove-Item $verify -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
exit 0
