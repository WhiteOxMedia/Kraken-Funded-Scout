# Anthony's resistance-flip rule on the fresh tape split (Rocky)

- Created: 2026-12-23T04:01:52+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from `spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).
- Fresh split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 starts); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 starts); whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts). Starts every 5th day.
- Tapes: fresh ZEC and the 13-coin fresh tape are the accepted local Kraken Trades rebuilds (2026-09-21 00:00 to 2026-12-23 01:30 UTC). Whole year joins the old tape (2026-01-01 to 2026-09-20) directly to the fresh tape.

## Choices made before the run

- Swing high: High strictly higher than the two candles before and the two candles after; counts two candles later.
- Resistance level: Two or more swing highs in the last 200 candles with all touches within 0.2% of each other; level = mean of touching swing highs. Touches drop out after 200 candles.
- Flip: Previous close at or below the level and this close more than 0.1% above the level.
- Retest: Later candle low <= level x 1.001 and close above the level.
- Entry: Later candle breaks the retest candle's high: fill at that high, or at the open if it gaps above.
- Stop: Level x 0.997 (0.3% under the level); exit also on a close below the level; stop first on a same-bar tie. Close below the level before entry voids the setup. Entry bar closing below the level exits at that close.
- Target and time cap: None. Stay in until stop or a close below the level.
- Re-entry: After an exit, the level needs a new flip. One position, no swap; lower level first on a tie.
- Fresh start: A fresh start only takes setups whose flip candle is at or after the start minute.
- Time frames: 1 minute, 5 minute, 15 minute candles. Wins = net after spread and depth > 0; average win and loss are net percent per trade.

## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)

| Time frame | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | 42 | 0 | 42 | 0.0% | - | -0.97 | 0/12 | - | -$406.10 | $588.83 | 11 |
| 5m | 67 | 0 | 67 | 0.0% | - | -0.69 | 0/12 | - | -$462.42 | $537.58 | 12 |
| 1m | 174 | 0 | 174 | 0.0% | - | -0.45 | 0/12 | - | -$790.09 | $209.78 | 12 |
| Keeper (1m fast rule) | 100 | 46 | 54 | 46.0% | +1.44 | -1.06 | 5/12 | 14.62 | $89.63 | $928.56 | 6 |

## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a setting)

| Time frame | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | 33 | 0 | 33 | 0.0% | - | -1.27 | 0/8 | - | -$418.40 | $578.02 | 6 |
| 5m | 75 | 0 | 75 | 0.0% | - | -0.90 | 0/8 | - | -$673.38 | $322.10 | 8 |
| 1m | 73 | 0 | 73 | 0.0% | - | -0.49 | 0/8 | - | -$354.95 | $640.66 | 8 |
| Keeper (1m fast rule) | 276 | 141 | 135 | 51.1% | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 |

## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)

| Time frame | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | 128 | 0 | 128 | 0.0% | - | -1.07 | 0/72 | - | -$1,365.61 | -$369.18 | 71 |
| 5m | 229 | 0 | 229 | 0.0% | - | -0.63 | 0/72 | - | -$1,431.94 | -$436.46 | 71 |
| 1m | 451 | 0 | 451 | 0.0% | - | -0.44 | 0/72 | - | -$1,993.15 | -$997.53 | 72 |
| Keeper (1m fast rule) | 1236 | 592 | 644 | 47.9% | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 |

- **Best time frame by the ZEC tune half:** **15-minute**. Tune 0/12 passes, -$406.10 on 42 trades, 11 floor touches. Test 0/8 passes, -$418.40 on 33 trades, worst balance $578.02, 6 floor touches. Whole year 0/72 passes, -$1,365.61 on 128 trades, worst balance -$369.18, 71 floor touches.

## 4. Level detection and entry funnel (ZECUSD)

| Time frame / half | Swing highs | Levels formed | Flips | Flips voided before retest | Retests | Retests voided before entry | Entry candidates | Selected trades |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m tune | 730 | 190 | 499 | 198 | 280 | 126 | 151 | 42 |
| 15m test | 491 | 126 | 333 | 121 | 180 | 83 | 96 | 33 |
| 15m whole | 4732 | 1202 | 3267 | 1276 | 1741 | 742 | 982 | 128 |
| 5m tune | 2253 | 521 | 1401 | 468 | 837 | 384 | 446 | 67 |
| 5m test | 1504 | 364 | 1003 | 372 | 550 | 237 | 311 | 75 |
| 5m whole | 14132 | 3332 | 8968 | 3283 | 4977 | 2172 | 2768 | 229 |
| 1m tune | 10593 | 1801 | 3466 | 925 | 2310 | 979 | 1327 | 174 |
| 1m test | 6992 | 1330 | 2917 | 879 | 1827 | 791 | 1031 | 73 |
| 1m whole | 56482 | 10382 | 21578 | 6658 | 13286 | 5630 | 7599 | 451 |

| Time frame / half | Avg win % | Avg loss % | Win rate | Outcomes | Avg hold h | Avg stop under entry % |
|---|---:|---:|---:|---|---:|---:|
| 15m test | - | -1.27 | 0.0% | stop 22, close below level 11 | 12.7 | 1.28 |
| 15m whole | - | -1.07 | 0.0% | stop 80, close below level 48 | 54.2 | 1.09 |
| 5m test | - | -0.90 | 0.0% | stop 43, close below level 32 | 7.6 | 0.93 |
| 5m whole | - | -0.63 | 0.0% | stop 87, close below level 142 | 32.9 | 0.68 |
| 1m test | - | -0.49 | 0.0% | stop 12, close below level 61 | 11.0 | 0.60 |
| 1m whole | - | -0.44 | 0.0% | stop 71, close below level 380 | 17.3 | 0.56 |

## 5. All 13 contest coins — whole year with the best time frame

- Best time frame applied to every coin: **15-minute**.

| Coin | Trades | Wins | Losses | Win rate | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| TRXUSD | 10 | 0 | 10 | 0.0% | - | -0.40 | 0/72 | - | -$39.76 | $957.30 | 59 |
| TAOUSD | 27 | 0 | 27 | 0.0% | - | -1.02 | 0/72 | - | -$275.90 | $723.60 | 71 |
| XRPUSD | 79 | 0 | 79 | 0.0% | - | -0.64 | 0/72 | - | -$503.10 | $494.87 | 70 |
| ETHUSD | 71 | 0 | 71 | 0.0% | - | -0.72 | 0/72 | - | -$513.62 | $483.78 | 71 |
| SOLUSD | 95 | 0 | 95 | 0.0% | - | -0.69 | 0/72 | - | -$659.62 | $336.66 | 72 |
| BTCUSD | 99 | 0 | 99 | 0.0% | - | -0.68 | 0/72 | - | -$672.03 | $327.96 | 72 |
| ADAUSD | 123 | 0 | 123 | 0.0% | - | -0.75 | 0/72 | - | -$924.16 | $72.74 | 70 |
| NEARUSD | 127 | 0 | 127 | 0.0% | - | -0.80 | 0/72 | - | -$1,010.66 | -$12.41 | 71 |
| SUIUSD | 130 | 0 | 130 | 0.0% | - | -0.78 | 0/72 | - | -$1,013.43 | -$14.11 | 70 |
| HYPEUSD | 122 | 0 | 122 | 0.0% | - | -0.97 | 0/72 | - | -$1,187.09 | -$190.94 | 70 |
| AVAXUSD | 191 | 0 | 191 | 0.0% | - | -0.67 | 0/72 | - | -$1,274.54 | -$275.08 | 70 |
| ZECUSD | 128 | 0 | 128 | 0.0% | - | -1.07 | 0/72 | - | -$1,365.61 | -$369.18 | 71 |
| UNIUSD | 164 | 0 | 164 | 0.0% | - | -0.86 | 0/72 | - | -$1,415.49 | -$420.42 | 71 |

- **Best three coins by passes:** 1. TRXUSD 0/72 passes, -$39.76, 59 floor touches, 10 trades, worst balance $957.30; 2. TAOUSD 0/72 passes, -$275.90, 71 floor touches, 27 trades, worst balance $723.60; 3. XRPUSD 0/72 passes, -$503.10, 70 floor touches, 79 trades, worst balance $494.87.

## 6. Verdict: does it beat the keeper? Is the level detection or the entry at fault?

- **Plain answer:** No, the best setting does not beat the keeper on the tune half. It does not beat the keeper on the test half. It does not beat the keeper on the whole year.
- Test half: resistance flip 15m 0/8 passes, -$418.40, 6 floor touches, worst balance $578.02, 33 trades. Keeper 3/8 passes, $598.17, 5 floor touches, worst balance $903.08, 276 trades.
- Whole year: resistance flip 15m 0/72 passes, -$1,365.61, 71 floor touches, worst balance -$369.18, 128 trades. Keeper 35/72 passes, $1,684.86, 37 floor touches, worst balance $735.13, 1236 trades.
- Level detection numbers (whole year, 15m): 4,732 swing highs, 1,202 levels formed, 3,267 flips, 1,741 retests (53.3% of flips), 1,276 flips voided before a retest, 982 entry candidates (30.1% of flips), 128 selected trades after the no-swap slot rule.
- Entry numbers (whole year, 15m): win rate 0.0% (0/128), average win -%, average loss -1.07%, exits stop 80 / close below level 48, average hold 54.2 hours. Test half win rate 0.0% (0/33), average win -%, average loss -1.27%.
- **Diagnosis:** neither the level detection nor the entry is the main fault; the exit rule is. The rule buys above the level (break of the retest candle's high) and every exit is below the level (a close below the level, or the stop 0.3% under the level). So no closed trade can finish above entry. On the whole year, 0 of 128 ZECUSD 15m trades exited above entry; all 128 were losses. The level detection works: 1,202 levels formed, 3,267 flips, 1,741 retests (53.3% of flips), and 982 entry candidates (30.1% of flips). The entry also found upward moves: average best run-up after entry 5.96%, with 91 of 128 trades at least +0.5% above entry and 65 at least +1.0% above entry, before giving it back at the below-level exit. With no target and only a below-level exit, the rule cannot keep any gain.

## Limits

- The 3 ZEC time frames are picked on the 56-day tune half (12 starts); the test half (37.06 days, 8 starts) is the only out-of-sample check. Whole-year starts share overlapping days.
- Swing highs are confirmed two candles after the high, so a level uses only information available at the bar. Touches drop out after 200 candles.
- Positions still open at tape end are not closed and not counted.
- The full-walk worst balance keeps the $1,000 slot through every trade, even when the balance falls below $970; contest floor touches, passes and median days stop at the floor. Average win is '-' in the tables because there are no winning trades.
- Depth uses bar volume; 5m/15m volume is the sum of valid 1m volume in the bucket. Stop fills at the stop level, not at a worse gap price.
- The 13-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes).
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_anthony_resistance_flip_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_resistance_flip_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_RESISTANCE_FLIP_2026_12_23.md` — this report.
