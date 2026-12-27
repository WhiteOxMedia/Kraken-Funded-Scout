# AVAXUSD dip — entry choice on the 39 unseen days (Rocky)

- Created: 2026-12-21T21:56:37.771967+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.
- Rule: AVAX/USD, 1m bars, 15-minute drop of 2.5%, turn up 0.625% from the low, goal +5%, stop -2%, hold 60 minutes, one position, stop first on ties, 0.08% round trip cost, $1,000 order. Holdout days 92-122 are never read.
- Tapes: tuned = days 0..223 (2026-01-01..2026-08-12, 224 days). Unseen = days 224..262 (2026-08-13..2026-09-20, ending 2026-09-21 00:00 UTC; 39 days), loaded as its own slice like Rambo's forecast report section 4.
- Entries: market at the next open; market with a 0.05% worse buy fill (price x 1.0005, exits per rule); buy limit 0.22% below the turn-up close with a 12-minute wait (fill at limit price if any of the next 12 bars trades down to it; no fill = miss; exits from the fill bar).
- Start-day judge: fresh $1,000 every 5th day, $1,000 order, target $1,120, floor $970, pass = target before floor touch. Tuned: 45 starts. Unseen: 8 starts (days 0,5,...,35), all the 39-day slice allows.

## 1. Six-row result table

| Entry | Tape | Trades | Fills | Misses | Win % | Net $ | Worst balance $ |
|---|---|---:|---:|---:|---:|---:|---:|
| Market at next open | Tuned 224 days | 33 | 33 | 0 | 69.7 | 268.00 | 991.28 |
| Market at next open | Unseen 39 days | 8 | 8 | 0 | 75.0 | 38.00 | 992.76 |
| Market, 0.05% worse fill | Tuned 224 days | 33 | 33 | 0 | 66.7 | 251.36 | 990.29 |
| Market, 0.05% worse fill | Unseen 39 days | 8 | 8 | 0 | 75.0 | 33.98 | 992.26 |
| Limit 0.22% below, 12m wait | Tuned 224 days | 29 | 29 | 7 | 72.4 | 259.62 | 987.12 |
| Limit 0.22% below, 12m wait | Unseen 39 days | 5 | 5 | 4 | 40.0 | 3.48 | 994.95 |

- Net $ is on filled trades only at a $1,000 order; win rate = trades with net > 0 after cost. Worst balance is the lowest marked balance from the $1,000 walk (realised close and worst open mark). For market rows fills = trades and misses = 0.
- Cross-check: on tuned days the no-delay row matches the forecast sheet (33 trades, +$268.00, worst $991.28). On unseen days it matches Rambo's forecast report section 4 (8 trades, final $1,038.00, worst $992.76).
- Signals skipped while a filled trade was open: tuned market 15, tuned limit 12; unseen market 4, unseen limit 3.

## 2. What happened on the unseen days

- Market at the next open on unseen days: 8 trades, 75.0% wins, net $38.00, worst balance $992.76.
- Market with a 0.05% worse fill on unseen days: 8 trades, 75.0% wins, net $33.98, worst balance $992.26.
- Limit 0.22% / 12m on unseen days: 5 fills, 4 misses, 3 skipped while in position, 40.0% wins, net $3.48, worst balance $994.95.
- The limit's tuned gain did not repeat: on tuned days the limit beat the 0.05% worse market fill by $8.26 ($259.62 vs $251.36); on unseen days it came in $30.50 behind that market fill ($3.48 vs $33.98), and $34.52 behind no-delay market ($38.00).
- The limit's unseen misses: 4 signals. Bought at the next open instead, they would have made $40.97 (4 winners, 0 losers). Its 5 filled trades made $3.48.

| Unseen limit trade | Entry date | Outcome | Net % | PnL $ | Balance after $ |
|---|---|---|---:|---:|---:|
| 1 | 2026-08-21 | time | 1.65 | 16.47 | 1016.47 |
| 2 | 2026-08-22 | time | -0.25 | -2.52 | 1013.94 |
| 3 | 2026-09-19 | time | 3.11 | 31.14 | 1045.08 |
| 4 | 2026-09-20 | stop | -2.08 | -20.80 | 1024.28 |
| 5 | 2026-09-20 | stop | -2.08 | -20.80 | 1003.48 |

| Unseen limit missed signal | Entry date | Market outcome | PnL $ |
|---|---|---|---:|
| signal 2 | 2026-08-22 | time | 14.30 |
| signal 6 | 2026-09-15 | time | 5.11 |
| signal 10 | 2026-09-20 | time | 12.60 |
| signal 11 | 2026-09-20 | time | 8.96 |

## 3. Start-day judge

| Entry | Tuned 45-start pass | Tuned median days | Tuned floor touches | Tuned worst bal $ | Unseen 8-start pass | Unseen floor touches | Unseen worst bal $ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Market at next open | 27/45 | 70.31 | 1 | 962.53 | 0/8 | 0 | 979.11 |
| Market, 0.05% worse fill | 25/45 | 75.31 | 1 | 961.55 | 0/8 | 0 | 977.12 |
| Limit 0.22% / 12m | 30/45 | 92.81 | 1 | 964.70 | 0/8 | 0 | 988.64 |

- The unseen slice is only 39 days, shorter than the 70-93 day median pass time on tuned days. No unseen start can pass the +$1,120 target, so the unseen 8-start judge shows 0/8 for all three entries; no unseen start hits the $970 floor. Use it as a check on drawdown, not on pass speed.

## 4. Entry decision for the live forward book

**Use market at the push for the live forward book.** The tuned tape could not settle it (limit $259.62 vs market with a 0.05% worse fill $251.36, a gain of $8.26), but on the 39 unseen days the limit made only **$3.48** (5 fills, 4 misses, 40.0% wins) against **$38.00** for market at the next open (8 trades, 75.0% wins) and $33.98 for market with a 0.05% worse fill. The number that decided it: the limit came in $30.50 behind market with a 0.05% worse fill on unseen days ($34.52 behind no-delay market). The limit's 4 unseen misses would have made $40.97 at the next open. The tuned gain did not repeat on unseen days; pick market at the push and keep the fill tight.

## Limits

- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.
- Unseen slice is 39 days (12 raw signals, 8-12 trades). That is a small sample; one trade moves the net by a lot. The slice is loaded on its own, so the first 15 minutes and the last 60 minutes are clipped like Rambo's forecast unseen rerun.
- Fill = limit price even when the bar opens below it (conservative). 1m OHLC bars cannot show the order inside a minute.

Files: `sweep_out/sequence_avaxdip_entry_unseen_rocky.json`, `sequence_avaxdip_entry_unseen_2026_12_21.py`, this report.
