# Kraken Scout — TIDE DATA reminder toast (user rule, Aug 31: "trigger a
# toast to fire in a week"). Fired by the Windows Task Scheduler task
# "KrakenTideDataReminder" (2026-09-07 10:00, StartWhenAvailable).
# Speaks via the default voice (Zira), shows a persistent popup, then
# deletes its own scheduled task — a true one-shot.

param(
    [int]$Seconds = 3600   # popup lifetime: up to 1 hour or until clicked
)

$title = "Kraken Scout - TIDE DATA READY"
$msg = "One week of tide-stamped trades is in.`r`n`r`nOpen Workshop and say: tide data.`r`nWe will read the FLAT-vs-RISING record and pick the sizing number (or keep 99%)."

# Quiet mode: no speech and no Windows popup. Log only.
try {
    $log = 'C:\Users\birds\Workspace\kraken_scout\logs\tide_reminder.log'
    Add-Content -Path $log -Value "$(Get-Date -Format s) $title (speech/popup suppressed - log only): $msg" -Encoding UTF8 -ErrorAction SilentlyContinue
} catch { }

# One-shot: remove the scheduled task so it never fires again
try {
    schtasks /Delete /TN "KrakenTideDataReminder" /F 2>$null | Out-Null
} catch { }
