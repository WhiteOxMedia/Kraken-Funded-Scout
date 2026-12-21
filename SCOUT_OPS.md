# Scout jobs: start after a reboot, alerts, self-check and backup

Written 2026-12-14. This note covers the jobs that keep the live Scout and the
sandbox alive. It does not change any book rule.

## The jobs

The price feed has two collectors: the 40-coin `collect_1m.py` and the
three-coin `collect_new_coins.py` (BTC, ETH, ZEC). Both run.

| Job | Folder | Script | Heartbeat |
|---|---|---|---|
| books | `C:\Users\birds\Workspace\kraken_scout` | `paper_books.py --loop` | `logs\paper_A.hb` |
| collector | `C:\Users\birds\Workspace\kraken_scout` | `collect_1m.py --loop` | `logs\collect_1m.hb` |
| new_coins | `C:\Users\birds\Workspace\kraken_scout` | `collect_new_coins.py --loop` | `logs\collect_new_coins.hb` |
| wick_paper | `C:\Users\birds\Workspace\kraken_scout` | `wick_paper.py --loop` | `logs\wick_paper.hb` |
| backfill | `C:\Users\birds\OneDrive\Documents\WindowsPowerShell` | `sandbox\backfill_1m.py` | `sandbox\logs\backfill.hb` |
| watchdog | `C:\Users\birds\Workspace\kraken_scout` | `watchdog_jobs.py --loop` | `logs\watchdog_jobs.hb` |

The job table is `ops\scout_jobs.json`. The start script and the watchdog read
the same table. Set `"enabled": false` on a job to keep it off.

## Start the jobs now

Open PowerShell and run:

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Users\birds\Workspace\kraken_scout\start_scout_jobs.ps1
```

Show what it would do, without starting anything:

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Users\birds\Workspace\kraken_scout\start_scout_jobs.ps1 -DryRun
```

The script checks the command line of every running python process. A job that
is already running is left alone. A missing job starts in its own folder, with
its own log, error log and pid file. A named mutex stops two copies of the
script from starting the same job twice.

## Make the start script permanent (one command)

Run this once, in an Administrator PowerShell window, as the user `birds`
(the `/RL HIGHEST` setting needs that):

```
schtasks /Create /TN "Kraken Scout - start jobs" /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Users\birds\Workspace\kraken_scout\start_scout_jobs.ps1" /SC ONLOGON /RL HIGHEST /F
```

This task runs at logon. The jobs need the user's session, because the Python
path, the Scout folder and the OneDrive sandbox belong to the user. It does not
run while the machine sits at the login screen.

To remove it:

```
schtasks /Delete /TN "Kraken Scout - start jobs" /F
```

## The down alert

`watchdog_jobs.py` checks every 60 seconds. A job is down when its heartbeat is
older than 120 seconds (the watchdog itself uses 180). A book is also down when
its newest bar is more than 5 minutes behind the clock.

- One line when a job goes down: `Scout Down: <job>`.
- One line when it comes back: `Scout Back: <job>`.
- No repeat while the state does not change.
- A down job is restarted at once, then at most once every 5 minutes.

Run one check without restarting or pushing:

```
C:\Python314\python.exe C:\Users\birds\Workspace\kraken_scout\watchdog_jobs.py --once --dry-run
```

The old `Scout Down` alert watched `collect_1m.py` and the books only. It did
not watch `collect_new_coins.py` or the backfill. The new alert watches all of
them, and it sends the `Scout Back` line.

## The nightly self-check

```
C:\Python314\python.exe C:\Users\birds\Workspace\kraken_scout\nightly_selfcheck.py
```

It writes `logs\nightly_selfcheck.txt`. The first line is `PASS` or `FAIL`.
It checks the books' state and heartbeats, the runner's error log, the four
databases, open trades against their clocks, free disk, and the collector's gap
for the last day. A FAIL sends one `Scout Down` line. A PASS after a FAIL sends
one `Scout Back` line.

If the error log is not empty, put one line in `ops\err_notes.txt`:

```
some text from the error | why it is safe to ignore
```

Register it for 03:10 each day:

```
schtasks /Create /TN "Kraken Scout - nightly self-check" /TR "C:\Python314\python.exe C:\Users\birds\Workspace\kraken_scout\nightly_selfcheck.py" /SC DAILY /ST 03:10 /RL HIGHEST /F
```

## The daily backup

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Users\birds\Workspace\kraken_scout\backup_scout.ps1
```

The zip goes to `C:\Users\birds\Workspace\kraken_scout\backups\daily\` and is
named `scout_backup_YYYY-MM-DD.zip` (UTC date). The last 7 are kept.

The zip holds the paper book state files, the runner and alert configs, the
calibration blocks, the sandbox cursor (as JSON) and the sandbox reports. The
big databases are **not** copied; `sandbox\db_sizes.txt` inside the zip records
their sizes. Each run extracts the zip to a temp folder and compares three
files, so a backup that cannot be restored says `RESTORE FAIL`.

The zip also holds `push_topic.txt`, so the phone alerts can be restored. Keep
the zip local.

Register it for 03:30 each day:

```
schtasks /Create /TN "Kraken Scout - daily backup" /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\Users\birds\Workspace\kraken_scout\backup_scout.ps1" /SC DAILY /ST 03:30 /RL HIGHEST /F
```

## If a job will not start

1. Read its `err` file in the table (`logs\paper_books.err`,
   `logs\collect_new_coins.err`, `sandbox\logs\backfill.err`).
2. Check its pid file. A stale pid file does not stop the start script; the
   script checks the command line, not the pid.
3. Run the start script with `-Only <job>` and `-DryRun` to see the exact
   command and folder.
