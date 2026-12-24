# Contest tier test — new live Scout rule (2026-12-24)

Paper test only. Read-only data. No live rule, book, contest, console, bot or push was touched.

## Rule under test (now live for new pushes)

- Entry: any contest coin on a +2.50% close move over 24 minutes, at the signal minute close. Long only.
- Goal +2.00%, stop -1.50%, hold limit 180 minutes. Sells are exit signals only.
- Cost: 0.04% spread each side (0.08% round trip), no commission, charged on every trade.
- Honest engine: bar by bar, no future lows. Stop fills at min(bar open, stop line); goal fills at max(bar open, goal line); 1m high/low taps; stop wins a same-minute tie; hold exit at the close of minute t+180.
- Contest: starts at the tier size, passes at +12%, ends at -3% under the start, no time limit. Days to pass is a speed score only. Starts every 5th day from day 0.
- Depth cap: a coin's measured depth is its median Kraken spot hourly turnover (Kraken Trades depth_hourly, 2026-09-20 -> 2026-12-20) divided by 12, i.e. the coin's normal 5-minute traded dollars. If the slot size is larger than that depth, the position size is capped at the depth on every trade. Capped coins are named per tier.
- Pass criterion used for the one-line verdict: the rule passes a tier when at least half of the contest starts pass (+12% before -3%).

## Data: newest 1-minute tape on this machine

- Newest minute: **2026-12-24 18:49 UTC**. Sources (all read-only): `race_bars_combined_2026_01_01_now.npz` (13 coins, 2026-01-01 -> 2026-12-23 01:30 UTC), `ohlcv_cache.db` ohlcv1m (newest bars to 2026-12-24 18:49 UTC for every contest coin), `sandbox_new_coins_2026_12_22.db` (Aug 13..Dec 24 backfill, fills only missing minutes).
- Tape A (whole year): 2026-01-01 00:00 -> 2026-12-24 18:49 UTC, 515210 minutes (357.78 days), **13 coins**: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD. 72 contest starts.
- Tape B (newest 15-coin tape): 2026-10-13 00:00 -> 2026-12-24 18:49 UTC, 104810 minutes (72.78 days), **15 coins**: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, SUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, AIXBTUSD, HYPEUSD, ZECUSD. 15 contest starts.
- A coin counts for a tape when at least 99% of that tape's minutes have a 1m bar. Flat-filled minutes (no trades) still hold a flat bar at the prior close; the engine never triggers a stop or goal on them. Tape B adds SUSD and AIXBTUSD to the 13 whole-year coins: both have dense 1m data from 2026-10-13 00:00 UTC to the newest minute (72.8 days).
- Real-trade minutes (1m bars with volume) on Tape A: BTCUSD 99.9%, ETHUSD 99.5%, AVAXUSD 60.5%, ADAUSD 79.9%, NEARUSD 61.3%, SOLUSD 99.5%, UNIUSD 52.5%, XRPUSD 99.1%, SUIUSD 72.7%, TAOUSD 76.3%, TRXUSD 75.9%, HYPEUSD 74.2%, ZECUSD 80.8%.
- Real-trade minutes (1m bars with volume) on Tape B: BTCUSD 99.9%, ETHUSD 99.9%, AVAXUSD 75.3%, ADAUSD 86.2%, NEARUSD 93.0%, SOLUSD 99.9%, SUSD 100.0%, UNIUSD 77.8%, XRPUSD 99.8%, SUIUSD 83.8%, TAOUSD 80.3%, TRXUSD 85.5%, AIXBTUSD 100.0%, HYPEUSD 94.3%, ZECUSD 95.7%.
- Left out (39 of the 54 contest coins): see the table at the end.

## Tape A — whole-year 13 coins, 2026-01-01 00:00 -> 2026-12-24 18:49 UTC

515210 minutes (357.78 days), 13 coins, 16859 signal trades before slot allocation.

| Tier | Contests run | Passed | Pass rate | Median days to pass | Worst days to pass | Worst single loss | Trades/day | Net $ whole tape | Runs hitting -3% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 · 1 slot all-in ($1,000) | 72 | 21 | 29.2% | 9.77 | 40.81 | -$38.54 | 4.12 | -$1,225.39 | 51 |
| $10,000 · 1 slot all-in ($10,000) | 72 | 24 | 33.3% | 10.61 | 50.64 | -$243.65 | 4.12 | -$8,470.50 | 48 |
| $10,000 · 2 slots x $5,000 | 72 | 21 | 29.2% | 8.80 | 50.88 | -$121.82 | 7.37 | -$11,332.06 | 51 |
| $25,000 · 1 slot all-in ($25,000) | 72 | 25 | 34.7% | 10.88 | 50.80 | -$529.77 | 4.12 | -$20,502.72 | 47 |
| $100,000 · 1 slot all-in ($100,000) | 72 | 11 | 15.3% | 49.98 | 64.81 | -$1,580.00 | 4.12 | -$27,605.69 | 56 |

Outcome counts of the full walk (all scheduled trades):

| Tier | Trades | stop | goal | time | Win rate | Avg notional $ | Capped trades | Coins capped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 · 1 slot all-in ($1,000) | 1474 | 785 | 598 | 91 | 42.7% | $1,000 | 0 | 0 |
| $10,000 · 1 slot all-in ($10,000) | 1474 | 785 | 598 | 91 | 42.7% | $8,971 | 351 | 5 |
| $10,000 · 2 slots x $5,000 | 2637 | 1419 | 1060 | 158 | 42.6% | $4,857 | 327 | 3 |
| $25,000 · 1 slot all-in ($25,000) | 1474 | 785 | 598 | 91 | 42.7% | $18,012 | 886 | 8 |
| $100,000 · 1 slot all-in ($100,000) | 1474 | 785 | 598 | 91 | 42.7% | $26,899 | 1454 | 12 |

Capped coins per tier (slot size larger than measured depth on at least one trade):

- $1,000 · 1 slot all-in ($1,000): none capped.
- $10,000 · 1 slot all-in ($10,000): ADAUSD (38/38 trades, median depth $6,713, median size $6,713); AVAXUSD (38/38 trades, median depth $3,908, median size $3,908); TAOUSD (130/130 trades, median depth $8,023, median size $8,023); TRXUSD (21/21 trades, median depth $2,089, median size $2,089); UNIUSD (124/124 trades, median depth $4,053, median size $4,053).
- $10,000 · 2 slots x $5,000: AVAXUSD (79/79 trades, median depth $3,908, median size $3,908); TRXUSD (28/28 trades, median depth $2,089, median size $2,089); UNIUSD (220/220 trades, median depth $4,053, median size $4,053).
- $25,000 · 1 slot all-in ($25,000): ADAUSD (38/38 trades, median depth $6,713, median size $6,713); AVAXUSD (38/38 trades, median depth $3,908, median size $3,908); HYPEUSD (142/142 trades, median depth $15,991, median size $15,991); NEARUSD (328/328 trades, median depth $21,038, median size $21,038); SUIUSD (65/65 trades, median depth $10,546, median size $10,546); TAOUSD (130/130 trades, median depth $8,023, median size $8,023); TRXUSD (21/21 trades, median depth $2,089, median size $2,089); UNIUSD (124/124 trades, median depth $4,053, median size $4,053).
- $100,000 · 1 slot all-in ($100,000): ADAUSD (38/38 trades, median depth $6,713, median size $6,713); AVAXUSD (38/38 trades, median depth $3,908, median size $3,908); ETHUSD (32/32 trades, median depth $99,789, median size $99,789); HYPEUSD (142/142 trades, median depth $15,991, median size $15,991); NEARUSD (328/328 trades, median depth $21,038, median size $21,038); SOLUSD (13/13 trades, median depth $41,723, median size $41,723); SUIUSD (65/65 trades, median depth $10,546, median size $10,546); TAOUSD (130/130 trades, median depth $8,023, median size $8,023); TRXUSD (21/21 trades, median depth $2,089, median size $2,089); UNIUSD (124/124 trades, median depth $4,053, median size $4,053); XRPUSD (26/26 trades, median depth $46,652, median size $46,652); ZECUSD (497/497 trades, median depth $41,954, median size $41,954).

One plain sentence per tier:

- **$1,000 · 1 slot all-in ($1,000)**: DOES NOT PASS — 21 of 72 starts reached +12% (median 9.77 days), 51 of 72 hit -3%, worst single loss -$38.54.
- **$10,000 · 1 slot all-in ($10,000)**: DOES NOT PASS — 24 of 72 starts reached +12% (median 10.61 days), 48 of 72 hit -3%, worst single loss -$243.65.
- **$10,000 · 2 slots x $5,000**: DOES NOT PASS — 21 of 72 starts reached +12% (median 8.80 days), 51 of 72 hit -3%, worst single loss -$121.82.
- **$25,000 · 1 slot all-in ($25,000)**: DOES NOT PASS — 25 of 72 starts reached +12% (median 10.88 days), 47 of 72 hit -3%, worst single loss -$529.77.
- **$100,000 · 1 slot all-in ($100,000)**: DOES NOT PASS — 11 of 72 starts reached +12% (median 49.98 days), 56 of 72 hit -3%, worst single loss -$1,580.00.

## Tape B — newest 15-coin tape, 2026-10-13 00:00 -> 2026-12-24 18:49 UTC

104810 minutes (72.78 days), 15 coins, 6123 signal trades before slot allocation.

| Tier | Contests run | Passed | Pass rate | Median days to pass | Worst days to pass | Worst single loss | Trades/day | Net $ whole tape | Runs hitting -3% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 · 1 slot all-in ($1,000) | 15 | 3 | 20.0% | 6.69 | 10.87 | -$38.54 | 4.99 | -$175.69 | 12 |
| $10,000 · 1 slot all-in ($10,000) | 15 | 5 | 33.3% | 10.86 | 16.63 | -$211.91 | 4.99 | $267.66 | 9 |
| $10,000 · 2 slots x $5,000 | 15 | 3 | 20.0% | 7.43 | 11.79 | -$117.41 | 8.79 | -$1,938.19 | 12 |
| $25,000 · 1 slot all-in ($25,000) | 15 | 3 | 20.0% | 6.79 | 10.86 | -$529.77 | 4.99 | $79.16 | 11 |
| $100,000 · 1 slot all-in ($100,000) | 15 | 0 | 0.0% | - | - | -$1,580.00 | 4.99 | -$4,338.66 | 11 |

Outcome counts of the full walk (all scheduled trades):

| Tier | Trades | stop | goal | time | Win rate | Avg notional $ | Capped trades | Coins capped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| $1,000 · 1 slot all-in ($1,000) | 363 | 201 | 135 | 27 | 38.6% | $711 | 111 | 2 |
| $10,000 · 1 slot all-in ($10,000) | 363 | 201 | 135 | 27 | 38.6% | $6,211 | 153 | 7 |
| $10,000 · 2 slots x $5,000 | 640 | 363 | 231 | 46 | 37.5% | $3,222 | 271 | 5 |
| $25,000 · 1 slot all-in ($25,000) | 363 | 201 | 135 | 27 | 38.6% | $13,557 | 238 | 9 |
| $100,000 · 1 slot all-in ($100,000) | 363 | 201 | 135 | 27 | 38.6% | $21,631 | 354 | 12 |

Capped coins per tier (slot size larger than measured depth on at least one trade):

- $1,000 · 1 slot all-in ($1,000): AIXBTUSD (52/52 trades, median depth $9, median size $9); SUSD (59/59 trades, median depth $98, median size $98).
- $10,000 · 1 slot all-in ($10,000): ADAUSD (1/1 trades, median depth $6,713, median size $6,713); AIXBTUSD (52/52 trades, median depth $9, median size $9); AVAXUSD (8/8 trades, median depth $3,908, median size $3,908); SUSD (59/59 trades, median depth $98, median size $98); TAOUSD (3/3 trades, median depth $8,023, median size $8,023); TRXUSD (18/18 trades, median depth $2,089, median size $2,089); UNIUSD (12/12 trades, median depth $4,053, median size $4,053).
- $10,000 · 2 slots x $5,000: AIXBTUSD (101/101 trades, median depth $9, median size $9); AVAXUSD (17/17 trades, median depth $3,908, median size $3,908); SUSD (109/109 trades, median depth $98, median size $98); TRXUSD (20/20 trades, median depth $2,089, median size $2,089); UNIUSD (24/24 trades, median depth $4,053, median size $4,053).
- $25,000 · 1 slot all-in ($25,000): ADAUSD (1/1 trades, median depth $6,713, median size $6,713); AIXBTUSD (52/52 trades, median depth $9, median size $9); AVAXUSD (8/8 trades, median depth $3,908, median size $3,908); HYPEUSD (29/29 trades, median depth $15,991, median size $15,991); NEARUSD (56/56 trades, median depth $21,038, median size $21,038); SUSD (59/59 trades, median depth $98, median size $98); TAOUSD (3/3 trades, median depth $8,023, median size $8,023); TRXUSD (18/18 trades, median depth $2,089, median size $2,089); UNIUSD (12/12 trades, median depth $4,053, median size $4,053).
- $100,000 · 1 slot all-in ($100,000): ADAUSD (1/1 trades, median depth $6,713, median size $6,713); AIXBTUSD (52/52 trades, median depth $9, median size $9); AVAXUSD (8/8 trades, median depth $3,908, median size $3,908); ETHUSD (5/5 trades, median depth $99,789, median size $99,789); HYPEUSD (29/29 trades, median depth $15,991, median size $15,991); NEARUSD (56/56 trades, median depth $21,038, median size $21,038); SOLUSD (1/1 trades, median depth $41,723, median size $41,723); SUSD (59/59 trades, median depth $98, median size $98); TAOUSD (3/3 trades, median depth $8,023, median size $8,023); TRXUSD (18/18 trades, median depth $2,089, median size $2,089); UNIUSD (12/12 trades, median depth $4,053, median size $4,053); ZECUSD (110/110 trades, median depth $41,954, median size $41,954).

One plain sentence per tier:

- **$1,000 · 1 slot all-in ($1,000)**: DOES NOT PASS — 3 of 15 starts reached +12% (median 6.69 days), 12 of 15 hit -3%, worst single loss -$38.54.
- **$10,000 · 1 slot all-in ($10,000)**: DOES NOT PASS — 5 of 15 starts reached +12% (median 10.86 days), 9 of 15 hit -3%, worst single loss -$211.91.
- **$10,000 · 2 slots x $5,000**: DOES NOT PASS — 3 of 15 starts reached +12% (median 7.43 days), 12 of 15 hit -3%, worst single loss -$117.41.
- **$25,000 · 1 slot all-in ($25,000)**: DOES NOT PASS — 3 of 15 starts reached +12% (median 6.79 days), 11 of 15 hit -3%, worst single loss -$529.77.
- **$100,000 · 1 slot all-in ($100,000)**: DOES NOT PASS — 0 of 15 starts reached +12%, 11 of 15 hit -3%, worst single loss -$1,580.00.

## Measured depth per coin

| Coin | Hours with trades | Median hourly turnover | Measured depth (5-min) | Capped at |
|---|---:|---:|---:|---|
| BTCUSD | 2185 | $4,308,184 | $359,015 | none |
| ETHUSD | 2185 | $1,197,473 | $99,789 | $100,000 1-slot |
| AVAXUSD | 2176 | $46,891 | $3,908 | $10,000 1-slot, $10,000 2x$5,000, $25,000 1-slot, $100,000 1-slot |
| ADAUSD | 2174 | $80,551 | $6,713 | $10,000 1-slot, $25,000 1-slot, $100,000 1-slot |
| NEARUSD | 2180 | $252,455 | $21,038 | $25,000 1-slot, $100,000 1-slot |
| SOLUSD | 2185 | $500,674 | $41,723 | $100,000 1-slot |
| SUSD | 1997 | $1,174 | $98 | $1,000 1-slot, $10,000 1-slot, $10,000 2x$5,000, $25,000 1-slot, $100,000 1-slot |
| UNIUSD | 2168 | $48,640 | $4,053 | $10,000 1-slot, $10,000 2x$5,000, $25,000 1-slot, $100,000 1-slot |
| XRPUSD | 2184 | $559,824 | $46,652 | $100,000 1-slot |
| SUIUSD | 2179 | $126,555 | $10,546 | $25,000 1-slot, $100,000 1-slot |
| TAOUSD | 2175 | $96,271 | $8,023 | $10,000 1-slot, $25,000 1-slot, $100,000 1-slot |
| TRXUSD | 2173 | $25,065 | $2,089 | $10,000 1-slot, $10,000 2x$5,000, $25,000 1-slot, $100,000 1-slot |
| AIXBTUSD | 937 | $107 | $9 | $1,000 1-slot, $10,000 1-slot, $10,000 2x$5,000, $25,000 1-slot, $100,000 1-slot |
| HYPEUSD | 2183 | $191,887 | $15,991 | $25,000 1-slot, $100,000 1-slot |
| ZECUSD | 2181 | $503,451 | $41,954 | $100,000 1-slot |

## Coins left out

| Coin | Why |
|---|---|
| LINKUSD | live cache dense only 13.6 days (2026-12-11 04:17 -> newest); live cache 54255 bars since 2026-09-03 06:00 |
| BCHUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4508 bars since 2026-12-21 15:43; backfill 3726 bars 2026-08-13 00:01..2026-08-22 01:30 (sparse) |
| DOGEUSD | no 1m bars in the live cache; only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape |
| ARBUSD | live cache dense only 13.6 days (2026-12-11 04:07 -> newest); live cache 53606 bars since 2026-09-03 06:00 |
| AAVEUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4508 bars since 2026-12-21 15:43; backfill 3754 bars 2026-08-13 00:04..2026-08-21 02:33 (sparse) |
| BNBUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4508 bars since 2026-12-21 15:43; backfill 5473 bars 2026-08-13 00:00..2026-08-20 00:16 (sparse) |
| CRVUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 43063 bars since 2026-09-03 06:02 |
| DOTUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 56565 bars since 2026-09-03 06:00 |
| FILUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 40048 bars since 2026-09-03 06:03 |
| GRASSUSD | live cache dense only 13.6 days (2026-12-11 03:42 -> newest); live cache 27623 bars since 2026-09-03 06:17 |
| HBARUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 49962 bars since 2026-09-03 06:00 |
| INJUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4508 bars since 2026-12-21 15:44; backfill 122288 bars 2026-08-13 00:03..2026-12-24 16:50 (sparse) |
| KAITOUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4508 bars since 2026-12-21 15:44; backfill 18779 bars 2026-08-13 00:00..2026-12-24 15:08 (sparse) |
| LDOUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 33006 bars since 2026-09-03 06:02 |
| LTCUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 59024 bars since 2026-09-03 06:00 |
| MOODENGUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 31571 bars since 2026-09-03 06:03 |
| PNUTUSD | live cache dense only 2.6 days (2026-12-22 04:12 -> newest); live cache 4492 bars since 2026-12-21 15:44; backfill 2977 bars 2026-08-13 00:27..2026-08-29 11:41 (sparse) |
| TRUMPUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4847 bars since 2026-12-21 10:03 |
| WLDUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 46779 bars since 2026-09-03 06:04 |
| ALGOUSD | live cache dense only 13.6 days (2026-12-11 04:07 -> newest); live cache 48083 bars since 2026-09-03 06:00 |
| APTUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 42893 bars since 2026-09-03 06:00 |
| ATOMUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 43193 bars since 2026-09-03 06:00 |
| ETCUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4848 bars since 2026-12-21 10:03 |
| JTOUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4508 bars since 2026-12-21 15:44; backfill 64670 bars 2026-08-13 00:13..2026-12-24 17:35 (sparse) |
| JUPUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 42456 bars since 2026-09-03 06:00 |
| ONDOUSD | live cache dense only 13.6 days (2026-12-11 04:09 -> newest); live cache 52466 bars since 2026-09-03 06:00 |
| OPUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 39791 bars since 2026-09-03 06:02 |
| POLUSD | live cache dense only 13.6 days (2026-12-11 04:08 -> newest); live cache 41050 bars since 2026-09-03 06:00 |
| POPCATUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4508 bars since 2026-12-21 15:44; backfill 1997 bars 2026-08-13 00:04..2026-08-22 00:01 (sparse) |
| RENDERUSD | live cache dense only 13.6 days (2026-12-11 04:18 -> newest); live cache 44652 bars since 2026-09-03 06:06 |
| STXUSD | live cache dense only 3.1 days (2026-12-21 15:44 -> newest); live cache 4508 bars since 2026-12-21 15:44; backfill 3684 bars 2026-08-13 00:00..2026-08-25 04:38 (sparse) |
| TIAUSD | live cache dense only 13.6 days (2026-12-11 04:17 -> newest); live cache 47886 bars since 2026-09-03 06:02 |
| WIFUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 43076 bars since 2026-09-03 06:06 |
| ASTERUSD | live cache dense only 3.1 days (2026-12-21 15:43 -> newest); live cache 4508 bars since 2026-12-21 15:43; backfill 3355 bars 2026-08-13 00:05..2026-08-25 13:19 (sparse) |
| FARTCOINUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 44274 bars since 2026-09-03 06:00 |
| PENGUUSD | live cache dense only 13.6 days (2026-12-11 04:07 -> newest); live cache 49564 bars since 2026-09-03 06:00 |
| PUMPUSD | live cache dense only 13.6 days (2026-12-11 03:41 -> newest); live cache 48338 bars since 2026-09-03 06:00 |
| VIRTUALUSD | live cache dense only 3.1 days (2026-12-21 15:45 -> newest); live cache 4505 bars since 2026-12-21 15:45; backfill 1770 bars 2026-08-13 00:04..2026-08-21 07:47 (sparse) |
| XPLUSD | live cache dense only 13.6 days (2026-12-11 03:42 -> newest); live cache 42888 bars since 2026-09-03 06:00 |

## Notes

- The live Scout cache has dense 1m rows only for the recent stretch (most other coins from 2026-12-11 or 2026-12-21); the Aug 13..Dec 24 backfill for the new coins is sparse (for example INJUSD 124,372 bars over 134 days, JTOUSD 68,036, KAITOUSD 23,021), so those coins cannot carry a bar-by-bar contest run. They are left out and named above.
- Tape A is the same 13-coin tape and the same 72-start grid as the earlier reports, extended with the newest bars to 2026-12-24 18:49 UTC, so the $1,000 row is the baseline check of the same rule. The earlier exit-grid report gave 24 of 72 starts for this rule with own-coin spreads plus a 5m depth drag; here the fixed 0.08% round-trip cost applies to every coin and the tape is slightly longer, so the baseline count is the number shown in this report.
- Measured depth comes from the Kraken Trades hourly turnover table (Kraken spot prints). SUSD and AIXBTUSD trade in only a small part of each day, so their measured depth is small; the live 1m cache volume for these two coins is incomplete (many minutes show zero volume while the close moves), so the hourly Trades table is used instead of tape volume for every coin.
- For the 2-slot tier, the worst balance check adds the worst mark of both open positions; this slightly overstates a same-minute joint low. With one slot it is exact.
- Net dollars over the whole tape is the sum of every scheduled trade on the tier's slot size (after the depth cap). Trades/day is scheduled trades divided by tape days.
- Each tier uses a fixed slot size per trade (not compounding): $1,000 / $10,000 / $5,000 x 2 / $25,000 / $100,000.

## What the numbers say

- Tape A: $1,000 · 1 slot all-in ($1,000): 21/72 passed (worst loss -$38.54, net -$1,225.39); $10,000 · 1 slot all-in ($10,000): 24/72 passed (worst loss -$243.65, net -$8,470.50); $10,000 · 2 slots x $5,000: 21/72 passed (worst loss -$121.82, net -$11,332.06); $25,000 · 1 slot all-in ($25,000): 25/72 passed (worst loss -$529.77, net -$20,502.72); $100,000 · 1 slot all-in ($100,000): 11/72 passed (worst loss -$1,580.00, net -$27,605.69).
- Tape B: $1,000 · 1 slot all-in ($1,000): 3/15 passed (worst loss -$38.54, net -$175.69); $10,000 · 1 slot all-in ($10,000): 5/15 passed (worst loss -$211.91, net $267.66); $10,000 · 2 slots x $5,000: 3/15 passed (worst loss -$117.41, net -$1,938.19); $25,000 · 1 slot all-in ($25,000): 3/15 passed (worst loss -$529.77, net $79.16); $100,000 · 1 slot all-in ($100,000): 0/15 passed (worst loss -$1,580.00, net -$4,338.66).

Files: `contest_tier_test_2026_12_24.py`, `contest_tier_test_2026_12_24.json`, `CONTEST_TIER_TEST_2026_12_24.md`.
