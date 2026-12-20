# extension_tripwire.ps1 - THE FIRST-ARM BELL (Sep 28).
#
# The exit-extension dial was armed (exit_extension.dial.json,
# EXIT_EXTENSION_ENABLED=1) and the operator wants a ping when the
# machinery FIRST sets a cut-class exit aside - the "EXIT EXTENSION:"
# line in logs\scanner_stderr.log. The dial file is read live every
# decision, so the arm needs no restart; this tripwire closes the
# loop: arm -> first real ride -> the operator hears about it once.
#
# CONTRACT:
#   - Fires ONCE, ever: the armed state marker IS the latch. After a
#     trip the task keeps running but exits immediately (3 lines of
#     IO, no growl, no cost).
#   - Windowless: registered through the house VBS idiom (the console
#     watchdog's launcher pattern - a direct powershell registration
#     flashes a window every minute on the desktop).
#   - ON THE RECORD: the trip appends to logs\extension_tripwire.log
#     BEFORE pinging, so the evidence survives even a dismissed
#     notification.
#   - Reads the LIVE log + .prev (rotation-safe: an arm that landed
#     just before a spawn's log rotation is still seen once).
#   - Fail-soft: any read error is a quiet no-op this pass; the next
#     minute's pass retries. Never throws, never writes but the two
#     state/log files it owns.
#
# Disarm entirely: delete .extension_tripwire.armed (the task exits
# on the missing marker), or delete the scheduled task itself.

$ErrorActionPreference = 'SilentlyContinue'

$scout  = 'C:\Users\birds\Workspace\kraken_scout'
$armed  = Join-Path $scout '.extension_tripwire.armed'
$log    = Join-Path $scout 'logs\extension_tripwire.log'
$live   = Join-Path $scout 'logs\scanner_stderr.log'
$prev   = Join-Path $scout 'logs\scanner_stderr.log.prev'

if (-not (Test-Path $armed)) { exit 0 }          # disarmed: silent no-op

# THE LATCH (pass 1 of the trip): a hit turns the armed marker into a
# tripped record and exits - every later pass sees a tripped* marker
# and stays quiet no matter how many more EXIT EXTENSION lines appear.
# (Drilled Sep 28: an exact '-eq tripped' latch NEVER latched, because
# the marker is written as 'tripped at <stamp>' - the prefix match is
# the latch.)
$state = (Get-Content $armed -TotalCount 1 -ErrorAction SilentlyContinue)
if ("$state".Trim() -like 'tripped*') { exit 0 }

$pattern = 'EXIT EXTENSION:'
$hit = $null
$why = $null
foreach ($f in @($live, $prev)) {
    if (-not (Test-Path $f)) { continue }
    foreach ($line in [System.IO.File]::ReadLines($f)) {
        if ($line -match 'EXIT EXTENSION:\s*(.+)$') {
            $hit = $line; $why = $Matches[1]; break
        }
    }
    if ($hit) { break }
}
if (-not $hit) { exit 0 }                        # not yet: the common case

# ── THE TRIP: record first, then ping ──────────────────────────────
$stamp = Get-Date -Format s
Add-Content -Path $log -Value "$stamp TRIPPED: $hit" -Encoding UTF8 -ErrorAction SilentlyContinue
Set-Content -Path $armed -Value "tripped at $stamp" -ErrorAction SilentlyContinue

# the summary reads like the log's: the pair and the extension's why
# (the em-dash the scanner logs with is fine — the match is dash-agnostic)
$msg = "Exit extension ARMED its first ride: $why"
Add-Content -Path $log -Value "$stamp $msg" -Encoding UTF8 -ErrorAction SilentlyContinue

# the operator ping: one Windows balloon. The log record above is already on disk.
try {
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $n = New-Object System.Windows.Forms.NotifyIcon
    $n.Icon = [System.Drawing.SystemIcons]::Information
    $n.BalloonTipTitle = 'Kraken Scout - EXIT EXTENSION ARMED'
    $n.BalloonTipText = $msg
    $n.Visible = $true
    $n.ShowBalloonTip(15000)
    Start-Sleep -Seconds 15
    $n.Dispose()
} catch { }
exit 0
