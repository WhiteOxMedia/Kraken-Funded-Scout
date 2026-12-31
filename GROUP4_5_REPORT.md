# Group 4 and Group 5 real-fill twin report (2026-12-31)

Status: the twin grid did not run on Rainforest.
Reason: Rainforest memory. The live loops own that machine and free RAM was about 100 MB.
The twin grid moves to Rambo and Rocky when their current jobs end (split in `docs/WORK_ORDER_2026_12_31_TWIN_GRID.md`).
No number in this report is estimated or invented.

## Test setup (planned, not measured here)

- Twin: `paper_twin_2026_12_29.py`, exit mode A, cushion 0.4, max mult 8.
- Starts: 138 per path, paths 0 to 6 (966 start-path runs per tier).
- Tiers: 1k, 10k, 25k, 100k.
- Entries: push, racer and champion fill at the real 1 minute bar close.
- Stop fills are never exact stop-price fills:
  - polled stops: breach-to-detection lag 5 to 18 minutes (median 18), then sell at the detection bar close.
  - exchange stop-market: near-zero trigger-to-fill lag, then 0.10% market slippage below the trigger (open on a gap through the stop).
- Ideas: exchange stop-market, entry drift guard, small-profit exit floor.
- Five variants: baseline (polled stops, drift off, floor off), exchange only, drift only, floor only, all three.

## Results by tier (before baseline and each idea alone and all three)

Every measurement is MISSING because the grid did not run on Rainforest.
Reason for every row: Rainforest memory.
Handoff: Rambo runs 1k and 10k; Rocky runs 25k and 100k. See `docs/WORK_ORDER_2026_12_31_TWIN_GRID.md`.

| Tier | Variant | Pass rate | Net $/trade | Stop-exit lag | Skipped drift entries | Blocked small-profit exits | Floor hits | Reason |
|---|---|---|---|---|---|---|---|---|
| 1k | Baseline (polled stops, drift off, floor off) | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | Drift guard only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | All three | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Baseline (polled stops, drift off, floor off) | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Drift guard only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | All three | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Baseline (polled stops, drift off, floor off) | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Drift guard only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | All three | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Baseline (polled stops, drift off, floor off) | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Drift guard only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | All three | MISSING | MISSING | MISSING | MISSING | MISSING | MISSING | Rainforest memory |

## Funded stage

Every funded-stage measurement is MISSING for the five new real-fill variants.
Reason: Rainforest memory.
Older Dec 30 funded files exist under `scout_sandbox/paper_twin_2026_12_30_funded_*_A.json`, but they used `no_racer_entries=True` and exact stop fills, so they do not match this test.

| Tier | Variant | Funded accounts | Mean paychecks/account | Loss-line hits | Unresolved at tape end | Reason |
|---|---|---|---|---|---|---|
| 1k | Baseline | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | Drift guard only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 1k | All three | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Baseline | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Drift guard only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 10k | All three | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Baseline | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Drift guard only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 25k | All three | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Baseline | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Exchange stop only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Drift guard only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | Small-profit exit floor only | MISSING | MISSING | MISSING | MISSING | Rainforest memory |
| 100k | All three | MISSING | MISSING | MISSING | MISSING | Rainforest memory |

## Rocky repaired 1k context

The repaired 1k run on Rocky was reported as net +$6,480 over 966 starts, 181 passes, and the best paths pass in a median 45.5 to 51 days.
That result file is not on this machine. It is user-supplied context only and is not used as a measured row above.

## Full 246-file suite (clean worktree, 2026-12-31)

Command: `python run_fleet.py` in a clean temp worktree with no live OHLCV database.
Result: 246 drives, 3647 checks passed, PASS 211, FLAKE 0, SKIP 6, REGRESSION 29.

Five of the 29 regressions pass when rerun alone with fresh temporary rules6 state paths, so they were caused by the shared temporary state path used by the suite run:
`test_pro_push_gate.py`, `test_push_bridge.py`, `test_racer_live.py`, `test_scout_fix.py`, `test_scout_pro_pnl.py`.

The other 24 failures split as follows.

### Real failures in current code (tracked tests, reproduce with fresh environment)
- `test_part_a_fixes_20261227.py`: expected advisory text `ADVISORY: a fire still lands at 10% size` is not in the current source.
- `test_pick_timing_lesson_20261227.py`: 27 passed, 1 failed; small-count coin does not push above the base move (`3.3`).
- `test_plate_wiring.py`: 20 passed, 3 failed; tide dial OFF/ON size multiplier checks fail.
- `test_push_after_move_20261227.py`: 33 passed, 1 failed; with setting 0.15%, a +0.20% move does not push (`6.1`).
- `test_rank1_live_rule_20261224.py`: `cooldown_min` is not 60 in `racer_config.json`.
- `test_readout_wiring.py`: champion sizing and champion entry checks fail and then raise `IndexError` on empty open list.

### Stale tests (untracked old tests or removed internals)
- `test_climbgoal.py`: calls missing `climb_out._goal_for`.
- `test_deathline_churn_exclusion_20261228.py`: calls missing `overwatch_hindsight.record_contest_note`; old per-coin behavior check fails.
- `test_getoutrow.py`: 5 old get-out receipt/journal checks fail.
- `test_holdfunnel.py`: 37 passed, 1 old sure-thing route check failed.
- `test_pas.py`: looks for old `_pas_col` HTML marker that is gone.
- `test_paytranche.py`: 33 passed, 1 old behavior check failed.
- `test_plandrift.py`: 49 passed, 2 old exit-watch clock checks failed.
- `test_planspent.py`: 46 passed, 1 old log-line check failed.
- `test_scout_audit.py`: calls missing `background_scanner._build_evidence_context`.
- `test_weakpace.py`: old weak-pace output checks fail.

### Missing runtime data or paths
- `test_knife_gate.py`: `sqlite3.OperationalError: no such table: ohlcv` (needs runtime OHLCV database not present in clean worktree).
- `test_regparity.py`: expects `C:\Users\birds\AppData\monero_project\scout\engine` and `C:\Users\birds\AppData\kraken_scout`.
- `test_trialclock120.py`, `test_trialclockexit.py`, `test_trialposttouch.py`, `test_trialposttouch180.py`, `test_trialsaudit.py`, `test_trialstatus.py`: need missing runtime files `TRIAL_CLOCKEXIT120.json`, `TRIAL_CLOCKEXIT.json`, `TRIAL_POSTTOUCH60.json`, `TRIAL_POSTTOUCH180.json`.
