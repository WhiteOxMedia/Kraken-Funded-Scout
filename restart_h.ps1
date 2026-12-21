# restart_h.ps1 - start Book H by restarting the books runner, safely.
#
# 1. It refuses to restart while any book holds an open trade.
# 2. It finds the runner by its own command line (python paper_books.py --loop),
#    not by a remembered pid: a stale pid file would start a SECOND runner.
# 3. It starts one detached runner and says the pid.
#
# Use only when Anthony says so: this loads the code as it stands on disk,
# which is how a rule change (the 5% depth line) reaches live H.
$ErrorActionPreference = "Stop"
Set-Location "C:\Users\birds\Workspace\kraken_scout"
$py = "C:\Python314\python.exe"

$open = @()
foreach ($k in "A", "B", "C", "D", "E", "F", "H") {
    $p = "paper_$($k.ToLower())_state.json"
    if (Test-Path $p) {
        $s = Get-Content $p -Raw | ConvertFrom-Json
        if ($s.open) { $open += "$k=$($s.open.pair)" }
    }
}
if ($open.Count -gt 0) {
    Write-Output ("ABORT: a book holds an open trade: " + ($open -join ", "))
    exit 9
}
Write-Output "no book holds an open trade"

$runners = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -like "*paper_books.py*--loop*" }
if (-not $runners) {
    Write-Output "no runner is up - starting one"
} else {
    foreach ($r in $runners) {
        taskkill /F /PID $r.ProcessId | Out-Null
        Write-Output "stopped runner pid $($r.ProcessId)"
    }
    Start-Sleep -Seconds 3
}

$started = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
$p = Start-Process -FilePath $py -ArgumentList @("paper_books.py", "--loop") `
    -WorkingDirectory "C:\Users\birds\Workspace\kraken_scout" -WindowStyle Hidden `
    -RedirectStandardOutput "logs\paper_books.out" `
    -RedirectStandardError "logs\paper_books.err" -PassThru
Start-Sleep -Seconds 10
Write-Output "started at $started new pid $($p.Id) exited=$($p.HasExited)"
if ($p.HasExited) {
    Write-Output "exit code $($p.ExitCode)"
    Get-Content "logs\paper_books.err" -Tail 20
}
