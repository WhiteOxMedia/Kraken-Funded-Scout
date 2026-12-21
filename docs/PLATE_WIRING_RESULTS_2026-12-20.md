# Plate wiring results — 2026-12-20 (Rainforest, live Scout)

Work order: `docs/WORK_ORDER_2026-12-20.md`.
Handoff: `reports/HANDOFF_from_Rambo_plate_wiring_2026-12-20.md` (Rambo).
Machine: live Scout repo, branch `scout-wick-rule-2026-12-11`.

## Live safety

- Rule 71 and `active_setting` are unchanged. `racer_config.json` was not
  edited. `live_rule_lock.locked` stays `true`.
- No dial file exists in the live repo, so all five dials are OFF (default).
- Rollback: delete the dial file or set it to 0. Read live each cycle, no
  restart.
- No plate was deleted. All console plates still render.
- Backups of every edited live file: `backups/plate_wiring_20261220/`.
- New module: `plate_wiring.py` (dial reader: env var >
  `<name>.dial.json` > OFF; anything except `"1"` means OFF).

## Item table

| Item | Status | Files | Dial | Test evidence | Live acceptance |
|---|---|---|---|---|---|
| 1. Gate quality -> gate thresholds | Wired behind dial | `overwatch_gate_learning.py`, `auto_adjust.py` (alpha hook), `app.py` (burial label), tests | `gate_quality_wired` | Unit 38/38 in `test_overwatch_gate_learning.py`: closed 7h windows only, B >= 30, Wilson 95% lower/upper bound, small-sample shrink toward pooled rate, tape needs 20+ trades, both halves up and 3 of 4 chronological quarters up, live write held while dial OFF, write when dial ON | Read-only live run: 20 closed windows, 491 burials, 95 payers, base 19.3%. No gate clears the bound, so no proposal this week. No live write. |
| 2. Window payer ratio -> gate step/size | Wired behind dial | `overwatch_gate_learning.py`, `overwatch_optimizer.py` hook (existing) | `payer_ratio_wired` | Unit: causal EWMA over last 6 complete windows (need 5+), upper bound < 0.25, one-step tighten of busiest gate, size multiplier in 0.8-1.0; trigger stays OFF while dial OFF | Read-only live run: EWMA r 33.8%, upper bound 45.8%, not below 25% -> no trigger. |
| 3. Burial hindsight -> alpha | Wired behind dial | `overwatch_gate_learning.py` (`causal_burial_alpha`, `burial_alpha_multiplier`), `auto_adjust.py` (`compute_delta`), `app.py` (REVIEW ONLY label) | `burial_alpha_wired` | Unit: completed 7h windows only, per gate payer rate + median capture net of fee/spread, min sample 30, shrink toward 1.0, cap 0.85-1.15, small sample = 1.0, feeds alpha only when dial ON, OFF restores exact old alpha | Read-only live run: sample 52,201 closed-window refusals, aggregate multiplier 1.0486 (range allowed 0.85-1.15). Dial OFF, so live alpha is unchanged. Tape test against the live decision is still needed before dial 1. |
| 4. Stayed-too-long -> exit timing | Wired behind dial | `racer_live.py` (`_advance_open`, `_queue_sell_close`, push wording), tests | `stalled_exit_wired` | Unit 16/16 in `test_plate_wiring.py` + existing `test_racer_live.py` green: at 4h (240 min) with <0.4% favorable move, one tighten only: stop moves to entry + 2 x round-trip cost (entry +0.16%), never widens, one per trade, dial OFF leaves old behavior, sell push states "STOP HIT (entry +0.16%)" | Live tape/paper check still needed before dial 1. |
| 5. Tide history -> entry bar and size | Wired behind dial | `racer_live.py` (`_open_position`, signal bar in `scan_once`, `_tide_state_now` via fresh `_fleet_tide()`), tests | `tide_state_wired` | Unit: OUT tide raises entry bar one step (+0.5 pp) and sizes at 0.5; FLAT/normal keeps bar and size 1.0; stale/missing tide fails closed (normal size); dial OFF leaves old behavior | Live tape/paper check still needed before dial 1. |

## Acceptance back tests (expert run, 2026-12-20)

Tape: `scout_sandbox/race_bars_back.npz`, strict unseen 224 start days
(2026-01-01..2026-08-12), 13 racer coins, rule 71 entries (thrust 24m
+2.5%, push $0.20, raw live entry timing, gate none), exits replayed with
exact `racer_live._advance_open` semantics (stop 5%, goal 0.8%, hold 720m,
half at +1%, ladder 3step). Cost: Funded flat round trip 0.08%, charged
once (higher than the real spread table mean of 0.029%). Splits: 2 x
112-day halves, 4 x 56-day equal-count chronological quarters, 31-day
quarter bar scaled to the 224-day tape (56 days each).

Scripts and raw JSON: `scout_sandbox/_plate_wiring_backtest.py`,
`scout_sandbox/_plate_wiring_front_tide.py`,
`scout_sandbox/plate_wiring_back_result.json`,
`scout_sandbox/plate_wiring_front_tide_result.json`.

| Item | Test | Trades | First half | Second half | Quarters up | Result | Dial |
|---|---|---:|---:|---:|---:|---|---|
| 4. Stall exit (4h, <0.4% favourable -> stop entry +0.16%, once) | Back tape vs rule 71 exits | 5,591 (67 changed) | -$163.68 | -$62.13 | 0 of 4 | FAIL | `stalled_exit_wired` OFF |
| 5. Tide (OUT -> bar +0.5 pp, size 0.5), 13-coin proxy tide | Back tape vs rule 71 | 4,462 vs 5,591 | +$1,341.90 | +$1,037.16 | 3 of 4 (q2 -$248.77) | PASS on proxy only | `tide_state_wired` OFF |
| 5. Tide, live 204-pair `_fleet_tide_status` source | Front tape overlap with `ohlcv_cache.db` (2026-09-29..2026-12-13, ~76 days; 2 x ~38d halves, 4 x ~19d quarters) | 1,944 vs 2,605 (948 OUT) | -$368.05 | -$2,151.22 | 1 of 4 | FAIL | `tide_state_wired` OFF |

Item 4 detail: current totals first half -$5,005.00, second -$419.66;
stall variant first -$5,168.68, second -$481.79. Deltas q1 -$89.23, q2
-$74.45, q3 -$49.34, q4 -$12.80. The moved stop takes small winners out at
breakeven +0.16% that later recover; the rule fails every split.

Item 5 detail: the live racer does not use the 13-coin tide. It reads
`_fleet_tide_status` over all 204 pairs in `ohlcv_cache.db`. Over the 84
days where both tides can be computed, the 13-coin proxy matches the live
state only 72.9% of the time. The proxy test passes, but it is not the
live input. With the real live source on the only overlapping 76 days,
current rule 71 totals were positive both halves (+$355.84, +$1,706.54)
while the tide variant totals were -$12.21 and -$444.68; quarter deltas
were -$535.60, +$167.53, -$975.95, -$1,175.27. The live tide cache spans
only 84 days, so the required 62-day halves cannot be built from it. Rule
71 is unchanged and `tide_state_wired` stays OFF.

Other items:

- Item 1 (`gate_quality_wired`): no proposal cleared the weekly bar on
today's telemetry. OFF.
- Item 2 (`payer_ratio_wired`): causal EWMA upper bound is above 0.25, so
  no trigger. OFF.
- Item 3 (`burial_alpha_wired`): multiplier is 1.0486 on closed windows.
  No trade-level tape path exists for the guard-factor alpha (rule 71 has
  gate none; the sandbox sim has no scanner auto_adjust gates). Unproven
  against the bar; OFF.

All five dials are OFF and no dial file exists. Failures are recorded in
`scout_sandbox/FAILED_IDEAS.md` ("Plate wiring acceptance fails, 2026-12-20").

## What is still open before any dial goes to 1

Per the work order: each item needs the tape test against the current live
decision on the same period (both 62-day halves, 3 of 4 fresh 31-day
quarters, 20+ trades, real fees and spread once), then a paper or canary
run for at least 14 days or 20 rotations.

- Items 4 and 5 failed the acceptance back test; both dials stay OFF.
- Item 3 has no trade-level tape test path yet; dial stays OFF.
- Items 1 and 2 have no qualifying trigger/proposal today; dials stay OFF.

## Owner instruction — suspend rule 71 (2026-12-20)

Anthony suspended rule 71 and said Scout has full control over its own
console. Rule conflict named: the 2026-12-18/20 orders said "Rule 71 stays
locked" and "Do not unlock rule 71"; the newer owner instruction wins and
this section records the change.

- New `racer_suspend.json` beside `racer_config.json`: `suspended: true`,
  rule 71, its `setting_sha256`, by `anthony`. `racer_live.py` reads it
  each scan. For a matching hash it blocks new entries and clears pending
  triggers. Exits for any open position still run. Delete the file or set
  `suspended: false` to resume.
- `live_rule_lock.locked` is false in both config copies, with the owner
  suspension recorded. `active_setting` is not changed. Scout's console
  controls the rule from here.
- `scout_console.py` reads the suspend file and shows SUSPENDED in place of
  LOCKED; `scout_charter.json` now records the suspension and Scout's
  control of its own console.
- Backups: `backups/rule71_suspend_20261220/`. Change is in
  `scout_sandbox/racer_changes.jsonl`.

## Checks run

- `test_overwatch_gate_learning.py`: 38 passed, 0 failed.
- `test_plate_wiring.py`: 16 passed, 0 failed.
- `test_racer_live.py`: green (existing racer tests).
- `test_autoadjust.py`: 94 passed, 0 failed.
- `test_hindsightapi.py`: 53 passed, 0 failed.
- `py_compile` on all edited Python files: OK.
- `test_freshnessfix.py`: 45 passed, 1 failed on "prior close is a balance,
  not -$4.01" (live `contest_account.json` state after the 09:25 contest
  restart has no prior close balance; not caused by plate wiring).
- `test_apptest.py`: result recorded in the final chat report.
