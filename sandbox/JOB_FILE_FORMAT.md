# Scout sweep job file format

Use one JSON job file to give the same sweep work to this computer and to
other computers. A worker on any computer needs the sandbox copy of the files
and Python. It does not need a rebuilt worker or a machine-specific path.

## File

Name: `sweep_job.json` (stored in the sandbox).

```json
{
  "format": "scout_sweep_job_v1",
  "job_id": "grid_20261215_133000",
  "created_at": "2026-12-15T13:30:00+00:00",
  "tape": {
    "bars": "race_bars.npz",
    "coin_timing": "racer_coin_timing.json",
    "days": 123,
    "sha256": ""
  },
  "out_dir": "sweep_out",
  "claim_dir": "sweep_claims",
  "merge": {
    "race_grid": "race_grid_results.jsonl",
    "race_push": "race_push_results.jsonl",
    "race_hot_coin": "hot_coin_results.jsonl",
    "race_cherry_picker": "cherry_picker_results.jsonl",
    "race_cherry_picker_v2": "cherry_picker_v2_results.jsonl"
  },
  "shards": [
    {"shard": 0, "runner": "race_grid", "seed": 15, "offset": 532, "rows": 14},
    {"shard": 1, "runner": "race_grid", "seed": 15, "offset": 546, "rows": 14},
    {"shard": 2, "runner": "race_push", "seed": 0, "offset": 98, "rows": 7}
  ]
}
```

### Fields

- `format`: must be `scout_sweep_job_v1`.
- `job_id`: short unique name for this job. It is part of result and claim file names.
- `created_at`: ISO UTC time.
- `tape`: filenames relative to the job file folder. `sha256` is optional.
- `out_dir`: folder for per-shard result files, relative to the job file folder.
- `claim_dir`: folder for atomic claim files, relative to the job file folder.
- `merge`: optional map from runner name to the main file where finished shard rows are appended.
- `shards`: list of shard numbers and their work numbers.
  - `shard`: unique integer number inside this job.
  - `runner`: `race_grid`, `race_push`, `race_split_tune`, `race_contest`, `race_hot_coin`, `race_cherry_picker`, or `race_cherry_picker_v2`.
  - `seed`: integer passed to the runner.
  - `offset`: starting row or batch number passed to the runner.
  - `rows`: number of strategy rows for this shard.
  - `mode`: only for `race_split_tune` (`cycle` or `broad`).

## Use on any computer

From the sandbox folder:

```text
python sweep_worker.py --job-file sweep_job.json --list
python sweep_worker.py --job-file sweep_job.json --claim --runner race_grid
python sweep_worker.py --job-file sweep_job.json --shard 3 --workers 14
```

- `--list` shows every shard and whether it is free, running, or done.
- `--claim` takes the first free shard for that runner, writes a claim file with
  an atomic exclusive create, runs it, then marks it done. Two computers that
  share the folder cannot take the same shard.
- `--shard N` runs one named shard number from the job file. Use this when each
  computer gets a fixed shard list and the folders are not shared.
- `--workers N` sets the local worker count; the default is 14.
- `--worker-id NAME` records which computer did the shard.
- `--dry-run` prints the command and writes nothing.

Each shard writes its own result file:

```text
sweep_out/<job_id>__shard_<shard>__<runner>.jsonl
```

When `merge` names a main file, a successful shard appends its rows to that
file under a small lock file, so separate shard files do not overwrite each
other. On a computer without a shared folder, copy the shard result file back
to the main computer and append it there.

## Shard numbers by runner

- `race_grid`: `offset` is the strategy-row offset; `rows` is the number of
  strategy rows in this shard; `seed` is the row sampling seed.
- `race_push`: `offset` is the strategy-row offset; `rows` is the number of
  push rows in this shard; `seed` is accepted but not used by `race_push.py`.
- `race_split_tune`: `offset` is ignored; `rows` is not used; `mode` is passed
  to the split tuner.
- `race_contest`: one whole contest job. It needs `tier` and `starts` (a list
  of start days). It can also have `window_days` (0 means run each start to the
  end of the tape), `coin_rule` (`learned_leader`, `recent_leader`, `random`,
  or `all_coins`), `mode`, `recent_days`, and `seed`. It does not use `offset`
  or `rows`.

### Hot-coin shard example

The `race_hot_coin` runner scores one hot-coin filter version on the strict
unseen back tape (2026-01-01..2026-08-12, 224 start days) across all four
tiers in one shard. The shard carries an explicit `cmd` that runs
`race_hot_coin.py --spec <spec> --out <out>`. The spec holds the frozen
base setting, the frozen coin timing, and one `filter`:

```json
{"mode": "move", "minutes": 30, "min_move": 0.0, "strict": true}
{"mode": "topk", "minutes": 30, "top_k": 3}
{"mode": "spike", "minutes": 5, "min_move": 0.02}
{"mode": "winrec", "closed_n": 10, "min_closed": 3, "min_win_rate": 0.5}
{"mode": "all"}
```

The result is `sweep_out/<job_id>__shard_<shard>__race_hot_coin.json` and,
when `merge` has `"race_hot_coin": "hot_coin_results.jsonl"`, a single
compact line is appended to that file. It never changes live settings.

### Cherry-picker shard example

The `race_cherry_picker` runner scores one learning cherry-picker version on
the strict unseen back tape (2026-01-01..2026-08-12, 224 start days) across
all four tiers in one shard. The spec holds the frozen base setting, frozen
coin timing, `strategy` (`baseline_all`, `cherry_learn_move`,
`cherry_breakout_30`, `cherry_breakout_60`, or `breakout_hold`), and
`exit_set` (`normal`, `small`, or `higher_high_hold`). The runtime is
`race_cherry_picker.py --spec <spec> --out <out>`; the result is
`sweep_out/<job_id>__shard_<shard>__race_cherry_picker.json` and, when
`merge` has `"race_cherry_picker": "cherry_picker_results.jsonl"`, one
compact JSON line is appended there. It never changes live settings.

### Cherry-picker v2 shard example

The `race_cherry_picker_v2` runner separates pick labels from exit labels,
reports the four pick/exit buckets, learns daily from RR and pick-wrong trades,
tunes exits from only pick-right/exit-wrong trades, and audits the $100 bot
order size with the bot's $100 minimum ticket and Kraken minimum order amounts.
Its merge file is `cherry_picker_v2_results.jsonl`.  Cherry-picker merge writes
replace a row with the same version instead of doubling rows on rerun.

### Contest shard example

```json
{
  "shard": 16,
  "runner": "race_contest",
  "tier": "1k",
  "starts": [62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75,
             76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91],
  "window_days": 0,
  "coin_rule": "learned_leader",
  "mode": "leader",
  "seed": 20261215
}
```

A contest shard writes one JSON result:

```text
sweep_out/<job_id>__shard_<shard>__race_contest.json
```

It also writes a claim file and a log:

```text
sweep_claims/<job_id>__shard_<shard>.json
sweep_out/logs/<job_id>__shard_<shard>.log
```

The result format is `scout_contest_result_v1`. The main fields are
`tier`, `starts`, `full_leader`, `recent_leader`, and `results`. Each result
has `aggregate` and `per_start`. The aggregate has `paths`, `wins`, `losses`,
`floor_hits`, `win_rate` (closed trades), `path_win_rate`, and
`days_per_win_mean`.

When `merge` has `"race_contest": "contest_results.jsonl"`, a successful
worker appends one compact JSON line to that file. Overwatch runs
`contest_score.py`, which reads `contest_results.jsonl` and writes
`contest_score.json`. A row passes the 75% bar only when it has at least one
winning path and its closed-trade win rate is above 0.75.

## Adding computers

1. Copy the sandbox and the current `sweep_job.json` to the new computer.
2. Run `python sweep_worker.py --job-file sweep_job.json --list`.
3. Use `--claim` on a shared folder, or give each computer a different
   `--shard N` from the list.
4. Copy back `sweep_out` result files if the folder is not shared.

No worker code changes are needed when a computer joins.

### Exact folder and files

Use this folder on each computer:

```text
C:\Users\birds\OneDrive\Documents\WindowsPowerShell\sandbox
```

It must contain these files:

- `sweep_worker.py`
- `sweep_job.json`
- `race_unseen_offsets.py`
- `race_split.py`, `race_grid.py`, `race_grid_core.py`, `racer_learn.py`
- `race_bars.npz` (the price tape)
- `racer_coin_timing.json`
- `racer_config.json` (the setting snapshot)

Python must have `numpy` and `pandas`. The worker uses paths relative to the
job file, so the folder can be moved as one unit.

### Commands for the two computers

On CC-102425-04:

```text
cd C:\Users\birds\OneDrive\Documents\WindowsPowerShell\sandbox
python sweep_worker.py --job-file sweep_job.json --list
python sweep_worker.py --job-file sweep_job.json --claim --runner race_contest --workers 8 --worker-id CC-102425-04
```

On Rambo:

```text
cd C:\Users\birds\OneDrive\Documents\WindowsPowerShell\sandbox
python sweep_worker.py --job-file sweep_job.json --list
python sweep_worker.py --job-file sweep_job.json --claim --runner race_contest --workers 8 --worker-id Rambo
```

If the folder is not shared, use a fixed shard instead of `--claim`:

```text
python sweep_worker.py --job-file sweep_job.json --shard 16 --workers 8 --worker-id CC-102425-04
```

Then copy `sweep_out` and `sweep_claims` back to the main computer.
