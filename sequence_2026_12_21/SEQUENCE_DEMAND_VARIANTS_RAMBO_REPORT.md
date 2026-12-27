# Demand zone variant round: exit rows and daily 50-day filter (Rambo)

- Created: 2026-12-23T05:06:57+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- **POC idea:** dropped and recorded as a failure in `sandbox/FAILED_IDEAS.md`. No new POC work in this round.
- **Entry:** exactly as tested in `sequence_poc_demand_2026_12_23.py`: 5m UTC bars, 2-bar swing fractal, move up >= 3 candles and >= 1% breaking the previous swing high, zone = last bearish candle at or before the swing low (20-bar search), first return must take at least as many candles as the move, confirmation = zone touch + close above zone high with lower wick >= half body (green) or green engulfing candle, entry on confirmation close, stop 0.3% under zone low. Only row 5 adds the stop-distance skip; only row 6 adds the daily 50-day filter.
- **Tape and split:** whole year 2026-01-01 00:00..2026-12-23 01:30 UTC (356.0625 days); old tape joined to fresh from 2026-09-21. ZEC tune half 2026-09-21..2026-11-15 (56 days), test half 2026-11-16..2026-12-23 (37.0625 days).
- **Metrics:** full greedy slice from day 0 for trades, win rate, average win/loss, payoff ratio and net; every 5th start day for passes, median days, floor touches and worst balance across starts: tune 12, test 8, whole year 72. Payoff ratio = average win $ / abs(average loss $). Depth uses 5m bar volume (partial row applies depth to each half leg at its own exit bar). Own coin spread from `spread_table.json`.
- **Row 6 filter:** daily 50-day: last completed UTC daily close > 50-day simple average of completed daily closes; fewer than 50 completed days => no trade. Daily history from the whole tape from 2026-01-01, so tune and test are warm. Row 6 uses exit **5) row 3 + skip if stop distance > 0.6%** (best row 1-5 on the tune half).
- **Best row for the 13-coin run (chosen on ZEC tune half by passes, net, fewer floor touches, fewer trades): 6) best exit r1-r5 + daily 50-day filter.**

## Rows on ZEC — tune half (2026-09-21..2026-11-15)

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff ratio | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) target 1.5R (1.5 times risk) | 186 | 30.1% | $17.24 | -$12.16 | 1.42 | 0/12 | - | -$615.24 | $956.53 | $356.95 | 12 |
| 2) target 2R (2 times risk) | 171 | 26.3% | $23.79 | -$12.06 | 1.97 | 0/12 | - | -$448.88 | $949.56 | $525.48 | 12 |
| 3) half at 1R, stop to entry, trail rest 1% from high | 206 | 39.8% | $9.85 | -$11.52 | 0.85 | 0/12 | - | -$620.43 | $922.75 | $353.91 | 12 |
| 4) no target, stop to entry at +1%, exit on close below zone | 129 | 0.0% | - | -$5.48 | - | 0/12 | - | -$706.33 | $943.53 | $285.11 | 12 |
| 5) row 3 + skip if stop distance > 0.6% | 16 | 50.0% | $4.31 | -$5.85 | 0.74 | 0/12 | - | -$12.32 | $975.43 | $980.61 | 0 |
| 6) best exit r1-r5 + daily 50-day filter | 8 | 50.0% | $5.46 | -$6.15 | 0.89 | 0/12 | - | -$2.78 | $987.99 | $987.99 | 0 |
| Keeper — ZEC tune | 94 | 46.8% | $14.38 | -$10.60 | 1.36 | 5/12 | 23.90 | $102.62 | $960.79 | $928.56 | 4 |

## Rows on ZEC — test half (2026-11-16..2026-12-23)

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff ratio | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) target 1.5R (1.5 times risk) | 140 | 37.9% | $17.40 | -$13.50 | 1.29 | 0/8 | - | -$252.15 | $951.53 | $684.46 | 6 |
| 2) target 2R (2 times risk) | 130 | 30.0% | $24.28 | -$13.12 | 1.85 | 0/8 | - | -$246.83 | $955.82 | $630.46 | 7 |
| 3) half at 1R, stop to entry, trail rest 1% from high | 144 | 51.4% | $10.99 | -$13.68 | 0.80 | 0/8 | - | -$144.55 | $955.45 | $767.43 | 7 |
| 4) no target, stop to entry at +1%, exit on close below zone | 88 | 0.0% | - | -$5.43 | - | 0/8 | - | -$477.78 | $959.34 | $514.11 | 7 |
| 5) row 3 + skip if stop distance > 0.6% | 5 | 40.0% | $11.69 | -$5.76 | 2.03 | 0/8 | - | $6.09 | $981.21 | $981.21 | 0 |
| 6) best exit r1-r5 + daily 50-day filter | 0 | 0.0% | - | - | - | 0/8 | - | $0.00 | $1,000.00 | $1,000.00 | 0 |
| Keeper — ZEC test | 234 | 45.3% | $14.40 | -$10.60 | 1.36 | 2/8 | 5.08 | $169.95 | $962.15 | $862.23 | 6 |

## Rows on ZEC — whole year (2026-01-01..2026-12-23)

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff ratio | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1) target 1.5R (1.5 times risk) | 1073 | 37.7% | $17.21 | -$12.48 | 1.38 | 7/72 | 13.23 | -$1,365.39 | $921.58 | -$428.78 | 63 |
| 2) target 2R (2 times risk) | 1009 | 31.4% | $23.82 | -$12.42 | 1.92 | 11/72 | 18.73 | -$1,040.86 | $918.93 | -$142.67 | 59 |
| 3) half at 1R, stop to entry, trail rest 1% from high | 1134 | 47.7% | $10.22 | -$12.39 | 0.82 | 1/72 | 29.74 | -$1,816.01 | $916.96 | -$904.03 | 69 |
| 4) no target, stop to entry at +1%, exit on close below zone | 109 | 0.9% | $2,779.87 | -$5.22 | 532.54 | 2/72 | 133.56 | $2,216.31 | $923.65 | $421.61 | 69 |
| 5) row 3 + skip if stop distance > 0.6% | 98 | 45.9% | $5.35 | -$5.93 | 0.90 | 0/72 | - | -$73.38 | $940.99 | $901.74 | 57 |
| 6) best exit r1-r5 + daily 50-day filter | 47 | 44.7% | $6.04 | -$5.87 | 1.03 | 0/72 | - | -$25.74 | $966.77 | $965.04 | 30 |
| Keeper — ZEC whole year | 1078 | 45.8% | $14.40 | -$10.57 | 1.36 | 36/72 | 17.76 | $939.22 | $957.37 | $751.04 | 36 |

- **Row 6 filter counts on ZEC:** tune kept 8/16 entries, test kept 0/5 entries, whole kept 49/103 entries.
- **Row 6 test half:** the daily 50-day filter blocked every ZEC entry in the test half (daily close stayed below its 50-day average), so row 6 took 0 trades on the test half.

## Best row (6) best exit r1-r5 + daily 50-day filter) on all 13 coins, whole year

| Row | Trades | Win rate | Avg win $ | Avg loss $ | Payoff ratio | Passes/starts | Median days to pass | Net $ | Worst balance starts $ | Worst balance full $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| r6 — ADAUSD | 65 | 53.8% | $5.02 | -$5.83 | 0.86 | 0/72 | - | $0.90 | $964.33 | $939.14 | 28 |
| r6 — AVAXUSD | 39 | 51.3% | $4.79 | -$5.56 | 0.86 | 0/72 | - | -$9.74 | $963.87 | $963.68 | 47 |
| r6 — BTCUSD | 114 | 33.3% | $4.25 | -$5.04 | 0.84 | 0/72 | - | -$221.90 | $960.32 | $776.60 | 54 |
| r6 — ETHUSD | 129 | 49.6% | $4.72 | -$5.15 | 0.92 | 0/72 | - | -$32.61 | $961.58 | $964.41 | 45 |
| r6 — HYPEUSD | 100 | 42.0% | $5.64 | -$5.50 | 1.03 | 0/72 | - | -$81.94 | $963.66 | $916.38 | 53 |
| r6 — NEARUSD | 30 | 40.0% | $4.08 | -$5.80 | 0.70 | 0/72 | - | -$55.43 | $960.04 | $940.49 | 28 |
| r6 — SOLUSD | 105 | 51.4% | $4.07 | -$5.39 | 0.76 | 0/72 | - | -$54.69 | $961.44 | $934.27 | 44 |
| r6 — SUIUSD | 50 | 52.0% | $5.35 | -$5.67 | 0.94 | 0/72 | - | $3.17 | $963.29 | $952.31 | 28 |
| r6 — TAOUSD | 55 | 40.0% | $4.18 | -$5.70 | 0.73 | 0/72 | - | -$96.26 | $955.74 | $894.91 | 56 |
| r6 — TRXUSD | 67 | 56.7% | $5.93 | -$4.80 | 1.24 | 0/72 | - | $85.85 | $939.14 | $998.59 | 16 |
| r6 — UNIUSD | 35 | 51.4% | $5.05 | -$5.97 | 0.85 | 0/72 | - | -$10.64 | $968.43 | $977.96 | 6 |
| r6 — XRPUSD | 69 | 56.5% | $4.56 | -$5.39 | 0.85 | 0/72 | - | $16.18 | $961.22 | $980.55 | 7 |
| r6 — ZECUSD | 47 | 44.7% | $6.04 | -$5.87 | 1.03 | 0/72 | - | -$25.74 | $966.77 | $965.04 | 30 |
| r6 — all 13 combined (one position) | 524 | 46.9% | $4.84 | -$5.42 | 0.89 | 0/72 | - | -$317.40 | $963.77 | $680.93 | 60 |
| Keeper — ZEC whole year (same tape) | 1078 | 45.8% | $14.40 | -$10.57 | 1.36 | 36/72 | 17.76 | $939.22 | $957.37 | $751.04 | 36 |

- **Top three coins by passes then net:** TRXUSD, XRPUSD, SUIUSD.
  1. TRXUSD: 0/72 passes, median - days, net $85.85, win rate 56.7%, payoff 1.2354, floor touches 16.
  2. XRPUSD: 0/72 passes, median - days, net $16.18, win rate 56.5%, payoff 0.846, floor touches 7.
  3. SUIUSD: 0/72 passes, median - days, net $3.17, win rate 52.0%, payoff 0.9436, floor touches 28.

## Plain answer

- **Profit:** No row turns the 57.9% win rate into a dependable profit. On the whole year only row 4 is net positive ($2,216.31), and that comes from **1 win in 109 trades** (average win $2,779.87). Row 4 made 0.0% wins on tune and 0.0% wins on test and lost there (-$706.33 tune, -$477.78 test). Rows 1-3, 5 and 6 all have negative whole-year net. Tune-half positive net rows: none; test-half positive net rows: r5 (r5 test is $6.09 on 5 trades).
- **Keeps the most of each win:** row 4 (no target) has the biggest average win and payoff on the whole year ($2,779.87, 532.54x), but that is one outlier runner in 109 trades (win rate 0.9%). Among rows with a normal win sample, **row 2 (target 2R)** keeps the most per win: average win $23.82, payoff 1.92x; row 1 is $17.21 at 1.38x; row 3 trail gives back wins: average win $10.22, payoff 0.82x.
- **Best-row note:** every row had 0 tune-half passes, so the tune rule picked row 5 by net (-$12.32 on 16 trades) and row 6 then edged it by net (-$2.78 on 8 trades). The row-6 sample is thin: 8 tune trades, 0 test trades, 47 whole-year trades.
- **Against the keeper on the whole year:** keeper 36/72 passes, median 17.76 days, net $939.22, payoff 1.3623; best row r6 0/72 passes, net -$25.74.

## Result and what is needed from Anthony

- Result: the POC pullback is recorded as a failure. The demand-zone exit rows are above; no live change was made.
- Need from Anthony: decide whether any row deserves a further round or whether the demand-zone entry is dropped too. No new work started beyond this round.

## Limits

- 5m bars hide the order inside a candle; stop-first on same-bar ties is conservative. For r3 the trail uses the current bar high after the old stop check, and the entry stop is checked before the trail on the half-out bar.
- r4 moves the stop to entry for the bar after the +1% bar (and exits at entry if the same +1% bar falls back to entry).
- Depth on r3/r5 applies each half leg against its own exit bar's volume; on the same-bar half+rest exit the two half legs are checked separately against that bar's volume.
- Selection of row 6 exit and final best row uses the ZEC tune half only; the test half is an out-of-sample check. Whole-year wins include all quarters.

Files: `sweep_out/sequence_demand_variants_rambo.json`, `sequence_demand_variants_2026_12_23.py`, this report.
