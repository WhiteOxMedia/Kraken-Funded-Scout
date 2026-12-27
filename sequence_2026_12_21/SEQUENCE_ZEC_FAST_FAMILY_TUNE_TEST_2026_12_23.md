# ZECUSD fast-rule family tune/test on the fresh tape (Rocky)

- Created: 2026-12-23T02:38:05+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, Rainforest job or phone push changed. No paper book started.
- Coin: ZECUSD only. Own spread 0.0599% round trip; own depth from the tape volume.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.
- Tape: the Kraken Trades rebuild of the 2026-09-21 00:00 to 2026-12-23 01:30 UTC window (`fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz`, same tape as `8f8a799`). **This rebuild is the accepted tape for now** (Anthony, 2026-12-23). No dip-family sweep here.
- ZECUSD real bars on the tape: 127111; valid share tune 95.0%, test 94.6%.

## The split

| Half | Window (UTC) | Days | Minutes | Start step | Start days | Starts |
|---|---|---:|---:|---:|---|---:|
| Tune | 2026-09-21 00:00 to 2026-11-16 00:00 | 56 | 80,640 | every 5th day | 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55 | 12 |
| Test | 2026-11-16 00:00 to 2026-12-23 01:30 | 37.0625 | 53,370 | every 5th day | 0, 5, 10, 15, 20, 25, 30, 35 | 8 |

## Step 1 and 2 — tune half sweep (2026-09-21 to 2026-11-15)

- Family: fast rule. Watch row when the 1m close is at least the move size above the close the move window before. Enter when the watch row shows the push figure (wait cap = hold). Exit: goal, stop (stop first on a same-bar tie), else the close at the hold cap. Valid bars only; bar gaps are skipped.
- Grid: move window 12m, 18m, 24m, 36m, 48m; move size 1.5%, 2%, 2.5%, 3.5%; push $0.10, $0.25, $1.00; goal 1%, 1.5%, 2.5%, 4%; stop 0.75%, 1%, 1.5%; hold 120m, 180m, 240m. 2160 settings.
- Tested 2160. Cut: trades >= 10 and tune net > $0. Out: 3 under 10 trades, 1063 net <= $0. Counting settings: 1094. Max tune trades 610; max raw watch rows 4410.

| Rank | Move window min | Move % | Push $ | Goal % | Stop % | Hold min | Tune passes | Median days | Tune net $ | Trades | Floor touches |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 48 | 3.5 | 0.10 | 1.5 | 1 | 120 | 6/12 | 26.16 | $178.52 | 62 | 1 |
| 2 | 48 | 3.5 | 0.10 | 1.5 | 0.75 | 120 | 6/12 | 29.39 | $175.41 | 71 | 0 |
| 3 | 48 | 3.5 | 0.25 | 1.5 | 0.75 | 120 | 6/12 | 29.39 | $175.22 | 71 | 1 |
| 4 | 48 | 3.5 | 0.25 | 1.5 | 0.75 | 240 | 6/12 | 29.39 | $170.15 | 72 | 1 |
| 5 | 48 | 3.5 | 0.25 | 1.5 | 1 | 120 | 6/12 | 26.16 | $167.74 | 63 | 2 |
| 6 | 48 | 3.5 | 0.25 | 1.5 | 0.75 | 180 | 6/12 | 29.39 | $163.17 | 72 | 1 |
| 7 | 48 | 3.5 | 0.10 | 1.5 | 1 | 240 | 6/12 | 26.15 | $160.35 | 64 | 2 |
| 8 | 48 | 3.5 | 0.25 | 1.5 | 1 | 240 | 6/12 | 26.15 | $160.18 | 64 | 2 |
| 9 | 48 | 3.5 | 0.10 | 1.5 | 1.5 | 120 | 6/12 | 29.40 | $152.45 | 50 | 2 |
| 10 | 48 | 2 | 1.00 | 1.5 | 0.75 | 120 | 6/12 | 9.72 | $103.56 | 284 | 5 |

- **Best fast-rule setting (by tune half):** move 3.5% over 48m, push $0.10, goal 1.5%, stop 1%, hold 120m — tune: 6/12 passes, median 26.16 days, floor touches 1, net $178.52 on 62 trades (stop 28 / goal 33 / time 1); depth drag mean -0.0005%/trade.
- Plain rule: Buy ZECUSD when the 1m close is +3.5% above the close 48 minutes before; watch row at the signal close; enter when the row shows +$0.10 profit (wait cap 120 minutes); goal +1.5%, stop -1%, hold 120 minutes.
- Edge of the asked grid: window at max 48, move_pct at max 3.5, push_usd at min 0.1, hold at min 120. The grid was not widened; treat the row as a candidate only.
- The fast rule that runs now (24m, 2.5%, $0.10, goal 1.5%, stop 1.0%, hold 180m) is rank 87 of 1094 on the tune half: 5/12 passes, $89.63 on 100 trades.

## Step 3 — test half (2026-11-16 to 2026-12-23, never used to pick a setting)

| Rule | Move window min | Move % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sweep best | 48 | 3.5 | 0.10 | 1.5 | 1 | 120 | 7/8 | 6.86 | $653.59 | 234 | 1 |
| Existing ZEC rule (fast rule) | 24 | 2.5 | 0.10 | 1.5 | 1 | 180 | 3/8 | 2.60 | $598.17 | 276 | 5 |

- Both rules measured with the same engine: own spread, own depth from tape volume, valid bars only.
- Test-half outcomes: sweep best stop 107 / goal 124 / time 3; current fast rule stop 135 / goal 141 / time 0.
- Current fast rule on the tune half (for context): 5/12 passes, median 14.62 days, net $89.63 on 100 trades, floor touches 6.
- Net $ and trades: full greedy walk of the test half from its day 0. Passes, median days, floor touches: one contest from each of the 8 test start days.

## Step 4 — verdict

- **A fast-rule setting beats the current fast rule on unseen days.** Sweep best: 7/8 passes, $653.59 on 234 trades, 1 floor touches, median 6.86 days. Current fast rule: 3/8 passes, $598.17 on 276 trades, 5 floor touches, median 2.60 days.

## Step 5 — model file

- `sandbox/coin_prediction_models.json`: added the winner to `models.ZECUSD` as `status: paper_rule_candidate`, `candidate_only: true`. No other model, rule or key changed.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Limits

- The tune half is 56 days with 12 starts; 2160 settings were tried on it, so the best tune row is in-sample. The test half is the only out-of-sample check: 37.06 days with 8 starts, and its last start has about 2 days to reach +12%.
- The tape is the Kraken Trades rebuild (accepted for now). It was not byte-compared with the Rainforest file.
- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are conservative.

## Files

- `sequence_2026_12_21/sequence_zec_fast_family_tune_test_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_zec_fast_family_tune_test_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ZEC_FAST_FAMILY_TUNE_TEST_2026_12_23.md` — this report.
