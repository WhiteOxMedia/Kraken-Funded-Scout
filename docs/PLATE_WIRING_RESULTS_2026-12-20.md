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

## What is still open before any dial goes to 1

Per the work order: each item needs the tape test against the current live
decision on the same period (both 62-day halves, 3 of 4 fresh 31-day
quarters, 20+ trades, real fees and spread once), then a paper or canary
run for at least 14 days or 20 rotations. Items 4-5 also need the
control-cost comparison on the live ledger tape.

- Item 1: no proposal cleared the weekly bar on today's telemetry.
- Item 2: causal EWMA is above its trigger bound on today's telemetry.
- Item 3: multiplier is 1.0486 on closed windows; the tape test table is
  still needed.
- Items 4-5: unit tests pass; the tape and paper runs are still needed.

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
