# Overwatch search — read-only report

Date: 14 December 2026.
Scope: this computer (worker-b, one disk, `C:`). I changed nothing. I stopped nothing. I wrote only this file.
Times are local. Sizes are bytes unless marked MB or GB.
"Scout" means the Kraken Scout program. "Overwatch" means the files with that name.

## Short answer

Overwatch is real. It is not a separate program and it is not a service.
It is four Python modules inside Kraken Scout. They write two state files in the Scout folder.
It does collect data and it does re-tune Scout.

But it is not weekly. It re-tunes after every closed trade and once per day for the tide dial.
The only "week" in the code is the contest deadline: start plus 7 days, and the +12% weekly goal.
That is a measuring line, not a timer that fires a job.

I found no weekly job for Scout: no Task Scheduler entry, no cron-like script, no seven-day loop.
I found one weekly Task Scheduler entry on this machine. It belongs to the Monero pool, not to Scout.

## 1. What carries these names

### 1a. Overwatch — the live Scout folder
`<SCOUT_REPO>` (the live folder, last write 13 Dec 17:46)

| File | Date | Size | What it is |
|---|---|---|---|
| `overwatch_optimizer.py` | 11 Dec 07:06 | 38,123 | The working Overwatch. Pace, goal bias, size multiplier, weekly projection. Renamed from `overwatch_governor.py` on 11 Dec. |
| `overwatch_learner.py` | 12 Nov 13:26 | 11,772 | Per-context win/loss record. Sets probation and entry bars. |
| `overwatch_timing.py` | 20 Nov 04:34 | 11,800 | Timing study and the armed/not-armed flag. |
| `overwatch_governor.py` | 11 Dec 07:01 | 472 | Compatibility shim only. It imports the optimizer. Holds no logic. |
| `overwatch_state.json` | 13 Dec 17:22 | 18,878 | Live dial values and the list of past adjustments with their verdicts. |
| `overwatch_learning.json` | 13 Dec 17:22 | 8,815 | Live per-context stats: n, mean, win rate, net, mistakes. |
| `overwatch_arming_gate.json` | 20 Nov 04:34 | 5,592 | The gate file that `arming_gate.py` reads. |
| `overwatch_arming_gate.lock` | 20 Nov 04:34 | 66 | Lock file for the same gate. |
| `test_overwatch_timing.py` | 20 Nov 04:34 | 8,562 | Test. |
| `test_overwatch_today.py` | 11 Dec 06:59 | 4,532 | Test. |
| `__pycache__\overwatch_*.pyc` | 14 Nov – 11 Dec | 41,235 / 18,132 / 49,263 / 14,725 | Compiled copies. |

Where it is hooked in: `background_scanner.py` calls `overwatch_optimizer.refresh()` at line 8924, right after each closed trade is written. It reads `goal_bias_pct()` at line 2786 and `confidence_bias_points()` at line 11854. The console reads it at `app.py` 7191 and 10702.

### 1b. Overwatch — the older copy under the project folder
`<WORKSPACE>\kraken_scout` (11 MB, 266 entries, last write 24 Nov 17:21)

This is the Workshop-era snapshot of Scout. It is **not** tracked by the git repo in that folder (`git ls-files kraken_scout` returns 0).

| File | Date | Size |
|---|---|---|
| `overwatch_governor.py` (the full governor, before the 11 Dec rename) | 12 Nov 17:42 | 32,152 |
| `overwatch_learner.py` | 12 Nov 13:26 | 11,772 |
| `test_overwatch_today.py` | 12 Nov 17:30 | 4,531 |
| `..\tests\test_overwatch_governor.py` | 12 Nov 10:30 | 4,493 |
| `..\tests\test_overwatch_learner.py` | 12 Nov 13:26 | 3,394 |

### 1c. Overwatch — other copies
- `<HOME>\Workspace\kraken_scout_base` (965 MB, last write 13 Dec): governor 32,152, learner, timing, gate JSON, state JSON (18 Nov). Older branch snapshot.
- `<HOME>\Workspace\kraken_scout_head` (23 MB, 18 Nov): timing, gate JSON, test. No governor.
- `__pycache__` copies in each folder.

### 1d. Collector, scheduler, retune, calibration, heartbeat, cron
| Path | Date | Size / type | What it looks like |
|---|---|---|---|
| `kraken_scout\collect_1m.py` | 11 Dec 11:33 | 5,794 | Keeps Kraken 1-minute bars in `ohlcv_cache.db`, `--loop` every 2 minutes. **It is running now (pid 4688).** |
| `kraken_scout\collect_new_coins.py` | — | — | 1-minute bars for BTC, ETH, ZEC. **Running now (pid 21656).** |
| `kraken_scout\scratch\freeze_collector.py` | 11 Dec 11:14 | 424 | Suspends a process on purpose so its heartbeat goes stale. Test tool. |
| `kraken_scout\scratch\restart_collector.ps1` | 11 Dec 11:27 | 691 | Kills and restarts `collect_1m.py --loop`. |
| `kraken_scout\tide_retune_state.json` | 13 Dec 06:23 | 44 | Today's released pairs: `ATOM/USD`. |
| `kraken_scout\tide_retune_history.jsonl` | 13 Dec 06:23 | 3,154 | One line per day: 11 Dec POL, 12 Dec ETH, 13 Dec ATOM. |
| `kraken_scout\tier_calibration.py` | 13 Dec 16:50 | 11,647 | Calibration script. |
| `kraken_scout\calibrations\` | 13 Dec 15:45 | folder, empty | Output folder. |
| `kraken_scout\diag_calibrate.py`, `diag_tideretune.py` (also in `scout_main`) | 11 Dec 09:36 | 5,378 / 7,010 | Diagnostics. |
| `kraken_scout\weekly_projection.py` + `.json` | Dec | 12 KB script | Read-only +12% weekly projection. Runs when called. |
| `kraken_scout\weekly_plan.py`, `weekly_edge.py` (project folder) | Nov | — | Weekly plan and edge review scripts. Run by hand. |
| `_tidebarweekly_history.jsonl` | 20 Nov | 1,978 | Weekly tide dial history. |
| `kraken_scout\reminders\register_tide_reminder.ps1` | 20 Nov | 1,148 | Registers a one-shot toast for 7 Sep. It deletes itself after firing. Not in the task list now. |
| `AppData\Local\Temp\workshop_*` | 12 Jul – 10 Sep | 145 folders, mostly 0 bytes | Workshop session temp folders. |
| `AppData\Local\Temp\g_calibrated\` | 13 Dec 10:14 | folder, 6 files, ~1 MB | Result files `G_invert_300*`, `G_require_150*`, `G_require_300*`. Calibration runs. |
| `Workspace\kraken_xrp_trading_bot\bot_heartbeat.txt` | 13 Dec 17:17 | 77 | Heartbeat of the XRP bot. |
| `kraken_scout\watchdog_jobs.py` | — | — | Watchdog loop. **Running now (pid 26980).** |

Nothing else on the disk carries the name "Overwatch". I searched the whole `C:` disk by name. There is no Blizzard game folder and no separate Overwatch program.

## 2. What is in the live Scout folder but not in the git repo

`<SCOUT_REPO>` is a git repo on its own. Last commit `13ff615` on 11 Dec 09:22.
Tracked files: 929. Modified: 46. Deleted: 2. **Untracked: 1,894. Ignored: 616.**

Untracked by kind: 555 `.txt`, 449 `.py`, 349 `.json`, 37 `.jsonl`, 23 `.md`, 17 `.ps1`.

The largest loose files (none is in git):

| File | Date | Size | What it looks like |
|---|---|---|---|
| `_archive.tar` | 8 Oct | 380,753,920 (364 MB) | Full snapshot of the repo, 10,101 entries. Contains `_archive`'s own copy of the code. |
| `edge_forward_watch.log` | 24 Nov | 192,421,574 | Run log of the forward edge study. |
| `ohlcv_cache.db` | 13 Dec | 130,387,968 | Price database. See part 4. |
| `scratch\kraken_5m_long_183d.json` | 13 Nov | 107,159,477 | 183 days of 5-minute bars, 30 coins. |
| `scratch\kraken_5m_long_183d_aligned.json` | 13 Nov | 106,061,191 | Same series, time-aligned. |
| `scratch\_books_broad_1k.json` | 19 Nov | 67,656,880 | Book-depth samples. |
| `popup_suppressions.archive.jsonl` | 13 Dec | 27,625,925 | Why popups were held back. |
| `scratch\kraken_5m_long.json` | 12 Nov | 24,461,926 | 5-minute series, shorter. |
| `scratch\kraken_5m_cover_2026-11-15.json` | 14 Nov | 21,047,094 | Coverage check. |
| `scout_local.db` | 13 Dec | 17,404,000 | Scout's own database. See part 4. |
| `artifacts\evidence\rotations\...\ohlcv_cache.db` | 28 Sep | 15,798,272 | Frozen price DB from one rotation. |
| `signals.db` | 13 Dec | 9,371,648 | Signal rows. |
| `signals_before_capital_skip_20261211.db` | 11 Dec | 9,011,200 | Backup of the same, before a change. |
| `backups\` | Nov | 34 MB, many files | Code snapshots taken before edits, e.g. `background_scanner_before_headroom_20261118_143000.py`. |

Other loose things: `scanner.log`, `scanner.log.2026-12-11`, `scanner.log.2026-12-12`, `logs\scanner_std*.log`, about 40 `restart_*_2026-11-12.log`, `pytest_*.log`, state JSONs (`contest_account.json`, `console_state.json`, `overwatch_state.json`, `tide_retune_state.json`, `arming_gate` files), `push_topic.txt`, `push_results.jsonl`, `popups.jsonl` (9.2 MB), `contest_trades.jsonl` (7.6 MB), `contest_gate_log.jsonl` (9.1 MB), `audit_log.jsonl` (5.9 MB), `_*_monthly.jsonl` study outputs, `.dial` files, `.pid`/`.lock` files, and a nested folder `<SCOUT_REPO>` (10 Oct, holds a `logs` folder).

## 3. Is there a weekly job?

**No weekly job exists for Scout.** I found none in Task Scheduler and none in the files.

Every non-Microsoft task in Task Scheduler on this machine:

| Task | Schedule | Runs |
|---|---|---|
| `\KrakenConsoleWatchdog` | every 1 minute | `kraken_scout\reminders\console_watchdog_launch.vbs` |
| `\KrakenExtensionTripwire` | every 1 minute | `...\extension_tripwire_launch.vbs` |
| `\KrakenScannerKeepalive` | every 1 minute | `...\scanner_keepalive_launch.vbs` |
| `\KrakenGuardPartsWatch` | daily 20:30 | `...\guard_parts_watch_launch.vbs` |
| `\CodebuffWeeklyOrphanReport` | **weekly, Sunday 05:15** | `powershell ... <MONERO_REPO>\tools\run_sweep_report_task.ps1` |

The one weekly task writes a Monero pool sweep report. It does not touch Scout.

The other weekly scripts on disk (`run_sweep_report.cmd` and `run_sweep_report_task.ps1`) are copies of that pool job in `monero_project`, `scout_main`, `xmrjackpot_export`, `_fresh_fleet`, `_kr_seam_pr`, `_postmerge_fleet`, `_pr_mutant`. None of them collects or re-tunes Scout.

A one-shot task named `KrakenTideDataReminder` was registered by `reminders\register_tide_reminder.ps1` for 7 Sep 2026. That script deletes its own task after it fires. The task is not in the list now.

### What Overwatch actually does instead of a weekly run
- After every closed trade, `background_scanner.py` line 8924 calls `overwatch_optimizer.refresh()`. That rewrites `overwatch_state.json` and `overwatch_learning.json`. Both files were last written 13 Dec 17:22, so it is alive.
- On a 3-loss streak it moves two dials by one micro-step: entry confidence and take goal. The state file records each step with a verdict such as `"7 closes after it made $+0.12 — the change stands"`.
- The tide dial releases one pair per day (`tide_retune_history.jsonl`: 11, 12, 13 Dec). That is daily, not weekly.
- The 7-day figure in the code is the contest deadline (`start + timedelta(days=7)`) and the +12% weekly goal. `weekly_projection.py` reads it and writes a report when someone runs it.

## 4. Data files outside the repo that hold market history or trades

| File | Date | Size | Coverage |
|---|---|---|---|
| `Workspace\kraken_scout\scratch\kraken_5m_long_183d.json` (+ `_aligned`) | 13 Nov | 107 MB + 106 MB | **5-minute bars, 30 coins, 2026-05-14 15:45 to 2026-11-13 15:45.** Widest price history on disk. |
| `Workspace\kraken_scout\ohlcv_cache.db` → `ohlcv` | 13 Dec | 130 MB | **1-hour bars, 207 pairs, 2026-09-20 23:00 to 2026-12-13 23:00.** Every month present. |
| same DB → `ohlcv1m` | 13 Dec | — | 1-minute bars, 43 pairs: September 3–30 and 11–14 Dec, live. **October and November are empty.** |
| `OneDrive\Documents\WindowsPowerShell\sandbox\sandbox.db` | 13 Dec | 26,165,248 | New backfill: 1-minute bars for 13 coins from 2026-08-13, growing. Also 243,259 depth-hours (Sep 20 – Dec 14). Cursor live at 14 Dec 00:47. |
| `sandbox\rotation.csv` | 13 Dec | 516,851 | Daily per-pair liquidity from 2026-09-21. |
| `sandbox\depth_monthly.csv`, `depth_summary.json` | 13 Dec | 28 KB / 70 KB | Monthly turnover table. |
| `Workspace\Kraken-Challenge-Scout-Bot-Referral-Jackpot\tests\_shadow\ohlcv_cache.db` | 13 Oct | 22,061,056 | 1-hour bars, 168 pairs, **2026-07-23 to 2026-10-13**. |
| `Workspace\kraken_scout_base\ohlcv_cache.db` | 17 Nov | 25,899,008 | 1-hour bars, 199 pairs, 2026-08-26 to 2026-11-18. |
| `Workspace\kraken_scout\signals.db` | 13 Dec | 9.4 MB | 19,131 signals, 2026-08-18 to 2026-12-13, plus 96 daily balances. |
| `Workspace\kraken_scout\scout_local.db` | 13 Dec | 17.4 MB | 52,633 tournament winners, 2026-10-31 to 2026-12-13. Trades table empty. |
| `Workspace\kraken_scout\contest_trades.jsonl` | 13 Dec | 7.6 MB | 3,687 round trips, 2026-09-03 to 2026-12-13. The only trade record that spans all months. |
| `Workspace\kraken_scout\_archive.tar` | 8 Oct | 364 MB | Repo snapshot; holds whatever price files existed on 8 Oct. |
| `Workspace\kraken_scout\artifacts\evidence\rotations\rotation_2026-09-28-16-20\ohlcv_cache.db` | 28 Sep | 15.8 MB | Frozen copy of that day's prices. |

Warning: `sandbox\INVENTORY.md` and `REPORT.md` describe large print tapes (`orderflow_SOLUSD_history.jsonl` 478 MB, `orderflow_XBTUSD_deep_c0.jsonl` 287 MB, and a `scout\feeds` folder). **I could not find those files or that folder anywhere on this disk.** They may have been deleted or moved. Do not rely on that inventory for the print tapes.

## 5. Workshop-era files

| Path | Date | Size | What it is |
|---|---|---|---|
| `Workspace\kraken_scout\.workshop\context.md` | 8 Oct | 38,690 | Workshop's project note for Scout. Long prose history. |
| `Workspace\kraken_scout_base\.workshop\` | 31 Aug | folder | Same kind of note. |
| `AppData\Local\Workshop\workshop.db` (+ `-wal`, `-shm`) | 24 Oct | 129,892,352 | The Workshop app database. Holds its own history. |
| `AppData\Local\Workshop\checkpoints\` | Aug – Oct | 13 session folders + `registry.json` | Workshop checkpoint data. |
| `AppData\Local\Workshop\interpreter-venv\` | Jul | folder | Workshop's private Python. |
| `AppData\Local\Workshop\offline_auth_cache.json` | 2 Nov | 151 | **Login cache.** Not opened, not printed. |
| `AppData\Local\Workshop\.cookies` | 24 Oct | 2 | **Cookie store.** Not opened. |
| `AppData\Local\Workshop\mcp.json` | 21 Jul | 24 | MCP setting. |
| `Downloads\Workshop_1.0.74_x64_en-US.msi.zip` | 12 Jul | 109,039,772 | Workshop installer. |
| `AppData\Local\Temp\workshop_*` | 12 Jul – 10 Sep | 145 folders | Session temp folders, mostly empty. |
| `AppData\Local\Temp\Workshop-1.0.*-updater-*` | Aug – Sep | 6 folders | Updater temp folders. |
| `Edge User Data\...\IndexedDB\https_app.workshop.ai_*`, `https_workshop.ai_*` | 12–13 Jul | folders | Browser data for the Workshop web app. |
| `.freebuff\` (in the project folder) | 28 Oct | folder | Freebuff's own folder. Marks the move from Workshop to Freebuff. |
| `.workshop\` in `bugbounty-hunter`, `dydx_cosmos_futures_bot`, `kraken_xrp_trading_bot`, `monero_project`, `minecraft_amusement_park_crypto`, `project_finder` | Jul – Dec | folders | Workshop notes in other projects. |

Workshop last wrote on 24–26 Oct. Freebuff's folder dates from 28 Oct. That matches your story: Workshop first, Freebuff later.

### Key and secret files (names only — no contents read or printed)
- `Workspace\monero_project\pool\.keys\field_key` — 66 bytes, 26 Sep. The field key for the pool's encrypted columns.
- `Workspace\monero_project\monero\bitmonero\rpc_ssl.key` — 3,272 bytes. Wallet RPC key.
- `push_topic.txt` — 32 bytes, 17 Oct, in `kraken_scout`, `kraken_scout_base`, and the old `tests\_shadow` folder. This is the phone push topic.
- `Workspace\kraken_xrp_trading_bot\.streamlit\secrets.toml` (90 bytes) and `dydx_cosmos_futures_bot\.streamlit\secrets.toml` (14 bytes).
- `Workspace\bugbounty-hunter\.env` (61 bytes), `Workspace\minecraft_amusement_park_crypto\.env` (627 bytes).
- `AppData\Local\Workshop\offline_auth_cache.json` and `.cookies`, noted above.

## What I found

1. Overwatch is real and it is inside Scout: `overwatch_optimizer.py` plus a learner, a timing module and two live state files. It is running. Both state files changed at 17:22 today.
2. Its re-tune is continuous and daily, not weekly. It changes two dials after a close and releases one tide pair per day. The 7-day number in the code is the contest goal deadline.
3. There is no weekly Scout job anywhere: no Task Scheduler entry, no cron-like script, no seven-day loop, no job that writes a weekly Scout report. The only weekly task on the machine writes a Monero pool report on Sunday at 05:15.
4. There are seven Scout folders: the live one (2.0 GB), `kraken_scout_base` (965 MB), `kraken_scout_head` (23 MB), `scout_main` (18 MB), the Workshop-era copy in the project folder (11 MB), the old challenge-bot copy (111 MB), and a small August backup (732 KB). Plus `/tmp/kraken_scout` (one leftover folder) and one odd nested folder inside the live repo.
5. Price history is richer than the repo shows: 5-minute bars for 30 coins from 14 May to 13 Nov, hourly bars for 207 pairs from 20 Sep to 13 Dec, and a live 1-minute backfill that now reaches back to 13 Aug.

## What I could not find

- No weekly job for Scout. None at all.
- No separate Overwatch program, service, installer or scheduler entry. The name appears only in Scout Python files.
- The print tapes listed in `sandbox\INVENTORY.md` (`orderflow_*.jsonl`, a `scout\feeds` folder). They are not on this disk now.
- October and November at 1-minute resolution in `ohlcv_cache.db`. The live collector only keeps the recent days, so those months were never stored.
- No tool of mine read the whole disk file by file. The content search covered the user folders (Desktop, Documents, Downloads, OneDrive, Workspace, AppData). The name search covered the whole `C:` disk. A file whose contents say "overwatch" but whose name does not, and that sits outside the user folders, could still be missed.

## Is any of it worth using for weekly data collection?

Yes, three things, and one of them is already running.

1. **`collect_1m.py --loop` (in use now).** It keeps 1-minute bars with no gaps and no key. It is the right base for weekly collection. Its limit: Kraken serves only 720 one-minute bars per call, so it can never fill October or November. It only guards the future.
2. **`sandbox\backfill_1m.py` (in use now, pid 22012).** It rebuilds 1-minute bars from Kraken's trades endpoint back to 13 Aug. It is resumable and it validates against Kraken's own daily totals. This is the only thing that can recover the missing months. Let it finish before you build a weekly job on top of it.
3. **`weekly_projection.py`.** It is already the report shell for a weekly check. It is read-only and it writes one JSON. A weekly task that runs it, plus `check_density.py` from `sandbox\`, would give a real weekly data report.

The Overwatch learner is worth keeping, but not as a scheduler. It is a re-tuner, and it already runs on every close. Adding a weekly timer to it would fight the design.

What is not worth using: `_archive.tar` (a stale 364 MB copy), the `kraken_scout_head` and August backups (code only, no new data), and the two `restart_*.log` families (noise).
