# Overwatch note — read before change (2026-12-15)

## What Overwatch does today (old code)

- `kraken_scout/overwatch_governor.py` is the old "Overwatch Governor". It reads the old contest paper account and old trade rows. It computes pace, ETA, daily GREEN/RED status, checkpoints, and a weekly roadmap. After a 3-loss streak it makes one small change to an entry-confidence bias and a goal bias. It says it never pauses, suspends, or reduces risk. It writes `overwatch_state.json` beside itself. The old scanner and old app read it.
- `kraken_scout/overwatch_learner.py` is "MISTAKE MEMORY". It groups old closed trades by context. A losing context goes on probation and gets a smaller size multiplier. A winning context earns full size back. It writes `overwatch_learning.json`.
- `sandbox/old_config_backup/live_configs/overwatch_arming_gate.json` is the old gate. It lists seven conditions that had to pass before `overwatch_timing.ARMED` could be true. When armed, it let the old contest controller refuse entries, scale size 0.25x to 2.0x, and latch a halt. This gate is an old scanner gate. It is not in the new simulator path. The old scanner is stopped and the live gate file was moved to the backup.

## What it was meant to do

Overwatch was meant to manage the Scout's big picture: watch the contest pace, keep the target and risk in view, record mistakes by context, tune small settings, and report the truth to the operator. It was not meant to be a second trading bot.

## What is broken or missing for the new Scout

1. Old Overwatch is tied to the old paper account and old scanner files. It does not run the four-tier race, the endless sweep, the push family, the funded test, or the racer learning.
2. Old Overwatch never owned the full control loop. New scripts (`scout_endless_loop.py`, `racer_learn.py`, and scheduled racer tasks) could all write `racer_config.json`. That gave two or more writers for one setting.
3. The old arming gate can block or resize old scanner trades, but it has no measured value for the new four-tier contest. It must stay out of the trading path until a test shows a gain.
4. The console home page did not show Overwatch actions. It showed the old endless-loop state instead.
5. The mistake-memory logic was not connected to the new per-coin timing memory (`racer_coin_timing.json`) and the new daily/weekly lessons.

## Fix made

- `overwatch_governor.py` is now the one controller. It runs the grid shards, push shards, shuffled control, promotion and demotion bar, daily and weekly learning, self-improve, funded test, per-coin timing memory, and console feed. It calls the existing scripts instead of replacing them.
- Only `overwatch_governor.py` writes `racer_config.json` and the live `kraken_scout/racer_config.json`. `racer_learn.py` takes a write callback from Overwatch and refuses to write the setting by itself.
- `scout_endless_loop.py` is retired as a loop. It refuses to run its own main loop or promote. Overwatch uses its read-only scoring helpers.
- The old arming gate stays archived and inactive in the trading path. Overwatch records gate status and value in its state and log. Rule gates such as `vol_confirm` remain part of the tested rule and show their pass numbers in the race.
- One controller log is `sandbox/overwatch.log`; one state file is `sandbox/overwatch_state.json`; one setting file is `sandbox/racer_config.json`. The promotion ledger remains `sandbox/promotions.jsonl`. The console at `http://127.0.0.1:8765/` reads and shows Overwatch state and actions.
