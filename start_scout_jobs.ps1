# start_scout_jobs.ps1 - start the Scout jobs that should be running.
#
# The job list is ops/scout_jobs.json. The down alert (watchdog_jobs.py) reads
# the same file, so a boot start and an alert restart cannot disagree.
#
# The script checks the command line of every running python process. A job
# already running is left alone. A missing job is started in its own folder,
# with its own log, error log and pid file. A named mutex stops two copies of
# this script from starting the same job twice.
#
# Usage:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File start_scout_jobs.ps1 -DryRun
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File start_scout_jobs.ps1
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File start_scout_jobs.ps1 -Only books,collector
#
param(
    [switch]$DryRun,
    [string]$Config = "",
    [string[]]$Only = @()
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $Config) { $Config = Join-Path $Root "ops\scout_jobs.json" }

if (-not (Test-Path $Config)) {
    Write-Output "FAIL config not found: $Config"
    exit 1
}

$doc = Get-Content -Raw -Path $Config | ConvertFrom-Json
$mutex = New-Object System.Threading.Mutex($false, "Global\KrakenScoutStartJobs")
$have = $false
try {
    $have = $mutex.WaitOne(0)
} catch {
    $have = $false
}
if (-not $have) {
    Write-Output "SKIP another start_scout_jobs.ps1 is running"
    exit 0
}

$failed = 0
try {
    $procs = @(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "python.exe" })

    foreach ($name in $doc.jobs.PSObject.Properties.Name) {
        $job = $doc.jobs.$name
        if ($Only.Count -gt 0 -and $Only -notcontains $name) {
            Write-Output "SKIP $name (not selected)"
            continue
        }
        if (-not $job.enabled) {
            Write-Output "SKIP $name (enabled=false)"
            continue
        }

        $base = [IO.Path]::GetFileName($job.script)
        $pattern = '(^|[\\/\s"])' + [regex]::Escape($base) + '(\s|"|$)'
        $running = $procs | Where-Object { $_.CommandLine -and $_.CommandLine -match $pattern } |
                   Select-Object -First 1
        if ($running) {
            Write-Output "ALREADY RUNNING $name pid $($running.ProcessId)"
            continue
        }

        $argList = @($job.script)
        if ($job.args) { $argList += @($job.args) }
        $out = Join-Path $job.cwd $job.log
        $err = if ($job.err) { Join-Path $job.cwd $job.err } else { $out }

        if ($DryRun) {
            Write-Output "WOULD START $name | $($job.python) $($argList -join ' ') | cwd $($job.cwd)"
            continue
        }

        try {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $out) | Out-Null
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $err) | Out-Null
            $p = Start-Process -FilePath $job.python -ArgumentList $argList `
                -WorkingDirectory $job.cwd `
                -RedirectStandardOutput $out -RedirectStandardError $err `
                -WindowStyle Hidden -PassThru
            if (-not $p) { throw "Start-Process returned nothing" }
            if ($job.pid) {
                $p.Id | Out-File -Encoding ascii (Join-Path $job.cwd $job.pid)
            }
            $line = "$(Get-Date -Format s) STARTED $name pid $($p.Id)"
            Add-Content -Path (Join-Path $Root "logs\start_scout_jobs.log") -Value $line -ErrorAction SilentlyContinue
            Write-Output $line
        } catch {
            $failed = 1
            $line = "$(Get-Date -Format s) FAILED $name : $($_.Exception.Message)"
            Add-Content -Path (Join-Path $Root "logs\start_scout_jobs.log") -Value $line -ErrorAction SilentlyContinue
            Write-Output $line
        }
    }
} finally {
    if ($have) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}

exit $failed
