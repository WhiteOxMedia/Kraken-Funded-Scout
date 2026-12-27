# ZECUSD fresh-tape tune/test split check (Rocky)

- Created: 2026-12-23T02:32:05+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, book, bot, console, Rainforest job or phone push changed. No paper book started.
- Coin: ZECUSD only. Own spread 0.0599% round trip; own depth from the tape volume.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor checked on the worst open mark and the realised close; full $1,000 slot on every trade; one position, no swap.
- Fresh tape: 2026-09-21 00:00 to 2026-12-23 01:30 UTC (last bar 01:29), rebuilt locally from Kraken public Trades with the committed backfill method (`sandbox/backfill_gap_1m_2026_12_23.py`) because the Rainforest disk was not reachable from this machine. Same source and window as the Rainforest gap tape.
- ZECUSD real bars on the fresh tape: 127111; valid share tune 95.0%, test 94.6%.

## The split

| Half | Window (UTC) | Days | Minutes | Start step | Start days | Starts |
|---|---|---:|---:|---:|---|---:|
| Tune | 2026-09-21 00:00 to 2026-11-16 00:00 | 56 | 80,640 | every 5th day | 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55 | 12 |
| Test | 2026-11-16 00:00 to 2026-12-23 01:30 | 37.0625 | 53,370 | every 5th day | 0, 5, 10, 15, 20, 25, 30, 35 | 8 |

- Start days are day offsets inside each half. The tune half gives 56 days and 12 start days. The test half gives 37.06 days (37 full days plus a 1.5h Dec 23 tail) and 8 start days.

## Step 1 and 2 — tune half sweep (2026-09-21 to 2026-11-15)

- Grid: dip window 10m, 15m, 20m, 30m, 45m, 60m; dip size 1.5%, 2%, 2.5%, 3%, 4%, 5%; pullback 0.5%, 0.75%, 1%, 1.5%, 2%, 3%; push $0.10, $0.25, $0.50, $1.00; goal 1.5%, 3%, 5%, 8%; stop 1%, 1.5%, 2%, 3%; hold 60m, 120m, 180m, 240m. 55296 settings.
- Tested 55296. Cut: trades >= 10, tune net > $0, at least 1 tune pass. Out: 10428 under 10 trades, 40800 net <= $0, 3106 with no tune pass. Counting settings: 962. Max tune trades 374; max raw dip rows 682.

| Rank | W min | Dip % | Pullback % | Push $ | Goal % | Stop % | Hold min | Tune passes | Median days | Tune net $ | Trades | Floor touches |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 60 | 4 | 0.5 | 1.00 | 1.5 | 3 | 180 | 8/12 | 25.78 | $261.27 | 33 | 2 |
| 2 | 60 | 4 | 0.5 | 1.00 | 3 | 3 | 180 | 7/12 | 23.90 | $246.12 | 31 | 3 |
| 3 | 60 | 4 | 0.5 | 0.50 | 1.5 | 3 | 180 | 7/12 | 24.03 | $242.39 | 34 | 3 |
| 4 | 60 | 4 | 0.5 | 0.10 | 1.5 | 3 | 180 | 7/12 | 31.31 | $229.32 | 35 | 3 |
| 5 | 60 | 4 | 0.5 | 0.25 | 1.5 | 3 | 180 | 7/12 | 31.31 | $228.12 | 35 | 3 |
| 6 | 60 | 4 | 0.5 | 1.00 | 1.5 | 2 | 180 | 7/12 | 28.66 | $220.72 | 41 | 3 |
| 7 | 60 | 4 | 0.5 | 1.00 | 1.5 | 3 | 60 | 7/12 | 28.22 | $218.15 | 33 | 4 |
| 8 | 60 | 4 | 0.75 | 1.00 | 1.5 | 3 | 180 | 7/12 | 23.89 | $216.39 | 35 | 3 |
| 9 | 60 | 4 | 0.5 | 0.10 | 3 | 3 | 240 | 6/12 | 20.55 | $255.21 | 32 | 5 |
| 10 | 60 | 4 | 0.5 | 0.10 | 3 | 3 | 180 | 6/12 | 18.97 | $252.64 | 32 | 4 |

- **Best ZEC setting (by tune half):** W 60m, dip 4%, pullback 0.5%, push $1.00, goal 1.5%, stop 3%, hold 180m — tune: 8/12 passes, median 25.78 days, floor touches 2, net $261.27 on 33 trades (stop 2 / goal 22 / time 9); depth drag mean -0.0004%/trade.
- Plain rule: Buy ZECUSD when the 1m close is 4% below the close 60 minutes before and then turns up 0.5% from the low; enter when the watch row shows +$1.00 profit (up to 180 minutes after the turn up); goal +1.5%, stop -3%, hold 180 minutes.

## Step 3 — test half (2026-11-16 to 2026-12-23, never used to pick a setting)

| Rule | W min | Dip % / move | Pullback % | Push $ | Goal % | Stop % | Hold min | Passes | Median days | Net $ | Trades | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sweep best (dip) | 60 | 4 | 0.5 | 1.00 | 1.5 | 3 | 180 | 0/8 | - | $-103.64 | 57 | 8 |
| Existing ZEC rule (fast rule) | 24 | 2.5 | - | 0.10 | 1.5 | 1 | 180 | 3/8 | 2.60 | $598.17 | 276 | 5 |

- Fast rule plain form: buy ZEC when the 1m close is +2.5% above the close 24 minutes before; watch row at the signal close; enter when the row shows $0.10 profit (wait cap 180m); goal +1.5%, stop -1.0%, hold 180m. Both rules are measured with the same engine: own spread, own depth from tape volume, valid bars only.
- Test-half outcomes: sweep best stop 18 / goal 35 / time 4; fast rule stop 135 / goal 141 / time 0.
- Net $ and trades: full greedy walk of the test half from its day 0. Passes, median days, floor touches: one contest from each of the 8 test start days.

## Step 4 — verdict

- **On the test half the existing ZEC rule is better.** Sweep best: 0/8 passes, $-103.64 on 57 trades, 8 floor touches. Fast rule: 3/8 passes, $598.17 on 276 trades, 5 floor touches.
- The winner does not hold on the test half. ZEC's model is not changed. The existing fast rule stays as ZEC's rule.

## Step 5 — model file

- `sandbox/coin_prediction_models.json` was not changed (the sweep winner did not hold on the test half).
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Limits

- The tune half is 56 days with 12 starts; 55296 settings were tried on it, so the best tune row is in-sample. The test half is the only out-of-sample check: 37.06 days with 8 starts, and its last start has about 2 days to reach +12%.
- The fresh tape was rebuilt from Kraken Trades on this machine, not copied from Rainforest. The method and source are the same, but the files were not byte-compared.
- Depth fill uses 1m bar volume (excess at bar high on entry, bar low on exit); stop-first ties are conservative.

## Files

- `sequence_2026_12_21/sequence_zec_fresh_tune_test_2026_12_23.py` — script.
- `sequence_2026_12_21/build_fresh_zec_tape_2026_12_23.py` — fresh ZECUSD tape rebuild from Kraken Trades.
- `sequence_2026_12_21/sweep_out/sequence_zec_fresh_tune_test_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ZEC_FRESH_TUNE_TEST_2026_12_23.md` — this report.
