# Little brother entry sweep — bigger moves, exits, and cost (2026-12-24)

Paper test only. Read-only on all live bot and Scout files. No live rule, book, bot, scanner, cache, DB or push was changed.

## Rules held fixed

- **Shape:** watch-list entry, one position, 35% ticket, $50 minimum, start $381.25; strongest mover; completed 15-minute BTC close above a rising 20-period EMA; 90-minute same-coin duplicate-buy cooldown.
- **Entry sweep (each on its own):** +2.50% over 24m (today's baseline); +4%, +5%, +8%, +12% over 24m; +2.50% and +5% over 12m. The best two entries by combined four-half net at 0.80% (best exit row per entry) were rerun with a 1-hour up-trend gate: price now above price 60 minutes ago.
- **Exit grid:** goals +1.50%, +2.00%, +3.00%, +5.00%; stops -1.25%, -1.50%, -2.50%; holds 180, 240, 720 minutes. Stop wins a same-minute tie.
- **Cost rows:** 0.80% round trip is the real Pro maker case; 1.60% and 0.26% are reference rows. Cost is charged on entry and exit, not taken out of the price the bot sees.
- **Half test:** each tape is split into two equal time halves at its midpoint. Every half is run on its own from $381.25. A row qualifies only if net > 0 in H1 and H2 of BOTH tapes (four positive half-runs).
- **Fills:** honest 1-minute engine. Stop fills at min(bar open, stop), goal at max(bar open, goal), hold exits at the close of the last hold minute (or last close at tape end).
- **Watch list:** no stored historical Scout watch list exists; all coins with dense 1-minute history are eligible. Confirm this if the live watch-list filter must be replayed.
- **BTC gate gaps:** an empty 15-minute BTC bucket carries the last valid close forward so a missing minute does not poison the EMA for the rest of the tape.

## Data

- Newest minute: **2026-12-24 20:54 UTC**.
- Sources (read-only): `race_bars_combined_2026_01_01_now.npz`, `ohlcv_cache.db` ohlcv1m, `sandbox_new_coins_2026_12_22.db` (missing minutes only).
- **Tape B (newest 15 coins):** 2026-10-13 00:00 -> 2026-12-24 20:54 UTC, 104935 minutes (72.87 days): BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, SUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, AIXBTUSD, HYPEUSD, ZECUSD.
- **Tape A (whole-year 13 coins):** 2026-01-01 00:00 -> 2026-12-24 20:54 UTC, 515335 minutes (357.87 days): BTCUSD, ETHUSD, AVAXUSD, ADAUSD, NEARUSD, SOLUSD, UNIUSD, XRPUSD, SUIUSD, TAOUSD, TRXUSD, HYPEUSD, ZECUSD.
- **Coins left out of the 54 contest coins:** 39; table at the end.

## Entry sweep and trend selection

| Entry | Best exit at 0.80% | B H1/H2 nets | A H1/H2 nets | Positive halves | Combined half net | Selected for trend gate |
|---|---|---|---|---:|---:|---|
| +2.50% / 24m (today's baseline) | goal +5.00% / stop -2.50% / hold 720m | -$45.85 / -$87.63 | -$198.65 / -$81.99 | 0/4 | -$414.12 | no |
| +4.00% / 24m | goal +5.00% / stop -2.50% / hold 720m | -$21.25 / -$48.08 | -$102.47 / $32.41 | 1/4 | -$139.39 | no |
| +5.00% / 24m | goal +5.00% / stop -2.50% / hold 720m | -$13.82 / -$53.19 | -$29.67 / $16.93 | 1/4 | -$79.75 | no |
| +8.00% / 24m | goal +5.00% / stop -1.50% / hold 180m | $2.47 / -$35.75 | -$13.30 / $7.46 | 2/4 | -$39.12 | yes |
| +12.00% / 24m | goal +2.00% / stop -2.50% / hold 180m | $0.00 / -$28.49 | -$5.61 / $3.19 | 1/4 | -$30.91 | yes |
| +2.50% / 12m | goal +5.00% / stop -2.50% / hold 720m | -$25.93 / -$77.69 | -$151.99 / -$88.15 | 0/4 | -$343.76 | no |
| +5.00% / 12m | goal +5.00% / stop -2.50% / hold 240m | -$7.63 / -$56.24 | -$16.38 / -$4.28 | 0/4 | -$84.53 | no |

Trend-gated entries built from the best two: **+12.00% / 24m, +8.00% / 24m** (each requires close now > close 60 minutes ago).

## Qualifying rows — positive on both halves of both tapes, best first

**No tested row is positive on both halves of both tapes at any of the three cost rows.**

Counts by cost: 0.80%: 0; 1.60%: 0; 0.26%: 0.

## Closest row at the real 0.80% cost

No row is positive on both halves of both tapes at 0.80% round trip. The closest row is **+8.00% / 24m / goal +2.00% / stop -1.50% / hold 180m** at 0.80%: it was positive in **2/4** half-runs (B H1/H2 $3.19 / -$35.11; A H1/H2 -$17.09 / $0.20).

- **Newest 15:** 7 trades, win rate 57.1%, mean -3.521% per trade, net -$32.22, end $349.03, worst loss -$17.85, worst run 2, down days 2 of 73.
- **Whole-year 13:** 13 trades, win rate 38.5%, mean -0.989% per trade, net -$16.90, end $364.35, worst loss -$3.67, worst run 6, down days 6 of 358.

What it would need: even at zero cost it is not positive in all four half-runs, so it needs a different entry/exit or filter, not just a lower fee.

## Plain line

No row is positive on both halves of both tapes at the real 0.80% round trip; the closest is +8.00% / 24m with goal +2.00% / stop -1.50% / hold 180m (2/4 positive halves), which even at zero cost is not positive in all four, so it needs a different entry/exit or filter, not just a lower fee.

## Coins left out

39 of the 54 contest coins lack dense 1-minute history over 2026-10-13 -> newest (99% of minutes needed).

| Coin | Why left out |
|---|---|
| LINKUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 54379 bars since 2026-09-03 06:00 |
| BCHUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4634 bars since 2026-12-21 15:43; backfill 3726 bars 2026-08-13 00:01..2026-08-22 01:30 (sparse) |
| DOGEUSD | no 1m bars in the live cache; only Jan 1..Aug 12 Kraken Futures 1m bars, no volume; no 2026 spot 1m tape |
| ARBUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 53732 bars since 2026-09-03 06:00 |
| AAVEUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4634 bars since 2026-12-21 15:43; backfill 3754 bars 2026-08-13 00:04..2026-08-21 02:33 (sparse) |
| BNBUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4634 bars since 2026-12-21 15:43; backfill 5473 bars 2026-08-13 00:00..2026-08-20 00:16 (sparse) |
| CRVUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 43189 bars since 2026-09-03 06:02 |
| DOTUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 56691 bars since 2026-09-03 06:00 |
| FILUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 40172 bars since 2026-09-03 06:03 |
| GRASSUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 27747 bars since 2026-09-03 06:17 |
| HBARUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 50086 bars since 2026-09-03 06:00 |
| INJUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4632 bars since 2026-12-21 15:44; backfill 122288 bars 2026-08-13 00:03..2026-12-24 16:50 (sparse) |
| KAITOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4632 bars since 2026-12-21 15:44; backfill 18779 bars 2026-08-13 00:00..2026-12-24 15:08 (sparse) |
| LDOUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 33130 bars since 2026-09-03 06:02 |
| LTCUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 59148 bars since 2026-09-03 06:00 |
| MOODENGUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 31695 bars since 2026-09-03 06:03 |
| PNUTUSD | live cache dense only 2.7 days (2026-12-22 04:12 -> newest); live cache 4616 bars since 2026-12-21 15:44; backfill 2977 bars 2026-08-13 00:27..2026-08-29 11:41 (sparse) |
| TRUMPUSD | live cache dense only 3.5 days (2026-12-21 10:03 -> newest); live cache 4973 bars since 2026-12-21 10:03 |
| WLDUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 46905 bars since 2026-09-03 06:04 |
| ALGOUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 48209 bars since 2026-09-03 06:00 |
| APTUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 43019 bars since 2026-09-03 06:00 |
| ATOMUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 43319 bars since 2026-09-03 06:00 |
| ETCUSD | live cache dense only 3.5 days (2026-12-21 10:03 -> newest); live cache 4974 bars since 2026-12-21 10:03 |
| JTOUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4632 bars since 2026-12-21 15:44; backfill 64670 bars 2026-08-13 00:13..2026-12-24 17:35 (sparse) |
| JUPUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 42580 bars since 2026-09-03 06:00 |
| ONDOUSD | live cache dense only 13.7 days (2026-12-11 04:09 -> newest); live cache 52590 bars since 2026-09-03 06:00 |
| OPUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 39915 bars since 2026-09-03 06:02 |
| POLUSD | live cache dense only 13.7 days (2026-12-11 04:08 -> newest); live cache 41174 bars since 2026-09-03 06:00 |
| POPCATUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4632 bars since 2026-12-21 15:44; backfill 1997 bars 2026-08-13 00:04..2026-08-22 00:01 (sparse) |
| RENDERUSD | live cache dense only 13.7 days (2026-12-11 04:18 -> newest); live cache 44776 bars since 2026-09-03 06:06 |
| STXUSD | live cache dense only 3.2 days (2026-12-21 15:44 -> newest); live cache 4632 bars since 2026-12-21 15:44; backfill 3684 bars 2026-08-13 00:00..2026-08-25 04:38 (sparse) |
| TIAUSD | live cache dense only 13.7 days (2026-12-11 04:17 -> newest); live cache 48012 bars since 2026-09-03 06:02 |
| WIFUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 43202 bars since 2026-09-03 06:06 |
| ASTERUSD | live cache dense only 3.2 days (2026-12-21 15:43 -> newest); live cache 4634 bars since 2026-12-21 15:43; backfill 3355 bars 2026-08-13 00:05..2026-08-25 13:19 (sparse) |
| FARTCOINUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 44398 bars since 2026-09-03 06:00 |
| PENGUUSD | live cache dense only 13.7 days (2026-12-11 04:07 -> newest); live cache 49688 bars since 2026-09-03 06:00 |
| PUMPUSD | live cache dense only 13.7 days (2026-12-11 03:41 -> newest); live cache 48462 bars since 2026-09-03 06:00 |
| VIRTUALUSD | live cache dense only 3.2 days (2026-12-21 15:45 -> newest); live cache 4631 bars since 2026-12-21 15:45; backfill 1770 bars 2026-08-13 00:04..2026-08-21 07:47 (sparse) |
| XPLUSD | live cache dense only 13.7 days (2026-12-11 03:42 -> newest); live cache 43014 bars since 2026-09-03 06:00 |

Engine caveats: no stored historical watch list; flat-filled tape minutes are valid only where the source marks them; entries enter at the signal-minute close; exits use the first 1m high/low tap inside the hold; an open trade at tape end is marked at last valid close; each half starts fresh at $381.25 with the same ticket and one-position rule.

