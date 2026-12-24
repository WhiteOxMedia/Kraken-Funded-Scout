# Little brother cost wall — exit grid at five round-trip costs (2026-12-24)

Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache, DB or push was changed.

## Rules held fixed

- **Entry:** +2.50% close move over 24 minutes, long only; strongest mover; completed 15-minute BTC close above a rising 20-period EMA; one position; 90-minute same-coin duplicate-buy cooldown.
- **Sizing:** start $381.25; 35% ticket; $50 minimum ticket.
- **Exit grid:** goals +1.50%, +2.00%, +2.60%; stops -1.25%, -1.50%; hold 180 minutes (stop first on a same-minute tie).
- **Cost:** charged on entry and on exit, not taken out of the price the bot sees. Each row is: net = gross - 2 x side - side x gross, where side = round-trip cost / 2.
- **Fills:** honest 1-minute bar engine; stop fills at min(bar open, stop), goal fills at max(bar open, goal), stop wins a same-minute tie, hold exits at the close of minute t+180 (or last close at tape end).
- **Watch list:** no stored historical Scout watch list exists; every coin with dense 1-minute history is eligible. Confirm this if the live watch-list filter must be replayed.

## Data

- Newest minute: **2026-12-24 20:41 UTC**.
- Sources (read-only): `race_bars_combined_2026_01_01_now.npz`, `ohlcv_cache.db` ohlcv1m, `sandbox_new_coins_2026_12_22.db` (missing minutes only).
- **Primary Tape B (newest 15 coins):** 2026-10-13 00:00 -> 2026-12-24 20:41 UTC, 104922 minutes (72.86 days): BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, SUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, AIXBTUSD, HYPEUSD, ZECUSD.
- **Cross-check Tape A (whole-year 13 coins):** 2026-01-01 00:00 -> 2026-12-24 20:41 UTC, 515322 minutes (357.86 days): BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD.
- **Coins left out of the 54 contest coins:** 39; table at the end.

## Cost rows and Kraken order types

| Round trip | Per side | Order type it matches / label | Published or estimate? |
|---:|---:|---|---|
| 1.60% | 0.80% | Instant Buy / today's market orders (0.80% each side actual fills) | ESTIMATE for app Instant Buy (published 1% fee + variable spread); also matches published Pro Tier 1 taker 0.80%/side x2 = 1.60% round trip |
| 0.80% | 0.40% | Pro Tier 1 limit maker (published 0.40%/side x2 = 0.80% round trip) | PUBLISHED fee if both fills are maker; at current balance this is the real Pro maker round trip |
| 0.40% | 0.20% | Estimate only; equals Pro limit maker at a higher volume tier (Tier 4 maker 0.20%/side x2 = 0.40%) | ESTIMATE at current balance (higher tier needs about $25k 30-day volume or $50k assets) |
| 0.26% | 0.13% | Pro market taker assumption (0.26% round trip; low-fee taker label) | ESTIMATE only; current published Pro Tier 1 taker is 0.80%/side = 1.60% round trip, so 0.26% round trip is not a current Tier-1 fee |
| 0.16% | 0.08% | Pro limit maker assumption (0.16% round trip; low-fee maker label) | ESTIMATE only; current published Pro Tier 1 maker is 0.40%/side = 0.80% round trip, so 0.16% round trip is not a current Tier-1 fee |

Notes: Kraken's published Pro fee schedule checked 2026-12-24 shows Tier 1 spot maker 0.40% and taker 0.80% per side (0.80% maker / 1.60% taker round trip). Kraken app Instant Buy quotes a 1% trading fee plus a variable spread. Therefore the 1.60% row is today's real fill cost / approximate Instant Buy cost; 0.80% is the published Pro Tier 1 maker round trip; 0.40%, 0.26% and 0.16% are lower-cost estimates, not current Tier-1 published fees.

Grid count: 5 cost rows x 3 goals x 2 stops = **30 rows per tape**. All five listed cost rows were run.

## Primary: newest 15-coin tape

104922 minutes, 15 coins. BTC gate open 10.9% of minutes; 529 coin-minute signals before slot allocation.

| Cost (RT) | Goal | Stop | Trades | Win rate after cost | Mean per trade | Net $ | End balance | Worst loss | Worst run | Down days (UTC) | Worst day close (UTC) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1.60% | 1.50% | 1.25% | 32 | 3.1% | -1.345% | -$53.55 | $327.70 | -$3.79 | 18 | 12 of 73 | 2026-10-13 -$7.83 (-2.06%) |
| 1.60% | 1.50% | 1.50% | 32 | 3.1% | -1.366% | -$54.33 | $326.92 | -$4.12 | 18 | 12 of 73 | 2026-10-13 -$8.49 (-2.23%) |
| 1.60% | 2.00% | 1.25% | 31 | 41.9% | -1.341% | -$51.89 | $329.36 | -$3.80 | 4 | 12 of 73 | 2026-10-20 -$9.62 (-2.69%) |
| 1.60% | 2.00% | 1.50% | 31 | 45.2% | -1.357% | -$52.50 | $328.75 | -$4.13 | 4 | 12 of 73 | 2026-10-20 -$10.70 (-2.97%) |
| 1.60% | 2.60% | 1.25% | 30 | 30.0% | -1.428% | -$53.39 | $327.86 | -$3.79 | 10 | 12 of 73 | 2026-10-13 -$9.99 (-2.62%) |
| 1.60% | 2.60% | 1.50% | 30 | 33.3% | -1.431% | -$53.51 | $327.74 | -$4.12 | 10 | 12 of 73 | 2026-10-13 -$10.96 (-2.88%) |
| 0.80% | 1.50% | 1.25% | 32 | 53.1% | -0.544% | -$22.69 | $358.56 | -$2.74 | 3 | 10 of 73 | 2026-10-13 -$3.61 (-0.95%) |
| 0.80% | 1.50% | 1.50% | 32 | 56.2% | -0.565% | -$23.54 | $357.71 | -$3.16 | 3 | 10 of 73 | 2026-10-13 -$4.27 (-1.12%) |
| 0.80% | 2.00% | 1.25% | 31 | 41.9% | -0.540% | -$21.88 | $359.37 | -$2.75 | 4 | 10 of 73 | 2026-10-20 -$4.90 (-1.31%) |
| 0.80% | 2.00% | 1.50% | 31 | 45.2% | -0.556% | -$22.54 | $358.71 | -$3.17 | 4 | 10 of 73 | 2026-10-20 -$6.01 (-1.60%) |
| 0.80% | 2.60% | 1.25% | 30 | 36.7% | -0.627% | -$24.53 | $356.72 | -$2.73 | 5 | 11 of 73 | 2026-10-13 -$5.79 (-1.52%) |
| 0.80% | 2.60% | 1.50% | 30 | 40.0% | -0.630% | -$24.66 | $356.59 | -$3.17 | 5 | 10 of 73 | 2026-10-13 -$6.78 (-1.78%) |
| 0.40% | 1.50% | 1.25% | 32 | 53.1% | -0.143% | -$6.22 | $375.03 | -$2.24 | 3 | 9 of 73 | 2026-10-19 -$2.24 (-0.58%) |
| 0.40% | 1.50% | 1.50% | 32 | 56.2% | -0.164% | -$7.11 | $374.14 | -$2.68 | 3 | 8 of 73 | 2026-10-19 -$2.55 (-0.66%) |
| 0.40% | 2.00% | 1.25% | 31 | 45.2% | -0.139% | -$5.90 | $375.35 | -$2.24 | 4 | 10 of 73 | 2026-10-20 -$2.36 (-0.62%) |
| 0.40% | 2.00% | 1.50% | 31 | 48.4% | -0.156% | -$6.59 | $374.66 | -$2.68 | 4 | 9 of 73 | 2026-10-20 -$3.48 (-0.91%) |
| 0.40% | 2.60% | 1.25% | 30 | 36.7% | -0.227% | -$9.19 | $372.06 | -$2.23 | 5 | 10 of 73 | 2026-10-13 -$3.68 (-0.96%) |
| 0.40% | 2.60% | 1.50% | 30 | 40.0% | -0.230% | -$9.32 | $371.93 | -$2.68 | 5 | 9 of 73 | 2026-10-13 -$4.67 (-1.23%) |
| 0.26% | 1.50% | 1.25% | 32 | 53.1% | -0.003% | -$0.28 | $380.97 | -$2.07 | 3 | 9 of 73 | 2026-10-19 -$2.07 (-0.54%) |
| 0.26% | 1.50% | 1.50% | 32 | 56.2% | -0.024% | -$1.19 | $380.06 | -$2.51 | 3 | 8 of 73 | 2026-10-19 -$2.38 (-0.62%) |
| 0.26% | 2.00% | 1.25% | 31 | 48.4% | +0.001% | -$0.14 | $381.11 | -$2.07 | 4 | 6 of 73 | 2026-10-19 -$2.07 (-0.54%) |
| 0.26% | 2.00% | 1.50% | 31 | 51.6% | -0.016% | -$0.85 | $380.40 | -$2.51 | 4 | 8 of 73 | 2026-10-20 -$2.57 (-0.67%) |
| 0.26% | 2.60% | 1.25% | 30 | 40.0% | -0.087% | -$3.67 | $377.58 | -$2.06 | 5 | 8 of 73 | 2026-10-13 -$2.94 (-0.77%) |
| 0.26% | 2.60% | 1.50% | 30 | 43.3% | -0.090% | -$3.81 | $377.44 | -$2.51 | 5 | 8 of 73 | 2026-10-13 -$3.93 (-1.03%) |
| **0.16%** | 1.50% | 1.25% | 32 | 53.1% | +0.097% | $4.02 | $385.27 | -$1.95 | 3 | 8 of 73 | 2026-10-19 -$1.95 (-0.50%) |
| **0.16%** | 1.50% | 1.50% | 32 | 56.2% | +0.076% | $3.10 | $384.35 | -$2.39 | 3 | 8 of 73 | 2026-10-25 -$2.26 (-0.58%) |
| **0.16%** | 2.00% | 1.25% | 31 | 48.4% | +0.101% | $4.02 | $385.27 | -$1.94 | 4 | 6 of 73 | 2026-10-19 -$1.94 (-0.50%) |
| **0.16%** | 2.00% | 1.50% | 31 | 51.6% | +0.085% | $3.31 | $384.56 | -$2.39 | 4 | 6 of 73 | 2026-10-19 -$2.27 (-0.58%) |
| **0.16%** | 2.60% | 1.25% | 30 | 40.0% | +0.013% | $0.32 | $381.57 | -$1.93 | 5 | 8 of 73 | 2026-10-13 -$2.41 (-0.63%) |
| **0.16%** | 2.60% | 1.50% | 30 | 43.3% | +0.011% | $0.18 | $381.43 | -$2.38 | 5 | 8 of 73 | 2026-10-13 -$3.41 (-0.89%) |

- Positive rows: **6** of 30. Lowest positive cost on this tape: **0.16% round trip** at goal +1.50% / stop -1.25% (net $4.02, end $385.27); goal +1.50% / stop -1.50% (net $3.10, end $384.35); goal +2.00% / stop -1.25% (net $4.02, end $385.27); goal +2.00% / stop -1.50% (net $3.31, end $384.56); goal +2.60% / stop -1.25% (net $0.32, end $381.57); goal +2.60% / stop -1.50% (net $0.18, end $381.43). Best by net: cost 0.16%, goal +1.50% / stop -1.25%, net $4.02, end $385.27.

## Cross-check: whole-year 13-coin tape

515322 minutes, 13 coins. BTC gate open 4.6% of minutes; 1034 coin-minute signals before slot allocation.

| Cost (RT) | Goal | Stop | Trades | Win rate after cost | Mean per trade | Net $ | End balance | Worst loss | Worst run | Down days (UTC) | Worst day close (UTC) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1.60% | 1.50% | 1.25% | 50 | 0.0% | -1.363% | -$81.25 | $300.00 | -$3.90 | 50 | 21 of 358 | 2026-02-02 -$16.40 (-5.12%) |
| 1.60% | 1.50% | 1.50% | 49 | 0.0% | -1.415% | -$82.52 | $298.73 | -$4.12 | 49 | 20 of 358 | 2026-02-02 -$17.57 (-5.54%) |
| 1.60% | 2.00% | 1.25% | 48 | 37.5% | -1.512% | -$85.91 | $295.34 | -$3.89 | 6 | 17 of 358 | 2026-02-02 -$14.47 (-4.59%) |
| 1.60% | 2.00% | 1.50% | 47 | 38.3% | -1.592% | -$88.27 | $292.98 | -$4.10 | 6 | 16 of 358 | 2026-02-02 -$15.57 (-5.01%) |
| 1.60% | 2.60% | 1.25% | 44 | 27.3% | -1.652% | -$86.07 | $295.18 | -$3.89 | 6 | 17 of 358 | 2026-02-01 -$11.86 (-3.73%) |
| 1.60% | 2.60% | 1.50% | 43 | 27.9% | -1.679% | -$85.60 | $295.65 | -$4.10 | 6 | 17 of 358 | 2026-02-02 -$11.02 (-3.61%) |
| 0.80% | 1.50% | 1.25% | 50 | 52.0% | -0.562% | -$35.94 | $345.31 | -$2.97 | 4 | 10 of 358 | 2026-02-02 -$9.56 (-2.69%) |
| 0.80% | 1.50% | 1.50% | 49 | 53.1% | -0.614% | -$38.38 | $342.87 | -$3.07 | 4 | 11 of 358 | 2026-02-02 -$10.94 (-3.12%) |
| 0.80% | 2.00% | 1.25% | 48 | 39.6% | -0.711% | -$43.23 | $338.02 | -$2.92 | 6 | 15 of 358 | 2026-02-02 -$8.44 (-2.42%) |
| 0.80% | 2.00% | 1.50% | 47 | 40.4% | -0.792% | -$46.88 | $334.37 | -$3.06 | 6 | 14 of 358 | 2026-02-02 -$9.77 (-2.85%) |
| 0.80% | 2.60% | 1.25% | 44 | 31.8% | -0.852% | -$47.20 | $334.05 | -$2.87 | 6 | 16 of 358 | 2026-02-01 -$9.14 (-2.64%) |
| 0.80% | 2.60% | 1.50% | 43 | 34.9% | -0.879% | -$47.61 | $333.64 | -$3.06 | 6 | 16 of 358 | 2026-02-01 -$7.71 (-2.25%) |
| 0.40% | 1.50% | 1.25% | 50 | 54.0% | -0.162% | -$10.84 | $370.41 | -$2.54 | 4 | 10 of 358 | 2026-02-02 -$5.44 (-1.45%) |
| 0.40% | 1.50% | 1.50% | 49 | 55.1% | -0.214% | -$13.98 | $367.27 | -$2.66 | 4 | 10 of 358 | 2026-02-02 -$6.96 (-1.89%) |
| 0.40% | 2.00% | 1.25% | 48 | 41.7% | -0.311% | -$19.68 | $361.57 | -$2.49 | 6 | 14 of 358 | 2026-02-02 -$4.83 (-1.32%) |
| 0.40% | 2.00% | 1.50% | 47 | 42.5% | -0.392% | -$24.09 | $357.16 | -$2.59 | 6 | 14 of 358 | 2026-02-01 -$6.75 (-1.84%) |
| 0.40% | 2.60% | 1.25% | 44 | 31.8% | -0.452% | -$25.93 | $355.32 | -$2.44 | 6 | 16 of 358 | 2026-02-01 -$7.56 (-2.09%) |
| 0.40% | 2.60% | 1.50% | 43 | 34.9% | -0.480% | -$26.87 | $354.38 | -$2.53 | 6 | 16 of 358 | 2026-02-01 -$6.57 (-1.84%) |
| 0.26% | 1.50% | 1.25% | 50 | 54.0% | -0.021% | -$1.64 | $379.61 | -$2.38 | 4 | 10 of 358 | 2026-01-31 -$4.10 (-1.06%) |
| 0.26% | 1.50% | 1.50% | 49 | 55.1% | -0.074% | -$5.04 | $376.21 | -$2.51 | 4 | 10 of 358 | 2026-02-01 -$6.47 (-1.69%) |
| 0.26% | 2.00% | 1.25% | 48 | 43.8% | -0.171% | -$11.06 | $370.19 | -$2.34 | 5 | 13 of 358 | 2026-01-02 -$4.13 (-1.08%) |
| 0.26% | 2.00% | 1.50% | 47 | 44.7% | -0.252% | -$15.76 | $365.49 | -$2.45 | 5 | 13 of 358 | 2026-02-01 -$6.32 (-1.69%) |
| 0.26% | 2.60% | 1.25% | 44 | 34.1% | -0.312% | -$18.17 | $363.08 | -$2.28 | 6 | 15 of 358 | 2026-02-01 -$6.96 (-1.90%) |
| 0.26% | 2.60% | 1.50% | 43 | 37.2% | -0.340% | -$19.31 | $361.94 | -$2.38 | 5 | 15 of 358 | 2026-02-01 -$6.14 (-1.69%) |
| **0.16%** | 1.50% | 1.25% | 50 | 54.0% | +0.079% | $5.07 | $386.32 | -$2.26 | 4 | 10 of 358 | 2026-01-31 -$3.88 (-0.99%) |
| **0.16%** | 1.50% | 1.50% | 49 | 55.1% | +0.026% | $1.48 | $382.73 | -$2.40 | 4 | 10 of 358 | 2026-02-01 -$6.15 (-1.59%) |
| 0.16% | 2.00% | 1.25% | 48 | 43.8% | -0.071% | -$4.79 | $376.46 | -$2.22 | 5 | 13 of 358 | 2026-01-02 -$3.87 (-1.01%) |
| 0.16% | 2.00% | 1.50% | 47 | 44.7% | -0.152% | -$9.69 | $371.56 | -$2.34 | 5 | 13 of 358 | 2026-02-01 -$6.00 (-1.59%) |
| 0.16% | 2.60% | 1.25% | 44 | 34.1% | -0.212% | -$12.54 | $368.71 | -$2.17 | 6 | 14 of 358 | 2026-02-01 -$6.53 (-1.76%) |
| 0.16% | 2.60% | 1.50% | 43 | 37.2% | -0.240% | -$13.82 | $367.43 | -$2.28 | 5 | 15 of 358 | 2026-02-01 -$5.83 (-1.59%) |

- Positive rows: **2** of 30. Lowest positive cost on this tape: **0.16% round trip** at goal +1.50% / stop -1.25% (net $5.07, end $386.32); goal +1.50% / stop -1.50% (net $1.48, end $382.73). Best by net: cost 0.16%, goal +1.50% / stop -1.25%, net $5.07, end $386.32.

## Plain line

The lowest cost at which the bot's rule makes money on both tapes is 0.16% round trip, with goal +1.50% and stop -1.25% (newest tape net $4.02, end $385.27; whole-year net $5.07, end $386.32 from $381.25).

## What Anthony must decide about order type

The bot's current 1.60% round-trip cost is the wall: the same rule loses at 1.60% and needs a much cheaper fill to pay. To reach the lowest paying row, Anthony must decide whether to move the bot to a Kraken Pro limit-maker order path (with the risk that a limit order may not fill) or accept that market/instant orders cannot make this entry rule pay. The 0.26% taker and 0.16% maker round-trip rows are estimates, not current Tier-1 published fees; confirm the actual fee tier on the account before changing the order type.

## Coins left out

39 of the 54 contest coins lack dense 1-minute history over 2026-10-13 -> newest (99% of minutes needed).

| Coin | Why left out |
|---|---|
| LINKUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 54367 bars since 2026-09-03 06:00 |
| BCHUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4620 bars since 2026-12-21 15:43; backfill 3726 bars 2026-08-13 00:01..2026-08-22 01:30 (sparse) |
| DOGEUSD | no 1m bars in the live cache; only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape |
| ARBUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 53718 bars since 2026-09-03 06:00 |
| AAVEUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4620 bars since 2026-12-21 15:43; backfill 3754 bars 2026-08-13 00:04..2026-08-21 02:33 (sparse) |
| BNBUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4620 bars since 2026-12-21 15:43; backfill 5473 bars 2026-08-13 00:00..2026-08-20 00:16 (sparse) |
| CRVUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 43175 bars since 2026-09-03 06:02 |
| DOTUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 56677 bars since 2026-09-03 06:00 |
| FILUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 40160 bars since 2026-09-03 06:03 |
| GRASSUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 27735 bars since 2026-09-03 06:17 |
| HBARUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 50075 bars since 2026-09-03 06:00 |
| INJUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4620 bars since 2026-12-21 15:44; backfill 122288 bars 2026-08-13 00:03..2026-12-24 16:50 (sparse) |
| KAITOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4620 bars since 2026-12-21 15:44; backfill 18779 bars 2026-08-13 00:00..2026-12-24 15:08 (sparse) |
| LDOUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 33118 bars since 2026-09-03 06:02 |
| LTCUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 59136 bars since 2026-09-03 06:00 |
| MOODENGUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 31683 bars since 2026-09-03 06:03 |
| PNUTUSD | live cache dense only 2.7 days (2026-12-22 04:12 -> newest); live cache 4602 bars since 2026-12-21 15:44; backfill 2977 bars 2026-08-13 00:27..2026-08-29 11:41 (sparse) |
| TRUMPUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4959 bars since 2026-12-21 10:03 |
| WLDUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 46891 bars since 2026-09-03 06:04 |
| ALGOUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 48195 bars since 2026-09-03 06:00 |
| APTUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 43005 bars since 2026-09-03 06:00 |
| ATOMUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 43305 bars since 2026-09-03 06:00 |
| ETCUSD | live cache dense only 3.4 days (2026-12-21 10:03 -> newest); live cache 4960 bars since 2026-12-21 10:03 |
| JTOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4620 bars since 2026-12-21 15:44; backfill 64670 bars 2026-08-13 00:13..2026-12-24 17:35 (sparse) |
| JUPUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 42568 bars since 2026-09-03 06:00 |
| ONDOUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 52578 bars since 2026-09-03 06:00 |
| OPUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 39903 bars since 2026-09-03 06:02 |
| POLUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 41160 bars since 2026-09-03 06:00 |
| POPCATUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4618 bars since 2026-12-21 15:44; backfill 1997 bars 2026-08-13 00:04..2026-08-22 00:01 (sparse) |
| RENDERUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 44762 bars since 2026-09-03 06:06 |
| STXUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4618 bars since 2026-12-21 15:44; backfill 3684 bars 2026-08-13 00:00..2026-08-25 04:38 (sparse) |
| TIAUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 47998 bars since 2026-09-03 06:02 |
| WIFUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 43188 bars since 2026-09-03 06:06 |
| ASTERUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4620 bars since 2026-12-21 15:43; backfill 3355 bars 2026-08-13 00:05..2026-08-25 13:19 (sparse) |
| FARTCOINUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 44386 bars since 2026-09-03 06:00 |
| PENGUUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 49676 bars since 2026-09-03 06:00 |
| PUMPUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 48448 bars since 2026-09-03 06:00 |
| VIRTUALUSD | live cache dense only 3.2 days (2026-12-21 15:45 -> newest); live cache 4617 bars since 2026-12-21 15:45; backfill 1770 bars 2026-08-13 00:04..2026-08-21 07:47 (sparse) |
| XPLUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 43000 bars since 2026-09-03 06:00 |

Engine caveats: no stored historical watch list; flat-filled tape minutes are valid only where the source marks them; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the hold; an open trade at tape end is marked at last valid close.

