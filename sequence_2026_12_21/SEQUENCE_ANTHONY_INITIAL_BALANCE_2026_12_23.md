# Anthony's Initial Balance rule: 1m and 5m on ZEC, BTC, ETH, SOL (Rocky)

- Created: 2026-12-23T04:46:35+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from `spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).
- Fresh period 2026-09-21 00:00 to 2026-12-23 01:30 UTC (93.0625 days, 19 starts every 5th day); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Daily history for fresh comes from the whole tape (old tape from 2026-01-01).

## Choices made before the run

- IB: 9:30-10:30 New York time each calendar day, 1m and 5m bars; America/New_York with DST; IB high/low from bars starting in [9:30,10:30) ET; mid=(high+low)/2; no bar in window -> no IB, day skipped.
- Day filter: Skip whole ET day if IB width > 20-day average UTC daily high-low range; average of 20 completed UTC days before session UTC day; fewer than 20 -> skip.
- Breakdown: First candle after 10:30 ET on that ET date with close < IB low. One setup attempt per ET date; leg low = lowest low from breakdown through retest, extended by completed bars before entry (entry bar low excluded for stop, no lookahead).
- Running out of steam: New low below leg low resets stall count. Two consecutive candles with no new low below leg low must pass; at least one has lower wick > 0 and >= 0.5 x body. Fail the pair -> day setup void. New low after steam before back-to-value resets steam.
- Back to value: Later candle strictly after steam bar closes above IB low; new low before that returns to steam tracking.
- Retest: Later same-ET-date candle with low in [IB low x 0.999, IB low x 1.001] and close > IB low. Close below IB low before retest voids day.
- Entry: First later candle with high > retest high; buy at retest high or gap open; close below IB low before entry voids; setup not carried to next ET date; one position, no swap; position may hold overnight.
- Stop: Leg low x 0.999; stop first on same-bar tie with target, including entry bar.
- Targets: IB mid of same ET date, or 1:2 reward = entry + 2 x (entry - stop). IB mid <= entry is skipped.
- Contest: $1,000 start, +12% target, -3% floor, worst open mark and realised close, full $1,000 slot, one position no swap, spread and depth, stop fills at stop, target at target; open at tape end not counted.
- Starts: Fresh 2026-09-21 00:00 to 2026-12-23 01:30 UTC: 19 starts every 5th day (0..90). Whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC: 72 starts. Fresh starts take only setups whose retest candle is at or after start minute. Daily history for fresh from whole tape.
- Versions: 1m and 5m x targets IB mid and 1:2 = 4 rows, run on ZEC first, then BTC, ETH, SOL, fresh and whole year; keeper on same tape and starts.
- Days with setup = ET dates where a retest candle formed (setup ready); Trades = closed trades selected from start day 0. IB mid target = whether the row uses the IB mid; Avg target/stop (R) = average target distance divided by stop distance; % target < 1R = share of trades whose target distance is smaller than the stop distance; Targets / stops = closed-trade outcomes.

## 1. ZECUSD — fresh period (2026-09-21 to 2026-12-23)

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 18 | 11 | 8 | 3 | 72.7% | +0.97 | -0.60 | 0/19 | - | $59.75 | $996.67 | 0 | yes | 1.69 | 45.5 | 8 / 3 |
| 1m, 1:2 reward | 18 | 11 | 5 | 6 | 45.5% | +1.65 | -2.16 | 0/19 | - | -$47.09 | $937.58 | 5 | no | 2.00 | 0.0 | 5 / 6 |
| 5m, IB mid | 14 | 8 | 5 | 3 | 62.5% | +0.41 | -1.18 | 0/19 | - | -$14.84 | $964.29 | 4 | yes | 0.36 | 100.0 | 6 / 2 |
| 5m, 1:2 reward | 14 | 10 | 4 | 6 | 40.0% | +2.96 | -3.09 | 0/19 | - | -$66.87 | $867.82 | 16 | no | 2.00 | 0.0 | 4 / 6 |
| Keeper (1m fast rule) | - | 376 | 187 | 189 | 49.7% | +1.44 | -1.06 | 5/19 | 14.62 | $687.80 | $928.56 | 14 | - | - | - | - |

## 2. ZECUSD — whole year (2026-01-01 to 2026-12-23)

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 32 | 17 | 12 | 5 | 70.6% | +0.89 | -0.60 | 0/72 | - | $77.49 | $982.03 | 0 | yes | 1.38 | 52.9 | 12 / 5 |
| 1m, 1:2 reward | 32 | 18 | 7 | 11 | 38.9% | +1.58 | -1.78 | 0/72 | - | -$85.78 | $898.89 | 58 | no | 2.00 | 0.0 | 7 / 11 |
| 5m, IB mid | 43 | 22 | 14 | 8 | 63.6% | +0.36 | -1.55 | 0/72 | - | -$73.01 | $906.12 | 52 | yes | 0.46 | 90.9 | 15 / 7 |
| 5m, 1:2 reward | 43 | 26 | 9 | 17 | 34.6% | +2.29 | -2.64 | 0/72 | - | -$242.94 | $691.75 | 68 | no | 2.00 | 0.0 | 9 / 17 |
| Keeper (1m fast rule) | - | 1236 | 592 | 644 | 47.9% | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 | - | - | - | - |

## 3. BTCUSD, ETHUSD, SOLUSD — fresh period (2026-09-21 to 2026-12-23)

### BTCUSD — fresh period

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 17 | 10 | 3 | 7 | 30.0% | +0.41 | -0.58 | 0/19 | - | -$28.23 | $971.12 | 1 | yes | 1.00 | 50.0 | 3 / 7 |
| 1m, 1:2 reward | 17 | 10 | 3 | 7 | 30.0% | +1.00 | -0.58 | 0/19 | - | -$10.37 | $988.98 | 1 | no | 2.00 | 0.0 | 3 / 7 |
| 5m, IB mid | 20 | 10 | 5 | 5 | 50.0% | +0.53 | -0.79 | 0/19 | - | -$13.17 | $980.55 | 0 | yes | 0.69 | 80.0 | 5 / 5 |
| 5m, 1:2 reward | 20 | 11 | 4 | 7 | 36.4% | +2.28 | -0.89 | 0/19 | - | $28.88 | $985.71 | 0 | no | 2.00 | 0.0 | 4 / 7 |
| Keeper (1m fast rule) | - | 31 | 13 | 18 | 41.9% | +1.50 | -1.00 | 0/19 | - | $14.94 | $997.77 | 1 | - | - | - | - |

### ETHUSD — fresh period

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 27 | 18 | 13 | 5 | 72.2% | +0.70 | -0.54 | 0/19 | - | $63.71 | $998.25 | 0 | yes | 1.14 | 61.1 | 13 / 5 |
| 1m, 1:2 reward | 27 | 18 | 6 | 12 | 33.3% | +1.27 | -0.84 | 0/19 | - | -$24.07 | $938.65 | 11 | no | 2.00 | 0.0 | 6 / 12 |
| 5m, IB mid | 24 | 19 | 15 | 4 | 79.0% | +0.40 | -0.81 | 0/19 | - | $27.55 | $993.89 | 0 | yes | 0.51 | 84.2 | 15 / 4 |
| 5m, 1:2 reward | 21 | 17 | 5 | 12 | 29.4% | +2.21 | -1.32 | 0/19 | - | -$47.95 | $925.83 | 15 | no | 2.00 | 0.0 | 5 / 12 |
| Keeper (1m fast rule) | - | 30 | 18 | 12 | 60.0% | +1.45 | -1.01 | 12/19 | 48.39 | $140.74 | $983.12 | 1 | - | - | - | - |

### SOLUSD — fresh period

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 20 | 14 | 9 | 5 | 64.3% | +0.51 | -0.34 | 0/19 | - | $29.08 | $993.98 | 0 | yes | 1.06 | 64.3 | 9 / 5 |
| 1m, 1:2 reward | 20 | 14 | 6 | 8 | 42.9% | +1.11 | -0.40 | 0/19 | - | $34.64 | $992.97 | 0 | no | 2.00 | 0.0 | 6 / 8 |
| 5m, IB mid | 20 | 12 | 11 | 1 | 91.7% | +0.30 | -0.80 | 0/19 | - | $24.72 | $991.36 | 0 | yes | 0.48 | 91.7 | 11 / 1 |
| 5m, 1:2 reward | 20 | 13 | 3 | 10 | 23.1% | +1.43 | -1.00 | 0/19 | - | -$57.09 | $941.82 | 12 | no | 2.00 | 0.0 | 3 / 10 |
| Keeper (1m fast rule) | - | 35 | 13 | 22 | 37.1% | +1.44 | -0.94 | 0/19 | - | -$20.32 | $960.57 | 13 | - | - | - | - |

## 4. BTCUSD, ETHUSD, SOLUSD — whole year (2026-01-01 to 2026-12-23)

### BTCUSD — whole year

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 46 | 31 | 16 | 15 | 51.6% | +0.31 | -0.47 | 0/72 | - | -$20.85 | $978.49 | 12 | yes | 0.96 | 61.3 | 16 / 15 |
| 1m, 1:2 reward | 46 | 31 | 13 | 18 | 41.9% | +0.78 | -0.49 | 0/72 | - | $14.67 | $981.44 | 1 | no | 2.00 | 0.0 | 13 / 18 |
| 5m, IB mid | 60 | 39 | 25 | 14 | 64.1% | +0.29 | -0.67 | 0/72 | - | -$20.94 | $972.79 | 4 | yes | 0.51 | 94.9 | 25 / 14 |
| 5m, 1:2 reward | 59 | 42 | 17 | 25 | 40.5% | +1.54 | -0.64 | 8/72 | 324.80 | $101.44 | $998.93 | 8 | no | 2.00 | 0.0 | 17 / 25 |
| Keeper (1m fast rule) | - | 51 | 20 | 31 | 39.2% | +1.40 | -1.00 | 0/72 | - | -$30.18 | $932.09 | 27 | - | - | - | - |

### ETHUSD — whole year

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 60 | 33 | 21 | 12 | 63.6% | +0.50 | -0.70 | 0/72 | - | $21.41 | $949.14 | 25 | yes | 1.03 | 63.6 | 21 / 12 |
| 1m, 1:2 reward | 60 | 33 | 10 | 23 | 30.3% | +1.17 | -0.75 | 0/72 | - | -$54.40 | $908.32 | 63 | no | 2.00 | 0.0 | 10 / 23 |
| 5m, IB mid | 58 | 38 | 27 | 11 | 71.0% | +0.36 | -1.06 | 0/72 | - | -$18.12 | $948.23 | 16 | yes | 0.50 | 84.2 | 27 / 11 |
| 5m, 1:2 reward | 56 | 41 | 12 | 29 | 29.3% | +2.11 | -1.15 | 0/72 | - | -$79.00 | $894.78 | 55 | no | 2.00 | 0.0 | 12 / 29 |
| Keeper (1m fast rule) | - | 121 | 67 | 54 | 55.4% | +1.45 | -0.96 | 61/72 | 75.88 | $453.78 | $973.09 | 5 | - | - | - | - |

### SOLUSD — whole year

| Row | Days with setup | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | IB mid target | Avg target/stop (R) | % target < 1R | Targets / stops |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1m, IB mid | 55 | 38 | 19 | 19 | 50.0% | +0.47 | -0.60 | 0/72 | - | -$25.04 | $933.25 | 8 | yes | 1.03 | 60.5 | 19 / 19 |
| 1m, 1:2 reward | 54 | 38 | 12 | 26 | 31.6% | +1.29 | -0.61 | 0/72 | - | -$4.69 | $928.28 | 10 | no | 2.00 | 0.0 | 12 / 26 |
| 5m, IB mid | 73 | 39 | 26 | 13 | 66.7% | +0.30 | -0.88 | 0/72 | - | -$35.72 | $911.76 | 31 | yes | 0.43 | 97.4 | 27 / 12 |
| 5m, 1:2 reward | 71 | 41 | 12 | 29 | 29.3% | +1.85 | -1.14 | 0/72 | - | -$108.86 | $890.04 | 65 | no | 2.00 | 0.0 | 12 / 29 |
| Keeper (1m fast rule) | - | 124 | 48 | 76 | 38.7% | +1.47 | -0.94 | 6/72 | 178.38 | -$6.99 | $880.50 | 24 | - | - | - | - |

## 5. Day and entry funnel

| Coin / period / row | Days total | IB days | Skip wide IB | Skip no 20d range | Breakdown days | Steam-out days | Back-to-value days | Days with setup | Days with entry | Void no steam | Void close before retest | Void close before entry | Target below entry skips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ZECUSD fresh 1m, IB mid | 94 | 93 | 0 | 0 | 74 | 33 | 32 | 18 | 11 | 41 | 13 | 7 | 0 |
| ZECUSD fresh 1m, 1:2 reward | 94 | 93 | 0 | 0 | 73 | 33 | 32 | 18 | 11 | 40 | 13 | 7 | 0 |
| ZECUSD fresh 5m, IB mid | 94 | 93 | 0 | 0 | 72 | 33 | 31 | 14 | 8 | 38 | 10 | 4 | 2 |
| ZECUSD fresh 5m, 1:2 reward | 94 | 93 | 0 | 0 | 71 | 34 | 32 | 14 | 10 | 36 | 11 | 4 | 0 |
| ZECUSD whole 1m, IB mid | 357 | 356 | 0 | 20 | 247 | 62 | 61 | 32 | 17 | 185 | 26 | 14 | 1 |
| ZECUSD whole 1m, 1:2 reward | 357 | 356 | 0 | 20 | 246 | 61 | 60 | 32 | 18 | 185 | 25 | 14 | 0 |
| ZECUSD whole 5m, IB mid | 357 | 356 | 0 | 20 | 239 | 88 | 86 | 43 | 22 | 149 | 32 | 17 | 4 |
| ZECUSD whole 5m, 1:2 reward | 357 | 356 | 0 | 20 | 238 | 89 | 87 | 43 | 26 | 147 | 33 | 17 | 0 |
| BTCUSD fresh 1m, IB mid | 94 | 93 | 2 | 0 | 72 | 24 | 24 | 17 | 10 | 48 | 7 | 7 | 0 |
| BTCUSD fresh 1m, 1:2 reward | 94 | 93 | 2 | 0 | 72 | 24 | 24 | 17 | 10 | 48 | 7 | 7 | 0 |
| BTCUSD fresh 5m, IB mid | 94 | 93 | 2 | 0 | 71 | 33 | 29 | 20 | 10 | 37 | 8 | 9 | 1 |
| BTCUSD fresh 5m, 1:2 reward | 94 | 93 | 2 | 0 | 71 | 33 | 29 | 20 | 11 | 37 | 8 | 9 | 0 |
| BTCUSD whole 1m, IB mid | 357 | 356 | 9 | 20 | 231 | 65 | 62 | 46 | 31 | 166 | 15 | 15 | 0 |
| BTCUSD whole 1m, 1:2 reward | 357 | 356 | 9 | 20 | 231 | 65 | 62 | 46 | 31 | 166 | 15 | 15 | 0 |
| BTCUSD whole 5m, IB mid | 357 | 356 | 9 | 20 | 225 | 97 | 89 | 60 | 39 | 127 | 23 | 16 | 4 |
| BTCUSD whole 5m, 1:2 reward | 357 | 356 | 9 | 20 | 222 | 97 | 89 | 59 | 42 | 124 | 23 | 16 | 0 |
| ETHUSD fresh 1m, IB mid | 94 | 93 | 2 | 0 | 73 | 34 | 34 | 27 | 18 | 39 | 5 | 9 | 0 |
| ETHUSD fresh 1m, 1:2 reward | 94 | 93 | 2 | 0 | 72 | 34 | 34 | 27 | 18 | 38 | 5 | 9 | 0 |
| ETHUSD fresh 5m, IB mid | 94 | 93 | 2 | 0 | 69 | 34 | 32 | 24 | 19 | 35 | 8 | 5 | 0 |
| ETHUSD fresh 5m, 1:2 reward | 94 | 93 | 2 | 0 | 64 | 31 | 28 | 21 | 17 | 33 | 7 | 4 | 0 |
| ETHUSD whole 1m, IB mid | 357 | 356 | 5 | 20 | 229 | 83 | 81 | 60 | 33 | 146 | 18 | 27 | 0 |
| ETHUSD whole 1m, 1:2 reward | 357 | 356 | 5 | 20 | 228 | 83 | 81 | 60 | 33 | 145 | 18 | 27 | 0 |
| ETHUSD whole 5m, IB mid | 357 | 356 | 5 | 20 | 217 | 89 | 82 | 58 | 38 | 126 | 21 | 16 | 4 |
| ETHUSD whole 5m, 1:2 reward | 357 | 356 | 5 | 20 | 212 | 86 | 78 | 56 | 41 | 124 | 20 | 15 | 0 |
| SOLUSD fresh 1m, IB mid | 94 | 93 | 2 | 0 | 73 | 26 | 26 | 20 | 14 | 47 | 6 | 6 | 0 |
| SOLUSD fresh 1m, 1:2 reward | 94 | 93 | 2 | 0 | 73 | 26 | 26 | 20 | 14 | 47 | 6 | 6 | 0 |
| SOLUSD fresh 5m, IB mid | 94 | 93 | 2 | 0 | 72 | 34 | 32 | 20 | 12 | 37 | 10 | 7 | 1 |
| SOLUSD fresh 5m, 1:2 reward | 94 | 93 | 2 | 0 | 70 | 34 | 32 | 20 | 13 | 35 | 10 | 7 | 0 |
| SOLUSD whole 1m, IB mid | 357 | 356 | 3 | 20 | 235 | 81 | 81 | 55 | 38 | 154 | 24 | 17 | 0 |
| SOLUSD whole 1m, 1:2 reward | 357 | 356 | 3 | 20 | 235 | 80 | 80 | 54 | 38 | 155 | 24 | 16 | 0 |
| SOLUSD whole 5m, IB mid | 357 | 356 | 3 | 20 | 227 | 115 | 108 | 73 | 39 | 111 | 30 | 29 | 4 |
| SOLUSD whole 5m, 1:2 reward | 357 | 356 | 3 | 20 | 221 | 113 | 106 | 71 | 41 | 107 | 30 | 29 | 0 |

## 6. Verdict: does it beat the keeper? Is the entry or the target at fault?

- **Plain answer: no overall.** It does not beat the keeper where the keeper works (ZEC and ETH). ZEC fresh best row: 0/19 passes, $59.75; keeper 5/19, $687.80. ZEC whole best row: 0/72, $77.49; keeper 35/72, $1,684.86. ETH fresh best row: 0/19, $63.71; keeper 12/19, $140.74. ETH whole best row: 0/72, $21.41; keeper 61/72, $453.78.
- **Where it beats the keeper:** only where the keeper fails. BTC whole best row is 5m 1:2: 8/72 passes, $101.44, 42 trades, 59 setup days, 8 floor touches, worst $998.93; keeper 0/72, -$30.18, 51 trades, 27 floor touches, worst $932.09. BTC fresh best row is 5m 1:2: 0/19, $28.88 vs keeper 0/19, $14.94. SOL fresh best row is 1m 1:2: 0/19, $34.64 vs keeper 0/19, -$20.32. SOL whole best row is 1m 1:2: 0/72, -$4.69 vs keeper 6/72, -$6.99. So the only row that beats a keeper on passes is BTC whole 5m 1:2, 8/72 against 0/72; 8/72 is still weak.
- **Target at fault on 5m IB mid:** the IB mid target sits inside the stop distance almost every time. Across all coins and both periods, 5m IB mid average target/stop is 0.36-0.69R and 80.0-100.0% of those trades have target below 1R. Examples: ZEC fresh 5m IB mid wins 6/8 (62.5%) but needs 74.2%, net -$14.84; ZEC whole 5m IB mid wins 15/22 (63.6%) but needs 81.0%, net -$73.01; ETH fresh 5m IB mid wins 15/19 (79.0%) but nets only +$27.55; SOL fresh 5m IB mid wins 11/12 (91.7%) but nets only +$24.72. On 1m IB mid the target is better sized (0.96-1.69R; 45.5-64.3% below 1R), so the target is not the main fault there.
- **Entry at fault too:** on ZEC 1m IB mid wins 8/11 (72.7%) fresh and 12/17 (70.6%) whole, with average win +0.97%/+0.89% against average loss -0.60%/-0.60%, but only 11 and 17 trades in 93 and 356 days. The funnel explains the low count: ZEC fresh 74 breakdown days -> 33 steam-out -> 32 back-to-value -> 18 setup days -> 11 entries (14.9% of breakdowns); ZEC whole 247 breakdown days -> 62 steam-out -> 61 back-to-value -> 32 setup days -> 17 entries (6.9%); 185 of 247 whole-year 1m breakdowns void at the steam-out step. The keeper takes 376 trades fresh and 1,236 whole.
- **1:2 reward does not fix the entry:** it sets R to 2.00, but the win rate falls below break-even on ZEC and ETH: ZEC fresh 1m 1:2 wins 5/11 (45.5%) vs 56.7% needed, whole 7/18 (38.9%) vs 53.1%; ZEC fresh 5m 1:2 4/10 (40.0%) vs 51.1%; ETH fresh 5m 1:2 5/17 (29.4%) vs 37.4%; SOL whole 5m 1:2 12/41 (29.3%) vs 38.1%. The only exception is BTC whole 5m 1:2: 8/72 passes, +$101.44, 17 targets against 25 stops (40.5% wins vs 29.4% break-even).
- **What to tell Anthony:** the 9:30-10:30 New York clock filter is clean, but the steam-out filter throws away too many breakdowns and the IB mid target is too close on 5m; 1:2 target is better sized but the entry win rate is too low. No rule change: paper test only.
- ZECUSD fresh best row 1m, IB mid: 0/19 passes, $59.75, win rate 72.7% (needs 38.1%), 11 trades, 18 setup days, 0 floor touches, worst $996.67; keeper 5/19, $687.80, 376 trades, 14 floor touches, worst $928.56.
- ZECUSD whole best row 1m, IB mid: 0/72 passes, $77.49, win rate 70.6% (needs 40.0%), 17 trades, 32 setup days, 0 floor touches, worst $982.03; keeper 35/72, $1,684.86, 1236 trades, 37 floor touches, worst $735.13.
- BTCUSD fresh best row 5m, 1:2 reward: 0/19 passes, $28.88, win rate 36.4% (needs 28.1%), 11 trades, 20 setup days, 0 floor touches, worst $985.71; keeper 0/19, $14.94, 31 trades, 1 floor touches, worst $997.77.
- BTCUSD whole best row 5m, 1:2 reward: 8/72 passes, $101.44, win rate 40.5% (needs 29.4%), 42 trades, 59 setup days, 8 floor touches, worst $998.93; keeper 0/72, -$30.18, 51 trades, 27 floor touches, worst $932.09.
- ETHUSD fresh best row 1m, IB mid: 0/19 passes, $63.71, win rate 72.2% (needs 43.6%), 18 trades, 27 setup days, 0 floor touches, worst $998.25; keeper 12/19, $140.74, 30 trades, 1 floor touches, worst $983.12.
- ETHUSD whole best row 1m, IB mid: 0/72 passes, $21.41, win rate 63.6% (needs 58.2%), 33 trades, 60 setup days, 25 floor touches, worst $949.14; keeper 61/72, $453.78, 121 trades, 5 floor touches, worst $973.09.
- SOLUSD fresh best row 1m, 1:2 reward: 0/19 passes, $34.64, win rate 42.9% (needs 26.4%), 14 trades, 20 setup days, 0 floor touches, worst $992.97; keeper 0/19, -$20.32, 35 trades, 13 floor touches, worst $960.57.
- SOLUSD whole best row 1m, 1:2 reward: 0/72 passes, -$4.69, win rate 31.6% (needs 32.2%), 38 trades, 54 setup days, 10 floor touches, worst $928.28; keeper 6/72, -$6.99, 124 trades, 24 floor touches, worst $880.50.

## Limits

- IB uses America/New_York with DST; crypto trades 24h and each ET date's 9:30-10:30 window is used. Days with no bar in the window have no IB and are skipped; partial windows use available bars.
- Day skip uses 20 completed UTC daily high-low ranges before the session UTC day; first 20 UTC days of the whole year lack the average and are skipped; fresh period uses old-tape history and is warm.
- One setup attempt per ET date; after a failed pair, void, or entry the day is done. Setup does not carry to the next ET date. One position, no swap; a position may hold overnight; no time cap.
- Leg low includes the breakdown candle through the retest candle and completed bars before entry; the entry bar low is excluded from the stop (no lookahead). Stop first on same-bar tie, including the entry bar. Stop fills at stop; target fills at target; depth excess sells at bar low.
- Fresh starts only take setups whose retest candle is at or after the start minute. Positions open at tape end are not counted. Whole-year starts share overlapping days. Full-walk worst balance keeps the $1,000 slot even below $970.
- The fresh all-coin tape and fresh ZEC tape are local Kraken Trades rebuilds (same method as the accepted ZEC/UNI tapes).
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_anthony_initial_balance_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_initial_balance_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_INITIAL_BALANCE_2026_12_23.md` — this report.
