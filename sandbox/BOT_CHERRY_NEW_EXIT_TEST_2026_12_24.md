# Bot cherry-picker — old exit vs new exit on the newest 1-minute tape

Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache or push was changed.

## Rules tested

- **Entry (bot cherry picker)**: +2.50% close move over 24 minutes, long only. Strongest mover wins. BTC gate: completed 15-minute close above a rising 20-period EMA. One position at a time. 90-minute same-coin duplicate-buy cooldown.
- **Old exit**: goal +1.50%, stop -1.25%, hold 180 minutes (stop first on a same-minute tie).
- **New exit**: goal +2.00%, stop -1.50%, hold 180 minutes (stop first on a same-minute tie).
- **Cost**: 1.60% round trip on every trade, charged as 0.80% per side on both the buy and the sell. No extra spread added.
- **Sizing**: start balance $381.25. Each buy spends 35% of current cash, with a $50 minimum ticket. One position at a time.
- **Fills**: honest 1-minute bar engine. Stop fills at min(bar open, stop line); goal fills at max(bar open, goal line); high/low taps; stop wins a same-minute tie; hold exits at the close of minute t+180 (or last close if the tape ends).
- **Watch list**: the live bot only scans pairs on the Scout watch list, but there is no stored historical watch list. This test treats every coin with dense 1-minute history as eligible, coin by coin and in the one-position portfolio.

## Data

- Newest minute: **2026-12-24 20:02 UTC**.
- Sources (all read-only): `race_bars_combined_2026_01_01_now.npz` (13 whole-year coins), `ohlcv_cache.db` ohlcv1m (newest bars), `sandbox_new_coins_2026_12_22.db` (fills only missing minutes).
- **Newest 15-coin tape (primary)**: 2026-10-13 00:00 -> 2026-12-24 20:02 UTC, 104883 minutes (72.84 days), 15 coins: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, SUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, AIXBTUSD, HYPEUSD, ZECUSD.
- **Whole-year 13-coin cross-check**: 2026-01-01 00:00 -> 2026-12-24 20:02 UTC, 515283 minutes (357.84 days), 13 coins: BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD.
- Left out of the 54 contest coins (lack of dense 1-minute history over the newest window): **39 coins**. Table at the end.

## Primary: newest 15-coin tape

104883 minutes (72.84 days), 15 coins. BTC gate open 10.9% of minutes; 529 coin-minute signals before slot allocation.

| Exit | Trades | Win rate after cost | Mean per trade after cost | Net $ over tape | Worst single loss | Worst run of losses | Best coin by net | Worst coin by net | Coins flipping old-neg -> new-pos (standalone) |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| Old exit: goal +1.50%, stop -1.25%, hold 180m | 32 | 3.1% | -1.345% (-$1.67/trade) | -$53.55 | -$3.79 | 18 | AIXBTUSD $0.28 | SUSD -$18.96 | — |
| New exit: goal +2.00%, stop -1.50%, hold 180m | 31 | 45.2% | -1.357% (-$1.69/trade) | -$52.50 | -$4.13 | 4 | HYPEUSD $0.90 | ZECUSD -$18.31 | 1 |

- Coin-by-coin standalone net: coins positive under the new exit that were negative under the old exit: **1** (TAOUSD (-$0.30 -> $1.03)).
- In the one-position portfolio by coin net: 1 coin(s) flip from negative to positive: HYPEUSD.
- Outcome counts: old {'goal': 17, 'stop': 14, 'time': 1}; new {'goal': 14, 'stop': 14, 'time': 3}.

### Balance and daily check

| Exit | Start | Ending balance | Return | Min equity | Worst day close | Down days (UTC) | Any day close below start? |
|---|---:|---:|---:|---:|---:|---:|---|
| Old exit: goal +1.50%, stop -1.25%, hold 180m | $381.25 | $327.70 | -14.05% | $327.70 | 2026-10-13 -$7.83 (-2.06%) | 12 of 73 | yes |
| New exit: goal +2.00%, stop -1.50%, hold 180m | $381.25 | $328.75 | -13.77% | $328.75 | 2026-10-20 -$10.70 (-2.97%) | 12 of 73 | yes |

Denver-day check (the bot's day_close timezone): old: 12 down days of 74, worst -$11.55, any day close below start: yes; new: 10 down days of 74, worst -$14.59, any day close below start: yes.

### Coin-by-coin standalone runs (same $381.25 start, 35% ticket, $50 minimum)

Each coin is run alone (one position, same entry, BTC gate and cooldown) to show what the coin itself did under each exit.

| Coin | Old trades | Old win% | Old mean/trade | Old net $ | Old final | New trades | New win% | New mean/trade | New net $ | New final | Flip neg->pos |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| BTCUSD | 0 | 0.0% | +0.000% | $0.00 | $381.25 | 0 | 0.0% | +0.000% | $0.00 | $381.25 | no |
| ETHUSD | 1 | 0.0% | -2.840% | -$3.79 | $377.46 | 1 | 0.0% | -3.088% | -$4.12 | $377.13 | no |
| AVAXUSD | 1 | 0.0% | -0.112% | -$0.15 | $381.10 | 1 | 0.0% | -3.109% | -$4.15 | $377.10 | no |
| ADAUSD | 2 | 0.0% | -0.112% | -$0.30 | $380.95 | 2 | 50.0% | -1.352% | -$3.61 | $377.64 | no |
| NEARUSD | 9 | 0.0% | -1.021% | -$12.13 | $369.12 | 9 | 66.7% | -0.773% | -$9.24 | $372.01 | no |
| SOLUSD | 1 | 0.0% | -2.840% | -$3.79 | $377.46 | 1 | 0.0% | -3.088% | -$4.12 | $377.13 | no |
| SUSD | 9 | 0.0% | -1.628% | -$19.14 | $362.11 | 9 | 44.4% | -1.559% | -$18.38 | $362.87 | no |
| UNIUSD | 4 | 0.0% | -1.476% | -$7.83 | $373.42 | 4 | 50.0% | -1.378% | -$7.33 | $373.92 | no |
| XRPUSD | 1 | 0.0% | -2.840% | -$3.79 | $377.46 | 1 | 0.0% | -3.088% | -$4.12 | $377.13 | no |
| SUIUSD | 3 | 0.0% | -1.059% | -$4.24 | $377.01 | 3 | 66.7% | -0.773% | -$3.11 | $378.14 | no |
| TAOUSD | 2 | 0.0% | -0.112% | -$0.30 | $380.95 | 2 | 100.0% | +0.384% | $1.03 | $382.28 | yes |
| TRXUSD | 0 | 0.0% | +0.000% | $0.00 | $381.25 | 0 | 0.0% | +0.000% | $0.00 | $381.25 | no |
| AIXBTUSD | 1 | 100.0% | +0.337% | $0.45 | $381.70 | 1 | 100.0% | +0.694% | $0.93 | $382.18 | no |
| HYPEUSD | 4 | 0.0% | -0.794% | -$4.23 | $377.02 | 4 | 75.0% | -0.484% | -$2.60 | $378.65 | no |
| ZECUSD | 10 | 0.0% | -1.362% | -$17.83 | $363.42 | 10 | 30.0% | -1.514% | -$19.77 | $361.48 | no |

### One-position portfolio by coin net

| Coin | Old trades | Old net $ | New trades | New net $ |
|---|---:|---:|---:|---:|
| AIXBTUSD | 1 | $0.28 | 0 | $0.00 |
| HYPEUSD | 2 | -$0.26 | 2 | $0.90 |
| NEARUSD | 7 | -$10.85 | 8 | -$8.85 |
| SUSD | 9 | -$18.96 | 7 | -$14.70 |
| UNIUSD | 3 | -$7.38 | 4 | -$11.53 |
| ZECUSD | 10 | -$16.38 | 10 | -$18.31 |

## Cross-check: whole-year 13-coin tape

515283 minutes (357.84 days), 13 coins. BTC gate open 4.6% of minutes; 1034 coin-minute signals before slot allocation.

| Exit | Trades | Win rate after cost | Mean per trade after cost | Net $ over tape | Worst single loss | Worst run of losses | Best coin by net | Worst coin by net | Coins flipping old-neg -> new-pos (standalone) |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| Old exit: goal +1.50%, stop -1.25%, hold 180m | 50 | 0.0% | -1.363% (-$1.62/trade) | -$81.25 | -$3.90 | 50 | NEARUSD -$0.06 | ZECUSD -$21.89 | — |
| New exit: goal +2.00%, stop -1.50%, hold 180m | 47 | 38.3% | -1.592% (-$1.88/trade) | -$88.27 | -$4.10 | 6 | UNIUSD -$2.23 | ZECUSD -$31.67 | 0 |

- Coin-by-coin standalone net: coins positive under the new exit that were negative under the old exit: **0**.
- In the one-position portfolio by coin net: 0 coin(s) flip from negative to positive.
- Outcome counts: old {'goal': 26, 'stop': 21, 'time': 3}; new {'time': 5, 'stop': 24, 'goal': 18}.

### Balance and daily check

| Exit | Start | Ending balance | Return | Min equity | Worst day close | Down days (UTC) | Any day close below start? |
|---|---:|---:|---:|---:|---:|---:|---|
| Old exit: goal +1.50%, stop -1.25%, hold 180m | $381.25 | $300.00 | -21.31% | $300.00 | 2026-02-02 -$16.40 (-5.12%) | 21 of 358 | yes |
| New exit: goal +2.00%, stop -1.50%, hold 180m | $381.25 | $292.98 | -23.15% | $292.98 | 2026-02-02 -$15.57 (-5.01%) | 16 of 358 | yes |

Denver-day check (the bot's day_close timezone): old: 19 down days of 359, worst -$13.72, any day close below start: yes; new: 17 down days of 359, worst -$9.35, any day close below start: yes.

## One plain sentence

No: the new exit does not pay on the bot's real 1.60% round-trip cost (mean -1.357% per trade, ending at $328.75 from $381.25 vs $327.70 for the old exit), and it should not replace the bot's current exit.

## What I need from Anthony

1. Confirm the old exit to compare: your note says +1.50% goal, but the live bot code now lifts the small-balance goal to +2.60% (round-trip fee 1.60% + 1.00% margin). I tested the +1.50% old exit exactly as you stated.
2. Confirm whether the live watch-list filter should be replayed. There is no saved watch-list history, so I tested every coin with dense 1-minute history (15 coins) instead of only pairs that were on the watch list at each past minute.

## Coins left out

39 of the 54 contest coins lack dense 1-minute history over 2026-10-13 -> newest (99% of minutes needed).

| Coin | Why left out |
|---|---|
| LINKUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 54327 bars since 2026-09-03 06:00 |
| BCHUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4580 bars since 2026-12-21 15:43; backfill 3726 bars 2026-08-13 00:01..2026-08-22 01:30 (sparse) |
| DOGEUSD | no 1m bars in the live cache; only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape |
| ARBUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 53680 bars since 2026-09-03 06:00 |
| AAVEUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4582 bars since 2026-12-21 15:43; backfill 3754 bars 2026-08-13 00:04..2026-08-21 02:33 (sparse) |
| BNBUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4580 bars since 2026-12-21 15:43; backfill 5473 bars 2026-08-13 00:00..2026-08-20 00:16 (sparse) |
| CRVUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 43135 bars since 2026-09-03 06:02 |
| DOTUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 56637 bars since 2026-09-03 06:00 |
| FILUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 40120 bars since 2026-09-03 06:03 |
| GRASSUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 27695 bars since 2026-09-03 06:17 |
| HBARUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 50034 bars since 2026-09-03 06:00 |
| INJUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4580 bars since 2026-12-21 15:44; backfill 122288 bars 2026-08-13 00:03..2026-12-24 16:50 (sparse) |
| KAITOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4580 bars since 2026-12-21 15:44; backfill 18779 bars 2026-08-13 00:00..2026-12-24 15:08 (sparse) |
| LDOUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 33078 bars since 2026-09-03 06:02 |
| LTCUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 59096 bars since 2026-09-03 06:00 |
| MOODENGUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 31643 bars since 2026-09-03 06:03 |
| PNUTUSD | live cache dense only 2.7 days (2026-12-22 04:12 -> newest); live cache 4564 bars since 2026-12-21 15:44; backfill 2977 bars 2026-08-13 00:27..2026-08-29 11:41 (sparse) |
| TRUMPUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4921 bars since 2026-12-21 10:03 |
| WLDUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 46853 bars since 2026-09-03 06:04 |
| ALGOUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 48157 bars since 2026-09-03 06:00 |
| APTUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 42967 bars since 2026-09-03 06:00 |
| ATOMUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 43267 bars since 2026-09-03 06:00 |
| ETCUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4920 bars since 2026-12-21 10:03 |
| JTOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4580 bars since 2026-12-21 15:44; backfill 64670 bars 2026-08-13 00:13..2026-12-24 17:35 (sparse) |
| JUPUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 42528 bars since 2026-09-03 06:00 |
| ONDOUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 52538 bars since 2026-09-03 06:00 |
| OPUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 39863 bars since 2026-09-03 06:02 |
| POLUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 41122 bars since 2026-09-03 06:00 |
| POPCATUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4580 bars since 2026-12-21 15:44; backfill 1997 bars 2026-08-13 00:04..2026-08-22 00:01 (sparse) |
| RENDERUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 44724 bars since 2026-09-03 06:06 |
| STXUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4580 bars since 2026-12-21 15:44; backfill 3684 bars 2026-08-13 00:00..2026-08-25 04:38 (sparse) |
| TIAUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 47960 bars since 2026-09-03 06:02 |
| WIFUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 43150 bars since 2026-09-03 06:06 |
| ASTERUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4582 bars since 2026-12-21 15:43; backfill 3355 bars 2026-08-13 00:05..2026-08-25 13:19 (sparse) |
| FARTCOINUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 44346 bars since 2026-09-03 06:00 |
| PENGUUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 49636 bars since 2026-09-03 06:00 |
| PUMPUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 48410 bars since 2026-09-03 06:00 |
| VIRTUALUSD | live cache dense only 3.2 days (2026-12-21 15:45 -> newest); live cache 4579 bars since 2026-12-21 15:45; backfill 1770 bars 2026-08-13 00:04..2026-08-21 07:47 (sparse) |
| XPLUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 42962 bars since 2026-09-03 06:00 |

Engine caveats: no stored historical watch list; flat-filled tape minutes are included only where the source marks a bar valid; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the 180-minute hold; an open trade at the tape end is marked at the last valid close.

