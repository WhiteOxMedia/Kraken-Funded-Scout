# Kraken Scout - scanner keepalive (Nov 10)
#
# WHY THIS EXISTS: nothing supervised background_scanner.py.
# KrakenConsoleWatchdog heals the CONSOLE only, and it is gated on
# scanner.lock naming a live python -- so when the scanner died, nothing
# restarted it AND the console heal stopped too. The scout sat dead while
# the contest clock ran. This is the missing leg.
#
# CONTRACT:
#   - GATED on .console_watchdog.on (the stack's ON marker). No marker =
#     start nothing, so "Kraken - STOP" stays a stop instead of being
#     fought by a resurrection loop.
#   - "ALIVE" means a python process whose command line IS
#     background_scanner.py. The pid lock is evidence, never proof: a
#     recycled pid on some other exe fooled the old checks.
#   - RESPAWN goes through start_detached.ps1 -- the same hardened helper
#     the launcher uses (hidden window, no cmd, explicit cwd, utf-8 stdio,
#     log rotation, 5s early-death capture). -RetakeStalePid is safe here
#     because no live scanner was found first.
#   - THE ENTRY GATE IS ARMED BY DEFAULT: with no KNIFE_BLOCK env var and no
#     KNIFE_BLOCK.dial file the fresh scanner boots ARMED. This script never
#     writes that dial -- a keepalive must not silently change strategy.
#   - BACKOFF: if the last spawn is known to have failed within 120s, wait
#     for the next tick instead of hammering a scanner that cannot start
#     (bad code, dead exchange, etc.). Every attempt and outcome is one
#     line in logs\scanner_keepalive.log.
#
# Disable: delete the scheduled task "KrakenScannerKeepalive" (or the
# marker, which also stops the console heal).

$scout = "C:\Users\birds\workspace\kraken_scout"
$marker = Join-Path $scout ".console_watchdog.on"
$log = Join-Path $scout "logs\scanner_keepalive.log"
$localLog = Join-Path $scout "logs\local_alerts.log"
$notice = Join-Path $scout "scout_notices.jsonl"
$helper = Join-Path $scout "start_detached.ps1"
if (-not (Test-Path $helper)) { $helper = Join-Path $scout "scout\engine\start_detached.ps1" }

function Say([string]$m) {
    Add-Content -Path $log -Value ("{0} {1}" -f (Get-Date -Format s), $m) -ErrorAction SilentlyContinue
}

function Local-Alert([string]$text) {
    # Local computer only: local log, console notice, and a short desktop popup.
    # Never calls ntfy or any phone push.
    $now = Get-Date
    try {
        Add-Content -Path $localLog -Value ("{0} Scout Scanner Down: {1}" -f $now.ToString("s"), $text) -ErrorAction SilentlyContinue
        $row = @{ ts = $now.ToString("o"); kind = "WATCHDOG"; text = ("Scout Scanner Down: " + $text) } | ConvertTo-Json -Compress
        Add-Content -Path $notice -Value $row -Encoding UTF8 -ErrorAction SilentlyContinue
    } catch { }
    try {
        $ws = New-Object -ComObject WScript.Shell
        [void]$ws.Popup($text, 15, "Scout Scanner Down", 48)
    } catch { }
}

function Get-Scanner {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -and $_.CommandLine -match 'background_scanner\.py' -and $_.CommandLine -notmatch '\s-c\s' }
}

if (-not (Test-Path $marker)) { exit 0 }          # stack is OFF - stay out of it

# SINGLE-INSTANCE GUARD (Nov 10, the 16:25 double-spawn). Two ticks 1s apart
# both saw an empty process table and both spawned; the scanner's own pid lock
# refused the second, but a keepalive that races itself is still wrong -- the
# losing spawn burns a boot, rotates the logs and can land a real duplicate if
# the pid guard ever regresses. The mutex is held for the whole check+spawn.
$mutex = New-Object System.Threading.Mutex($false, "Global\KrakenScannerKeepalive")
$holds = $false
try { $holds = $mutex.WaitOne(0) } catch { $holds = $false }
if (-not $holds) { Say "[keepalive] another instance is mid-check - skipping this tick"; exit 0 }

try {

$live = @(Get-Scanner)
if ($live.Count -gt 0) { exit 0 }                  # healthy - silent

# backoff: do not re-spawn within 120s of a failed attempt
$last = Get-Content $log -ErrorAction SilentlyContinue | Select-Object -Last 1
if ("$last" -match 'SPAWN FAILED|EARLY DEATH') {
    $ts = "$last".Substring(0, [Math]::Min(19, "$last".Length))
    try {
        $when = [datetime]::ParseExact($ts, "yyyy-MM-ddTHH:mm:ss", $null)
        if (((Get-Date) - $when).TotalSeconds -lt 120) {
            Say "[keepalive] last spawn failed $([int]((Get-Date) - $when).TotalSeconds)s ago - backing off"
            exit 0
        }
    } catch { }
}

Say "[keepalive] no live background_scanner - respawning via start_detached.ps1"
Local-Alert "Scanner process was missing; keepalive is restarting it now."
& $helper -Component background_scanner -LogStem scanner -Base $scout -RetakeStalePid | Out-Null
Start-Sleep -Seconds 8

$now = @(Get-Scanner)
if ($now.Count -gt 0) {
    $pids = ($now | ForEach-Object { $_.ProcessId }) -join ','
    Say "[keepalive] scanner back (pid $pids)"
} else {
    $err = Join-Path $scout "logs\scanner_stderr.log"
    $tail = ""
    if (Test-Path $err) { $tail = (Get-Content $err -Tail 1 -ErrorAction SilentlyContinue) }
    Say "[keepalive] SPAWN FAILED - last stderr: $tail"
    Local-Alert "Scanner restart FAILED. Last stderr: $tail"
    exit 1
}

} finally {
    if ($holds) { try { $mutex.ReleaseMutex() } catch { } }
}
