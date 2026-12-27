# Two of Anthony's rules: volume POC pullback and demand zone (Rambo)

- Created: 2026-12-23T04:48:16+00:00
- Branch: `sandbox-results`. Paper only. `sent:false`. No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- Tape: whole year 2026-01-01 00:00 to 2026-12-23 01:30 UTC (356.0625 days), old tape joined to fresh from 2026-09-21 00:00 UTC (Sep20 overlap excluded).
- Bars: UTC-aligned 5-minute bars built from the 1m tape; volume summed per 5m bucket; invalid buckets skipped. Swings: 2-bar fractal each side, confirmed 2 bars later.
- Contest path: $1,000 start, target +12% ($1,120), floor -3% ($970); floor on worst open mark and realised close; full $1,000 slot, one position, no swap. Trades/net/worst full walk use the full greedy slice from day 0. Passes, median days, floor touches and worst across starts use every 5th start day: tune 12, test 8, whole year 72.
- Depth: 5m entry/exit bar volume; excess fills at entry bar high / exit bar low; own coin round-trip spread from `spread_table.json`. Keeper is the frozen ZEC rule (+2.5%/24m, $0.10 push, wait 180m, goal 1.5%, stop 1.0%, hold 180m) on the same tape slices with its own spread.

## Idea 1 — volume POC pullback (ZEC first)

- Rule coded: higher low, then higher high at least 0.5% above the previous swing high; 40-bin volume profile over the higher-low to higher-high move using 5m closes; POC = heaviest bin; buy on the first 5m close above the POC bin after a bar touches that bin; stop 0.3% under POC bin low; target recent high; exit on a 5m close under POC bin low; no fixed time target. Cancel if a close falls below the higher low before entry. Stop first on same-bar tie; target before close-exit on same-bar tie.

| Run | Trades | Win rate | Avg win $ | Avg loss $ | Passes/starts | Median days to pass | Net $ | Worst balance across starts $ | Worst balance full walk $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Idea 1 — ZEC tune (2026-09-21..2026-11-15) | 163 | 27.6% | $4.29 | $-4.52 | 0/12 | - | $-340.73 | $954.20 | $658.67 | 11 |
| Keeper — ZEC tune | 94 | 46.8% | $14.38 | $-10.60 | 5/12 | 23.90 | $102.62 | $960.79 | $928.56 | 4 |
| Idea 1 — ZEC test (2026-11-16..2026-12-23) | 123 | 37.4% | $5.24 | $-4.83 | 0/8 | - | $-130.72 | $959.39 | $867.52 | 7 |
| Keeper — ZEC test | 234 | 45.3% | $14.40 | $-10.60 | 2/8 | 5.08 | $169.95 | $962.15 | $862.23 | 6 |
| Idea 1 — ZEC whole year | 977 | 33.2% | $4.88 | $-4.68 | 0/72 | - | $-1,472.18 | $944.21 | $-473.94 | 70 |
| Keeper — ZEC whole year | 1078 | 45.8% | $14.40 | $-10.57 | 36/72 | 17.76 | $939.22 | $957.37 | $751.04 | 36 |

- **ZEC verdict:** Idea 1 does not beat the keeper on the whole year. Idea 1: 0/72 passes, median - days, net $-1,472.18 on 977 trades, win rate 33.2%, 70 floor touches. Keeper: 36/72 passes, median 17.76 days, net $939.22 on 1078 trades, win rate 45.8%, 36 floor touches. Failing parts: test: fewer passes (0/8 vs keeper 2/8); test: lower net ($-130.72 vs keeper $169.95); test: more floor touches (7 vs keeper 6); test: fewer trades (123 vs keeper 234); whole year: fewer passes (0/72 vs keeper 36/72); whole year: lower net ($-1,472.18 vs keeper $939.22); whole year: more floor touches (70 vs keeper 36); whole year: fewer trades (977 vs keeper 1078).

### Idea 1 — best setting on all 13 coins, whole year

| Run | Trades | Win rate | Avg win $ | Avg loss $ | Passes/starts | Median days to pass | Net $ | Worst balance across starts $ | Worst balance full walk $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Idea 1 — ADAUSD | 671 | 29.4% | $3.04 | $-3.13 | 0/72 | - | $-884.86 | $960.67 | $114.06 | 70 |
| Idea 1 — AVAXUSD | 459 | 31.4% | $3.28 | $-3.14 | 0/72 | - | $-517.24 | $944.29 | $477.43 | 68 |
| Idea 1 — BTCUSD | 319 | 36.4% | $2.67 | $-1.93 | 0/72 | - | $-81.91 | $966.80 | $892.81 | 36 |
| Idea 1 — ETHUSD | 491 | 34.0% | $2.76 | $-2.77 | 0/72 | - | $-437.40 | $952.08 | $562.01 | 71 |
| Idea 1 — HYPEUSD | 762 | 35.7% | $3.86 | $-3.36 | 0/72 | - | $-596.86 | $956.50 | $401.23 | 70 |
| Idea 1 — NEARUSD | 783 | 29.9% | $4.64 | $-4.39 | 0/72 | - | $-1,325.33 | $896.30 | $-332.18 | 71 |
| Idea 1 — SOLUSD | 496 | 35.9% | $3.20 | $-2.72 | 0/72 | - | $-296.52 | $962.83 | $685.72 | 63 |
| Idea 1 — SUIUSD | 688 | 32.0% | $4.02 | $-3.33 | 0/72 | - | $-675.29 | $939.75 | $316.11 | 66 |
| Idea 1 — TAOUSD | 869 | 27.4% | $3.58 | $-3.84 | 0/72 | - | $-1,571.28 | $952.23 | $-574.85 | 71 |
| Idea 1 — TRXUSD | 83 | 21.7% | $5.60 | $-1.41 | 0/72 | - | $9.22 | $961.31 | $935.59 | 32 |
| Idea 1 — UNIUSD | 608 | 30.8% | $3.96 | $-4.07 | 0/72 | - | $-974.12 | $949.45 | $25.88 | 71 |
| Idea 1 — XRPUSD | 515 | 32.2% | $2.59 | $-2.69 | 0/72 | - | $-509.88 | $959.65 | $479.05 | 66 |
| Idea 1 — ZECUSD | 977 | 33.2% | $4.88 | $-4.68 | 0/72 | - | $-1,472.18 | $944.21 | $-473.94 | 70 |
| Idea 1 — all 13 combined (one position) | 5697 | 31.8% | $3.92 | $-3.49 | 0/72 | - | $-6,470.80 | $948.65 | $-5,471.31 | 72 |
| Keeper — ZEC whole year (same tape) | 1078 | 45.8% | $14.40 | $-10.57 | 36/72 | 17.76 | $939.22 | $957.37 | $751.04 | 36 |

- **13-coin verdict:** Idea 1 does not beat the keeper as a 13-coin one-position basket (0/72 passes, net $-6,470.80 vs keeper 36/72 passes, net $939.22). Best single coin: TRXUSD with 0/72 passes and net $9.22.

## Idea 2 — demand zone (ZEC first)

- Rule coded: move up from a confirmed swing low uses at least 3 candles, total move at least 1%, and breaks the previous swing high; zone = high to low of the last bearish candle at or before the swing low (search back up to 20 bars); first return into the zone must take at least as many candles as the move up; confirmation = candle touching the zone and closing above zone high with lower wick at least half its body (green), or a green engulfing candle touching the zone; enter on confirmation close; stop 0.3% under zone low; no fixed time target; stop first on same-bar tie; exit at target, stop, or slice-end close.

### Tune half (2026-09-21..2026-11-15): three targets

| Run | Trades | Win rate | Avg win $ | Avg loss $ | Passes/starts | Median days to pass | Net $ | Worst balance across starts $ | Worst balance full walk $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Idea 2 — ZEC tune — target previous swing high | 173 | 54.3% | $4.66 | $-9.62 | 0/12 | - | $-321.60 | $956.53 | $673.24 | 12 |
| Idea 2 — ZEC tune — target 1:3 reward | 144 | 18.8% | $35.34 | $-12.48 | 0/12 | - | $-505.95 | $918.83 | $454.27 | 12 |
| Idea 2 — ZEC tune — target 1:5 reward | 122 | 12.3% | $59.38 | $-12.40 | 0/12 | - | $-436.59 | $918.83 | $472.98 | 12 |
| Keeper — ZEC tune | 94 | 46.8% | $14.38 | $-10.60 | 5/12 | 23.90 | $102.62 | $960.79 | $928.56 | 4 |

- **Best target chosen on the tune half (passes, net, fewer floor touches, fewer trades): previous swing high.**

### Test half and whole year with the chosen target

| Run | Trades | Win rate | Avg win $ | Avg loss $ | Passes/starts | Median days to pass | Net $ | Worst balance across starts $ | Worst balance full walk $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Idea 2 — ZEC test — target previous swing high | 114 | 60.5% | $6.07 | $-12.35 | 0/8 | - | $-136.92 | $929.25 | $743.12 | 5 |
| Keeper — ZEC test | 234 | 45.3% | $14.40 | $-10.60 | 2/8 | 5.08 | $169.95 | $962.15 | $862.23 | 6 |
| Idea 2 — ZEC whole year — target previous swing high | 931 | 57.9% | $5.43 | $-10.07 | 0/72 | - | $-1,023.26 | $931.08 | $-124.05 | 69 |
| Keeper — ZEC whole year | 1078 | 45.8% | $14.40 | $-10.57 | 36/72 | 17.76 | $939.22 | $957.37 | $751.04 | 36 |

- **ZEC verdict:** Idea 2 does not beat the keeper on the whole year. Idea 2: 0/72 passes, median - days, net $-1,023.26 on 931 trades, win rate 57.9%, 69 floor touches. Keeper: 36/72 passes, median 17.76 days, net $939.22 on 1078 trades, win rate 45.8%, 36 floor touches. Failing parts: test: fewer passes (0/8 vs keeper 2/8); test: lower net ($-136.92 vs keeper $169.95); test: fewer trades (114 vs keeper 234); whole year: fewer passes (0/72 vs keeper 36/72); whole year: lower net ($-1,023.26 vs keeper $939.22); whole year: more floor touches (69 vs keeper 36); whole year: fewer trades (931 vs keeper 1078).

### Idea 2 — chosen target (previous swing high) on all 13 coins, whole year

| Run | Trades | Win rate | Avg win $ | Avg loss $ | Passes/starts | Median days to pass | Net $ | Worst balance across starts $ | Worst balance full walk $ | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Idea 2 — ADAUSD | 739 | 58.2% | $3.83 | $-7.16 | 0/72 | - | $-564.42 | $954.52 | $431.94 | 69 |
| Idea 2 — AVAXUSD | 457 | 57.3% | $4.40 | $-8.28 | 0/72 | - | $-463.53 | $915.08 | $509.68 | 66 |
| Idea 2 — BTCUSD | 532 | 70.5% | $2.87 | $-7.32 | 0/72 | - | $-73.04 | $959.05 | $807.85 | 35 |
| Idea 2 — ETHUSD | 678 | 67.5% | $3.01 | $-8.48 | 0/72 | - | $-487.58 | $870.92 | $479.46 | 69 |
| Idea 2 — HYPEUSD | 765 | 63.0% | $4.51 | $-9.19 | 6/72 | 33.00 | $-425.73 | $941.61 | $549.27 | 62 |
| Idea 2 — NEARUSD | 640 | 59.2% | $5.85 | $-9.95 | 6/72 | 26.18 | $-379.80 | $944.77 | $570.71 | 64 |
| Idea 2 — SOLUSD | 770 | 67.3% | $3.56 | $-8.14 | 2/72 | 35.10 | $-207.54 | $884.72 | $734.76 | 63 |
| Idea 2 — SUIUSD | 696 | 62.2% | $5.01 | $-8.84 | 9/72 | 97.05 | $-157.44 | $920.59 | $685.27 | 61 |
| Idea 2 — TAOUSD | 835 | 54.7% | $4.94 | $-8.15 | 1/72 | 40.07 | $-823.42 | $911.27 | $172.53 | 70 |
| Idea 2 — TRXUSD | 168 | 64.9% | $1.21 | $-3.56 | 0/72 | - | $-78.14 | $956.98 | $886.63 | 64 |
| Idea 2 — UNIUSD | 457 | 53.6% | $5.22 | $-8.90 | 7/72 | 89.57 | $-609.85 | $930.19 | $356.62 | 63 |
| Idea 2 — XRPUSD | 755 | 66.8% | $3.33 | $-7.88 | 0/72 | - | $-301.09 | $943.97 | $645.22 | 71 |
| Idea 2 — ZECUSD | 931 | 57.9% | $5.43 | $-10.07 | 0/72 | - | $-1,023.26 | $931.08 | $-124.05 | 69 |
| Idea 2 — all 13 combined (one position) | 3687 | 62.4% | $4.01 | $-8.10 | 6/72 | 19.52 | $-2,022.36 | $942.20 | $-1,022.89 | 65 |
| Keeper — ZEC whole year (same tape) | 1078 | 45.8% | $14.40 | $-10.57 | 36/72 | 17.76 | $939.22 | $957.37 | $751.04 | 36 |

- **13-coin verdict:** Idea 2 does not beat the keeper as a 13-coin one-position basket (6/72 passes, net $-2,022.36 vs keeper 36/72 passes, net $939.22). Best single coin: SUIUSD with 9/72 passes and net $-157.44.

## Plain answer

- **Idea 1 (volume POC pullback):** does not beat the keeper on ZEC whole year (0 vs 36 passes, $-1,472.18 vs $939.22 net). It fails on: test: fewer passes (0/8 vs keeper 2/8); test: lower net ($-130.72 vs keeper $169.95); test: more floor touches (7 vs keeper 6); test: fewer trades (123 vs keeper 234); whole year: fewer passes (0/72 vs keeper 36/72); whole year: lower net ($-1,472.18 vs keeper $939.22); whole year: more floor touches (70 vs keeper 36); whole year: fewer trades (977 vs keeper 1078).
- **Idea 2 (demand zone, previous swing high):** does not beat the keeper on ZEC whole year (0 vs 36 passes, $-1,023.26 vs $939.22 net). It fails on: test: fewer passes (0/8 vs keeper 2/8); test: lower net ($-136.92 vs keeper $169.95); test: fewer trades (114 vs keeper 234); whole year: fewer passes (0/72 vs keeper 36/72); whole year: lower net ($-1,023.26 vs keeper $939.22); whole year: more floor touches (69 vs keeper 36); whole year: fewer trades (931 vs keeper 1078).

## Result and what is needed from Anthony

- No live rule, book, bot, console, Rainforest job, phone push or tier was touched.
- Need from Anthony: decide whether either idea gets more work. The fixed interpretations above (5m bars, 2-bar swing fractal, volume at bar close, zone search back 20 bars, no time cap except slice end) were set before the run and can be changed if his intent differs.

## Limits

- 5m bars hide the order of moves inside each 5m candle; stop-first on same-bar ties is conservative.
- Net $, trades, win rate and average win/loss are the full greedy no-swap walk from the slice start; contest passes use every 5th start day.
- Depth uses 5m bar volume and bar high/low, so a $1,000 order can exceed one 5m bar's volume on thin coins; drag is included in every pnl.
- No extra grid was swept: Idea 1 is the rule exactly as coded; Idea 2 tests only its three stated targets and picks the best on the tune half.

Files: `sweep_out/sequence_poc_demand_rambo.json`, `sequence_poc_demand_2026_12_23.py`, this report.
