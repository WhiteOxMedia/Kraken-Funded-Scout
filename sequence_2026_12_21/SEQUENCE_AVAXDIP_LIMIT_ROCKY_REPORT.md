# AVAXUSD dip — buy-limit entry below the trigger close (Rocky)

- Created: 2026-12-21T21:44:16.906893+00:00
- Branch: `sandbox-results`. Worker: Rocky. Paper only. No live file, config or book changed.
- Rule (`SEQUENCE_AVAXDIP_FORECAST_RAMBO_REPORT.md`): AVAX/USD, 1m bars, first 224 days (2026-01-01..2026-08-12) of `race_bars_back.npz`. 15-minute drop of 2.5%, turn up 0.625% from the low, goal +5%, stop -2%, hold 60 minutes, one position, 0.08% round trip cost. Holdout days 92-122 are never read.
- Limit entry: at the turn-up close (trigger close), place a buy limit at trigger close x (1 - k), k = 0.10%, 0.20%, 0.30%. The order fills if the low of any of the next 3, 5 or 10 bars trades down to the limit. Fill price = limit price (if the bar opens below the limit, the fill is still booked at the limit, not the better open). The trade then runs the same rule from the fill bar: exits scan starts the bar after the fill bar, stop first on ties. If the limit does not fill in the window, the signal is a miss and is skipped.
- Counts: fills = limit filled and trade taken; misses = order live in the flat book and not filled in the window; skipped = signal arrived while a filled trade was still open. A new signal cancels any older unfilled order. Net $ and win % are on filled trades only, at a $1,000 order. Worst balance is the lowest marked balance from the day-0 $1,000 walk (realised close and worst open mark).
- 45-start judge: fresh $1,000 on every 5th day (45 starts), $1,000 order, target $1,120, floor $970, pass = target before any floor touch. The judge runs on all fills of the raw signal stream, re-picked per start day, like the base start-day test.
- Best limit rule: highest 45-start pass count; tie-break highest 224-day net on filled trades; then lowest median days.

## 1. Limit table (fills, misses, net on filled trades only)

| Limit below trigger | Wait | Fills | Misses | Skipped (in position) | Fill rate | Win % | Net $ (filled) | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches | Missed market $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.10% | 3m | 31 | 6 | 11 | 83.8% | 67.7 | 212.36 | 0.69 | 985.93 | 30/45 | 92.81 | 1 | 27.98 |
| 0.10% | 5m | 31 | 6 | 11 | 83.8% | 67.7 | 212.36 | 0.69 | 985.93 | 30/45 | 92.81 | 1 | 27.98 |
| 0.10% | 10m | 33 | 4 | 11 | 89.2% | 66.7 | 213.87 | 0.65 | 985.93 | 30/45 | 92.81 | 1 | 28.93 |
| 0.20% | 3m | 21 | 17 | 10 | 55.3% | 66.7 | 112.05 | 0.53 | 986.92 | 0/45 | - | 1 | 157.30 |
| 0.20% | 5m | 24 | 12 | 12 | 66.7% | 70.8 | 169.76 | 0.71 | 986.92 | 7/45 | 139.13 | 1 | 106.97 |
| 0.20% | 10m | 28 | 8 | 12 | 77.8% | 75.0 | 258.22 | 0.92 | 986.92 | 30/45 | 92.81 | 1 | 33.71 |
| 0.30% | 3m | 17 | 21 | 10 | 44.7% | 64.7 | 122.05 | 0.72 | 987.91 | 7/45 | 154.85 | 1 | 154.58 |
| 0.30% | 5m | 19 | 17 | 12 | 52.8% | 63.2 | 112.52 | 0.59 | 987.91 | 0/45 | - | 1 | 171.79 |
| 0.30% | 10m | 25 | 11 | 12 | 69.4% | 72.0 | 213.21 | 0.85 | 987.91 | 7/45 | 140.32 | 1 | 89.06 |

- Missed market $ is the money the market-at-next-open trades would have made or lost on the missed signals (positive = the limit missed gains).
- Fill rate = fills / (fills + misses). Raw signals = 48. Fills include orders that filled on the next bar open below the limit (booked at the limit price, a conservative fill). No fill bar traded down to the 2% stop in the same minute as the fill.

## 2. Market comparison

| Entry | Trades | Win % | Net $ (224d) | Mean net %/trade | Worst bal $ | 45-start pass | Median days | Floor touches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Market at next open (no delay) | 33 | 69.7 | 268.00 | 0.81 | 991.28 | 27/45 | 70.31 | 1 |
| Market, 0.10% worse fill | 33 | 66.7 | 234.74 | 0.71 | 989.29 | 25/45 | 85.31 | 1 |
| Best limit (0.20% below, 10m) | 28 | 75.0 | 258.22 | 0.92 | 986.92 | 30/45 | 92.81 | 1 |

- The market no-delay row has 33 trades and 15 signals skipped while open. The market worse-fill row costs $33.26 against no delay and 2 fewer 45-start passes.

## 3. What the limit order cost us (missed signals)

| Limit | Wait | Misses | Missed winners | Missed losers | Missed market $ | Missed mean $ | Filled at limit $ | Same fills at market $ | Limit minus market on fills $ |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.10% | 3m | 6 | 4 | 2 | 27.98 | 4.66 | 212.36 | 250.17 | -37.81 |
| 0.10% | 5m | 6 | 4 | 2 | 27.98 | 4.66 | 212.36 | 250.17 | -37.81 |
| 0.10% | 10m | 4 | 3 | 1 | 28.93 | 7.23 | 213.87 | 249.21 | -35.34 |
| 0.20% | 3m | 17 | 12 | 5 | 157.30 | 9.25 | 112.05 | 127.73 | -15.68 |
| 0.20% | 5m | 12 | 9 | 3 | 106.97 | 8.91 | 169.76 | 177.92 | -8.16 |
| 0.20% | 10m | 8 | 6 | 2 | 33.71 | 4.21 | 258.22 | 251.18 | +7.04 |
| 0.30% | 3m | 21 | 14 | 7 | 154.58 | 7.36 | 122.05 | 130.44 | -8.39 |
| 0.30% | 5m | 17 | 13 | 4 | 171.79 | 10.11 | 112.52 | 113.09 | -0.57 |
| 0.30% | 10m | 11 | 9 | 2 | 89.06 | 8.10 | 213.21 | 195.82 | +17.39 |

- Best limit (0.20% below, 10m): 8 missed signals. Bought at the next open instead, they would have made $33.71 (6 winners, 2 losers).
- Filled trades made $258.22 at the limit. The same 28 signals bought at the next open would have made $251.18. The lower limit price and changed exits added $7.04.
- Against market no delay ($268.00), the best limit is $9.78 lower. Against buying market with a 0.10% worse fill ($234.74), it is $23.48 higher.

| Best-limit missed signal | Entry date | Market entry $ | Outcome | Net % | PnL $ |
|---|---|---:|---|---:|---:|
| signal 0 | 2026-01-19 | 12.4800 | time | 0.48 | 4.81 |
| signal 3 | 2026-01-30 | 10.8400 | time | 0.75 | 7.50 |
| signal 4 | 2026-01-30 | 10.7600 | time | 2.24 | 22.43 |
| signal 24 | 2026-02-23 | 8.4600 | time | -0.55 | -5.53 |
| signal 28 | 2026-04-12 | 9.1000 | time | 0.14 | 1.40 |
| signal 38 | 2026-06-18 | 6.2650 | time | 0.49 | 4.95 |
| signal 39 | 2026-06-19 | 5.7930 | time | -0.58 | -5.81 |
| signal 45 | 2026-08-01 | 6.0940 | time | 0.40 | 3.96 |

## 4. Best limit through the contest walk and 45-start judge

- Best limit: **0.20% below the trigger close, 10-minute wait** (label `limit_below_0.20pct_wait_10m`).
- $1,000 contest walk from day 0 (target $1,120, floor $970, $1,000 order): **PASS** in 137.03 days; final $1,123.60; worst balance $986.92; 17 trades; floor touch: none.
- Target hit on 2026-05-18 (day 137), balance $1,123.60.
- 45-start judge: **30/45 passes** (66.7%), median 92.81 days, best 20.31, worst 137.03, floor touches 1, no target at tape end 14.
- Worst balance: day-0 walk $986.92; worst across the 45 starts $964.50 (mean $990.90).
- Filled trades only: 28 trades, 21 wins, 7 losses, win rate 75.0%, net $258.22 (mean 0.92% per trade); outcomes {'time': 21, 'stop': 5, 'goal': 2}.

## 5. Recommendation for a hand-trader

**Use a buy limit 0.20% below the trigger close with a 10-minute wait** (wait up to 10 minutes for the fill; cancel on a new signal). On this tape it keeps $258.22 net on filled trades (win rate 75.0%, 30/45 starts pass) against $268.00 for market at the push (27/45) and $234.74 for market with a 0.10% worse fill (25/45). Plain answer: for a hand-trader the limit below the push is the best entry of the tested options; it is only $9.78 behind the no-delay market entry and $23.48 ahead of the worse-market fill, at the cost of slower pass days (median 92.8 vs 70.3) and 8 missed signals.

## Limits

- Simulation only on 1m bars. No live rule, book, bot, console or `active_setting` change.
- 1m OHLC bars cannot show the order inside a minute. Fill = limit price even when the bar opens below it (conservative). Exit scan starts the bar after the fill bar, same as the rule.
- The 48 raw signals give 28 filled trades at the best limit. Results move in steps and are in-sample on the tuned 224-day tape. The 0.20% limit rows are uneven (3m wait passes 0/45, 10m wait passes 30/45), so the chosen wait is a real risk, not a smooth curve.
- A new signal cancels any older unfilled order; a signal while a filled trade is open is skipped.

Files: `sweep_out/sequence_avaxdip_limit_rocky.json`, `sequence_avaxdip_limit_2026_12_21.py`, this report.
