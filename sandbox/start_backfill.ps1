$ErrorActionPreference = "Stop"
$root = "<WORKSPACE>"
$py = "<PYTHON_DIR>\python.exe"
$env:PYTHONUNBUFFERED = "1"
$out = Join-Path $root "sandbox\logs\backfill.out"
$err = Join-Path $root "sandbox\logs\backfill.err"
$p = Start-Process -FilePath $py -ArgumentList "sandbox\backfill_1m.py" `
    -WorkingDirectory $root -RedirectStandardOutput $out -RedirectStandardError $err `
    -WindowStyle Hidden -PassThru
$p.Id | Out-File -Encoding ascii (Join-Path $root "sandbox\logs\backfill.pid")
Write-Output "started pid $($p.Id)"
