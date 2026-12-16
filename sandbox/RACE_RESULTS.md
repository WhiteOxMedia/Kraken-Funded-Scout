# Race grid results — Round 12 restart

Written 2026-12-15T11:12:40.373585+00:00

## Grid size and method

- Entry variants: 1,156
- Tier rows (strategy x tier): 2,153,921,642,496
- Contest attempts (rows x 123 start days): 264,932,362,027,008
- Strategy rows executed in this shard: 336 (x 4 tiers)
- Worker errors: 0
- All four tiers were run together for every strategy row.
- Full result table (including failures): `race_grid_results.jsonl`.

## Per-tier score

### Tier $1k

- Strategy rows scored: 176; dense-entry rows skipped: 160
- Attempts: 21648; passes: 31; pass rate: 0.143%
- Passing rows: 4; median days (passing rows): 12.351041666666667; best days: 4.56875
- Worst balance touched across scored rows: 920.4096497564377

| family | goal | stop | trail | hold | risk | gate | lock | passes | rate | median days | best days | worst bal |
|---|---:|---:|---:|---:|---|---|---|---:|---:|---:|---:|---:|
| narrow_rise | 0.12 | 0.0018 | 0.02 | 14400 | dollar:15.0 | none | none | 15 | 12.2% | 17.133333333333333 | 8.945833333333333 | 961.82 |
| squeeze_burst2 | 0.03 | 0.05 | None | 60 | cushion:0.25 | min_payoff_10 | none | 7 | 5.7% | 7.56875 | 4.56875 | 963.71 |
| market_wide_rise | 0.04 | 0.0018 | None | 2880 | last_shot:0.5 | loudest_hours | none | 7 | 5.7% | 33.07083333333333 | 5.057638888888889 | 943.64 |
| narrow_rise | 0.04 | 0.026 | 0.03 | 4320 | percent:0.02 | min_payoff_10 | none | 2 | 1.6% | 5.216319444444444 | 5.072916666666667 | 948.90 |

Best rule by pass count at $1k: `narrow_rise` {'lr': 6, 'rise': 0.006, 'q': 0.1} goal=0.12 stop=0.0018 hold=14400 risk=dollar:15.0 gate=none lock=none.

### Tier $10k

- Strategy rows scored: 174; dense-entry rows skipped: 162
- Attempts: 21402; passes: 67; pass rate: 0.313%
- Passing rows: 5; median days (passing rows): 12.034722222222221; best days: 2.69375
- Worst balance touched across scored rows: 9318.54787682238

| family | goal | stop | trail | hold | risk | gate | lock | passes | rate | median days | best days | worst bal |
|---|---:|---:|---:|---:|---|---|---|---:|---:|---:|---:|---:|
| narrow_rise | 0.12 | 0.0018 | 0.02 | 14400 | dollar:15.0 | none | none | 23 | 18.7% | 34.135416666666664 | 9.568055555555556 | 9673.13 |
| narrow_rise | 0.04 | 0.026 | 0.03 | 4320 | percent:0.02 | min_payoff_10 | none | 19 | 15.4% | 12.034722222222221 | 2.957638888888889 | 9481.64 |
| thrust | 0.065 | 0.004 | None | 60 | percent:0.01 | vol_confirm | none | 13 | 10.6% | 7.09375 | 2.69375 | 9609.75 |
| trend_pullback | 0.15 | 0.036 | 0.015 | 7200 | dollar:20.0 | vol_confirm | none | 11 | 8.9% | 14.16875 | 2.84375 | 9618.35 |
| market_wide_rise | 0.04 | 0.0018 | None | 2880 | last_shot:0.5 | loudest_hours | none | 1 | 0.8% | 8.49375 | 8.49375 | 9530.50 |

Best rule by pass count at $10k: `narrow_rise` {'lr': 6, 'rise': 0.006, 'q': 0.1} goal=0.12 stop=0.0018 hold=14400 risk=dollar:15.0 gate=none lock=none.

### Tier $25k

- Strategy rows scored: 174; dense-entry rows skipped: 162
- Attempts: 21402; passes: 115; pass rate: 0.537%
- Passing rows: 4; median days (passing rows): 18.802083333333336; best days: 2.1666666666666665
- Worst balance touched across scored rows: 23592.54388160778

| family | goal | stop | trail | hold | risk | gate | lock | passes | rate | median days | best days | worst bal |
|---|---:|---:|---:|---:|---|---|---|---:|---:|---:|---:|---:|
| thrust | 0.065 | 0.004 | None | 60 | percent:0.01 | vol_confirm | none | 78 | 63.4% | 17.101736111111112 | 3.1041666666666665 | 24201.74 |
| narrow_rise | 0.04 | 0.026 | 0.03 | 4320 | percent:0.02 | min_payoff_10 | none | 20 | 16.3% | 20.502430555555556 | 4.829166666666667 | 24048.64 |
| trend_pullback | 0.15 | 0.036 | 0.015 | 7200 | dollar:20.0 | vol_confirm | none | 9 | 7.3% | 5.34375 | 2.1666666666666665 | 24062.67 |
| market_wide_rise | 0.04 | 0.0018 | None | 2880 | last_shot:0.5 | loudest_hours | none | 8 | 6.5% | 35.38020833333333 | 10.49375 | 24022.88 |

Best rule by pass count at $25k: `thrust` {'mins': 25, 'mv': 0.025} goal=0.065 stop=0.004 hold=60 risk=percent:0.01 gate=vol_confirm lock=none.

### Tier $100k

- Strategy rows scored: 174; dense-entry rows skipped: 162
- Attempts: 21402; passes: 92; pass rate: 0.430%
- Passing rows: 3; median days (passing rows): 40.834722222222226; best days: 32.043055555555554
- Worst balance touched across scored rows: 96560.94649526614

| family | goal | stop | trail | hold | risk | gate | lock | passes | rate | median days | best days | worst bal |
|---|---:|---:|---:|---:|---|---|---|---:|---:|---:|---:|---:|
| thrust | 0.065 | 0.004 | None | 60 | percent:0.01 | vol_confirm | none | 78 | 63.4% | 64.203125 | 35.640972222222224 | 97980.27 |
| trend_pullback | 0.15 | 0.036 | 0.015 | 7200 | dollar:20.0 | vol_confirm | none | 7 | 5.7% | 34.00277777777778 | 32.043055555555554 | 96902.58 |
| market_wide_rise | 0.04 | 0.0018 | None | 2880 | last_shot:0.5 | loudest_hours | none | 7 | 5.7% | 40.834722222222226 | 38.67777777777778 | 96688.70 |

Best rule by pass count at $100k: `thrust` {'mins': 25, 'mv': 0.025} goal=0.065 stop=0.004 hold=60 risk=percent:0.01 gate=vol_confirm lock=none.

## What stopped passes

The stopped rows are shown per tier above. Dense-entry rows were
skipped when one signal rule produced more than 6,000 push entries;
they are in the saved table with `dense_skipped: true` and are
counted as failures, not hidden. The full Cartesian grid has
264,932,362,027,008 attempts, so this is a parallel shard of the
exact grid, not the whole grid in wall-clock time.

---

# owner's push-breakout family — results

Written 2026-12-15T11:27:47.275364+00:00

## Family grid

- Watch variants: 28; watch windows: 3
- Push thresholds: 4; stop offsets (spread units): 6
- Trails: 6; failed cuts: 3; memory modes: 2
- Strategy rows: 72,576; tier rows: 290,304; attempts: 35,707,392
- Rows executed in this shard: 25 (x 4 tiers)
- Rule: watch first; no push = no trade, no fee. Entry and clock start at the push.
- Hard stop is tested in real-spread units around push price; trail moves up only; never closes voluntarily negative (gap fills and the spread at the push stop are reported).

## Per tier

### $1k

- Attempts: 3075; passes: 0; pass rate: 0.000%
- Passing rows: 0; median days: n/a; best days: n/a
- Worst balance touched: 945.9777591667685

Best row at $1k: `thrust` {'mins': 30, 'mv': 0.01} window=30 push=$5.0 stop_offset=1.0 spread trail=share:0.5 cut=$2.0 memory=on. Passes=0, median=None, best=None, worst=958.0053443841399, trades=31352, small-loss stops=16416, failed signals=20206, mean net=0.0965, total net=3026.10, halves=4072.72/-1046.62, trend up=False.

Memory exit plans at this tier (best row): cautious: n=22994 mean=$-0.1612 total=$-3707.56 small_peaks=17150; confident: n=4634 mean=$1.2974 total=$6012.04 small_peaks=1391; neutral: n=3724 mean=$0.1938 total=$721.62 small_peaks=1665

### $10k

- Attempts: 3075; passes: 0; pass rate: 0.000%
- Passing rows: 0; median days: n/a; best days: n/a
- Worst balance touched: 9512.472899233484

Best row at $10k: `thrust` {'mins': 30, 'mv': 0.01} window=30 push=$5.0 stop_offset=1.0 spread trail=share:0.5 cut=$2.0 memory=on. Passes=0, median=None, best=None, worst=9659.053370861866, trades=49921, small-loss stops=25922, failed signals=34360, mean net=0.5801, total net=28961.46, halves=21471.20/7490.26, trend up=False.

Memory exit plans at this tier (best row): cautious: n=39581 mean=$0.1514 total=$5994.04 small_peaks=29626; confident: n=4663 mean=$3.7828 total=$17639.40 small_peaks=1973; neutral: n=5677 mean=$0.9385 total=$5328.01 small_peaks=2761

### $25k

- Attempts: 3075; passes: 14; pass rate: 0.455%
- Passing rows: 2; median days: 30.64409722222222; best days: 18.685416666666665
- Worst balance touched: 24054.23479792365

Best row at $25k: `thrust` {'mins': 30, 'mv': 0.01} window=30 push=$5.0 stop_offset=1.0 spread trail=share:0.5 cut=$2.0 memory=on. Passes=0, median=None, best=None, worst=24178.276191033965, trades=49921, small-loss stops=25922, failed signals=34360, mean net=0.5801, total net=28961.46, halves=21471.20/7490.26, trend up=False.

Memory exit plans at this tier (best row): cautious: n=39581 mean=$0.1514 total=$5994.04 small_peaks=29626; confident: n=4663 mean=$3.7828 total=$17639.40 small_peaks=1973; neutral: n=5677 mean=$0.9385 total=$5328.01 small_peaks=2761

### $100k

- Attempts: 3075; passes: 58; pass rate: 1.886%
- Passing rows: 3; median days: 96.41458333333334; best days: 25.514583333333334
- Worst balance touched: 96830.16010932742

Best row at $100k: `thrust` {'mins': 30, 'mv': 0.01} window=30 push=$5.0 stop_offset=1.0 spread trail=share:0.5 cut=$2.0 memory=on. Passes=36, median=80.12604166666667, best=32.69027777777778, worst=97308.99555068051, trades=49921, small-loss stops=25922, failed signals=34360, mean net=0.5801, total net=28961.46, halves=21471.20/7490.26, trend up=False.

Memory exit plans at this tier (best row): cautious: n=39581 mean=$0.1514 total=$5994.04 small_peaks=29626; confident: n=4663 mean=$3.7828 total=$17639.40 small_peaks=1973; neutral: n=5677 mean=$0.9385 total=$5328.01 small_peaks=2761

## Failed signals per coin (best row, $1k)

| coin | failed | median min after signal | failing hours (count) |
|---|---:|---:|---|
| NEARUSD | 3771 | 8.0 | 15:214, 3:213, 14:213, 16:208, 18:184 |
| ZECUSD | 3329 | 7.0 | 14:225, 16:204, 19:190, 15:186, 17:173 |
| UNIUSD | 2582 | 8.0 | 2:193, 14:175, 15:165, 16:151, 0:139 |
| TAOUSD | 1942 | 10.0 | 14:185, 15:148, 16:145, 2:116, 12:103 |
| SUIUSD | 1829 | 8.0 | 15:148, 0:142, 14:139, 2:106, 8:103 |
| HYPEUSD | 1434 | 9.0 | 14:178, 2:103, 21:99, 15:91, 3:88 |
| ADAUSD | 1265 | 10.0 | 14:159, 15:120, 2:113, 12:85, 1:74 |
| XRPUSD | 1160 | 7.0 | 14:140, 12:93, 21:91, 2:84, 15:76 |
| AVAXUSD | 1130 | 10.0 | 14:117, 15:81, 2:73, 13:69, 21:58 |
| SOLUSD | 809 | 8.0 | 14:84, 2:80, 3:57, 8:55, 17:48 |
| ETHUSD | 514 | 7.0 | 14:77, 15:69, 2:49, 21:44, 12:32 |
| BTCUSD | 408 | 7.0 | 14:68, 15:63, 2:34, 13:33, 12:31 |
| TRXUSD | 33 | 2.0 | 22:11, 21:9, 0:6, 6:3, 23:2 |

Spread cost of a stop at the push price (mean coin): $0.2908 at $1k slot. A stop at the push price pays the spread and closes slightly negative; the stop offset +1.0 spread unit is the net-zero stop.

## Running total check

Best row full-tape net: $3026.10; first half $4072.72; second half $-1046.62; trends up: False.

## Cautious vs confident exits

Plan-level totals are in `memory_plans` on every row above. The best row's plan means are printed under its tier; a positive plan mean with more trades is the better exit. Memory changed 27628 trades on the best row.

## Per-coin loop changes

- ADAUSD: failed=1265 hours={'19': 30, '0': 46, '15': 120, '20': 23, '21': 66, '8': 63, '11': 19, '13': 59, '14': 159, '16': 52, '17': 47, '23': 36, '1': 74, '2': 113, '5': 19, '7': 21, '9': 22, '12': 85, '22': 69, '3': 38, '4': 51, '6': 24, '10': 6, '18': 23} median_min_after_signal=10.0; changes=['removed failing hour 14 from ADAUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- AVAXUSD: failed=1130 hours={'3': 15, '2': 73, '15': 81, '20': 25, '21': 58, '8': 58, '16': 37, '17': 46, '23': 52, '6': 43, '7': 37, '9': 52, '14': 117, '22': 38, '4': 35, '5': 40, '12': 46, '0': 37, '13': 69, '18': 32, '1': 36, '10': 40, '11': 56, '19': 7} median_min_after_signal=10.0; changes=['removed failing hour 14 from AVAXUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- BTCUSD: failed=408 hours={'15': 63, '21': 14, '8': 30, '1': 4, '7': 12, '14': 68, '2': 34, '13': 33, '9': 7, '12': 31, '4': 5, '23': 13, '6': 23, '0': 3, '10': 11, '3': 12, '17': 22, '18': 5, '16': 5, '20': 7, '5': 4, '11': 2} median_min_after_signal=7.0; changes=['removed failing hour 14 from BTCUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- ETHUSD: failed=514 hours={'14': 77, '15': 69, '16': 12, '20': 29, '21': 44, '8': 14, '22': 6, '13': 29, '11': 12, '2': 49, '12': 32, '18': 7, '0': 20, '9': 9, '6': 12, '1': 12, '23': 15, '17': 32, '3': 15, '5': 2, '7': 6, '10': 9, '4': 1, '19': 1} median_min_after_signal=7.0; changes=['removed failing hour 14 from ETHUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- HYPEUSD: failed=1434 hours={'1': 17, '6': 29, '14': 178, '15': 91, '16': 78, '19': 54, '20': 59, '21': 99, '0': 30, '4': 27, '8': 23, '9': 37, '3': 88, '7': 35, '13': 71, '2': 103, '5': 31, '11': 66, '12': 58, '17': 72, '23': 50, '22': 39, '18': 52, '10': 47} median_min_after_signal=9.0; changes=['removed failing hour 14 from HYPEUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- NEARUSD: failed=3771 hours={'20': 181, '15': 214, '16': 208, '18': 184, '21': 183, '8': 122, '22': 145, '3': 213, '5': 142, '6': 147, '7': 137, '14': 213, '0': 149, '1': 104, '2': 171, '4': 152, '9': 110, '11': 123, '19': 146, '10': 102, '13': 163, '12': 153, '23': 137, '17': 172} median_min_after_signal=8.0; changes=['removed failing hour 15 from NEARUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- SOLUSD: failed=809 hours={'14': 84, '15': 45, '21': 41, '8': 55, '6': 26, '22': 26, '2': 80, '3': 57, '4': 14, '5': 7, '7': 9, '16': 41, '0': 33, '11': 13, '12': 43, '23': 36, '1': 20, '10': 13, '13': 36, '19': 17, '17': 48, '18': 26, '9': 19, '20': 20} median_min_after_signal=8.0; changes=['removed failing hour 14 from SOLUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- SUIUSD: failed=1829 hours={'14': 139, '15': 148, '20': 64, '21': 66, '8': 103, '10': 43, '16': 91, '17': 78, '4': 33, '5': 50, '6': 47, '9': 54, '12': 96, '22': 74, '1': 72, '2': 106, '3': 67, '7': 46, '11': 55, '0': 142, '13': 88, '18': 50, '23': 85, '19': 32} median_min_after_signal=8.0; changes=['removed failing hour 15 from SUIUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- TAOUSD: failed=1942 hours={'19': 58, '14': 185, '15': 148, '16': 145, '20': 71, '21': 81, '8': 98, '10': 33, '23': 84, '1': 33, '7': 49, '9': 53, '11': 71, '12': 103, '2': 116, '3': 82, '4': 57, '22': 67, '5': 43, '6': 67, '13': 84, '18': 78, '0': 70, '17': 66} median_min_after_signal=10.0; changes=['removed failing hour 14 from TAOUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- TRXUSD: failed=33 hours={'21': 9, '22': 11, '23': 2, '6': 3, '2': 1, '0': 6, '5': 1} median_min_after_signal=2.0; changes=['removed failing hour 22 from TRXUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- UNIUSD: failed=2582 hours={'15': 165, '11': 103, '12': 131, '14': 175, '16': 151, '19': 50, '20': 67, '21': 113, '0': 139, '8': 116, '17': 89, '23': 95, '1': 103, '6': 69, '7': 72, '9': 94, '10': 64, '22': 125, '2': 193, '3': 111, '13': 102, '4': 101, '18': 82, '5': 72} median_min_after_signal=8.0; changes=['removed failing hour 2 from UNIUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- XRPUSD: failed=1160 hours={'14': 140, '15': 76, '20': 52, '21': 91, '8': 58, '9': 20, '11': 19, '12': 93, '13': 74, '16': 40, '17': 51, '1': 46, '3': 63, '7': 26, '22': 32, '0': 30, '2': 84, '4': 34, '5': 10, '6': 32, '10': 9, '23': 30, '19': 15, '18': 35} median_min_after_signal=7.0; changes=['removed failing hour 14 from XRPUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']
- ZECUSD: failed=3329 hours={'3': 102, '6': 78, '14': 225, '15': 186, '16': 204, '21': 156, '10': 125, '19': 190, '1': 114, '4': 106, '5': 95, '7': 84, '8': 77, '9': 73, '12': 129, '13': 161, '20': 120, '22': 151, '23': 158, '0': 152, '2': 171, '11': 144, '17': 173, '18': 155} median_min_after_signal=7.0; changes=['removed failing hour 14 from ZECUSD entry hours', 'thrust lookback 2 -> 3 min', 'thrust size 0.006 -> 0.0069', 'wait before entry 0 -> 5 min', 'trail giveback 0.25 -> 0.2125 (tighter)']

## What stopped passes

Every executed row and its failures are in `race_push_results.jsonl`.
The family grid is 17,853,696 attempts; this shard runs the exact grid sample.
The stop at push price pays the spread. A trail must earn more than that spread to move the running total up.

## Self-improvement layer (causal, past-only)
Entries taken: 3990 skipped: 9685 skipped missed/saved: 194323.49 591.0
State table entries: 975 states refused: 0
Trail changes: 3990 explore share: 0.103
Day net total: -529.14 last30: -92.52
Delays found: {'ADAUSD': 0, 'AVAXUSD': 0, 'BTCUSD': 0, 'ETHUSD': 0, 'HYPEUSD': 0, 'NEARUSD': 0, 'SOLUSD': 0, 'SUIUSD': 0, 'TAOUSD': 0, 'TRXUSD': 0, 'UNIUSD': 0, 'XRPUSD': 0, 'ZECUSD': 0}
Caps: {'pacing': 0.1, 'size': 0.05, 'trail': 0.1, 'delay': 1, 'state_refuse_min': 8, 'state_win_floor': 0.4, 'forget_decay': 0.9, 'explore': 0.1}
Causal rule: Day d learning used only trades and states from days before d. No future day is read.
