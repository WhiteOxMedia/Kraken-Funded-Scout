# Champion mover variant 2 — watch-list path — paper only

Run: 2026-12-21T21:29:49+00:00. Paper only. No live config change. sent:false, phone_push:false, live_config_changed:false.

Contest coins: 54. Tested full-window: **30** — BTCUSD, ETHUSD, AVAXUSD, CRVUSD, DOTUSD, FILUSD, GRASSUSD, ADAUSD, KAITOUSD, LDOUSD, MOODENGUSD, SOLUSD, TRUMPUSD, XRPUSD, APTUSD, ETCUSD, JTOUSD, JUPUSD, POLUSD, POPCATUSD, STXUSD, SUIUSD, TAOUSD, TIAUSD, TRXUSD, WIFUSD, ASTERUSD, VIRTUALUSD, XPLUSD, ZECUSD

Dropped for lack of real full-window history: **12** — ARBUSD, HBARUSD, NEARUSD, PNUTUSD, SUSD, UNIUSD, ALGOUSD, AIXBTUSD, FARTCOINUSD, HYPEUSD, PENGUUSD, PUMPUSD

Also not tested: **12** pinned-5m-only coins with no real Jan-May history (26.2% tune bars) — LINKUSD, BCHUSD, DOGEUSD, AAVEUSD, BNBUSD, INJUSD, LTCUSD, WLDUSD, ATOMUSD, ONDOUSD, OPUSD, RENDERUSD

Full-window rule: >=90% real 5m bars in tune, >=90% in test, and last real bar in Dec 16. SUSD and AIXBT end Oct 12 and are dropped.

## Method

- Watch-list path: 5m signal close -> watch row -> push when net reaches $0.10 inside console rotation window (60-180m) -> enter at push price/time. Cost 0.08% round trip. Size $1,000 start stake (5% risk cap).
- Cooldown: 60m or 240m between push entries for the same coin; no new watch row for that coin until the cooldown ends.
- 6h move: 1%, 2%, 3%. 5m trigger: 0.5%, 1.0%, 1.5% (0.05% removed). Up and dip tested.
- All watched coins: every coin trades independently through its own watch row.
- Strongest only: each 5m scan picks the single qualifying coin with the largest absolute 6h move for the watch row; one coin is watched and traded at a time across all 30 coins.
- Exit: goal 3/5/8%, stop 1.5/2.5%, hold 120/240m. Sell half at the goal; trail the rest by the selected stop distance. Stop checked first, then goal, then hold.
- Selection: tune half only; tune-selected row per coin and family (all mode) and per family (strongest mode). Tune floor 10 trades, fallback 1. 20 day-block shuffles on the selected setting. Survivor: tune net >0, test net >0, test net >20-shuffle max.

## Survivors (3)

| Mode | Coin/Family | Entry | Cooldown | Exit | Tune net (trades) | Test net (trades) | Shuffle max |
|---|---|---|---:|---|---:|---:|---:|
| coin | LDOUSD | down 1% over 6h, then down 0.5% in 5m | 240m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | $533.14 (233) | $85.79 (235) | $71.30 |
| coin | TRUMPUSD | up 1% over 6h, then up 1% in 5m | 240m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | $338.22 (53) | $182.88 (83) | $69.52 |
| coin | ETCUSD | down 1% over 6h, then down 1% in 5m | 60m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | $190.68 (43) | $27.79 (47) | $24.63 |

## All-watched rows — tune-selected per coin and family

| Coin | Family | Entry | Cooldown | Exit | Tune trades | Tune net | Test trades | Test net | Shuffle max | Result |
|---|---|---|---:|---|---:|---:|---:|---:|---:|---|
| BTCUSD | up | up 3% over 6h, then up 0.5% in 5m | 60m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 12 | $84.82 | 16 | $-47.08 | $-41.37 | dies: test_not_positive, does_not_beat_shuffle |
| BTCUSD | dip | down 1% over 6h, then down 1% in 5m | 60m | goal 8%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 15 | $143.24 | 19 | $-22.38 | $-17.10 | dies: test_not_positive, does_not_beat_shuffle |
| ETHUSD | up | up 3% over 6h, then up 0.5% in 5m | 60m | goal 5%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 39 | $228.52 | 28 | $37.17 | $74.78 | dies: does_not_beat_shuffle |
| ETHUSD | dip | down 1% over 6h, then down 1% in 5m | 60m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 50 | $124.77 | 38 | $-75.44 | $-28.77 | dies: test_not_positive, does_not_beat_shuffle |
| AVAXUSD | up | up 3% over 6h, then up 0.5% in 5m | 60m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 56 | $109.44 | 58 | $5.61 | $115.35 | dies: does_not_beat_shuffle |
| AVAXUSD | dip | down 1% over 6h, then down 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 258 | $138.77 | 223 | $13.13 | $68.87 | dies: does_not_beat_shuffle |
| CRVUSD | up | up 1% over 6h, then up 1% in 5m | 60m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 75 | $74.63 | 95 | $-182.59 | $-108.72 | dies: test_not_positive, does_not_beat_shuffle |
| CRVUSD | dip | down 2% over 6h, then down 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 221 | $270.02 | 206 | $95.50 | $408.86 | dies: does_not_beat_shuffle |
| DOTUSD | up | up 3% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 71 | $280.22 | 79 | $-177.33 | $-60.08 | dies: test_not_positive, does_not_beat_shuffle |
| DOTUSD | dip | down 1% over 6h, then down 0.5% in 5m | 240m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 217 | $152.69 | 169 | $-273.02 | $-33.12 | dies: test_not_positive, does_not_beat_shuffle |
| FILUSD | up | up 3% over 6h, then up 0.5% in 5m | 60m | goal 8%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 141 | $174.49 | 144 | $-22.55 | $88.51 | dies: test_not_positive, does_not_beat_shuffle |
| FILUSD | dip | down 1% over 6h, then down 1% in 5m | 240m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 86 | $295.21 | 92 | $-60.33 | $-5.01 | dies: test_not_positive, does_not_beat_shuffle |
| GRASSUSD | up | up 1% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 401 | $1,034.48 | 345 | $-506.89 | $145.73 | dies: test_not_positive, does_not_beat_shuffle |
| GRASSUSD | dip | down 2% over 6h, then down 0.5% in 5m | 60m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 437 | $871.64 | 346 | $711.91 | $781.70 | dies: does_not_beat_shuffle |
| ADAUSD | up | up 3% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 62 | $117.26 | 80 | $-106.94 | $-70.73 | dies: test_not_positive, does_not_beat_shuffle |
| ADAUSD | dip | down 1% over 6h, then down 1% in 5m | 240m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 57 | $125.77 | 48 | $-61.39 | $54.03 | dies: test_not_positive, does_not_beat_shuffle |
| KAITOUSD | up | up 1% over 6h, then up 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 323 | $302.87 | 349 | $49.86 | $180.40 | dies: does_not_beat_shuffle |
| KAITOUSD | dip | down 3% over 6h, then down 0.5% in 5m | 60m | goal 3%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 142 | $309.46 | 225 | $-58.32 | $169.65 | dies: test_not_positive, does_not_beat_shuffle |
| LDOUSD | up | up 3% over 6h, then up 0.5% in 5m | 60m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 108 | $137.53 | 145 | $-257.81 | $-150.56 | dies: test_not_positive, does_not_beat_shuffle |
| LDOUSD | dip | down 1% over 6h, then down 0.5% in 5m | 240m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 233 | $533.14 | 235 | $85.79 | $71.30 | **SURVIVES** |
| MOODENGUSD | up | up 3% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 148 | $694.08 | 107 | $-216.23 | $66.05 | dies: test_not_positive, does_not_beat_shuffle |
| MOODENGUSD | dip | down 3% over 6h, then down 1% in 5m | 240m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 80 | $264.42 | 37 | $-150.60 | $-18.49 | dies: test_not_positive, does_not_beat_shuffle |
| SOLUSD | up | up 1% over 6h, then up 1% in 5m | 240m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 41 | $36.41 | 32 | $-64.85 | $15.73 | dies: test_not_positive, does_not_beat_shuffle |
| SOLUSD | dip | down 3% over 6h, then down 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 92 | $114.68 | 58 | $-75.44 | $-20.80 | dies: test_not_positive, does_not_beat_shuffle |
| TRUMPUSD | up | up 1% over 6h, then up 1% in 5m | 240m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 53 | $338.22 | 83 | $182.88 | $69.52 | **SURVIVES** |
| TRUMPUSD | dip | down 1% over 6h, then down 0.5% in 5m | 240m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 213 | $244.38 | 265 | $-257.83 | $18.94 | dies: test_not_positive, does_not_beat_shuffle |
| XRPUSD | up | up 2% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 74 | $216.17 | 67 | $106.23 | $132.93 | dies: does_not_beat_shuffle |
| XRPUSD | dip | down 1% over 6h, then down 1.5% in 5m | 240m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 10 | $98.07 | 11 | $-99.52 | $-74.67 | dies: test_not_positive, does_not_beat_shuffle |
| APTUSD | up | up 3% over 6h, then up 1% in 5m | 60m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 33 | $85.56 | 41 | $33.16 | $120.50 | dies: does_not_beat_shuffle |
| APTUSD | dip | down 1% over 6h, then down 1% in 5m | 240m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 84 | $301.69 | 68 | $-58.90 | $-45.33 | dies: test_not_positive, does_not_beat_shuffle |
| ETCUSD | up | up 2% over 6h, then up 1% in 5m | 60m | goal 3%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 22 | $66.59 | 28 | $16.08 | $18.79 | dies: does_not_beat_shuffle |
| ETCUSD | dip | down 1% over 6h, then down 1% in 5m | 60m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 43 | $190.68 | 47 | $27.79 | $24.63 | **SURVIVES** |
| JTOUSD | up | up 1% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 346 | $1,449.32 | 289 | $-587.29 | $-124.27 | dies: test_not_positive, does_not_beat_shuffle |
| JTOUSD | dip | down 3% over 6h, then down 0.5% in 5m | 240m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 183 | $411.31 | 157 | $-264.45 | $-68.49 | dies: test_not_positive, does_not_beat_shuffle |
| JUPUSD | up | up 1% over 6h, then up 0.5% in 5m | 240m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 298 | $356.19 | 268 | $400.33 | $544.05 | dies: does_not_beat_shuffle |
| JUPUSD | dip | down 2% over 6h, then down 0.5% in 5m | 60m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 227 | $473.40 | 234 | $100.23 | $236.66 | dies: does_not_beat_shuffle |
| POLUSD | up | up 3% over 6h, then up 0.5% in 5m | 60m | goal 3%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 82 | $188.67 | 76 | $-36.60 | $11.79 | dies: test_not_positive, does_not_beat_shuffle |
| POLUSD | dip | down 2% over 6h, then down 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 152 | $232.12 | 121 | $47.41 | $177.47 | dies: does_not_beat_shuffle |
| POPCATUSD | up | up 1% over 6h, then up 1.5% in 5m | 60m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 56 | $41.23 | 29 | $-13.85 | $8.62 | dies: test_not_positive, does_not_beat_shuffle |
| POPCATUSD | dip | down 3% over 6h, then down 1.5% in 5m | 240m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 35 | $478.97 | 24 | $189.91 | $192.55 | dies: does_not_beat_shuffle |
| STXUSD | up | up 1% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 202 | $387.67 | 270 | $43.96 | $201.05 | dies: does_not_beat_shuffle |
| STXUSD | dip | down 1% over 6h, then down 0.5% in 5m | 60m | goal 5%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 284 | $92.45 | 356 | $146.83 | $272.80 | dies: does_not_beat_shuffle |
| SUIUSD | up | up 2% over 6h, then up 1% in 5m | 60m | goal 8%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 54 | $199.30 | 46 | $-60.00 | $3.12 | dies: test_not_positive, does_not_beat_shuffle |
| SUIUSD | dip | down 1% over 6h, then down 0.5% in 5m | 240m | goal 3%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 255 | $171.79 | 197 | $-265.00 | $-159.88 | dies: test_not_positive, does_not_beat_shuffle |
| TAOUSD | up | up 3% over 6h, then up 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 245 | $545.18 | 120 | $-36.48 | $21.60 | dies: test_not_positive, does_not_beat_shuffle |
| TAOUSD | dip | down 3% over 6h, then down 0.5% in 5m | 240m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 161 | $556.80 | 94 | $36.17 | $281.01 | dies: does_not_beat_shuffle |
| TIAUSD | up | up 1% over 6h, then up 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 426 | $624.05 | 428 | $-195.85 | $90.28 | dies: test_not_positive, does_not_beat_shuffle |
| TIAUSD | dip | down 1% over 6h, then down 1.5% in 5m | 60m | goal 3%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 40 | $370.65 | 47 | $52.36 | $134.98 | dies: does_not_beat_shuffle |
| TRXUSD | up | up 1% over 6h, then up 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 2 | $14.00 | 8 | $-56.38 | $-36.51 | dies: test_not_positive, does_not_beat_shuffle |
| TRXUSD | dip | down 1% over 6h, then down 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 10 | $-10.32 | 22 | $-87.57 | $-90.59 | dies: tune_not_positive, test_not_positive |
| WIFUSD | up | up 1% over 6h, then up 0.5% in 5m | 60m | goal 5%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 377 | $497.35 | 313 | $32.56 | $295.66 | dies: does_not_beat_shuffle |
| WIFUSD | dip | down 2% over 6h, then down 0.5% in 5m | 60m | goal 5%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 262 | $324.65 | 201 | $438.28 | $524.78 | dies: does_not_beat_shuffle |
| ASTERUSD | up | up 1% over 6h, then up 1% in 5m | 240m | goal 5%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 62 | $49.24 | 18 | $-23.63 | $68.70 | dies: test_not_positive, does_not_beat_shuffle |
| ASTERUSD | dip | down 1% over 6h, then down 1% in 5m | 60m | goal 3%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 76 | $431.32 | 51 | $-6.92 | $17.63 | dies: test_not_positive, does_not_beat_shuffle |
| VIRTUALUSD | up | up 2% over 6h, then up 1.5% in 5m | 240m | goal 8%, stop 1.5%, hold 120m, sell half at goal, trail rest 1.5% | 43 | $211.53 | 21 | $-97.20 | $-60.20 | dies: test_not_positive, does_not_beat_shuffle |
| VIRTUALUSD | dip | down 2% over 6h, then down 1% in 5m | 240m | goal 5%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 86 | $710.35 | 52 | $9.47 | $57.54 | dies: does_not_beat_shuffle |
| XPLUSD | up | up 3% over 6h, then up 1.5% in 5m | 60m | goal 5%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 73 | $596.15 | 49 | $-83.85 | $79.43 | dies: test_not_positive, does_not_beat_shuffle |
| XPLUSD | dip | down 1% over 6h, then down 0.5% in 5m | 60m | goal 3%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 587 | $816.91 | 440 | $118.48 | $342.24 | dies: does_not_beat_shuffle |
| ZECUSD | up | up 1% over 6h, then up 0.5% in 5m | 240m | goal 8%, stop 2.5%, hold 240m, sell half at goal, trail rest 2.5% | 350 | $790.14 | 299 | $479.02 | $655.77 | dies: does_not_beat_shuffle |
| ZECUSD | dip | down 2% over 6h, then down 0.5% in 5m | 60m | goal 8%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 443 | $532.55 | 343 | $26.96 | $386.54 | dies: does_not_beat_shuffle |

## Strongest-mover-only rows (portfolio over full-window coins)

| Family | Entry | Cooldown | Exit | Tune trades | Tune net | Test trades | Test net | Shuffle max | All-watched test trades / net | Result |
|---|---|---:|---|---:|---:|---:|---:|---:|---|---|
| up | up 2% over 6h, then up 0.5% in 5m | 60m | goal 8%, stop 2.5%, hold 120m, sell half at goal, trail rest 2.5% | 1404 | $1,382.52 | 1264 | $206.30 | $728.64 | 5640 / $-2,681.56 | dies: does_not_beat_shuffle |
| dip | down 1% over 6h, then down 0.5% in 5m | 60m | goal 5%, stop 1.5%, hold 240m, sell half at goal, trail rest 1.5% | 1126 | $1,949.93 | 1076 | $-759.75 | $-475.59 | 7859 / $-45.48 | dies: test_not_positive, does_not_beat_shuffle |

## Pooled all-watched grid — every 6h/5m threshold and cooldown (all 12 exits)

| Family | 6h | 5m | Cooldown | Tune trades | Tune net | Test trades | Test net |
|---|---:|---:|---:|---:|---:|---:|---:|
| up | 1% | 0.5% | 60m | 102474 | $-35,388.37 | 90444 | $-45,938.79 |
| up | 1% | 0.5% | 240m | 80080 | $-13,013.90 | 71405 | $-37,796.88 |
| up | 1% | 1% | 60m | 36889 | $-27,469.67 | 29518 | $-20,363.02 |
| up | 1% | 1% | 240m | 30396 | $-16,525.36 | 24670 | $-19,394.57 |
| up | 1% | 1.5% | 60m | 14122 | $-5,908.61 | 10978 | $-22,051.65 |
| up | 1% | 1.5% | 240m | 12312 | $-3,777.02 | 9612 | $-18,223.27 |
| up | 2% | 0.5% | 60m | 74538 | $-18,412.34 | 63666 | $-35,317.59 |
| up | 2% | 0.5% | 240m | 57960 | $-14,422.70 | 49853 | $-35,655.46 |
| up | 2% | 1% | 60m | 29859 | $-13,766.39 | 24050 | $-17,103.55 |
| up | 2% | 1% | 240m | 24300 | $-6,742.23 | 19870 | $-17,231.64 |
| up | 2% | 1.5% | 60m | 12260 | $-3,225.59 | 9561 | $-16,272.69 |
| up | 2% | 1.5% | 240m | 10620 | $-3,318.81 | 8316 | $-12,910.59 |
| up | 3% | 0.5% | 60m | 51376 | $6,315.03 | 44279 | $-43,037.12 |
| up | 3% | 0.5% | 240m | 39390 | $5,933.32 | 34234 | $-42,982.93 |
| up | 3% | 1% | 60m | 23751 | $-3,094.10 | 19202 | $-15,465.76 |
| up | 3% | 1% | 240m | 19020 | $3,389.31 | 15682 | $-13,222.95 |
| up | 3% | 1.5% | 60m | 10173 | $-3,262.28 | 8036 | $-11,290.04 |
| up | 3% | 1.5% | 240m | 8628 | $-2,744.43 | 6924 | $-8,420.51 |
| dip | 1% | 0.5% | 60m | 112861 | $-45,377.16 | 96418 | $-7,572.48 |
| dip | 1% | 0.5% | 240m | 85485 | $-30,472.59 | 73302 | $-5,448.78 |
| dip | 1% | 1% | 60m | 34402 | $15,802.26 | 29892 | $-10,016.78 |
| dip | 1% | 1% | 240m | 29074 | $24,869.97 | 24864 | $-19,243.68 |
| dip | 1% | 1.5% | 60m | 12514 | $14,312.36 | 12088 | $-14,763.33 |
| dip | 1% | 1.5% | 240m | 11040 | $20,164.91 | 10716 | $-26,236.69 |
| dip | 2% | 0.5% | 60m | 79586 | $-14,662.55 | 68798 | $8,656.58 |
| dip | 2% | 0.5% | 240m | 60252 | $4,647.16 | 51804 | $3,222.54 |
| dip | 2% | 1% | 60m | 28333 | $1,481.57 | 24848 | $-7,821.04 |
| dip | 2% | 1% | 240m | 23806 | $12,726.18 | 20532 | $-17,167.73 |
| dip | 2% | 1.5% | 60m | 11106 | $5,464.64 | 10836 | $-13,674.08 |
| dip | 2% | 1.5% | 240m | 9720 | $13,732.88 | 9564 | $-25,282.92 |
| dip | 3% | 0.5% | 60m | 52340 | $-20,437.75 | 45551 | $3,573.12 |
| dip | 3% | 0.5% | 240m | 38578 | $-5,794.54 | 33564 | $-6,250.12 |
| dip | 3% | 1% | 60m | 21859 | $-16,046.43 | 19457 | $-8,999.41 |
| dip | 3% | 1% | 240m | 18166 | $-2,507.01 | 15756 | $-19,367.87 |
| dip | 3% | 1.5% | 60m | 9222 | $-4,918.59 | 9214 | $-16,557.26 |
| dip | 3% | 1.5% | 240m | 7956 | $7,172.86 | 8016 | $-26,453.77 |

## Limits

- 5m bars; stop before goal; trail applies from the next bar after a new high. Partial sells half at the goal.
- Tune window Jan 1-Jun 30; test window Jul 1-Dec 16 UTC. Entry uses $0.10 push, $1,000 size, 0.08% round-trip contest cost.
- Strongest mode uses the same 30 full-window coins and one global position; all-watched mode lets every coin trade independently.
