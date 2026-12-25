# Anthony's 4/8/16 wick rule on the fresh tape split (Rocky)

- Created: 2026-12-23T03:43:01+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. sent:false. No live rule, paper book, bot, console, Rainforest job or phone push changed. No model file changed.
- Contest path on every run: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot; one position, no swap; coin's own spread from `spread_table.json`; own depth from the tape volume (entry excess at bar high, exit excess at bar low).
- Fresh tape split: tune 2026-09-21 00:00 to 2026-11-16 00:00 UTC (56 days, 12 start days, every 5th day); test 2026-11-16 00:00 to 2026-12-23 01:30 UTC (37.0625 days, 8 start days, every 5th day). Whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days, 72 starts, every 5th day).
- Tapes: fresh ZEC is `fresh_tape_build_zec/race_bars_gap_zec_2026_09_21.npz` (accepted tape for now). Whole year joins the old tape `race_bars_back.npz` (2026-01-01 to 2026-09-20, 263 days) directly to the fresh tape from 2026-09-21 00:00. The 13-coin fresh tape is `fresh_tape_build_all/race_bars_gap_all_2026_09_21.npz`, a local Kraken Trades rebuild of the same window (ZEC and UNI reused from the accepted fresh tapes, the other 11 coins fetched the same way).

## Choices made before the run

- Time frames: 1 minute, 5 minute, 15 minute candles. Averages: EMA and SMA.
- Warning (4 crosses above the other two): Previous closed bar 4 not above both 8 and 16, this closed bar 4 above both 8 and 16.
- Pullback to the 8: Candle low <= 8 x 1.001 (touch or within 0.1%).
- Bullish candle closes at the 8: Close > open and close >= 8.
- Trigger: First pullback candle that closes bullish at the 8 after the warning sets the buy trigger at that candle's high; buy on a later bar when price breaks that high (open if it gaps above).
- Setup cancel: Bar close below the 16 before entry, or a fresh crossover. After an exit, next fresh crossover.
- Stop: 16 value at the entry bar close (fixed); exit also on any bar close below the current 16, stop first on a same-bar tie; if the 16 is not below the entry at the entry-bar close, exit at that close. Stop fills at the stop level.
- Goal and time cap: None. Stay in while price closes above the 16.
- Bars: 1m/5m/15m bars built from valid 1m bars; buckets with no real 1m bar are skipped.
- Wins are net after spread and depth > 0; losses are net <= 0. Average win and loss are net percent per trade.

## 1. ZECUSD — tune half (2026-09-21 to 2026-11-15)

| Time frame | Average | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg stop below entry % | Avg hold h |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | SMA | 91 | 21 | 70 | +2.17 | -0.66 | 3/12 | 18.75 | -$8.35 | $979.62 | 8 | +0.79 | 1.9 |
| 5m | EMA | 354 | 97 | 257 | +1.09 | -0.43 | 2/12 | 12.33 | -$61.93 | $899.17 | 9 | +0.45 | 0.7 |
| 5m | SMA | 312 | 83 | 229 | +1.21 | -0.45 | 1/12 | 4.76 | -$23.31 | $913.83 | 10 | +0.52 | 0.7 |
| 15m | EMA | 112 | 23 | 89 | +1.95 | -0.71 | 0/12 | - | -$185.66 | $811.47 | 10 | +0.76 | 2.0 |
| 1m | SMA | 1541 | 387 | 1154 | +0.52 | -0.24 | 0/12 | - | -$709.73 | $285.24 | 12 | +0.26 | 0.2 |
| 1m | EMA | 1711 | 395 | 1316 | +0.55 | -0.22 | 0/12 | - | -$770.81 | $223.37 | 12 | +0.21 | 0.2 |

## 2. ZECUSD — test half (2026-11-16 to 2026-12-23, never used to pick a setting)

| Time frame | Average | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg stop below entry % | Avg hold h |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m | SMA | 65 | 17 | 48 | +1.34 | -0.79 | 0/8 | - | -$153.21 | $838.95 | 5 | +1.16 | 2.2 |
| 5m | EMA | 229 | 52 | 177 | +1.16 | -0.52 | 1/8 | 6.20 | -$322.92 | $676.48 | 7 | +0.60 | 0.6 |
| 5m | SMA | 194 | 44 | 150 | +1.92 | -0.51 | 1/8 | 2.10 | $77.91 | $747.75 | 7 | +0.67 | 0.6 |
| 15m | EMA | 69 | 19 | 50 | +1.64 | -0.82 | 0/8 | - | -$99.16 | $897.49 | 7 | +1.01 | 1.9 |
| 1m | SMA | 901 | 237 | 664 | +0.79 | -0.29 | 0/8 | - | -$62.22 | $709.02 | 8 | +0.33 | 0.2 |
| 1m | EMA | 1044 | 244 | 800 | +0.75 | -0.28 | 0/8 | - | -$384.92 | $443.01 | 8 | +0.28 | 0.1 |

- **Best setting by the tune half:** **SMA on 15-minute candles**. On the test half it gets 0/8 passes, median - days, net -$153.21 on 65 trades, worst balance $838.95, 5 floor touches.
- No setting had positive tune net. The tune winner has the most tune passes (3/12) and the best tune net (-$8.35); it is picked on the tune half only.

## 3. ZECUSD — whole year (2026-01-01 to 2026-12-23, 72 starts)

| Rule | Time frame | Average | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches | Avg stop below entry % | Avg hold h |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Anthony rule (best on tune) | 15m | SMA | 603 | 166 | 437 | +2.54 | -0.73 | 23/72 | 11.75 | $1,052.45 | $965.36 | 47 | +0.95 | 2.1 |
| Keeper (fast rule) | 1m | - | 1236 | 592 | 644 | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 | - | - |

## 4. Keeper comparison (ZECUSD, same engine)

| Half | Rule | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Test half | Anthony rule (15m SMA) | 65 | 17 | 48 | +1.34 | -0.79 | 0/8 | - | -$153.21 | $838.95 | 5 |
| Test half | Keeper (fast rule) | 276 | 141 | 135 | +1.44 | -1.06 | 3/8 | 2.60 | $598.17 | $903.08 | 5 |
| Whole year | Anthony rule (15m SMA) | 603 | 166 | 437 | +2.54 | -0.73 | 23/72 | 11.75 | $1,052.45 | $965.36 | 47 |
| Whole year | Keeper (fast rule) | 1236 | 592 | 644 | +1.44 | -1.06 | 35/72 | 17.59 | $1,684.86 | $735.13 | 37 |

- Keeper rule: +2.5% close move over 24 minutes on 1m bars, watch row at signal close, $0.10 push (wait 180m), goal +1.5%, stop -1.0%, hold 180m.
- Keeper cross-check: test half reproduces 3/8 passes, $598.17 on 276 trades, 5 floor touches.
- No version of his rule beats the keeper on the test half. The best of his six versions on the test half was SMA on 5m: 1/8 passes, $77.91 on 194 trades, 7 floor touches. Keeper: 3/8 passes, $598.17 on 276 trades, 5 floor touches.

## 5. All 13 contest coins with the ZEC winner setting

- Setting applied to every coin: **SMA on 15-minute candles** (the ZEC tune winner).

**Tune half (12 starts)**

| Coin | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSD | 110 | 24 | 86 | +1.15 | -0.51 | 0/12 | - | -$159.47 | $834.92 | 10 |
| AVAXUSD | 98 | 27 | 71 | +1.50 | -0.53 | 0/12 | - | $25.32 | $919.59 | 7 |
| BTCUSD | 135 | 29 | 106 | +0.47 | -0.22 | 0/12 | - | -$93.02 | $906.44 | 11 |
| ETHUSD | 137 | 33 | 104 | +0.35 | -0.30 | 0/12 | - | -$194.64 | $796.58 | 11 |
| HYPEUSD | 106 | 34 | 72 | +1.49 | -0.45 | 7/12 | 23.75 | $184.58 | $980.85 | 3 |
| NEARUSD | 98 | 18 | 80 | +2.30 | -0.99 | 0/12 | - | -$378.56 | $616.57 | 11 |
| SOLUSD | 123 | 25 | 98 | +0.79 | -0.36 | 0/12 | - | -$153.33 | $841.40 | 10 |
| SUIUSD | 106 | 28 | 78 | +1.76 | -0.57 | 1/12 | 4.58 | $48.25 | $991.22 | 10 |
| TAOUSD | 83 | 24 | 59 | +1.38 | -0.53 | 0/12 | - | $20.68 | $996.33 | 6 |
| TRXUSD | 121 | 33 | 88 | +0.41 | -0.10 | 0/12 | - | $45.38 | $995.41 | 0 |
| UNIUSD | 110 | 24 | 86 | +1.60 | -0.59 | 0/12 | - | -$126.31 | $873.66 | 11 |
| XRPUSD | 113 | 30 | 83 | +0.88 | -0.37 | 0/12 | - | -$41.36 | $954.73 | 11 |
| ZECUSD | 91 | 21 | 70 | +2.17 | -0.66 | 3/12 | 18.75 | -$8.35 | $979.62 | 8 |

**Test half (8 starts)**

| Coin | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSD | 68 | 20 | 48 | +1.88 | -0.50 | 2/8 | 26.79 | $135.97 | $954.06 | 2 |
| AVAXUSD | 63 | 21 | 42 | +1.34 | -0.52 | 1/8 | 32.00 | $63.39 | $914.84 | 4 |
| BTCUSD | 78 | 20 | 58 | +1.40 | -0.48 | 0/8 | - | $0.86 | $893.64 | 4 |
| ETHUSD | 74 | 19 | 55 | +1.63 | -0.45 | 1/8 | 11.86 | $62.03 | $916.60 | 4 |
| HYPEUSD | 70 | 19 | 51 | +2.02 | -0.64 | 0/8 | - | $57.42 | $962.41 | 4 |
| NEARUSD | 68 | 14 | 54 | +1.61 | -0.72 | 0/8 | - | -$161.82 | $830.50 | 7 |
| SOLUSD | 76 | 16 | 60 | +1.67 | -0.46 | 0/8 | - | -$7.39 | $928.28 | 5 |
| SUIUSD | 69 | 23 | 46 | +1.46 | -0.47 | 2/8 | 29.20 | $119.53 | $973.38 | 2 |
| TAOUSD | 69 | 18 | 51 | +2.13 | -0.65 | 0/8 | - | $51.97 | $943.82 | 6 |
| TRXUSD | 91 | 25 | 66 | +0.49 | -0.14 | 0/8 | - | $29.75 | $979.14 | 0 |
| UNIUSD | 60 | 17 | 43 | +1.72 | -0.63 | 0/8 | - | $21.18 | $905.44 | 4 |
| XRPUSD | 72 | 22 | 50 | +1.19 | -0.45 | 0/8 | - | $36.77 | $969.26 | 3 |
| ZECUSD | 65 | 17 | 48 | +1.34 | -0.79 | 0/8 | - | -$153.21 | $838.95 | 5 |

**Whole year (72 starts)**

| Coin | Trades | Wins | Losses | Avg win % | Avg loss % | Passes | Median days | Net $ | Worst balance | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ADAUSD | 652 | 160 | 492 | +1.55 | -0.50 | 13/72 | 15.94 | $0.63 | $818.71 | 55 |
| AVAXUSD | 665 | 162 | 503 | +1.35 | -0.47 | 3/72 | 46.00 | -$179.52 | $496.93 | 65 |
| BTCUSD | 829 | 210 | 619 | +0.73 | -0.25 | 13/72 | 35.70 | -$21.46 | $871.32 | 57 |
| ETHUSD | 804 | 202 | 602 | +0.99 | -0.33 | 16/72 | 22.65 | $17.73 | $872.30 | 53 |
| HYPEUSD | 651 | 190 | 461 | +1.62 | -0.57 | 21/72 | 15.97 | $458.47 | $775.44 | 46 |
| NEARUSD | 608 | 144 | 464 | +2.16 | -0.75 | 11/72 | 11.62 | -$354.60 | $637.72 | 61 |
| SOLUSD | 759 | 181 | 578 | +1.13 | -0.37 | 10/72 | 15.34 | -$114.52 | $821.15 | 59 |
| SUIUSD | 668 | 200 | 468 | +1.44 | -0.49 | 14/72 | 18.49 | $576.17 | $998.52 | 53 |
| TAOUSD | 645 | 149 | 496 | +1.63 | -0.63 | 1/72 | 13.58 | -$702.38 | $116.96 | 68 |
| TRXUSD | 861 | 268 | 593 | +0.42 | -0.13 | 39/72 | 140.49 | $376.03 | $998.78 | 8 |
| UNIUSD | 617 | 162 | 455 | +1.87 | -0.58 | 14/72 | 6.53 | $366.50 | $797.95 | 56 |
| XRPUSD | 725 | 195 | 530 | +1.05 | -0.36 | 14/72 | 24.25 | $135.21 | $998.22 | 54 |
| ZECUSD | 603 | 166 | 437 | +2.54 | -0.73 | 23/72 | 11.75 | $1,052.45 | $965.36 | 47 |

## 6. Verdict and weakness in numbers

- **Plain verdict:** Anthony's rule (SMA on 15m) does not beat the keeper on the test half and does not beat it on the whole year.
- Test half: Anthony rule 0/8 passes, -$153.21 on 65 trades, 5 floor touches. Keeper 3/8 passes, $598.17 on 276 trades, 5 floor touches.
- Whole year: Anthony rule 23/72 passes, $1,052.45 on 603 trades, 47 floor touches. Keeper 35/72 passes, $1,684.86 on 1236 trades, 37 floor touches.
- **Weakness 1 — stop distance:** on the whole year the stop below the 16 sat 0.95% below entry on average (median 0.74%, range 0.06% to 8.09%), i.e. about $9.51 risk on the $1,000 slot before spread. On the test half it averaged 1.16%.
- **Weakness 2 — exit mix (whole year):** stop 273, close below 16 330. On the test half: stop 25, close below 16 40.
- **Weakness 3 — trade pace and hold:** whole year 603 trades, average hold 2.1 hours; test half 65 trades, average hold 2.2 hours.
- Average win / loss on the whole year: +2.54% / -0.73%.
- **Weakness 4 — low win rate:** whole year 166/603 wins (27.5%), test half 17/65 wins (26.2%). It relies on big winners to pay for many small losses. The stop is not tight either: the 16 stop sat up to 8.09% below entry on the worst whole-year trade (median 0.74%).

## Limits

- The 6 ZEC settings are picked on the 56-day tune half (12 starts); the test half (37.06 days, 8 starts) is the only out-of-sample check. Whole-year starts share overlapping days.
- The 15-minute series rebuilds higher bars from valid 1m bars; quiet 1m minutes are skipped. MAs run on valid bars in time order.
- Depth uses bar volume; 15m/5m bar volume is the sum of valid 1m volume in the bucket. Stop fills at the stop level, not at a worse gap price.
- The all-coin fresh tape is a local Kraken Trades rebuild (same method as the accepted ZEC/UNI tapes). It was not byte-compared with the Rainforest gap tape.
- No live rule, paper book, bot, console, Rainforest job or phone push changed.

## Files

- `sequence_2026_12_21/sequence_anthony_wick_rule_2026_12_23.py` — script.
- `sequence_2026_12_21/sweep_out/sequence_anthony_wick_rule_2026_12_23.json` — result JSON.
- `sequence_2026_12_21/SEQUENCE_ANTHONY_WICK_RULE_2026_12_23.md` — this report.
