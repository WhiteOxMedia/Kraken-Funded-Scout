Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
  Where-Object { $_.CommandLine -like '*printcollect*' } |
  Select-Object ProcessId, CreationDate, CommandLine | Format-List
Write-Output "--- backfill heartbeat ---"
if (Test-Path 'sandbox\logs\backfill.hb') {
  $f = Get-Item 'sandbox\logs\backfill.hb'
  Write-Output ("hb age minutes: " + [math]::Round(((Get-Date) - $f.LastWriteTime).TotalMinutes, 1))
} else { Write-Output "no heartbeat file" }
