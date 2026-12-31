# Work order — 2026-12-31: Hold-winner arm, true twin at 1k

Do not run this on Rainforest while it is low on RAM. Run it on **Rocky**
first (same host as the repaired 1k baseline row), or **Rambo** if Rocky is
busy. Paper only. No live order, no live state write, no phone push, no live
rule change. Do not merge PR #33 or PR #34.

## Branch and files

- Repo branch: `feat/true-twin-learning-20261231` (PR #34, the true-twin
  learners branch). Pull the latest commit.
- Main twin: `paper_twin_2026_12_29.py` — now has exit mode `H`.
- Runner: `run_hold_winner_arm_2026_12_31.py`.
- Tape part 1: `twin_hold_winner_tape_2026_12_31.py`,
  `HOLD_WINNER_TAPE_REPORT_2026_12_31.md`, `hold_winner_tape_20261231.json`.
- Missing-bar repair: zero-OHLC bars are treated as missing (ported from
  `3864b14`) so the twin does not create fake $0 floor exits.

## What the arm does

Same 966 starts and same 1k rules as the baseline row: 138 starts per path,
paths `0,1,2,3,4,5,6`, tier `1k`, cushion 0.4, max mult 8, normal live
entries (push, racer, champion), sizing and guards.

Only the exit rule changes (`--exit-mode H`):

- Long only; bearish setup is sell / no-entry only.
- No stop loss that sells at a loss. No hold clock. No trend sell.
- Close on the first bar close strictly above `entry x 1.004` (entry plus
  the 0.40% round-trip cost); fill at that bar close.
- Contest death line still ends the attempt: equity at or below $970
  (-3% of $1,000 principal). This is the only loss exit.
- Live cost table, learner chain and all other rules stay as live.

## Run

From the repo root on Rocky (or Rambo if Rocky is busy):

```bash
TWIN_WORKERS=12 python run_hold_winner_arm_2026_12_31.py
```

Output goes to the shared sandbox folder:

`C:/Users/birds/Workspace/scout_sandbox/hold_winner_runs/`

- `hold_winner_1k.json` — hold arm result.
- `hold_winner_1k.log` — run log.
- `HOLD_WINNER_1K_REPORT.md` — baseline row beside hold row, plus exit
  counts.
- Optional `baseline_live_1k.json` if run with `--with-baseline`.

Override the output folder with `HOLD_OUT_DIR` or `--out-dir`. Override the
worker count with `TWIN_WORKERS` or `--workers`. Override the paths with
`--paths` only if needed; default is `0,1,2,3,4,5,6`.

Do not set `TWIN_NO_BOOT`; keep the normal bootstrap stage.

The baseline row printed beside the hold arm is the user-supplied Rocky
context (181 passes of 966, 18.74%, median 51.08 days, 24,271 trades,
+$0.267/trade, +$6,480.32) unless a measured `baseline_live_1k.json` exists
in the same folder. It is marked as supplied context, never as measured on
Rainforest. Run `--with-baseline` if a fresh same-host baseline row is
wanted; otherwise only the hold arm needs to run.

Run one job at a time per worker. Remove leftover `twin_caches_*` temp
folders after the job. If the run fails for memory, lower `TWIN_WORKERS` or
move it to the other worker host. Report only measured numbers; leave
missing values as missing.

After the run, copy `HOLD_WINNER_1K_REPORT.md` and `hold_winner_1k.json`
back to the report and do not touch live processes or live trades.
