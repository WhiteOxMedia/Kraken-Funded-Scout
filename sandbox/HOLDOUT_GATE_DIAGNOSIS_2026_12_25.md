# Holdout gate diagnosis — 2026-12-25

Read-only on live state. No live setting, dial, exit, size or config value was changed. Diagnosis only.

## 1. What the two flags mean

Both flags sit in `racer_config.json` in the `holdout` block. The live and sandbox copies are identical.

- `holdout.failed = true` means the one frozen holdout score returned FAIL. The test is `race_holdout_score.py` scoring `holdout_freeze.json` on the front test tape `race_bars.npz`. The result was written on 2026-12-15 at 14:05:55 UTC.
- `holdout.fresh_holdout_available = false` is a stored value. No script in `kraken_scout` or `scout_sandbox` computes it or sets it true. Overwatch only reads it.

Overwatch combines them in one check (`overwatch_optimizer.py` lines 1612-1613, 1702-1703, 1821, 2217):

```
promotion_blocked = bool(holdout.failed) and not bool(holdout.fresh_holdout_available)
```

When `promotion_blocked` is true, Overwatch blocks promotion, gate audit writes, param tune writes and contest tune writes. It may still score days 62-91, but it may not promote a setting.

### Data held out

- Tape: `scout_sandbox/race_bars.npz`, 13 contest coins, 1-minute bars built from `sandbox.db`.
- Split (`race_split.py`): learn days 0-61 (minutes 0..89280), tune days 62-91 (89280..132480), holdout starts day 92 (minute 132480) and has no end limit (`HOLDOUT_END = None`).
- Holdout start days: 92-122 = 31 starts, 2026-11-13 00:00 UTC to 2026-12-13 00:00 UTC. Each started path runs to the end of the tape.
- At freeze time (2026-12-15) the tape was 123 days, 2026-08-13 to 2026-12-13 23:59 UTC. So the holdout data was days 92-122 (2026-11-13 to 2026-12-13).
- On 2026-12-20 18:24 local time (2026-12-21 01:24 UTC) `race_bars.npz` was rebuilt to 130 days, 2026-08-13 to 2026-12-20 23:59 UTC. The 7 added days (Dec 14-20) fall inside the holdout region because the holdout has no end limit. The frozen holdout score was not rerun after that.

### Frozen setting that failed

- Hash: `140248532d0be5c32dd98cc17904c15da0d9206a447116fa280858d56d03d707`
- Setting: thrust, mins 24, mv 0.025, push_usd 0.1, goal 0.005, stop 0.0075, hold 180, partial half1, ladder 3step, risk last_shot 0.5, gate btc_trend, coin_rule learned_leader (NEARUSD).
- This is not the current active setting. The current active setting (live and sandbox) has hash `4ceb58119a59a6c7d97c7e3d...`: thrust, mins 24, mv 0.02601, push_usd 0.5, goal 0.03022, stop 0.02671, hold 1127, risk percent 5%, gate none, filters avg_1h above / trend_5m down / spread cap 2.5 / cooldown 14 / all hours.

### The test result and the numbers

The test checks whether a contest path reaches +12% ($1,000 to $1,120) before the -3% floor ($970). A pass needs at least one win in the scored holdout. The record note says: "Frozen hold 180 failed days 92-122: 0 wins in all four tiers."

| Tier | Resolved paths | Wins | Floor hits | Unfinished starts | Trades | Trade win rate | Path win rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1k | 9 | 0 | 9 | 31 | 326 | 57.06% (186/326) | 0.0% |
| 10k | 19 | 0 | 19 | 31 | 1,000 | 78.60% (786/1,000) | 0.0% |
| 25k | 4 | 0 | 4 | 31 | 122 | 81.97% (100/122) | 0.0% |
| 100k | 0 | 0 | 0 | 31 | 0 | 0.0% | 0.0% |

- Sample size: 31 start days, 32 resolved paths (9 + 19 + 4 + 0), 1,448 trades (326 + 1,000 + 122).
- Pass rate: 0 wins / 32 resolved paths = 0%. Zero wins in all four tiers. Every resolved path hit the floor. The 100k tier made 0 trades.
- Holdout threshold: at least 1 contest win (+12% before the floor) in the scored holdout. It missed that at every tier.
- Promotion thresholds behind the holdout gate (not reached because the holdout blocks first):
  - Overwatch tier promotion rule: closed-trade win rate above 75% per tier.
  - Work order promotion bar: back tape 2026-01-01..2026-08-12 (224 start days), both halves positive with at least 10 trades in each half, 3 of 4 quarters positive, all four tiers checked, 100k must trade and be positive, beat the shuffled control, then live forward proof.
  - The back-tape score of the kept setting (with pause 3L/8h) failed: 1k unseen 57 wins / 916 paths, trade win rate 68.44% (below the 75% bar); 100k 0 trades. `promotion_passed = false`.
  - The latest automatic back-tape score of the current active setting (Overwatch state, 2026-12-25 01:45 UTC) is weaker: 1k 2,058 wins / 10,151 paths, trade win rate 50.71%; 10k 1,868 / 11,547, 49.24%; 25k 1,042 / 8,032, 48.32%; 100k 237 / 1,380, 47.87%.

## 2. When the holdout last passed, and what changed after

The holdout has never passed. It was frozen once, on 2026-12-15 at 14:02:19 UTC, and scored once, at 14:05:55 UTC. The score was FAIL with 0 wins in all four tiers. No PASS record exists in `overwatch.log`, the config backups, `holdout_split_status.json` or the results repo. Every later holdout log line is `holdout_promotion_blocked` with status `FAIL`.

What changed after the failed score:

- 2026-12-15 14:24 UTC onward: `overwatch.log` logs `holdout_promotion_blocked` for the promotion rule, contest tune, param tune and gate audit. Promotion stops.
- 2026-12-15 14:33 UTC: churn brake `pause_3L_8h` recorded.
- 2026-12-15 15:27 UTC: back tape `race_bars_back.npz` built (2026-01-01..2026-09-21, 224 unseen days) and the kept setting scored. Still blocked: 1k trade win rate 68.44% is below 75%, 100k has 0 trades, holdout stays FAIL.
- 2026-12-16: rule 71 scored on the same holdout days for the record only (`holdout_live_rule_2026-12-16.json`): 1k 23 wins / 799 paths (2.88% path win rate); 10k 28 / 586 (4.78%); 25k 23 / 1,119 (2.06%); 100k 0 / 192 (0%). This did not change the gate.
- 2026-12-20: Anthony suspended rule 71 and unlocked `live_rule_lock`. Plate wiring order written; dials stay OFF.
- 2026-12-20 18:24 local (2026-12-21 01:24 UTC): `race_bars.npz` rebuilt from 123 to 130 days. The 7 added days (Dec 14-20) went inside the holdout region. No new freeze, no new score, no flag change.
- 2026-12-21: paper-only retunes (weekly retune, long-holdout retune, contest-pass retune). No live setting changed by those.
- 2026-12-23: gap tape built (2026-09-20..2026-12-23 01:29 UTC, 13 coins) and combined tape built (2026-01-01..2026-12-23 01:29 UTC). New files only; `race_bars.npz` and `sandbox.db` unchanged.
- 2026-12-24: live `active_setting` replaced by the rank 1 contest values (hash `4ceb...`), lock unlocked. This setting has never been frozen or scored on a holdout.
- 2026-12-25: daily optimizer moved `push_usd` from 1.25 to 0.5 (00:00:31 UTC); the $1,000 tier got `size_frac` 0.25 and the live racer restarted. The `holdout` block was not touched: still frozen hash `140248...`, days `92-122`, FAIL, fresh false.

## 3. Why fresh holdout data is not available

It is not too few new trades. No trade count is checked. It is the tape and a stored flag:

1. `race_bars.npz` (the tape `race_split.py` reads through `race_grid.DATA_PATH`) is 130 days, 2026-08-13 to 2026-12-20 23:59 UTC. Days 0-61 were learned, days 62-91 tuned, and days 92-129 were spent as the failed holdout. No unused days remain on this tape. `sandbox.db`, its source, also stops at 2026-12-20 23:59 UTC.
2. `holdout_split_status.json` states the rule: "The next fresh holdout must come from new data after day 122 (a new tape). Until then Overwatch may tune only on days 62-91 and must not promote a setting without a fresh holdout score."
3. `fresh_holdout_available` is a stored value. No code sets it. So it stays false until someone builds a new holdout and writes the result.
4. New bars exist outside the sandbox tape. `kraken_scout/ohlcv_cache.db` has 1-minute bars for all 13 contest coins from 2026-12-21 00:00 to 2026-12-25 01:48 UTC (5,869 rows per coin; 76,297 rows total against 76,284 dense expected minutes). The gap tape covers 2026-12-21 to 2026-12-23 01:29 UTC. But no new hook: the code still points at `race_bars.npz`.
5. The split is hardcoded: `race_split.py` has `TUNE_END = 92 * 1440`, `HOLDOUT_START = TUNE_END`, `HOLDOUT_END = None`; `race_holdout_score.py` has `STARTS = list(range(92, 123))`. A new holdout needs a new tape and a split update.
6. Time: only about 4.1 days of new bars exist after 2026-12-20 (Dec 21-25). The failed holdout used 31 start days (Nov 13 to Dec 13) on a 38-day window to tape end. A same-shape fresh holdout needs about 31 new days of bars. So today the bars exist but the days do not.

## 4. What a real fix would take

No live setting is changed by any option below. The gate is not lowered and `proven_ranges` is not widened.

### Option A (only honest path): new tape, new freeze, new score

Needs, in order:

1. New 1-minute bars after 2026-12-20 23:59 UTC for the 13 contest coins, in `race_bars.npz` format, with a meta file. Take them from the live `ohlcv_cache.db` (already has Dec 21-25) or wait for more days. Keep the old `race_bars.npz` unchanged.
2. Wait until the new window has a fixed shape decided before scoring. Same shape as the failed holdout: 31 start days and each path runs to tape end. That needs about 31 days of new bars after the cut.
3. Update the sandbox split and scorer for the new tape: `race_split.py` (tape t0, days, `TUNE_END`, `HOLDOUT_START`, `HOLDOUT_END`) and `race_holdout_score.py` (`STARTS`). Sandbox code only.
4. Freeze the current active setting (hash `4ceb...`) in a new `holdout_freeze.json` with its hash, before the score is run.
5. Run `race_holdout_score.py` on the new holdout.
6. Only if the score passes: write the new holdout block (`status`, `failed=false`, `fresh_holdout_available=true`, days, hash, numbers) to `racer_config.json`. Both the sandbox and live copies must match because Overwatch copies the sandbox config live. This write needs Anthony's sign-off. It changes no goal, stop, hold, risk, gate or size.

### Option B: re-score the present days 92-129

Needs only a new freeze for the current active setting and one run of `race_holdout_score.py`. But days 92-129 are spent. A fail was already seen there, the tape was extended into the same region, and the current setting was picked on 2026-12-24 using the front tape. This is not an honest fresh holdout. It is a record-only diagnostic and must not flip the flag.

### Option C: use the 224-day back tape as the holdout

The back tape (2026-01-01..2026-08-12, 224 unseen start days) is already scored automatically for the active setting. Needs nothing new. But it is older data, not new data after day 122. The rule says the fresh holdout must come from new data after day 122. It is extra evidence only and cannot set `fresh_holdout_available = true`. The current active setting also fails the 75% trade win rate bar there (1k 50.71%).

### Option D: keep tuning on days 62-91 and promote nothing

Allowed today and already what Overwatch does. It can improve the active setting inside the current bounds, and tune jobs may score 62-91, but every write is blocked by `promotion_blocked`. This cannot pass the gate.

### The one step that would make it pass honestly

Build a new holdout tape from new bars after 2026-12-20 23:59 UTC, freeze the current active setting on it, and score it on the same 31-start-day shape. Until those new days exist and that score passes, the gate stays FAIL and no setting can be promoted honestly.

## Plain answer

The gate fails because the only frozen holdout (2026-12-15, days 92-122, old setting hash `140248...`) got 0 wins in all four tiers: 0 wins in 32 resolved paths, 31 start days, 1,448 trades. It has never passed. The flag `fresh_holdout_available` is false because the front tape has no unused days left, the flag is a stored value that no code sets, and no new holdout tape has been built. New bars exist from Dec 21 to Dec 25, but only about 4 days, and the code still reads the old tape. The one honest step is to build a fresh holdout from new data after the failed window (about 31 new days), freeze the current setting on it, and score it there.
